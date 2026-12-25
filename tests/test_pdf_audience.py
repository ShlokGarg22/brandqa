import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image
from fastapi.testclient import TestClient
from brandqa.api import app
from brandqa.audience import AudienceAnalysis, AudienceFinding, evaluate_audience
from brandqa.pdf_guidelines import extract_guidelines, candidate_sentences
from brandqa.store import ReportStore


def make_pdf(text):
    escaped = text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    stream = f'BT /F1 12 Tf 20 100 Td ({escaped}) Tj ET'.encode('ascii')
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 150] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream']
    result = bytearray(b'%PDF-1.4\n'); offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(result)); result.extend(f'{index} 0 obj\n'.encode()+obj+b'\nendobj\n')
    xref = len(result); result.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]: result.extend(f'{offset:010d} 00000 n \n'.encode())
    result.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode())
    return bytes(result)


class PDFAndAudienceTests(unittest.TestCase):
    def test_wrapped_sentences_are_joined_and_contents_skipped(self):
        lines = ['LOGO', 'Never place the logo on a color, even', 'if it is similar to the brand colors.', 'Do not alter the logo.']
        self.assertEqual(candidate_sentences(lines), ['Never place the logo on a color, even if it is similar to the brand colors.', 'Do not alter the logo.'])
        self.assertEqual(candidate_sentences(['TABLE OF CONTENTS', 'Logo Specs 6']), [])
    def test_pdf_extracts_page_and_exact_candidate_without_saving(self):
        result = extract_guidelines(make_pdf('Logo must remain visible and use clear space.'), 'brand.pdf')
        self.assertEqual(result['page_count'], 1)
        self.assertEqual(result['suggestions'][0], {'area': 'logo', 'page': 1, 'text': 'Logo must remain visible and use clear space.'})
        self.assertEqual(len(result['sha256']), 64)

    def test_pdf_invalid_and_image_only_report_clear_errors(self):
        with self.assertRaises(ValueError): extract_guidelines(b'not a pdf', 'x.pdf')
        with self.assertRaisesRegex(ValueError, 'No selectable text'): extract_guidelines(make_pdf(''), 'x.pdf')

    def test_pdf_endpoint_rejects_invalid_and_returns_candidates(self):
        client = TestClient(app)
        response = client.post('/api/brands/extract-pdf', files={'file': ('rules.pdf', make_pdf('Logo must remain visible.'), 'application/pdf')})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['suggestions'][0]['area'], 'logo')
        response = client.post('/api/brands/extract-pdf', files={'file': ('rules.pdf', b'not-pdf', 'application/pdf')})
        self.assertEqual(response.status_code, 400)

    def test_pdf_upload_keeps_original_accessible_by_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ReportStore(Path(tmp) / 'test.sqlite3')
            with patch('brandqa.api.ReportStore', return_value=store):
                client = TestClient(app)
                data = make_pdf('Logo must remain visible.')
                response = client.post('/api/brands/extract-pdf', files={'file': ('guide.pdf', data, 'application/pdf')})
                self.assertEqual(response.status_code, 200)
                document = client.get('/api/brands/guidelines/' + response.json()['sha256'])
                self.assertEqual(document.content, data)
                self.assertEqual(document.headers['content-type'], 'application/pdf')
                self.assertEqual(client.get('/api/brands/guidelines/not-a-hash').status_code, 400)
                extracted = response.json()
                attached = {key:extracted[key] for key in ('filename','sha256','page_count')}
                company = client.post('/api/brands', json={'name':'Example','rules':{}}).json()
                url = '/api/brands/' + company['id']
                updated = client.put(url, json={'name':'Example','rules':{},'guideline_documents':[attached]})
                self.assertEqual(updated.status_code, 200, updated.text)
                self.assertEqual(client.get(url).json()['guideline_documents'], [attached])
                self.assertEqual(client.put(url, json={'name':'Edited example','rules':{}}).status_code, 200)
                self.assertEqual(client.get(url).json()['guideline_documents'], [attached])
                self.assertEqual(client.put(url, json={'name':'Example','rules':{},'guideline_documents':[attached|{'sha256':'0'*64}]}).status_code, 400)

    def test_audience_requires_user_insight(self):
        result = evaluate_audience({'audience': 'Runners'}, Image.new('RGB', (10, 10)), [], True)
        self.assertEqual(result['status'], 'insufficient_context')
        self.assertIn('audience_needs', result['missing_fields'])

    def test_audience_labels_invalid_refs_and_model_failure(self):
        item = AudienceFinding(observation='Shoe', audience_detail='Comfort', interpretation='May relate', recommendation='Test', validation='Interview', audience_fields=['audience_needs'], image_evidence_ids=['T99'])
        class Completions:
            def parse(self, **kwargs):
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(refusal=None, parsed=AudienceAnalysis(summary='Hypothesis', findings=[item], unknowns=[])))])
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
        result = evaluate_audience({'audience': 'Runners', 'audience_needs': 'Comfort'}, Image.new('RGB', (10, 10)), [], client=client)
        self.assertEqual(result['findings'][0]['reference_status'], 'unsupported_reference')
        item.image_evidence_ids = ['IMAGE']
        result = evaluate_audience({'audience': 'Runners', 'audience_needs': 'Comfort'}, Image.new('RGB', (10, 10)), [], client=client)
        self.assertEqual(result['findings'][0]['reference_status'], 'valid_references')
        self.assertEqual(evaluate_audience({'audience':'Runners','audience_needs':'Comfort'}, Image.new('RGB',(10,10)), [], False)['status'], 'unavailable')


if __name__ == '__main__': unittest.main()
