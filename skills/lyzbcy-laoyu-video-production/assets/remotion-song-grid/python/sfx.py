"""Synthesise every sound effect the timeline asks for (numpy only, no sample library).

Usage: python sfx.py            -> media/sfx/<name>.wav (48 kHz mono 16-bit) + src/sfx.generated.json (durations)
Each sound is normalised to peak 0.9; the mixer applies per-event gain and pan from audio.generated.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
from consts import *  # noqa

SR = 48000
RNG = np.random.default_rng(20261203)
LIB = {}


def t(dur):
    return np.arange(int(dur * SR)) / SR


def noise(dur):
    return RNG.standard_normal(int(dur * SR))


def env(n, a=0.004, d=0.2, curve=5.0):
    """Linear attack `a` seconds, then an exponential-ish decay over `d` seconds."""
    x = np.arange(n) / SR
    e = np.exp(-curve * np.maximum(0, x - a) / d)
    e[x < a] = x[x < a] / max(a, 1e-6)
    return e


def filt(x, kind, fc, order=2):
    if isinstance(fc, (list, tuple)):
        b, a = signal.butter(order, [fc[0] / (SR / 2), fc[1] / (SR / 2)], kind)
    else:
        b, a = signal.butter(order, min(fc, SR / 2 - 100) / (SR / 2), kind)
    return signal.lfilter(b, a, x)


lp = lambda x, fc, o=2: filt(x, 'low', fc, o)      # noqa: E731
hp = lambda x, fc, o=2: filt(x, 'high', fc, o)     # noqa: E731
bp = lambda x, lo, hi, o=2: filt(x, 'band', (lo, hi), o)   # noqa: E731


def sweep(f0, f1, dur, curve=3.0):
    """Sine whose pitch glides f0 -> f1 (exponential-ish)."""
    x = np.linspace(0, 1, int(dur * SR))
    f = f1 + (f0 - f1) * np.exp(-curve * x)
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def bell(freq, dur, partials=((1, 1.0), (2.76, 0.45), (5.4, 0.2), (8.93, 0.08)), decay=4.0):
    x = np.zeros(int(dur * SR))
    for ratio, amp in partials:
        x += amp * np.sin(2 * np.pi * freq * ratio * t(dur)) * env(len(x), 0.002, dur / decay * (1 + ratio * 0.3), 1.0)
    return x


def saw(freq, dur, detune=0.0):
    x = t(dur)
    ph = (freq * (1 + detune) * x) % 1.0
    return 2 * ph - 1


def norm(x, peak=0.9):
    m = np.abs(x).max()
    return (x / m * peak if m > 0 else x).astype(np.float32)


def declick(x, ms=3):
    n = int(SR * ms / 1000)
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)
    x[-n:] *= np.linspace(1, 0, n)
    return x


def mix(*parts):
    """Overlay sounds of different lengths."""
    out = np.zeros(max(len(p) for p in parts))
    for p in parts:
        out[:len(p)] += p
    return out


def register(name):
    def deco(fn):
        LIB[name] = declick(norm(fn()))
        return fn
    return deco


@register('boom')
def _():
    return mix(sweep(90, 34, 0.7) * env(int(0.7 * SR), 0.003, 0.5, 4), 0.6 * lp(noise(0.7), 300) * env(int(0.7 * SR), 0.002, 0.25, 5))


@register('impact_big')
def _():
    return mix(sweep(160, 40, 0.5) * env(int(0.5 * SR), 0.002, 0.35, 4), 0.8 * bp(noise(0.5), 300, 5000) * env(int(0.5 * SR), 0.001, 0.18, 6))


@register('impact')
def _():
    return mix(sweep(140, 50, 0.3) * env(int(0.3 * SR), 0.002, 0.2, 4), 0.5 * bp(noise(0.3), 400, 4000) * env(int(0.3 * SR), 0.001, 0.1, 6))


@register('hit')
def _():
    return mix(0.8 * bp(noise(0.14), 900, 4500) * env(int(0.14 * SR), 0.001, 0.05, 5), sweep(220, 90, 0.14) * env(int(0.14 * SR), 0.001, 0.08, 4))


@register('thud')
def _():
    return mix(sweep(110, 55, 0.25) * env(int(0.25 * SR), 0.002, 0.15, 4), 0.4 * lp(noise(0.25), 500) * env(int(0.25 * SR), 0.001, 0.08, 5))


@register('smack')
def _():
    return mix(1.0 * hp(noise(0.09), 1800) * env(int(0.09 * SR), 0.0008, 0.03, 6),
               0.7 * sweep(320, 110, 0.16) * env(int(0.16 * SR), 0.001, 0.07, 5))


@register('pow')
def _():
    return mix(sweep(420, 60, 0.3) * env(int(0.3 * SR), 0.002, 0.18, 4), 0.9 * bp(noise(0.3), 500, 6000) * env(int(0.3 * SR), 0.001, 0.1, 6))


@register('shatter')
def _():
    out = np.zeros(int(0.7 * SR))
    for _ in range(26):                                   # glass tinkles: short high bells scattered in time
        f = RNG.uniform(2800, 9500)
        st = int(RNG.uniform(0, 0.32) * SR)
        d = RNG.uniform(0.08, 0.3)
        s = np.sin(2 * np.pi * f * t(d)) * env(int(d * SR), 0.001, d / 3, 1.0) * RNG.uniform(0.3, 1.0)
        out[st:st + len(s)] += s[:len(out) - st]
    out += 0.7 * bp(noise(0.7), 2500, 11000) * env(int(0.7 * SR), 0.001, 0.2, 5)
    return out


@register('clang')
def _():
    f = 420
    x = sum(a * np.sin(2 * np.pi * f * r * t(0.6)) for r, a in ((1, 1), (2.42, 0.6), (3.83, 0.4), (5.61, 0.25), (7.9, 0.12)))
    return mix(x * env(int(0.6 * SR), 0.001, 0.4, 3), 0.5 * hp(noise(0.05), 3000) * env(int(0.05 * SR), 0.0005, 0.02, 6))


@register('shield')
def _():
    x = t(0.35)
    f = 520 * np.exp(-x * 2) * (1 + 0.03 * np.sin(2 * np.pi * 22 * x))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(x), 0.002, 0.25, 3)


def whoosh(dur, lo, hi, peak=0.5, up=True):
    """Band-passed noise whose centre glides, with a bell-shaped loudness peaking at `peak` of its length."""
    n = noise(dur)
    steps = 24
    out = np.zeros(len(n))
    block = len(n) // steps + 1
    win = np.hanning(2 * block)
    for i in range(steps):
        frac = (i + 0.5) / steps
        c = lo * (hi / lo) ** (frac if up else 1 - frac)
        seg = bp(n, c / 1.5, c * 1.5)
        s0 = max(0, i * block - block)
        out[s0:s0 + 2 * block] += seg[s0:s0 + 2 * block] * win[:len(out[s0:s0 + 2 * block])]
    x = np.linspace(0, 1, len(n))
    loud = np.exp(-((x - peak) ** 2) / (2 * 0.18 ** 2))
    return out * loud


@register('whoosh')
def _():
    return whoosh(0.4, 500, 3500, 0.55)


@register('swoosh')
def _():
    return whoosh(0.55, 300, 2500, 0.6)


@register('swipe')
def _():
    return whoosh(0.18, 3500, 900, 0.4, up=False)


@register('pop')
def _():
    return mix(sweep(1000, 320, 0.08, 5) * env(int(0.08 * SR), 0.001, 0.05, 4),
               0.3 * hp(noise(0.02), 2000) * env(int(0.02 * SR), 0.0005, 0.01, 5))


@register('blip')
def _():
    return np.sign(np.sin(2 * np.pi * 1250 * t(0.05))) * env(int(0.05 * SR), 0.001, 0.03, 4)


@register('tick')
def _():
    return hp(noise(0.018), 5000) * env(int(0.018 * SR), 0.0005, 0.008, 5)


@register('tock')
def _():
    return mix(np.sin(2 * np.pi * 1900 * t(0.035)) * env(int(0.035 * SR), 0.0008, 0.015, 4), 0.4 * bp(noise(0.035), 1500, 4000) * env(int(0.035 * SR), 0.0005, 0.012, 5))


@register('ding')
def _():
    return bell(1568, 0.7)


@register('chime')
def _():
    out = np.zeros(int(1.0 * SR))
    for i, f in enumerate((1047, 1319, 1568)):
        s = bell(f, 0.6)
        st = int(i * 0.11 * SR)
        out[st:st + len(s)] += s[:len(out) - st]
    return out


@register('beep')
def _():
    return lp(np.sign(np.sin(2 * np.pi * 880 * t(0.13))), 4000) * env(int(0.13 * SR), 0.003, 0.1, 3)


@register('beep_hi')
def _():
    return lp(np.sign(np.sin(2 * np.pi * 1320 * t(0.22))), 5000) * env(int(0.22 * SR), 0.003, 0.16, 3)


@register('idea')
def _():
    out = np.zeros(int(0.8 * SR))
    for i, f in enumerate((1319, 1760, 2637)):
        s = bell(f, 0.5, decay=3.0)
        st = int(i * 0.07 * SR)
        out[st:st + len(s)] += s[:len(out) - st]
    return out


@register('sparkle')
def _():
    out = np.zeros(int(0.6 * SR))
    for _ in range(14):
        f = RNG.uniform(3800, 9000)
        st = int(RNG.uniform(0, 0.25) * SR)
        s = np.sin(2 * np.pi * f * t(0.12)) * env(int(0.12 * SR), 0.001, 0.06, 1.0) * RNG.uniform(0.3, 1.0)
        out[st:st + len(s)] += s[:len(out) - st]
    return out


@register('shimmer')
def _():
    return bp(noise(0.8), 5000, 11000) * env(int(0.8 * SR), 0.15, 0.6, 2)


@register('coin')
def _():
    a = np.sin(2 * np.pi * 1976 * t(0.09)) * env(int(0.09 * SR), 0.002, 0.09, 2)
    b = np.sin(2 * np.pi * 2637 * t(0.4)) * env(int(0.4 * SR), 0.002, 0.3, 2)
    return np.concatenate([a, b])


@register('boing')
def _():
    x = t(0.45)
    f = 380 * (1 + 0.6 * np.exp(-x * 4)) * (1 + 0.12 * np.sin(2 * np.pi * 16 * x)) * np.exp(-x * 1.5)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(x), 0.004, 0.45, 2)


@register('alert')
def _():
    x = t(0.4)
    gate = (np.floor(x * 25) % 2)
    f = 700 + 250 * gate
    return lp(np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)), 3500) * env(len(x), 0.003, 0.4, 1.5)


@register('alarm')
def _():
    x = t(0.7)
    f = 750 + 200 * np.sin(2 * np.pi * 3.5 * x)
    return lp(np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)), 3000) * env(len(x), 0.01, 0.7, 1.2)


@register('buzzer')
def _():
    x = t(0.55)
    return lp(np.sign(np.sin(2 * np.pi * 115 * x)) + 0.6 * np.sign(np.sin(2 * np.pi * 173 * x)), 2200) * env(len(x), 0.004, 0.55, 0.8)


@register('sad')
def _():
    out = np.zeros(int(1.6 * SR))
    notes = [(233, 0.22), (220, 0.22), (208, 0.22), (196, 0.9)]
    pos = 0.0
    for i, (f, d) in enumerate(notes):
        x = t(d)
        vib = 1 + (0.012 * np.sin(2 * np.pi * 5.5 * x) if i == 3 else 0)
        fall = 1 - (0.12 * x / d if i == 3 else 0)
        tone = 0.6 * saw(f, d) + 0.4 * saw(f, d, 0.006)
        tone = lp(tone, 1400) * vib * fall * env(len(x), 0.02, d * 0.9, 1.0)
        st = int(pos * SR)
        out[st:st + len(tone)] += tone[:len(out) - st]
        pos += d
    return out


@register('scratch')
def _():
    x = t(0.3)
    f = 1800 * (1 + 0.9 * np.sin(2 * np.pi * 7 * x))        # wobbly tone under the noise = record scratch
    tone = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.5
    flutter = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 28 * x))
    return bp(tone + noise(0.3), 1200, 7000) * flutter * env(len(x), 0.01, 0.3, 2)


@register('rumble')
def _():
    return lp(noise(0.9), 130) * env(int(0.9 * SR), 0.08, 0.7, 2)


@register('riser')
def _():
    x = t(1.1)
    f = 220 * (9 ** (x / 1.1))
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.5
    n = whoosh(1.1, 600, 6000, 0.85, up=True)
    return (tone + n) * (x / 1.1) ** 1.5


@register('flip')
def _():
    out = np.zeros(int(0.16 * SR))
    for st in (0, int(0.07 * SR)):
        s = bp(noise(0.05), 2500, 9000) * env(int(0.05 * SR), 0.001, 0.02, 5)
        out[st:st + len(s)] += s
    return out


@register('giggle')
def _():
    out = np.zeros(int(0.45 * SR))
    for i in range(3):
        st = int(i * 0.13 * SR)
        d = 0.1
        f = 640 + 90 * i
        s = bp(saw(f, d) + 0.5 * saw(f * 2, d), 500, 2600) * env(int(d * SR), 0.01, d, 1.5)
        out[st:st + len(s)] += s[:len(out) - st]
    return out


@register('whistle')
def _():
    a = np.sin(2 * np.pi * 1850 * t(0.22) * (1 + 0.004 * np.sin(2 * np.pi * 6 * t(0.22)))) * env(int(0.22 * SR), 0.02, 0.25, 1.5)
    b = np.sin(2 * np.pi * 2350 * t(0.32) * (1 + 0.006 * np.sin(2 * np.pi * 6 * t(0.32)))) * env(int(0.32 * SR), 0.01, 0.35, 1.5)
    breath = 0.08 * bp(noise(0.54), 1800, 2600)
    return np.concatenate([a, b]) + breath


@register('harp')
def _():
    out = np.zeros(int(0.8 * SR))
    for i, f in enumerate((523, 587, 659, 784, 880, 1047)):
        st = int(i * 0.06 * SR)
        s = bell(f, 0.5, partials=((1, 1.0), (2, 0.3), (3, 0.1)), decay=2.5)
        out[st:st + len(s)] += s[:len(out) - st]
    return out


@register('drum')
def _():
    return mix(sweep(95, 48, 0.35) * env(int(0.35 * SR), 0.002, 0.25, 4), 0.5 * lp(noise(0.1), 900) * env(int(0.1 * SR), 0.001, 0.04, 6))


@register('fanfare')
def _():
    out = np.zeros(int(1.4 * SR))
    pos = 0.0
    for i, (f, d) in enumerate(((262, 0.12), (330, 0.12), (392, 0.12), (523, 0.95))):
        tone = 0.7 * saw(f, d) + 0.3 * saw(f, d, 0.008)
        tone = lp(tone, 2600) * env(int(d * SR), 0.015, d * 0.8, 1.2)
        st = int(pos * SR)
        out[st:st + len(tone)] += tone[:len(out) - st]
        if i == 3:                                       # final chord
            for g in (330, 392):
                c = lp(saw(g, d), 2600) * env(int(d * SR), 0.015, d * 0.8, 1.2)
                out[st:st + len(c)] += 0.5 * c[:len(out) - st]
        pos += d
    return out


@register('gong')
def _():
    f = 110
    x = sum(a * np.sin(2 * np.pi * f * r * t(1.8)) for r, a in ((1, 1), (1.48, 0.6), (2.31, 0.4), (3.12, 0.25), (4.9, 0.12)))
    return mix(x * env(int(1.8 * SR), 0.01, 1.5, 2.5), 0.5 * bp(noise(0.3), 200, 3000) * env(int(0.3 * SR), 0.001, 0.12, 5))


@register('send')
def _():
    w = whoosh(0.22, 700, 3500, 0.7)
    p = LIB['pop'][:int(0.08 * SR)] * 0.8
    return np.concatenate([w, p])


def write_wav(path, x):
    x = np.asarray(x, dtype=np.float32)
    import wave
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())


if __name__ == '__main__':
    SFX.mkdir(parents=True, exist_ok=True)
    meta = {}
    for name, x in LIB.items():
        write_wav(SFX / f'{name}.wav', x)
        meta[name] = round(len(x) / SR, 4)
    (HERE / 'src').mkdir(exist_ok=True)
    (HERE / 'src' / 'sfx.generated.json').write_text(json.dumps(meta, indent=1))
    print(f'{len(LIB)} sfx -> {SFX}')
