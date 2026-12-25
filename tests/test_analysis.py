import io
import unittest

from PIL import Image

from brandqa.analysis import analyze_image, compare, preview, exact_set_comparison


def image_bytes(size=(120, 60), color="red"):
    data = io.BytesIO()
    Image.new("RGB", size, color).save(data, format="PNG")
    return data.getvalue()


class AnalysisTests(unittest.TestCase):
    def test_measurements_and_preview(self):
        report, image = analyze_image(image_bytes(), 60)
        self.assertEqual((report.width, report.height, report.aspect_ratio), (120, 60, 2.0))
        self.assertEqual(report.palette[0]["hex"], "#ff0000")
        self.assertEqual(preview(image, 60).size, (60, 30))

    def test_duplicate_detection_uses_content(self):
        one, _ = analyze_image(image_bytes())
        two, _ = analyze_image(image_bytes())
        other, _ = analyze_image(image_bytes(color="blue"))
        self.assertEqual(compare([one, two, other])["exact_duplicates"], [[1, 2]])
        self.assertIsNone(exact_set_comparison(compare([one, two, other]), ['I1', 'I2', 'I3']))
        exact = exact_set_comparison(compare([one, two]), ['I1', 'I2'])
        self.assertEqual(exact['method'], 'exact_duplicate')
        self.assertEqual(exact['batches'][0]['differences'], [])

    def test_rejects_invalid_image_and_preview(self):
        with self.assertRaises(ValueError):
            analyze_image(b"not an image")
        with self.assertRaises(ValueError):
            analyze_image(image_bytes(), 0)


if __name__ == "__main__":
    unittest.main()
