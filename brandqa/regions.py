"""OCR region detection and measurements in original-image coordinates."""
from __future__ import annotations

import math
import os
import io
import csv
import shutil
import subprocess
import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


@dataclass
class Region:
    id: str
    text: str
    confidence: float
    polygon: list[list[int]]
    box: list[int]
    height_px: int
    relative_height: float
    edge_margin_px: int
    preview_height_px: float
    source: str = 'ocr'

    def to_dict(self):
        return asdict(self)


def focus_preview(layout, regions, roles=()):
    """Keep all OCR measurements, flag only likely decision copy at feed size."""
    cited = {key for role in roles if role.get('role') in ('hook','cta','proof')
             for key in role.get('evidence_ids', [])}
    terms = re.compile(r"₹|[$€£]\s*\d|\d\s*%\s*off|\b(?:shop now|buy now|order now|learn more|sign up|subscribe|use code|promo code|valid until|valid till|expires|offer ends|terms apply|t&c|warning|disclaimer|conditions apply|mandatory)\b", re.I)
    key = [r for r in regions if r.confidence >= .8 and (r.id in cited or terms.search(r.text))]
    layout['key_copy_regions'] = [r.id for r in key]
    layout['small_preview_regions'] = [r.id for r in key if r.preview_height_px < 6]
    layout['note'] = 'Only likely key messages and terms below 6 px are highlighted for review. OCR height is an estimate. All detected text remains available.'


def create_tesseract():
    executable = shutil.which('tesseract')
    if not executable and os.name == 'nt':
        candidate = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Tesseract-OCR' / 'tesseract.exe'
        if candidate.is_file():
            executable = str(candidate)
    return TesseractOCR(executable) if executable else None


def create_ocr():
    tesseract = create_tesseract()
    if tesseract:
        return tesseract
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(Path(__file__).resolve().parent.parent / "data" / "paddle"))
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    from paddleocr import PaddleOCR
    return PaddleOCR(lang="en", enable_mkldnn=True, cpu_threads=4, use_doc_orientation_classify=False,
                     use_doc_unwarping=False, use_textline_orientation=False)


class TesseractOCR:
    def __init__(self, executable, page_segmentation=11):
        self.executable = executable
        self.page_segmentation = page_segmentation

    def predict(self, bgr):
        image = Image.fromarray(bgr[:, :, ::-1])
        image.thumbnail((1800, 1800))
        buf = io.BytesIO()
        image.save(buf, format='PNG')
        env = {**os.environ, 'OMP_THREAD_LIMIT': '1'}
        result = subprocess.run([self.executable, 'stdin', 'stdout', '-l', 'eng', '--psm', str(self.page_segmentation), 'tsv'],
                                input=buf.getvalue(), capture_output=True, timeout=60, env=env,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        if result.returncode:
            raise ValueError('Tesseract OCR failed.')
        lines = {}
        sx, sy = bgr.shape[1] / image.width, bgr.shape[0] / image.height
        # Tesseract writes literal quotes in its TSV text field, not CSV quoting.
        for row in csv.DictReader(io.StringIO(result.stdout.decode('utf-8', errors='replace')), delimiter='\t', quoting=csv.QUOTE_NONE):
            text = row['text'].strip()
            confidence = float(row['conf'])
            if not text or confidence < 0:
                continue
            key = tuple(row[k] for k in ('page_num', 'block_num', 'par_num', 'line_num'))
            left, top, width, height = (int(row[k]) for k in ('left', 'top', 'width', 'height'))
            lines.setdefault(key, []).append((text, confidence, left, top, left+width, top+height))
        texts, scores, polygons = [], [], []
        for words in lines.values():
            x0 = round(min(w[2] for w in words)*sx); y0 = round(min(w[3] for w in words)*sy)
            x1 = round(max(w[4] for w in words)*sx); y1 = round(max(w[5] for w in words)*sy)
            texts.append(' '.join(w[0] for w in words)); scores.append(sum(w[1] for w in words)/len(words)/100)
            polygons.append([[x0,y0],[x1,y0],[x1,y1],[x0,y1]])
        return [{'rec_texts': texts, 'rec_scores': scores, 'rec_polys': polygons}]


def regions_from_result(result, image: Image.Image, preview_width: int):
    data = result.json if hasattr(result, "json") else result
    if callable(data):
        data = data()
    data = data.get("res", data)
    texts = data.get("rec_texts", [])
    scores = data.get("rec_scores", [])
    polygons = data.get("rec_polys", [])
    if not (len(texts) == len(scores) == len(polygons)):
        raise ValueError("OCR returned mismatched text, confidence, and polygon counts.")
    regions = []
    for text, score, polygon in zip(texts, scores, polygons):
        points = [[max(0, min(image.width, int(p[0]))), max(0, min(image.height, int(p[1])))] for p in polygon]
        if len(points) < 3 or not math.isfinite(float(score)):
            continue
        x0, y0 = min(p[0] for p in points), min(p[1] for p in points)
        x1, y1 = max(p[0] for p in points), max(p[1] for p in points)
        if x1 <= x0 or y1 <= y0:
            continue
        regions.append(Region(id=f"T{len(regions)+1}", text=str(text), confidence=round(float(score), 4),
                              polygon=points, box=[x0, y0, x1, y1], height_px=y1-y0,
                              relative_height=round((y1-y0)/image.height, 4),
                              edge_margin_px=min(x0, y0, image.width-x1, image.height-y1),
                              preview_height_px=round((y1-y0)*preview_width/image.width, 1)))
    return regions


def detect_text(image, preview_width, engine):
    # Paddle expects OpenCV BGR arrays; all coordinates refer to the normalized image.
    result = engine.predict(np.asarray(image)[:, :, ::-1].copy())
    return regions_from_result(result[0], image, preview_width) if result else []


def find_text_phrase(phrase, regions, min_confidence=.8):
    """Find a word sequence within a line or spatially adjacent lines."""
    def words(text):
        return re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', text).casefold())
    wanted = words(phrase)
    if not wanted:
        return []
    items = [r for r in regions if r.confidence >= min_confidence and r.text.strip()]
    def contains(parts):
        sequence = words(' '.join(r.text for r in parts))
        return any(sequence[i:i+len(wanted)] == wanted for i in range(len(sequence)-len(wanted)+1))
    def nearby(a, b):
        if not getattr(a,'box',None) or not getattr(b,'box',None):
            return False
        ax0,ay0,ax1,ay1 = a.box; bx0,by0,bx1,by1 = b.box
        h = max(ay1-ay0, by1-by0, 1)
        overlap = min(ax1,bx1)-max(ax0,bx0)
        narrower_width = min(ax1-ax0,bx1-bx0)
        gap = by0-ay1
        # Closely stacked centered or right-aligned lines may have staggered starts.
        same_column = abs(ax0-bx0) <= h or overlap >= .5*narrower_width or (
            overlap >= .35*narrower_width and 0 <= gap <= .6*h)
        return same_column and by0 >= ay0 and -h*.3 <= gap <= 2*h
    for start, region in enumerate(items):
        paths = [[region]]
        for _ in range(4):
            if not paths:
                break
            for path in paths:
                if contains(path):
                    return [r.id for r in path]
            expanded = []
            for path in paths:
                last = path[-1]
                candidates = [r for r in items if r not in path and nearby(last,r)]
                if not getattr(last,'box',None):
                    index = items.index(last)
                    candidates = items[index+1:index+2]
                if candidates and getattr(last,'box',None):
                    candidates.sort(key=lambda r:(r.box[1]-last.box[3],abs(r.box[0]-last.box[0])))
                expanded.extend([*path,r] for r in candidates[:2])
            paths = expanded
    return []


def crop_region(image, region, padding=0.15):
    x0, y0, x1, y1 = region.box
    dx, dy = max(8, round((x1-x0)*padding)), max(8, round((y1-y0)*padding))
    bounds = [max(0, x0-dx), max(0, y0-dy), min(image.width, x1+dx), min(image.height, y1+dy)]
    return image.crop(tuple(bounds)), bounds


def annotate(image, regions):
    marked = image.copy()
    draw = ImageDraw.Draw(marked)
    for region in regions:
        draw.line([tuple(p) for p in region.polygon] + [tuple(region.polygon[0])], fill="red", width=max(2, image.width//600))
        draw.text((region.box[0], max(0, region.box[1]-14)), region.id, fill="red", stroke_width=1, stroke_fill="white")
    return marked


def measurements(image, regions):
    import cv2
    from .contrast import estimate_text_contrast, estimate_text_color
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    # Normalize the measurement scale. This is an edge-content indicator, not a blur diagnosis.
    scale = min(1.0, 1024 / max(image.size))
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mask = np.zeros(gray.shape, dtype=np.uint8)
    per_region = []
    for region in regions:
        points = np.array([[round(x*scale), round(y*scale)] for x, y in region.polygon], dtype=np.int32)
        cv2.fillPoly(mask, [points], 1)
        x0, y0, x1, y1 = region.box
        x0, y0 = int(x0*scale), int(y0*scale)
        x1, y1 = max(x0+1, min(gray.shape[1], int(math.ceil(x1*scale)))), max(y0+1, min(gray.shape[0], int(math.ceil(y1*scale))))
        area = gray[y0:y1, x0:x1]
        edges = cv2.Canny(area, 100, 200) if area.size else np.zeros((1, 1), dtype=np.uint8)
        per_region.append({"region_id": region.id, "box_width_px": region.box[2]-region.box[0],
                           "box_height_px": region.height_px,
                           "center_normalized": [round((region.box[0]+region.box[2])/(2*image.width), 4),
                                                 round((region.box[1]+region.box[3])/(2*image.height), 4)],
                           "nearest_edge_fraction": round(region.edge_margin_px/min(image.size), 4),
                           "edge_density_in_box": round(float(np.mean(edges > 0)), 4),
                           "preview_height_px": region.preview_height_px,
                           "contrast": estimate_text_contrast(image, region),
                           "text_color": estimate_text_color(image, region)})
    pairs = []
    for i, a in enumerate(regions):
        for b in regions[i+1:]:
            dx = max(a.box[0]-b.box[2], b.box[0]-a.box[2], 0)
            dy = max(a.box[1]-b.box[3], b.box[1]-a.box[3], 0)
            pairs.append({"regions": [a.id, b.id], "box_gap_px": round(math.hypot(dx, dy), 1),
                          "left_alignment_delta_px": abs(a.box[0]-b.box[0])})
    confident = [r for r in regions if r.confidence >= .8]
    heights = [r.preview_height_px for r in confident]
    aligned = [[a.id, b.id] for i, a in enumerate(confident) for b in confident[i+1:]
               if abs(a.box[0]-b.box[0]) <= image.width*.02 and (a.box[3] <= b.box[1] or b.box[3] <= a.box[1])]
    layout = {
        'confident_text_regions': len(confident),
        'detected_words': sum(len(r.text.split()) for r in confident),
        'largest_text_region': max(confident, key=lambda r:r.height_px).id if confident else None,

        'median_preview_text_height_px': round(float(np.median(heights)), 1) if heights else None,
        'left_aligned_pairs': aligned[:30],

    }
    focus_preview(layout, regions)
    return {"laplacian_variance": round(sharpness, 2), "measurement_width": int(gray.shape[1]),
            "text_region_count": len(regions), "text_polygon_coverage_fraction": round(float(mask.mean()), 4),
            "regions": per_region, "region_pairs": pairs, "layout": layout,
            "note": "Coverage is detected polygon area, not ink. Edge density and Laplacian are proxies. Contrast is a raster estimate where separation is possible, not a compliance test."}
