import unittest
import numpy as np
import photo_profile as pp
from modeling.build import design


class Outline(unittest.TestCase):
    def setUp(self):
        self.rgb = np.full((300, 300, 3), 230, np.uint8)
        for y in range(45, 256):
            radius = round(np.interp(y, [50, 105, 170, 250], [34, 39, 85, 50]))
            self.rgb[y, 150 - radius : 150 + radius] = [85, 20, 30]
            self.rgb[y, 140:143] = 255
        self.config = dict(
            height=100,
            diameter=85,
            wall=2,
            floor=7,
            guides=[[50, 150, 32], [100, 150, 38], [170, 150, 83], [250, 150, 50]],
        )

    def test_section(self):
        spec = pp.fit(self.rgb, **self.config)
        self.assertEqual(design(spec)["size_mm"], [85, 85, 100])
        self.assertEqual(spec["profile_mm"][0][0], 0)
        self.assertEqual(spec["profile_mm"][-1], [0, 7])
        self.assertAlmostEqual(spec["photo"]["rim_radius_mm"], 17, delta=0.65)
        self.assertLess(spec["photo"]["median_pair_error_px"], 2)

    def test_blank(self):
        with self.assertRaisesRegex(ValueError, "contrast"):
            pp.fit(self.rgb * 0, **self.config)

    def test_wall(self):
        with self.assertRaisesRegex(ValueError, "wall"):
            pp.fit(self.rgb, **dict(self.config, wall=40))


class Glare(unittest.TestCase):
    def test_highlight_not_a_ring(self):
        # A much stronger inner reflection must not cut into a straight wall.
        frame = np.full((512, 512, 3), 195, np.uint8)
        frame[:, 136:376] = 120
        frame[180:280, 146:366] = 5
        sample = pp.fit(
            frame, height=160, diameter=120, wall=3, floor=6, guides=[[10, 256, 118], [490, 256, 118]]
        )
        pts = np.array(sample["profile_mm"])
        wall = pts[1 : pts[:, 1].argmax() - 3, 0]
        self.assertLess(np.ptp(wall), 0.75)


class BadTypes(unittest.TestCase):
    def test_strict_units(self):
        a = Outline()
        a.setUp()
        for change in (
            dict(rim="false"),
            dict(wall=True),
            dict(floor=True),
            dict(guides=[[False, 150, 32], [250, 150, 50]]),
        ):
            with self.assertRaises(ValueError):
                pp.fit(a.rgb, **(a.config | change))
