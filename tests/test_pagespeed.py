import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from brandqa.api import app
from brandqa.pagespeed import CATEGORIES, ENDPOINT, _measurements
from brandqa.store import ReportStore


class PageSpeedTests(unittest.TestCase):
    def test_google_scores_and_metrics_preserve_zero_and_missing(self):
        def respond(request):
            self.assertEqual(str(request.url.copy_with(query=None)), ENDPOINT)
            self.assertEqual(request.url.params["strategy"], "mobile")
            self.assertEqual(request.url.params["key"], "test-key")
            self.assertEqual(tuple(request.url.params.get_list("category")), CATEGORIES)
            return httpx.Response(200, json={"lighthouseResult": {
                "categories": {"performance": {"score": .72}, "seo": {"score": 0},
                               "accessibility": {"score": None}},
                "audits": {"largest-contentful-paint": {"numericValue": 2130.5},
                           "cumulative-layout-shift": {"numericValue": 0}},
            }})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            result = _measurements(client, "https://example.com", "mobile", "test-key")
        self.assertEqual(result["scores"], {"performance": 72, "seo": 0})
        self.assertEqual(result["metrics"], {"largest_contentful_paint_ms": 2130.5, "cumulative_layout_shift": 0})
        self.assertIsNone(result["error"])

    def test_quota_and_timeout(self):
        def timeout(request):
            raise httpx.ReadTimeout("timeout", request=request)

        with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
            self.assertIn("timed out", _measurements(client, "https://example.com", "desktop", "")["error"])
        with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(429))) as client:
            result = _measurements(client, "https://example.com", "mobile", "")
        self.assertIn("PAGESPEED_API_KEY", result["error"])
        self.assertEqual(result["scores"], {})

    def test_saved_audit_runs_pagespeed_with_company_scope(self):
        source = {"url": "https://example.com", "review": {"recommendations": []}}
        result = {"checked_at": "2026-12-23T00:00:00Z", "devices": [
            {"device": "mobile", "scores": {"performance": 0}, "metrics": {}, "error": None},
            {"device": "desktop", "scores": {}, "metrics": {}, "error": "Unavailable"},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / "test.sqlite3")
            brand = store.save_brand({"name": "First"})["id"]
            other = store.save_brand({"name": "Second"})["id"]
            audit = store.save_landing_audit(brand, source, {"desktop": b"image"})
            path = f"/api/brands/{brand}/landing-audits/{audit['id']}"
            with patch("brandqa.api.ReportStore", return_value=store), patch(
                "brandqa.api.measure_pagespeed", return_value=result
            ) as measure, TestClient(app) as client:
                self.assertEqual(client.post(path.replace(brand, other) + "/pagespeed").status_code, 404)
                measure.assert_not_called()
                saved = client.post(path + "/pagespeed")
                self.assertEqual(saved.status_code, 200, saved.text)
                measure.assert_called_once_with(source["url"])
                self.assertEqual(saved.json(), result)
                self.assertEqual(client.get(path).json(), {**audit, "pagespeed": result})
                self.assertEqual(client.get(path + "/screenshot/desktop").content, b"image")
