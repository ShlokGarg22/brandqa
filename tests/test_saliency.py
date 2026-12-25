import io
import unittest

import numpy as np
from PIL import Image, ImageDraw

from brandqa.saliency import saliency_overlay


class SaliencyTests(unittest.TestCase):
    def overlay(self, image):
        buf = io.BytesIO()
        image.save(buf, "PNG")
        return np.asarray(Image.open(io.BytesIO(saliency_overlay(buf.getvalue()))))

    def test_uniform_is_transparent(self):
        for color in ("white", "black", "transparent"):
            overlay = self.overlay(Image.new("RGBA", (100, 60), (0,0,0,0) if color == "transparent" else color))
            self.assertEqual(overlay[:, :, 3].max(), 0)

    def test_contrast_stays_aligned_after_resize(self):
        image = Image.new("RGB", (960, 480), "white")
        ImageDraw.Draw(image).rectangle((700, 180, 780, 260), fill="red")
        overlay = self.overlay(image)
        self.assertEqual(overlay.shape, (240, 480, 4))
        self.assertGreater(overlay[90:130, 350:390, 3].max(), 100)
        self.assertEqual(overlay[:, :160, 3].max(), 0)
