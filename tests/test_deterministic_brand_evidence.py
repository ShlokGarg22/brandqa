import base64
import json
import unittest
from pathlib import Path

from PIL import Image

from brandqa.analysis import analyze_image
from brandqa.brand import BrandProfile, evaluate_brand, validate_profile
from brandqa.logo_evidence import locate_logo
from brandqa.pdf_creative import open_creative_page, pdf_regions
from brandqa.pdf_guidelines import extract_guidelines


FIXTURES = Path(__file__).resolve().parents[1] / 'test-materials' / 'real-brands' / 'extended-test'


@unittest.skipUnless((FIXTURES / 'ibm-guidelines.pdf').exists() and (FIXTURES / 'rts-guidelines.pdf').exists(), 'Public-brand fixture files are not available')
class DeterministicEvidenceTests(unittest.TestCase):
    def profile(self, brand):
        source = json.loads((FIXTURES / f'{brand}-sources.json').read_text(encoding='utf-8'))
        reference = 'data:image/png;base64,' + base64.b64encode((FIXTURES / f'{brand}-approved-logo.png').read_bytes()).decode()
        return validate_profile(BrandProfile(name=source['name'], rules=source['rules'], logo_reference=reference))

    def test_pdf_extracts_labeled_colors_and_font_roles(self):
        result = extract_guidelines((FIXTURES / 'rts-guidelines.pdf').read_bytes(), 'rts.pdf')
        structured = [x for x in result['suggestions'] if x.get('kind')]
        colors = [x for x in structured if x['kind']=='color_table']
        self.assertEqual(len(colors), 4)
        self.assertTrue(all(x['page']==16 for x in colors))
        self.assertTrue(any('#943C8F' in x['text'] and 'primary' in x['text'] for x in colors))
        self.assertTrue(any('#00A060' in x['text'] and 'secondary' in x['text'] for x in colors))
        fonts = [x for x in structured if x['kind']=='font_specimen']
        self.assertEqual(len(fonts), 3)
        self.assertTrue(all(x['page']==18 and 'Bosch Sans' in x['text'] and x['excerpt'] for x in fonts))

    def test_ibm_small_logo_and_pdf_typography(self):
        profile = self.profile('ibm')
        with Image.open(FIXTURES / 'ibm-creative.jpg') as image:
            match = locate_logo(image.convert('RGB'), profile['logo_reference'])
        self.assertEqual(match['match_quality'], 'strong')
        self.assertGreater(match['shape_overlap'], .85)
        self.assertLess(match['box'][0], 80)
        self.assertGreater(match['box'][1], 1200)
        self.assertEqual(match['clear_space']['visible_clearance_logo_heights'], 1)
        data, lines, source = open_creative_page((FIXTURES / 'ibm-creative.pdf').read_bytes())
        _, image = analyze_image(data)
        regions, typography = pdf_regions(lines, image, 360)
        self.assertEqual(source['text_source'], 'embedded_pdf')
        self.assertEqual(len(regions), 4)
        self.assertTrue(all(r.source == 'embedded_pdf' for r in regions))
        review = evaluate_brand(profile,image,regions,use_model=False,logo_match=match,typography=typography)
        checks = {check['area']:check for check in review['checks']}
        self.assertEqual(checks['typography']['status'], 'pass')
        self.assertEqual(checks['composition']['status'], 'pass')
        self.assertIn('L1', checks['logo']['evidence_ids'])

    def test_rts_source_font_disagrees_and_partial_logo_cannot_pass(self):
        profile = self.profile('rts')
        data, lines, _ = open_creative_page((FIXTURES / 'rts-creative.pdf').read_bytes())
        _, image = analyze_image(data)
        regions, typography = pdf_regions(lines,image,360)
        self.assertTrue({'UNLEASH','FULL','KEYPANEL','POWER'}.issubset({r.text for r in regions}))
        review = evaluate_brand(profile,image,regions,use_model=False,typography=typography)
        checks = {check['area']:check for check in review['checks']}
        self.assertEqual(checks['typography']['status'], 'fail')
        self.assertIn('NunitoSans', checks['typography']['observation'])
        self.assertEqual(checks['logo']['status'], 'needs_review')
        self.assertEqual(checks['logo']['logo_measurement']['match_quality'], 'partial_or_uncertain')


if __name__ == '__main__':
    unittest.main()
