"""Compare an exported AAC track with the exact full-length PCM mix used to encode it.
No audio is written. Reports transport and waveform checks, not lip sync or listening.
"""
import argparse
import json
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
import subprocess

try:
    import numpy as np
except ImportError:
    np = None


def probe(path, fields, *flags):
    if not path.is_file():
        raise ValueError('Expected a local file')
    raw = subprocess.check_output(['ffprobe', '-v', 'error', *flags, '-show_entries', fields,
                                   '-of', 'json', str(path.resolve())], timeout=120)
    return json.loads(raw)


def streams(path):
    return probe(path, 'stream=codec_type,codec_name,sample_rate,channels,time_base,start_pts,duration_ts'
                 ':stream_disposition=attached_pic')['streams']


def packet_check(packets):
    if not packets:
        raise ValueError('Empty audio stream')
    gaps = [i for i, (a, b) in enumerate(zip(packets, packets[1:]), 1)
            if a['pts'] + a['duration'] != b['pts']]
    if any(p['duration'] <= 0 for p in packets):
        raise ValueError('Nonpositive packet duration')
    return dict(packets=len(packets), pts_breaks=len(gaps), first_breaks=gaps[:10],
                skip_samples=sum(d.get('skip_samples', 0) for d in packets[0].get('side_data_list', [])),
                discard_padding=sum(d.get('discard_padding', 0) for d in packets[-1].get('side_data_list', [])))


@contextmanager
def decoder(path):
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(path.resolve()), '-map', '0:a:0',
           '-vn', '-c:a', 'pcm_f32le', '-f', 'f32le', '-']
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as process:
        try:
            yield process.stdout
            if process.wait(timeout=30):
                raise ValueError('Audio decode failed')
        finally:
            if process.poll() is None:
                process.kill()


def measure(x, y, rate):
    """Zero-lag similarity and peak of linear cross-correlation. Positive lag means late export."""
    x = x - x.mean()
    y = y - y.mean()
    norm = np.sqrt(np.sum(x*x) * np.sum(y*y))
    if not norm:
        raise ValueError('Constant active window cannot measure alignment')
    n = 1 << (2*len(x)-1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(y, n)*np.conj(np.fft.rfft(x, n)), n)
    span = min(rate//10, len(x)//2)
    lags = np.arange(-span, span+1)
    lag = int(lags[np.argmax(corr[lags])])
    return float(corr[0]/norm), lag


def check(mix, movie, min_corr, max_lag=0, silence_db=-65):
    if np is None:
        raise ValueError('NumPy is required for waveform comparison')
    if not 0 < min_corr <= 1 or max_lag < 0 or not -150 <= silence_db < 0:
        raise ValueError('Invalid comparison limits')
    refs = streams(mix)
    tracks = streams(movie)
    audio = [s for s in tracks if s['codec_type'] == 'audio']
    video = [s for s in tracks if s['codec_type'] == 'video' and not s['disposition']['attached_pic']]
    if (len(refs) != 1 or not refs[0]['codec_name'].startswith('pcm_') or
            len(video) != 1 or len(audio) != 1 or audio[0]['codec_name'] != 'aac'):
        raise ValueError('Expected one PCM reference and a single-video single-AAC export')
    ref, a, v = refs[0], audio[0], video[0]
    rate, channels = int(a['sample_rate']), a['channels']
    if rate != int(ref['sample_rate']) or channels != ref['channels'] or channels not in (1, 2):
        raise ValueError('Use matching sample rates and matching mono or stereo tracks')
    if max_lag >= rate//10:
        raise ValueError('Lag tolerance must be less than the search radius of 100 ms')
    packets = probe(movie, 'packet=pts,duration:packet_side_data=skip_samples,discard_padding',
                    '-select_streams', 'a:0')['packets']
    report = packet_check(packets)
    def samples(stream, field):
        return Fraction(stream['time_base'])*stream[field]*rate
    offset = samples(a, 'start_pts') - samples(v, 'start_pts')
    length = samples(a, 'duration_ts') - samples(ref, 'duration_ts')
    picture = samples(v, 'duration_ts') - samples(ref, 'duration_ts')
    errors = []
    if report['pts_breaks']:
        errors.append('packet_pts')
    if abs(offset) > max_lag:
        errors.append('av_start')
    if length:
        errors.append('track_duration')
    if abs(picture) > 1:  # allow rounding to the nearest PCM sample
        errors.append('picture_duration')
    floor = 10**(silence_db/20)
    size = rate//2
    counts = [0, 0]
    quiet = active = bad = peak = 0
    worst = 1.0
    examples = []
    with decoder(mix) as src, decoder(movie) as dst:
        while True:
            blocks = [np.frombuffer(f.read(size*channels*4), '<f4').reshape(-1, channels).astype(float)
                      for f in (src, dst)]
            if not any(len(block) for block in blocks):
                break
            start = counts[0]
            for i, block in enumerate(blocks):
                counts[i] += len(block)
                if not np.all(np.isfinite(block)):
                    raise ValueError('Non-finite sample')
            n = min(map(len, blocks))
            if not n:
                continue
            for channel in range(channels):
                x, y = (b[:n, channel] for b in blocks)
                sx, sy = (np.sqrt(np.mean(b*b)) < floor for b in (x, y))
                if sx and sy:
                    quiet += 1
                    continue
                item = dict(sample=start, channel=channel)
                if sx or sy:
                    item['issue'] = 'unexpected_audio' if sx else 'missing_audio'
                else:
                    score, lag = measure(x, y, rate)
                    active += 1
                    worst = min(worst, score)
                    peak = max(peak, abs(lag))
                    if score >= min_corr and abs(lag) <= max_lag:
                        continue
                    item.update(issue='waveform', correlation=round(score, 6), lag_samples=lag)
                bad += 1
                if len(examples) < 10:
                    examples.append(item)
    # Some decoders emit the last AAC block in full. Only tolerate its exact declared padding.
    surplus = counts[1] - counts[0]
    padding = surplus if not length and 0 < surplus == report['discard_padding'] else 0
    if surplus != padding or counts[0] != samples(ref, 'duration_ts'):
        errors.append('decoded_length')
    if not active:
        errors.append('no_measurable_audio')
    if bad:
        errors.append('channel_windows')
    report.update(passed=not errors, errors=errors, rate=rate, channels=channels, reference_samples=counts[0],
                  decoded_samples=counts[1], trailing_padding_observed=padding,
                  av_start_delta_samples=float(offset), duration_delta_samples=float(length),
                  video_duration_delta_samples=float(picture),
                  window_samples=size, active_channel_windows=active, quiet_channel_windows=quiet,
                  min_zero_lag_correlation=round(worst, 6) if active else None,
                  peak_abs_lag_samples=peak if active else None, failed_windows=bad, first_failures=examples,
                  limits=dict(min_correlation=min_corr, max_lag_samples=max_lag, silence_dbfs=silence_db))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mix', type=Path)
    parser.add_argument('movie', type=Path)
    parser.add_argument('--min-correlation', type=float, required=True, help='Project-specific zero-lag floor (0,1]')
    parser.add_argument('--max-lag-samples', type=int, default=0)
    parser.add_argument('--silence-dbfs', type=float, default=-65)
    args = parser.parse_args()
    try:
        report = check(args.mix, args.movie, args.min_correlation, args.max_lag_samples, args.silence_dbfs)
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({'passed': False, 'error': str(exc)}))
        return 2
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
