import json
import unittest
from brandqa.brief import parse_brief, model_context


class BriefTests(unittest.TestCase):
    def test_optional_fields_and_original_context(self):
        brief = parse_brief('{"objective":"  Launch  "}')
        self.assertEqual(brief['objective'], 'Launch')
        self.assertEqual(brief['audience'], '')
        context = json.loads(model_context('Notes', brief))
        self.assertEqual(context['additional_context'], 'Notes')
        self.assertEqual(context['campaign_brief'], brief)
        self.assertEqual(model_context('Old context', parse_brief('{}')), 'Old context')

    def test_rejects_malformed_extra_and_oversized_fields(self):
        for raw in ['[]', '{', '{"audience": null}', '{"other":"x"}', json.dumps({'objective': 'a'*1001})]:
            with self.subTest(raw=raw[:40]), self.assertRaises(ValueError):
                parse_brief(raw)
