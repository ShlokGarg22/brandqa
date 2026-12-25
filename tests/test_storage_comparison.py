import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from brandqa import api
from brandqa.azure import SetComparison, SetFinding, compare_with_azure
from brandqa.regions import measurements, regions_from_result
from brandqa.store import ReportStore


class StorageComparisonTests(unittest.TestCase):
    def test_saved_creative_comparison_preserves_new_review_and_workspace_scope(self):
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor() as worker:
            store = ReportStore(Path(directory) / 'reports.db')
            brand = store.save_brand(api.validate_profile(api.BrandProfile(name='First', rules={})))
            other = store.save_brand(api.validate_profile(api.BrandProfile(name='Second', rules={})))
            image = BytesIO()
            Image.new('RGB', (80, 60), 'red').save(image, format='PNG')
            data = image.getvalue()
            report_id = store.save({'images': [{'name': 'previous.png'}], 'brand_profile': brand},
                                   [('previous.png', data)])
            with patch.object(api, 'ReportStore', return_value=store), patch.object(api, '_workers', worker), patch.object(api, 'detect_text', return_value=[]), patch.object(api, 'ocr_engine'):
                client = TestClient(api.app)
                options = {'reference_report_id': report_id, 'compare_set': 'false', 'use_azure': 'false'}
                upload = {'files': ('new.png', data, 'image/png')}
                blocked = client.post('/api/analyze', data={**options, 'brand_id': other['id']}, files=upload)
                self.assertEqual(blocked.status_code, 404)
                response = client.post('/api/analyze', data={**options, 'brand_id': brand['id']}, files=upload)
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertEqual([item['name'] for item in result['images']], ['new.png'])
                self.assertFalse(result['compare_set'])
                self.assertEqual(result['previous_comparison']['exact_matches'], ['I1'])
                self.assertEqual(result['previous_comparison']['name'], 'previous.png')
                self.assertEqual(client.get('/api/reports/' + result['id']).json()['previous_comparison'],
                                 result['previous_comparison'])

    def test_store_round_trip_and_order(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reports.db"
            store = ReportStore(path)
            payload = {"images": [{"name": "a"}, {"name": "b"}], "context": "test"}
            report_id = store.save(payload, [("a", b"one"), ("b", b"two")])
            reopened = ReportStore(path)
            self.assertEqual(reopened.load(report_id), (payload, [("a", b"one"), ("b", b"two")]))
            self.assertEqual(reopened.list_reports()[0]["image_count"], 2)
            with self.assertRaises(ValueError):
                store.save(payload, [])
            self.assertEqual(len(reopened.list_reports()), 1)

    def test_coverage_uses_union(self):
        image = Image.new("RGB", (100, 100), "white")
        data = {"rec_texts": ["A", "B"], "rec_scores": [0.9, 0.9],
                "rec_polys": [[[10, 10], [30, 10], [30, 30], [10, 30]],
                              [[10, 10], [30, 10], [30, 30], [10, 30]]]}
        regions = regions_from_result(data, image, 50)
        stats = measurements(image, regions)
        self.assertGreater(stats["text_polygon_coverage_fraction"], 0.04)
        self.assertLess(stats["text_polygon_coverage_fraction"], 0.05)
        self.assertEqual(stats["region_pairs"][0]["box_gap_px"], 0)

    def test_report_history_is_scoped_to_company_and_preserves_legacy(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / 'reports.db')
            first = store.save({'images': [{'name': 'first.jpg'}], 'brand_profile': {'id': 'a'}}, [('first.jpg', b'a')])
            second = store.save({'images': [{'name': 'second.jpg'}], 'brand_profile': {'id': 'b'}}, [('second.jpg', b'b')])
            legacy = store.save({'images': [{'name': 'old.jpg'}]}, [('old.jpg', b'c')])
            self.assertEqual([r['id'] for r in store.list_reports('a')], [first])
            self.assertEqual([r['id'] for r in store.list_reports('b')], [second])
            self.assertEqual([r['id'] for r in store.list_reports('')], [legacy])
            self.assertEqual(store.list_reports('a')[0]['name'], 'first.jpg')
            self.assertEqual(len(store.list_reports()), 3)

    def test_batched_comparison_validates_references(self):
        image = Image.new("RGB", (10, 10))
        finding = SetFinding(theme="CTA", observation="Both use a CTA", image_ids=["I1", "I999"], evidence="CTA text", uncertainty="OCR may be wrong")
        message = SimpleNamespace(refusal=None, parsed=SetComparison(summary="Comparison", similarities=[finding], differences=[]))
        class Completions:
            calls = 0
            def parse(self, **kwargs):
                self.calls += 1
                return SimpleNamespace(choices=[SimpleNamespace(message=message)])
        completions = Completions()
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=completions)))
        items = [{"id": f"I{i}", "image": image, "ocr": [], "summary": ""} for i in range(1, 10)]
        result = compare_with_azure(items, client=client)
        self.assertEqual(completions.calls, 2)
        self.assertEqual(result["batches"][1]["batch_image_ids"], ["I1", "I9"])
        self.assertEqual(result["batches"][0]["similarities"][0]["reference_status"], "unsupported_reference")


if __name__ == "__main__":
    unittest.main()
