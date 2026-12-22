# Verification record

The checks cover software behaviour. They do not measure diagnostic accuracy.

- The previous ONNX server returned grades for the scikit-image astronaut, coffee and cat samples. The revised tests require ordinary photos and random noise to stop before model inference.
- The expanded suite covers 12 ordinary photos and sample images, five circular single-tint lookalikes and a blurred fundus photo. None invoked the classifier. These checks do not estimate real-world false acceptance or rejection rates.
- The sample fundus photograph exercises the real ONNX graph at 128 × 128 PNG and 192 × 192 JPEG. The offline evaluation fixture includes an uncompressed 2,500 × 2,500 PNG above the 15 MiB HTTP cap and a small non-retinal photo. Size variants reuse the same source image and are not independent cases.
- The local Chromium test evaluated a 128 × 128 sample and a 5,100 × 5,100 PNG (78,058,858 bytes). The second upload was 1,024 × 1,024. It checked grade comparison, clearing results and a 375-pixel mobile viewport.
- The patient screening browser sequence uses a coffee photo, the fundus sample and a cat photo. Only the middle step may enable printing. Test with fictional form details.
- Synthetic dataset tests exercise grouping, duplicate detection, pointer detection and split tampering. Historical MATLAB results have not been reproduced.
- No MATLAB installation, original APTOS cohort or independent clinical validation set was available in the development environment.

Run the suite from the repository root with Python 3.12.

```shell
python -m pip install -r requirements-test.txt
python -m unittest discover -v
node --check web/app.js
```

The September dataset check found 3,662 LFS pointers and zero usable images in a separate copy. It does not describe a dataset bundled with this repository.
