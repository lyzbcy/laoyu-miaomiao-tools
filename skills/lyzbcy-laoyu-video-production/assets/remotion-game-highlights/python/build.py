"""One command from source footage to the review file in 交付/.

Usage: python build.py [--skip-prep] [--skip-render]
    prep.py (clips, stills, stickers, timeline + SRT)  ->  sfx.py  ->  render.cjs (Remotion, chunked)
    ->  mix.py  ->  mux  ->  checks (probe, loudness, full decode) printed and written to out/验收.json
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from consts import *  # noqa
import timeline as TL

SKIP = {a for a in sys.argv[1:] if a.startswith('--skip-')}
NAME = f'{TITLE}-1080p60-待审核.mp4'          # the default cut's review file
OUT = DELIVER / NAME
REPORT = TPL / 'out' / '验收.json'


def run(cmd, **kw):
    return subprocess.run(list(map(str, cmd)), check=True, **kw)


def ffprobe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels:format=duration,size',
                        '-of', 'json', str(path)], capture_output=True, text=True, encoding='utf8', check=True)
    return json.loads(r.stdout)


def loudness(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf8', errors='replace')
    tail = r.stderr[r.stderr.rfind('Summary:'):]
    return (float(re.search(r'I:\s+(-?[\d.]+) LUFS', tail).group(1)), float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', tail).group(1)))


def accept(path, report_path, song=None, **extra):
    """Spec, full decode and loudness of a finished file: returns (ok, report) and writes the report."""
    decode = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'null', '-'], capture_output=True, text=True, encoding='utf8', errors='replace')
    info = ffprobe(path)
    v = next(s for s in info['streams'] if s['codec_type'] == 'video')
    a = next(s for s in info['streams'] if s['codec_type'] == 'audio')
    lufs, peak = loudness(path)
    report = dict(
        file=str(path), bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        video=dict(codec=v['codec_name'], width=v['width'], height=v['height'], fps=v['r_frame_rate'], frames=int(v['nb_frames'])),
        audio=dict(codec=a['codec_name'], hz=a['sample_rate'], channels=a['channels']), duration=round(float(info['format']['duration']), 3),
        loudness_lufs=lufs, true_peak_dbfs=peak, decode_errors=decode.stderr.strip().splitlines()[:20],
        song=TL.SONG if song is None else song, editor=EDITOR, published=False, **extra,
    )
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
    ok = (v['width'], v['height'], v['r_frame_rate']) == (W, H, f'{FPS}/1') and not decode.stderr.strip() and 20 <= report['duration'] <= 30.01
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print('ACCEPTED' if ok else 'CHECK FAILED')
    return ok, report


def main():
    os.environ['PYTHONUNBUFFERED'] = '1'   # the run log should show progress while the render is on
    DELIVER.mkdir(parents=True, exist_ok=True)
    if '--skip-prep' not in SKIP:
        run([sys.executable, TPL / 'prep.py'])
    run([sys.executable, TPL / 'sfx.py'])
    picture, audio = TPL / 'out' / '画面.mp4', TPL / 'out' / '混音.wav'
    if '--skip-render' not in SKIP:
        for old in (TPL / 'out').glob(f"chunk_{TL.SONG['key']}_*"):
            old.unlink()                              # pieces belong to one timeline only; other songs' pieces stay
        run(['node', TPL / 'render.cjs', '--chunks'])
    run([sys.executable, TPL / 'mix.py'])

    run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', picture, '-i', audio, '-map', '0:v:0', '-map', '1:a:0',
         '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', '-shortest', OUT])
    # acceptance: full decode, loudness, geometry, plus soft subtitle file next to it
    ok, _report = accept(OUT, REPORT, subtitles=str(DELIVER / f'{TITLE}-中英字幕.srt'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
