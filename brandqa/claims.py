"""Conservative verification of visible nutrition amounts against a product source."""

from datetime import datetime, timezone
from decimal import Decimal
import os
import re
from urllib.parse import parse_qs, urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .landing_audit import FIRECRAWL_URL, public_url

NUTRIENT = r'protein|creatine(?: monohydrate)?|bcaas?|(?:l[- ]?)?glutamine'
AMOUNT = r'(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mg|kg|g)\b'
SERVING = re.compile(r'\bper\s+(?:(?:\d+(?:\.\d+)?)\s*g\s+)?(?:serving|serve|scoop)\b', re.I)
OTHER_BASIS = re.compile(r'\bper\s+(?:\d+(?:\.\d+)?\s*(?:mg|g|kg)\b(?!\s+(?:serve|serving|scoop)\b)|pack\b|container\b|day\b)', re.I)
PACK_SIZE = re.compile(r'\b(\d+(?:\.\d+)?)\s*(kg|lbs?)\b', re.I)
LINKED_AMOUNT = re.compile(rf'(?<![\w.,]){AMOUNT}\s*(?P<after>{NUTRIENT})\b|\b(?P<before>{NUTRIENT})\s*[:|]?\s*(?<![\w.,])(?P<v2>\d+(?:\.\d+)?)\s*(?P<u2>mg|kg|g)\b', re.I)


class ClaimCheckRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    image_index: int = Field(default=0, ge=0, le=19)
    source_url: str = Field(default='', max_length=2048)

    @field_validator('source_url')
    @classmethod
    def check_url(cls, value):
        return public_url(value) if value.strip() else ''


def words(value):
    return ' '.join(re.findall(r'[a-z0-9]+', value.casefold()))


def contains(text, phrase):
    target = words(phrase)
    return bool(target and f' {target} ' in f' {words(text)} ')


def nutrient_name(value):
    name = words(value)
    return {'bcaa':'BCAA', 'bcaas':'BCAA', 'l glutamine':'glutamine', 'lglutamine':'glutamine',
            'creatine monohydrate':'creatine'}.get(name, name)


def linked_values(text):
    for match in LINKED_AMOUNT.finditer(text):
        yield (nutrient_name(match['after'] or match['before']), match['value'] or match['v2'],
               (match['unit'] or match['u2']).lower())


def read_claims(regions):
    claims = []
    visible = [r for r in regions if r.get('confidence', 0) >= .75 and len(r.get('box', [])) == 4]
    amounts = [(r, m) for r in visible if (m := re.fullmatch(AMOUNT, r['text'].strip(), re.I))]
    for region in visible:
        text = region['text'].strip()
        for clause in text.split(';'):
            for nutrient, value, unit in linked_values(clause):
                if unit == 'kg' and not SERVING.search(clause):
                    continue
                claims.append({'nutrient': nutrient, 'value': value, 'unit': unit, 'text': clause.strip(),
                               'basis': 'per serving' if SERVING.search(clause) and not OTHER_BASIS.search(clause) else '',
                               'evidence_ids': [region['id']]})
        if not re.fullmatch(NUTRIENT, text, re.I):
            continue
        x0, y0, x1, _ = region['box']
        center = (x0 + x1) / 2
        nearby = []
        for amount, match in amounts:
            left, top, right, bottom = amount['box']
            height = max(1, bottom - top)
            overlap = min(right, x1) - max(left, x0)
            if overlap > 0 and -.35 * height <= y0 - bottom <= height:
                nearby.append((abs(center - (left + right) / 2), amount, match))
        # An ambiguous label must never borrow a neighboring number.
        if len(nearby) != 1:
            continue
        _, amount, match = nearby[0]
        top = amount['box'][1]
        height = max(1, amount['box'][3] - top)
        headings = [r for r in visible if SERVING.search(r['text']) and 0 <= top - r['box'][3] <= 2.5 * height]
        ids = [amount['id'], region['id'], *(r['id'] for r in headings[:1])]
        claims.append({'nutrient': nutrient_name(text), 'value': match['value'], 'unit': match['unit'].lower(),
                       'basis': 'per serving' if headings else '', 'evidence_ids': ids,
                       'text': f"{amount['text']} {text}"})
    return claims[:30]


def source_facts(markdown):
    """Use explicit serving columns or explicit per-serving product statements."""
    facts = {}
    serving_column = None
    for line in markdown.splitlines():
        clean = line.replace('**', '').strip()
        cells = [cell.strip() for cell in clean.strip('|').split('|')]
        if clean.startswith('|'):
            if any(SERVING.fullmatch(cell) for cell in cells):
                serving_column = next(i for i, cell in enumerate(cells) if SERVING.fullmatch(cell))
                continue
            if serving_column is not None and len(cells) > serving_column and re.fullmatch(NUTRIENT, cells[0].strip('†* '), re.I):
                match = re.fullmatch(AMOUNT, cells[serving_column], re.I)
                if match:
                    facts.setdefault(nutrient_name(cells[0].strip('†* ')), []).append((match['value'], match['unit'].lower(), clean[:500]))
            continue
        if clean:
            serving_column = None
        # Read short, explicit catalog bullets. Avoid prose comparisons and reviews.
        if clean.startswith('- ') and len(clean) <= 130 and SERVING.search(clean) and not OTHER_BASIS.search(clean) and not re.search(r'\b(?:typical|versus|other|vs)\b', clean, re.I):
            for nutrient, value, unit in linked_values(clean):
                facts.setdefault(nutrient, []).append((value, unit, clean[:500]))
    return facts


def variant_from_html(raw_html, variant_id):
    if not variant_id:
        return ''
    match = re.search(rf'"id"\s*:\s*"?{re.escape(variant_id)}"?(?!\d)\s*,\s*"title"\s*:\s*"([^"<>]{{1,100}})"', raw_html)
    if not match:
        return ''
    return match[1].replace(r'\/', '/').strip()


def matches_variant(text, variant):
    for part in variant.split('/'):
        count = re.search(r'\b\d+\s+servings?\b', part, re.I)
        pack = PACK_SIZE.search(part)
        if pack and not count and not re.search(rf'\b{re.escape(pack[1])}\s*{pack[2].lower().rstrip("s")}s?\b', text, re.I):
            return False
        if count and not contains(text, count[0]):
            return False
        flavor = PACK_SIZE.sub('', part)
        if count:
            flavor = flavor.replace(count[0], '')
        if words(flavor) and not contains(text, flavor):
            return False
    return bool(variant)


def capture_claim_source(url):
    key = os.getenv('FIRECRAWL_API_KEY', '').strip()
    if not key:
        return None
    try:
        response = httpx.post(FIRECRAWL_URL, timeout=33, headers={'Authorization': f'Bearer {key}'}, json={
            'url': url, 'formats': ['markdown', 'rawHtml'], 'onlyMainContent': True, 'timeout': 26000,
        })
        response.raise_for_status()
        payload = response.json()
        data = payload.get('data') or {}
        meta = data.get('metadata') or {}
        if not payload.get('success') or not data.get('markdown') or meta.get('statusCode', 200) != 200:
            return None
        final = public_url(meta.get('url') or meta.get('sourceURL') or url)
        variant = parse_qs(urlsplit(final).query).get('variant', [''])[0]
        requested_variant = parse_qs(urlsplit(url).query).get('variant', [''])[0]
        if requested_variant != variant or urlsplit(url).hostname != urlsplit(final).hostname:
            return None
        markdown = data['markdown'][:32000]
        heading = next((line[2:].strip() for line in markdown.splitlines() if line.startswith('# ')), '')
        return {'url': final, 'title': heading or str(meta.get('title') or '')[:160],
                'variant': variant_from_html(data.get('rawHtml') or '', variant),
                'facts': source_facts(markdown), 'captured_at': datetime.now(timezone.utc).isoformat()}
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return None


def grams(value, unit):
    return Decimal(value.replace(',', '.')) * {'mg': Decimal('.001'), 'g': Decimal(1), 'kg': Decimal(1000)}[unit]


def verify_claims(regions, url, source):
    claims = read_claims(regions)
    visible_text = ' '.join(r['text'] for r in regions if r.get('confidence', 0) >= .75)
    original_title = (source or {}).get('title', '').split(' - ')[0]
    title = words(original_title)
    # Check the product name in the artwork. Some packs drop the generic "fermented" descriptor.
    title = re.sub(r'^fermented\s+|\s+\d+\s*(?:kg|lb|lbs|g)\b.*$|(?<=whey) protein$', '', title)
    variant = (source or {}).get('variant', '')
    reason = ''
    if not url:
        reason = 'Add the official product URL for the exact variant shown.'
    elif not source:
        reason = 'The product page could not be read or redirected away from the requested variant.'
    elif len(title.split()) < 2 or not contains(visible_text, title):
        reason = 'The product name on the source could not be matched to the artwork.'
    elif not matches_variant(visible_text, variant) or (PACK_SIZE.search(original_title) and not matches_variant(visible_text, PACK_SIZE.search(original_title)[0])):
        reason = 'The source variant could not be matched to the artwork.'
    for claim in claims:
        row_reason = reason
        quote = ''
        status = 'needs_review'
        if not row_reason:
            facts = source['facts'].get(claim['nutrient'], [])
            values = {grams(value, unit) for value, unit, _ in facts}
            if len(values) != 1:
                row_reason = 'The product page lacks one clear per-serving value for this nutrient.'
            else:
                value, unit, quote = facts[0]
                if not claim['basis']:
                    row_reason = 'The artwork does not clearly state the serving basis. Confirm it before approving the claim.'
                else:
                    matches = grams(claim['value'], claim['unit']) == grams(value, unit)
                    status = 'verified' if matches else 'mismatch'
                    row_reason = (f'Matches the published value of {value} {unit} per serving.' if matches
                                  else f'Check the approved label and replace the artwork amount with {value} {unit} per serving if confirmed.')
        claim.update(status=status, reason=row_reason, source_quote=quote)
    state = ('mismatch' if any(c['status'] == 'mismatch' for c in claims) else
             'verified' if claims and all(c['status'] == 'verified' for c in claims) else 'needs_review')
    return {'status': state, 'source_url': (source or {}).get('url', url), 'source_variant': variant,
            'captured_at': (source or {}).get('captured_at'),
            'reason': reason or ('No supported nutrition amount could be read from the artwork.' if not claims else ''),
            'claims': claims}
