import glob
import importlib.machinery
import importlib.util
import os
import sys
from random import randint, randrange

from tools.delaunay import triangulate
from tools.render import parallel, strips

_Delaunay = None


def _load_delaunay():
    """Load scipy's compiled Delaunay class without importing all of scipy.

    ``from scipy.spatial import Delaunay`` runs scipy's package init,
    which imports sparse, _lib and more (~0.3s). The Delaunay class
    lives in the compiled ``scipy/spatial/_qhull`` extension, which
    only needs NumPy. Falls back to the normal import if the
    extension cannot be found or loaded.
    """
    global _Delaunay
    if _Delaunay is not None:
        return _Delaunay
    if "scipy.spatial._qhull" in sys.modules:
        _Delaunay = sys.modules["scipy.spatial._qhull"].Delaunay
        return _Delaunay
    try:
        for base in sys.path:
            if not base:
                continue
            dirpath = os.path.join(base, "scipy", "spatial")
            if os.path.isdir(dirpath):
                # Only the compiled extension, never the type stub
                suffixes = tuple(importlib.machinery.EXTENSION_SUFFIXES)
                candidates = [
                    c
                    for c in glob.glob(os.path.join(dirpath, "_qhull*"))
                    if c.endswith(suffixes)
                ]
                if candidates:
                    spec = importlib.util.spec_from_file_location(
                        "scipy.spatial._qhull", candidates[0]
                    )
                    module = importlib.util.module_from_spec(spec)
                    sys.modules["scipy.spatial._qhull"] = module
                    try:
                        spec.loader.exec_module(module)
                    except BaseException:
                        # A half-executed module must not shadow the
                        # normal import below
                        del sys.modules["scipy.spatial._qhull"]
                        raise
                    _Delaunay = module.Delaunay
                    return _Delaunay
    except Exception:
        pass
    from scipy.spatial import Delaunay

    _Delaunay = Delaunay
    return _Delaunay


def distance(p1, p2):
    (x1, y1) = p1
    (x2, y2) = p2

    d = int((y2 - y1) ** 2 + (x2 - x1) ** 2) ** 0.5
    return d


def populate(a, b, n, width, height, ret):
    side = (width + height) // 2
    radius = side // 100
    points = []
    while len(points) < n:
        x = randint(a, a + width)
        y = randint(b, b + height)

        if len(points) == 0:
            points.append((x, y))
        else:
            for p in points:
                if distance(p, (x, y)) <= radius:
                    break
            else:
                points.append((x, y))

    ret.extend(points)


# Above this many points importing scipy pays off
SCIPY_POINTS = 10000


def triangles(points):
    """Delaunay triangles, each a sequence of three points"""
    if len(points) <= SCIPY_POINTS:
        return triangulate(points)

    Delaunay = _load_delaunay()
    tri = Delaunay(points)
    return tri.points[tri.simplices].tolist()


def genPoints(qty, width, height):
    side = max(width, height)
    return triangles([(randrange(side), randrange(side)) for _ in range(qty)])


def calcCenter(ps):
    """calculate incenter of a triangle given all vertices"""
    mid1 = ((ps[0][0] + ps[1][0]) / 2, (ps[0][1] + ps[1][1]) / 2)
    mid = ((mid1[0] + ps[2][0]) / 2, (mid1[1] + ps[2][1]) / 2)
    return mid


def findEdges(image):
    """x and y of the pixels where the Sobel filter finds a clear edge"""
    import numpy as np

    height = image.height
    rgb = np.asarray(image.convert("RGB"))

    def part(rows):
        # Each strip needs one more row on both sides
        lo, hi = max(rows[0] - 1, 0), min(rows[1] + 1, height)
        piece = rgb[lo:hi].astype(np.float32)
        # Weighted sum, not matmul: same float32 result, no spurious
        # overflow/divide-by-zero warnings from the BLAS path.
        gray = (
            piece[:, :, 0] * 0.2125
            + piece[:, :, 1] * 0.7154
            + piece[:, :, 2] * 0.0721
        )
        pad = ((rows[0] == 0, rows[1] == height), (1, 1))
        gray = np.pad(gray, np.array(pad, dtype=int), mode="edge")
        down = gray[:-2] - gray[2:]
        down = down[:, :-2] + 2 * down[:, 1:-1] + down[:, 2:]
        across = gray[:, :-2] - gray[:, 2:]
        across = across[:-2] + 2 * across[1:-1] + across[2:]
        # Magnitude is sqrt((down^2 + across^2) / 2) / 4; keep what rounds
        # to more than 10
        return down * down + across * across > 10.5**2 * 32

    mask = np.concatenate(parallel(part, strips(height)))
    return np.nonzero(mask.T)


def genSmartPoints(image):
    width, height = image.width, image.height

    xs, ys = findEdges(image)

    # sometimes no edges are found
    if len(xs) < 1:
        raise Exception("EdgeDetectionError")

    # a fifth of the points is enough
    qty = min(len(xs) // 5, 50000)
    sample = [randrange(len(xs)) for _ in range(qty)]
    points = list(zip(xs[sample].tolist(), ys[sample].tolist()))

    ws = width // 50
    hs = height // 50

    for x in range(0, width + ws, ws):
        points.append((x, 0))
        points.append((x, height))

    for y in range(0, height + hs, hs):
        points.append((0, y))
        points.append((width, y))

    return triangles(points)
