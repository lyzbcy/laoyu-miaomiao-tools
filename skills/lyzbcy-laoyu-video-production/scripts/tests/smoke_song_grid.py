"""Build a project from the song-grid template out of synthetic footage with build.py, twice.

Usage: python smoke_song_grid.py <template folder> <work folder> <render.local.json>
<template folder> is assets/remotion-song-grid, from a checkout or unzipped from a download package; <work folder>
is created (it holds everything generated, about 60 MB). What is made in <work>/项目:

    素材/smoke.MP4        2556x1180, 60 fps, 12 s, SDR: a new background colour every half second (between the impacts), a
                         block that moves, and a white frame exactly where the example has its impacts (2.0, 6.0, 6.5, 7.0,
                         7.5 s), followed by one frame halfway back: the step into the impact is the largest change around it
    工程/_bgm/src/        a 112 BPM click track (clicks from 0.25 s, over a quiet sustained tone), 20 s
    工程/冒烟/            the template, with consts.py filled in; stickers/ holds four blank stickers

Then the documented steps run: song_grid.py (its period and phase go into consts.py; once more with the tempo given),
song_strip.py, lyric_fit.py (a timing file of the example's two lyric lines must come back beat for beat), lyric_vote.py
(it must stop without a speech model and download nothing), lyric_strip.py, prep.py, sfx.py, hitcalib.py, grid_still.py,
hitstrip.py, beatsheet.py, build.py, and filmmatch.py on the film it made. In the film, the caption's bar must be in the
bottom band at a sung beat, and at beats without a line the band must be plain footage. With the caption taken out of
the timeline, audit.py must say so and still run its other checks. The first build must end with ACCEPTED, the second
must end with ACCEPTED without rendering a piece again, and a piece of an earlier, longer cut lying in out/ must not
fail the check of the current pieces. After a source file changes, build.py --skip-render must refuse the stale pieces
(CHECK FAILED), beatsheet.py must render its stills again, and the next full build must render every piece again and
end with ACCEPTED, with render.cjs having removed the leftover piece. Logs are kept next to 项目: build-*.log,
steps.log, filmmatch.log.
Exit 0 only when all of that holds. Needs ffmpeg, ffprobe, Node and the Remotion runtime named in render.local.json.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

template, work, local = (Path(a).resolve() for a in sys.argv[1:4])
project = work / '项目'
build = project / '工程' / '冒烟'
SRC_NAME, SONG, TITLE = 'smoke.MP4', 'clicks.m4a', '冒烟片'
FPS, SECS, PERIOD, PHASE = 60, 12, 60 / 112, 0.25
notes = []


def say(text):
    print(text, flush=True)
    notes.append(text)


def run(cmd, cwd, log=None):
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    r = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if log is not None:
        with log.open('a', encoding='utf-8') as f:                # every step keeps its place in the log
            f.write(f'$ {" ".join(map(str, cmd))}\n{r.stdout}{r.stderr}\n')
    return r


def make_recording(path):
    """Frames are drawn small and scaled up with hard edges, so the file is quick to make and to cut."""
    w, h = 2556 // 4, 1180 // 4
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', str(FPS), '-i', '-',
                          '-vf', 'scale=2556:1180:flags=neighbor', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '18', '-pix_fmt', 'yuv420p',
                          str(path)], stdin=subprocess.PIPE)
    rng = np.random.default_rng(7)
    flashes = {round(t * FPS) for t in (2.0, 6.0, 6.5, 7.0, 7.5)}
    colour = np.zeros(3, np.uint8)
    for n in range(FPS * SECS):
        if n % 30 == 15:
            colour = rng.integers(40, 220, 3).astype(np.uint8)      # a new background every half second, never on an impact
        frame = np.empty((h, w, 3), np.uint8)
        frame[:] = colour
        x = (n * 2) % (w - 80)
        y = h // 2 + int(40 * np.sin(n / 20))
        frame[y:y + 60, x:x + 80] = 255 - frame[y:y + 60, x:x + 80]
        if n in flashes:
            frame = np.full((h, w, 3), 255, np.uint8)               # the impact: a white frame
        elif n - 1 in flashes:
            frame = ((frame.astype(np.uint16) + 255) // 2).astype(np.uint8)   # then halfway back, so no step after it is as large
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    assert p.wait() == 0, 'ffmpeg could not encode the recording'


def make_song(path):
    """A click on every beat (what the grid is measured from) over a quiet sustained tone. Like a song, the loudness
    then comes mostly from the sustained part: peaks alone would be cut down by the limiter and the film would end
    short of the target loudness."""
    sr, secs = 44100, 20
    x = 0.2 * np.sin(2 * np.pi * 220 * np.arange(sr * secs) / sr)
    n = int(0.04 * sr)
    click = 0.35 * np.sin(2 * np.pi * 1000 * np.arange(n) / sr) * np.exp(-np.arange(n) / sr * 90)
    for b in PHASE + np.arange(int((secs - PHASE) / PERIOD)) * PERIOD:
        i = int(round(b * sr))
        x[i:i + n] += click
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', str(sr), '-ac', '2', '-i', '-', '-c:a', 'aac', '-b:a', '192k', str(path)],
                   input=(np.stack([x, x], 1) * 0.6 * 32767).astype('<i2').tobytes(), check=True)


def make_stickers(folder):
    from PIL import Image, ImageDraw
    for i, name in enumerate(('peek', 'smug', 'cheer', 'wave')):
        im = Image.new('RGBA', (300, 300), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if i % 2:
            d.ellipse([20, 20, 280, 280], fill=(200 + i * 10, 120, 80, 255))          # a cut-out with transparent corners
        else:
            d.rounded_rectangle([10, 10, 290, 290], radius=40, fill=(80, 140, 220, 255))   # an opaque square
        im.save(folder / f'{name}.png')


def build_project():
    for d in (project / '素材', project / '工程' / '_bgm' / 'src', build / 'src', build / 'stickers'):
        d.mkdir(parents=True, exist_ok=True)
    for f in (template / 'python').glob('*.py'):
        shutil.copy2(f, build / f.name)
    for f in (template / 'src').glob('*'):
        shutil.copy2(f, build / 'src' / f.name)
    shutil.copy2(template / 'render.cjs', build / 'render.cjs')
    shutil.copy2(local, build / 'render.local.json')
    make_recording(project / '素材' / SRC_NAME)
    make_song(project / '工程' / '_bgm' / 'src' / SONG)
    make_stickers(build / 'stickers')
    say(f'project made from {template}')


def fill_consts(period, phase):
    """The placeholders get the smoke project's values; the grid gets what song_grid.py measured on the click track."""
    p = build / 'consts.py'
    s = p.read_text('utf-8')
    for pattern, value in ((r"^TITLE = .*$", f"TITLE = '{TITLE}'"), (r"^SRC_NAME = .*$", f"SRC_NAME = '{SRC_NAME}'"),
                           (r"^EDITOR = .*$", "EDITOR = 'editor-model'"), (r"^CHANNEL = .*$", "CHANNEL = 'channel-name'"),
                           (r"^COLLECTION = .*$", "COLLECTION = 'smoke-collection'"), (r"^SONG_FILE = .*$", f"SONG_FILE = '{SONG}'"),
                           (r"^BEAT_PERIOD = [-\d.]+", f"BEAT_PERIOD = {period!r}"), (r"^BEAT_PHASE = [-\d.]+", f"BEAT_PHASE = {phase!r}")):
        assert isinstance(period, float) and isinstance(phase, float)   # numbers, not the quoted text of the match
        s, n = re.subn(pattern, value, s, flags=re.M)
        assert n == 1, f'consts.py: expected exactly one line matching {pattern}'
    start = s.index('TONEMAP = (')
    end = s.index("format=yuv420p')", start) + len("format=yuv420p')")
    s = s[:start] + 'TONEMAP = None' + s[end:]                 # SDR footage: nothing is converted
    p.write_text(s, 'utf-8')


def steps():
    log = work / 'steps.log'
    song = project / '工程' / '_bgm' / 'src' / SONG
    r = run([sys.executable, 'song_grid.py', song, '0.5', '19.5'], build, log)     # every beat of the track: the more, the finer the period
    m = re.search(r'tempo ([\d.]+) BPM\s+period ([\d.]+)s\s+phase ([\d.]+)s', r.stdout)
    assert r.returncode == 0 and m, 'song_grid.py: ' + r.stdout[-300:] + r.stderr[-300:]
    tempo, period, phase = float(m.group(1)), float(m.group(2)), float(m.group(3))
    say(f'song_grid.py: {tempo:.3f} BPM (clicks are at 112), period {period}s, phase {phase}s')
    assert abs(tempo - 112) < 0.05, 'the grid does not match the click track'
    assert abs(period * 112 / 60 - 1) < 0.0005, 'the period is off by more than 0.05%'   # 112 BPM = 60/112 s a beat
    assert abs(phase - PHASE) < 0.003 or abs(phase - PHASE + 60 / 112) < 0.003, 'the phase is not where the clicks are'
    r = run([sys.executable, 'song_grid.py', song, '0.5', '19.5', '112'], build, log)   # the tempo given: the same answer
    again = re.search(r'tempo ([\d.]+) BPM\s+period ([\d.]+)s\s+phase ([\d.]+)s', r.stdout)
    assert r.returncode == 0 and again and again.groups() == m.groups(), \
        'song_grid.py with the tempo given: ' + r.stdout[-300:] + r.stderr[-300:]
    fill_consts(period, phase)
    r = run([sys.executable, 'consts.py'], build, log)          # the layout check alone: consts.py stops with a message otherwise
    assert r.returncode == 0 and not r.stdout.strip(), 'consts.py layout check: ' + r.stdout + r.stderr
    r = run([sys.executable, 'timeline.py'], build, log)        # the example timeline of the template, as it is
    assert r.returncode == 0 and 'shots' in r.stdout, 'timeline.py: ' + r.stdout[-300:] + r.stderr[-600:]
    say(f'timeline.py: {r.stdout.strip().splitlines()[-1]}')
    lyric = json.loads((build / 'src' / 'timeline.generated.json').read_text('utf-8'))['lyrics']
    folder = build / 'review' / 'lyrics'
    folder.mkdir(parents=True, exist_ok=True)
    timed = folder / 'timed.json'                      # the example's lines as a timing file: every unit exactly on its beat
    timed.write_text(json.dumps(dict(clock=1.0, lines=[dict(text=l['text'], en=l['other'], start=[round((phase + k * period - 1.0) * 1000, 3) for k in l['beats']])
                                                     for l in lyric]), ensure_ascii=False), 'utf-8')
    r = run([sys.executable, 'lyric_fit.py', timed], build, log)
    calls = [f"lyric('{l['text']}', [{', '.join(f'{b:g}' for b in l['beats'])}], '{l['other']}')" for l in lyric]
    assert r.returncode == 0 and all(c in r.stdout for c in calls), 'lyric_fit.py:\n' + r.stdout[-600:] + r.stderr[-600:]
    r = run([sys.executable, 'lyric_vote.py', timed, '--model', work / 'no-model'], build, log)
    assert r.returncode != 0 and 'Nothing is downloaded' in r.stdout + r.stderr, 'lyric_vote.py must stop without a model, downloading nothing'
    r = run([sys.executable, 'lyric_strip.py', '6', '9', '6:第'], build, log)
    assert r.returncode == 0 and (folder / 'strip_6_9.png').is_file(), 'lyric_strip.py: ' + r.stdout[-300:] + r.stderr[-600:]
    say(f'lyric_fit.py: {len(lyric)} lines come back beat for beat; lyric_vote.py stops without a model; lyric_strip.py wrote its picture')
    r = run([sys.executable, 'sfx.py'], build, log)               # build.py does this too; here first, so that src/ is complete
    assert r.returncode == 0 and (build / 'src' / 'sfx.generated.json').is_file(), 'sfx.py: ' + r.stdout[-300:] + r.stderr[-600:]
    say(f'sfx.py: {len(list((build / "media" / "sfx").glob("*.wav")))} sounds')
    r = run([sys.executable, 'song_strip.py', '0', '16'], build, log)
    strips = sorted((build / 'review' / 'song').glob('strip_*.png'))
    assert r.returncode == 0 and len(strips) == 1, 'song_strip.py: ' + r.stdout[-300:] + r.stderr[-600:]
    say(f'song_strip.py: {strips[0].relative_to(build)}')
    r = run([sys.executable, 'prep.py'], build, log)
    assert r.returncode == 0 and re.search(r'^\d+ clips, \d+ stills, \d+ stickers', r.stdout, re.M), 'prep.py: ' + r.stdout[-400:] + r.stderr[-800:]
    say(f'prep.py: {r.stdout.strip().splitlines()[-1]}')
    r = run([sys.executable, 'hitcalib.py'], build, log)
    lines = [l for l in r.stdout.splitlines() if re.match(r'^\w+\s+(ok|MOVE|\?\?\?)', l)]
    assert r.returncode == 0 and lines and all(' ok ' in l for l in lines), 'hitcalib.py:\n' + r.stdout[-600:] + r.stderr[-600:]
    say(f'hitcalib.py: {len(lines)} hit shots ok')
    r = run([sys.executable, 'grid_still.py', '1.0', build / 'review' / 'grid.jpg'], build, log)
    r = run([sys.executable, 'hitstrip.py', build / 'review' / 'strip.jpg', '2.0'], build, log)
    assert (build / 'review' / 'grid.jpg').is_file() and (build / 'review' / 'strip.jpg').is_file(), 'grid_still.py / hitstrip.py wrote nothing'
    say('grid_still.py and hitstrip.py wrote their pictures')
    r = run([sys.executable, 'beatsheet.py'], build, log)
    assert r.returncode == 0 and (build / 'review' / 'beats' / 'sheet_00.jpg').is_file(), 'beatsheet.py: ' + r.stdout[-300:] + r.stderr[-600:]
    say('beatsheet.py: review/beats/sheet_00.jpg')


def build_run(n, *extra):
    log = work / f'build-{n}.log'
    r = run([sys.executable, 'build.py', *extra], build, log)
    text = log.read_text('utf-8')
    last = [l for l in r.stdout.splitlines() if l.strip()][-1]     # build.py's verdict: the last line it printed, not a renderer warning
    return r.returncode, last, len(re.findall(r'^piece \d+-\d+ in ', text, re.M)), text


def main():
    if work.exists():
        sys.exit(f'{work} exists: give a new folder')
    work.mkdir(parents=True)
    build_project()
    steps()
    code, last, pieces, text = build_run(1)
    say(f'build 1: exit {code}, last line "{last}", {pieces} pieces rendered')
    assert code == 0 and last == 'ACCEPTED' and pieces > 0, text[-1500:]
    report = json.loads((build / 'out' / '验收.json').read_text('utf-8'))
    film = project / '交付' / f'{TITLE}-1080p60-待审核.mp4'
    assert report['failed'] == [] and film.is_file() and list((project / '交付').glob(f'{TITLE}-逐拍静帧-*.jpg')), 'delivery incomplete'
    assert list((project / '交付').glob(f'{TITLE}-中英字幕.srt')), 'the subtitle file is missing'
    sheets = len(list((project / '交付').glob(f'{TITLE}-逐拍静帧-*.jpg')))
    say(f'build 1: {film.stat().st_size / 1e6:.1f} MB film, sha256 {report["sha256"][:16]}…, {sheets} beat sheet(s)')

    def band(beat):
        """Spread of the light across the caption's band of the frame at a beat (the footage there is one flat colour)."""
        r = run([sys.executable, '-c', 'import sys, timeline; print(timeline.out(float(sys.argv[1])))', f'{beat}'], build)
        assert r.returncode == 0 and re.fullmatch(r'[\d.]+', r.stdout.strip()), 'the film time of a beat: ' + r.stderr[-300:]
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', r.stdout.strip(), '-i', str(film), '-frames:v', '1', '-f', 'rawvideo',
                             '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout
        return float(np.frombuffer(raw, np.uint8).reshape(1080, 1920)[880:1036, 440:1480].std())
    # Inside the first line (beats 6-11.5); no line before 6 or after 16.5. The recording's moving block reaches the
    # band in the zoomed shots (beat 3 sits right in it), so the reference beats are ones that measure plain, and the
    # first assertion keeps them that.
    sung, silent = band(7.3), [band(b) for b in (1.0, 5.0, 18.0)]
    say(f'the caption in the film: spread across its band {sung:.1f} at beat 7.3 (a line being sung), ' + ', '.join(f'{v:.1f}' for v in silent) + ' without one')
    assert max(silent) < 2, 'the band is not plain footage where no line is sung: these beats no longer work as the reference'
    assert sung > 15, 'the caption\'s bar is not where the timeline says: the film does not show the caption as authored'

    # The caption is optional. Without it the audit must still run its other checks: the first cut of the caption had
    # moved three groups of them behind the "no lyric caption" return.
    tl = build / 'timeline.py'
    keep_tl = tl.read_bytes()
    bare = re.sub(r'(?m)^(lyric\(.+)$', r'#\g<1>', keep_tl.decode('utf-8'))
    assert bare.count('\n#lyric(') == 2, 'the example no longer has its two lyric() lines to take out'
    generated = build / 'src' / 'timeline.generated.json'
    caption = json.loads(generated.read_text('utf-8'))['lyrics']
    assert len(caption) == 2, 'the generated timeline of the example does not carry its two lines'
    tl.write_bytes(bare.encode('utf-8'))
    try:
        r = run([sys.executable, 'audit.py'], build, work / 'steps.log')
    finally:
        tl.write_bytes(keep_tl)
    assert r.returncode == 0 and '[lyrics] no lyric caption in this timeline' in r.stdout, \
        'audit.py without the caption:\n' + r.stdout[-900:] + r.stderr[-600:]
    assert all(h in r.stdout for h in ('[timeline] the song: one speed', '[timeline] the grid in consts.py',
                                      '[timeline] assets the timeline names')), \
        'audit.py without the caption left out a group of checks:\n' + r.stdout[-900:]
    r = run([sys.executable, 'timeline.py'], build, work / 'steps.log')      # the generated timeline gets its caption back
    assert r.returncode == 0 and json.loads(generated.read_text('utf-8'))['lyrics'] == caption, \
        'the caption did not come back into the generated timeline'
    say('audit.py without the caption: the song, the grid and the assets are still checked')
    code, last, pieces, text = build_run(2)
    say(f'build 2: exit {code}, last line "{last}", {pieces} pieces rendered again')
    assert code == 0 and last == 'ACCEPTED' and pieces == 0, text[-1500:]
    assert 'rendered from another timeline or sources' not in text
    r = run([sys.executable, 'beatsheet.py'], build, work / 'steps.log')
    assert r.returncode == 0 and 'again' not in r.stdout, 'beatsheet.py rendered its stills again although nothing changed: ' + r.stdout[-300:]
    say('beatsheet.py after the build: stills reused, nothing changed under src/')
    # a piece of an earlier, longer cut lies in out/: the check of the current pieces must not fail on it
    stale = build / 'out' / 'chunk_99900.mp4'
    shutil.copyfile(build / 'out' / 'chunk_00000.mp4', stale)
    stale.with_name('chunk_99900.mp4.done').write_text('0000000000000000', 'utf-8')
    code, last, pieces, text = build_run('2b', '--skip-render', '--skip-prep')
    say(f'build 2b (a piece of a longer earlier cut in out/, render skipped): exit {code}, last line "{last}", {pieces} pieces rendered')
    assert code == 0 and last == 'ACCEPTED' and pieces == 0, text[-1500:]
    r = run([sys.executable, 'filmmatch.py', build / 'out' / '画面.mp4', '0.25'], build, work / 'filmmatch.log')
    assert r.returncode == 0 and 'the film is what the current code renders' in r.stdout, 'filmmatch.py:\n' + r.stdout[-900:] + r.stderr[-600:]
    for line in r.stdout.splitlines():
        if line.startswith(('film against', 'control',)):
            say('filmmatch.py: ' + line.strip())
    part = build / 'src' / 'parts.jsx'
    keep = part.read_bytes()
    part.write_bytes(keep + b'\n// smoke: a changed source\n')
    try:
        code, last, pieces, text = build_run(3, '--skip-render', '--skip-prep')
        say(f'build 3 (a source changed, render skipped): exit {code}, last line "{last[:72]}"')
        assert code == 1 and last.startswith('CHECK FAILED') and 'rendered from' in text, text[-800:]
        r = run([sys.executable, 'beatsheet.py'], build, work / 'steps.log')
        assert r.returncode == 0 and 'rendering them again' in r.stdout, 'beatsheet.py kept the stills of the old sources: ' + r.stdout[-300:]
        say('beatsheet.py after the change: the stills are rendered again')
        code, last, pieces, text = build_run(4, '--skip-prep')
        say(f'build 4 (the changed source, rendered again): exit {code}, last line "{last}", {pieces} pieces rendered')
        assert code == 0 and last == 'ACCEPTED' and pieces > 0 and 'rendering it again' in text, text[-1500:]
        assert not stale.exists() and not stale.with_name('chunk_99900.mp4.done').exists(), 'render.cjs left the piece of the longer earlier cut in out/'
        say('render.cjs removed the piece of the longer earlier cut')
    finally:
        part.write_bytes(keep)
    say('RESULT: smoke passed')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except AssertionError as error:
        say(f'RESULT: SMOKE FAILED: {error}')
        sys.exit(1)
