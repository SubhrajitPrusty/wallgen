from random import randint

from PIL import Image, ImageFilter

from tools.render import blur_columns, parallel, strips


def randcolor():
    return (randint(0, 255), randint(0, 255), randint(0, 255))


def shiftcolor(color, shift=+1):
    nc = list(color)
    MAX = 255

    for i, c in enumerate(color):
        if shift > 0:
            if nc[i] + shift < MAX:
                nc[i] = nc[i] + shift
            else:
                nc[i] = nc[i]
        else:
            if nc[i] + shift > 0:
                nc[i] = nc[i] + shift
            else:
                nc[i] = nc[i]

    return tuple(x for x in nc)


def negative(color):
    return tuple(255 - x for x in color)


def stretch(row, width, height):
    """Image with every row equal to `row`, a list of RGB tuples"""
    line = Image.frombytes("RGB", (width, 1), bytes(v for c in row for v in c))
    return line.resize((width, height), resample=Image.NEAREST)


def random_gradient(side):
    r, g, b = randint(0, 255), randint(0, 255), randint(0, 255)
    dr = (randint(0, 255) - r) / side
    dg = (randint(0, 255) - g) / side
    db = (randint(0, 255) - b) / side
    row = []
    for i in range(side):
        r, g, b = r + dr, g + dg, b + db
        row.append((int(r), int(g), int(b)))

    return stretch(row, side, side)


def nGradient(side, *colors):
    nc = len(colors)
    div = side // (nc - 1)
    [r, g, b] = colors[0]
    row = []
    for i in range(1, nc):
        dc = [(y - x) / div for x, y in zip(colors[i - 1], colors[i])]
        for x in range(div):
            row.append((int(r), int(g), int(b)))
            r += dc[0]
            g += dc[1]
            b += dc[2]
    row += [(255, 255, 255)] * (side - len(row))

    return stretch(row, side, side)


def NbyNGradient(side):
    n_boxes = 5
    boxes_size = side // n_boxes
    radius = boxes_size // n_boxes
    # Columns and rows past the last box
    rest = [(0, 255, 255)] * (side - n_boxes * boxes_size)

    img = Image.new("RGB", (side, side), "#00ffff")
    for i in range(n_boxes):
        row = []
        for j in range(n_boxes):
            r, g, b = [randint(0, 255), randint(0, 255), randint(0, 255)]

            dr = (randint(0, 255) - r) / boxes_size
            dg = (randint(0, 255) - g) / boxes_size
            db = (randint(0, 255) - b) / boxes_size

            for k in range(boxes_size):
                row.append((int(r), int(g), int(b)))
                r += dr
                g += dg
                b += db

        # All rows of a box are equal, so blur along x before stretching it.
        # The box is one row taller; the next box covers that row again.
        line = stretch(row + rest, side, 1)
        line = line.filter(ImageFilter.GaussianBlur((radius, 0)))
        box = line.resize((side, boxes_size + 1), resample=Image.NEAREST)
        img.paste(box, (0, i * boxes_size))

    return blur_columns(img, radius)


def swirl_image(image, strength=10):
    """Rotate every pixel around the centre, less so further out.

    Same result as skimage.transform.swirl(rotation=0) with bilinear
    interpolation and mirrored borders.
    """
    import numpy as np

    src = np.asarray(image)
    height, width = src.shape[:2]
    cx, cy = width / 2, height / 2
    radius = max(width, height) / 5 * np.log(2)
    # Plain gradients only vary along x
    flat = bool((src[0] == src[-1]).all() and (src == src[:1]).all())
    bands = src.shape[2]
    pixels = src.reshape(-1, bands)

    def mirror(i, n):
        # np.remainder is periodic, so it handles any overshoot on both
        # sides, not just a single reflection
        i = np.mod(i, 2 * n - 2)
        return np.where(i >= n, 2 * n - 2 - i, i)

    def part(rows):
        dx = np.arange(width) - cx
        dy = np.arange(rows[0], rows[1])[:, None] - cy
        rho = np.sqrt(dx * dx + dy * dy)
        angle = strength * np.exp(rho * (-1 / radius))
        cos, sin = np.cos(angle), np.sin(angle)

        x = cx + dx * cos - dy * sin
        x0 = np.floor(x).astype(np.intp)
        tx = (x - x0)[..., None]
        x1 = mirror(x0 + 1, width)
        x0 = mirror(x0, width)

        def across(offset):
            # take() gathers about twice as fast as fancy indexing;
            # mirror() now always lands inside the image, so no clamping.
            # Promote before subtracting: left/right are uint8, so a uint8
            # difference wraps before tx scales it, up to ~255 too high.
            left = pixels.take(offset + x0, axis=0).astype(np.float64)
            right = pixels.take(offset + x1, axis=0).astype(np.float64)
            return left + (right - left) * tx

        if flat:
            out = across(0)
        else:
            y = cy + dx * sin + dy * cos
            y0 = np.floor(y).astype(np.intp)
            ty = (y - y0)[..., None]
            top = across(mirror(y0, height) * width)
            out = top + (across(mirror(y0 + 1, height) * width) - top) * ty
        return np.rint(out).astype(np.uint8)

    # Small blocks stay in the CPU cache
    blocks = strips(height, max(1, height // 32))
    lanes = strips(len(blocks))
    done = parallel(lambda s: [part(b) for b in blocks[s[0]:s[1]]], lanes)
    return Image.fromarray(np.concatenate([p for lane in done for p in lane]))
