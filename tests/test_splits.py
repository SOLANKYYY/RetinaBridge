import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from prepare_splits import build, partition


class SplitChecks(unittest.TestCase):
    def test_grouping(self):
        rng = np.random.default_rng(5)
        rows = [dict(id_code=str(i), patient_id=str(i), phash=int(rng.integers(2**62)),
                     diagnosis=str(i % 5), source='A') for i in range(100)]
        rows[1]['patient_id'] = rows[0]['patient_id']
        rows[2]['phash'] = rows[1]['phash'] ^ 3
        rows[2]['source'] = 'B'
        partition(rows, 'B')
        self.assertEqual([r['split'] for r in rows[:3]], ['external']*3)
        self.assertEqual({r['split'] for r in rows[3:]}, {'train','validation','test'})

    def test_frozen_manifest(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            images = root/'train_images'
            images.mkdir()
            rng = np.random.default_rng(7)
            (root/'train.csv').write_text('id_code,diagnosis\n'+''.join(f'i{i},{i%5}\n' for i in range(40)))
            for i in range(40):
                pixels = rng.integers(0, 256, (128+i,192+i), dtype=np.uint8)
                Image.fromarray(pixels).save(images/f'i{i}.jpg')
            build(root)
            build(root, verify=True)
            with self.assertRaises(FileExistsError):
                build(root)
            (root/'splits.csv').write_text('modified')
            with self.assertRaisesRegex(ValueError, 'changed'):
                build(root, verify=True)
            (images/'i1.jpg').write_bytes((images/'i0.jpg').read_bytes())
            with self.assertRaisesRegex(ValueError, 'Exact duplicate'):
                build(root, verify=True)
            (images/'i0.jpg').write_text('version https://git-lfs.github.com/spec/v1')
            with self.assertRaisesRegex(ValueError, 'LFS pointer'):
                build(root, verify=True)
