"""One command from the recording to the files the author reviews, and a check of the finished film.

Usage: python build.py [--skip-prep] [--skip-render]
    timeline.py -> prep.py (clips, stills, stickers, timeline JSON, SRT) -> sfx.py -> audit.py on the timeline and clips
    -> render.cjs (Remotion, in resumable pieces) -> mix.py -> mux -> audit.py on the film -> one frame per beat, tiled
    -> 交付/<TITLE>-1080p60-待审核.mp4, 交付/<TITLE>-中英字幕.srt, 交付/<TITLE>-逐拍静帧-N.jpg, out/验收.json
The last line is ACCEPTED when every check passed (exit 0). Nothing here publishes: the author reviews first.
A finished piece carries a hash of everything under src/; the build refuses to join pieces that were rendered from
other sources (the timeline or the components changed while the render was running).
"""
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import audit
import timeline as T
from consts import *
from frames import frames_at

OUT = HERE / 'out'
FILM = DELIVER / f'{TITLE}-1080p60-待审核.mp4'
REPORT = OUT / '验收.json'


def run(cmd):
    subprocess.run(list(map(str, cmd)), check=True)


def ff(*args):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *map(str, args)], check=True)


def font(size):
    try:
        return ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', size)
    except OSError:
        return ImageFont.load_default()


def stamp():
    """The hash of everything under src/ that render.cjs writes into each finished piece."""
    r = subprocess.run(['node', str(HERE / 'render.cjs'), '--stamp'], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def stage_checks():
    """Everything that can be wrong before the long render: the grid, assets, the impact frame of every hit clip."""
    audit.timeline_checks()
    audit.hit_frames()
    audit.density()
    print('RESULT:', 'all checks passed' if not audit.problems else f'{len(audit.problems)} FAILED: {audit.problems}')


def mux():
    tmp = OUT / 'master-ready.mp4'
    ff('-i', OUT / '画面.mp4', '-i', OUT / '混音.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k',
       '-t', T.DURATION / T.FPS, '-movflags', '+faststart', tmp)
    DELIVER.mkdir(parents=True, exist_ok=True)         # a new project has no 交付/ until the first film is put there
    tmp.replace(FILM)
    if T.CUES:
        shutil.copyfile(OUT / 'subtitles.srt', DELIVER / f'{TITLE}-中英字幕.srt')


def beat_sheets():
    """One frame of the finished film a fifth of a beat after every whole beat, tiled: the whole cut on a few pages."""
    beats = list(range(int(T.K0), int(T.END) + 1))
    w, h = 318, 179
    f = frames_at(FILM, [T.F(k + 0.2) for k in beats], w, h)
    label = font(15)
    cols, rows = 6, 8
    for old in DELIVER.glob(f'{TITLE}-逐拍静帧-*.jpg'):
        old.unlink()
    files = []
    for n in range(0, len(beats), cols * rows):
        sheet = Image.new('RGB', (cols * (w + 4), rows * (h + 22)), 'white')
        d = ImageDraw.Draw(sheet)
        for i, k in enumerate(beats[n:n + cols * rows]):
            x, y = (i % cols) * (w + 4), (i // cols) * (h + 22)
            sheet.paste(Image.fromarray(f[n + i]), (x, y + 20))
            d.text((x + 4, y + 2), f'beat {k}   {T.out(k):5.1f}s', fill='black', font=label)
        out = DELIVER / f'{TITLE}-逐拍静帧-{len(files) + 1}.jpg'
        sheet.save(out, quality=86)
        files.append(out)
    return files


def accept():
    """audit.py on the finished film; what it prints is the record kept in out/验收.json."""
    buffer = io.StringIO()
    audit.problems = []
    with contextlib.redirect_stdout(buffer):
        audit.film_checks(FILM)
    text = buffer.getvalue().rstrip()
    with FILM.open('rb') as h:
        digest = hashlib.file_digest(h, 'sha256').hexdigest()
    report = {'file': str(FILM), 'sha256': digest, 'failed': audit.problems, 'checks': text, 'published': False}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf-8')
    print(text)
    return report


def main():
    if '--skip-prep' not in sys.argv:
        run([sys.executable, HERE / 'prep.py'])
    run([sys.executable, HERE / 'sfx.py'])
    stage_checks()
    if audit.problems:
        print('CHECK FAILED')
        return 1
    before = stamp()
    if '--skip-render' not in sys.argv:
        run(['node', HERE / 'render.cjs', '--chunks', '300'])
    # only the pieces this timeline needs are looked at; render.cjs removes those of an earlier, longer cut
    wanted = [f'chunk_{i:05d}.mp4.done' for i in range(0, T.DURATION, 300)]
    missing = [n for n in wanted if not (OUT / n).exists()]
    stamps = {p.read_text().strip() for p in (OUT / n for n in wanted) if p.exists()}
    if missing or stamps != {before} or stamp() != before:
        why = (f'{len(missing)} of {len(wanted)} pieces are not rendered' if missing else
               f'the pieces were rendered from {sorted(stamps)} and the sources now hash to {before}')
        print(f'CHECK FAILED: {why}: nothing under src/ may change while the render runs, and stale or missing pieces are not joined '
              f'(run without --skip-render)')
        return 1
    run([sys.executable, HERE / 'mix.py'])
    mux()
    beat_sheets()
    report = accept()
    print('ACCEPTED' if not report['failed'] else 'CHECK FAILED')
    return 0 if not report['failed'] else 1


if __name__ == '__main__':
    sys.exit(main())
