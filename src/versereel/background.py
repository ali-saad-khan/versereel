"""Procedural paper-and-watercolour background. No image files needed."""
from __future__ import annotations

import random

import numpy as np
from PIL import Image, ImageFilter

_PALETTE = [(176, 205, 214), (222, 196, 170), (190, 205, 180), (206, 190, 205), (225, 205, 175)]


def make_background(seed: str | int, size: tuple[int, int] = (1300, 2200)) -> Image.Image:
    """Warm paper grain with a few soft washes of colour. Larger than the frame so it can drift slowly."""
    w, h = size
    rnd = random.Random(str(seed))
    rng = np.random.default_rng(rnd.randrange(2**32))
    # paper: warm off-white with fine grain plus a few low-frequency fibres
    grain = rng.normal(0, 1, (h, w)).astype(np.float32)
    fine = np.asarray(Image.fromarray(((grain * 40) + 128).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) - 128
    coarse = np.asarray(Image.fromarray(((rng.normal(0, 1, (h // 8, w // 8)) * 40) + 128).clip(0, 255).astype(np.uint8))
                        .resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6)), dtype=np.float32) - 128
    base = np.array([247, 241, 229], dtype=np.float32)
    paper = np.clip(base + (fine * 0.12 + coarse * 0.10)[..., None], 0, 255) / 255
    # soft washes
    wash = Image.new("RGB", (w, h), (255, 255, 255))
    for _ in range(5):
        blob = Image.new("L", (w, h), 0)
        cx, cy, r = rnd.randint(100, w - 100), rnd.randint(150, h - 150), rnd.randint(260, 460)
        from PIL import ImageDraw
        ImageDraw.Draw(blob).ellipse((cx - r, cy - r * 1.3, cx + r, cy + r * 1.3), fill=150)
        wash = Image.composite(Image.new("RGB", (w, h), rnd.choice(_PALETTE)), wash, blob.filter(ImageFilter.GaussianBlur(170)))
    out = np.clip(np.asarray(wash, dtype=np.float32) / 255 * paper * 1.04, 0, 1)
    return Image.fromarray((out * 255).astype(np.uint8))
