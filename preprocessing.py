"""Fixed 224px enhancement used by the exported model."""
import cv2
import numpy as np
from PIL import Image


def enhance(rgb):
    """Approximate port. Resize and Lab/CLAHE rounding differ from MATLAB."""
    # Pillow bicubic downsampling includes filtering, but is not MATLAB imresize.
    resized = np.array(Image.fromarray(rgb).resize((224, 224), Image.Resampling.BICUBIC))
    lab = cv2.cvtColor(resized.astype(np.float32) / 255, cv2.COLOR_RGB2LAB)
    light = np.rint(np.clip(lab[:, :, 0] / 100, 0, 1) * 255).astype(np.uint8)
    # OpenCV's clipLimit units differ from MATLAB's. This is a candidate only.
    light = cv2.createCLAHE(clipLimit=2.56, tileGridSize=(8, 8)).apply(light)
    lab[:, :, 0] = cv2.GaussianBlur(light.astype(np.float32) / 255, (3, 3), .4,
                                  borderType=cv2.BORDER_REPLICATE) * 100
    out = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    enhanced = np.rint(np.clip(out, 0, 1) * 255).astype(np.uint8)
    return enhanced
