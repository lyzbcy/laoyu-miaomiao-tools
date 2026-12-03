"""Mix the film's audio: the song at one constant speed from the first beat to the last, and the sound effects on
their beats.

Usage: python mix.py     -> out/混音.wav (48 kHz stereo, about -14 LUFS, true peak <= -1 dBTP)
The song is never cut or re-timed: it starts at the film's first beat and plays straight through at consts.ATEMPO;
only the last beats fade. The effects duck it by a few dB with a fast release, so every hit on a beat is heard while the
music stays in front. Reads src/audio.generated.json (written by timeline.py).

Two ffmpeg filters move sound in time unless it is put back, measured here rather than assumed:
- atempo (WSOLA) does not keep a straight time map, and where it puts things depends on the signal: on this episode
  impulses in silence came out 20 ms early of the straight map and the song's drum onsets 7 ms late. through()
  measures the onsets of the real song against the beat frames and centres them (the scatter itself stays: beat by
  beat it is a dozen milliseconds either way, and it is the filter's).
- alimiter delays everything by its attack time (5 ms) unless latency=1 is set.
"""
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consts import *  # noqa: E402,F403
import timeline as T  # noqa: E402
import song_grid  # noqa: E402

SR = 48000
OUT = HERE / 'out' / '混音.wav'
TARGET_LUFS = -14.0
GAIN_SFX = 0.42                                   # level of the effects bus before loudness normalisation
DUCK_DB, DUCK_ATTACK, DUCK_RELEASE = 3.0, 0.010, 0.22
FADE_IN = 0.04                                    # seconds
FADE_LAST_BEATS = 4.0                             # the song fades out over the film's last beats (the end card)
CEILING_DB = -1.5                                 # the limiter's sample ceiling: the peak between samples ends about half a dB higher
PRE = 0.05                                        # seconds of song before the film's first beat go through the filters
CHAIN = {}                                        # what through() measured the last time (reported by main)


def ffmpeg(*args):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *map(str, args)], capture_output=True)
    if r.returncode:   # keep ffmpeg's own reason instead of a bare exit code
        raise RuntimeError(f'ffmpeg {" ".join(map(str, args))[:300]}\n{r.stderr.decode("utf8", "replace").strip()[-600:]}')
    return r.stdout


def load_sfx(name):
    with wave.open(str(SFX / f'{name}.wav'), 'rb') as w:
        return np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768


def place(bus, x, t, gain=1.0, pan=0.0):
    """Add a mono sound into the stereo bus at time t (seconds), panned left (-1) or right (1)."""
    i = int(round(t * SR))
    if i >= len(bus) or i < 0:
        return
    a = (pan + 1) * np.pi / 4                        # constant-power pan
    n = min(len(x), len(bus) - i)
    bus[i:i + n, 0] += gain * np.cos(a) * x[:n]
    bus[i:i + n, 1] += gain * np.sin(a) * x[:n]


def song_chain(src, start, seconds):
    """`seconds` (after the speed-up) of a source from source time `start`, sped up once, 48 kHz stereo.
    This is where ffmpeg puts things, not yet where they belong (see advance())."""
    graph = (f'[0:a]atrim=start={start:.6f}:end={start + seconds * ATEMPO:.6f},asetpts=PTS-STARTPTS,'
             f'atempo={ATEMPO},aresample={SR}[out]')
    pcm = ffmpeg('-i', src, '-filter_complex', graph, '-map', '[out]', '-ac', '2', '-f', 'f32le', '-')
    return np.frombuffer(pcm, '<f4').reshape(-1, 2).astype(np.float32)


def song_format():
    info = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=sample_rate,channels',
                                      '-of', 'json', str(BGM_DIR / SONG_FILE)], capture_output=True, check=True).stdout)['streams'][0]
    return int(info['sample_rate']), int(info['channels'])


def onsets(x, offset):
    """The song's onsets in `x` (48 kHz) against the film's beat frames: `offset` seconds is added to the frames (the raw
    chain starts PRE / ATEMPO before the film). Returns the onset times, the onset strength, the beat times, and for
    every beat the offset in ms of the strongest onset within +-60 ms (under half a beat at any tempo up to 500 BPM,
    so a neighbouring beat is never taken for this one). The tempo filter (WSOLA) moves single onsets by a dozen
    milliseconds either way, so only their middle can be put on the beat: that is what is measured and placed."""
    if x.ndim == 1:
        x = x[:, None]
    path = OUT.parent / '_onsets.wav'
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, x)
    t, b = song_grid.flux_by_band(song_grid.load(path))
    path.unlink()
    beats = [T.F(k) / T.FPS + offset for k in range(int(T.K0), int(T.END) + 1)]
    offs = np.array([song_grid.strongest(t, b['full'], tb, 60)[0] for tb in beats])
    return t, b['full'], beats, offs[~np.isnan(offs)]


def onset_lag(x, offset):
    """By how many output samples the song's onsets in `x` are later than the beat frames (the median offset), and
    within how many ms 90% of them sit of that median."""
    _, _, _, offs = onsets(x, offset)
    middle = float(np.median(offs))
    return middle / 1000 * SR, float(np.percentile(np.abs(offs - middle), 90))


def through(src, total):
    """A source through the film's song chain, cut to the film's length: its time song_t(K0) lands at film time 0.
    Where the chain really put the onsets is measured on it and cut away; nothing is assumed."""
    start = T.song_t(T.K0) - PRE
    assert start >= 0, 'the song starts after the first beat'
    x = song_chain(src, start, PRE / ATEMPO + total + 1)
    lag, _ = onset_lag(x, PRE / ATEMPO)                 # > 0: the onsets came out later than the beat frames
    CHAIN['lag'] = lag                                  # kept for the report: what the chain did, before it was cut away
    drop = round(PRE / ATEMPO * SR + lag)
    out = np.zeros((int(total * SR), 2), dtype=np.float32)
    n = min(len(x) - drop, len(out))
    out[:n] = x[drop:drop + n]
    return out


def song_track(total):
    """The song from the film's first beat to the end, at one speed, its onsets centred on the beat frames."""
    return through(BGM_DIR / SONG_FILE, total)


def envelope_db(x, attack, release):
    """Peak follower of |x| per millisecond block, with separate attack and release times (seconds)."""
    block = SR // 1000
    a = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    a = np.pad(a, (0, -len(a) % block)).reshape(-1, block).max(axis=1)
    e = np.empty_like(a)
    cur = 0.0
    ca, cr = np.exp(-0.001 / attack), np.exp(-0.001 / release)
    for i, v in enumerate(a):                       # 92k blocks: a plain loop is fast enough
        cur = v if v > cur else cur * cr + v * (1 - cr)
        e[i] = cur
    return np.repeat(e, block)[:len(x)]


def loudness(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf8', errors='replace')
    tail = r.stderr[r.stderr.rfind('Summary:'):]
    return (float(re.search(r'I:\s+(-?[\d.]+) LUFS', tail).group(1)),
            float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', tail).group(1)))


def write(path, x):
    """A 48 kHz signal (channels in the last axis) as a 16-bit WAV file."""
    pcm = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', str(x.shape[-1]), '-i', '-',
                    '-c:a', 'pcm_s16le', str(path)], input=pcm, check=True)


def main():
    events = json.loads((HERE / 'src' / 'audio.generated.json').read_text('utf-8'))
    total = T.DURATION / T.FPS
    n = int(total * SR)

    song = song_track(total)[:n]
    sfx = np.zeros((n + SR, 2), dtype=np.float32)
    cache = {}
    for ev in events:
        if ev['name'] not in cache:
            cache[ev['name']] = load_sfx(ev['name'])
        place(sfx, cache[ev['name']], ev['t'], GAIN_SFX * ev['gain'], ev['pan'])
    sfx = sfx[:n]

    # the song gives way a few dB while an effect sounds, and comes straight back
    drive = np.clip(envelope_db(sfx, DUCK_ATTACK, DUCK_RELEASE) / 0.25, 0, 1)
    duck = 10 ** (-DUCK_DB * drive / 20)
    mix = song * duck[:, None] + sfx

    t = np.arange(n, dtype=np.float32) / SR
    fade_in = np.clip(t / FADE_IN, 0, 1)
    fade_out = np.clip((total - t) / (total - T.out(T.END - FADE_LAST_BEATS)), 0, 1) ** 1.5
    mix *= (fade_in * fade_out)[:, None]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    write(OUT, mix)
    lufs, _ = loudness(OUT)
    gain = TARGET_LUFS - lufs
    leveled = OUT.with_name('_leveled.wav')
    # level to the target, then a look-ahead limiter keeps the peak under the ceiling (latency=1: it gives back its 5 ms)
    ffmpeg('-i', OUT, '-af', f'volume={gain:.2f}dB,alimiter=limit={10 ** (CEILING_DB / 20):.4f}:attack=5:release=60:level=false:latency=1',
           '-c:a', 'pcm_s16le', leveled)
    leveled.replace(OUT)
    lufs, peak = loudness(OUT)
    lag, spread = onset_lag(song, 0)
    print(f'{OUT.name}: {total:.3f}s, {len(events)} effects, song {T.song_t(T.K0):.3f}s -> {T.song_t(T.END):.3f}s at {ATEMPO}x, '
          f'the chain put the song\'s onsets {CHAIN["lag"] / SR * 1000:+.1f} ms from the beat frames (cut away); '
          f'now centred to {lag:+.0f} samples ({lag / SR * 1000:+.2f} ms), 90% of them within {spread:.0f} ms; '
          f'integrated {lufs:.1f} LUFS (gain {gain:+.1f} dB), true peak {peak:.1f} dBFS')


if __name__ == '__main__':
    main()
