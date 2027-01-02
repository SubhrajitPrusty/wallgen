"""Run with: python -m unittest discover tests"""

import os
import random
import struct
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image
from scipy.spatial import Delaunay

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.delaunay import triangulate  # noqa: E402
from tools.gradient import (  # noqa: E402
    nGradient,
    random_gradient,
    swirl_image,
)
from tools.points import SCIPY_POINTS, triangles  # noqa: E402
from tools.render import save_png, shrink  # noqa: E402


def area(t):
    (ax, ay), (bx, by), (cx, cy) = t
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


class TestDelaunay(unittest.TestCase):
    def test_same_triangles_as_scipy(self):
        # Large coordinates, so no four points share a circle
        for n in (3, 4, 10, 200, 3000):
            rng = random.Random(n)
            pts = [
                (rng.randrange(10**6), rng.randrange(10**6)) for _ in range(n)
            ]
            tri = Delaunay(pts)
            theirs = {frozenset(pts[i] for i in s) for s in tri.simplices}
            ours = {frozenset(t) for t in triangulate(pts)}
            self.assertEqual(ours, theirs)

    def test_grids_and_duplicates_cover_the_hull(self):
        for size in (2, 3, 7, 40):
            for seed in range(20):
                rng = random.Random(seed)
                pts = [
                    (rng.randrange(size), rng.randrange(size))
                    for _ in range(size * size)
                ]
                pts += [(0, 0), (size, 0), (0, size), (size, size)]
                got = triangulate(pts)
                self.assertTrue(all(area(t) > 0 for t in got))
                self.assertEqual(sum(map(area, got)), 2 * size * size)
                self.assertEqual({p for t in got for p in t}, set(pts))

    def test_points_on_a_line(self):
        self.assertEqual(triangulate([(i, 2 * i) for i in range(9)]), [])
        self.assertEqual(triangulate([(1, 1)] * 5), [])

    def test_scipy_extension_branch_matches_scipy(self):
        # Above the threshold, triangles() loads the private scipy
        # extension directly instead of the pure-Python path
        rng = random.Random(7)
        pts = [
            (rng.randrange(10**6), rng.randrange(10**6))
            for _ in range(SCIPY_POINTS + 50)
        ]
        tri = Delaunay(pts)
        theirs = {frozenset(pts[i] for i in s) for s in tri.simplices}
        ours = {frozenset(tuple(p) for p in t) for t in triangles(pts)}
        self.assertEqual(ours, theirs)


class TestImages(unittest.TestCase):
    def test_gradients_run_left_to_right(self):
        for img in (
            random_gradient(90),
            nGradient(90, (255, 0, 0), (0, 0, 255)),
        ):
            a = np.asarray(img)
            self.assertTrue((a == a[:1]).all())

    def test_swirl_handles_rectangles_and_mirror_edges(self):
        rng = np.random.default_rng(1)
        # Non-flat rectangles: the y mirror can overshoot the image by
        # many rows, which must wrap periodically, not run off the end
        for w, h in ((100, 10), (10, 100), (61, 37)):
            data = rng.integers(0, 256, w * h * 3, dtype=np.uint8)
            img = Image.frombytes("RGB", (w, h), data.tobytes())
            out = np.asarray(swirl_image(img, 10))
            self.assertEqual(out.shape, (h, w, 3))
            self.assertTrue(np.isin(out, data).all())
        # Gradients: bilinear interpolation of a channel stays within
        # that channel's source bounds, which a uint8 wraparound breaks
        for img in (
            random_gradient(90),
            nGradient(90, (1, 2, 3), (250, 9, 8)),
        ):
            src = np.asarray(img)
            out = np.asarray(swirl_image(img, 10))
            self.assertEqual(out.shape, src.shape)
            chmin = src.reshape(-1, 3).min(axis=0)
            chmax = src.reshape(-1, 3).max(axis=0)
            self.assertTrue(((out >= chmin) & (out <= chmax)).all())

    def test_png_and_shrink_match_pillow(self):
        rng = np.random.default_rng(1)
        for mode, bands in (("L", 1), ("RGB", 3), ("RGBA", 4)):
            for w, h in ((1, 1), (3, 70), (640, 5), (333, 1000)):
                data = rng.integers(0, 256, w * h * bands, dtype=np.uint8)
                img = Image.frombytes(mode, (w, h), data.tobytes())
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, "a.png")
                    save_png(img, path)
                    with Image.open(path) as back:
                        back.load()
                        self.assertEqual(back.mode, mode)
                        self.assertEqual(back.tobytes(), img.tobytes())
        # Sizes that divide evenly take the threaded strip path
        for scale in (1, 2, 3, 7):
            for w, h in ((336, 1001), (14, 21), (1000, 1000)):
                data = rng.integers(0, 256, w * h * 3, dtype=np.uint8)
                img = Image.frombytes("RGB", (w, h), data.tobytes())
                size = (w // scale, h // scale)
                want = img.resize(size, resample=Image.BICUBIC)
                self.assertEqual(shrink(img, scale).tobytes(), want.tobytes())

    def test_png_drops_exif_like_pillow(self):
        # Pillow's PNG saver writes an eXIf chunk only when the caller
        # passes exif=, so the source photo's metadata never reaches the
        # wallpaper. The fast path must match, GPS included.
        src = Image.new("RGB", (8, 8), (10, 20, 30))
        src.info["exif"] = b"Exif\0\0" + b"II*\0" + struct.pack("<I", 8)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.png")
            save_png(src, path)
            with Image.open(path) as back:
                back.load()
                self.assertEqual(dict(back.getexif()), {})
                self.assertNotIn("exif", back.info)
                self.assertEqual(back.tobytes(), src.tobytes())


if __name__ == "__main__":
    unittest.main()
