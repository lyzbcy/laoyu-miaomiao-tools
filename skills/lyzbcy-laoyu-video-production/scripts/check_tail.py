"""Read-only comparison for a same-length closing scene replacement."""
import argparse
import json
import subprocess
from pathlib import Path


def media(path):
    path = str(Path(path).resolve(strict=True))
    streams = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_streams', '-of', 'json', path
    ]))['streams']
    video, = [s for s in streams if s['codec_type'] == 'video']
    audio, = [s for s in streams if s['codec_type'] == 'audio']
    fields = ('width', 'height', 'pix_fmt', 'color_space', 'color_range',
              'color_transfer', 'color_primaries', 'sample_aspect_ratio', 'time_base')
    fmt = [video.get(key) for key in fields]
    fmt += [audio.get(key) for key in ('sample_rate', 'channels', 'channel_layout', 'time_base')]

    def hashes(track, options):
        result = subprocess.check_output([
            'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-copyts', '-i', path,
            '-map', '0:' + track + ':0', *options, '-f', 'framehash', '-hash', 'sha256', '-'
        ], text=True)
        rows = [tuple(c.strip() for c in line.split(',')[:6])
                for line in result.splitlines() if line and not line.startswith('#')]
        if not rows or any(len(r) != 6 for r in rows):
            raise ValueError('Empty or invalid framehash output')
        return rows

    frames = hashes('v', ['-fps_mode', 'passthrough', '-enc_time_base', video['time_base']])
    packets = hashes('a', ['-c:a', 'copy'])
    return fmt, frames, packets


def compare(before, after, *, start, prefix=None):
    """start is the first replacement frame. prefix is a count, excluding any bridge."""
    if prefix is None:
        prefix = start
    if type(prefix) is not int or type(start) is not int or not 0 < prefix <= start:
        raise ValueError('Expected 0 < prefix <= start')
    fmt, a, audio = media(before)
    other, b, new_audio = media(after)
    if fmt != other or len(a) != len(b) or start >= len(a):
        raise ValueError('Stream format, frame count or cut mismatch')
    if audio != new_audio:
        raise ValueError('Audio payload or packet timing changed')
    for i, (left, right) in enumerate(zip(a, b)):
        if left[2:4] != right[2:4]:
            raise ValueError(f'Picture timing changed at frame {i}')
        if i < prefix and left[4:] != right[4:]:
            raise ValueError(f'Picture changed at frame {i}')
    if all(x[5] == y[5] for x, y in zip(a[start:], b[start:])):
        raise ValueError('No changed pictures in the proposed tail')
    return dict(frames=len(a), decoded_prefix_frames=prefix, audio_packets=len(audio),
                bridge_for_review=[prefix, start] if start > prefix else None,
                tail_for_review=[start, len(a)], ranges='half-open')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    parser.add_argument('--start', type=int, required=True)
    parser.add_argument('--prefix', type=int)
    print(json.dumps(compare(**vars(parser.parse_args()))))
