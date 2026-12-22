# Screening audit and release checks

## What changed

| Area | Implemented on main | Remaining evidence or work |
|---|---|---|
| Project layout | One website, Flask/ONNX default, optional local MATLAB bridge, shared upload checks. The duplicate folder contained only byte-identical files. | Confirm both hosts use main before deleting the old deployment branch. |
| Invalid input | Restrict decoding to single opaque PNG/JPEG frames with byte and pixel limits. Check field shape, red/green/blue balance, exposure, glare, focus and dark line patterns on a bounded preview. Reject before enhancement or prediction. | A heuristic cannot establish anatomy. It may reject cropped, dark or atypical fundus photos and may accept lookalikes. Collect labelled external eyes, documents, ordinary photos, low-quality images and multiple camera domains for a dedicated identity and gradability model. |
| Model output | Verify ONNX, enhancement and gate hashes at startup. Require a top score of at least 0.50 and a lead of at least 0.05 over second place. Hide the grade and heatmap when inconclusive. | These are provisional demo rules. No calibrated probabilities, optimized referral threshold or clinical performance estimates are available. |
| Data | Check for missing images, LFS pointers and exact duplicates. Freeze splits and check image hashes. Keep linked patients and perceptually similar images together. | Original training images are absent. The old LFS report describes a previous dataset copy. Obtain licensed images and patient and camera metadata before claiming independence. |
| Runtime | Persistent CPU inference, warm-up, readiness check, optional password, per-process scan budget, request IDs and timing logs. Container runs as a non-root user. | Deployment needs appropriate access controls and rate limits at the trusted edge. A single-process budget is shared by all visitors. The local MATLAB bridge still starts MATLAB per accepted scan. |
| Spatial results | Existing analytic Grad-CAM and vessel candidates remain available for accepted scans. | Higher-resolution inputs, lesion supervision and independent anatomy verification require new data, training and validation. |
| Storage | No patient records, uploads or reports are written to a database by the app. | Design consent, retention, reviewer permissions and deletion before adding MongoDB, queues or object storage. |

## Data and evaluation

The split tool expects unique `id_code` values and `diagnosis` in 0–4. Add complete, consistent `patient_id` values when available. The optional `source` column can identify a camera or cohort. Exact duplicate bytes stop preparation. A 63-bit DCT perceptual hash links pairs within four bits, including transitive matches. This conservative grouping can miss duplicates or combine unrelated cases. Review the cohort before use. Pairwise comparisons are intended for APTOS-sized datasets.

The tool refuses to overwrite `splits.csv` or `splits.sha256`. Keep both private and preserve the checksum independently with the run. MATLAB records the split checksum in new baseline files. The ONNX manifest deliberately leaves unverified split, calibration and metric fields null.

For a frozen, genuinely independent cohort, run the following with the same source option used during split preparation.

```shell
python evaluate_pipeline.py /path/to/cohort results.json --split external --external-source CAMERA_ID
```

The evaluator verifies the split, runs the complete upload and grading path, then reports coverage, abstentions, graded-only performance and grade recall including abstentions. The sixth confusion-matrix column holds ungraded images. Undefined ratios are JSON null. No patient identifiers or individual predictions appear in the aggregate output. Select operating points on validation data only.

## Historical results

Both stored reports use 548 images with 223 referable cases. The earlier JSON has 198 true positives and 25 misses. The candidate CSV has 201 true positives and 22 misses. Those counts yield 88.79% and 90.13% sensitivity. Both have 309 true negatives and 16 false positives. Neither report establishes which performance belongs to the current ONNX file. Do not combine the rows or treat either as a deployment result. The lower-performing LoRA experiment remains inactive.

## Deployment cutover

1. Keep the current deployment branch until the main build is healthy. The legacy deploy-onnx service ignored DEMO_PASSWORD. To keep the same access behaviour, main reads only RETINABRIDGE_DEMO_PASSWORD for optional Basic authentication. For a private demo set the new variable before deployment and verify unauthenticated requests receive 401.
2. Point the existing Render service at main. Keep PUBLIC_ORIGIN set to the exact production frontend origin. Use /readyz for readiness.
3. Point the Vercel production environment at main with web as its root. Confirm the production alias serves the intended commit.
4. Check /api/status for fundus-v1 and demo-v1 through the public domain. Test a rejected ordinary photo, a fundus image and another rejection. Check that no stale grade is visible.
5. Verify the previous deployment branch has no unique commits and no host still tracks it before removal.
