"""Read visible selectable text and actual font resources from a creative PDF."""
from collections import Counter
import ctypes
import hashlib
import io
import re
from threading import Lock

import pypdfium2 as pdfium

from .regions import regions_from_result

PDFIUM_LOCK = Lock()

def open_creative_page(data, page_number=1, collect_text=True):
    """Render one source page and collect its text geometry and PDF font metadata."""
    with PDFIUM_LOCK:
        return _open_creative_page(data, page_number, collect_text)


def _open_creative_page(data, page_number, collect_text):
    try:
        document = pdfium.PdfDocument(data)
    except Exception as exc:
        raise ValueError('Could not open the creative PDF.') from exc
    try:
        count = len(document)
        if not 1 <= page_number <= count:
            raise ValueError(f'The creative PDF contains {count} pages; choose a valid page.')
        page = document[page_number-1]
        width, height = page.get_size()
        if not width or not height:
            raise ValueError('The PDF page has no visible area.')
        scale = min(1.7, 2400/max(width,height))
        bitmap = page.render(scale=scale)
        try:
            image = bitmap.to_pil().convert('RGB')
            lines = []
            if collect_text and hasattr(bitmap, 'get_posconv'):
                converter = bitmap.get_posconv(page)
                textpage = page.get_textpage()
                try:
                    lines = embedded_lines(textpage, converter, image.size)
                finally:
                    textpage.close()
        finally:
            bitmap.close()
            page.close()
    finally:
        document.close()
    output = io.BytesIO()
    image.save(output, format='PNG')
    return output.getvalue(), lines, {'kind':'pdf', 'page':page_number, 'page_count':count,
        'sha256':hashlib.sha256(data).hexdigest(), 'text_source':'embedded_pdf' if lines else 'ocr',
        'note':'Visible selectable PDF text and font names are read from this page. Outlined lettering and text in placed images may still require visual review.'}


def embedded_lines(textpage, converter, size):
    raw = pdfium.raw
    if not hasattr(raw, 'FPDFText_GetTextObject'):
        # Older PDFium builds cannot distinguish invisible OCR layers from painted text.
        return []
    count = textpage.count_chars()
    if count > 20_000:
        raise ValueError('PDF page contains more than 20,000 text characters.')
    lines, characters = [], []

    def finish_line():
        if not characters:
            return
        text = ''.join(ch[0] for ch in characters).strip()
        boxes = [ch[1] for ch in characters if ch[1]]
        if not text or not boxes:
            return
        x0 = max(0, min(b[0] for b in boxes)); y0 = max(0, min(b[1] for b in boxes))
        x1 = min(size[0], max(b[2] for b in boxes)); y1 = min(size[1], max(b[3] for b in boxes))
        if x1 <= x0 or y1 <= y0:
            return
        fonts = Counter(ch[2] for ch in characters if ch[2] and ch[0].strip())
        sizes = [ch[3] for ch in characters if ch[3] and ch[0].strip()]
        lines.append({'text':text, 'box':[x0,y0,x1,y1], 'fonts':dict(fonts),
                      'font_size_pt':round(max(sizes),2) if sizes else None})

    for index in range(count):
        value = raw.FPDFText_GetUnicode(textpage.raw,index)
        if not value or value > 0x10ffff:
            continue
        character = chr(value)
        if character in '\r\n':
            finish_line(); characters = []
            continue
        obj = raw.FPDFText_GetTextObject(textpage.raw,index)
        if obj and raw.FPDFTextObj_GetTextRenderMode(obj) in (raw.FPDF_TEXTRENDERMODE_INVISIBLE, raw.FPDF_TEXTRENDERMODE_CLIP):
            continue
        if character.isspace():
            characters.append((character, None, '', 0))
            continue
        try:
            left,bottom,right,top = textpage.get_charbox(index)
        except Exception:
            continue
        corners = [converter.to_bitmap(x,y) for x in (left,right) for y in (bottom,top)]
        xs, ys = zip(*corners)
        box = (min(xs),min(ys),max(xs),max(ys))
        if box[2] <= 0 or box[3] <= 0 or box[0] >= size[0] or box[1] >= size[1]:
            continue
        buffer = ctypes.create_string_buffer(512)
        flags = ctypes.c_int()
        length = raw.FPDFText_GetFontInfo(textpage.raw,index,buffer,len(buffer),ctypes.byref(flags))
        font = re.sub(r'^[A-Z]{6}\+', '', buffer.value.decode('utf-8','replace')) if length else ''
        font_size = raw.FPDFText_GetFontSize(textpage.raw,index)
        characters.append((character,box,font,font_size))
    finish_line()
    return lines


def pdf_regions(lines, image, preview_width):
    regions = regions_from_result({'rec_texts':[line['text'] for line in lines],
        'rec_scores':[1.0]*len(lines),
        'rec_polys':[[[x0,y0],[x1,y0],[x1,y1],[x0,y1]] for x0,y0,x1,y1 in (line['box'] for line in lines)]},
        image, preview_width)
    for region in regions:
        region.source = 'embedded_pdf'
    font_counts = Counter()
    for line in lines:
        font_counts.update(line['fonts'])
    return regions, {'method':'embedded_pdf_fonts', 'fonts':dict(font_counts),
                     'lines':[{'region_id':region.id, **line} for region,line in zip(regions,lines)],
                     'note':'Font resource names and sizes declared in the source PDF. Missing, outlined or raster text may have no font metadata.'}
