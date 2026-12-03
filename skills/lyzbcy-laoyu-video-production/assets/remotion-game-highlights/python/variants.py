"""Render the alternative-song cuts for the author's listening (same edit, re-timed to each song's beats).

Usage: python variants.py B C       -> 交付/选曲<B>-<歌名>.mp4 for each key after the default song
Renders sequentially (one browser at a time on a low-memory machine). The default song (A) is built by build.py.
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import accept  # noqa
from consts import DELIVER, TPL  # noqa
from timeline import DEFAULT, _SONGS  # noqa

NAMES = {k: f"选曲{k}-{v['title']}.mp4" for k, v in _SONGS.items() if k != DEFAULT}
OUT = TPL / 'out'


def run(cmd, env=None):
    subprocess.run(list(map(str, cmd)), check=True, env=env)


def main(keys):
    os.environ['PYTHONUNBUFFERED'] = '1'   # the run log should show progress while the render is on
    failed = []
    for key in keys:
        if key not in NAMES:
            raise SystemExit(f'unknown song {key}; choose from {list(NAMES)}')
        env = dict(os.environ, JCS_SONG=key)
        run([sys.executable, TPL / 'prep.py', 'timeline'], env)
        # pieces are named after the song, so an interrupted song resumes and the other song's pieces stay
        run(['node', TPL / 'render.cjs', '--chunks', '--out', OUT / f'画面_{key}.mp4'], env)
        run([sys.executable, TPL / 'mix.py'], env)
        picture, audio = OUT / f'画面_{key}.mp4', OUT / '混音.wav'
        run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', picture, '-i', audio, '-map', '0:v:0', '-map', '1:a:0',
             '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', '-shortest', DELIVER / NAMES[key]])
        print('built', DELIVER / NAMES[key], flush=True)
        ok, _report = accept(DELIVER / NAMES[key], OUT / f'验收_{key}.json', song=dict(_SONGS[key], key=key))
        if not ok:
            failed.append(key)
    # leave the generated files on the default song again
    run([sys.executable, TPL / 'prep.py', 'timeline'])
    if failed:
        raise SystemExit(f'acceptance failed for {failed}')


if __name__ == '__main__':
    main(sys.argv[1:] or list(NAMES))
