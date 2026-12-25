import io
import base64
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw

from brandqa.azure import build_conclusion
from brandqa.logo_evidence import locate_logo
from brandqa.recommendations import RuleReview, RuleReviews, review_recommendations, preview_readability_finding, continuous_pdf_title, review_title_hierarchy, qualify_contrast_recommendation


class RecommendationTests(unittest.TestCase):
    profile = {'rules':{'logo':'Preserve supplied logo artwork and tagline lockup.', 'colors':'Use blue.'}}

    def test_glaston_conflict_is_held_without_a_model(self):
        finding = {'category':'Typography', 'status':'needs_attention', 'reference_status':'valid_references',
            'observation':'The logo tagline appears small.', 'recommendation':'Increase the font weight or spacing of the tagline.',
            'interpretation':'May improve visibility.', 'uncertainty':'Inspect at intended size.', 'evidence_ids':['T1']}
        with patch('brandqa.azure.azure_client', side_effect=AssertionError('No call needed')):
            review_recommendations({'findings':[finding]}, None, self.profile)
        self.assertEqual(finding['brand_recommendation_review']['status'], 'conflict')
        self.assertEqual(build_conclusion([finding])['next_steps'], [])

    def test_policy_review_is_batched_and_missing_ids_are_held(self):
        findings = [{'recommendation':'Increase body copy spacing.'},{'recommendation':'Use red background.'}]
        class Model:
            def parse(self, **kwargs):
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(refusal=None,parsed=RuleReviews(reviews=[
                    RuleReview(recommendation_id='R1',status='compatible',rule_areas=[],reason='No conflict apparent.'),
                ])))])
        client=SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Model())))
        review_recommendations({'findings':findings}, None, self.profile, client=client)
        self.assertEqual(findings[0]['brand_recommendation_review']['status'], 'compatible')
        self.assertEqual(findings[1]['brand_recommendation_review']['status'], 'needs_review')

    def test_original_report_guard_applies_to_design_and_audience(self):
        design={'recommendation':'Recolour the logo.'}
        audience={'recommendation':'Increase logo tagline font weight.'}
        analysis={'design_breakdown':{'areas':[{'items':[design]}]}}
        review_recommendations(analysis,{'findings':[audience]},self.profile,legacy=True)
        self.assertEqual(design['brand_recommendation_review']['status'],'conflict')
        self.assertEqual(audience['brand_recommendation_review']['status'],'conflict')

    def test_color_change_without_allowed_value_is_held(self):
        finding = {'recommendation':'Consider increasing the gray-blue block’s color value, font weight, or scale for the heading.'}
        profile = {'rules':{'colors':'Use blue #00516C.'}}
        with patch('brandqa.azure.azure_client', side_effect=AssertionError('No call needed')):
            review_recommendations({'findings':[finding]},None,profile)
        self.assertEqual(finding['brand_recommendation_review']['status'],'needs_review')

    def test_small_text_recommendation_targets_only_usable_regions(self):
        def region(id, text, confidence, box):
            return SimpleNamespace(id=id, text=text, confidence=confidence, box=box, preview_height_px=6.2)
        regions = [region('T1','A readable support phrase',.95,[10,10,80,20]),
                   region('T2','Approved company logo',.98,[100,100,140,120]),
                   region('T3','Unreliable text region',.4,[10,40,80,50])]
        finding = preview_readability_finding(regions, {'layout':{'small_preview_regions':['T1','T2','T3']},
            'logo_match':{'status':'candidate','box':[90,90,150,130]}})
        self.assertEqual(finding['evidence_ids'], ['T1'])
        self.assertIn('6.2 px', finding['observation'])
        self.assertIn('preserv',finding['recommendation'])
        self.assertEqual(finding['principle_ids'], ['type_preview'])

    def test_feed_size_skips_packaging_and_keeps_small_offer_optional(self):
        from brandqa.recommendations import focus_readability
        regions = [SimpleNamespace(id=str(i), text=text, confidence=.98, preview_height_px=size)
                   for i,(text,size) in enumerate([('Whey Protein Isolate',3),('Up to ₹500',4),('Shop now',8)])]
        analysis = {'findings':[{'category':'Preview readability'},
                                {'category':'Creative: typography','observation':'Small product labels'}]}
        focus_readability(analysis,regions,{})
        self.assertEqual([f['evidence_ids'] for f in analysis['findings']], [['1']])
        self.assertEqual(analysis['findings'][0]['status'],'uncertain')
        focus_readability(analysis,regions[:1],{})
        self.assertEqual(analysis['findings'],[])

    def test_wrapped_pdf_title_does_not_create_false_subheading_issue(self):
        lines = [
            {'region_id':'T1','text':'A guide to','box':[10,10,100,30],'fonts':{'BrandSans':7}},
            {'region_id':'T2','text':'better creative','box':[10,40,130,60],'fonts':{'BrandSans':14}},
            {'region_id':'T3','text':'decisions','box':[11,70,90,90],'fonts':{'BrandSans':9}},
        ]
        measurements = {'creative_source':{'page':1,'page_count':12},'source_typography':{'lines':lines}}
        group = continuous_pdf_title(measurements)
        self.assertEqual(group['region_ids'],['T1','T2','T3'])
        finding={'category':'Creative: hierarchy','status':'needs_attention','observation':'Title and subheading have equal scale.','evidence_ids':['T1','T2','T3']}
        review_title_hierarchy(finding,group)
        self.assertEqual(finding['verification']['verdict'],'uncertain')
        lines[1]['text']='Separate heading'
        self.assertIsNone(continuous_pdf_title(measurements))

    def test_unavailable_contrast_requires_targeted_conditional_change(self):
        finding={'category':'Creative: contrast','status':'needs_attention','recommendation':'Add an overlay behind all body copy.','evidence_ids':['T1']}
        qualify_contrast_recommendation(finding,{'regions':[{'region_id':'T1','contrast':{'status':'unavailable'}}]})
        self.assertEqual(finding['original_recommendation'],'Add an overlay behind all body copy.')
        self.assertIn('Where separation is inadequate',finding['recommendation'])
        self.assertEqual(finding['contrast_review']['unavailable_regions'],['T1'])

    def test_measured_issue_held_by_brand_is_a_review_action(self):
        finding={'category':'Preview readability','status':'needs_attention',
            'observation':'T1 has a measured height of 4.5 px.','recommendation':'Enlarge text.',
            'interpretation':'Possible readability risk.','uncertainty':'Placement assumed.',
            'evidence_ids':['T1'],'reference_status':'valid_references','verification':{'verdict':'supported'},
            'method':'local preview measurement','brand_recommendation_review':{'status':'needs_review','reason':'Confirm type scale.'}}
        result=build_conclusion([finding])
        self.assertEqual(result['next_steps'],[])
        self.assertEqual(result['review_steps'][0]['evidence_ids'],['T1'])
        self.assertEqual(result['review_steps'][0]['reason'],'Confirm type scale.')


class LogoTests(unittest.TestCase):
    def test_local_match_locates_original_logo(self):
        logo=Image.new('RGB',(100,70),'white')
        draw=ImageDraw.Draw(logo)
        draw.polygon([(10,10),(40,10),(40,30),(22,30),(22,60),(10,60)],fill='#145678')
        draw.rectangle((55,13,85,20),fill='#037C9C')
        draw.rectangle((65,40,85,60),fill='#122D49')
        buf=io.BytesIO();logo.save(buf,format='PNG')
        ref='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
        image=Image.new('RGB',(400,300),'white');image.paste(logo,(230,160))
        result=locate_logo(image,ref)
        self.assertEqual(result['status'],'candidate')
        self.assertGreater(result['similarity'],.8)
        self.assertLess(abs(result['box'][0]-240),5)
        self.assertLess(abs(result['box'][1]-170),5)
        self.assertTrue(result['foreground_palette'])

if __name__ == '__main__':unittest.main()
