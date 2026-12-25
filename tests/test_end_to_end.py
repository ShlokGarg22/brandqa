"""Run with BRANDQA_RUN_OCR_TEST=1 to exercise the installed OCR models."""
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont

from brandqa.analysis import analyze_image, compare, preview
from brandqa.azure import Finding, ModelAnalysis, SetComparison, SetFinding, analyze_with_azure, compare_with_azure
from brandqa.regions import annotate, create_ocr, crop_region, detect_text, measurements
from brandqa.store import ReportStore


@unittest.skipUnless(os.getenv("BRANDQA_RUN_OCR_TEST") == "1", "Set BRANDQA_RUN_OCR_TEST=1 to run real OCR")
class EndToEndTests(unittest.TestCase):
    def test_images_through_ocr_model_comparison_and_storage(self):
        image = Image.new("RGB", (900, 240), "white")
        try:
            font = ImageFont.truetype("arial.ttf", 75)
        except OSError:
            font = ImageFont.load_default(size=75)
        ImageDraw.Draw(image).text((40, 65), "SHOP NOW", font=font, fill="black")
        original, encoded = io.BytesIO(), io.BytesIO()
        image.save(original, format="PNG")
        image.save(encoded, format="JPEG", quality=92)
        engine = create_ocr()
        finding = Finding(category="CTA", status="uncertain", observation="CTA is present",
                          evidence_ids=["T1"], interpretation="Action is visible", recommendation="Review",
                          uncertainty="Illustrative mocked analysis")
        comparison = SetComparison(summary="Similar images", similarities=[SetFinding(
            theme="CTA", observation="Both contain a CTA", image_ids=["I1", "I2"],
            evidence="Both read SHOP NOW", uncertainty="Mocked response")], differences=[])
        class Completions:
            def parse(self, **kwargs):
                parsed = comparison if kwargs["response_format"] is SetComparison else ModelAnalysis(
                    summary="CTA found", elements=["CTA"], findings=[finding])
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(refusal=None, parsed=parsed))])
        client = SimpleNamespace(beta=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
        reports, results, items = [], [], []
        for i, data in enumerate([original.getvalue(), encoded.getvalue()], start=1):
            report, normalized = analyze_image(data)
            regions = detect_text(normalized, 360, engine)
            self.assertTrue(any("SHOP" in r.text.upper() for r in regions))
            stats = measurements(normalized, regions)
            model = analyze_with_azure(normalized, annotate(normalized, regions), preview(normalized, 360),
                                       regions, stats, [(regions[0].id, crop_region(normalized, regions[0])[0])], client=client)
            self.assertEqual(model["findings"][0]["reference_status"], "valid_references")
            reports.append(report)
            results.append({"image_id": f"I{i}", "image": report.to_dict(), "measurements": stats, "analysis": model})
            items.append({"id": f"I{i}", "image": normalized, "ocr": [r.text for r in regions], "summary": model["summary"]})
        semantic = compare_with_azure(items, client=client)
        self.assertEqual(semantic["batches"][0]["similarities"][0]["reference_status"], "valid_references")
        self.assertEqual(compare(reports)["near_duplicate_candidates"][0]["images"], [1, 2])
        payload = {"images": results, "comparison": compare(reports), "semantic": semantic}
        with tempfile.TemporaryDirectory() as directory:
            db = ReportStore(Path(directory) / "report.db")
            key = db.save(payload, [("a.png", original.getvalue()), ("b.jpg", encoded.getvalue())])
            restored, assets = ReportStore(Path(directory) / "report.db").load(key)
            self.assertEqual(restored, payload)
            self.assertEqual(len(assets), 2)
