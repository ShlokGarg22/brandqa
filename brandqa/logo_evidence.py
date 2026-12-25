"""Locate visual candidates for an approved logo using local template matching."""
import base64
import io
from PIL import Image
import cv2
import numpy as np


def refine_match(gray, template, candidates):
    """Refine promising scales and positions in their native-resolution neighborhoods."""
    best = (-1.0, None, None)
    for coarse_score, box, _ in sorted(candidates, reverse=True)[:5]:
        x, y, right, bottom = box
        width = right - x
        radius = max(8, round(width * .15))
        x0, y0 = max(0, x-radius), max(0, y-radius)
        x1, y1 = min(gray.shape[1], right+radius), min(gray.shape[0], bottom+radius)
        search = gray[y0:y1, x0:x1]
        for w in range(max(20, round(width*.90)), round(width*1.10)+1, max(1, width//80)):
            h = round(w*template.shape[0]/template.shape[1])
            if h < 20 or h > search.shape[0] or w > search.shape[1]:
                continue
            resized = cv2.resize(template, (w, h), interpolation=cv2.INTER_AREA)
            scores = cv2.matchTemplate(search, resized, cv2.TM_CCOEFF_NORMED)
            lo, hi, lo_xy, hi_xy = cv2.minMaxLoc(scores)
            score, xy, polarity = (hi, hi_xy, 'light') if hi >= -lo else (-lo, lo_xy, 'dark')
            if score > best[0]:
                best = (score, (x0+xy[0], y0+xy[1], x0+xy[0]+w, y0+xy[1]+h), polarity)
    return best


def inspect_candidate(rgb, template, box, polarity):
    x0, y0, x1, y1 = box
    h, w = y1-y0, x1-x0
    crop = rgb[y0:y1, x0:x1]
    resized = cv2.resize(template, (w, h), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    expected = resized >= .5
    _, threshold = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    observed = (threshold > 0) if polarity == 'light' else (threshold == 0)
    intersection = np.count_nonzero(expected & observed)
    union = np.count_nonzero(expected | observed)
    overlap = intersection / max(1, union)
    completeness = intersection / max(1, np.count_nonzero(expected))
    # Use the negative space inside the reference to estimate its local background.
    bg_pixels = crop[resized < .1]
    background = np.median(bg_pixels, axis=0) if len(bg_pixels) else np.median(crop.reshape(-1, 3), axis=0)
    margin = min(x0, y0, rgb.shape[1]-x1, rgb.shape[0]-y1)
    pad = h
    left, top = max(0, x0-pad), max(0, y0-pad)
    right, bottom = min(rgb.shape[1], x1+pad), min(rgb.shape[0], y1+pad)
    ring = rgb[top:bottom, left:right]
    delta = np.linalg.norm(ring.astype(np.float32)-background, axis=2)
    outside = np.ones(delta.shape, dtype=bool)
    outside[y0-top:y1-top, x0-left:x1-left] = False
    features = (delta > 45) & outside
    # Ignore isolated antialiasing or JPEG noise; retain connected visual structures.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(features.astype(np.uint8))
    substantial = np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= max(3, round(h*h*.002)))+1
    ys, xs = np.where(np.isin(labels, substantial)) if n > 1 else ([], [])
    if len(xs):
        dx = np.maximum(np.maximum(x0-(xs+left), xs+left-x1+1), 0)
        dy = np.maximum(np.maximum(y0-(ys+top), ys+top-y1+1), 0)
        feature_distance = float(np.min(np.maximum(dx,dy)))
    else:
        feature_distance = float(h)
    return {'shape_overlap': round(float(overlap), 3), 'foreground_recall': round(float(completeness), 3),
            'clear_space': {'edge_margin_logo_heights': round(margin/h, 2),
                            'visible_clearance_logo_heights': round(min(margin, feature_distance)/h, 2),
                            'checked_radius_logo_heights': 1,
                            'method': 'Nearby connected pixels differing from the local logo background; approximate, limited to one logo height.'},
            'foreground': resized > .85}


def locate_logo(image, reference):
    unavailable = lambda reason: {'status':'unavailable', 'reason':reason}
    if not reference:
        return unavailable('No approved reference supplied.')
    try:
        with Image.open(io.BytesIO(base64.b64decode(reference.split(',', 1)[1], validate=True))) as source:
            rgba = source.convert('RGBA')
            rgba.thumbnail((800, 800))
        pixels = np.asarray(rgba)
        rgb = pixels[:, :, :3]
        alpha = pixels[:, :, 3]
        if alpha.min() < 64:
            mask = alpha > 128
        else:
            border = np.concatenate((rgb[0], rgb[-1], rgb[:,0], rgb[:,-1]))
            background = np.median(border, axis=0)
            mask = np.linalg.norm(rgb.astype(float)-background, axis=2) > 35
        ys, xs = np.where(mask)
        if len(xs) < 40:
            return unavailable('The reference has too little separable artwork.')
        x0,x1,y0,y1 = xs.min(),xs.max()+1,ys.min(),ys.max()+1
        template = mask[y0:y1,x0:x1].astype(np.float32)
        reference_rgb = rgb[y0:y1,x0:x1]
        if min(template.shape) < 8 or not .04 < template.mean() < .88:
            return unavailable('The supplied reference cannot be separated from its background reliably.')
        work = image.copy()
        work.thumbnail((900,900))
        gray = cv2.cvtColor(np.asarray(work.convert('RGB')), cv2.COLOR_RGB2GRAY).astype(np.float32)
        # Use shape intensity and both polarities to allow contrasting approved variants.
        # Candidate matching never proves authenticity or approved color.
        max_w = min(work.width, int(work.height * template.shape[1] / template.shape[0]), int(work.width*.85))
        min_w = max(30, int(work.width*.025))
        if max_w < min_w:
            return unavailable('Image is too small for the reference.')
        candidates = []
        widths = np.unique(np.geomspace(min_w,max_w,55).astype(int))
        for width in widths:
            h = round(width * template.shape[0] / template.shape[1])
            # Tiny templates often match unrelated type or texture. Abstain on
            # candidates too small to resolve the artwork's structure.
            if h < 20 or h > work.height:
                continue
            resized = cv2.resize(template,(int(width),h),interpolation=cv2.INTER_AREA)
            if resized.std() < .02:
                continue
            scores = cv2.matchTemplate(gray,resized,cv2.TM_CCOEFF_NORMED)
            lo,hi,lo_xy,hi_xy = cv2.minMaxLoc(scores)
            score,xy,polarity = (hi,hi_xy,'light') if hi >= -lo else (-lo,lo_xy,'dark')
            candidates.append((score, (xy[0],xy[1],xy[0]+int(width),xy[1]+h),polarity))
        if not candidates:
            return unavailable('The artwork is too small to resolve.')
        native = image.copy()
        native.thumbnail((1800, 1800))
        native_rgb = np.asarray(native.convert('RGB'))
        native_gray = cv2.cvtColor(native_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        sx, sy = native.width/work.width, native.height/work.height
        native_candidates = [(score, tuple(round(v*(sx if i%2==0 else sy)) for i,v in enumerate(box)), polarity)
                             for score, box, polarity in candidates]
        score, box, polarity = refine_match(native_gray, template, native_candidates)
        if box is None or score < .78:
            return {'status':'no_reliable_match','similarity':round(max(0,score),3),'reason':'No sufficiently strong template candidate was found. The logo may be resized, cropped, altered, a different variant, or absent.'}
        sx,sy = image.width/native.width,image.height/native.height
        original_box = [round(box[0]*sx),round(box[1]*sy),round(box[2]*sx),round(box[3]*sy)]
        crop = native_rgb[box[1]:box[3],box[0]:box[2]]
        inspection = inspect_candidate(native_rgb, template, box, polarity)
        foreground = inspection.pop('foreground')
        reference_crop = cv2.resize(reference_rgb, (crop.shape[1],crop.shape[0]), interpolation=cv2.INTER_AREA)
        core = foreground & (cv2.resize(template, (crop.shape[1],crop.shape[0]), interpolation=cv2.INTER_AREA) > .95)
        if core.any():
            differences = np.linalg.norm(crop[core].astype(np.float32)-reference_crop[core], axis=1)
            inspection['reference_color_agreement'] = round(float(np.mean(differences <= 75)), 3)
        else:
            inspection['reference_color_agreement'] = None
        palette = []
        if np.count_nonzero(foreground):
            values = crop[foreground]
            quantized = Image.fromarray(values.reshape(-1,1,3)).quantize(colors=3)
            table = quantized.getpalette()
            palette = [{'hex':'#%02x%02x%02x'%tuple(table[3*i:3*i+3]),'fraction':round(n/len(values),3)}
                       for n,i in sorted(quantized.getcolors() or [],reverse=True)]
        strong = score >= .90 and inspection['shape_overlap'] >= .78 and inspection['foreground_recall'] >= .85
        return {'status':'candidate','id':'L1','box':original_box,'similarity':round(score,3),
                **inspection, 'match_quality':'strong' if strong else 'partial_or_uncertain',
                'foreground_palette':palette,'polarity':polarity,'reason':'Native-resolution reference shape and foreground overlap measured locally. Review the full lockup and permitted colors; a candidate alone does not establish compliance.'}
    except (ValueError, OSError, IndexError, cv2.error):
        return unavailable('Could not compare the reference image safely.')
