"""Measure the song's drum grid: exact tempo and phase from the audio itself.

Reads the song file, prints per-beat onset strengths and writes beat times to review/song/grid.json. Put the printed
period and phase into consts.py, then look at them with python song_strip.py. Nothing here changes the song.
Usage: python song_grid.py <song.m4a> <start> <end> [bpm]      (source seconds of a steady stretch of the song; the longer,
       the better. bpm = the song's known tempo: give it for a song outside 80-150 BPM, or whenever the tool asks for it)

How it measures (measure() is also what audit.py runs on the finished film):
1. Onset strength every millisecond (spectral flux in 5.8 ms windows; stamps sit on sharp attacks to within a
   millisecond, checked on a click track), the tempo by autocorrelation, a coarse grid fitted to the strongest onsets.
2. Around every beat, the strongest onset; on the beats where it is strong, the line through the onsets gives period
   and phase (outliers dropped).
3. Last word: all beats folded onto one, the mean onset strength within +-60 ms of the grid, and the peak of that
   profile moves the phase. audit.py uses the same function to prove that the song's hits sit on the film's beat frames.
On a click track of a known tempo this is exact to about a millisecond. On a song the printed share of strong beats
and the sharpness of the folded profile say how much to trust the number; song_strip.py shows where the hits fall.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

SR, HOP, N_FFT = 22050, 22, 128                  # 5.8 ms windows, 0.998 ms apart
BANDS = [('full', 30, 10000), ('snare', 1500, 5500), ('hat', 7000, 11000), ('voc', 250, 2500)]
STRONG = 0.3                                     # onset strength (1 = the 99th percentile) that counts as a hit


def load(path):
    pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vn', '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(pcm, '<f4').astype(np.float64)


def flux_by_band(x):
    """Onset strength (the rise of the magnitude sum) per band, stamped at the centre of each window."""
    win = np.hanning(N_FFT)
    count = 1 + (len(x) - N_FFT) // HOP
    freqs = np.fft.rfftfreq(N_FFT, 1 / SR)
    mags = {name: np.empty(count) for name, _, _ in BANDS}
    for a in range(0, count, 20000):
        b = min(count, a + 20000)
        frames = x[(np.arange(a, b)[:, None] * HOP) + np.arange(N_FFT)[None, :]] * win
        spec = np.abs(np.fft.rfft(frames, axis=1))
        for name, lo, hi in BANDS:
            mags[name][a:b] = spec[:, (freqs >= lo) & (freqs < hi)].sum(axis=1)
    t = np.arange(count) * HOP / SR + N_FFT / SR / 2     # the hop is 0.998 ms, not exactly a millisecond
    return t, {name: np.maximum(np.diff(m, prepend=m[0]), 0) for name, m in mags.items()}


def norm(v):
    return v / (np.percentile(v, 99) + 1e-9)


def coarse_grid(t, strength, start, end, period0):
    """Period and phase of the grid that sits on the strongest onsets inside [start, end]."""
    sel = (t >= start - 0.1) & (t <= end + 0.1)
    ts, ss = t[sel], strength[sel]
    best = None
    for period in np.arange(period0 * 0.995, period0 * 1.005, 0.00002):
        for phase in np.arange(0, period, 0.001):
            k0 = int(np.ceil((start - phase) / period))
            k1 = int(np.floor((end - phase) / period))
            idx = np.clip(np.searchsorted(ts, phase + np.arange(k0, k1 + 1) * period), 0, len(ts) - 1)
            score = ss[idx].sum()
            if best is None or score > best[0]:
                best = (score, period, phase)
    return best[1], best[2]


def strongest(t, flux, tb, window):
    """Within +-window ms of tb: the offset in ms of the strongest onset, and its strength."""
    i0, i1 = np.searchsorted(t, [tb - window / 1000, tb + window / 1000])
    if i1 - i0 < 3:
        return np.nan, 0.0
    j = i0 + int(np.argmax(flux[i0:i1]))
    return float(round((t[j] - tb) * 1000)), float(flux[j])


def hit_offset(t, flux, beat_times, around=0.06):
    """Where onsets sit relative to these beat times: every beat folded onto one, the peak of the mean onset strength
    within +-around seconds. Returns (offset in seconds, sharpness = peak over mean of the profile)."""
    offs = np.arange(-around, around + 0.0005, 0.001)
    idx = np.clip(np.searchsorted(t, np.asarray(beat_times)[:, None] + offs[None, :]), 0, len(flux) - 1)
    prof = flux[idx].mean(axis=0)
    j = int(np.argmax(prof))
    shift = 0.0
    if 0 < j < len(prof) - 1:                             # parabolic interpolation between the milliseconds
        a, b, c = prof[j - 1], prof[j], prof[j + 1]
        shift = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c != 0 else 0.0
    return float(offs[j] + shift * 0.001), float(prof.max() / prof.mean())


def tempo_guess(lags, ac, bpm=None):
    """The lag of the autocorrelation peak: a first beat period. Without `bpm` only lags from 80 to 150 BPM are looked
    at, the range in which neither the half nor the double of a beat also lies in the window. If the stretch has no
    clear pulse there, its strongest pulse is outside, or a pulse at twice the tempo is as strong, this stops and
    asks for the tempo. With `bpm` (the song's known tempo) only lags within 6% of it are looked at."""
    if bpm:
        lo, hi = 0.94 * 60 / bpm, 1.06 * 60 / bpm
    else:
        lo, hi = 0.40, 0.75
    sel = (lags > lo) & (lags < hi)
    if not sel.any():
        sys.exit(f'the stretch is too short to look for a beat of {lo:.3f}-{hi:.3f} s')
    i = int(np.argmax(np.where(sel, ac, -np.inf)))
    best, lag = float(ac[i]), float(lags[i])
    if best <= 0.03 * ac[0]:
        sys.exit(f'no clear pulse between {60 / hi:.0f} and {60 / lo:.0f} BPM in this stretch (the onsets hardly repeat): measure a stretch '
                 f'with drums' + ('' if bpm else ', or give the song\'s tempo as a fourth argument'))
    if bpm:
        return lag

    def near(want):
        s = (lags > want * 0.97) & (lags < want * 1.03)
        return float(ac[s].max()) if s.any() else 0.0

    broad = (lags > 0.20) & (lags < 1.5)                               # 40 to 300 BPM
    j = int(np.argmax(np.where(broad, ac, -np.inf)))
    if ac[j] > best / 0.6 and abs(lags[j] - lag) > 0.02:
        sys.exit(f'the strongest pulse in this stretch is {60 / lags[j]:.1f} BPM, outside 80-150 BPM, where a window alone cannot tell a '
                 f'beat from its half and its double: give the song\'s tempo as a fourth argument')
    if near(lag / 2) >= 0.75 * best:
        sys.exit(f'there is a pulse at {60 / lag:.1f} BPM and one just as strong at {120 / lag:.1f} BPM: give the song\'s tempo as a fourth argument')
    return lag


def measure(path, start, end, bpm=None):
    """Period and phase of the song's onsets between two source times, and how solid they are. `bpm` (the song's known
    tempo) narrows the search to it; without it the tempo must lie in 80-150 BPM or the tool stops and says so."""
    t, b = flux_by_band(load(path))
    for name in b:
        b[name] = norm(b[name])
    full = b['full']
    sel = (t >= start) & (t <= end)
    seg = full[sel] - full[sel].mean()
    ac = np.correlate(seg, seg, 'full')[len(seg) - 1:]
    lags = np.arange(len(ac)) * HOP / SR
    peak = tempo_guess(lags, ac, bpm)                     # tempo by autocorrelation of the onset curve
    coarse_p, coarse_f = coarse_grid(t, full, start, end, peak)
    period, phase = coarse_p, coarse_f
    ks = np.arange(int(np.ceil((start - phase) / period)), int(np.floor((end - phase) / period)) + 1)
    offsets = strengths = strong = None
    clusters = []
    for window in (80, 30):                                # the second pass looks only near where the first put the grid
        found = [strongest(t, full, phase + k * period, window) for k in ks]
        offsets = np.array([f[0] for f in found])
        strengths = np.array([f[1] for f in found])
        strong = (strengths >= STRONG) & ~np.isnan(offsets)
        if strong.sum() < 8:
            sys.exit(f'only {int(strong.sum())} of {len(ks)} beats between {start:g} and {end:g} s have a clear onset: measure a stretch with drums')
        if window == 80:
            # what sits near the coarse grid: onsets cluster at as many offsets as the song has layers (hats, kick, bass)
            edges = np.arange(-window, window + 0.5, 2.0)
            hist, _ = np.histogram(offsets[strong], bins=edges, weights=strengths[strong])
            smooth = np.convolve(hist, np.ones(3) / 3, mode='same')
            for j in np.argsort(-smooth):
                c = (edges[j] + edges[j + 1]) / 2
                if smooth[j] < 0.12 * smooth.max() or len(clusters) == 3:
                    break
                if all(abs(c - k) >= 10 for k, _ in clusters):
                    clusters.append((float(c), float(smooth[j] / smooth.max())))
        times = phase + ks[strong] * period + offsets[strong] / 1000
        phase = (phase + float(np.median(offsets[strong])) / 1000) % period
        slope, intercept = np.polyfit(ks[strong], times, 1)
        near = np.abs(times - (intercept + slope * ks[strong])) < 0.008     # onsets far from the line are not on the beat
        if near.sum() >= 8:
            slope, intercept = np.polyfit(ks[strong][near], times[near], 1)
        period, phase = float(slope), float(intercept % slope)
    folded, sharp = hit_offset(t, full, phase + ks * period)
    phase = (phase + folded) % period
    return dict(period=period, phase=phase, n_strong=int(strong.sum()), total=int(len(ks)),
                tight=float(np.percentile(np.abs(offsets[strong] - folded), 90)), sharp=sharp, coarse=(coarse_p, coarse_f),
                tempo0=60 / peak, clusters=clusters, t=t, bands=b, ks=ks, offsets=offsets, strengths=strengths, strong=strong)


def main():
    song, start, end = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
    bpm = float(sys.argv[4]) if len(sys.argv) > 4 else None
    m = measure(song, start, end, bpm)
    period, phase, ks, b = m['period'], m['phase'], m['ks'], m['bands']
    print(f'tempo {60 / period:.4f} BPM  period {period:.6f}s  phase {phase:.4f}s   (beat k is at phase + k * period, so beat 0 at {phase:.4f}s)')
    print(f'        {m["n_strong"]} of {m["total"]} beats between {start:g} and {end:g} s have a clear onset ({m["n_strong"] / m["total"]:.0%}); their onsets '
          f'stay within {m["tight"]:.1f} ms (90%) of the grid, and the folded onset profile peaks {m["sharp"]:.1f} times above its mean. '
          f'A half or more, a few milliseconds and a sharp peak: solid; otherwise look at song_strip.py.')
    print(f'        coarse grid {m["coarse"][0]:.5f}s / {m["coarse"][1]:.4f}s from an autocorrelation tempo of {m["tempo0"]:.1f} BPM')
    if len(m['clusters']) > 1:
        c0 = m['clusters'][0][0]
        others = ', '.join(f'phase {(phase + (c - c0) / 1000) % period:.4f}s for the cluster {c - c0:+.0f} ms from it ({share:.0%} of its weight)'
                           for c, share in m['clusters'][1:])
        print(f'        the grid sits on the strongest cluster of onsets; other clusters near it: {others}.')
    print(' beat    time    full snare   hat   voc  onset   (* = strong, on the grid)')
    t, offsets, strengths, strong = m['t'], m['offsets'], m['strengths'], m['strong']
    for i, k in enumerate(ks):
        j = int(np.clip(np.searchsorted(t, phase + k * period), 0, len(t) - 1))
        w = slice(max(0, j - 3), j + 4)
        row = [float(b[name][w].max()) for name, _, _ in BANDS]
        print(f"{k:5d} {phase + k * period:8.3f}  {row[0]:.2f}  {row[1]:.2f}  {row[2]:.2f}  {row[3]:.2f}  {offsets[i]:+4.0f} ms{' *' if strong[i] else ''}")
    out = Path(__file__).resolve().parent / 'review' / 'song' / 'grid.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(period=period, phase=phase, bpm=60 / period, strongBeats=m['n_strong'], beats=m['total'], sharpness=round(m['sharp'], 2),
                                   onsets=[dict(k=int(k), t=round(float(phase + k * period + o / 1000), 4), strength=round(float(s), 3))
                                           for k, o, s in zip(ks[strong], offsets[strong], strengths[strong])]), indent=0), 'utf8')


if __name__ == '__main__':
    main()
