"""One stretch of the song, large, to read where syllables start by eye: the full spectrogram and, under it, the same
with the broad part (drums, noise) taken away; 60-5000 Hz on a log scale, 1000 pixels to the second. The beat grid is
drawn over both (bars orange, quarters ticked), and under the picture the units to check, so a glance says whether a
syllable starts on its beat.

Usage: python lyric_strip.py <first beat> <last beat> [beat:label ...]      -> review/lyrics/strip_<first>_<last>.png
    python lyric_strip.py 60 63 60.5:左 61:左 62:左 62.5:左 63.5:偏
The labels come from the table lyric_fit.py prints (its LOOK units first). Reading a spectrogram says where a sound
starts, not which word it is: it settles a unit's beat, the words come from the lyrics.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import median_filter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consts import *  # noqa: E402,F403

OUT = HERE / 'review' / 'lyrics'
SR, HOP, N_FFT, PPS, ROWS, HI = 22050, 32, 1024, 1000, 360, 5000    # 1.45 ms hops; picture rows; top of the scale in Hz


def font(size):
    for name in ('C:/Windows/Fonts/msyh.ttc', '/System/Library/Fonts/PingFang.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def spectrogram(x):
    """Two log-frequency pictures of the samples `x`: the full spectrum, and what is left when the broad part is taken
    away (each bin minus its median over 60 ms): the narrow peaks, i.e. the sung notes."""
    win = np.hanning(N_FFT)
    count = 1 + (len(x) - N_FFT) // HOP
    freqs = np.fft.rfftfreq(N_FFT, 1 / SR)
    bins = [int(np.argmin(np.abs(freqs - e))) for e in np.geomspace(60, HI, ROWS + 1)]
    full, tonal = np.empty((ROWS, count), np.float32), np.empty((ROWS, count), np.float32)
    for i in range(0, count, 6000):                                   # a few thousand frames at a time: little memory
        j = min(count, i + 6000)
        frames = x[(np.arange(i, j)[:, None] * HOP) + np.arange(N_FFT)[None, :]] * win
        spec = np.abs(np.fft.rfft(frames, axis=1))
        res = np.maximum(spec - median_filter(spec, size=(1, 41)), 0)
        for row, (p, q) in enumerate(zip(bins[:-1], bins[1:])):
            full[row, i:j] = spec[:, p:q + 1].max(axis=1)
            tonal[row, i:j] = res[:, p:q + 1].max(axis=1)
    return full, tonal


def shade(rows, cols, floor_db):
    db = 20 * np.log10(rows[:, cols] + 1e-9)
    top = np.percentile(db, 99.95)
    return Image.fromarray((np.clip((db - (top - floor_db)) / floor_db, 0, 1)[::-1] * 255).astype(np.uint8)).convert('RGB')


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit(__doc__)
    k0, k1 = float(args[0]), float(args[1])
    if not 0 < k1 - k0 <= 12:
        sys.exit('give a stretch of the song from one beat to twelve long (1000 pixels to the second)')
    marks = [m.split(':', 1) for m in args[2:]]
    a, b = BEAT_PHASE + k0 * BEAT_PERIOD - 0.05, BEAT_PHASE + k1 * BEAT_PERIOD + 0.05
    whole = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(BGM_DIR / SONG_FILE), '-vn', '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                                         capture_output=True, check=True).stdout, '<f4').astype(np.float64)
    x = whole[max(0, int(a * SR)):int(b * SR)]                       # the whole file is decoded, then cut by sample: no seek to be off by
    full, tonal = spectrogram(x)
    w = int((b - a) * PPS)
    cols = np.clip(((np.arange(w) / PPS - N_FFT / 2 / SR) * SR / HOP).astype(int), 0, full.shape[1] - 1)   # the frame of each pixel column

    left, hgt, gap, top = 56, ROWS, 14, 34
    img = Image.new('RGB', (left + w, top + 2 * hgt + gap + (110 if marks else 20)), 'white')
    img.paste(shade(full, cols, 60), (left, top))
    img.paste(shade(tonal, cols, 42), (left, top + hgt + gap))
    d = ImageDraw.Draw(img)
    big, small = font(14), font(12)
    k = int(np.ceil(k0))
    while k <= k1:
        px = left + int((BEAT_PHASE + k * BEAT_PERIOD - a) * PPS)
        bar = k % 4 == 0
        for y0 in (top, top + hgt + gap):
            d.line([(px, y0 - 16), (px, y0 + hgt + 8)], fill=(255, 140, 0) if bar else (120, 120, 120), width=2 if bar else 1)
        d.text((px + 3, top - 32), str(k), fill=(200, 80, 0) if bar else (50, 50, 50), font=big)
        for s in (1, 2, 3):                                          # the quarter beats, ticked along the bottom of each picture
            sx = px + int(s * BEAT_PERIOD / 4 * PPS)
            for y0 in (top, top + hgt + gap):
                d.line([(sx, y0 + hgt), (sx, y0 + hgt + (7 if s == 2 else 4))], fill=(90, 90, 90))
        k += 1
    for panel, y0 in (('full', top), ('tonal', top + hgt + gap)):
        d.rectangle([left, y0, left + w, y0 + hgt], outline=(0, 0, 0))
        d.text((2, y0 + 4), panel, fill='black', font=big)
        for hz in (100, 200, 500, 1000, 2000, 5000):
            y = y0 + int(hgt * (1 - np.log(hz / 60) / np.log(HI / 60)))
            d.text((2, y - 8), str(hz), fill='black', font=small)
    y = top + 2 * hgt + gap + 16
    for beat, label in marks:
        px = left + int((BEAT_PHASE + float(beat) * BEAT_PERIOD - a) * PPS)
        d.line([(px, y - 12), (px, y + 6)], fill=(0, 90, 255), width=2)
        d.text((px - 7, y + 8), label, fill=(0, 90, 255), font=big)
        d.text((px - 10, y - 30), beat, fill=(0, 90, 255), font=small)
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f'strip_{k0:g}_{k1:g}.png'
    img.save(out)
    print(out)


if __name__ == '__main__':
    main()
