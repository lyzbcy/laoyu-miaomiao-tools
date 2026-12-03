"""A tone-mapped still at half size with a labelled content grid (every 200 px), to read positions exactly.

Usage: python grid_still.py <t> <out.jpg> [x y w h]      (optional content crop x y w h: that part at full size, grid every 50 px)
"""
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from consts import *

t, out = sys.argv[1], Path(sys.argv[2])
c = [int(v) for v in sys.argv[3:7]]
pre = f'crop={CROP_W}:{CROP_H}:{CROP_X}:{CROP_Y},' + (f'crop={c[2]}:{c[3]}:{c[0]}:{c[1]},' if c else '')
raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', t, '-i', str(SRC), '-frames:v', '1', '-vf', pre + f'{TO_SDR}{GRADE}',
                      '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
w, h = (c[2], c[3]) if c else (CROP_W, CROP_H)
im = Image.frombytes('RGB', (w, h), raw)
scale = 1 if c else 0.5
if not c:
    im = im.resize((w // 2, h // 2), Image.LANCZOS)
dr = ImageDraw.Draw(im)
try:
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 13)
except OSError:
    font = ImageFont.load_default()
x0, y0 = (c[0], c[1]) if c else (0, 0)
step = 50 if c else 200
for x in range((x0 // step) * step, x0 + w + 1, step):
    px = (x - x0) * scale
    dr.line([(px, 0), (px, im.height)], fill=(255, 255, 0), width=1)
    dr.text((px + 2, 2), str(x), fill=(255, 255, 0), font=font)
for y in range((y0 // step) * step, y0 + h + 1, step):
    py = (y - y0) * scale
    dr.line([(0, py), (im.width, py)], fill=(0, 255, 255), width=1)
    dr.text((2, py + 2), str(y), fill=(0, 255, 255), font=font)
out.parent.mkdir(parents=True, exist_ok=True)
im.save(out, quality=90)
print(out, im.size)
