import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch
from fastapi.testclient import TestClient
import httpx
from brandqa.api import app
from brandqa.meta_ads import MetaRequest, fetch_meta
from brandqa.monitoring import metrics
from brandqa.store import ReportStore


class MetaAdsTests(unittest.TestCase):
    def test_paged_results_and_missing_purchase_metrics(self):
        requests=[]
        def handler(req):
            requests.append(req)
            if req.url.path.endswith('/act_123'):
                return httpx.Response(200,json={'id':'act_123','name':'Demo','currency':'INR','account_status':1})
            row={'ad_id':'456','ad_name':'Ad','publisher_platform':'facebook','date_start':'2026-06-01','date_stop':'2026-06-01','impressions':'1000','clicks':'20','spend':'100','account_currency':'INR'}
            if 'after' not in req.url.params:
                return httpx.Response(200,json={'data':[row],'paging':{'next':'https://untrusted.invalid/','cursors':{'after':'abc'}}})
            return httpx.Response(200,json={'data':[row|{'publisher_platform':'instagram','actions':[{'action_type':'purchase','value':'2'}],'action_values':[{'action_type':'purchase','value':'300'}]}]})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result=fetch_meta(MetaRequest(token='test-token',account_id='123'),client)
        self.assertEqual(len(result['rows']),2)
        self.assertTrue(all(r.url.host=='graph.facebook.com' for r in requests))
        self.assertIsNone(result['rows'][0]['conversions'])
        self.assertEqual(result['rows'][1]['conversions'],2)
        self.assertEqual(metrics(result['rows'])['ctr'],2)
        self.assertIsNone(metrics(result['rows'])['roas'])

    def test_empty_account_and_snapshot_import(self):
        with tempfile.TemporaryDirectory() as root, patch('brandqa.api.ReportStore',side_effect=lambda:ReportStore(Path(root)/'test.db')):
            s=ReportStore(Path(root)/'test.db'); b=s.save_brand({'name':'Demo'})['id']; client=TestClient(app)
            account={'id':'act_123','name':'Demo','currency':'INR','status':1}; request={'token':'test-token','account_id':'123','brand_id':b}
            with patch('brandqa.api.fetch_meta',return_value={'account':account,'rows':[],'days':30}):
                r=client.post('/api/monitoring/meta',json=request);self.assertEqual(r.status_code,200,r.text);self.assertIsNone(r.json()['dataset']);self.assertEqual(s.list_monitoring(b),[])
            rows=[{'creative':'facebook · Ad [456]','date':'2026-06-01','impressions':1000,'clicks':20,'spend':'100','conversions':None,'revenue':None}]
            with patch('brandqa.api.fetch_meta',return_value={'account':account,'rows':rows,'days':30}):
                r=client.post('/api/monitoring/meta',json=request);self.assertEqual(r.status_code,200,r.text);d=r.json()['dataset']
                self.assertEqual(d['config']['meta_account_id'],'act_123');self.assertEqual(d['totals']['ctr'],2);self.assertIsNone(d['totals']['cpa']);self.assertNotIn('test-token',str(s.get_monitoring(d['id'])))
                cfg=d['config'];cfg['targets']={'ctr':3,'cpa':10};r=client.put('/api/monitoring/'+d['id'],json=cfg);self.assertEqual(r.status_code,200,r.text);self.assertEqual([a['status'] for a in r.json()['creatives'][0]['alerts']],['below_target','unavailable'])


if __name__=='__main__': unittest.main()
