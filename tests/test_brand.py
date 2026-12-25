import tempfile
import unittest
import base64
import io
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from brandqa.brand import AREAS, BrandProfile, RuleVerdict, RuleReviews, build_result, evaluate_brand, validate_profile
from brandqa.store import ReportStore


class BrandTests(unittest.TestCase):
    def profile(self):
        return validate_profile(BrandProfile(name=' Example ', rules={key: 'Visible rule' for key in AREAS}))

    def verdict(self, area, status='pass', refs=None):
        return RuleVerdict(area=area, status=status, evidence_ids=refs or ['IMAGE'], observation='Visible', reason='Image evidence')

    def test_full_score_and_coverage(self):
        profile = self.profile()
        profile['logo_reference'] = 'approved reference'
        result = build_result(profile, [], [self.verdict(a, 'fail' if a == 'prohibited_wording' else 'pass') for a in AREAS])
        self.assertEqual((result['score'], result['passed'], result['assessed']), (9, 9, 10))
        profile['rules']['colors'] = ''
        result = build_result(profile, [], [self.verdict(a, 'fail' if a == 'prohibited_wording' else 'pass') for a in AREAS])
        self.assertIsNone(result['score'])
        self.assertEqual((result['passed'], result['assessed']), (8, 9))
        self.assertEqual(result['checks'][1]['status'], 'not_configured')

    def test_logo_requires_reference_and_reference_is_sent_to_model(self):
        profile = self.profile()
        result = build_result(profile, [], [self.verdict('logo')])
        self.assertEqual(result['checks'][0]['status'], 'needs_review')
        data = io.BytesIO(); Image.new('RGB', (10, 10), 'white').save(data, format='PNG')
        ref = 'data:image/png;base64,' + base64.b64encode(data.getvalue()).decode()
        profile['logo_reference'] = ref
        class Completions:
            content = None
            def parse(self, **kwargs):
                self.content = kwargs['messages'][0]['content']
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(refusal=None, parsed=RuleReviews(checks=[RuleVerdict(area='logo', status='pass', evidence_ids=['IMAGE'], observation='Logo', reason='Compared')])) )])
        completions = Completions()
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=completions)))
        result = evaluate_brand(profile, Image.new('RGB', (10, 10)), [], client)
        self.assertEqual(result['checks'][0]['status'], 'needs_review')
        self.assertEqual(result['checks'][0]['logo_measurement']['status'], 'unavailable')
        self.assertEqual(completions.content[-1]['image_url']['url'], ref)

    def test_reference_rejects_invalid_data(self):
        with self.assertRaises(ValueError):
            BrandProfile(name='A', rules={}, logo_reference='data:image/png;base64,not-an-image')

    def test_color_is_local_and_never_trusts_full_image_for_logo_compliance(self):
        profile = validate_profile(BrandProfile(name='Color only', rules={'colors':'Logo uses #ffffff.'}))
        class Forbidden:
            @property
            def beta(self): raise AssertionError('Color-only check must not call a model')
        result = evaluate_brand(profile, Image.new('RGB', (20, 20), 'white'), [], client=Forbidden())
        check = result['checks'][1]
        self.assertEqual(check['status'], 'needs_review')
        self.assertEqual(check['color_measurement']['specified_colors'][0]['near_pixel_fraction'], 1.0)
        self.assertEqual(check['color_measurement']['palette'][0]['hex'], '#ffffff')
        self.assertEqual(result['review_status'], 'completed')

    def test_simple_quoted_rules_run_without_a_model(self):
        profile = validate_profile(BrandProfile(name='Example',rules={'required_wording':'Include "Trail ready".', 'prohibited_wording':'Do not use the phrase "Guaranteed results".'}))
        regions = [SimpleNamespace(id='T1',text='Trail ready',confidence=.99),SimpleNamespace(id='T2',text='Guaranteed results',confidence=.98)]
        class Forbidden:
            @property
            def beta(self): raise AssertionError('Quoted wording must be checked locally')
        result=evaluate_brand(profile,Image.new('RGB',(20,20)),regions,client=Forbidden())
        checks={c['area']:c for c in result['checks']}
        self.assertEqual(checks['required_wording']['status'],'pass')
        self.assertEqual(checks['prohibited_wording']['status'],'fail')
        result=evaluate_brand(profile,Image.new('RGB',(20,20)),[],client=Forbidden())
        self.assertEqual(result['checks'][4]['status'],'needs_review')
        self.assertEqual(result['checks'][5]['status'],'needs_review')

    def test_multiple_approved_rules_keep_sources(self):
        source = {'filename':'guide.pdf','sha256':'a'*64,'page':2,'excerpt':'Original rule.'}
        profile = validate_profile(BrandProfile(name='A', rules={'logo':'Edited rule.\nSecond rule.'}, approved_rules=[
            {'area':'logo','text':'Edited rule.','source':source},
            {'area':'logo','text':'Second rule.','source':{**source,'page':3}}]))
        self.assertEqual([x['source']['page'] for x in profile['approved_rules']], [2,3])
        with self.assertRaises(ValueError):
            validate_profile(BrandProfile(name='A', rules={'logo':'Different'}, approved_rules=[{'area':'logo','text':'Missing','source':source}]))

    def test_missing_duplicate_and_invented_references_do_not_score(self):
        profile = self.profile()
        items = [self.verdict(a, 'fail' if a == 'prohibited_wording' else 'pass') for a in AREAS if a not in ('colors', 'logo')]
        items += [self.verdict('colors', refs=['T999']), self.verdict('logo'), self.verdict('logo')]
        result = build_result(profile, [], items)
        self.assertIsNone(result['score'])
        self.assertEqual(result['assessed'], 8)
        self.assertEqual(result['checks'][0]['status'], 'needs_review')
        self.assertEqual(result['checks'][1]['status'], 'needs_review')

    def test_prohibited_word_absence_is_not_automatically_a_pass(self):
        profile = self.profile()
        result = build_result(profile, [], [self.verdict('prohibited_wording')])
        check = result['checks'][5]
        self.assertEqual(check['status'], 'needs_review')
        self.assertIsNone(result['score'])
        self.assertIn('cannot establish', check['reason'])

    def test_absent_cta_and_required_wording_are_not_automatic_failures(self):
        profile = self.profile()
        result = build_result(profile, [], [self.verdict('cta', 'fail'), self.verdict('required_wording', 'fail')])
        self.assertEqual(result['checks'][4]['status'], 'needs_review')
        self.assertEqual(result['checks'][8]['status'], 'needs_review')

    def test_uppercase_needs_cited_uppercase_word_not_title_case(self):
        profile = self.profile()
        profile['rules']['typography'] = 'The main message must use uppercase lettering.'
        title = SimpleNamespace(id='T1', text='Never Done')
        upper = SimpleNamespace(id='T2', text='WINNING')
        result = build_result(profile, [title, upper], [self.verdict('typography', refs=['T1'])])
        self.assertEqual(result['checks'][2]['status'], 'needs_review')
        result = build_result(profile, [title, upper], [self.verdict('typography', refs=['T2'])])
        self.assertEqual(result['checks'][2]['status'], 'pass')
        result = build_result(profile, [title, upper], [self.verdict('typography', refs=['IMAGE'])])
        self.assertEqual(result['checks'][2]['status'], 'needs_review')

    def test_model_failure_never_creates_a_score(self):
        class Broken:
            def parse(self, **kwargs): raise RuntimeError('unavailable')
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Broken())))
        result = evaluate_brand(self.profile(), Image.new('RGB', (10, 10)), [], client)
        self.assertIsNone(result['score'])
        self.assertEqual(result['assessed'], 0)

    def test_store_updates_do_not_mutate_report_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            store = ReportStore(Path(d) / 'reports.db')
            profile = self.profile()
            saved = store.save_brand(profile)
            report = store.save({'images': [{}], 'brand_profile': saved}, [('a', b'x')])
            store.save_brand({'name': 'Changed', 'rules': profile['rules']}, saved['id'])
            self.assertEqual(store.get_brand(saved['id'])['name'], 'Changed')
            self.assertEqual(store.load(report)[0]['brand_profile']['name'], 'Example')

    def test_unknown_rule_rejected(self):
        with self.assertRaises(ValueError):
            validate_profile(BrandProfile(name='A', rules={'unknown': 'X'}))


if __name__ == '__main__':
    unittest.main()
