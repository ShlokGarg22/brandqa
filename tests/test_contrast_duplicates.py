import io
import unittest

import numpy as np
from PIL import Image, ImageDraw

from brandqa.analysis import analyze_image, compare
from brandqa.contrast import contrast_ratio, estimate_text_contrast
from brandqa.regions import Region


def encode(image, fmt):
    output = io.BytesIO()
    image.save(output, format=fmt)
    return output.getvalue()


class ContrastDuplicateTests(unittest.TestCase):
    def test_contrast_formula(self):
        self.assertAlmostEqual(contrast_ratio([0, 0, 0], [255, 255, 255]), 21.0)
        self.assertAlmostEqual(contrast_ratio([255, 255, 255], [255, 255, 255]), 1.0)

    def test_estimate_and_refuse_complex_background(self):
        image = Image.new("RGB", (140, 90), "white")
        ImageDraw.Draw(image).rectangle((45, 35, 75, 50), fill="black")
        region = Region("T1", "text", 0.9, [[40, 30], [85, 30], [85, 55], [40, 55]], [40, 30, 85, 55], 25, .27, 30, 25)
        estimate = estimate_text_contrast(image, region)
        self.assertEqual(estimate["status"], "estimated")
        self.assertGreater(estimate["ratio"], 20)
        rng = np.random.default_rng(2)
        complex_image = Image.fromarray(rng.integers(0, 256, (90, 140, 3), dtype=np.uint8))
        self.assertEqual(estimate_text_contrast(complex_image, region)["status"], "unavailable")

    def test_reencoded_same_image_is_candidate_and_other_not(self):
        image = Image.new("RGB", (200, 150), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((20, 20, 100, 90), fill="red")
        draw.ellipse((100, 80, 170, 140), fill="blue")
        first, _ = analyze_image(encode(image, "PNG"))
        second, _ = analyze_image(encode(image, "JPEG"))
        other, _ = analyze_image(encode(Image.new("RGB", (200, 150), "black"), "PNG"))
        result = compare([first, second, other])
        self.assertEqual([item["images"] for item in result["near_duplicate_candidates"]], [[1, 2]])


if __name__ == "__main__":
    unittest.main()
