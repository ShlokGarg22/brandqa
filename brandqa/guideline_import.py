"""Extract reviewable rules and company context from original documents."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from .brand import AREAS
from .pdf_guidelines import MAX_PDF_BYTES, extract_guidelines, rule_areas
from .regions import create_tesseract


RULE_LABELS = {**{key: key for key in AREAS}, 'logo_use': 'logo', 'brand_colors': 'colors',
               'colours': 'colors', 'color_palette': 'colors', 'voice_and_tone': 'tone',
               'tone_of_voice': 'tone', 'imagery_style': 'imagery', 'layout': 'composition',
               'layout_and_composition': 'composition', 'call_to_action': 'cta', 'other_brand_rule': 'other'}
CONTEXT_LIMITS = {'description': 3000, 'website': 500, 'industry': 500, 'products': 1000,
                  'audience': 1000, 'audience_needs': 1000, 'audience_interests': 1000}
RULE_WORDS = re.compile(r'\b(?:use|keep|include|must|should|never|always|avoid|ensure|maintain|prefer|preserve|required)\b', re.I)
EXPLICIT_RULE = re.compile(r'^\s*(?:use|keep|include|never|always|avoid|ensure|maintain|prefer|preserve|do not)\b|\b(?:must|should|is required to|are required to)\b', re.I)
FENCED_BLOCK = re.compile(r'^[ \t]*```([\w+-]*)[ \t]*\n(.*?)^[ \t]*```[ \t]*$', re.M | re.S)


def key_for(label):
    return re.sub(r'[^a-z0-9]+', '_', label.casefold()).strip('_')


def context_value(field, value):
    if isinstance(value, list):
        value = '; '.join(item.strip() for item in value if isinstance(item, str) and item.strip())
    if not isinstance(value, str):
        return ''
    value = ' '.join(value.split())[:CONTEXT_LIMITS[field]]
    if field == 'website' and value:
        try:
            address = urlsplit(value)
            if address.scheme not in ('https', 'http') or not address.hostname or address.username or address.password:
                return ''
        except ValueError:
            return ''
    return value


def read_json(text):
    try:
        document = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ValueError('Upload a valid JSON object or array.') from exc
    if not isinstance(document, (dict, list)):
        raise ValueError('Upload a valid JSON object or array.')
    return document


def collect_json(document, location, add_rule, add_context):
    def typed_rule(item, pointer):
        if isinstance(item, dict) and isinstance(item.get('area'), str):
            add_rule(RULE_LABELS.get(key_for(item['area'])), item.get('text'), pointer)

    if isinstance(document, list):
        for index, item in enumerate(document):
            typed_rule(item, f'{location}/{index}')
        return

    for key, value in document.items():
        if key_for(key) in ('rules', 'brand_rules', 'brand_guidelines', 'guidelines'):
            if isinstance(value, list):
                for index, item in enumerate(value):
                    typed_rule(item, f'{location}/{key}/{index}')
            elif isinstance(value, dict):
                for label, rule in value.items():
                    for index, text in enumerate(rule if isinstance(rule, list) else [rule]):
                        suffix = f'/{index}' if isinstance(rule, list) else ''
                        add_rule(RULE_LABELS.get(key_for(label)), text, f'{location}/{key}/{label}{suffix}')
        elif key_for(key) in RULE_LABELS:
            # Standalone fields may describe a design, so require explicit rule wording.
            for index, text in enumerate(value if isinstance(value, list) else [value]):
                if isinstance(text, str) and (RULE_WORDS.search(text) or (key_for(key) in ('colors', 'colours', 'brand_colors') and re.search(r'#[0-9a-f]{6}\b', text, re.I))):
                    suffix = f'/{index}' if isinstance(value, list) else ''
                    add_rule(RULE_LABELS[key_for(key)], text, f'{location}/{key}{suffix}')

    synthetic = str(document.get('data_type', '')).casefold() in ('synthetic', 'dummy', 'simulated', 'sample')
    containers = [(document, location)]
    if isinstance(document.get('company'), dict):
        containers.append((document['company'], f'{location}/company'))
    business = document.get('business_discovery')
    if isinstance(business, dict):
        add_context('description', business.get('biography'), f'{location}/business_discovery/biography', 'Instagram profile biography')
        add_context('website', business.get('website'), f'{location}/business_discovery/website', 'Instagram profile website')
    for container, pointer in containers:
        for field in CONTEXT_LIMITS:
            add_context(field, container.get(field), f'{pointer}/{field}', 'Synthetic audience data' if synthetic and field.startswith('audience') else '')
    for field, key, label in [('audience', 'audience_segments', 'segment'),
                              ('audience_interests', 'content_interest_signals', 'topic')]:
        values = document.get(key)
        if isinstance(values, list):
            add_context(field, [item.get(label) for item in values if isinstance(item, dict)],
                        f'{location}/{key}', 'Synthetic audience data' if synthetic else 'Audience document')
    add_context('audience_needs', document.get('audience_pain_points'), f'{location}/audience_pain_points',
                'Synthetic audience data' if synthetic else 'Audience document')


def extract_document(data, filename):
    extension = Path(filename).suffix.casefold()
    if extension == '.pdf':
        result = extract_guidelines(data, filename, scan_engine=create_tesseract(), context_fields=CONTEXT_LIMITS)
        context = []
        for item in result['context_suggestions']:
            value = context_value(item['field'], item['text'])
            if value:
                context.append({**item, 'text':value})
        return {**result, 'context_suggestions':context}
    if extension not in ('.md', '.markdown', '.txt', '.json'):
        raise ValueError('Upload a PDF, Markdown, text, or JSON file.')
    if len(data) > MAX_PDF_BYTES:
        raise ValueError('Source files must be 10 MB or smaller.')
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('Save the source file as UTF-8 and upload it again.') from exc
    if not text.strip() or '\x00' in text:
        raise ValueError('The source file contains no readable text.')
    rules, context, seen = [], {}, set()

    def add_rule(area, value, locator):
        if not area or not isinstance(value, str):
            return
        value = ' '.join(value.split())
        identity = (area, value.casefold())
        if 4 <= len(value) <= 1000 and identity not in seen:
            seen.add(identity)
            rules.append({'area': area, 'text': value, 'excerpt': value, 'locator': locator[:250]})

    def add_context(field, value, locator, note=''):
        value = context_value(field, value)
        if value and field not in context:
            context[field] = {'field': field, 'text': value, 'locator': locator[:250], 'note': note}

    if extension == '.json':
        collect_json(read_json(text), 'JSON', add_rule, add_context)
    else:
        def extract_fenced(match):
            language, content = match.groups()
            if language.casefold() in ('', 'json') and content.lstrip().startswith(('{', '[')):
                try:
                    document = read_json(content)
                except ValueError:
                    pass
                else:
                    collect_json(document, f'Line {text.count(chr(10), 0, match.start(2)) + 1} · JSON', add_rule, add_context)
            return '\n' * match[0].count('\n')

        prose = FENCED_BLOCK.sub(extract_fenced, text)
        heading_area = None
        for index, line in enumerate(prose.splitlines(), 1):
            if line.lstrip().startswith('#'):
                heading_area = RULE_LABELS.get(key_for(line))
                continue
            line = re.sub(r'^\s*(?:[-*+] |\d+\. )', '', line).strip().replace('**', '')
            label, sep, value = line.partition(':')
            if sep and key_for(label) in CONTEXT_LIMITS:
                add_context(key_for(label), value, f'Line {index}')
            rule_text = value if sep and key_for(label) in RULE_LABELS else line
            if not rule_text.endswith('?') and not re.match(r'^(?:what|how|which)\b', rule_text.strip(), re.I) and EXPLICIT_RULE.search(rule_text):
                for area in [heading_area] if heading_area else rule_areas(line):
                    add_rule(area, line, f'Line {index}')
    notice = ('Review each suggestion against the original. The file is retained even when no explicit rules were found. '
              'Social posts and audience data are context and do not establish brand rules.')
    return {'filename': filename, 'sha256': hashlib.sha256(data).hexdigest(), 'page_count': 0,
            'pages_without_text': [], 'suggestions': rules[:100], 'context_suggestions': list(context.values()),
            'truncated': len(rules) > 100, 'notice': notice}
