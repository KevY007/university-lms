"""Synthetic handwriting for tests and for measuring the writer verifier.

No fonts are needed (tests must run anywhere): a "writer" is a bundle of style parameters (slant,
letter size, spacing, stroke weight, loop size, baseline wobble) and a page is lines of cursive-like
scribble drawn with those parameters. Two pages by the same writer share the style but not the
strokes (different ``content_seed``); two writers differ in style. This is not real handwriting, but
it exercises the same image statistics the classical features look at (slant, stroke width,
spacing, connected components, edge-hinge distributions).
"""
from __future__ import annotations

import io
import math
import zlib
import random
from dataclasses import dataclass
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# A4 at 200 dpi; the enrolment flow upscales to 300 dpi itself.
PAGE = (1654, 2339)


@dataclass(frozen=True)
class Writer:
    name: str
    slant_deg: float      # + leans right
    x_height: int         # px
    letter_w: float       # px per letter
    word_gap: float       # px
    stroke: float         # px
    loop: float           # ascender/descender amplitude relative to x-height
    wobble: float         # baseline wobble amplitude, px
    line_gap: int         # px between baselines
    ink: Tuple[int, int, int] = (25, 30, 70)


WRITERS = {
    "ada": Writer("ada", slant_deg=16, x_height=34, letter_w=19, word_gap=44, stroke=4.6, loop=1.9, wobble=3.0, line_gap=118),
    "ben": Writer("ben", slant_deg=-6, x_height=44, letter_w=27, word_gap=62, stroke=6.4, loop=1.1, wobble=1.6, line_gap=150),
    "cleo": Writer("cleo", slant_deg=28, x_height=28, letter_w=15, word_gap=34, stroke=3.4, loop=2.6, wobble=4.2, line_gap=100),
    "dev": Writer("dev", slant_deg=2, x_height=38, letter_w=23, word_gap=52, stroke=5.2, loop=1.5, wobble=2.2, line_gap=130),
}


def _catmull_rom(points: np.ndarray, samples: int = 8) -> np.ndarray:
    pts = np.vstack([points[0], points, points[-1]])
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for t in np.linspace(0, 1, samples, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(pts[-2])
    return np.array(out)


def _letter(rng: random.Random, w: Writer, x0: float, base_y: float) -> np.ndarray:
    """One connected letter-like stroke starting at (x0, base_y)."""
    h = w.x_height
    kind = rng.random()
    n = rng.randint(5, 8)
    xs = np.cumsum([0] + [w.letter_w / n * rng.uniform(0.6, 1.5) for _ in range(n)])
    ys = []
    for i in range(n + 1):
        if kind < 0.25:        # ascender loop (l, h, k, b)
            amp = -h * w.loop * math.sin(math.pi * i / n) * rng.uniform(0.8, 1.2)
        elif kind < 0.45:      # descender loop (g, y, p)
            amp = h * w.loop * 0.8 * math.sin(math.pi * i / n) * rng.uniform(0.8, 1.2)
        else:                  # x-height hump(s) (a, o, e, n, m)
            amp = -h * abs(math.sin(math.pi * (i / n) * rng.choice([1, 2]))) * rng.uniform(0.7, 1.1)
        ys.append(amp)
    pts = np.stack([xs, np.array(ys)], axis=1)
    slant = math.tan(math.radians(w.slant_deg))
    pts[:, 0] += -pts[:, 1] * slant           # shear: negative y is up, so it leans right when slant > 0
    pts += np.array([x0, base_y])
    return _catmull_rom(pts)


def make_page(writer: Writer | str, content_seed: int, size: Tuple[int, int] = PAGE, paper: Tuple[int, int, int] = (205, 200, 188)) -> Image.Image:
    """A page of scribbled lines in the writer's style. ``content_seed`` changes the strokes only."""
    w = WRITERS[writer] if isinstance(writer, str) else writer
    rng = random.Random(zlib.crc32(w.name.encode()) * 1000 + content_seed)
    W, H = size
    img = Image.new("RGB", size, paper)
    # mild paper texture so the image isn't perfectly flat (real photos never are)
    noise = np.random.default_rng(content_seed).normal(0, 4, (H, W, 1)).astype(np.int16)
    arr = np.clip(np.asarray(img).astype(np.int16) + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr)
    d = ImageDraw.Draw(img)
    margin_x, y = 150, 260
    while y < H - 200:
        x = margin_x + rng.uniform(0, 30)
        while x < W - 160:
            for _ in range(rng.randint(2, 7)):                       # letters of a word
                wob = rng.uniform(-w.wobble, w.wobble)
                pts = _letter(rng, w, x, y + wob)
                width = max(2, int(round(w.stroke * rng.uniform(0.85, 1.15))))
                d.line([tuple(p) for p in pts], fill=w.ink, width=width, joint="curve")
                x += w.letter_w * rng.uniform(0.8, 1.15)
            x += w.word_gap * rng.uniform(0.8, 1.2)
        y += w.line_gap + rng.uniform(-4, 4)
    return img.filter(ImageFilter.GaussianBlur(0.6))


def page_bytes(writer: Writer | str, content_seed: int, fmt: str = "JPEG", dpi: int = 200, **kw) -> bytes:
    buf = io.BytesIO()
    make_page(writer, content_seed, **kw).save(buf, format=fmt, dpi=(dpi, dpi), quality=92)
    return buf.getvalue()


def save_page(path, writer, content_seed: int, **kw) -> None:
    make_page(writer, content_seed, **kw).save(path, dpi=(200, 200), quality=92)
