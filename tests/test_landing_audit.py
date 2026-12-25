import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from brandqa.api import app
from brandqa.landing_audit import (
    AuditReview, CaptureError, FIRECRAWL_URL, capture_view,
    public_url, validate_review,
)
from brandqa.store import ReportStore


class LandingAuditTests(unittest.TestCase):
    def test_public_url_validation(self):
        self.assertEqual(public_url("https://www.ibm.com/think#intro"), "https://www.ibm.com/think")
        for url in ("http://localhost", "http://127.0.0.1", "http://169.254.169.254",
                    "https://user@example.com", "https://example.com:8443", "http://private.internal"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                public_url(url)

    def test_firecrawl_capture_keeps_screenshot_and_source(self):
        image = io.BytesIO()
        Image.new("RGB", (390, 844), "white").save(image, format="PNG")

        def serve(request):
            if str(request.url) == FIRECRAWL_URL:
                self.assertEqual(request.headers["Authorization"], "Bearer local-test")
                self.assertIn(b'"viewport":{"width":390,"height":844}', request.content)
                return httpx.Response(200, json={"success": True, "data": {
                    "markdown": "# Our product",
                    "metadata": {"url": "https://example.com/product", "statusCode": 200},
                    "screenshot": "https://storage.googleapis.com/firecrawl-scrape-media/capture.png",
                }})
            self.assertEqual(request.url.host, "storage.googleapis.com")
            self.assertNotIn("Authorization", request.headers)
            return httpx.Response(200, content=image.getvalue())

        with httpx.Client(transport=httpx.MockTransport(serve)) as client:
            view, screenshot = capture_view(client, "https://example.com", "mobile", "local-test")
        self.assertTrue(view["has_screenshot"])
        self.assertEqual(view["url"], "https://example.com/product")
        self.assertEqual(Image.open(io.BytesIO(screenshot)).format, "JPEG")

    def test_unreadable_capture_is_reported(self):
        with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(
            200, json={"success": True, "data": {"markdown": "Forbidden", "metadata": {"statusCode": 403}}}
        ))) as client, self.assertRaises(CaptureError):
            capture_view(client, "https://example.com", "desktop", "")

    def test_comparison_requires_real_quotes_on_both_sides(self):
        review = AuditReview.model_validate({"recommendations": [
            {"title": "CTA copy", "problem": "The button omits the next step.", "change": "Name the next step.",
             "validation": "Read the button label.", "page_id": "DESKTOP", "page_quote": "Get started"},
            {"title": "Unsupported", "problem": "Missing product", "change": "Add product.",
             "validation": "Inspect page.", "page_id": "DESKTOP", "page_quote": "Fabricated quote"},
        ], "comparison": [
            {"dimension": "cta", "status": "mismatch", "page_id": "DESKTOP", "page_quote": "Get started",
             "creative_id": "T1", "creative_quote": "Book demo", "explanation": "Different call to action."},
            {"dimension": "offer", "status": "mismatch", "page_id": "DESKTOP", "page_quote": "Free trial",
             "creative_id": "T1", "creative_quote": "Book demo", "explanation": "Unsupported offer."},
        ]})
        result = validate_review(review, [{"id": "DESKTOP", "text": "Get started"}], {},
                                 {"text_regions": {"T1": "Book demo today"}})
        self.assertEqual(len(result["recommendations"]), 1)
        self.assertEqual({row["dimension"]: row["status"] for row in result["comparison"]},
                         {"product": "needs_verification", "offer": "needs_verification",
                          "message": "needs_verification", "cta": "mismatch"})

    def test_store_and_api_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / "test.sqlite3")
            first = store.save_brand({"name": "First"})["id"]
            other = store.save_brand({"name": "Other"})["id"]
            report_id = store.save({"brand_profile": {"id": other}, "images": [{}]}, [("ad.png", b"bytes")])
            with patch("brandqa.api.ReportStore", return_value=store), patch(
                "brandqa.landing_audit.capture_landing_page", return_value=(
                    [{"device": "desktop", "id": "DESKTOP", "has_screenshot": True}], {"desktop": b"snapshot"}, {}
                )
            ) as capture, patch("brandqa.landing_audit.review_page", side_effect=RuntimeError), TestClient(app) as client:
                base = f"/api/brands/{first}/landing-audits"
                other_base = f"/api/brands/{other}/landing-audits"
                self.assertEqual(client.post(base, json={"url": "https://example.com", "report_id": report_id}).status_code, 404)
                capture.assert_not_called()
                response = client.post(base, json={"url": "https://example.com"})
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertTrue(result["review_error"])
                path = "/" + result["id"]
                self.assertEqual(client.get(base + path).json(), result)
                self.assertEqual(client.get(base + path + "/screenshot/desktop").content, b"snapshot")
                self.assertEqual(client.get(other_base + path + "/screenshot/desktop").status_code, 404)
                self.assertEqual(client.get(other_base + path).status_code, 404)
                self.assertEqual(client.get(other_base).json(), [])

class PromotionChecks(unittest.TestCase):
    def test_promotion_is_not_a_defect(self):
        from brandqa.landing_audit import speculative_promo
        self.assertTrue(speculative_promo(dict(title="Reduce competing focal points",
            problem="Christmas badge and 10% offer compete with the model.")))
        self.assertFalse(speculative_promo(dict(title="Christmas banner",
            problem="On mobile the banner covers the button, leaving it hidden.")))
        self.assertFalse(speculative_promo(dict(title="Adjust product headline",
            problem="Product name lacks hierarchy.")))
