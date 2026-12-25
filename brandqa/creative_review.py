"""Reusable creative evidence for the image and competitor reviews."""

import re

from .regions import find_text_phrase

CTA = re.compile(r'^(?:shop|buy|order|download|register|subscribe|sign up|learn more|explore|view|book|try|join|get started)\b', re.I)
PROOF = re.compile(r'\b\d+(?:\.\d+)?\s*(?:%|mg\b|g\b|stars?\b|reviews?\b)', re.I)


def creative_review(image):
    regions = [r for r in image.get('regions', []) if r.get('confidence', 0) >= .8 and r.get('text', '').strip()]
    by_id = {r['id']: r for r in regions}
    analysis = image.get('analysis') or {}
    roles = {}
    for item in analysis.get('creative_roles', []):
        refs = item['evidence_ids']
        if item['role'] not in roles and refs and all(ref in by_id for ref in refs):
            roles[item['role']] = {'text': item['text'], 'evidence_ids': refs, 'source': 'image text'}

    size = image.get('image') or {}
    mobile_width = min(320, size.get('width') or 320)
    scale = mobile_width / (size.get('width') or mobile_width)

    def height(region):
        return round((region['box'][3] - region['box'][1]) * scale, 1)

    usable = [r for r in regions if len(r.get('box', [])) == 4 and re.search(r'[a-z]{2}', r['text'], re.I)]
    for role, pattern in (('cta', CTA), ('proof', PROOF)):
        options = [r for r in usable if pattern.search(r['text'].strip())]
        if role not in roles and options:
            chosen = max(options, key=height)
            roles[role] = {'text': chosen['text'], 'evidence_ids': [chosen['id']], 'source': 'image text'}
    # The height of a vertical word is not its letter size.
    horizontal = [r for r in usable if r['box'][2] - r['box'][0] > r['box'][3] - r['box'][1]]
    largest = max(horizontal, key=height, default=None)
    focal = {'text': largest['text'], 'evidence_ids': [largest['id']], 'preview_px': height(largest)} if largest else None
    measured = {r['region_id']: r for r in (image.get('measurements') or {}).get('regions', [])}
    candidates = []
    priority = list(dict.fromkeys(ref for role in ('cta', 'proof', 'hook', 'product') for ref in roles.get(role, {}).get('evidence_ids', [])))
    for ref in [*priority, *(r['id'] for r in sorted(usable, key=height) if r['id'] not in priority)]:
        region = by_id[ref]
        if region not in usable:
            continue
        contrast = measured.get(ref, {}).get('contrast') or {}
        if contrast.get('status') == 'estimated' and contrast.get('ratio', 5) < 3:
            candidates.append({'text': region['text'], 'evidence_ids': [ref], 'reason': f"Estimated contrast {contrast['ratio']:.1f}:1 at this text region.",
                               'edit': 'Increase text-to-background contrast or put the text on a solid background. Recheck this region in the mobile preview.'})
        elif height(region) < 12:
            candidates.append({'text': region['text'], 'evidence_ids': [ref], 'reason': f"Text box is about {height(region):g} px high at {mobile_width} px image width.",
                               'edit': 'Enlarge this text or move secondary copy out of the image. Recheck the same line in the mobile preview.'})
    return {'roles': roles, 'largest_text': focal, 'readability': candidates[0] if candidates else None,
            'preview_width': mobile_width}


def validate_roles(items, regions):
    """Keep one label per role when the quoted text can be located in cited OCR."""
    roles = []
    seen = set()
    for item in items:
        if item.role in seen or not item.text.strip():
            continue
        cited = [r for r in regions if r.id in item.evidence_ids]
        matched = find_text_phrase(item.text, cited)
        if matched and (item.role != 'cta' or CTA.search(item.text.strip())):
            roles.append({'role': item.role, 'text': item.text[:180], 'evidence_ids': matched})
            seen.add(item.role)
    return roles
