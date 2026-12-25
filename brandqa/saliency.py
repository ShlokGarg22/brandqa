"""Local visual prominence from multiscale colour and luminance contrast."""
import io

import cv2
import numpy as np
from PIL import Image, ImageOps


def saliency_overlay(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")
    image.thumbnail((480, 480))
    white = Image.new("RGB", image.size, "white")
    white.paste(image, mask=image.getchannel("A"))
    lab = cv2.cvtColor(np.asarray(white), cv2.COLOR_RGB2LAB).astype(np.float32)
    scale = max(1, min(image.size) / 160)
    detail = cv2.GaussianBlur(lab, (0, 0), scale)
    strength = np.zeros(lab.shape[:2], np.float32)
    for radius in (3, 8, 16):
        surround = cv2.GaussianBlur(lab, (0, 0), radius * scale)
        strength += np.linalg.norm(detail - surround, axis=2)
    strength = cv2.GaussianBlur(strength, (0, 0), 4 * scale)
    # Keep near-uniform images quiet instead of magnifying compression noise.
    peak = max(30, float(np.percentile(strength, 99.5)))
    intensity = np.clip(strength * (255 / peak), 0, 255).astype(np.uint8)
    colors = cv2.applyColorMap(intensity, cv2.COLORMAP_INFERNO)
    overlay = np.dstack((colors, intensity * .76)).astype(np.uint8)
    return cv2.imencode(".png", overlay)[1].tobytes()
