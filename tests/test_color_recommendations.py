import unittest
from types import SimpleNamespace
from PIL import Image, ImageDraw, ImageFont
from brandqa.color_evidence import check_color_claim, check_recommendation
from brandqa.contrast import estimate_text_color
from brandqa.azure import build_conclusion


class ColorRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new('RGB', (400,100), 'white')
        try: font=ImageFont.truetype('arial.ttf', 30)
        except OSError: font=ImageFont.load_default(size=30)
        ImageDraw.Draw(self.image).text((15,20),'HELLO WORLD',font=font,fill='black')
        self.region = SimpleNamespace(id='T1', text='HELLO WORLD', confidence=.99, box=[10,15,240,65])

    def test_detects_conflicting_and_consistent_text_claims(self):
        estimate = estimate_text_color(self.image,self.region)
        self.assertEqual(estimate['status'],'estimated')
        self.assertEqual(estimate['text_tone'],'dark')
        bad = check_color_claim({'observation':'HELLO WORLD line is white lettering.'}, self.image,[self.region],['IMAGE'])
        self.assertEqual(bad['status'],'conflict')
        good = check_color_claim({'observation':'HELLO WORLD line is black text.'}, self.image,[self.region],['T1'])
        self.assertEqual(good['status'],'consistent')
        self.assertIsNone(check_color_claim({'observation':'The white background surrounds HELLO WORLD.'},self.image,[self.region],['T1']))

    def test_low_confidence_and_ambiguous_region_abstain(self):
        self.region.confidence=.4
        result=check_color_claim({'observation':'HELLO WORLD line is white text.'},self.image,[self.region],['T1'])
        self.assertEqual(result['status'],'unavailable')
        self.region.confidence=.99
        other=SimpleNamespace(id='T2',text='HELLO WORLD',confidence=.99,box=self.region.box)
        self.assertEqual(check_color_claim({'observation':'HELLO WORLD line is white text.'},self.image,[self.region,other],['IMAGE'])['status'],'unavailable')

    def test_white_text_on_dark_background_and_tiny_regions(self):
        image=Image.new('RGB',(400,100),'black')
        try: font=ImageFont.truetype('arial.ttf',30)
        except OSError: font=ImageFont.load_default(size=30)
        ImageDraw.Draw(image).text((15,20),'HELLO WORLD',font=font,fill='white')
        estimate=estimate_text_color(image,self.region)
        self.assertEqual(estimate['status'],'estimated')
        self.assertEqual((estimate['text_tone'],estimate['background_tone']),('light','dark'))
        tiny=SimpleNamespace(id='T2',text='Hi',confidence=.99,box=[0,0,8,8])
        self.assertEqual(estimate_text_color(image,tiny)['status'],'unavailable')

    def test_busy_background_abstains(self):
        import numpy as np
        rng=np.random.default_rng(9)
        noisy=Image.fromarray(rng.integers(0,256,(100,400,3),dtype=np.uint8))
        self.assertEqual(estimate_text_color(noisy,self.region)['status'],'unavailable')

    def test_summary_contains_issue_change_validation_and_skips_conflict(self):
        base={'category':'Typography','status':'needs_attention','observation':'Small headline','evidence_ids':['T1'],
              'reference_status':'valid_references','interpretation':'May be hard to read','recommendation':'Increase size',
              'validation':'Test at intended size','uncertainty':'Viewer testing needed'}
        result=build_conclusion([base]); step=result['next_steps'][0]
        self.assertEqual((step['issue'],step['change'],step['validation']),('Small headline','Increase size','Test at intended size'))
        result=build_conclusion([{**base,'color_evidence_review':{'status':'conflict'}}])
        self.assertEqual(result['next_steps'],[])
        self.assertEqual(result['review_count'],1)

    def test_unsupported_contrast_advice_is_held_for_review(self):
        item={'recommendation':'Increase contrast behind the headline', 'evidence_ids':['T1']}
        measurements={'regions':[{'region_id':'T1','text_color':{'status':'estimated','estimated_ratio':15}}]}
        self.assertEqual(check_recommendation(item,measurements)['status'],'needs_review')
        measurements['regions'][0]['text_color']['status']='unavailable'
        self.assertIsNone(check_recommendation(item,measurements))
        measurements['regions'][0]['text_color']={'status':'estimated','estimated_ratio':3}
        self.assertIsNone(check_recommendation(item,measurements))


if __name__=='__main__':unittest.main()
