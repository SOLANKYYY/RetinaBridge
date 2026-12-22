"""RetinaBridge retinal evaluation service. No MATLAB or external AI service required."""
import hmac
import os
import threading
from pathlib import Path
import json
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from screening_policy import MANIFEST

from flask import g, Flask, jsonify, request, send_from_directory
from fundus import UploadError, GATE_VERSION, MAX_BYTES
from werkzeug.exceptions import HTTPException
from inference import Predictor, analyze

ROOT = Path(__file__).resolve().parent
app = Flask(__name__, static_folder=None)
app.config['MAX_CONTENT_LENGTH'] = MAX_BYTES
LOCK = threading.Lock()
predictor = Predictor()
PASSWORD = os.environ.get('RETINABRIDGE_DEMO_PASSWORD', '')
PUBLIC_ORIGIN = os.environ.get('PUBLIC_ORIGIN', '').rstrip('/')

# One worker on the hosted demo. A process-wide budget bounds work even
# behind a proxy, without trusting client-supplied IP forwarding headers.
WINDOW = deque()
WINDOW_LOCK = threading.Lock()
MAX_SCANS = int(os.environ.get('MAX_SCANS_PER_MINUTE', '60'))
if MAX_SCANS < 1:
    raise ValueError('MAX_SCANS_PER_MINUTE must be positive')


def over_budget():
    with WINDOW_LOCK:
        now = time.monotonic()
        while WINDOW and WINDOW[0] <= now - 60:
            WINDOW.popleft()
        if len(WINDOW) >= MAX_SCANS:
            return True
        WINDOW.append(now)
        return False


@app.before_request
def access():
    g.request_id = uuid.uuid4().hex
    g.started = time.monotonic()
    if request.path in ('/healthz', '/readyz'):
        return None
    if PASSWORD:
        auth = request.authorization
        if (not auth or auth.type != 'basic' or auth.username != 'demo'
                or not hmac.compare_digest((auth.password or '').encode(), PASSWORD.encode())):
            return ('Demo access requires a password.', 401,
                    {'WWW-Authenticate': 'Basic realm="RetinaBridge demo"'})
    if request.method == 'POST':
        # Same-origin browser requests only; Basic auth is not a CSRF defense.
        origin = request.headers.get('Origin')
        expected = PUBLIC_ORIGIN or request.host_url.rstrip('/')
        if origin != expected:
            return jsonify(error='Open the screening page on this server and retry.'), 403

@app.after_request
def headers(response):
    response.headers['X-Request-ID'] = g.request_id
    if request.path == '/api/screen':
        print(json.dumps(dict(created_at=datetime.now(timezone.utc).isoformat(),
                              request_id=g.request_id, status=response.status_code,
                              model_hash=MANIFEST['model_sha256'],
                              outcome=getattr(g, 'outcome', 'error'),
                              duration_ms=round((time.monotonic()-g.started)*1000, 1))), flush=True)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response

@app.get('/healthz')
def health():
    return jsonify(ready=True, runtime='onnxruntime')

@app.get('/readyz')
def ready():
    # Predictor construction verifies the ONNX graph and runs a warm-up pass.
    loaded = predictor is not None
    return jsonify(ready=loaded), 200 if loaded else 503


@app.get('/api/status')
def status():
    return jsonify(model=predictor is not None, runtime='ONNX Runtime CPU',
                   evaluation_validated=False, image_policy=MANIFEST['image_policy'],
                   gate_version=GATE_VERSION,
                   policy_version=MANIFEST['policy_version'])

@app.get('/')
def index():
    return send_from_directory(ROOT / 'web', 'index.html')

@app.get('/<name>')
def asset(name):
    if name not in ('app.js', 'style.css'):
        return jsonify(error='Not found'), 404
    return send_from_directory(ROOT / 'web', name)

@app.post('/api/screen')
def screen():
    if request.content_length is None:
        return jsonify(error='Content-Length required.'), 411
    if request.content_length > MAX_BYTES:
        return large(None)
    if request.mimetype not in ('application/octet-stream', 'image/png', 'image/jpeg'):
        return jsonify(error='Send raw PNG or JPEG bytes.'), 415
    if over_budget():
        return jsonify(error='Demo scan limit reached. Retry in one minute.'), 429, {'Retry-After':'60'}
    if not LOCK.acquire(blocking=False):
        return jsonify(error='Another scan is running. Please retry shortly.'), 429
    try:
        raw = request.get_data()
        if not raw:
            return jsonify(error='Choose an image first.'), 400
        result = analyze(raw, predictor)
        g.outcome = result.get('abstention_reason', 'graded')
        result.update(request_id=g.request_id, created_at=datetime.now(timezone.utc).isoformat(),
                      model_hash=MANIFEST['model_sha256'], model_version=MANIFEST['model_id'],
                      preprocessing_version=MANIFEST['preprocessing_version'],
                      preprocessing_hash=MANIFEST['preprocessing_sha256'],
                      policy_version=MANIFEST['policy_version'])
        return jsonify(result)
    except UploadError as exc:
        return jsonify(error=str(exc)), 400
    finally:
        LOCK.release()

@app.errorhandler(413)
def large(_):
    return jsonify(error='Choose an image under 15 MB.'), 413

@app.errorhandler(Exception)
def failure(exc):
    if isinstance(exc, HTTPException):
        return jsonify(error=exc.description), exc.code
    app.logger.error('Request %s failed (%s)', g.request_id, type(exc).__name__)
    return jsonify(error='Processing failed. Check the server log.'), 500

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(os.environ.get('PORT', '5000')), debug=False)
