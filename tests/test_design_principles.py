import unittest

from brandqa.azure import DesignAssessment
from brandqa.design_principles import AREAS, PRINCIPLES, LIBRARY_VERSION, enrich_breakdown, prompt_library, retrieve_principles


class DesignPrincipleTests(unittest.TestCase):
    def assessment(self, **overrides):
        values = dict(area="typography", status="observed", principle_ids=["type_hierarchy"],
            observation="Large headline", application="Scale distinguishes text", possible_reason="May emphasize the headline",
            strength="Readable headline", tradeoff="Supporting text is smaller", recommendation="Test small preview",
            validation="Ask viewers to read it", evidence_ids=["T1"], uncertainty="Actual audience untested")
        values.update(overrides)
        return DesignAssessment(**values)

    def test_library_is_scoped_and_has_sources(self):
        self.assertEqual(set(p["area"] for p in PRINCIPLES), set(AREAS))
        self.assertEqual(len({p["id"] for p in PRINCIPLES}), len(PRINCIPLES))
        self.assertTrue(all(p["source_url"].startswith("https://") and p["caution"] for p in PRINCIPLES))
        self.assertEqual(prompt_library()["version"], LIBRARY_VERSION)

    def test_retrieval_is_bounded_and_relevant(self):
        retrieved, method = retrieve_principles('tiny dense supporting copy small mobile preview readability', 'typography', semantic=False)
        self.assertEqual(len(retrieved), 3)
        self.assertEqual(retrieved[0]['id'], 'type_preview')
        self.assertEqual(method, 'local lexical')
        self.assertTrue(all(p['area']=='typography' for p in retrieved))

    def test_unretrieved_principle_is_rejected(self):
        item = enrich_breakdown([self.assessment()], {"T1": {}}, allowed_ids={"type_preview"})["areas"][0]["items"][0]
        self.assertEqual(item["principle_status"], "unsupported_principle")

    def test_missing_areas_and_valid_source_are_explicit(self):
        report = enrich_breakdown([self.assessment()], {"T1": {}})
        self.assertEqual(len(report["areas"]), 5)
        typography = report["areas"][0]["items"][0]
        self.assertEqual(typography["principle_status"], "valid_principles")
        self.assertEqual(typography["reference_status"], "valid_references")
        self.assertTrue(typography["principles"][0]["source_url"].startswith("https://"))
        self.assertEqual(report["areas"][1]["status"], "not_reported")

    def test_unknown_or_cross_category_principles_do_not_get_sources(self):
        report = enrich_breakdown([self.assessment(principle_ids=["visual_metaphor", "invented"], evidence_ids=["T9"])], {"T1": {}})
        item = report["areas"][0]["items"][0]
        self.assertEqual(item["principle_status"], "unsupported_principle")
        self.assertEqual(item["reference_status"], "unsupported_reference")
        self.assertEqual(item["principles"], [])

    def test_no_evident_principle_is_not_a_bad_library_reference(self):
        report = enrich_breakdown([self.assessment(area="creative_concept", status="not_evident", principle_ids=[])], {"T1": {}})
        item = report["areas"][-1]["items"][0]
        self.assertEqual(item["principle_status"], "not_evident")
        self.assertEqual(item["principles"], [])
        observed = enrich_breakdown([self.assessment(principle_ids=[])], {"T1": {}})
        self.assertEqual(observed["areas"][0]["items"][0]["principle_status"], "unsupported_principle")


if __name__ == "__main__":
    unittest.main()
