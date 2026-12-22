# Run RetinaBridge from main

Use fictional case details and authorised, de-identified images only. The hosted site sends the file to a server. The demo has no patient database.

## Windows

Clone the project and run the launcher from PowerShell with Python 3.12 installed.

```powershell
git clone --branch main https://github.com/SOLANKYYY/RetinaBridge.git
cd RetinaBridge
.\START_WINDOWS.bat
```

The launcher creates a virtual environment, checks dependencies and starts the ONNX backend. Open [localhost](http://127.0.0.1:5000). Press Ctrl+C to stop it.

## Docker

Run `docker compose up --build --wait` from the repository root. Open [readiness](http://127.0.0.1:5000/readyz), then [the dashboard](http://127.0.0.1:5000). Stop with `docker compose down`. The container binds only to loopback and does not include the training data or MATLAB checkpoints.

## Check the upload flow

1. Use an ordinary photo. The site should ask for a full-colour fundus image and withhold the report.
2. Use an authorised retinal camera photograph with visible vessels and a dark rim. It must be PNG or JPEG, at least 224 pixels on each axis, at most 25 million pixels and no larger than 15 MiB.
3. Check that an inconclusive result has no grade. A numerical result is a research model output requiring human review.
4. Replace the file. The old grade, overlays and print action should disappear.

## Optional MATLAB workflow

Use Python 3.12 with the same environment as the ONNX server. Stop the ONNX server first. Run `.\.venv\Scripts\python.exe matlab_server.py` to use the local MATLAB bridge. Set `MATLAB_EXE` to the full MATLAB executable path if it is missing from PATH. The two servers share the same page, upload checks and port. MATLAB requires the Image Processing and Deep Learning toolboxes. Training also needs ResNet-18 support.

For a **new experiment**, point the commands at a private data folder with `train.csv` and `train_images/`. Use a separate working copy for training because `train_dr` writes `models/dr_model.mat`. It does not replace the ONNX model.

```powershell
$dataset = Read-Host "Dataset folder"
.\.venv\Scripts\python.exe check_dataset.py "$dataset"
.\.venv\Scripts\python.exe prepare_splits.py "$dataset"
.\.venv\Scripts\python.exe prepare_splits.py "$dataset" --verify
```

Use `--external-source CAMERA_ID` on both split commands to reserve a known source from the CSV. Check for matching patient IDs and review possible duplicates. In MATLAB, from the repository root, run the following after verification.

```matlab
addpath('matlab')
dataRoot = uigetdir(pwd,'Choose the verified dataset folder');
train_dr(dataRoot,12)
evaluate_dr
```

The historical model has no verified split binding. Never use a fresh split of its original training images to claim independent performance. See [audit and validation](AUDIT.md).
