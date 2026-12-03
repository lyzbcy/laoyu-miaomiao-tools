"""One rendered frame per whole beat, tiled into review sheets, to look at the whole cut before the long render.
The frame is taken a fifth of a beat after the beat, where everything that starts on the beat has landed.

Usage: python beatsheet.py [first-beat] [last-beat] [--half] [--force]      -> review/beats/sheet_NN.jpg
Beats default to the film's first and last beat. Stills in out/stills are reused only while nothing under src/
changed since they were rendered (the folder remembers the hash render.cjs prints with --stamp); after a change,
without that record, or with --force, they are rendered again. BEAT_OFF (default 0.2) is the offset in beats.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE
OFF = float(os.environ.get('BEAT_OFF', '0.2'))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
_tl = json.loads((ROOT / 'src' / 'timeline.generated.json').read_text('utf-8'))
first = int(args[0]) if args else int(_tl['shots'][0]['b0'])
last = int(args[1]) if len(args) > 1 else int(_tl['endBeat'])
step = 0.5 if '--half' in sys.argv else 1
beats = [first + i * step for i in range(int(round((last - first) / step)) + 1)]
names = [f'{k + OFF:g}' for k in beats]            # a little after the beat: pop-ins have landed
stills = ROOT / 'out' / 'stills'
# stills are reused only when a record proves they come from the sources as they are now
stamp = subprocess.run(['node', 'render.cjs', '--stamp'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
mark = stills / '.stamp'
recorded = mark.read_text(encoding='utf-8').strip() if mark.exists() else None
if '--force' in sys.argv or recorded != stamp:
    for old in stills.glob('*.png'):
        old.unlink()
    print('--force: rendering the stills again' if '--force' in sys.argv else
          'no record that the stills come from the current sources (the timeline or a component changed, or beatsheet.py was not run before): rendering them again')
missing = [n for n in names if not (stills / f'{n}.png').exists()]
if missing:
    t = time.time()
    r = subprocess.run(['node', 'render.cjs', '--still', *missing], cwd=ROOT, capture_output=True, text=True, encoding='utf8', errors='replace')
    print(r.stdout[-300:].strip(), r.stderr[-800:] if r.returncode else '', f'({time.time() - t:.0f}s)')
    if r.returncode:
        sys.exit(1)
stills.mkdir(parents=True, exist_ok=True)
mark.write_text(stamp, 'utf-8')
out = ROOT / 'review' / 'beats'
out.mkdir(parents=True, exist_ok=True)
for old in out.glob('sheet_*.jpg'):
    old.unlink()
try:
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 18)
except OSError:
    font = ImageFont.load_default()
TW, TH, COLS, ROWS = 636, 358, 3, 4
per = COLS * ROWS
PERIOD = _tl['beatPeriod']
for n in range(0, len(names), per):
    sheet = Image.new('RGB', (COLS * (TW + 4), ROWS * (TH + 26)), 'white')
    d = ImageDraw.Draw(sheet)
    for i, k in enumerate(names[n:n + per]):
        im = Image.open(stills / f'{k}.png').convert('RGB').resize((TW, TH), Image.LANCZOS)
        x, y = (i % COLS) * (TW + 4), (i // COLS) * (TH + 26)
        sheet.paste(im, (x, y + 24))
        d.text((x + 6, y + 2), f'beat {k}   {_tl["beat0"] + float(k) * PERIOD:5.1f}s', fill='black', font=font)
    sheet.save(out / f'sheet_{n // per:02d}.jpg', quality=88)
print('sheets', (len(names) + per - 1) // per, '->', out)
