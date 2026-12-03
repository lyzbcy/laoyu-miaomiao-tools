"""Is the rendered film the one the current code and timeline produce?

Usage: python filmmatch.py <film.mp4> [offset=0.25]      -> out/match/filmmatch.txt, out/match/diff_<beat>.jpg
Renders a still of every whole beat + offset now (node render.cjs --still, from the code as it is: a still that may
be older than the film proves nothing) and compares each with the film's frame for the same beat: the mean
difference over the frame and over the worst 20x20 block. Codec noise stays low everywhere; something that moved,
appeared or vanished since the film was rendered shows as a block far above the rest.
The control is the same still against the film one beat later: that is what "a different moment" looks like here.
Exit 1 when there is a suspect, when the control is not clearly above the film (the footage hardly changes from
beat to beat, so the comparison could not tell), or when nothing could be compared.
"""
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

import timeline as T  # noqa: E402
from consts import *  # noqa: E402,F403
from frames import frames_at

film, off = Path(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 0.25
SW, SH, B = 960, 540, 20
STILLS = HERE / 'out' / 'stills'
OUT = HERE / 'out' / 'match'
beats = [k + off for k in range(int(T.K0), int(T.END) + 1)]
report = []


def say(text):
    print(text)
    report.append(text)


def frame(k):
    """Film frame of beat k, rounded the way render.cjs rounds."""
    return int(math.floor((T.out(0) + k * T.P_OUT) * T.FPS + 0.5))


# the stills are rendered now, from the sources as they are now
t0 = time.time()
r = subprocess.run(['node', str(HERE / 'render.cjs'), '--still', *[f'{k:g}' for k in beats]], cwd=HERE, capture_output=True,
                   text=True, encoding='utf8', errors='replace')
if r.returncode:
    print(r.stdout[-300:], r.stderr[-800:])
    sys.exit(1)
have = [k for k in beats if (STILLS / f'{k:g}.png').is_file()]
missing = [k for k in beats if k not in have]
say(f'{len(have)} of {len(beats)} stills rendered now in {time.time() - t0:.0f}s (whole beats + {off}); missing: {missing[:8]}')
if not have:
    sys.exit(f'no still was written to {STILLS}: nothing to compare')


def differences(stills, images):
    """Per still against its film frame: the mean difference over the frame and the worst 20x20 block."""
    rows = []
    for im, fr in zip(stills, images):
        d = np.abs(fr - im).mean(axis=2)
        block = d.reshape(SH // B, B, SW // B, B).mean(axis=(1, 3))
        rows.append((float(d.mean()), float(block.max())))
    return np.array(rows)


stills = [np.asarray(Image.open(STILLS / f'{k:g}.png').convert('RGB').resize((SW, SH), Image.LANCZOS), np.int16) for k in have]
same = frames_at(film, [min(frame(k), T.DURATION - 1) for k in have], SW, SH).astype(np.int16)
later = frames_at(film, [min(frame(k + 1), T.DURATION - 1) for k in have], SW, SH).astype(np.int16)
rows, control = differences(stills, same), differences(stills, later)
mean, worst, c_mean, c_worst = rows[:, 0], rows[:, 1], control[:, 0], control[:, 1]
say(f'film against its own still:  whole-frame mean difference median {np.median(mean):.2f}, max {mean.max():.2f};  worst 20x20 block '
    f'median {np.median(worst):.2f}, 95th percentile {np.percentile(worst, 95):.2f}, max {worst.max():.2f}   (0-255)')
say(f'control, one beat later:     whole-frame mean difference median {np.median(c_mean):.2f}, max {c_mean.max():.2f};  worst 20x20 block '
    f'median {np.median(c_worst):.2f}, max {c_worst.max():.2f}')
limit = max(12.0, float(np.percentile(worst, 95)) * 2)
suspects = [i for i in range(len(have)) if worst[i] > limit]
say(f'suspects (worst block above {limit:.1f}): {[(have[i], round(float(worst[i]), 1)) for i in suspects]}')
OUT.mkdir(parents=True, exist_ok=True)
for i in suspects[:16]:
    d = np.abs(same[i] - stills[i]).mean(axis=2)
    sheet = Image.new('RGB', (SW * 3 + 8, SH), 'white')
    sheet.paste(Image.fromarray(same[i].astype('uint8')), (0, 0))
    sheet.paste(Image.fromarray(stills[i].astype('uint8')), (SW + 4, 0))
    sheet.paste(Image.fromarray(np.clip(d * 8, 0, 255).astype('uint8')).convert('RGB'), (SW * 2 + 8, 0))
    sheet.save(OUT / f'diff_{have[i]:g}.jpg', quality=88)
problems = []
if suspects:
    problems.append(f'{len(suspects)} frame(s) differ from what the current code renders')
if missing:
    problems.append(f'{len(missing)} still(s) missing')
if np.median(c_worst) < 2 * max(float(worst.max()), 1.0):
    problems.append('the control is not clearly above the film: the footage changes too little from beat to beat for this comparison to tell')
say('RESULT: ' + ('the film is what the current code renders' if not problems else '; '.join(problems)))
(OUT / 'filmmatch.txt').write_text('\n'.join(report) + '\n', 'utf-8')
sys.exit(1 if problems else 0)
