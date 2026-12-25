"""Conservative raster contrast estimation for OCR regions.

This estimates colors from pixels; it is not an accessibility conformance test.
"""
import cv2
import numpy as np


def relative_luminance(rgb):
    values = np.asarray(rgb, dtype=np.float64) / 255.0
    linear = np.where(values <= 0.04045, values / 12.92, ((values + 0.055) / 1.055) ** 2.4)
    return float(np.dot(linear, [0.2126, 0.7152, 0.0722]))


def contrast_ratio(first, second):
    a, b = sorted((relative_luminance(first), relative_luminance(second)))
    return (b + 0.05) / (a + 0.05)


def estimate_text_contrast(image, region):
    """Find a flat background around the box and a consistent inside-box text color."""
    rgb = np.asarray(image.convert("RGB"))
    height, width = rgb.shape[:2]
    x0, y0, x1, y1 = region.box
    pad = max(3, min(20, round((y1-y0)*0.25)))
    bx0, by0, bx1, by1 = max(0, x0-pad), max(0, y0-pad), min(width, x1+pad), min(height, y1+pad)
    if x1-x0 < 8 or y1-y0 < 8 or bx0 == x0 or by0 == y0 or bx1 == x1 or by1 == y1:
        return {"status": "unavailable", "reason": "Text region too small or insufficient background around its edges."}
    crop = rgb[by0:by1, bx0:bx1]
    ring = np.ones(crop.shape[:2], dtype=bool)
    ring[y0-by0:y1-by0, x0-bx0:x1-bx0] = False
    border_pixels = crop[ring].astype(np.float32)
    background = np.median(border_pixels, axis=0)
    border_distance = np.linalg.norm(border_pixels-background, axis=1)
    if np.percentile(border_distance, 90) > 22:
        return {"status": "unavailable", "reason": "Background around the text is not sufficiently uniform."}
    inside = rgb[y0:y1, x0:x1].astype(np.float32)
    distance = np.linalg.norm(inside-background, axis=2)
    foreground = inside[distance > 30]
    if len(foreground) < max(12, inside.shape[0]*inside.shape[1]*0.015):
        return {"status": "unavailable", "reason": "Could not reliably separate text from its background."}
    # Samples near the most distant color reduce anti-alias blending.
    candidates = inside[distance >= max(30, np.percentile(distance[distance > 30], 75))]
    text_color = np.median(candidates, axis=0)
    deviations = np.linalg.norm(candidates-text_color, axis=1)
    if np.percentile(deviations, 90) > 35:
        return {"status": "unavailable", "reason": "Foreground colors are too varied for a reliable estimate."}
    text_rgb = [int(round(x)) for x in text_color]
    bg_rgb = [int(round(x)) for x in background]
    return {"status": "estimated", "ratio": round(contrast_ratio(text_rgb, bg_rgb), 2),
            "text_rgb_estimate": text_rgb, "background_rgb_estimate": bg_rgb,
            "method": "uniform surrounding background and dominant contrasting pixels",
            "caveat": "Estimated from raster pixels; the foreground may contain graphics. Review crop. Not a WCAG compliance result."}


def estimate_text_color(image, region):
    """Estimate broad text/background tones inside a high-confidence OCR box.

    This deliberately abstains on dense text, busy regions and ambiguous tones.
    An OCR box may include non-text pixels, so the result is a review hint only.
    """
    unavailable = lambda reason: {'status':'unavailable', 'reason':reason}
    if region.confidence < .8:
        return unavailable('OCR confidence is too low for a text-color estimate.')
    x0, y0, x1, y1 = region.box
    if x0 < 0 or y0 < 0 or x1 > image.width or y1 > image.height or x1-x0 < 20 or y1-y0 < 10:
        return unavailable('Text region is too small or outside the image.')
    pixels = np.asarray(image.convert('RGB'))[y0:y1, x0:x1].reshape(-1, 3).astype(np.float32)
    background = np.median(pixels, axis=0)
    distance = np.linalg.norm(pixels - background, axis=1)
    if np.percentile(distance, 70) > 28:
        return unavailable('The OCR box does not have a sufficiently uniform background.')
    foreground = pixels[distance > 60]
    if not .015 <= len(foreground) / len(pixels) <= .3:
        return unavailable('Could not separate a plausible amount of text from the background.')
    gray_bg = relative_luminance(background)
    channels = foreground.astype(np.float64) / 255.0
    linear = np.where(channels <= .04045, channels / 12.92, ((channels + .055) / 1.055) ** 2.4)
    lum = linear @ np.array([.2126, .7152, .0722])
    if gray_bg >= .55:
        candidates = foreground[lum <= .20]
    elif gray_bg <= .12:
        candidates = foreground[lum >= .55]
    else:
        return unavailable('The background tone is ambiguous.')
    if len(candidates) < max(12, len(pixels)*.01) or len(candidates) / len(foreground) < .6:
        return unavailable('Foreground pixels do not show a consistent light or dark tone.')
    color = np.median(candidates, axis=0)
    if np.percentile(np.linalg.norm(candidates-color, axis=1), 90) > 170:
        return unavailable('Foreground pixels have too much color variation.')
    text_rgb = [int(round(x)) for x in color]; bg_rgb = [int(round(x)) for x in background]
    return {'status':'estimated', 'text_tone':'dark' if relative_luminance(color) <= .20 else 'light',
            'background_tone':'light' if gray_bg >= .55 else 'dark',
            'text_rgb_estimate':text_rgb, 'background_rgb_estimate':bg_rgb,
            'estimated_ratio':round(contrast_ratio(text_rgb, bg_rgb), 2),
            'reason':'Estimated from pixels in the OCR region; foreground may contain graphics or antialiasing. Review the crop.'}
