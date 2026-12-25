import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from brandqa import api
from brandqa.claims import source_facts, verify_claims
from brandqa.evaluation import build_evaluation
from brandqa.store import ReportStore


def artwork(text, variant='Rich Chocolate'):
    return [{'id': f'T{i}', 'text': value, 'confidence': .95, 'box': [0, 30*i, 220, 30*i+20]}
            for i, value in enumerate(('Yeast Protein 1kg', variant, text), 1)]


class ProductClaimTests(unittest.TestCase):
    url = 'https://store.example.com/products/yeast?variant=1'
    markdown = ('| Nutrient | Per Serving | Per 100 g |\n|---|---|---|\n'
                '| Protein | 26 g | 72.22 g |')

    def check(self, text, *, variant='Rich Chocolate', url=url):
        source = {'url': url, 'title': 'Fermented Yeast Protein 1Kg', 'variant': 'Rich Chocolate',
                  'facts': source_facts(self.markdown)} if url else None
        return verify_claims(artwork(text, variant), url, source)

    def test_matching_serving_claim_cites_artwork_and_source(self):
        result = self.check('26 g protein per serving')
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['claims'][0]['evidence_ids'], ['T3'])
        self.assertIn('26 g', result['claims'][0]['source_quote'])

    def test_errors_and_missing_data_never_pass(self):
        for text, variant, url, expected in (
            ('27 g protein per serving', 'Rich Chocolate', self.url, 'mismatch'),
            ('26 mg protein per serving', 'Rich Chocolate', self.url, 'mismatch'),
            ('26 g protein per serving', 'Iced Coffee', self.url, 'needs_review'),
            ('26 g protein per serving', 'Rich Chocolate', '', 'needs_review'),
            ('26 g protein per 100 g', 'Rich Chocolate', self.url, 'needs_review'),
            ('26 g protein', 'Rich Chocolate', self.url, 'needs_review'),
        ):
            with self.subTest(text=text, variant=variant, url=url):
                self.assertEqual(self.check(text, variant=variant, url=url)['status'], expected)

    def test_nutrition_mismatch_blocks_favorable_ai_brand_result(self):
        rule = 'Check numeric nutrition claims per serving.'
        check = {'area':'required_wording','status':'pass','observation':'Looks correct.','evidence_ids':['T3']}
        image = {'regions':artwork('26 mg protein per serving'), 'brand_consistency':{'checks':[check]},
                 'claim_review':self.check('26 mg protein per serving')}
        result = build_evaluation(image, brand_profile={'rules':{'required_wording':rule}})
        self.assertEqual(result['decision'], 'critical_review')
        self.assertIn('Product claim verification', result['critical_violations'])
        brand = next(d for d in result['dimensions'] if d['id'] == 'brand')
        self.assertEqual(brand['criteria'][0]['status'], 'unassessed')

    def test_source_conflicts_do_not_pass(self):
        source = {'url':self.url,'title':'Yeast Protein','variant':'Rich Chocolate',
                  'facts':source_facts(self.markdown + '\n- 27 g protein per serving')}
        self.assertEqual(verify_claims(artwork('26 g protein per serving'), self.url, source)['status'], 'needs_review')

    def test_saved_claim_and_updated_decision_survive_report_reopen(self):
        with TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / 'reports.sqlite3')
            image = {'image_id':'I1','regions':artwork('26 mg protein per serving')}
            report_id = store.save({'images':[image],'compare_set':False}, [('sample.png', b'fixture')])
            source = {'url':self.url,'title':'Yeast Protein','variant':'Rich Chocolate','facts':source_facts(self.markdown)}
            with patch.object(api, 'ReportStore', return_value=store), patch.object(api, 'capture_claim_source', return_value=source):
                client = TestClient(api.app)
                path = '/api/reports/' + report_id
                updated = client.post(path+'/claims', json={'source_url':self.url})
                self.assertEqual(updated.status_code, 200, updated.text)
                self.assertEqual(updated.json()['evaluation']['decision'], 'critical_review')
                reopened = client.get(path).json()['images'][0]
                self.assertEqual(reopened['claim_review'], updated.json()['claim_review'])
                self.assertEqual(reopened['evaluation']['decision'], 'critical_review')
