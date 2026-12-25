#!/usr/bin/env python3
"""Make a transparent, cropped copy of a signature photo. Usage: prep_signature.py IN.png OUT.png
Ink becomes black with alpha from darkness; the paper background becomes fully transparent."""
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("L")
a = im.point(lambda v: 0 if v > 215 else min(255, int((215 - v) * 255 / 120)))
out = Image.new("RGBA", im.size, (0, 0, 0, 0))
out.putalpha(a)
out = out.crop(out.getbbox())
out.save(sys.argv[2])
print(out.size)
