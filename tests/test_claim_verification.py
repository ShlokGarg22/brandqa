import unittest
from types import SimpleNamespace
from PIL import Image
from brandqa.verification import ClaimReview, ClaimVerdict, verify_claims, apply_reviews


class ClaimVerificationTests(unittest.TestCase):
    def client(self, claims):
        class Completions:
            def parse(self, **kwargs):
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(refusal=None, parsed=ClaimReview(claims=claims)))])
        return SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))

    def test_missing_duplicate_and_unknown_ids_do_not_pass_review(self):
        verdict = lambda key: ClaimVerdict(claim_id=key, verdict='supported', reason='visible')
        client = self.client([verdict('duplicate'), verdict('duplicate'), verdict('unknown'), verdict('good')])
        claims = [{'claim_id': key, 'observation': key} for key in ['duplicate', 'missing', 'good']]
        result = verify_claims(client, 'test', [('I1', Image.new('RGB', (10, 10)))], claims)
        targets = [(c['claim_id'], {}) for c in claims]
        apply_reviews(targets, result)
        self.assertEqual([item['verification']['verdict'] for _, item in targets], ['unavailable', 'unavailable', 'supported'])

    def test_failure_preserves_original_claim_and_is_unavailable(self):
        item = {'observation': 'Visible statement'}
        apply_reviews([('D1', item)])
        self.assertEqual(item['observation'], 'Visible statement')
        self.assertEqual(item['verification']['verdict'], 'unavailable')


if __name__ == '__main__':
    unittest.main()
