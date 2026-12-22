"""Evaluate the entire demo, including rejections, on an independent labelled cohort."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from fundus import UploadError, decode_dataset
from inference import Predictor, analyze_pixels
from prepare_splits import build
from screening_policy import MANIFEST


def ratio(n, d):
    return n / d if d else None


def metrics(pairs):
    # Last column is abstention. Never count it as a negative result.
    table = [[0]*6 for _ in range(5)]
    for truth, grade in pairs:
        table[truth][5 if grade is None else grade] += 1
    counts = Counter((truth >= 2, grade >= 2) for truth, grade in pairs if grade is not None)
    tp, fn = counts[True, True], counts[True, False]
    tn, fp = counts[False, False], counts[False, True]
    n = len(pairs)
    total = sum(counts.values())
    return dict(n=n, graded=total, coverage=ratio(total, n), abstentions=n-total,
                confusion_columns_0_to_4_then_abstain=table,
                per_grade_recall_including_abstentions=[ratio(row[i], sum(row)) for i,row in enumerate(table)],
                referable_flagged_fraction_of_all_referable=ratio(tp, sum(map(sum, table[2:]))),
                graded_only=dict(accuracy=ratio(sum(table[i][i] for i in range(5)), total),
                                 sensitivity=ratio(tp, tp+fn), specificity=ratio(tn, tn+fp),
                                 precision_ppv=ratio(tp, tp+fp), npv=ratio(tn, tn+fn),
                                 f1=ratio(2*tp, 2*tp+fp+fn), tp=tp, tn=tn, fp=fp, fn=fn))


def evaluate(root, split, external):
    build(root, external, verify=True)
    with (root / 'splits.csv').open(newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['split'] == split]
    if not rows:
        raise ValueError('Empty evaluation partition')
    predictor = Predictor()
    pairs, reasons = [], Counter()
    failed_checks = Counter()
    upscaled = 0
    for row in rows:
        try:
            pixels = decode_dataset(root / 'train_images' / row['filename'])
            result = analyze_pixels(pixels, predictor)
            failed_checks.update(result['quality']['failed_checks'])
            upscaled += int(result['quality']['upscaled'])
        except UploadError:
            result = dict(grade=None, abstention_reason='upload_rejected')
        if result['grade'] is None:
            reasons[result['abstention_reason']] += 1
        pairs.append((int(row['diagnosis']), result['grade']))
    return dict(manifest=MANIFEST, evaluation_split=split, referral_grade=2,
                cohort_sha256=(root / 'splits.sha256').read_text().strip(),
                abstention_reasons=dict(reasons), failed_checks=dict(failed_checks),
                inputs_below_model_size=upscaled, metrics=metrics(pairs))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--split', required=True, choices=['validation', 'test', 'external'])
    parser.add_argument('--external-source')
    args = parser.parse_args()
    report = evaluate(args.folder, args.split, args.external_source)
    with args.output.open('x') as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write('\n')
