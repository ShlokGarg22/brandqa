"""Local image normalization and reproducible visual measurements."""
from __future__ import annotations

import hashlib
import io
from dataclasses import asdict, dataclass

from PIL import Image, ImageOps, UnidentifiedImageError
import numpy as np

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 40_000_000


@dataclass
class ImageReport:
    sha256: str
    width: int
    height: int
    format: str
    bytes: int
    aspect_ratio: float
    palette: list[dict]
    preview_width: int
    visual_fingerprint: dict
    limitations: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def analyze_image(data: bytes, preview_width: int = 360) -> tuple[ImageReport, Image.Image]:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Image must be between 1 byte and 20 MB.")
    if not 1 <= preview_width <= 4096:
        raise ValueError("Preview width must be between 1 and 4096 pixels.")
    try:
        with Image.open(io.BytesIO(data)) as source:
            fmt = source.format or "unknown"
            if fmt not in {"PNG", "JPEG", "WEBP"}:
                raise ValueError("Supported image formats: PNG, JPEG and WebP.")
            if source.width * source.height > MAX_PIXELS:
                raise ValueError("Image exceeds the 40 megapixel limit.")
            oriented = ImageOps.exif_transpose(source)
            rgba = oriented.convert("RGBA")
            background = Image.new("RGBA", rgba.size, "white")
            image = Image.alpha_composite(background, rgba).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The image cannot be decoded safely.") from exc

    sample = image.copy()
    sample.thumbnail((256, 256))
    quantized = sample.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    palette_data = quantized.getpalette()
    counts = sorted(quantized.getcolors() or [], reverse=True)
    total = sum(count for count, _ in counts)
    palette = []
    for count, index in counts:
        rgb = palette_data[index * 3:index * 3 + 3]
        palette.append({"hex": "#%02x%02x%02x" % tuple(rgb), "fraction": round(count / total, 4)})
    report = ImageReport(
        sha256=hashlib.sha256(data).hexdigest(), width=image.width, height=image.height,
        format=fmt, bytes=len(data), aspect_ratio=round(image.width / image.height, 4),
        palette=palette, preview_width=preview_width, visual_fingerprint=fingerprint(image),
        limitations=["Palette is approximate; transparent pixels are composited on white.",
                     "Preview size is assumed and does not establish human readability.",
                     "Brand compliance and audience suitability require external context."],
    )
    return report, image


def preview(image: Image.Image, width: int) -> Image.Image:
    height = max(1, round(image.height * width / image.width))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def fingerprint(image: Image.Image) -> dict:
    """Perceptual hash and small color thumbnail for approximate duplicate candidates."""
    import cv2
    gray = np.asarray(image.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=np.float32)
    dct = cv2.dct(gray)[:8, :8].flatten()[1:]
    bits = dct > np.median(dct)
    value = sum(int(bit) << i for i, bit in enumerate(bits))
    thumb = np.asarray(image.convert("RGB").resize((16, 16), Image.Resampling.LANCZOS), dtype=np.uint8)
    return {"phash": f"{value:016x}", "thumbnail_rgb": thumb.flatten().tolist()}


def compare(reports: list[ImageReport]) -> dict:
    seen: dict[str, list[int]] = {}
    for index, report in enumerate(reports):
        seen.setdefault(report.sha256, []).append(index + 1)
    near_duplicates = []
    for i, first in enumerate(reports):
        for j in range(i + 1, len(reports)):
            second = reports[j]
            if first.sha256 == second.sha256:
                continue
            aspect_difference = abs(first.aspect_ratio / second.aspect_ratio - 1)
            a, b = first.visual_fingerprint, second.visual_fingerprint
            hamming = (int(a["phash"], 16) ^ int(b["phash"], 16)).bit_count()
            rgb_a = np.asarray(a["thumbnail_rgb"], dtype=np.float32)
            rgb_b = np.asarray(b["thumbnail_rgb"], dtype=np.float32)
            color_difference = float(np.abs(rgb_a-rgb_b).mean())
            if aspect_difference <= 0.03 and hamming <= 8 and color_difference <= 12:
                near_duplicates.append({"images": [i+1, j+1], "phash_distance": hamming,
                                        "mean_rgb_difference": round(color_difference, 2),
                                        "aspect_difference_fraction": round(aspect_difference, 4),
                                        "status": "candidate_for_review"})
    return {"exact_duplicates": [v for v in seen.values() if len(v) > 1],
            "near_duplicate_candidates": near_duplicates,
            "dimensions": [{"image": i + 1, "width": r.width, "height": r.height,
                            "aspect_ratio": r.aspect_ratio, "palette": r.palette}
                           for i, r in enumerate(reports)],
            "note": "Near-duplicate thresholds are provisional. Candidates require review and may miss crops or edits. Differences are observations, not brand violations."}


def exact_set_comparison(comparison: dict, image_ids: list[str]) -> dict | None:
    """Return an authoritative comparison when every rendered image has the same digest."""
    if len(image_ids) < 2 or not any(len(group) == len(image_ids) for group in comparison.get('exact_duplicates', [])):
        return None
    return {
        'method': 'exact_duplicate',
        'batches': [{
            'summary': 'All selected rendered creatives have identical SHA-256 digests. No visual differences are present. OCR and source-document font evidence may differ between file formats.',
            'similarities': [], 'differences': [], 'batch_image_ids': image_ids,
        }],
        'limitation': 'Identical rendered image data establishes exact duplication. Original file metadata and extracted text may differ.',
    }
