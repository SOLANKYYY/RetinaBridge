import io
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image
import server

def encode(a):
    output=io.BytesIO(); Image.fromarray(a).save(output,format='PNG');return output.getvalue()

class BackendChecks(unittest.TestCase):
    def setUp(self):
        self.client=server.app.test_client()
    def post(self, data, origin='http://localhost'):
        return self.client.post('/api/screen', data=data, content_type='application/octet-stream',
                                headers={'Origin':origin})
    def test_model_and_frontend(self):
        self.assertEqual(self.client.get('/healthz').status_code,200)
        self.assertTrue(self.client.get('/api/status').json['model'])
        with self.client.get('/') as page:
            self.assertIn(b'Image evaluation', page.data)
            self.assertNotIn(b'migration', page.data.lower())
    def test_black_image_rejected_without_grade(self):
        response=self.post(encode(np.zeros((224,224,3),np.uint8)))
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.json['quality']['accepted'])
        self.assertIsNone(response.json['grade'])
    def test_wrong_inputs_never_run_classifier(self):
        noise = np.random.default_rng(3).integers(0, 256, (300,300,3), dtype=np.uint8)
        document = np.full_like(noise, 255)
        document[20:280:8, 20:280] = 0
        disk = np.zeros_like(noise)
        y, x = np.ogrid[-150:150, -150:150]
        disk[x*x+y*y < 145**2] = [185, 92, 41]
        for rgb in (noise, document, disk):
            with self.subTest(), patch.object(server.predictor, 'attention') as classify:
                response = self.post(encode(rgb))
                self.assertEqual(response.status_code, 200)
                classify.assert_not_called()
                self.assertFalse(response.json['quality']['accepted'])
                self.assertTrue(response.json['quality']['failed_checks'])
                for name in ('grade', 'score', 'heatmap', 'vessels', 'enhanced'):
                    self.assertIsNone(response.json[name])

    def test_corrupt_and_transparent(self):
        data = encode(np.zeros((300, 300, 4), np.uint8))
        for raw in (data, data[:60], b'not a photo'):
            response = self.post(raw)
            self.assertEqual(response.status_code, 400)
            self.assertNotIn('BytesIO', response.json['error'])

    def test_input_and_origin(self):
        self.assertEqual(self.post(b'bad').status_code,400)
        self.assertEqual(self.post(b'bad','https://other.example').status_code,403)
        response = self.post(encode(np.zeros((100,100,3),np.uint8)))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json['quality']['accepted'])
        self.assertIsNone(response.json['grade'])
        self.assertEqual(self.post(b'x'*(15*1024*1024+1)).status_code,413)
    def test_busy(self):
        with server.LOCK:
            self.assertEqual(self.post(b'x').status_code,429)
    def test_auth(self):
        import base64
        with patch.object(server,'PASSWORD','sample-test-password'):
            self.assertEqual(self.client.get('/').status_code,401)
            token=base64.b64encode(b'demo:sample-test-password').decode()
            with self.client.get('/',headers={'Authorization':'Basic '+token}) as page:
                self.assertEqual(page.status_code,200)
            self.assertEqual(self.client.get('/readyz').status_code, 200)

    def test_scan_budget_and_trace(self):
        from collections import deque
        with patch.object(server, 'WINDOW', deque()), patch.object(server, 'MAX_SCANS', 1):
            result = self.post(encode(np.zeros((224,224,3),np.uint8)))
            self.assertEqual(result.headers['X-Request-ID'], result.json['request_id'])
            self.assertEqual(result.json['policy_version'], 'demo-v1')
            self.assertEqual(len(result.json['model_hash']), 64)
            self.assertEqual(self.post(b'bad').status_code, 429)
            with patch.object(server.time, 'monotonic', return_value=server.WINDOW[0]+61):
                self.assertFalse(server.over_budget())

    def test_readiness(self):
        with patch.object(server, 'predictor', None):
            self.assertEqual(self.client.get('/readyz').status_code, 503)
            self.assertEqual(self.client.get('/healthz').status_code, 200)

if __name__=='__main__':unittest.main()
