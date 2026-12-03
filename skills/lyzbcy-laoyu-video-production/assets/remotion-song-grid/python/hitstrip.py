"""Fifteen consecutive frames of the recording from a hit: two before, the hit frame, twelve after.

Usage: python hitstrip.py <out.jpg> <hit> [x y w h]      (optional content crop x y w h)
Each tile is labelled with its offset from the hit in frames, so the first frame that shows the impact can be read.
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from consts import *
from frames import frames

out, hit = Path(sys.argv[1]), float(sys.argv[2])
c = [int(v) for v in sys.argv[3:7]]
w = 380
h = max(96, round(w * (c[3] / c[2] if c else 1144 / 2340)))
pre = f'crop={CROP_W}:{CROP_H}:{CROP_X}:{CROP_Y},' + (f'crop={c[2]}:{c[3]}:{c[0]}:{c[1]},' if c else '') + f'{TO_SDR}{GRADE}'
f = frames(SRC, 15, pre=pre, ss=hit - 2 / FPS, w=w, h=h)
try:
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 16)
except OSError:
    font = ImageFont.load_default()
cols = 5
rows = (len(f) + cols - 1) // cols
sheet = Image.new('RGB', (cols * (w + 4), rows * (h + 22)), 'white')
d = ImageDraw.Draw(sheet)
for i in range(len(f)):
    x, y = (i % cols) * (w + 4), (i // cols) * (h + 22)
    sheet.paste(Image.fromarray(f[i].astype('uint8')), (x, y + 20))
    d.text((x + 4, y + 1), f'{i - 2:+d}  t={hit + (i - 2) / 60:.3f}', fill='black', font=font)
out.parent.mkdir(parents=True, exist_ok=True)
sheet.save(out, quality=88)
print(out, sheet.size)
