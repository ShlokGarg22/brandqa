"""Conservative checks for explicit white/black text claims tied to OCR regions."""
import re
from .contrast import estimate_text_color


def check_color_claim(claim, image, regions, evidence_ids=None):
    text = ' '.join(str(claim.get(k, '')) for k in ('observation', 'evidence', 'reason'))
    patterns = [r'\b(white|black)\s+(?:colored\s+)?(?:text|lettering|type|font|headline)\b',
                r'\b(?:text|lettering|line|headline)\s+(?:is|are|appears?)\s+(white|black)\b']
    colors = {m.group(1).lower() for p in patterns for m in re.finditer(p, text, re.I)}
    if len(colors) != 1:
        return None
    explicit = set(evidence_ids or [])
    candidates = [r for r in regions if r.id in explicit]
    if not candidates:
        folded = ' '.join(text.casefold().split())
        candidates = [r for r in regions if len(r.text.strip()) >= 6 and ' '.join(r.text.casefold().split()) in folded]
    if len(candidates) != 1:
        return {'status':'unavailable', 'reason':'Could not uniquely link the text-color claim to one OCR region.'}
    region = candidates[0]
    estimate = estimate_text_color(image, region)
    result = {'region_id':region.id, 'region_text':region.text, 'claimed_color':next(iter(colors)), 'measurement':estimate}
    if estimate['status'] != 'estimated':
        return {**result, 'status':'unavailable', 'reason':'The OCR region did not yield a reliable tone estimate; inspect the crop.'}
    expected = 'light' if result['claimed_color'] == 'white' else 'dark'
    result['status'] = 'consistent' if estimate['text_tone'] == expected else 'conflict'
    result['reason'] = ('Pixel estimate conflicts with the stated text color; inspect the crop.' if result['status'] == 'conflict'
                        else 'Pixel estimate is consistent with the claimed broad tone; inspect the crop.')
    return result


def check_recommendation(finding, measurements):
    """Flag contrast-increase advice where all cited text estimates already show strong separation."""
    recommendation = finding.get('recommendation', '')
    if not re.search(r'\b(?:increase|boost|improve|raise|enhance)\b.{0,40}\bcontrast\b', recommendation, re.I):
        return None
    cited = [ref for ref in finding.get('evidence_ids', []) if re.fullmatch(r'T\d+', ref)]
    if not cited:
        return None
    values = {entry['region_id']: entry.get('text_color', {}) for entry in measurements.get('regions', [])}
    if all(values.get(ref, {}).get('status') == 'estimated' and values[ref].get('estimated_ratio', 0) >= 7 for ref in cited):
        return {'status':'needs_review', 'reason':'The cited text already has a strong estimated pixel separation. Verify the concern before recommending higher contrast; this is not an accessibility compliance result.', 'region_ids':cited}
    return None
