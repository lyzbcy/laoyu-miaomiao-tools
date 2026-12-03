"""Prepare every asset the Remotion film and the mixer read from 工程/tpl/media.

Usage: python prep.py [clips] [stills] [stickers] [timeline]     (default: everything)
- clips:    HDR phone footage -> SDR 2340x1144 content crops, constant speed per clip, 60 fps,
            keyframe every 30 frames (fast seeks for OffthreadVideo), plus a blurred 1920x1080 poster.
- stills:   prompt / statue / result frames, the augment card cut out with alpha, their bear.
- stickers: the picked 精选表情 copied to ascii names and trimmed to their visible bounding box.
- timeline: writes src/timeline.generated.json + src/audio.generated.json + the bilingual SRT.
Skips work whose outputs already exist and are newer than its definition (pass --force to rebuild).
"""
import glob, json, shutil, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from consts import *  # noqa
import timeline as TL

FORCE = '--force' in sys.argv
STEPS = [a for a in sys.argv[1:] if not a.startswith('--')] or ['clips', 'stills', 'stickers', 'timeline']


def ff(*args):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *map(str, args)], check=True)


def fresh(path, deps):
    path = Path(path)
    if FORCE or not path.exists():
        return False
    return path.stat().st_mtime > max(Path(d).stat().st_mtime for d in deps if Path(d).exists())


def cut_clips():
    CLIPS.mkdir(parents=True, exist_ok=True)
    # re-cut only when the clip table itself changed (song swaps re-time beats but not source ranges)
    table = [[c['id'], c['src_in'], c['src_out']] for c in TL.CLIPS]
    manifest = CLIPS / '_manifest.json'
    if not FORCE and manifest.exists() and json.loads(manifest.read_text()) == table and all((CLIPS / f"{c[0]}.mp4").exists() for c in table):
        print('clips up to date', flush=True)
        return
    deps = [SRC, TPL / 'consts.py', Path(__file__)]
    keep = {f"{c['id']}{ext}" for c in TL.CLIPS for ext in ('.mp4', '.jpg')}
    for old in CLIPS.iterdir():               # clips renamed or dropped from the timeline
        if old.name not in keep and old.suffix in ('.mp4', '.jpg'):
            old.unlink()
    for c in TL.CLIPS:
        out = CLIPS / f"{c['id']}.mp4"
        poster = CLIPS / f"{c['id']}.jpg"
        src_dur = c['src_out'] - c['src_in']
        if not fresh(out, deps):
            vf = ','.join([f'crop={CROP_W}:{CROP_H}:{CROP_X}:{CROP_Y}'] + ([TONEMAP] if TONEMAP else []) +   # None: SDR source, no conversion
                          [GRADE, f"setpts=(PTS-STARTPTS)/{c['speed']}", f'fps={FPS}'])
            ff('-ss', c['src_in'], '-t', src_dur + 0.25, '-i', SRC, '-an', '-vf', vf, '-frames:v', c['frames'] + 3,
               '-c:v', 'libx264', '-preset', 'fast', '-crf', '13', '-x264-params', 'keyint=30:min-keyint=30:scenecut=0',
               '-threads', '4', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
               '-movflags', '+faststart', out)
            print('cut', out.name, flush=True)
        if not fresh(poster, [out]):
            # blurred cover-fill for the letterbox bars of wide shots
            ff('-y', '-i', out, '-vf', f"select='eq(n\\,{max(0, c['frames'] // 2)})',scale={W}:{H}:force_original_aspect_ratio=increase,"
                                       f"crop={W}:{H},gblur=sigma=34,eq=brightness=-0.22:saturation=1.1", '-frames:v', '1', '-q:v', '4', poster)
    manifest.write_text(json.dumps(table))


def grab_full(t):
    tone = ['-vf', FULL_TONE] if FULL_TONE else []
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(t), '-i', str(SRC), '-frames:v', '1', *tone,
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    return Image.frombytes('RGB', (SRC_W, SRC_H), raw)


def stills():
    d = MEDIA / 'stills'
    d.mkdir(parents=True, exist_ok=True)
    for name, t, opt in TL.STILLS:
        out = d / f'{name}.png'
        if fresh(out, [SRC, TPL / 'timeline.py']):
            continue
        im = grab_full(t)
        if not (opt and opt.get('crop')):          # full frames are stored as content crops
            im = im.crop((CROP_X, CROP_Y, CROP_X + CROP_W, CROP_Y + CROP_H))
        if opt and opt.get('crop'):
            im = im.crop((opt['crop'][0], opt['crop'][1], opt['crop'][0] + opt['crop'][2], opt['crop'][1] + opt['crop'][3]))
        if opt and opt.get('polygon'):
            mask = Image.new('L', im.size, 0)
            ImageDraw.Draw(mask).polygon(opt['polygon'], fill=255)
            im = im.convert('RGBA')
            im.putalpha(mask.filter(ImageFilter.GaussianBlur(1.2)))
        im.save(out)
        print('still', out.name, im.size, flush=True)


def stickers():
    d = STICKERS
    d.mkdir(parents=True, exist_ok=True)
    meta = {}
    for key, frag in TL.STICKER_PICKS.items():
        out = d / f'{key}.png'
        src = sorted(glob.glob(str(STICKER_DIR / f'*{frag}.png')))
        if len(src) != 1:
            raise SystemExit(f'sticker {key}: expected exactly one match for {frag}, got {src}')
        if not fresh(out, [src[0]]):
            im = Image.open(src[0]).convert('RGBA')
            a = np.array(im)[..., 3]
            if (a < 16).mean() > 0.02:            # real cut-out: trim to the visible character
                ys, xs = np.where(a > 12)
                m = 6
                box = (max(0, xs.min() - m), max(0, ys.min() - m), min(im.width, xs.max() + m + 1), min(im.height, ys.max() + m + 1))
                im = im.crop(box)
            im.save(out)
        meta[key] = [Image.open(out).width, Image.open(out).height]
    (d / 'meta.json').write_text(json.dumps(meta))
    (TPL / 'src' / 'stickers.generated.json').write_text(json.dumps(meta))   # read by Remotion (parts.Sticker)
    print('stickers', len(meta), flush=True)


if __name__ == '__main__':
    if 'timeline' in STEPS:
        import runpy
        sys.argv = [sys.argv[0], str(TPL / 'src' / 'timeline.generated.json')]
        runpy.run_path(str(TPL / 'timeline.py'), run_name='__main__')
    if 'clips' in STEPS:
        cut_clips()
    if 'stills' in STEPS:
        stills()
    if 'stickers' in STEPS:
        stickers()
