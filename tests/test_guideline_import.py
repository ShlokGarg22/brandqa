import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from brandqa.api import app
from brandqa.guideline_import import extract_document
from brandqa.store import ReportStore


class GuidelineImportTests(unittest.TestCase):
    def test_markdown_rules_keep_line_numbers_and_skip_checklists(self):
        text = '# Typography\n- Use uppercase headings.\n2. **Tone of Voice:** Communication style and phrases to use or avoid.'
        result = extract_document(text.encode(), 'rules.md')
        self.assertEqual(result['suggestions'], [
            {'area': 'typography', 'text': 'Use uppercase headings.',
             'excerpt': 'Use uppercase headings.', 'locator': 'Line 2'},
        ])

    def test_structured_rules_and_fenced_synthetic_audience(self):
        rules = extract_document(b'{"rules":{"brand_colors":["#191919","#DABA20"]}}', 'original.json')
        self.assertEqual([s['locator'] for s in rules['suggestions']], ['JSON/rules/brand_colors/0', 'JSON/rules/brand_colors/1'])
        source = b'# Audience\n\n```json\n{"data_type":"synthetic","audience_pain_points":["Label clarity"]}\n```'
        details = extract_document(source, 'audience.md')
        self.assertFalse(details['suggestions'])
        self.assertEqual(details['context_suggestions'], [{'field':'audience_needs', 'text':'Label clarity',
                         'locator':'Line 4 · JSON/audience_pain_points', 'note':'Synthetic audience data'}])

    def test_business_export_save_and_reopen_original(self):
        exported = {'business_discovery': {'biography':'A sports nutrition brand', 'website':'https://example.com',
                    'media': {'data': [{'caption':'Always use this logo.'}]}}}
        original = json.dumps(exported).encode()
        with tempfile.TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / 'report.sqlite3')
            with patch('brandqa.api.ReportStore', return_value=store):
                client = TestClient(app)
                upload = client.post('/api/brands/extract-document', files={'file': ('export.json', original, 'application/json')})
                self.assertEqual(upload.status_code, 200, upload.text)
                result = upload.json()
                self.assertFalse(result['suggestions'])
                source = client.get('/api/brands/guidelines/' + result['sha256'])
                self.assertEqual(source.content, original)
                self.assertTrue(source.headers['content-type'].startswith('text/plain'))
                self.assertEqual(source.headers['x-content-type-options'], 'nosniff')
                details = {item['field']: item for item in result['context_suggestions']}
                self.assertEqual(set(details), {'description','website'})
                origin = {key: result[key] for key in ('filename','sha256')}
                response = client.post('/api/brands', json={
                    'name':'Example', 'rules':{}, 'company': {'description':details['description']['text'],
                    'research_source':'https://example.com/about'}, 'guideline_documents': [origin | {'page_count': 0}],
                    'company_sources': {'description': origin | {'excerpt':details['description']['text'],
                                        'locator':details['description']['locator']}},
                })
                self.assertEqual(response.status_code, 200, response.text)
                saved = client.get('/api/brands/' + response.json()['id']).json()
                self.assertEqual(saved['company_sources']['description']['locator'], 'JSON/business_discovery/biography')
                self.assertEqual(saved['guideline_documents'][0]['filename'], 'export.json')

    def test_scanned_pdf_import_keeps_page_attribution(self):
        pdf = io.BytesIO()
        Image.new('RGB', (300, 200), 'white').save(pdf, format='PDF')
        scan = unittest.mock.Mock(text='Always keep the logo visible.', confidence=.99)
        with patch('brandqa.guideline_import.create_tesseract', return_value=object()), patch('brandqa.regions.detect_text', return_value=[scan]):
            imported = extract_document(pdf.getvalue(), 'scanned.pdf')
        self.assertEqual(imported['suggestions'], [
            {'area':'logo','text':'Always keep the logo visible.', 'page':1, 'kind':'scan_ocr'},
        ])

    def test_invalid_json_is_reported(self):
        with self.assertRaisesRegex(ValueError, 'valid JSON'):
            extract_document(b'{', 'rules.json')
