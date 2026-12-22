"""Create or check a private, reproducible split manifest for a new training run."""
import argparse
import csv
import hashlib
import io
import re
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def scan(root):
    with (root / 'train.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError('Empty train.csv')
    images = {}
    for path in (root / 'train_images').iterdir():
        if path.suffix.lower() in ('.png', '.jpg', '.jpeg'):
            if path.stem in images:
                raise ValueError(f'Ambiguous image extension for {path.stem}')
            images[path.stem] = path
    seen, ids = set(), set()
    for row in sorted(rows, key=lambda item: item['id_code']):
        key = row['id_code']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', key) or key in ids:
            raise ValueError('Invalid or duplicate image ID')
        ids.add(key)
        if row['diagnosis'] not in list('01234'):
            raise ValueError(f'Invalid grade for {key}')
        if 'patient_id' in row and not row['patient_id'].strip():
            raise ValueError('Incomplete patient IDs. Resolve missing metadata first.')
        if key not in images:
            raise ValueError(f'Missing image for {key}')
        path = images[key]
        raw = path.read_bytes()
        if b'git-lfs.github.com' in raw[:100]:
            raise ValueError(f'LFS pointer for {key}. Restore the original images first.')
        sha = hashlib.sha256(raw).hexdigest()
        if sha in seen:
            raise ValueError(f'Exact duplicate at {key}. Review labels and deduplicate before splitting.')
        seen.add(sha)
        with Image.open(io.BytesIO(raw), formats=('PNG', 'JPEG')) as image:
            image.load()
            if min(image.size) < 224:
                raise ValueError(f'Image too small for screening at {key}')
            gray = image.convert('L').resize((32, 32), Image.Resampling.LANCZOS)
            low = cv2.dct(np.asarray(gray, dtype=np.float32))[:8, :8].flatten()[1:]
            phash = int.from_bytes(np.packbits(low > np.median(low)).tobytes(), 'big')
        row.update(filename=path.name, sha256=sha, phash=phash)
    return sorted(rows, key=lambda row: row['id_code'])


def partition(rows, external=None):
    # Connected components keep transitive near-duplicate and patient links intact.
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    people = {}
    for i, row in enumerate(rows):
        patient = row.get('patient_id', '').strip()
        if patient:
            parent[find(i)] = find(people.setdefault(patient, i))
        for j in range(i):
            if (row['phash'] ^ rows[j]['phash']).bit_count() <= 4:
                parent[find(i)] = find(j)
    groups = {}
    for i, row in enumerate(rows):
        groups.setdefault(find(i), []).append(row)
    if external and not any(row.get('source') == external for row in rows):
        raise ValueError('No matching external source in train.csv')
    pending = []
    for group in groups.values():
        if external and any(r.get('source') == external for r in group):
            for row in group:
                row['split'] = 'external'
        else:
            pending.append(group)
    totals = Counter(r['diagnosis'] for group in pending for r in group)
    fractions = {'train': .70, 'validation': .15, 'test': .15}
    counts = {name: Counter() for name in fractions}
    # Largest groups first, break ties deterministically without relying on CSV order.
    pending.sort(key=lambda g: (-len(g), hashlib.sha256(g[0]['id_code'].encode()).digest()))
    for group in pending:
        labels = Counter(r['diagnosis'] for r in group)

        def cost(name):
            return sum((2*(counts[name][k] - totals[k]*fractions[name])*v + v*v) /
                       (totals[k]*fractions[name]) for k, v in labels.items())

        split = min(fractions, key=cost)
        counts[split].update(labels)
        for row in group:
            row['split'] = split
    if any(len(count) != 5 for count in counts.values()):
        raise ValueError('Insufficient independent groups for all five grades in every split.')
    return counts


def build(root, external=None, verify=False):
    rows = scan(root)
    counts = partition(rows, external)
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, ['id_code','filename','diagnosis','sha256','split'],
                            extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    payload = buf.getvalue().encode()
    digest = hashlib.sha256(payload).hexdigest()
    target = root / 'splits.csv'
    checksum = root / 'splits.sha256'
    if verify:
        if target.read_bytes() != payload or checksum.read_text().strip() != digest:
            raise ValueError('Frozen split or dataset changed. Stop and review.')
    else:
        if target.exists() or checksum.exists():
            raise FileExistsError('Refusing to overwrite an existing split. Use --verify.')
        with target.open('xb') as f:
            f.write(payload)
        with checksum.open('x') as f:
            f.write(digest + '\n')
    print('Split SHA-256', digest)
    print('Patient grouping enabled' if 'patient_id' in rows[0] else 'Patient IDs unavailable. Patient overlap unknown.')
    print('Grade counts', counts)
    print('External images', sum(row['split'] == 'external' for row in rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--external-source', help='Hold out this source and all linked rows')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    build(args.folder, args.external_source, args.verify)
