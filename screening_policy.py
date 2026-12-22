"""Demo operating rules. No probability calibration has been fitted."""
import hashlib
import json
from pathlib import Path

import numpy as np
from fundus import GATE_VERSION

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / 'models/manifest.json').read_text())


def verify_contract():
    if MANIFEST['gate_version'] != GATE_VERSION:
        raise RuntimeError('Unexpected gate version')
    for path, key in [('fundus.py', 'gate_sha256'), ('preprocessing.py', 'preprocessing_sha256')]:
        # Normalize Windows checkout line endings for reproducible source hashes.
        source = (ROOT / path).read_bytes().replace(b'\r\n', b'\n')
        if hashlib.sha256(source).hexdigest() != MANIFEST[key]:
            raise RuntimeError(f'Review changes to {path} and update the model manifest.')


def abstain(scores):
    """Conservative demo rule only. Never present the raw score as a disease risk."""
    values = np.asarray(scores, dtype=float)
    if (values.shape != (5,) or not np.isfinite(values).all() or values.min() < 0
            or not np.isclose(values.sum(), 1., atol=1e-4)):
        return True
    second, top = np.sort(values)[-2:]
    return bool(top < MANIFEST['minimum_top_score'] or top - second < MANIFEST['minimum_margin'])


verify_contract()
