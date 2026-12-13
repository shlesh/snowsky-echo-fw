#!/usr/bin/env python3
"""Make one overview image from an unpacked images/ folder.

  python tools/contact_sheet.py work/images sheet.png [min_width]

Only images at least min_width pixels wide are included (default 480, i.e. full screens).
"""
import glob
import os
import sys

from PIL import Image, ImageDraw

if len(sys.argv) < 3:
    sys.exit(__doc__)
src, dst = sys.argv[1], sys.argv[2]
min_w = int(sys.argv[3]) if len(sys.argv) > 3 else 480

files = [f for f in sorted(glob.glob(os.path.join(src, "*.png"))) if Image.open(f).size[0] >= min_w]
if not files:
    sys.exit("no images found")
cols, cw, ch = 6, 240, 125
sheet = Image.new("RGB", (cols * cw, ((len(files) + cols - 1) // cols) * ch), (50, 50, 50))
draw = ImageDraw.Draw(sheet)
for k, f in enumerate(files):
    im = Image.open(f).convert("RGB")
    im.thumbnail((cw - 4, ch - 16))
    x, y = (k % cols) * cw, (k // cols) * ch
    sheet.paste(im, (x + 2, y + 2))
    draw.text((x + 3, y + ch - 14), os.path.basename(f), fill=(255, 255, 0))
sheet.save(dst)
print(f"{len(files)} images -> {dst}")
