"""Offline fixture checks. Install requirements-test.txt for the photo suite."""
import tempfile
from pathlib import Path
import io
import unittest
from unittest.mock import patch

import cv2
from PIL import Image
try:
    from skimage import data
except ImportError:
    data = None

import server
from fundus import inspect_fundus


@unittest.skipIf(data is None, 'Install requirements-test.txt for sample photographs')
class PhotoChecks(unittest.TestCase):
    def post(self, pixels, fmt='PNG'):
        buf = io.BytesIO()
        Image.fromarray(pixels).save(buf, format=fmt)
        return server.app.test_client().post('/api/screen', data=buf.getvalue(),
            content_type='application/octet-stream', headers={'Origin':'http://localhost'})

    def test_ordinary_photographs(self):
        with patch.object(server.predictor, 'attention') as predict:
            for photo in (data.astronaut, data.coffee, data.chelsea, data.camera, data.rocket,
                          data.coins, data.moon, data.brick, data.clock, data.page,
                          data.hubble_deep_field, data.immunohistochemistry):
                with self.subTest(photo=photo.__name__):
                    result = self.post(photo(), 'JPEG')
                    self.assertEqual(result.status_code, 200)
                    self.assertIsNone(result.json['grade'])
                    self.assertFalse(result.json['quality']['accepted'])
            predict.assert_not_called()

    def test_fundus_reaches_real_onnx(self):
        retina = data.retina()
        for size in (224, 320, 512):
            scaled = cv2.resize(retina, (size, size), interpolation=cv2.INTER_AREA)
            self.assertTrue(inspect_fundus(scaled)['accepted'])
        self.assertFalse(inspect_fundus(cv2.GaussianBlur(retina, (0, 0), 24))['accepted'])
        with patch.object(server.predictor, 'attention', wraps=server.predictor.attention) as predict:
            response = self.post(retina)
            predict.assert_called_once()
            self.assertTrue(response.json['quality']['accepted'])
            self.assertIn(response.json['grade'], range(5))
            self.assertTrue(response.json['heatmap'].startswith('data:image/png;base64,'))

    def test_small_retinal_photos_and_tiny_non_retina(self):
        for edge, fmt in ((128, 'PNG'), (192, 'JPEG')):
            with self.subTest(edge=edge):
                pixels = cv2.resize(data.retina(), (edge, edge), interpolation=cv2.INTER_AREA)
                result = self.post(pixels, fmt).json
                self.assertTrue(result['quality']['upscaled'])
                self.assertEqual(result['quality']['input_width'], edge)
                self.assertIn(result['grade'], range(5))
        tiny = self.post(data.coffee()[:1, :1])
        self.assertEqual(tiny.status_code, 200)
        self.assertIsNone(tiny.json['grade'])

    def test_evaluate_large_original_and_small_negative(self):
        from evaluate_pipeline import evaluate
        from fundus import MAX_BYTES
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            images = root / 'train_images'
            images.mkdir()
            large = images / 'large.png'
            Image.fromarray(data.retina()).resize((2500, 2500)).save(large, compress_level=0)
            self.assertGreater(large.stat().st_size, MAX_BYTES)
            Image.fromarray(data.coffee()).resize((144, 96)).save(images / 'small.jpg')
            (root / 'splits.sha256').write_text('fixture')
            (root / 'splits.csv').write_text(
                'filename,split,diagnosis\nlarge.png,test,1\nsmall.jpg,test,2\n')
            with patch('evaluate_pipeline.build') as verify:
                report = evaluate(root, 'test', None)
                verify.assert_called_once_with(root, None, verify=True)
            self.assertEqual(report['metrics']['graded'], 1)
            self.assertEqual(report['metrics']['coverage'], .5)
            self.assertEqual(report['inputs_below_model_size'], 1)
            self.assertEqual(report['abstention_reasons'], {'image_rejected': 1})
            self.assertIn('field_of_view', report['failed_checks'])

    def test_tinted_circular_lookalikes_are_rejected(self):
        import numpy as np
        for photo in (data.chelsea, data.moon, data.coins, data.brick, data.clock):
            with self.subTest(photo=photo.__name__), patch.object(server.predictor, 'attention') as model:
                frame = photo()
                gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY) if frame.ndim == 3 else frame
                h, w = gray.shape
                mask = np.zeros_like(gray)
                cv2.circle(mask, (w//2, h//2), int(.47 * min(h, w)), 1, -1)
                tinted = (gray * mask)[:, :, None] * np.array([1.25, .65, .27])
                result = self.post(tinted.clip(0, 255).astype('uint8')).json
                self.assertIn('No retinal image detected', result['quality']['feedback'])
                self.assertIsNone(result['grade'])
                model.assert_not_called()

    def test_blurry_retina_gets_quality_feedback(self):
        with patch.object(server.predictor, 'attention') as model:
            result = self.post(cv2.GaussianBlur(data.retina(), (0, 0), 24)).json
            self.assertIsNone(result['grade'])
            self.assertIn('Image quality too low', result['quality']['feedback'])
            model.assert_not_called()

    def test_tight_fundus_crop_preserves_four_corner_arcs(self):
        retina = data.retina()
        y, x = (size // 2 for size in retina.shape[:2])
        crop = retina[y-450:y+450, x-600:x+600]
        for view in (crop, cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)):
            with self.subTest(shape=view.shape):
                quality = inspect_fundus(view)
                self.assertGreater(quality['coverage'], .98)
                self.assertTrue(quality['accepted'], quality['failed_checks'])

    def test_high_coverage_alone_cannot_bypass_framing(self):
        # Use the same retinal texture, but remove the camera rim. Artificial
        # square corners and a narrow black border must not unlock grading.
        retina = data.retina()
        y, x = (size // 2 for size in retina.shape[:2])
        full = retina[y-360:y+360, x-480:x+480].copy()
        squares = full.copy()
        for view in (squares, squares[::-1], squares[:, ::-1], squares[::-1, ::-1]):
            view[:45, :45] = 0
        border = cv2.copyMakeBorder(full, 4, 4, 4, 4, cv2.BORDER_CONSTANT)
        for view in (full, squares, border):
            quality = inspect_fundus(view)
            self.assertGreater(quality['coverage'], .955)
            self.assertIn('field_of_view', quality['failed_checks'])
