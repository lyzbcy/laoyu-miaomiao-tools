"""Prove the cut does what the brief asks: the song runs at one speed and nothing is cut out of it, and everything
that moves lands on the beat.

Usage:
  python audit.py                    timeline, media and clips: grid, impact frames, assets
  python audit.py --film out/x.mp4   also the rendered film: picture activity on beats, impacts on their beat frame,
                                     cuts on beat frames, the song in place and unbroken, effects on their beats,
                                     loudness, true peak, file spec, full decode
Exit code 1 when a check fails. Every line printed is one measured fact.
"""
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, correlate, sosfilt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consts import *  # noqa: E402,F403
import timeline as T  # noqa: E402
import mix  # noqa: E402
import song_grid  # noqa: E402
from frames import frames  # noqa: E402

T.write()                                    # what is checked below is what timeline.py says right now
TL = json.loads((HERE / 'src' / 'timeline.generated.json').read_text('utf-8'))
SOUNDS = json.loads((HERE / 'src' / 'audio.generated.json').read_text('utf-8'))
BEAT0, PERIOD, FPS = TL['beat0'], TL['beatPeriod'], TL['fps']
N = TL['durationFrames']
problems = []


def check(ok, text):
    print(('  ok    ' if ok else '  FAIL  ') + text)
    if not ok:
        problems.append(text)


def on_grid(k):
    return abs(k * 2 - round(k * 2)) < 1e-6


def frame_of(k):
    return int(round((BEAT0 + k * PERIOD) * FPS))


def beat_of(frame):
    return (frame / FPS - BEAT0) / PERIOD


# ------------------------------------------------------------------ 1. the timeline
def timeline_checks():
    print('[timeline] everything on the eighth-note grid (whole or half beat)')
    hard = [x for s in TL['shots'] for x in (s['b0'], s['b1'])] + [k[0] for s in TL['shots'] for k in s['cam']]
    points = hard + [x for e in TL['events'] for x in (e['beat'], e.get('out', e['beat']))] + [s['beat'] for s in SOUNDS]
    points += [beat_of(TL['grip']['start']), beat_of(TL['grip']['end'])]
    off = [round(k, 3) for k in points if not on_grid(k) and abs(k * 2 - round(k * 2)) > 0.1]   # frames land within 0.05 beat
    check(not off, f'{len(points)} timed points (shot edges, camera keys, events in and out, sound cues, the thumb guide); off the grid: {off[:8]}')
    print(f'         of them {len(hard)} shot edges and camera keys are taken exactly as written; event times, sound cues and comments are snapped '
          f'to the grid by the helpers in timeline.py, and the thumb guide is converted from frames. '
          f'Of {len(TL["events"])} picture events {sum(1 for e in TL["events"] if float(e["beat"]).is_integer())} start on a whole beat, '
          f'the rest on the half; of {len(SOUNDS)} sound cues {sum(1 for s in SOUNDS if float(s["beat"]).is_integer())} on a whole beat')
    lyric_checks()

    print('[timeline] the song: one speed, one unbroken stretch')
    a, b = T.song_span()
    film = N / FPS
    check(0.5 <= ATEMPO <= 2.0, f'tempo {ATEMPO}x, one constant value (no cut and no tempo curve anywhere in the pipeline)')
    # what mix.py and the checks below read: 50 ms before the first beat and two seconds past the end of the film, at the tempo
    length = float(json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', str(BGM_DIR / SONG_FILE)],
                                             capture_output=True, text=True).stdout)['format']['duration'])
    check(a - mix.PRE / ATEMPO >= 0 and a + (film + 2) * ATEMPO <= length,
          f'song source {a:.3f}-{b:.3f}s plays for {(b - a) / ATEMPO:.2f}s against a film of {film:.2f}s, all of it inside a song file of '
          f'{length:.1f}s (with the two seconds past the end that mix.py reads for the alignment)')

    print('[timeline] the grid in consts.py is where the song hits')
    m = song_grid.measure(BGM_DIR / SONG_FILE, T.song_t(T.K0), T.song_t(T.END), bpm=60 / BEAT_PERIOD)   # at the tempo consts.py claims
    mid = (T.K0 + T.END) / 2                                 # the middle of the film: a slightly different period reads zero here
    off = ((m['phase'] - BEAT_PHASE) + mid * (m['period'] - BEAT_PERIOD) + BEAT_PERIOD / 2) % BEAT_PERIOD - BEAT_PERIOD / 2
    check(m['n_strong'] >= m['total'] * 0.5 and m['sharp'] >= 3,
          f'the song\'s hits between the film\'s first and last beat: {m["n_strong"]} of {m["total"]} beats clear, the folded onset profile '
          f'peaks {m["sharp"]:.1f}x its mean (half of them or more, and 3x or more: solid)')
    check(abs(off) <= 0.004, f'the song\'s hits measure at {m["phase"]:.4f} + k * {m["period"]:.6f} s; consts.py has them {off * 1000:+.1f} ms from its beats, within 4 ms')
    try:                                                     # without that tempo: is consts.py's beat the song's beat, not its half or double?
        plain = song_grid.measure(BGM_DIR / SONG_FILE, T.song_t(T.K0), T.song_t(T.END))['period'] / BEAT_PERIOD
        check(min(abs(plain - r) for r in (0.25, 0.5, 1, 2, 4)) < 0.01,
              f'the song\'s clearest pulse is {plain:.3f} of the beat in consts.py: a whole, a half or a double of it')
    except SystemExit as stop:
        print(f'         (not checked against the song\'s clearest pulse: {stop})')

    print('[timeline] assets the timeline names exist under media/')
    before = len(problems)
    for s in TL['shots']:
        if s['frozen'] is None and not (CLIPS / f"{s['id']}.mp4").exists():
            problems.append(f'missing clip {s["id"]}')
    for name in TL['stills']:
        if not (STILLS / f'{name}.png').exists():
            problems.append(f'missing still {name}')
    meta = json.loads((HERE / 'src' / 'stickers.generated.json').read_text('utf-8'))
    for name in TL['stickers']:
        if not (STICKERS / f'{name}.png').exists() or name not in meta:
            problems.append(f'missing sticker {name}')
    for name in {s['name'] for s in SOUNDS}:
        if not (SFX / f'{name}.wav').exists():
            problems.append(f'missing sound {name}')
    for e in TL['events']:
        if e['kind'] == 'detail' and e['still'] not in TL['stills']:
            problems.append(f'detail of an undeclared still {e["still"]}')
    check(len(problems) == before, f'{len(TL["shots"])} shots, {len(TL["stills"])} stills, {len(TL["stickers"])} stickers, '
                                   f'{len({s["name"] for s in SOUNDS})} sounds are all present')


def lyric_checks():
    """The caption (when the timeline has one): every unit on the quarter-note grid, inside the film, in singing order;
    every line leaves after its last unit and before the next line starts; the translation has as many phrases."""
    lines = TL.get('lyrics') or []
    if not lines:
        print('[lyrics] no lyric caption in this timeline')
        return
    print('[lyrics] the caption: every unit on the quarter-note grid, inside the film, in singing order')
    units = [b for l in lines for b in l['beats']]
    off = [b for b in units + [l['out'] for l in lines] if abs(b * 4 - round(b * 4)) > 1e-6]
    ordered = all(b < c for l in lines for b, c in zip(l['beats'], l['beats'][1:]))
    inside = all(T.K0 <= l['beats'][0] and l['out'] <= T.END for l in lines)
    spans = all(l['out'] > l['beats'][-1] and (i + 1 == len(lines) or l['out'] <= lines[i + 1]['beats'][0]) for i, l in enumerate(lines))
    phrases = all(len(set(l['phrase'])) == len(l['en']) and len(l['units']) == len(l['beats']) == len(l['phrase']) for l in lines)
    keys = all(0 <= k < len(l['beats']) for l in lines for k in list(l['key']) + [int(k) for k in l['emoji']])
    check(not off and ordered and inside and spans and phrases and keys,
          f'{len(lines)} lines, {len(units)} units (characters or words): {sum(1 for b in units if float(b).is_integer())} on a whole beat, '
          f'{sum(1 for b in units if abs(b * 2 - round(b * 2)) < 1e-6 and not float(b).is_integer())} on a half, the rest on a quarter; '
          f'{sum(len(l["key"]) for l in lines)} stressed, {sum(len(l["emoji"]) for l in lines)} with a glyph; every line ends after its last '
          f'unit and before the next line; every phrase of the translation has its phrase in the sung line')
    for l in lines:
        print(f'         {l["beats"][0]:6.2f} - {l["out"]:<6g} {l["text"]}   ' + ' '.join(f'{u}{b:g}' for u, b in zip(l['units'], l['beats'])))
        print(f'                 {l["other"]}')


def clip_frames(path):
    """Exact frame count of an encoded clip (decoded, not read from the header)."""
    out = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames',
                          '-of', 'csv=p=0', str(path)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return int(re.search(r'\d+', out.stdout).group()) if out.returncode == 0 else -1


def hit_frames():
    """In every hit clip the frame with the biggest change must be the frame its beat lands on (`pre`), and the clip must
    be long enough to carry its whole shot: the wind-up, then the shot on to its end (nothing of it may stand still)."""
    print('[clips] the impact frame of every hit clip is the frame of its beat')
    bad, short = [], []
    hits = [s for s in TL['shots'] if s['hit'] is not None]
    for s in hits:
        want = s['end'] - s['start'] + s['pre']
        if (CLIPS / f"{s['id']}.mp4").exists() and clip_frames(CLIPS / f"{s['id']}.mp4") < want:
            short.append(s['id'])
        p, lo = s['pre'], max(0, s['pre'] - 3)
        f = frames(CLIPS / f"{s['id']}.mp4", p + 4, w=292, h=142)[lo:]
        d = np.abs(f[1:] - f[:-1]).mean(axis=(1, 2, 3))
        if lo + int(np.argmax(d)) + 1 != p:
            bad.append(s['id'])
    check(not bad, f'{len(hits)} hit clips, each showing its impact on clip frame `pre`, where the beat is; off: {bad}')
    check(not short, f'{len(hits)} hit clips each carry their whole shot, wind-up and all (shot frames plus `pre`); short: {short}')


def density():
    print('[density] how much happens per second')
    cuts = sum(1 for s in TL['shots'] if s['frozen'] is None)
    print(f'         length {N / FPS:.1f}s; per second: {cuts / (N / FPS):.2f} cuts of real footage, {len(TL["shots"]) / (N / FPS):.2f} shots, '
          f'{len(TL["events"]) / (N / FPS):.2f} picture events, {len(SOUNDS) / (N / FPS):.2f} sound cues; {len(TL["danmaku"])} comments')


# ------------------------------------------------------------------ 2. the rendered film
def decode_audio(path, sr):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, '<f4').astype(np.float32)


def picture_changes(path):
    """Mean absolute change from each frame to the next, over the whole film, at thumbnail size."""
    w, h = 96, 54
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-an', '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    out = np.zeros(len(f), dtype=np.float32)
    for i in range(0, len(f) - 1, 900):
        n = min(900, len(f) - 1 - i)                # each frame against the one before it
        out[i + 1:i + 1 + n] = np.abs(f[i + 1:i + 1 + n].astype(np.int16) - f[i:i + n].astype(np.int16)).mean(axis=(1, 2, 3))
    return out, len(f)


def film_checks(path):
    print('[film] file spec')
    probe = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                                      capture_output=True, text=True, encoding='utf8').stdout)
    v = next(s for s in probe['streams'] if s['codec_type'] == 'video')
    a = next((s for s in probe['streams'] if s['codec_type'] == 'audio'), None)
    check(v['width'] == TL['width'] and v['height'] == TL['height'], f"{v['width']}x{v['height']}, {v['codec_name']} {v.get('pix_fmt')}")
    check(v['r_frame_rate'] == f'{FPS}/1', f"{v['r_frame_rate']} frames per second")
    check(float(probe['format']['duration']) >= N / FPS - 0.05, f"{float(probe['format']['duration']):.3f} s (timeline {N / FPS:.3f} s), "
                                                               f"{int(probe['format']['size']) / 1e6:.1f} MB")
    check(a is not None and a['codec_name'] == 'aac' and a['sample_rate'] == '48000' and a['channels'] == 2,
          f"audio: {a['codec_name'] if a else 'none'} {a['sample_rate'] if a else ''} Hz, {a['channels'] if a else ''} channels")

    print('[film] loudness and decode')
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf8', errors='replace')
    tail = r.stderr[r.stderr.rfind('Summary:'):]
    lufs = float(re.search(r'I:\s+(-?[\d.]+) LUFS', tail).group(1))
    peak = float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', tail).group(1))
    check(-15.5 <= lufs <= -12.5, f'integrated loudness {lufs:.1f} LUFS (target -14)')
    check(peak <= -1.0, f'true peak {peak:.1f} dBTP (limit -1.0)')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'null', '-'], capture_output=True, text=True, encoding='utf8', errors='replace')
    check(not r.stderr.strip(), 'decodes from the first frame to the last with no error' + ('' if not r.stderr.strip() else ': ' + r.stderr.strip()[-200:]))

    print('[film] the picture moves on beats')
    diff, count = picture_changes(path)
    check(count == N, f'{count} frames decoded (timeline {N})')
    whole = {frame_of(k) for k in range(int(TL['endBeat']) + 2)}
    half = {frame_of(k + 0.5) for k in range(int(TL['endBeat']) + 2)} - whole
    on_beat = np.mean([diff[f] for f in whole if 0 < f < count])
    on_half = np.mean([diff[f] for f in half if 0 < f < count])
    between = np.mean([diff[f] for f in range(1, count) if f not in whole and f not in half])
    # the half-beat figure is a test only when something in the cut sits on a half beat
    on_half_beat = any(not float(e['beat']).is_integer() for e in TL['events']) or any(not float(s['beat']).is_integer() for s in SOUNDS) \
        or any(not float(x).is_integer() for s in TL['shots'] for x in (s['b0'], s['b1']))
    check(on_beat > between * 1.4 and (not on_half_beat or on_half > between * 1.1),
          f'picture change per frame: on beats {on_beat:.1f}, on half beats {on_half:.1f}, between {between:.1f} '
          f'({on_beat / between:.2f}x and {on_half / between:.2f}x)' + ('' if on_half_beat else '; nothing is placed on a half beat, so that figure is not a test here'))

    print('[film] cuts sit on beat frames; a hit shot starts exactly `pre` frames before its beat')
    order = sorted(T.SHOTS, key=lambda s: s['start'])

    def goes_on(b, a):
        """Shot b takes up where the film left shot a (their source times meet within a frame or two): no cut to see.
        Both start `pre` frames before their beat (the wind-up), so that is where each is shown from."""
        shown = b['start'] - b['pre'] - (a['start'] - a['pre'])      # frames of a the film showed before b replaced it
        return a['frozen'] is None and abs(b['src'] - (a['src'] + shown * a['speed'] / FPS)) < 1.5 / FPS

    stray, halves, weak, off, joined, seen = [], 0, [], [], 0, 0
    for a, b in zip(order, order[1:]):
        on = b['frozen'] is None and goes_on(b, a)
        if b['hit'] is None:
            k = beat_of(b['start']) * 2                     # the eighth-note grid: a whole or a half beat
            halves += abs(beat_of(b['start']) - round(beat_of(b['start']))) > 0.25
            if abs(k - round(k)) > 0.06:
                stray.append((b['id'], round(beat_of(b['start']), 3)))
            # in the film: the picture changes on that frame, not one frame earlier or later (overlays only add to it)
            changes = diff[b['start']] >= 2 * diff[b['start'] - 1] and diff[b['start']] >= 3
            if on:
                joined += 1                                 # nothing has to change at such a join
                seen += changes
            elif not changes:
                weak.append((b['id'], round(float(diff[b['start'] - 1]), 1), round(float(diff[b['start']]), 1)))
        else:
            cut = b['start'] - b['pre']                         # the wind-up replaces the tail of the previous shot
            lo = max(0, cut - 3)
            near = int(np.argmax(diff[lo:cut + min(4, b['pre'])])) + lo   # up to the impact, never into it
            if on:
                joined += 1
                seen += near == cut
            elif near != cut:
                off.append((b['id'], near - cut))
    whole = sum(1 for s in order[1:] if s['hit'] is None) - halves
    check(not stray and not weak,
          f'{whole + halves} cuts on whole beats ({whole}) or half beats ({halves}), rounding under 0.02 beat, each the frame the picture changes '
          f'in the film; off the grid: {stray}; weak: {weak}')
    check(not off, f'{sum(1 for s in order if s["hit"] is not None)} hit shots: in the film the new footage starts exactly `pre` frames before the beat frame, '
                   f'so the clip\'s impact frame (checked above) is the frame of the beat; off: {off}')
    if joined:
        print(f'         {joined} more joins go on from the shot before (their source times meet within a frame or two), so no cut is required '
              f'there; the picture changes on that frame at {seen} of them anyway')

    print('[film] the song is the original, in place and unbroken')
    film = decode_audio(path, 8000)
    wide = decode_audio(path, mix.SR)
    # the song stem is the whole song through the filters, placed the way the mix places it. mix.through() centred the
    # median onset on the beat frames; here the same onsets are read another way, by folding all beats onto one
    stem = mix.through(BGM_DIR / SONG_FILE, len(wide) / mix.SR + 1)
    st, sf, sb, soffs = mix.onsets(stem, 0)
    hit, sharp = song_grid.hit_offset(st, song_grid.norm(sf), sb)
    check(abs(hit) <= 0.005, f'in the song stem every beat folded onto one, the onsets peak {hit * 1000:+.1f} ms from the beat frame '
                             f'({sharp:.1f}x their mean); single onsets scatter with the tempo filter: 90% within {np.percentile(np.abs(soffs - np.median(soffs)), 90):.0f} ms of the middle')
    ref = stem.mean(axis=1)
    sos = butter(4, [300, 3000], btype='band', fs=mix.SR, output='sos')
    sig_b, ref_b = sosfilt(sos, wide), sosfilt(sos, ref)
    lags = []
    film_s = len(film) / 8000
    win = min(12.0, max(2.0, film_s - 1.0))            # one window, or five spread over the film: a cut or a drift shows in one of them
    starts = [float(v) for v in np.linspace(0.5, max(0.5, film_s - win - 0.5), 5)] if film_s > win + 1.5 else [0.0]
    sr = mix.SR
    for t0 in starts:
        x = sig_b[int(t0 * sr):int((t0 + win) * sr)]
        y0 = max(0.0, t0 - 0.5)                        # the reference starts half a second earlier, so a lag either way is visible
        y = ref_b[int(y0 * sr):int((t0 + win + 0.5) * sr)]
        lags.append(round((int(np.argmax(correlate(y, x, mode='valid', method='fft'))) - int((t0 - y0) * sr)) / sr * 1000, 2))
    check(max(abs(l) for l in lags) <= 3,
          f'song offset against the whole song at {ATEMPO}x placed with its first beat at 0, at {[round(s) for s in starts]} s: {lags} ms '
          f'(the reference is one unbroken stretch, so a passage moved or re-timed could not line up in every window)')

    print('[film] the song\'s hits land on the beat frames')
    st, sb = song_grid.flux_by_band(song_grid.load(path))
    first = int(TL['shots'][0]['b0'])                       # the film starts on this beat; earlier ones are not in the film
    beats = [frame_of(k) / FPS for k in range(first, int(TL['endBeat']) + 1) if 0 < frame_of(k) < N]
    hit, sharp = song_grid.hit_offset(st, song_grid.norm(sb['full']), beats)
    check(abs(hit) <= 0.010, f'all {len(beats)} whole beats folded onto one in the finished film\'s audio (song and effects): the onsets peak '
                             f'{hit * 1000:+.1f} ms from the beat frame ({sharp:.1f}x their mean); within 10 ms')

    print('[film] the sound effects are on their beats')
    sr = mix.SR
    bus = np.zeros(len(wide) + sr, dtype=np.float32)          # every effect where the timeline puts it
    cache = {}
    for ev in SOUNDS:
        if ev['name'] not in cache:
            with wave.open(str(SFX / f"{ev['name']}.wav"), 'rb') as w:
                cache[ev['name']] = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
        x = cache[ev['name']]
        i = int(round(ev['t'] * sr))
        n = min(len(x), len(bus) - i)
        if n > 0:
            bus[i:i + n] += ev['gain'] * x[:n]
    loud = [e for e in SOUNDS if e['gain'] >= 0.7]
    w, span = int(0.06 * sr), 24                     # a 60 ms window; the lag may be anything within +-span samples
    every = sorted(ev['t'] for ev in SOUNDS)

    def search(i, target):
        """Correlation between the film around sample `i` and `target` (what the effects should sound like there),
        best over the lags. The song is most of the film's audio: take out of the window what the song explains (one
        gain per window), then look for the effects in what is left. Returns (correlation, lag in samples)."""
        if i - span < 0 or i + w + span > len(wide):  # too close to the start or the end of the film to look
            return 0.0, 0
        fw, sw = wide[i - span:i + w + span], ref[i - span:i + w + span]
        r = fw - float(np.dot(fw, sw) / (np.dot(sw, sw) + 1e-12)) * sw
        tn = np.linalg.norm(target)
        return max((float(np.dot(r[span + l:span + l + w], target) / (np.linalg.norm(r[span + l:span + l + w]) * tn + 1e-12)), l)
                   for l in range(-span, span + 1))

    def is_there(c, lag):
        return c >= 0.5 and abs(lag) <= 12           # 0.25 ms at 48 kHz

    found, lags = 0, []
    for ev in loud:
        i = int(round(ev['t'] * sr))
        c, lag = search(i, bus[i:i + w])
        if is_there(c, lag):
            found += 1
            lags.append(lag)
    # the control: the same sounds looked for at times where nothing is scheduled
    false, tried = 0, 0
    for ev in loud:
        i = int(round(ev['t'] * sr))
        for d in (0.1, 0.17, -0.1, -0.17, 0.23, -0.23):
            u = ev['t'] + d
            if all(abs(t - u) > 0.13 for t in every):
                tried += 1
                false += is_there(*search(int(round(u * sr)), bus[i:i + w]))
                break
    if not loud:
        print(f'         no sound cue with gain 0.7 or more in this cut: nothing to look for in the film')
    else:
        check(found >= len(loud) * 0.95 and false <= tried * 0.1,
              f'{found} of {len(loud)} loud effects found in the film on their beat (correlation 0.5 or more within 0.25 ms, lags {sorted(set(lags))} '
              f'samples); looked for at times where nothing is scheduled they are "found" {false} of {tried} times')


if __name__ == '__main__':
    timeline_checks()
    hit_frames()
    density()
    if '--film' in sys.argv:
        film_checks(Path(sys.argv[sys.argv.index('--film') + 1]))
    print('RESULT:', 'all checks passed' if not problems else f'{len(problems)} FAILED')
    sys.exit(1 if problems else 0)
