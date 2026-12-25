import io
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient
from PIL import Image

from brandqa.api import app
from brandqa.store import ReportStore


class ApiTests(unittest.TestCase):
    def test_busy_analysis_returns_429(self):
        with patch("brandqa.api._analysis_busy", True):
            img = Image.new("RGB", (10, 10), "white")
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            response = TestClient(app).post("/api/analyze", files=[("files", ("test.png", buffer.getvalue(), "image/png"))])
            self.assertEqual(response.status_code, 429)
            self.assertIn("still running", response.json()["detail"])

    def test_upload_persists_and_recovers_image(self):
        img = Image.new("RGB", (100, 100), "white")
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        with ThreadPoolExecutor(max_workers=1) as executor, tempfile.TemporaryDirectory() as directory, \
             patch("brandqa.api._workers", executor), \
             patch("brandqa.api.ReportStore", side_effect=lambda: ReportStore(Path(directory) / "test.db")), \
             patch("brandqa.api.ocr_engine", return_value=object()), \
             patch("brandqa.api.detect_text", return_value=[]):
            client = TestClient(app)
            brief = {"objective": "Launch shoes", "audience": "Runners", "channel": "Instagram", "key_message": "Lightweight", "desired_action": "Visit site"}
            response = client.post("/api/analyze", files=[("files", ("test.png", buffer.getvalue(), "image/png"))], data={"use_azure": "false", "campaign_brief": json.dumps(brief)})
            self.assertEqual(response.status_code, 200, response.text)
            report_id = response.json()["id"]
            self.assertEqual(client.get(f"/api/reports/{report_id}").json()["images"][0]["name"], "test.png")
            saved_brief = client.get(f"/api/reports/{report_id}").json()["campaign_brief"]
            self.assertTrue(all(saved_brief[key] == value for key, value in brief.items()))
            self.assertEqual(saved_brief['audience_needs'], '')
            self.assertEqual(client.get(f"/api/reports/{report_id}/images/0").content, buffer.getvalue())
            self.assertEqual(client.get(f"/api/reports/{report_id}/images/-1").status_code, 404)
            files = [("files", (name, buffer.getvalue(), "image/png")) for name in ("one.png", "two.png")]
            for compare_set in (False, True):
                with self.subTest(compare_set=compare_set):
                    response = client.post("/api/analyze", files=files, data={"use_azure":"false", "compare_set":str(compare_set).lower()})
                    self.assertEqual(response.status_code, 200, response.text)
                    saved = client.get(f"/api/reports/{response.json()['id']}").json()
                    self.assertEqual(len(saved['images']), 2)
                    self.assertEqual(saved['compare_set'], compare_set)
                    self.assertEqual(saved['comparison']['exact_duplicates'], [[1,2]] if compare_set else [])
                    if compare_set:
                        self.assertEqual(saved['semantic_comparison']['method'], 'exact_duplicate')
                    else:
                        self.assertIsNone(saved['semantic_comparison'])
            self.assertEqual(client.post("/api/analyze", files=[("files", ("bad.png", b"bad", "image/png"))]).status_code, 400)
            self.assertEqual(client.post("/api/analyze", files=[("files", ("test.png", buffer.getvalue(), "image/png"))], data={"campaign_brief": '{"objective": 5}'}).status_code, 400)
            self.assertEqual(client.post("/api/analyze", files=[("files", ("test.png", buffer.getvalue(), "image/png"))], data={"campaign_brief": '{"unknown": "x"}'}).status_code, 400)

    def test_brand_profile_report_snapshot_and_no_azure(self):
        img = Image.new('RGB', (100, 100), 'white')
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        with ThreadPoolExecutor(max_workers=1) as executor, tempfile.TemporaryDirectory() as directory, \
             patch('brandqa.api._workers', executor), \
             patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(directory) / 'test.db')), \
             patch('brandqa.api.ocr_engine', return_value=object()), \
             patch('brandqa.api.detect_text', return_value=[]):
            client = TestClient(app)
            profile = client.post('/api/brands', json={'name': 'Example', 'rules': {'logo': 'Show the logo'}})
            self.assertEqual(profile.status_code, 200)
            brand_id = profile.json()['id']
            self.assertEqual(len(client.get('/api/brands').json()), 1)
            competitor = client.post(f'/api/brands/{brand_id}/competitors', json={
                'name': 'Rival', 'market': 'IN', 'facebook_handles': ['rival'],
            }).json()
            capture = {'source_url': 'https://www.facebook.com/ads/library/?id=123456',
                       'advertiser_url': 'https://www.facebook.com/rival/', 'advertiser_name': 'Rival',
                       'platforms': ['facebook'], 'caption': 'Free delivery and comfort.',
                       'ad_status': 'active', 'observed': True}
            record = client.post(f'/api/brands/{brand_id}/competitors/{competitor["id"]}/captures',
                                 data={'metadata': json.dumps(capture)},
                                 files={'file': ('rival.png', buffer.getvalue(), 'image/png')})
            self.assertEqual(record.status_code, 200, record.text)
            result = client.post('/api/analyze', files=[('files', ('x.png', buffer.getvalue(), 'image/png'))],
                                 data={'use_azure': 'false', 'brand_id': brand_id})
            self.assertEqual(result.status_code, 200, result.text)
            payload = result.json()
            self.assertIsNone(payload['images'][0]['brand_consistency']['score'])
            self.assertEqual(payload['images'][0]['brand_consistency']['checks'][0]['status'], 'needs_review')
            snapshot = payload['competitor_context']['brands'][0]
            self.assertEqual(snapshot['name'], 'Rival')
            self.assertEqual(snapshot['records'], 1)
            self.assertEqual(snapshot['copy_signals'][0]['evidence'][0]['source_url'], capture['source_url'])
            separate_response = client.post('/api/brands', json={'name': 'Separate company', 'rules': {}})
            self.assertEqual(separate_response.status_code, 200, separate_response.text)
            separate = separate_response.json()
            separate_report = client.post('/api/analyze', files=[('files', ('x.png', buffer.getvalue(), 'image/png'))],
                                          data={'use_azure': 'false', 'brand_id': separate['id']}).json()
            self.assertEqual(separate_report['competitor_context']['brands'], [])
            client.put('/api/brands/' + brand_id, json={'name': 'Changed', 'rules': {}})
            reopened = client.get('/api/reports/' + payload['id']).json()
            self.assertEqual(reopened['brand_profile']['name'], 'Example')
            self.assertEqual(reopened['competitor_context']['brands'][0], snapshot)
            self.assertEqual(client.post('/api/analyze', files=[('files', ('x.png', buffer.getvalue(), 'image/png'))],
                                         data={'brand_id': 'missing'}).status_code, 404)

    def test_audience_context_is_preserved_and_unavailable_without_azure(self):
        image = Image.new('RGB', (20, 20), 'white'); buffer = io.BytesIO(); image.save(buffer, format='PNG')
        with ThreadPoolExecutor(max_workers=1) as executor, tempfile.TemporaryDirectory() as directory, \
             patch('brandqa.api._workers', executor), \
             patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(directory) / 'test.db')), \
             patch('brandqa.api.ocr_engine', return_value=object()), \
             patch('brandqa.api.detect_text', return_value=[]):
            client = TestClient(app)
            brief = {'audience': 'Runners', 'audience_needs': 'Comfort', 'audience_source': 'Interviews'}
            response = client.post('/api/analyze', files=[('files', ('x.png', buffer.getvalue(), 'image/png'))],
                                   data={'campaign_brief': json.dumps(brief), 'use_azure': 'false'})
            self.assertEqual(response.status_code, 200, response.text)
            payload = client.get('/api/reports/' + response.json()['id']).json()
            self.assertEqual(payload['images'][0]['audience_review']['status'], 'unavailable')
            self.assertEqual(payload['images'][0]['audience_review']['input']['audience_needs'], 'Comfort')
            self.assertEqual(len(payload['images'][0]['evaluation']['dimensions']), 7)

    def test_progress_reports_real_completed_job_and_rejects_invalid_id(self):
        image = Image.new('RGB', (20,20), 'white'); buffer = io.BytesIO(); image.save(buffer, format='PNG')
        with ThreadPoolExecutor(max_workers=1) as executor, tempfile.TemporaryDirectory() as directory, \
             patch('brandqa.api._workers', executor), \
             patch('brandqa.api._progress_dir', Path(directory) / 'progress'), \
             patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(directory) / 'test.db')), \
             patch('brandqa.api.ocr_engine', return_value=object()), \
             patch('brandqa.api.detect_text', return_value=[]):
            client = TestClient(app); job = str(uuid.uuid4())
            response = client.post('/api/analyze', files=[('files',('x.png',buffer.getvalue(),'image/png'))], data={'use_azure':'false','job_id':job})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(client.get('/api/progress/'+job).json(), {'stage':'Complete','image':1,'total':1})
            self.assertEqual(client.post('/api/analyze', files=[('files',('x.png',buffer.getvalue(),'image/png'))], data={'job_id':'not-a-uuid'}).status_code, 400)

    def test_agent_comparison_is_optional_and_persisted_with_baseline(self):
        image = Image.new('RGB', (20,20), 'white'); buffer = io.BytesIO(); image.save(buffer, format='PNG')
        with ThreadPoolExecutor(max_workers=1) as executor, tempfile.TemporaryDirectory() as directory, \
             patch('brandqa.api._workers', executor), \
             patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(directory) / 'test.db')), \
             patch('brandqa.api.ocr_engine', return_value=object()), \
             patch('brandqa.api.detect_text', return_value=[]), \
             patch('brandqa.api.analyze_with_azure', return_value={'summary':'test'}), \
             patch('brandqa.api.evaluate_audience', return_value={'status':'reviewed','findings':[]}), \
             patch('brandqa.api.run_workflow', return_value={'review_status':'completed','flagged':[]}) as workflow:
            client = TestClient(app)
            response = client.post('/api/analyze', files=[('files', ('x.png', buffer.getvalue(), 'image/png'))],
                                   data={'compare_agents': 'true'})
            self.assertEqual(response.status_code, 200, response.text)
            saved = client.get('/api/reports/' + response.json()['id']).json()
            self.assertTrue(saved['compare_agents'])
            self.assertEqual(saved['images'][0]['audience_review']['status'], 'reviewed')
            self.assertEqual(saved['images'][0]['multi_agent']['review_status'], 'completed')
            workflow.assert_called_once()

    def test_independent_reviews_run_concurrently(self):
        image = Image.new('RGB', (20,20), 'white'); buffer = io.BytesIO(); image.save(buffer, format='PNG')
        barrier = Barrier(2, timeout=5)
        def general(*args):
            barrier.wait()
            return {'summary':'general'}
        def audience(*args):
            barrier.wait()
            return {'status':'reviewed','findings':[]}
        with ThreadPoolExecutor(max_workers=1) as executor, tempfile.TemporaryDirectory() as directory, \
             patch('brandqa.api._workers', executor), \
             patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(directory) / 'test.db')), \
             patch('brandqa.api.ocr_engine', return_value=object()), \
             patch('brandqa.api.detect_text', return_value=[]), \
             patch('brandqa.api.analyze_with_azure', side_effect=general), \
             patch('brandqa.api.evaluate_audience', side_effect=audience):
            response = TestClient(app).post('/api/analyze', files=[('files', ('x.png', buffer.getvalue(), 'image/png'))])
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['images'][0]['analysis']['summary'], 'general')

    def test_company_profile_is_snapshotted_and_sent_as_context(self):
        image=Image.new('RGB',(20,20),'white'); buffer=io.BytesIO(); image.save(buffer,format='PNG')
        with ThreadPoolExecutor(max_workers=1) as executor, tempfile.TemporaryDirectory() as directory, \
             patch('brandqa.api._workers', executor), \
             patch('brandqa.api.ReportStore', side_effect=lambda: ReportStore(Path(directory)/'test.db')), \
             patch('brandqa.api.ocr_engine', return_value=object()), \
             patch('brandqa.api.detect_text', return_value=[]), \
             patch('brandqa.api.evaluate_brand', return_value={'checks':[]}), \
             patch('brandqa.api.analyze_with_azure', return_value={'summary':'test'}) as model:
            client=TestClient(app)
            profile=client.post('/api/brands',json={'name':'Example','rules':{},'company':{'description':'Shoes for runners','audience':'Runners'}}).json()
            self.assertEqual(client.get('/api/brands/'+profile['id']).json()['company']['description'],'Shoes for runners')
            result=client.post('/api/analyze',files=[('files',('x.png',buffer.getvalue(),'image/png'))],data={'brand_id':profile['id']})
            self.assertEqual(result.status_code,200,result.text)
            saved=client.get('/api/reports/'+result.json()['id']).json()
            self.assertEqual(saved['brand_profile']['company']['audience'],'Runners')
            self.assertIn('Shoes for runners',model.call_args.args[-1])


if __name__ == "__main__":
    unittest.main()
