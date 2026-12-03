"""Make every hit shot land its impact frame exactly on its beat frame, by measuring the clip that is really cut.

The recording drops frames under load, so "one frame earlier in, one frame later out" does not always hold: the
fps filter that rebuilds 60 fps may absorb or repeat a frame. This cuts a short test clip for a few start offsets
around the timeline's start, finds which frame of the clip carries the biggest change, and prints the start that
puts it on the beat frame (`pre`).

Usage: python hitcalib.py [shot-id ...]      (all hit shots when no id is given)
Then copy the printed hit values into timeline.py and run prep.py again; audit.py re-checks the final clips.
"""
import subprocess
import sys

import numpy as np

import timeline as T
from consts import *  # noqa: E402,F403

W, H = 292, 142


def test_clip(src, n):
    vf = (f'crop={CROP_W}:{CROP_H}:{CROP_X}:{CROP_Y},setpts=(PTS-STARTPTS),fps={FPS},'
          f'tpad=stop_mode=clone:stop_duration=1,trim=end_frame={n},scale={W}:{H}')
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{src:.5f}', '-i', str(SRC), '-an', '-vf', vf, '-frames:v', str(n),
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32)


def jump_frame(f, pre, span=4):
    """Frame (index in f) with the biggest change from its predecessor, inside +-span of `pre`."""
    lo, hi = max(1, pre - span), min(len(f) - 1, pre + span)
    d = {k: np.abs(f[k] - f[k - 1]).mean() for k in range(lo, hi + 1)}
    return max(d, key=d.get), d


def main():
    ids = sys.argv[1:]
    for s in T.SHOTS:
        if s['hit'] is None or (ids and s['id'] not in ids):
            continue
        pre, n = s['pre'], s['pre'] + 6
        f = test_clip(s['src'], n)
        j, d = jump_frame(f, pre)
        if j == pre:
            print(f"{s['id']:10s} ok      src {s['src']:.5f}  hit {s['hit']:.4f}  pre {pre}")
            continue
        found = None
        # The recording often holds each frame for two output frames, so the change lands on an even or an odd clip
        # frame: a start one frame off can skip over the beat. Then `pre` changes by one as well (hit follows from it).
        for dpre in (0, -1, 1):
            for delta in (0, 1, -1, 2, -2, 3, -3, 4, -4):      # start offsets to try, in frames
                src = s['src'] + delta / FPS
                f = test_clip(src, s['pre'] + dpre + 6)
                j, _ = jump_frame(f, s['pre'] + dpre, span=3)
                if j == s['pre'] + dpre:
                    found = (src, delta, s['pre'] + dpre)
                    break
            if found:
                break
        if found:
            src, delta, pre_new = found
            hit = src + pre_new / FPS
            print(f"{s['id']:10s} MOVE    src {s['src']:.5f} -> {src:.5f} ({delta:+d} fr)   hit -> {hit:.4f}   pre {pre} -> {pre_new}")
        else:
            print(f"{s['id']:10s} ???     no start puts the change on the beat (jump at {j}, pre {pre})")


if __name__ == '__main__':
    main()
