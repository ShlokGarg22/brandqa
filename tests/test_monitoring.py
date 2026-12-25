import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from brandqa.api import app
from brandqa.monitoring import MonitoringConfig, alerts, dashboard, metrics, parse_csv, validate_config
from brandqa.store import ReportStore

CSV = b'creative,date,impressions,clicks,conversions,spend,revenue\nA,2026-01-01,100,10,2,20,100\nA,2026-01-02,900,90,8,180,300\nB,2026-01-01,50,0,0,0,0\n'


class MonitoringTests(unittest.TestCase):
    def test_metrics_use_aggregate_counts_and_handle_zero(self):
        rows = parse_csv(CSV)
        m = metrics(rows[:2])
        self.assertEqual((m['ctr'], m['cpc'], m['conversion_rate'], m['cpa'], m['roas']), (10, 2, 10, 20, 2))
        zero = metrics(rows[2:])
        self.assertEqual(zero['ctr'], 0)
        self.assertIsNone(zero['cpc'])
        self.assertIsNone(zero['cpa'])
        self.assertIsNone(zero['roas'])

    def test_alert_direction_threshold_and_zero_denominator(self):
        rows = parse_csv(CSV)
        c = MonitoringConfig(targets={'ctr': 12, 'cpc': 1, 'cpa': 30, 'roas': 3}, min_impressions=1000, min_clicks=100, min_conversions=11).model_dump()
        a = {x['metric']: x['status'] for x in alerts(metrics(rows[:2]), c)}
        self.assertEqual(a, {'ctr': 'below_target', 'cpc': 'below_target', 'cpa': 'insufficient_data', 'roas': 'below_target'})
        b = {x['metric']: x['status'] for x in alerts(metrics(rows[2:]), c)}
        self.assertEqual(b['ctr'], 'insufficient_data')
        self.assertEqual(b['cpc'], 'unavailable')
        self.assertEqual(b['roas'], 'unavailable')

    def test_invalid_csv_is_rejected(self):
        for bad in [b'', b'creative,date\nA,2026-01-01', CSV + b'A,2026-01-01,1,1,1,1,1\n',
                    CSV.replace(b'2026-01-01', b'20260101', 1), CSV.replace(b'100,10,2', b'100,101,2', 1),
                    CSV.replace(b'100,10,2', b'100,-1,2', 1), CSV.replace(b'20,100', b'nan,100', 1),
                    CSV.replace(b'20,100', b',100', 1)]:
            with self.subTest(bad=bad[:30]), self.assertRaises(ValueError): parse_csv(bad)

    def test_config_rejects_bad_matches_and_targets(self):
        with tempfile.TemporaryDirectory() as d:
            store = ReportStore(Path(d)/'test.db'); rows = parse_csv(CSV)
            with self.assertRaises(ValueError): validate_config(MonitoringConfig(targets={'ctr': 101}), rows, store)
            with self.assertRaises(ValueError): validate_config(MonitoringConfig(matches={'unknown': {'report_id':'bad','image_index':0}}), rows, store)
            with self.assertRaises(ValueError): validate_config(MonitoringConfig(matches={'A': {'report_id':'bad','image_index':0}}), rows, store)

    def test_import_match_save_reopen_and_alerts(self):
        with tempfile.TemporaryDirectory() as d, patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(d)/'test.db')):
            store=ReportStore(Path(d)/'test.db'); report_id=store.save({'images':[{'name':'ad.png'}]}, [('ad.png', b'image')])
            client=TestClient(app)
            preflight=client.options('/api/monitoring/example', headers={'Origin':'http://127.0.0.1:3000', 'Access-Control-Request-Method':'PUT', 'Access-Control-Request-Headers':'content-type'})
            self.assertEqual(preflight.status_code, 200)
            r=client.post('/api/monitoring/import', files={'file':('campaign.csv', io.BytesIO(CSV), 'text/csv')})
            self.assertEqual(r.status_code, 200, r.text)
            dataset=r.json(); self.assertEqual(len(dataset['creatives']), 2)
            self.assertIsNone(dataset['creatives'][0]['match'])
            self.assertEqual(client.get('/api/monitoring/creatives').json()[0]['name'], 'ad.png')
            config=dataset['config']; config['targets']={'ctr':12}; config['matches']={'A':{'report_id':report_id,'image_index':0}}
            updated=client.put('/api/monitoring/'+dataset['id'], json=config)
            self.assertEqual(updated.status_code, 200, updated.text)
            reopened=client.get('/api/monitoring/'+dataset['id']).json()
            self.assertEqual(reopened['creatives'][0]['match']['report_id'], report_id)
            self.assertEqual(reopened['creatives'][0]['alerts'][0]['status'], 'below_target')
            self.assertIsNone(reopened['creatives'][1]['match'])
            self.assertEqual(len(client.get('/api/monitoring').json()), 1)
            self.assertEqual(client.post('/api/monitoring/import',files={'file':('bad.csv',b'bad','text/csv')}).status_code,400)

    def test_company_scoped_replay_append_baseline_and_diagnosis(self):
        with tempfile.TemporaryDirectory() as d, patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(d)/'test.db')):
            store=ReportStore(Path(d)/'test.db')
            brand=store.save_brand({'name':'Demo'})['id']; other=store.save_brand({'name':'Other'})['id']
            context={'name':'Earlier campaign','objective':'Awareness','audience':'Runners','channel':'Social','currency':'USD','sample_data':True,'metric':'ctr'}
            prior_rows=parse_csv(CSV.replace(b'2026-01-01', b'2025-12-01').replace(b'2026-01-02',b'2025-12-02'))
            baseline=store.save_historical_campaign(brand,'digest',{'context':context,'date_start':'2025-12-01','date_end':'2025-12-02','totals':metrics(prior_rows),'creatives':[]},[])
            finding={'category':'Messaging: clarity','status':'needs_attention','observation':'Headline is difficult to read.', 'evidence_ids':['T1'],'reference_status':'valid_references','verification':{'verdict':'supported'},'recommendation':'Test headline contrast.'}
            report=store.save({'brand_profile':{'id':brand},'images':[{'name':'ad.png','analysis':{'findings':[finding]}}]},[('ad.png',b'image')])
            client=TestClient(app)
            response=client.post('/api/monitoring/import',data={'brand_id':brand,'sample_data':'true'},files={'file':('sample.csv',CSV)})
            self.assertEqual(response.status_code,200,response.text)
            dataset=response.json(); url='/api/monitoring/'+dataset['id']; query={'brand_id':brand}
            self.assertEqual(len(client.get('/api/monitoring',params=query).json()),1)
            self.assertEqual(client.get('/api/monitoring',params={'brand_id':other}).json(),[])
            self.assertEqual(client.get(url,params={'brand_id':other}).status_code,404)
            config=dataset['config']|{k:context[k] for k in ('objective','audience','channel','currency')}|{'baseline_id':baseline['id'],'targets':{'ctr':12},'matches':{'A':{'report_id':report,'image_index':0}},'alert_tolerance_pct':5}
            saved=client.put(url,params=query,json=config)
            self.assertEqual(saved.status_code,200,saved.text)
            result=saved.json(); self.assertEqual(result['baseline']['id'],baseline['id'])
            self.assertEqual(result['creatives'][0]['diagnosis'][0]['evidence'][0]['evidence_ids'],['T1'])
            self.assertEqual(client.put(url,params=query,json={**config,'sample_data':False}).status_code,400)
            replay=client.get(url,params={**query,'through':'2026-01-01'}).json()
            self.assertEqual(replay['totals']['impressions'],150)
            self.assertEqual(replay['creatives'][0]['alerts'][0]['status'],'insufficient_data')
            new=CSV.splitlines()[0]+b'\nA,2026-01-03,1000,20,1,30,50\n'
            append=client.post(url+'/append',params=query,files={'file':('next.csv',new)})
            self.assertEqual(append.status_code,200,append.text)
            self.assertEqual(append.json()['added_rows'],1)
            self.assertEqual(append.json()['creatives'][0]['metrics']['ctr'],6)
            duplicate=client.post(url+'/append',params=query,files={'file':('next.csv',new)})
            self.assertEqual(duplicate.json()['added_rows'],0)
            conflict=client.post(url+'/append',params=query,files={'file':('next.csv',new.replace(b'1000,20',b'1000,21'))})
            self.assertEqual(conflict.status_code,400)
            self.assertEqual(client.get(url,params=query).json()['creatives'][0]['metrics']['ctr'],6)


if __name__ == '__main__': unittest.main()
