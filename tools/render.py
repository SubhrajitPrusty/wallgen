"""Multi-threaded versions of the slow Pillow steps.

Pillow and zlib release the GIL, so splitting an image into strips and
working on them in threads gives a real speedup. The pixels are identical to
what the plain Pillow calls produce.
"""

import os
import struct
import threading
import zlib

from PIL import Image, ImageChops, ImageFilter

THREADS = min(os.cpu_count() or 1, 8)
PNG_TYPES = {"L": 0, "RGB": 2, "RGBA": 6}


def parallel(func, items):
    """list(map(func, items)), with one thread per item"""
    items = list(items)
    results = [None] * len(items)
    errors = []

    def work(i):
        try:
            results[i] = func(items[i])
        except BaseException as e:
            errors.append(e)

    threads = [
        threading.Thread(target=work, args=(i,)) for i in range(1, len(items))
    ]
    for t in threads:
        t.start()
    work(0)
    for t in threads:
        t.join()
    if errors:
        raise errors[0]
    return results


def strips(length, count=THREADS):
    """Split range(length) into at most `count` (start, stop) pairs"""
    count = max(1, min(count, length))
    cuts = [length * i // count for i in range(count + 1)]
    return list(zip(cuts, cuts[1:]))


def shrink(img, scale):
    """Bicubic downscale by a whole factor"""
    width, height = img.width // scale, img.height // scale
    if scale == 1:
        return img
    if (width * scale, height * scale) != img.size:
        return img.resize((width, height), resample=Image.BICUBIC)
    img.load()

    def part(rows):
        # The box only selects the output, the filter still sees the
        # neighbouring rows, so there are no seams.
        box = (0, rows[0] * scale, img.width, rows[1] * scale)
        size = (width, rows[1] - rows[0])
        return img.resize(size, resample=Image.BICUBIC, box=box)

    out = Image.new(img.mode, (width, height))
    rows = strips(height)
    for (y, _), piece in zip(rows, parallel(part, rows)):
        out.paste(piece, (0, y))
    return out


def blur_columns(img, radius):
    """Gaussian blur along the y axis only"""

    def part(cols):
        piece = img.crop((cols[0], 0, cols[1], img.height))
        return piece.filter(ImageFilter.GaussianBlur((0, radius)))

    out = Image.new(img.mode, img.size)
    cols = strips(img.width)
    for (x, _), piece in zip(cols, parallel(part, cols)):
        out.paste(piece, (x, 0))
    return out


def save_png(img, path):
    """Write a PNG, compressing strips of rows in parallel"""
    if (
        img.mode not in PNG_TYPES
        or "icc_profile" in img.info
        or "transparency" in img.info
    ):
        img.save(path)
        return
    width, height = img.size
    stride = width * len(img.getbands())
    # PNG's "up" filter: every row minus the row above it
    above = Image.new(img.mode, img.size, (0,) * len(img.getbands()))
    above.paste(img, (0, 1))
    data = ImageChops.subtract_modulo(img, above).tobytes()
    # Short strips compress badly
    rows = strips(height, min(THREADS, height // 100))

    def part(span):
        starts = range(span[0] * stride, span[1] * stride, stride)
        raw = b"".join(b"\2" + data[i:i + stride] for i in starts)
        # Raw deflate; only the last strip ends the stream
        deflate = zlib.compressobj(6, zlib.DEFLATED, -15, 9)
        last = span[1] == height
        end = zlib.Z_FINISH if last else zlib.Z_SYNC_FLUSH
        return raw, deflate.compress(raw) + deflate.flush(end)

    adler = 1
    body = [b"\x78\x9c"]
    for raw, packed in parallel(part, rows):
        adler = zlib.adler32(raw, adler)
        body.append(packed)
    body.append(struct.pack(">I", adler))

    def chunk(kind, content):
        crc = zlib.crc32(kind + content)
        return struct.pack(">I", len(content)) + kind + content + struct.pack(
            ">I", crc
        )

    header = struct.pack(
        ">IIBBBBB", width, height, 8, PNG_TYPES[img.mode], 0, 0, 0
    )
    # No eXIf chunk: Pillow's own saver drops the source's EXIF too, so
    # wallpapers carry none of the camera's metadata, GPS included.
    with open(path, "wb") as f:
        f.write(
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", b"".join(body))
            + chunk(b"IEND", b"")
        )
