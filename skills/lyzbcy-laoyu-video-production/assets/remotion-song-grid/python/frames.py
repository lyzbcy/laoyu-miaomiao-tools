"""Decode frames of the recording or of a cut clip as small RGB arrays, with one correct filter chain.

Usage (import):  frames(path, n, pre='', w=300, h=146, ss=None)
                 `pre` is a filter string applied before the scaling (e.g. crop + tone map for the recording).
                frames_at(path, indices, w, h)
                 the film's frames with these numbers (decoded in passes: ffmpeg's select expression gives up past
                 about 100 terms with "Cannot allocate memory").
"""
import subprocess
import numpy as np


def frames(path, n, pre='', w=300, h=146, ss=None):
    args = ['ffmpeg', '-v', 'error']
    if ss is not None:
        args += ['-ss', f'{ss:.5f}']
    args += ['-i', str(path), '-frames:v', str(n), '-vf', (pre + ',' if pre else '') + f'scale={w}:{h}',
             '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    raw = subprocess.run(args, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32)


def frames_at(path, indices, w, h):
    out = []
    for n in range(0, len(indices), 96):
        part = list(indices[n:n + 96])
        expr = '+'.join(f'eq(n\\,{i})' for i in part)
        r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-an', '-vf', f"select='{expr}',scale={w}:{h}", '-fps_mode', 'passthrough',
                            '-frames:v', str(len(part)), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
        if r.returncode:
            raise RuntimeError(f'ffmpeg could not decode frames {part[0]}..{part[-1]} of {path}: {r.stderr.decode("utf8", "replace")[-300:]}')
        f = np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w, 3)
        assert len(f) == len(part), (len(f), len(part))
        out.append(f)
    return np.concatenate(out) if out else np.zeros((0, h, w, 3), np.uint8)
