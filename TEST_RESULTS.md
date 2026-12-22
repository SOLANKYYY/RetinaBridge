# Verification record

The checks cover software behaviour. They do not measure diagnostic accuracy.

- The previous ONNX server returned grades for the scikit-image astronaut, coffee and cat samples. The revised tests require ordinary photos and random noise to stop before model inference.
- The sample fundus photograph exercises the real ONNX graph. Size variants reuse the same source image and are not independent cases.
- The browser sequence uses a coffee photo, the fundus sample and a cat photo. Only the middle step may enable printing. Test with fictional form details.
- Synthetic dataset tests exercise grouping, duplicate detection, pointer detection and split tampering. Historical MATLAB results have not been reproduced.
- No MATLAB installation, original APTOS cohort or independent clinical validation set was available in the development environment.

Run the suite from the repository root with Python 3.12.

```shell
python -m pip install -r requirements-test.txt
python -m unittest discover -v
node --check web/app.js
```

The September dataset check found 3,662 LFS pointers and zero usable images in a separate copy. It does not describe a dataset bundled with this repository.
