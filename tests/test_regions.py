import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

from PIL import Image

from brandqa.regions import regions_from_result, crop_region, annotate, TesseractOCR, find_text_phrase
from brandqa.document_ocr import DocumentOCRError, parse_regions
from brandqa import api
from brandqa.azure import Finding, ModelAnalysis, AttentionCue, VisualTechnique, validate_findings, analyze_with_azure, build_conclusion, validate_visual_analysis


class RegionTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (200, 100), "white")
        self.raw = {"rec_texts": ["Shop now"], "rec_scores": [0.91],
                    "rec_polys": [[[20, 40], [100, 40], [100, 60], [20, 60]]]}

    def test_document_ocr_preserves_line_coordinates_and_word_confidence(self):
        page = {'lines': [{'content': '26g protein', 'polygon': [0, 0, 15, 0, 15, 4, 0, 4],
                           'spans': [{'offset': 0, 'length': 11}]}],
                'words': [{'span': {'offset': 0}, 'confidence': .8},
                          {'span': {'offset': 4}, 'confidence': 1.0},
                          {'span': {'offset': 13}, 'confidence': .1}]}
        result = parse_regions({'pages': [page]}, 2, 3)
        region = regions_from_result(result, self.image, 100)[0]
        self.assertEqual(region.text, '26g protein')
        self.assertEqual(region.box, [0, 0, 30, 12])
        self.assertEqual(region.confidence, .9)

    def test_review_labels_local_result_when_azure_fails(self):
        with patch.object(api, 'document_ocr_config', return_value=('https://ocr.example', 'test-key')), \
             patch.object(api, 'ocr_engine'), patch.object(api, 'detect_text', side_effect=[DocumentOCRError(), ['local result']]):
            self.assertEqual(api.review_ocr(self.image, 100), (['local result'], 'local_fallback'))

    def test_regions_and_crop_preserve_coordinates(self):
        region = regions_from_result(self.raw, self.image, 100)[0]
        self.assertEqual(region.box, [20, 40, 100, 60])
        self.assertEqual(region.preview_height_px, 10)
        crop, bounds = crop_region(self.image, region)
        self.assertEqual(crop.size, (bounds[2]-bounds[0], bounds[3]-bounds[1]))
        self.assertEqual(annotate(self.image, [region]).size, self.image.size)

    def test_tesseract_literal_quotation_does_not_corrupt_following_rows(self):
        tsv = ('level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
               '5\t1\t1\t1\t1\t1\t10\t10\t20\t10\t95\t"Hello\n'
               '5\t1\t2\t1\t1\t1\t10\t25\t20\t10\t95\tWorld\n')
        with patch('brandqa.regions.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=tsv.encode())):
            result=TesseractOCR('dummy').predict(np.zeros((100,100,3),dtype=np.uint8))[0]
        self.assertEqual(result['rec_texts'],['"Hello','World'])

    def test_phrase_can_join_adjacent_lines_without_crossing_columns(self):
        regions=[SimpleNamespace(id='T1',text='Maintenance',confidence=.99,box=[10,10,90,25]),
                 SimpleNamespace(id='T2',text='Service',confidence=.99,box=[150,10,220,25]),
                 SimpleNamespace(id='T3',text='Contracts',confidence=.99,box=[10,30,80,45])]
        self.assertEqual(find_text_phrase('Maintenance Contracts',regions),['T1','T3'])
        self.assertEqual(find_text_phrase('Maintenance Service',regions),[])

    def test_ocr_mismatch_is_rejected(self):
        self.raw["rec_scores"] = []
        with self.assertRaises(ValueError):
            regions_from_result(self.raw, self.image, 100)

    def test_invalid_references_are_marked(self):
        f = Finding(category="CTA", status="uncertain", observation="CTA may be small",
                    evidence_ids=["T999"], interpretation="May be hard to read",
                    recommendation="Review size", uncertainty="Display size unknown")
        output = validate_findings(ModelAnalysis(summary="", elements=[], findings=[f]), {"T1": {}})
        self.assertEqual(output[0]["reference_status"], "unsupported_reference")
        self.assertEqual(output[0]["missing_evidence_ids"], ["T999"])
        conclusion = build_conclusion(output)
        self.assertEqual(conclusion["next_steps"], [])
        self.assertEqual(conclusion["review_count"], 1)

    def test_conclusion_uses_referenced_recommendations(self):
        f = Finding(category="CTA", status="needs_attention", observation="CTA is small",
                    evidence_ids=["T1"], interpretation="May be hard to read",
                    recommendation="Enlarge the CTA and test at mobile size", uncertainty="Placement is assumed")
        result = build_conclusion(validate_findings(ModelAnalysis(summary="", elements=[], findings=[f]), {"T1": {}}))
        self.assertEqual(result["next_steps"][0]["evidence_ids"], ["T1"])
        self.assertIn("test at mobile size", result["next_steps"][0]["change"])

    def test_visual_strategy_checks_references_and_preserves_uncertainty(self):
        cue = AttentionCue(element="Headline", visible_cues="Large text", why_it_stands_out="Size contrast",
                           evidence_ids=["T1"], uncertainty="Not measured gaze")
        technique = VisualTechnique(name="Scale", observation="Large headline", mechanism="Size implies hierarchy",
            creative_effect="May increase prominence", recommendation="Test smaller copy", validation="Ask viewers what they notice",
            evidence_ids=["T999"], uncertainty="Viewer attention varies")
        result = validate_visual_analysis(ModelAnalysis(summary="", elements=[], findings=[], attention_hypotheses=[cue], visual_techniques=[technique]), {"T1": {}})
        self.assertEqual(result["attention_hypotheses"][0]["reference_status"], "valid_references")
        self.assertEqual(result["techniques"][0]["reference_status"], "unsupported_reference")
        self.assertIn("not measured gaze", result["notice"])

    def test_azure_response_connects_region_evidence(self):
        region = regions_from_result(self.raw, self.image, 100)[0]
        finding = Finding(category="CTA", status="uncertain", observation="CTA appears small",
                          evidence_ids=["T1"], interpretation="May be hard to read",
                          recommendation="Review the CTA size", uncertainty="Size is assumed")
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            refusal=None, parsed=ModelAnalysis(summary="Review CTA", elements=[], findings=[finding])))])
        class Completions:
            def parse(self, **kwargs):
                self.request = kwargs
                return response
        completions = Completions()
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=completions)))
        result = analyze_with_azure(self.image, self.image, self.image, [region], {}, [], client=client)
        self.assertEqual(result["findings"][0]["reference_status"], "valid_references")
        self.assertIn("T1", result["evidence"])


if __name__ == "__main__":
    unittest.main()
