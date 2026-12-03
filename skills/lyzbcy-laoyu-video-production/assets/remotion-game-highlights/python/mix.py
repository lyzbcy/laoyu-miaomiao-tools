"""Mix the film's audio: song (1.05x from the first chorus beat), sound effects, and the real in-game audio.

Usage: python mix.py            -> out/混音.wav (48 kHz stereo, ~-14 LUFS, true peak <= -1 dBTP)
Reads audio.generated.json (SFX + original-audio events) and timeline.py (song, total length).
The song ducks a few dB under the effects so every hit on a beat is audible.
"""
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from consts import *  # noqa
import timeline as TL

SR = 48000
OUT = TPL / 'out' / '混音.wav'
GAIN = dict(bgm=1.0, sfx=0.55, orig=0.5)      # bus levels before loudness normalisation
DUCK_DB, DUCK_ATTACK, DUCK_RELEASE = 5.0, 0.012, 0.28
TARGET_LUFS = -14.0
FADE_OUT = 1.6                                # seconds; the end card goes dark on the last beat


def ffmpeg(*args):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *map(str, args)], capture_output=True)
    if r.returncode:   # keep ffmpeg's own reason: "tempo out of range [0.5 - 100]" beats a bare exit code
        raise RuntimeError(f'ffmpeg {" ".join(map(str, args))[:300]}\n{r.stderr.decode("utf8", "replace").strip()[-600:]}')
    return r.stdout


def load_sfx(name):
    with wave.open(str(SFX / f'{name}.wav'), 'rb') as w:
        return np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float64) / 32768


def pan_gains(pan):
    """Constant-power pan, pan in [-1, 1]."""
    a = (pan + 1) * np.pi / 4
    return np.cos(a), np.sin(a)


def place(bus, x, t, gain=1.0, pan=0.0):
    """Add mono or stereo `x` into stereo `bus` at time t (seconds), clipped to the bus."""
    i = int(round(t * SR))
    if i >= len(bus):
        return
    if x.ndim == 1:
        l, r = pan_gains(pan)
        x = np.stack([x * l, x * r], axis=1)
    n = min(len(x), len(bus) - i)
    if n > 0:
        bus[i:i + n] += gain * x[:n]


def atempo(speed):
    """ffmpeg's atempo takes 0.5-100 in one step; a slower clip (seen on a re-timed song: 0.4988) is chained in halves."""
    chain = []
    while speed < 0.5:
        chain.append(0.5)
        speed /= 0.5
    while speed > 2:
        chain.append(2)
        speed /= 2
    chain.append(speed)
    return ','.join(f'atempo={s:.4f}' for s in chain)


def song_track(total):
    """The song from its first chorus beat, sped up like the edit, faded in/out."""
    start = TL.TIMELINE['song']['raw_start']
    pcm = ffmpeg('-ss', f'{start:.3f}', '-i', BGM_DIR / TL.SONG['file'], '-t', total + 0.5,
                 '-af', f"{atempo(TL.SONG['atempo'])},aresample={SR}", '-ac', '2', '-f', 'f32le', '-')
    x = np.frombuffer(pcm, '<f4').reshape(-1, 2).astype(np.float64)
    out = np.zeros((int(total * SR) + SR, 2))
    n = min(len(x), len(out))
    out[:n] = x[:n]
    t = np.arange(len(out)) / SR
    fade = (np.clip(t / 0.08, 0, 1) * np.clip((total - t) / FADE_OUT, 0, 1))[:, None]
    return out * fade


def original_clip(clip, offset=0.0):
    """In-game audio of one clip, time-stretched exactly like its picture."""
    dur = clip['src_out'] - clip['src_in']
    pcm = ffmpeg('-ss', f"{clip['src_in'] + offset:.3f}", '-i', SRC, '-t', f'{dur:.3f}', '-vn',
                 '-af', f"{atempo(clip['speed'])},aresample={SR}", '-ac', '1', '-f', 'f32le', '-')
    x = np.frombuffer(pcm, '<f4').astype(np.float64)
    rms = np.sqrt(np.mean(x ** 2)) + 1e-9
    return x * (10 ** (-24 / 20) / rms)            # every clip to the same loudness before its own gain


def envelope_db(x, attack, release):
    """Follow the peak of |x| (per millisecond block) with different attack / release speeds (seconds)."""
    block = SR // 1000
    a = np.abs(x).max(axis=1)
    a = np.pad(a, (0, -len(a) % block)).reshape(-1, block).max(axis=1)
    step = 0.001
    e = np.empty_like(a)
    cur = 0.0
    ca, cr = np.exp(-step / attack), np.exp(-step / release)
    for i, v in enumerate(a):
        cur = v if v > cur else cur * cr + v * (1 - cr)
        e[i] = cur
    return np.repeat(e, block)[:len(x)]


def loudness(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf8', errors='replace')
    tail = r.stderr[r.stderr.rfind('Summary:'):]
    lufs = float(re.search(r'I:\s+(-?[\d.]+) LUFS', tail).group(1))
    peak = float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', tail).group(1))
    return lufs, peak


def main():
    events = json.loads((TPL / 'src' / 'audio.generated.json').read_text(encoding='utf8'))
    total = TL.DURATION_FRAMES / TL.FPS
    n = int(total * SR)

    bgm = song_track(total)[:n]
    sfx = np.zeros((n + SR, 2))
    orig = np.zeros((n + SR, 2))
    cache = {}
    for ev in events:
        if ev['kind'] == 'sfx':
            if ev['name'] not in cache:
                cache[ev['name']] = load_sfx(ev['name'])
            place(sfx, cache[ev['name']], ev['t'], ev['gain'], ev['pan'])
        else:
            c = TL.CLIP[ev['clip']]
            key = (c['id'], 0.0)
            if key not in cache:
                cache[key] = original_clip(c)
            place(orig, cache[key], ev['t'], ev['gain'])
            if c['id'] == 'ko':                              # every finger shake replays the shatter
                off = 5 / TL.FPS * c['speed']
                key2 = (c['id'], off)
                if key2 not in cache:
                    cache[key2] = original_clip(c, off)
                for s in TL.SHAKES[1:]:
                    place(orig, cache[key2], TL.B(s), ev['gain'])

    # duck the song under the effects
    e = envelope_db(sfx[:n], DUCK_ATTACK, DUCK_RELEASE)
    drive = np.clip(e / 0.25, 0, 1)
    duck = 10 ** (-DUCK_DB * drive / 20)
    mix = bgm * (GAIN['bgm'] * duck[:, None]) + GAIN['sfx'] * sfx[:n] + GAIN['orig'] * orig[:n]
    mix = np.tanh(mix * 1.1) / 1.1                           # gentle safety saturation

    OUT.parent.mkdir(parents=True, exist_ok=True)
    raw = OUT.with_name('_mix_raw.wav')
    write(raw, mix)
    lufs, _ = loudness(raw)
    gain = TARGET_LUFS - lufs
    # level to target, then a look-ahead limiter keeps the true peak under -1 dBTP
    ffmpeg('-i', raw, '-af', f'volume={gain:.2f}dB,alimiter=limit={10 ** (-1.0 / 20):.4f}:attack=5:release=60:level=false',
           '-c:a', 'pcm_s16le', OUT)
    raw.unlink()
    lufs, peak = loudness(OUT)
    print(f'{OUT.name}: {len(mix) / SR:.3f}s  integrated {lufs:.1f} LUFS (gain {gain:+.1f} dB), true peak {peak:.1f} dBFS')


def write(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', '2', '-i', '-',
                    '-c:a', 'pcm_s16le', str(path)], input=pcm, check=True)


if __name__ == '__main__':
    main()
