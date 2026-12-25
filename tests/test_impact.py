import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from brandqa.analysis import analyze_image
from brandqa.api import app
from brandqa.impact import ImpactConfig, calculate_result, register_experiment, retrieve_impact, version_details
from brandqa.monitoring import Match
from brandqa.store import ReportStore

HEADER = b'creative,date,impressions,clicks,conversions,spend,revenue\n'
AB = HEADER + b'control,2026-06-05,10000,120,12,120,600\nvariant,2026-06-05,10000,180,18,144,900\ncontrol,2026-06-06,10000,120,12,120,600\nvariant,2026-06-06,10000,180,18,144,900\n'
BRIEF = {'objective':'Visit collection','audience':'Weekend hikers','channel':'Instagram'}


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'impact.db'
        self.store = ReportStore(self.path)
        self.brand = self.store.save_brand({'name':'Demo'})['id']
        self.other = self.store.save_brand({'name':'Other'})['id']
        self.control = self.make_version('original.png', ' '.join('word'+str(i) for i in range(30)), 10)
        self.variant = self.make_version('revised.png', 'Short message for weekend hikers', 20)
        self.new = self.make_version('new.png', ' '.join('word'+str(i) for i in range(20)), 30)
        self.profile = dict(name='Copy test', **BRIEF, currency='USD', metric='ctr', method='ab',
                            control=self.control, variant=self.variant, feature='copy_load', change_description='Shorten body copy',
                            start_date='2026-06-05', end_date='2026-06-06', sample_data=True, randomized=True,
                            same_conditions=True, independent_units=True, single_change=True, change_confirmed=True)

    def make_version(self, name, text, x, brand=None):
        image = Image.new('RGB', (120,120), '#153746')
        ImageDraw.Draw(image).rectangle((x,20,100,90),fill='#e8eee8')
        buf=io.BytesIO(); image.save(buf,format='PNG'); data=buf.getvalue()
        report,_=analyze_image(data)
        region={'id':'T1','text':text,'confidence':.97,'height_px':10}
        findings=[{'category':'Messaging: clarity','status':'needs_attention','observation':'Dense copy','recommendation':'Shorten body copy','evidence_ids':['T1'],'reference_status':'valid_references','verification':{'verdict':'supported'},'brand_recommendation_review':{'status':'compatible'}}]
        rid=self.store.save({'brand_profile':{'id':brand or self.brand},'campaign_brief':BRIEF,'images':[{'name':name,'image':report.to_dict(),'regions':[region],'measurements':{},'analysis':{'findings':findings}}]},[(name,data)])
        return {'report_id':rid,'image_index':0}

    def experiment(self, **changes):
        return register_experiment(self.store,self.brand,ImpactConfig.model_validate(self.profile|changes))

    def test_statistical_primary_result_and_approval(self):
        exp=self.experiment()
        result=calculate_result(exp,AB)
        self.assertEqual(result['outcome'],'variant_wins')
        self.assertAlmostEqual(result['control_metrics']['ctr'],1.2)
        self.assertAlmostEqual(result['variant_metrics']['ctr'],1.8)
        self.assertLess(result['statistics']['p_value'],.001)
        self.assertGreater(result['statistics']['ci_low_pp'],0)
        self.assertTrue(result['learning_eligible'])
        self.store.finish_impact(self.brand,exp['id'],result)
        self.store.review_impact(self.brand,exp['id'],'approved','Reviewed')
        current=version_details(self.store,self.brand,Match(**self.new))['description']
        experiments=self.store.list_impact(self.brand)
        self.assertEqual(retrieve_impact(experiments,current,BRIEF,'ctr'),[])
        lesson=retrieve_impact(experiments,current,BRIEF,'ctr',exp['id'])[0]
        self.assertEqual((lesson['current_group'],lesson['better_group']),('longer','concise'))
        self.assertEqual(lesson['experiment_id'],exp['id'])
        self.assertTrue(lesson['sample_data'])
        self.assertEqual(retrieve_impact(experiments,current,{**BRIEF,'channel':'Email'},'ctr',exp['id']),[])
        self.assertEqual(retrieve_impact(experiments,current,BRIEF,'cpc',exp['id']),[])
        self.store.review_impact(self.brand,exp['id'],'rejected','Revoked')
        self.assertEqual(retrieve_impact(self.store.list_impact(self.brand),current,BRIEF,'ctr',exp['id']),[])

    def test_inference_and_learning_gates(self):
        for change in ({'randomized':False},{'independent_units':False},{'same_conditions':False},{'metric':'roas'}):
            result=calculate_result(self.experiment(**change),AB)
            self.assertEqual(result['outcome'],'insufficient_evidence')
            self.assertFalse(result['learning_eligible'])
        result=calculate_result(self.experiment(single_change=False),AB)
        self.assertEqual(result['outcome'],'variant_wins');self.assertFalse(result['learning_eligible'])
        equal=AB.replace(b',180,18,144,900',b',120,12,120,600')
        self.assertEqual(calculate_result(self.experiment(),equal)['outcome'],'inconclusive')
        swapped=AB.replace(b'control',b'__').replace(b'variant',b'control').replace(b'__',b'variant')
        self.assertEqual(calculate_result(self.experiment(),swapped)['outcome'],'control_wins')
        before_after=HEADER+b'control,2026-06-05,20000,240,24,240,1200\nvariant,2026-06-06,20000,360,36,288,1800\n'
        result=calculate_result(self.experiment(method='before_after'),before_after)
        self.assertEqual(result['outcome'],'descriptive');self.assertIsNone(result['statistics'])
        incomplete=HEADER+b'control,2026-06-05,10000,120,12,120,600\nvariant,2026-06-06,10000,180,18,144,900\n'
        self.assertFalse(calculate_result(self.experiment(),incomplete)['learning_eligible'])
        with self.assertRaises(ValueError): calculate_result(self.experiment(method='before_after'),AB)
        with self.assertRaises(ValueError): calculate_result(self.experiment(),AB.replace(b'2026-06-06',b'2026-06-07'))

    def test_real_learning_and_conflicting_results(self):
        experiment=self.experiment(sample_data=False)
        result=calculate_result(experiment,AB)
        self.store.finish_impact(self.brand,experiment['id'],result)
        self.store.review_impact(self.brand,experiment['id'],'approved','Reviewed')
        current=version_details(self.store,self.brand,Match(**self.new))['description']
        lessons=retrieve_impact(self.store.list_impact(self.brand),current,BRIEF,'ctr')
        self.assertEqual(len(lessons),1)
        self.assertFalse(lessons[0]['sample_data'])
        # A contradictory controlled result cannot become a one-sided recommendation.
        contrary=self.experiment(name='Second run',sample_data=False)
        swapped=AB.replace(b'control',b'__').replace(b'variant',b'control').replace(b'__',b'variant')
        self.store.finish_impact(self.brand,contrary['id'],calculate_result(contrary,swapped))
        self.store.review_impact(self.brand,contrary['id'],'approved','Reviewed')
        self.assertEqual(retrieve_impact(self.store.list_impact(self.brand),current,BRIEF,'ctr'),[])

    def test_api_persistence_scope_and_immutable_results(self):
        with patch('brandqa.api.ReportStore',side_effect=lambda:ReportStore(self.path)):
            client=TestClient(app); root=f'/api/brands/{self.brand}/impact'; other=f'/api/brands/{self.other}/impact'
            version=client.get(root+'/version',params=self.control); self.assertEqual(version.status_code,200,version.text)
            recommendation=version.json()['recommendations'][0]['id']
            response=client.post(root,json=self.profile|{'recommendation_id':recommendation});self.assertEqual(response.status_code,200,response.text)
            exp=response.json();eid=exp['id'];self.assertEqual(exp['change']['recommendation']['id'],recommendation)
            self.assertEqual(client.post(root,json=self.profile|{'recommendation_id':recommendation}).json()['id'],eid)
            self.assertEqual(client.get(other+'/'+eid).status_code,404)
            self.assertEqual(client.post(other,json=self.profile).status_code,404)
            url=root+'/'+eid
            self.assertEqual(client.put(url+'/review',json={'status':'approved'}).status_code,400)
            submitted=client.post(url+'/results',files={'file':('ab.csv',AB)});self.assertEqual(submitted.status_code,200,submitted.text)
            same=client.post(url+'/results',files={'file':('ab.csv',AB.replace(b',120,600',b',120.00,600.00'))});self.assertEqual(same.status_code,200,same.text)
            conflict=client.post(url+'/results',files={'file':('ab.csv',AB.replace(b',180,18',b',181,18'))});self.assertEqual(conflict.status_code,400)
            approved=client.put(url+'/review',json={'status':'approved','notes':'Checked source measurements'});self.assertEqual(approved.status_code,200,approved.text)
            self.assertEqual(client.get(url).json()['review']['status'],'approved')
            self.assertEqual(client.get(other).json(),[])


if __name__ == '__main__': unittest.main()
