"""Offline fixture checks. Install requirements-test.txt for the photo suite."""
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
            for photo in (data.astronaut, data.coffee, data.chelsea, data.camera, data.rocket):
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
