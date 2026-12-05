"""Cut what the timeline asks for into media/ (Remotion's public folder): clips, stills, stickers, sounds.

Usage: python prep.py [--force]
Every file is signed by what it was made from (source time, frame count, speed, source size, crop, colour chain), so a
re-run only redoes what changed. Nothing here decides the cut: timeline.py is the single source of truth.
Sounds are made by sfx.py; a picture with transparency for a `cardimg` event goes to media/stills/card.png by hand.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageFilter

import timeline as T
from consts import *

MANIFEST = MEDIA / 'manifest.json'


def run(*args):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *map(str, args)], check=True)


def frames_of(path):
    """Exact frame count of an encoded clip (decoded, not read from the header)."""
    out = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries',
                          'stream=nb_read_frames', '-of', 'csv=p=0', str(path)], capture_output=True, text=True, check=True)
    return int(re.search(r'\d+', out.stdout).group())


def signature(clip):
    """What a clip is made from. Change any of it (the crop and the colour chain included) and the clip is cut again."""
    key = f"{clip['src']:.5f}|{clip['n']}|{clip['pre']}|{clip['speed']}|{SRC.stat().st_size}|{CROP_X},{CROP_Y},{CROP_W},{CROP_H}|{TO_SDR}{GRADE}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def cut_clip(clip):
    """`n` frames of the recording from source time `src`, tone-mapped, played at `speed`.

    A hit shot's clip starts `pre` frames before its impact and carries the whole shot, wind-up included: in the film
    frame `pre` of the clip is the beat itself, and nothing of it stands still. (The first version cut `n` frames from
    there, so the last `pre` frames were a freeze of the last frame; invisible while `pre` was 4 or 5 and the next shot's
    wind-up covered them, but a longer wind-up on a short shot lost its impact frame altogether.)
    """
    n, speed = clip['n'] + clip['pre'], clip['speed']
    vf = (f'crop={CROP_W}:{CROP_H}:{CROP_X}:{CROP_Y},{TO_SDR}{GRADE},'
          f'setpts=(PTS-STARTPTS)/{speed},fps={FPS},tpad=stop_mode=clone:stop_duration=2,trim=end_frame={n}')
    out = CLIPS / f"{clip['id']}.mp4"
    run('-ss', f"{clip['src']:.5f}", '-i', SRC, '-an', '-vf', vf, '-frames:v', n,
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', 17, '-pix_fmt', 'yuv420p', '-g', 30,
        '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709', '-movflags', '+faststart', out)
    got = frames_of(out)
    if got != n:
        sys.exit(f"{out.name}: {got} frames, the timeline wants {n}")


def grab_still(name, t):
    run('-ss', f'{t:.3f}', '-i', SRC, '-frames:v', 1,
        '-vf', f'crop={CROP_W}:{CROP_H}:{CROP_X}:{CROP_Y},{TO_SDR}{GRADE}', STILLS / f'{name}.png')


def sticker_sources():
    """name -> file: every sticker the timeline names must be in the sticker folder, or stop with a message."""
    out = {}
    for name, file in T.STICKERS.items():
        src = STICKER_DIR / file
        if not src.is_file():
            sys.exit(f'sticker "{name}": {src} not found (STICKER_DIR is {STICKER_DIR})')
        out[name] = src
    return out


def make_sticker(src, name):
    """Trim to the picture, add the white die-cut edge of a real sticker; a square picture gets rounded corners."""
    im = Image.open(src).convert('RGBA')
    alpha = im.getchannel('A')
    square = alpha.getextrema()[0] == 255
    if not square:
        im = im.crop(alpha.getbbox())
    im.thumbnail((560, 560), Image.LANCZOS)
    pad = 13
    edge = Image.new('L', (im.width + 2 * pad, im.height + 2 * pad), 0)
    edge.paste(im.getchannel('A'), (pad, pad))
    edge = edge.filter(ImageFilter.MaxFilter(2 * pad + 1))
    if square:                                     # die-cut rounded square instead of a silhouette
        r = int(min(edge.size) * 0.09)
        edge = rounded(edge, r)
    out = Image.new('RGBA', edge.size, (255, 255, 255, 255))
    out.putalpha(edge)
    out.alpha_composite(im, (pad, pad))
    out.save(STICKERS / f'{name}.png')
    return list(out.size)


def rounded(mask, r):
    from PIL import ImageDraw
    box = Image.new('L', mask.size, 0)
    ImageDraw.Draw(box).rounded_rectangle([0, 0, mask.width - 1, mask.height - 1], radius=r, fill=255)
    m = mask.copy()
    m.paste(0, (0, 0, m.width, m.height), Image.eval(box, lambda v: 255 - v))
    return m


def main():
    force = '--force' in sys.argv
    T.write()                                         # register everything the timeline declares, then write it
    for d in (CLIPS, STILLS, STICKERS, SFX):
        d.mkdir(parents=True, exist_ok=True)
    old = json.loads(MANIFEST.read_text('utf-8')) if MANIFEST.exists() else {}
    new = {}

    wanted = {s['id']: s for s in T.SHOTS if s['frozen'] is None}
    for cid, s in wanted.items():
        sig = signature(s)
        new[f'clip:{cid}'] = sig
        out = CLIPS / f'{cid}.mp4'
        if not force and old.get(f'clip:{cid}') == sig and out.exists():
            continue
        cut_clip(s)
        print('clip', cid, s['n'] + s['pre'], 'frames', flush=True)

    for name, t in T.STILLS.items():
        key = f'still:{name}'
        new[key] = f'{t}|{SRC.stat().st_size}|{CROP_X},{CROP_Y},{CROP_W},{CROP_H}|{TO_SDR}{GRADE}'
        if not force and old.get(key) == new[key] and (STILLS / f'{name}.png').exists():
            continue
        grab_still(name, t)
        print('still', name, flush=True)

    meta = json.loads((HERE / 'src' / 'stickers.generated.json').read_text('utf-8')) if (HERE / 'src' / 'stickers.generated.json').exists() else {}
    for name, src in sticker_sources().items():
        key = f'sticker:{name}'
        new[key] = f'{src.name}|{src.stat().st_mtime_ns}'
        if not force and old.get(key) == new[key] and (STICKERS / f'{name}.png').exists():
            continue
        meta[name] = make_sticker(src, name)
        print('sticker', name, meta[name], flush=True)
    (HERE / 'src').mkdir(exist_ok=True)
    (HERE / 'src' / 'stickers.generated.json').write_text(json.dumps(meta, ensure_ascii=False), 'utf-8')
    MANIFEST.write_text(json.dumps(new, indent=1, ensure_ascii=False), 'utf-8')
    print(f'{len(wanted)} clips, {len(T.STILLS)} stills, {len(meta)} stickers, {len(list(SFX.glob("*.wav")))} sounds')


if __name__ == '__main__':
    main()
