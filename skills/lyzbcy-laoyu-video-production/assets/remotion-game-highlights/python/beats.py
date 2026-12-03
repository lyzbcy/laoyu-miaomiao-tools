"""Beat/tempo analysis for BGM candidates without librosa (numpy + scipy only).

Usage: python beats.py <audio> [bpm_min] [bpm_max]
Percussive onsets come from a median-filter HPSS, tempo from an averaged autocorrelation
tempogram, beats from a dynamic-programming tracker at that tempo.
Prints tempo candidates, a 2-second energy/percussion map and suggested 30-second windows.
Saves beats to <audio>.beats.json.
"""
import json, subprocess, sys
import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import stft, find_peaks

SR = 22050
HOP = 256
FPS = SR / HOP


def load(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype='<f4').astype(np.float64)


def onset_env(y):
    _, _, Z = stft(y, fs=SR, nperseg=2048, noverlap=2048 - HOP, boundary=None, padded=False)
    mag = np.abs(Z)
    perc = np.maximum(mag - median_filter(mag, size=(1, 17)), 0)
    lm = np.log1p(50 * perc)
    env = np.maximum(np.diff(lm, axis=1), 0).sum(axis=0)
    env = np.concatenate([[0], env])
    win = int(FPS)  # 1 s local mean
    env = np.maximum(env - median_filter(env, size=2 * win + 1), 0)
    return env


def tempo_candidates(env, lo=75, hi=170):
    n = len(env)
    win = int(4 * FPS)
    maxlag = int(60 / lo * FPS) + 1
    acs = []
    for s in range(0, n - win, int(FPS)):
        seg = env[s:s + win]
        seg = seg - seg.mean()
        e = np.sqrt(np.sum(seg ** 2)) or 1
        ac = np.correlate(seg, seg, mode='full')[win - 1:win - 1 + maxlag] / (e * e)
        acs.append(ac)
    ac = np.mean(acs, axis=0)
    lags = np.arange(len(ac)) / FPS
    bpm_axis = 60 / lags[1:]
    vals = ac[1:]
    mask = (bpm_axis >= lo) & (bpm_axis <= hi)
    idx = np.where(mask)[0]
    peaks, props = find_peaks(vals[idx])
    out = []
    for p in peaks:
        b = bpm_axis[idx[p]]
        # fold in double and half tempo evidence
        score = vals[idx[p]] + 0.5 * _val(b * 2, bpm_axis, vals) + 0.5 * _val(b / 2, bpm_axis, vals)
        out.append((float(b), float(score)))
    out.sort(key=lambda x: -x[1])
    return out[:6], (bpm_axis, vals)


def _val(b, bpm_axis, vals):
    i = int(np.argmin(np.abs(bpm_axis - b)))
    return vals[max(0, i - 1):i + 2].max()


def track_beats(env, bpm, tightness=100):
    period = 60 * FPS / bpm
    n = len(env)
    score = np.zeros(n)
    backlink = -np.ones(n, dtype=int)
    tx = np.arange(-int(round(2 * period)), -int(round(period / 2)) + 1)
    txw = -tightness * (np.log(-tx / period) ** 2)
    for i in range(n):
        cand = i + tx
        valid = cand >= 0
        if not valid.any():
            continue
        vals = score[cand[valid]] + txw[valid]
        k = int(np.argmax(vals))
        score[i] = vals[k] + env[i]
        backlink[i] = cand[valid][k]
    tail = score[-int(12 * period):]
    i = len(score) - len(tail) + int(np.argmax(tail))
    beats = [i]
    while backlink[i] >= 0:
        i = int(backlink[i])
        beats.append(i)
    return np.array(beats[::-1]) / FPS


def main():
    path = sys.argv[1]
    lo = float(sys.argv[2]) if len(sys.argv) > 2 else 80
    hi = float(sys.argv[3]) if len(sys.argv) > 3 else 170
    y = load(path)
    dur = len(y) / SR
    env = onset_env(y)
    env /= env.max() or 1
    cands, (bpm_axis, vals) = tempo_candidates(env, lo, hi)
    print(f'file: {path}  duration {dur:.1f}s')
    print('tempo candidates (bpm, score):', '  '.join(f'{b:.1f}({s:.2f})' for b, s in cands))
    bpm = cands[0][0]
    beats = track_beats(env, bpm)
    ibis = np.diff(beats)
    print(f'tracked @{bpm:.1f}: {len(beats)} beats, median IBI {np.median(ibis)*1000:.1f} ms -> {60/np.median(ibis):.2f} BPM, '
          f'IBI spread {np.std(ibis)*1000:.1f} ms')
    # maps per 2 s: RMS dB and percussive onset density
    cs = np.concatenate([[0], np.cumsum(y ** 2)])
    hop_t = 1 / FPS
    rows = []
    for s in range(0, int(dur), 2):
        a, b = s * SR, min((s + 2) * SR, len(y))
        db = 10 * np.log10((cs[b] - cs[a]) / (b - a) + 1e-12)
        seg = env[int(s / hop_t):int((s + 2) / hop_t)]
        strong = int((seg > 0.3).sum())
        rows.append((s, db, strong))
    print('time: RMSdB / strong onsets per 2s')
    for i in range(0, len(rows), 10):
        print('  ' + ' '.join(f'{s:3d}:{db:5.1f}/{st:2d}' for s, db, st in rows[i:i + 10]))
    # 30 s windows scored by onset strength + energy
    starts = range(0, int(dur) - 30, 2)
    e = np.array([env[int(s / hop_t):int((s + 30) / hop_t)].mean() for s in starts])
    r = np.array([rows[s // 2][1] for s in starts])
    z = (e - e.mean()) / (e.std() or 1) + (r - r.mean()) / (r.std() or 1)
    top = sorted(np.argsort(z)[::-1][:6])
    print('best 30s windows:', '  '.join(f'{starts[s]}s(z={z[s]:.2f})' for s in top))
    for s in top:
        b = beats[(beats >= starts[s]) & (beats < starts[s] + 30)]
        d = np.diff(b)
        print(f'  window {starts[s]:>3}s: {len(b)} beats, local bpm {60/np.median(d):.2f}, IBI spread {np.std(d)*1000:.1f} ms, '
              f'first beats {np.round(b[:4], 3).tolist()}')
    json.dump({'bpm': float(bpm), 'beats': [round(float(b), 4) for b in beats]}, open(path + '.beats.json', 'w'))


if __name__ == '__main__':
    main()
