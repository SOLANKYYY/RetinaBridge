"""Conservative colour-fundus upload checks shared by both demo servers.

A heuristic can reject plausible photographs or accept lookalikes. It cannot
establish anatomy, image gradability or clinical fitness.
"""
import io

import cv2
import numpy as np
from PIL import Image, ImageOps

GATE_VERSION = 'fundus-v2'
# Bounds for untrusted HTTP requests. The browser prepares large files locally.
MAX_PIXELS = 25_000_000
TRANSFER_EDGE = 1024
TRANSFER_BYTES = 4 * 1024 * 1024
MAX_BYTES = 15 * 1024 * 1024


class UploadError(ValueError):
    """Safe to display to the uploader."""


def decode(raw):
    """Decode a bounded HTTP body. The model input shape is not an upload minimum."""
    if not raw or len(raw) > MAX_BYTES:
        raise UploadError('Choose a non-empty file or use the dashboard to resize it.')
    return _read(io.BytesIO(raw), remote=True)


def decode_dataset(path):
    """Read local originals without applying the HTTP body cap to dataset files."""
    return _read(path, remote=False)


def _read(source, *, remote):
    try:
        with Image.open(source, formats=('PNG', 'JPEG')) as image:
            pixels = image.width * image.height
            if remote and pixels > MAX_PIXELS:
                raise UploadError('Use the dashboard to resize this large image before upload.')
            if getattr(image, 'is_animated', False):
                raise UploadError('Upload one still fundus photograph.')
            if 'A' in image.getbands() or 'transparency' in image.info:
                if image.convert('RGBA').getchannel('A').getextrema()[0] < 255:
                    raise UploadError('Use an opaque colour fundus photograph.')
            if not remote and (source.stat().st_size > TRANSFER_BYTES or pixels > MAX_PIXELS):
                image.thumbnail((TRANSFER_EDGE, TRANSFER_EDGE), Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(image, in_place=True)
            return np.asarray(image.convert('RGB'))
    except UploadError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise UploadError('Cannot read this file. Choose a valid PNG or JPEG.') from exc


def vessel_pattern(green, field):
    # Exclude the camera rim. Look for connected dark lines across the field,
    # rather than counting the sharp edge of a coloured circle as detail.
    interior = cv2.erode(field, np.ones((17, 17), np.uint8)).astype(bool)
    if not interior.any():
        return False
    smoothed = cv2.GaussianBlur(green, (3, 3), .8)
    response = cv2.morphologyEx(smoothed, cv2.MORPH_BLACKHAT,
                                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    lines = (response >= max(6, np.percentile(response[interior], 94))) & interior
    _, labels, stats, _ = cv2.connectedComponentsWithStats(lines.astype('uint8'))
    spans = stats[:, cv2.CC_STAT_WIDTH:cv2.CC_STAT_HEIGHT + 1].max(axis=1)
    areas = stats[:, cv2.CC_STAT_AREA]
    long = (spans >= 18) & (areas >= 25) & (areas < 24 * spans)
    long[0] = False
    network = long[labels]
    # Reject unstructured noise, blank discs and isolated marks.
    return (network.sum() >= .006 * interior.sum()
            and (response[interior] > 12).mean() < .18
            and np.count_nonzero(long) >= 3)


def has_colour_variation(frame, field):
    """Reject nearly single-tint discs even when texture resembles dark vessels."""
    # Suppress JPEG noise and exclude the camera rim and clipped red highlights.
    usable = field & (frame[:, :, 0] < 250).astype(np.uint8)
    interior = cv2.erode(usable, np.ones((21, 21), np.uint8)).astype(bool)
    red, green, _ = cv2.split(cv2.GaussianBlur(frame, (21, 21), 4.))
    interior &= red > 40
    if not interior.any():
        return False
    # A tinted grayscale picture has an almost constant green-to-red ratio.
    # This is a provisional rejection rule, not an anatomical detector.
    ratio = green[interior].astype(np.float32) / red[interior]
    low, high = np.percentile(ratio, (10, 90))
    return high - low >= .03


def clipped_camera_rim(mask):
    """A tightly cropped circular field can leave just four dark corner wedges."""
    h, w = mask.shape
    side = max(1, round(.20 * min(h, w)))
    # Keep the middle of each edge clear. A rectangular border is not a rim.
    if mask[side:-side, :].mean() < .995 or mask[:, side:-side].mean() < .995:
        return False
    for view in (mask, mask[::-1], mask[:, ::-1], mask[::-1, ::-1]):
        corner = view[:side, :side]
        # The dark region must touch both edges and taper toward the centre.
        # A wedge fills about half its bounding box, a square fills all of it.
        dark = ~corner
        rows = np.count_nonzero(dark.any(axis=1))
        cols = np.count_nonzero(dark.any(axis=0))
        if min(rows, cols) < .12 * side or not dark[0, 0]:
            return False
        if dark[:, 0].sum() < 2 * rows / 3 or dark[0].sum() < 2 * cols / 3:
            return False
        if not .30 <= dark.sum() / (rows * cols) <= .70:
            return False
    return True


def inspect_fundus(rgb):
    # Bound intermediate arrays even for very large camera frames.
    height, width = rgb.shape[:2]
    scale = 448 / max(height, width)
    frame = cv2.resize(rgb, (max(1, round(width * scale)), max(1, round(height * scale))),
                       interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    field = (gray > .06).astype(np.uint8)
    mask = field.astype(bool)
    coverage = float(mask.mean())
    brightness = float(gray[mask].mean()) if mask.any() else 0.
    inner = cv2.erode(field, np.ones((9, 9), np.uint8)).astype(bool)
    lap = cv2.Laplacian(gray, cv2.CV_32F)
    focus = float(lap[inner].var()) if inner.any() else 0.
    failed = []
    if coverage <= .25:
        failed.append('coverage')
    if not .08 < brightness < .92:
        failed.append('exposure')
    if focus <= .00003:
        failed.append('focus')

    # A centred, roughly circular field may be clipped at the top and bottom.
    h, w = field.shape
    yy, xx = np.ogrid[:h, :w]
    radius = np.hypot((xx + .5 - w/2), (yy + .5 - h/2))
    corners = field[np.ix_(np.abs(np.arange(h)+.5-h/2) > .4*h,
                           np.abs(np.arange(w)+.5-w/2) > .4*w)]
    centre = mask[radius < .36 * min(w, h)]
    if (min(w, h) < .5 * max(w, h) or not centre.size or centre.mean() < .95
            or (coverage <= .955 and corners.mean() > .43)
            or (coverage > .955 and not clipped_camera_rim(mask))):
        failed.append('field_of_view')
    red, green, blue = cv2.split(frame.astype(np.float32))
    warm = (red > green * 1.12) & (green > blue * 1.02) & (red - blue > 20)
    if not mask.any() or warm[mask].mean() < .60:
        failed.append('fundus_colour')
    if mask.any() and ((green[mask] > 240) & (blue[mask] > 220)).mean() > .015:
        failed.append('glare')
    if not failed and not has_colour_variation(frame, field):
        failed.append('colour_variation')
    if not failed and not vessel_pattern(frame[:, :, 1], field):
        failed.append('vessel_pattern')
    feedback = 'Experimental checks passed. A reviewer must confirm the retinal field.'
    if {'field_of_view', 'fundus_colour', 'colour_variation', 'vessel_pattern'} & set(failed):
        feedback = ('No retinal image detected. Upload a colour fundus '
                    'photograph with the retinal field and vessels visible. No grade was issued.')
    elif failed:
        feedback = 'Image quality too low. Try a clearer, evenly lit fundus photograph. No grade was issued.'
    return dict(input_width=width, input_height=height, upscaled=min(width, height) < 224,
                accepted=not failed, failed_checks=failed, gate_version=GATE_VERSION,
                coverage=coverage, brightness=brightness, focus=focus, feedback=feedback)


def rejection(quality):
    return dict(quality=quality, grade=None, score=None, label='', heatmap=None,
                enhanced=None, vessels=None, status='Image rejected',
                abstention_reason='image_rejected', note=quality['feedback'])
