import copy
import unittest
from types import SimpleNamespace
from PIL import Image
from brandqa.agent_workflow import EvidenceResponse, EvidenceVerdict, FaceEvidence, coordinate, review_evidence, review_face_evidence, needs_face_check, review_required_text


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.brand = {'checks':[{'area':'logo','rule':'Show logo','status':'pass','observation':'Logo','reason':'Seen','evidence_ids':['IMAGE']},
                                {'area':'colors','rule':'Use red','status':'needs_review','observation':'','reason':'Unclear','evidence_ids':[]}],
                      'passed':1, 'assessed':1, 'score':None}
        self.audience = {'input':{'audience_needs':'Comfort'}, 'findings':[{'observation':'Shoe','audience_detail':'Comfort',
             'interpretation':'May relate','audience_fields':['audience_needs'],'image_evidence_ids':['IMAGE'],'reference_status':'valid_references'}]}

    def test_coordinator_preserves_original_and_never_upgrades(self):
        original = copy.deepcopy(self.brand)
        result = coordinate(self.brand, self.audience, {'brand:logo':{'verdict':'contradicted','reason':'Not visible'},
                             'audience:0':{'verdict':'supported','reason':'Visible'}}, 'completed')
        self.assertEqual(self.brand, original)
        self.assertEqual(result['brand']['checks'][0]['status'], 'needs_review')
        self.assertEqual(result['brand']['checks'][0]['draft_status'], 'pass')
        self.assertEqual(result['brand']['checks'][1]['status'], 'needs_review')
        self.assertFalse(result['audience']['findings'][0]['review_required'])
        self.assertEqual(result['brand']['assessed'], 0)

    def test_missing_verdict_and_invalid_references_fail_closed(self):
        self.audience['findings'][0]['reference_status'] = 'unsupported_reference'
        result = coordinate(self.brand, self.audience, {'audience:0':{'verdict':'supported','reason':'Claims supported'}}, 'completed')
        self.assertEqual(result['brand']['checks'][0]['status'], 'needs_review')
        self.assertTrue(result['audience']['findings'][0]['review_required'])

    def test_duplicate_ids_and_failure_do_not_count_as_reviewed(self):
        class Completions:
            def parse(self, **kwargs):
                verdict = EvidenceVerdict(claim_id='brand:logo', verdict='supported', reason='Seen')
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(refusal=None, parsed=EvidenceResponse(claims=[verdict, verdict])))])
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
        result, status = review_evidence(Image.new('RGB',(10,10)), [], self.brand, self.audience, client)
        self.assertEqual(status, 'completed')
        self.assertNotIn('brand:logo', result)
        self.assertEqual(coordinate(self.brand, self.audience, result, status)['brand']['assessed'], 0)

    def test_silhouette_or_unavailable_face_review_downgrades_pass(self):
        self.brand['checks'][0].update(area='other', rule='Include a visible human face.', observation='A silhouette face')
        verdict = {'brand:other': {'verdict':'supported','reason':'A silhouette exists'}}
        for focused in ({'status':'silhouette_or_unclear','reason':'No visible facial features','visible_details':''}, None):
            result = coordinate(self.brand, self.audience, verdict, 'completed', focused)
            self.assertEqual(result['brand']['checks'][0]['status'], 'needs_review')
            self.assertEqual(result['brand']['assessed'], 0)
            self.assertEqual(self.brand['checks'][0]['status'], 'pass')

    def test_confirmed_features_retain_pass_and_negative_rules_not_rechecked(self):
        check = self.brand['checks'][0]; check.update(area='other', rule='Include a visible human face.')
        verdict = {'brand:other': {'verdict':'supported','reason':'Seen'}}
        result = coordinate(self.brand, self.audience, verdict, 'completed', {'status':'features_visible','reason':'Visible','visible_details':'eyes and nose'})
        self.assertEqual(result['brand']['checks'][0]['status'], 'pass')
        check['rule'] = 'Do not show a face.'
        self.assertFalse(needs_face_check(check))

    def test_face_review_with_no_described_features_fails_closed(self):
        class Completions:
            def parse(self, **kwargs):
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(refusal=None, parsed=FaceEvidence(status='features_visible', visible_details='', reason='Seen')))])
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
        self.assertEqual(review_face_evidence(Image.new('RGB',(30,30)),client)['status'],'unavailable')

    def test_filtered_face_review_is_explained_and_unavailable(self):
        class Filtered(Exception):
            code = 'content_policy_violation'
        class Completions:
            def parse(self, **kwargs): raise Filtered()
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
        result = review_face_evidence(Image.new('RGB',(30,30)),client)
        self.assertEqual(result['status'], 'unavailable')
        self.assertIn('content filter', result['reason'])

    def test_focused_text_requires_high_confidence_and_never_fails_absence(self):
        check = {'area':'required_wording', 'status':'pass', 'rule':'Include “Taste the Feeling”.'}
        regions = [SimpleNamespace(id='T1', text='TASTE THE', confidence=.95), SimpleNamespace(id='T2', text='FEELING', confidence=.98)]
        self.assertEqual(review_required_text(check, regions)['status'], 'matched')
        regions[1].confidence = .2
        self.assertEqual(review_required_text(check, regions)['status'], 'not_verified')
        self.assertEqual(review_required_text(check, regions, False)['status'], 'unavailable')
        self.assertIsNone(review_required_text({**check, 'rule':'Use suitable copy.'}, regions))
        self.assertEqual(review_required_text({**check, 'rule':'Include "FREE".'}, [SimpleNamespace(id='T3', text='FREEDOM', confidence=.99)])['status'], 'not_verified')

    def test_focused_text_disagreement_downgrades_brand_pass(self):
        self.brand['checks'][0].update(area='required_wording', rule='Include “Hello”.')
        reviews = {'brand:required_wording': {'verdict':'supported','reason':'Seen'}}
        focused = {'required_wording': {'status':'not_verified','reason':'Missing in OCR','evidence_ids':[]}}
        result = coordinate(self.brand, self.audience, reviews, 'completed', text_reviews=focused)
        self.assertEqual(result['brand']['checks'][0]['status'], 'needs_review')
        self.assertEqual(self.brand['checks'][0]['status'], 'pass')


if __name__ == '__main__': unittest.main()
