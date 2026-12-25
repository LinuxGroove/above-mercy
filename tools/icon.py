#!/usr/bin/env python3
"""The icon: a square of a frame of the look test's film, with round corners.

    python3 tools/icon.py     # snap/gui/above-mercy.png and the Android app's
"""
from PIL import Image, ImageDraw, ImageEnhance

im = Image.open("docs/look-test/frame-440.jpg").convert("RGB").crop((345, 345, 935, 935))
im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.25)).enhance(1.18)
for path, size, corner in [("snap/gui/above-mercy.png", 512, 0.2), ("android/app/src/main/res/mipmap-xxxhdpi/above_mercy.png", 192, 0.2)]:
    mask = Image.new("L", (size * 4, size * 4))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), size * 4 * corner, 255)
    out = im.resize((size, size), Image.LANCZOS)
    out.putalpha(mask.resize((size, size), Image.LANCZOS))
    out.save(path)
