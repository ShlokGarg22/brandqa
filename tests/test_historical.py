import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from brandqa.api import app
from brandqa.historical import retrieve_history
from brandqa.store import ReportStore


CONTEXT = {'name':'Sample launch','objective':'Collection visits','audience':'Weekend hikers','channel':'Instagram feed',
           'currency':'USD','metric':'ctr','sample_data':True}
BRIEF = {key:CONTEXT[key] for key in ('objective','audience','channel')}


def descriptor(identity, feature, words, color):
    return {'sha256':identity,'fingerprint':{'phash':'0'*16,'thumbnail_rgb':[color]*768},'aspect_ratio':1,
            'words':words,'features':{'copy_load':feature,'text_scale':None,'text_contrast':None},'measurements':{},'text_available':True}


def creative(number, feature, ctr, impressions=10000):
    desc = descriptor(f'asset-{number}',feature,['trail','gear'] if feature=='longer' else ['hike'],number*10)
    return {'id':str(number),'name':f'{number}.png','description':desc,'metrics':{'ctr':ctr,'impressions':impressions,'clicks':100,'conversions':10,'spend':100},
            'date_start':'2026-01-01','date_end':'2026-01-02'}


def campaign():
    return {'id':'test-campaign','context':CONTEXT,'creatives':[creative(1,'concise',4),creative(2,'concise',3),creative(3,'longer',1),creative(4,'longer',1.2),creative(5,'concise',8,300)]}


class HistoricalTests(unittest.TestCase):
    def test_retrieval_uses_eligible_comparable_creatives_for_recommendations(self):
        query=descriptor('new','longer',['trail','gear'],32)
        result=retrieve_history('brand',query,BRIEF,'ctr',[campaign()],{'required_wording':'Include "EXPLORE THE RANGE".'})
        self.assertEqual(result['cohort']['eligible_count'],4)
        self.assertEqual(result['matches'][0]['name'],'3.png')
        pattern=result['patterns'][0]
        self.assertEqual([(g['value'],g['median'],g['count']) for g in pattern['groups']],[('concise',3.5,2),('longer',1.1,2)])
        self.assertEqual(len(result['recommendations']),1)
        self.assertIn('“EXPLORE THE RANGE”',result['recommendations'][0]['recommendation'])
        self.assertIn('3.50%',result['recommendations'][0]['observation'])
        low=next(c for c in result['evidence'] if c['name']=='5.png')
        self.assertNotIn(low['id'],result['recommendations'][0]['evidence_ids'])
        self.assertTrue(result['cohort']['sample_data'])

    def test_wrong_context_and_kpi_keep_similarity_but_disable_recommendations(self):
        query=descriptor('new','longer',['trail','gear'],32)
        for brief,metric in (({**BRIEF,'channel':'Search'},'ctr'),(BRIEF,'cpa'),({},'ctr')):
            result=retrieve_history('brand',query,brief,metric,[campaign()])
            self.assertEqual(result['status'],'context_missing')
            self.assertTrue(result['matches'])
            self.assertFalse(result['recommendations'])
            self.assertTrue(all(not c['comparable'] for c in result['matches']))

    def test_exact_asset_and_duplicate_imports_do_not_inflate_pattern(self):
        first=campaign()
        second={**first,'id':'duplicate-import'}
        result=retrieve_history('brand',first['creatives'][2]['description'],BRIEF,'ctr',[first,second])
        self.assertEqual(result['cohort']['creative_count'],5)
        self.assertEqual(result['cohort']['eligible_count'],3)
        self.assertTrue(result['matches'][0]['similarity']['same_asset'])
        self.assertFalse(result['patterns'])

    def test_sample_and_real_campaigns_do_not_mix(self):
        sample=campaign()
        real={**sample,'id':'real','context':{**CONTEXT,'sample_data':False},'creatives':[creative(9,'longer',2)]}
        result=retrieve_history('brand',descriptor('new','longer',['trail'],32),BRIEF,'ctr',[sample,real])
        self.assertFalse(result['cohort']['sample_data'])
        self.assertEqual(result['cohort']['creative_count'],1)

    def test_import_api_idempotency_company_isolation_and_report_snapshot(self):
        def image(color):
            buffer=io.BytesIO();Image.new('RGB',(64,64),color).save(buffer,format='PNG');return buffer.getvalue()
        assets=[('files',('a.png',image('red'),'image/png')),('files',('b.png',image('blue'),'image/png'))]
        csv=b'creative,date,impressions,clicks,conversions,spend,revenue\na.png,2026-01-01,1000,30,5,20,100\nb.png,2026-01-01,2000,40,8,30,200\n'
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(max_workers=1) as executor, \
                patch('brandqa.api._workers',executor),patch('brandqa.api.ReportStore',side_effect=lambda:ReportStore(Path(directory)/'history.db')), \
                patch('brandqa.historical.create_ocr',return_value=object()),patch('brandqa.historical.detect_text',return_value=[]), \
                patch('brandqa.api.ocr_engine',return_value=object()),patch('brandqa.api.detect_text',return_value=[]):
            client=TestClient(app)
            a=client.post('/api/brands',json={'name':'First','rules':{}}).json()['id']
            b=client.post('/api/brands',json={'name':'Second','rules':{}}).json()['id']
            path=f'/api/brands/{a}/history/import'
            upload=[('csv_file',('results.csv',csv,'text/csv')),*assets]
            invalid=client.post(path,data={'context':json.dumps(CONTEXT)},files=upload[:-1])
            self.assertEqual(invalid.status_code,400,invalid.text)
            self.assertEqual(client.get(f'/api/brands/{a}/history').json(),[])
            result=client.post(path,data={'context':json.dumps(CONTEXT)},files=upload)
            self.assertEqual(result.status_code,200,result.text)
            saved=result.json();self.assertEqual(len(saved['creatives']),2)
            self.assertEqual(client.post(path,data={'context':json.dumps(CONTEXT)},files=upload).json()['id'],saved['id'])
            self.assertEqual(len(client.get(f'/api/brands/{a}/history').json()),1)
            self.assertFalse(client.get(f'/api/brands/{b}/history').json())
            asset=f"/history/{saved['id']}/creative/{saved['creatives'][0]['id']}"
            self.assertEqual(client.get(f'/api/brands/{b}'+asset).status_code,404)
            self.assertEqual(client.get(f'/api/brands/{a}'+asset).content,assets[0][1][1])
            review=client.post('/api/analyze',data={'brand_id':a,'use_azure':'false','campaign_brief':json.dumps(BRIEF)},files={'files':('query.png',image('green'),'image/png')})
            self.assertEqual(review.status_code,200,review.text)
            report=client.get('/api/reports/'+review.json()['id']).json()
            history=report['images'][0]['historical']
            self.assertEqual(history['cohort']['eligible_count'],2)
            self.assertEqual(history['cohort']['metric_median'],2.5)
            self.assertFalse(history['recommendations'])
            self.assertTrue(next(d for d in report['images'][0]['evaluation']['dimensions'] if d['id']=='historical')['evidence_present'])
