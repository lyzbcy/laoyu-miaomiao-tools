"""Envelope strips of the song with the grid of consts.py drawn on them, to see by eye where the hits fall.

Usage: python song_strip.py <first beat> <last beat>      -> review/song/strip_<first>-<last>_<n>.png, 16 beats per strip
Three bands per strip (below 150 Hz, 300-3000 Hz, above 3 kHz), 100 pixels to the second, height in dB over 60 dB
below the song's loud level. A red line on every beat of consts.py (BEAT_PHASE + k * BEAT_PERIOD), a taller one every
fourth beat. A blue tick wherever a band's level jumps by 6 dB or more in 10 ms: that is where something starts.
Hits that are on the beat have their tick on a red line. Look at a stretch with drums: when the low band's ticks sit
a little before or after the lines on every beat, move BEAT_PHASE by that much.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import butter, sosfiltfilt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consts import *  # noqa: E402,F403

first, last = int(sys.argv[1]), int(sys.argv[2])
SR, PPS, RH, LEFT, PER_STRIP, STEP = 44100, 100, 60, 90, 16, 5     # 100 pixels a second, 16 beats a strip, 5 ms steps
pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(BGM_DIR / SONG_FILE), '-vn', '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                     capture_output=True, check=True).stdout
x = np.frombuffer(pcm, '<f4').astype(np.float64)
ms = SR // 1000


def envelope(band):
    """The loudest RMS of every STEP ms in the band, zero-phase filtered (no delay)."""
    if band == 'low':
        sig = sosfiltfilt(butter(4, 150, btype='low', fs=SR, output='sos'), x)
    elif band == 'mid':
        sig = sosfiltfilt(butter(4, [300, 3000], btype='band', fs=SR, output='sos'), x)
    else:
        sig = sosfiltfilt(butter(4, 3000, btype='high', fs=SR, output='sos'), x)
    e = np.sqrt(np.mean(np.pad(sig ** 2, (0, -len(sig) % ms)).reshape(-1, ms) ** 2, axis=1) + 1e-12)
    return e[:len(e) // STEP * STEP].reshape(-1, STEP).max(axis=1)


envs = [('low < 150 Hz', envelope('low')), ('mid 300-3000 Hz', envelope('mid')), ('high > 3 kHz', envelope('high'))]
try:
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 12)
except OSError:
    font = ImageFont.load_default()
width = int(PER_STRIP * BEAT_PERIOD * PPS)
out = HERE / 'review' / 'song'
out.mkdir(parents=True, exist_ok=True)
starts = list(range(first, last + 1, PER_STRIP))
for page in range(0, len(starts), 3):
    group = starts[page:page + 3]
    sheet = Image.new('RGB', (LEFT + width + 10, len(group) * (3 * (RH + 2) + 26) + 6), 'white')
    d = ImageDraw.Draw(sheet)
    y = 4
    for k0 in group:
        t0 = BEAT_PHASE + k0 * BEAT_PERIOD
        c0, c1 = int(t0 * 1000 / STEP), int((t0 + PER_STRIP * BEAT_PERIOD) * 1000 / STEP) + 1
        for name, e in envs:
            level = np.percentile(e, 99.9)                      # one loud level for the whole song: strips stay comparable
            seg = e[c0:c1]
            h = np.clip((20 * np.log10(seg / level + 1e-9) + 60) / 60, 0, 1)
            d.rectangle([LEFT, y, LEFT + width, y + RH], outline=(190, 190, 190))
            d.line([(LEFT + int(i * STEP * PPS / 1000), y + RH - 2 - h[i] * (RH - 4)) for i in range(len(h))], fill=(0, 0, 0), width=1)
            for b in range(PER_STRIP + 1):
                xx = LEFT + int(b * BEAT_PERIOD * PPS)
                tall = b % 4 == 0
                d.line([(xx, y - (4 if tall else 1)), (xx, y + RH + (4 if tall else 1))], fill=(255, 0, 0), width=1)
                if tall and name.startswith('high'):
                    d.text((xx + 2, y + RH + 6), str(k0 + b), fill=(200, 0, 0), font=font)
            r = 20 * np.log10(seg[2:] / np.maximum(seg[:-2], 1e-9))        # the rise over 10 ms
            top = np.ones(len(r), bool)                                    # ... the largest within +-20 ms
            for s in (1, 2, 3, 4):
                top[s:] &= r[s:] >= r[:-s]
                top[:-s] &= r[:-s] >= r[s:]
            for i in np.where((r >= 6) & top)[0]:
                xx = LEFT + int((i + 2) * STEP * PPS / 1000)
                d.line([(xx, y + 1), (xx, y + 9)], fill=(0, 90, 255), width=2)
            d.text((4, y + RH // 2 - 7), name, fill='black', font=font)
            y += RH + 2
        y += 22
    path = out / f'strip_{first}-{last}_{page // 3}.png'
    sheet.save(path)
    print(path)
