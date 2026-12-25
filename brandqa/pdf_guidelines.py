"""Local, bounded PDF text extraction with reviewable, page-linked candidates."""
import hashlib
import re
from collections import Counter

from .brand import AREAS
from .pdf_creative import PDFIUM_LOCK

MAX_PDF_BYTES = 10_000_000
MAX_PAGES = 100
MAX_CHARS = 200_000
MAX_SCAN_PAGES = 6
PATTERNS = {
    'logo': r'\b(?:logo|logotype|wordmark|clear space)\b',
    'colors': r'\b(?:colou?r|palette|pantone|hex|rgb|cmyk)\b|#[0-9a-fA-F]{6}\b',
    'typography': r'\b(?:font|typography|typeface|sans.serif|serif)\b',
    'tone': r'\b(?:tone of voice|brand voice|tone|voice)\b',
    'required_wording': r'\b(?:must include|always include|required wording|required copy|mandatory text)\b',
    'prohibited_wording': r'\b(?:never use|do not use|prohibited|avoid using|must not)\b',
    'imagery': r'\b(?:imagery|photography|illustration|photographic style)\b',
    'composition': r'\b(?:layout|composition|spacing|alignment|margins)\b',
    'cta': r'\b(?:call to action|call-to-action|cta)\b',
}

FONT_ROLE = re.compile(r'^[A-Za-z][A-Za-z0-9 .&®™-]{2,100}$')
RGB_ROW = re.compile(r'^([A-Za-z][A-Za-z0-9 /-]{1,60}?)\s+(\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})(?=\s|$)')


def structured_candidates(lines, textpage, page):
    """Extract source-linked values from color rows and labeled font specimens."""
    candidates = []
    joined = ' '.join(lines)
    if re.search(r'\bRGB\b', joined, re.I):
        headings = []
        for line in lines:
            if re.match(r'^(primary|secondary|accent|core|supporting)\b.*\bcolou?rs?\b', line, re.I):
                match = textpage.search(line).get_next()
                if match:
                    x, y, _, _ = textpage.get_charbox(match[0])
                    headings.append((x, y, line.split()[0].lower()))
        for line in lines:
            match = RGB_ROW.match(line)
            if not match:
                continue
            name, *numbers = match.groups()
            rgb = tuple(map(int, numbers))
            if any(n > 255 for n in rgb):
                continue
            location = textpage.search(name).get_next()
            role = ''
            if location:
                x, y, _, _ = textpage.get_charbox(location[0])
                above = [(hy-y, label) for hx,hy,label in headings if hy > y and 0 <= x-hx <= 180]
                if above:
                    role = min(above)[1] + ' '
            hex_color = '#%02X%02X%02X' % rgb
            candidates.append({'area':'colors', 'page':page, 'kind':'color_table',
                'text':f'{name} is a {role}brand color: {hex_color} (RGB {rgb[0]}, {rgb[1]}, {rgb[2]}).',
                'excerpt':line})
    if re.search(r'\b(?:font|typeface|typography)\b', joined, re.I):
        for name, role in zip(lines, lines[1:]):
            if not FONT_ROLE.fullmatch(name) or not re.fullmatch(r'\([^)]{3,80}\)', role):
                continue
            if not re.search(r'\b(?:headlines?|subheads?|headings?|body|copy|captions?|display|text)\b', role, re.I):
                continue
            candidates.append({'area':'typography', 'page':page, 'kind':'font_specimen',
                'text':f'Use {name} for {role[1:-1]}.', 'excerpt':name+' '+role})
    return candidates


def rule_areas(sentence):
    areas = [area for area, pattern in PATTERNS.items() if re.search(pattern, sentence, re.I)]
    # Keep logo color and clear-space requirements in their corresponding areas too.
    if 'logo' in areas:
        if re.search(r'\b(?:black|white|blue|red|colou?r)\b', sentence, re.I) and re.search(r'\b(?:use|appear|must|should|never|always)\b', sentence, re.I):
            return ['colors', 'logo']
        if re.search(r'\b(?:minimum distance|minimum clear space|clear space equal|clear space around)\b', sentence, re.I):
            return ['logo', 'composition']
        return ['logo']
    return areas[:1]


def candidate_sentences(lines):
    """Join wrapped lines before selecting complete sentences, excluding contents pages."""
    if any(re.search(r'\btable of contents\b', line, re.I) for line in lines):
        return []
    paragraphs, current = [], ''
    for line in lines:
        line = re.sub(r'\s+', ' ', line).strip()
        if not line:
            continue
        if re.fullmatch(r'\d+(?:\s+\d+)*', line) or re.search(r'\|\s*(?:version\s+)?[\d.]+\s*$', line, re.I) or (len(line) < 55 and line.isupper()):
            if current:
                paragraphs.append(current); current = ''
            continue
        if re.match(r'^[•—–]\s+', line) and current:
            paragraphs.append(current)
            current = ''
        current = (current + ' ' + line).strip()
        if re.search(r'[.!?]["\u201d\']?$', line) or len(current) > 850:
            paragraphs.append(current); current = ''
    if current:
        paragraphs.append(current)
    sentences = []
    for paragraph in paragraphs:
        parts = re.split(r'(?<=[.!?])\s+(?=[A-Z])', paragraph)
        for index, sentence in enumerate(parts):
            if index and re.match(r'^(?:This|That|These|Those|It|They)\b', sentence, re.I):
                previous = parts[index - 1]
                if len(previous) + len(sentence) + 1 <= 1000:
                    sentence = previous + ' ' + sentence
            if 12 <= len(sentence) <= 1000 and re.search(r'[.!?]["\u201d\']?$', sentence):
                sentences.append(sentence)
    return sentences


def extract_guidelines(data, filename, *, scan_engine=None, context_fields=()):
    with PDFIUM_LOCK:
        return _extract_guidelines(data, filename, scan_engine, context_fields)


def _extract_guidelines(data, filename, scan_engine, context_fields):
    if len(data) > MAX_PDF_BYTES:
        raise ValueError('PDF must be 10 MB or smaller.')
    if not data.startswith(b'%PDF-'):
        raise ValueError('Please upload a valid PDF file.')
    try:
        import pypdfium2 as pdfium
        document = pdfium.PdfDocument(data)
    except Exception as exc:
        raise ValueError('Could not open PDF. It may be invalid or password protected.') from exc
    pages, suggestions, structured, total = [], [], [], 0
    attempted_scans, ocr_pages = 0, []
    try:
        count = len(document)
        if count > MAX_PAGES:
            raise ValueError('PDF may contain at most 100 pages.')
        for i in range(count):
            page = document[i]
            textpage = page.get_textpage()
            try:
                text = textpage.get_text_range().replace('\ufffe', '').replace('\u00ad', '')
                lines = [re.sub(r'\s+', ' ', line).strip() for line in text.splitlines() if line.strip()]
                structured.extend(structured_candidates(lines, textpage, i+1))
            finally:
                textpage.close()
            try:
                if not lines and scan_engine and attempted_scans < MAX_SCAN_PAGES:
                    attempted_scans += 1
                    from .regions import detect_text
                    from subprocess import TimeoutExpired
                    width, height = page.get_size()
                    if width > 0 and height > 0:
                        bitmap = page.render(scale=min(3, 2000 / max(width, height)))
                        try:
                            image = bitmap.to_pil().convert('RGB')
                            try:
                                regions = detect_text(image, 360, scan_engine)
                                lines = [region.text.strip() for region in regions if region.confidence >= .75 and region.text.strip()]
                            except (OSError, ValueError, TimeoutExpired):
                                lines = []
                        finally:
                            bitmap.close()
                        if lines:
                            ocr_pages.append(i + 1)
            finally:
                page.close()
            total += sum(map(len, lines))
            if total > MAX_CHARS:
                raise ValueError('PDF text exceeds the 200,000-character limit.')
            pages.append({'page': i + 1, 'has_text': bool(lines), 'lines': lines})
    finally:
        document.close()
    if not any(page['has_text'] for page in pages):
        raise ValueError('No selectable text found and no readable scan text was extracted. Try a clearer or searchable PDF.')
    common = Counter(line for p in pages for line in set(p['lines']) if len(line)<110)
    running_headers = {line for line, frequency in common.items() if frequency >= 3 and frequency >= len(pages)*.5
                       and (len(line.split()) <= 4 or re.search(r'\b(?:guidelines?|version|brand elements)\b', line, re.I))}
    seen = {(item['area'],item['text']) for item in structured}
    context = {}
    for page in pages:
        lines = [line for line in page['lines'] if line not in running_headers]
        for line in lines:
            label, separator, value = line.partition(':')
            field = re.sub(r'\s+', '_', label.strip().casefold())
            if separator and value.strip() and field in context_fields and field not in context:
                context[field] = {'field':field, 'text':value.strip(), 'page':page['page'],
                                  'note':'Verify scan OCR against the source' if page['page'] in ocr_pages else ''}
        for sentence in candidate_sentences(lines):
            if not re.search(r'\b(?:use|keep|must|should|never|always|do not|don.t|avoid|ensure|maintain|prefer|may|can|minimum|maximum|allowed|prohibit|required|recommend)\b', sentence, re.I):
                continue
            for area in rule_areas(sentence):
                key = (area, sentence)
                if key not in seen:
                    seen.add(key)
                    suggestion = {'area':area, 'text':sentence, 'page':page['page']}
                    if page['page'] in ocr_pages:
                        suggestion['kind'] = 'scan_ocr'
                    suggestions.append(suggestion)
    suggestions = structured + suggestions
    return {'filename': filename, 'sha256': hashlib.sha256(data).hexdigest(), 'page_count': count,
            'pages_without_text': [p['page'] for p in pages if not p['has_text']],
            'context_suggestions': list(context.values()),
            'suggestions': suggestions[:100], 'truncated': len(suggestions) > 100,
            'notice': ('Local extraction includes labeled RGB table values, font specimens and rule sentences. Review the original page before applying.'
                       + (f' Local scan OCR was attempted on {attempted_scans} textless pages (up to {MAX_SCAN_PAGES}). Compare any OCR suggestions with the original.' if attempted_scans else ''))}
