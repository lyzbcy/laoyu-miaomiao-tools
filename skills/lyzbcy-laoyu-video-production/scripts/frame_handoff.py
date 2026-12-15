"""Bind or verify a final movie, its first decoded frame and a set of rendered layouts.

Local, read-only. JSON goes to stdout. No upload, rewrite, audience decision or creative approval.
Uses FFmpeg and FFprobe plus the Python standard library.
"""
from __future__ import annotations
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

DEFAULT = ('16:9','4:3','3:4','9:16','1:1','2.35:1','4:5','3:2')
DIGEST = re.compile('[0-9a-f]{64}')
PIXELS = 3840 * 2160 * 4


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(items):
    result = {}
    for key,value in items:
        need(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique)


def ratio(value):
    need(isinstance(value, str) and re.fullmatch(r'[1-9]\d{0,3}(?:\.\d{1,3})?[x:][1-9]\d{0,3}',value),
         'use ratios such as 16:9 or 2.35x1')
    a,b = value.replace('x',':').split(':')
    r = Fraction(a)/int(b)
    need(Fraction(1,10) <= r <= 10, 'aspect outside supported range')
    return r


def require_local(base, value, suffixes):
    need(isinstance(value,str) and value.strip() and '\x00' not in value and '://' not in value,
         'local media path required')
    p = (base / value).resolve(strict=True)
    need(p.is_relative_to(base) and p.is_file() and p.suffix.lower() in suffixes,
         'unexpected media type or path outside the specified root')
    return p


def stamp(p):
    s = p.stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def sha(p):
    result = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1<<20), b''):
            result.update(block)
    return result.hexdigest()


def call(tool,args,timeout=45):
    exe=shutil.which(tool)
    need(exe, tool+' not available')
    p=subprocess.run([exe,'-v','error',*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE,timeout=timeout)
    need(p.returncode==0 and not p.stderr.strip(),tool+' could not read the local media')
    return p.stdout


def media_input(p):
    # Restrict demuxers as well as protocols. Never accept playlists or network URLs.
    if p.suffix.lower() in ('.mp4','.mov'):
        return ['-protocol_whitelist','file','-f','mov','-i',str(p)]
    with p.open('rb') as f:
        header=f.read(8)
    need(header==b'\x89PNG\r\n\x1a\n' if p.suffix.lower()=='.png' else header.startswith(b'\xff\xd8\xff'),
         'not a matching PNG or JPEG')
    return ['-protocol_whitelist','file','-f','image2','-pattern_type','none','-i',str(p)]


def dimensions(p):
    raw=call('ffprobe',media_input(p)+['-select_streams','v','-show_streams','-of','json'])
    streams=json.loads(raw)['streams']
    need(len(streams)==1 and not streams[0].get('disposition',{}).get('attached_pic'),
         'need a single visible, non-artwork stream')
    v=streams[0]
    need(all(not item.get('rotation',0) for item in v.get('side_data_list',[]))
         and not int(v.get('tags',{}).get('rotate',0)), 'normalize rotation before review')
    need(v.get('sample_aspect_ratio') in (None,'N/A','0:1','1:1'), 'review a square-pixel export')
    w,h=v['width'],v['height']
    need(0<w<=16384 and 0<h<=16384 and w*h<=PIXELS, 'unsupported frame dimensions')
    if p.suffix.lower()=='.png':
        need(v['codec_name']=='png' and v.get('pix_fmt') in ('rgb24','gray'),
             'use a flattened eight-bit PNG')
    elif p.suffix.lower() in ('.jpg','.jpeg'):
        need(v['codec_name']=='mjpeg', 'expected JPEG')
    return w,h


def first(p, *, thumbnail=False):
    args=['-nostdin','-xerror','-threads','1',*media_input(p),'-map','0:v:0','-an','-sn',
          '-dn','-frames:v','1','-threads','1','-filter_threads','1']
    if thumbnail:
        raw=call('ffmpeg',args+['-vf','scale=160:90:flags=area','-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
        need(len(raw)==160*90*3,'missing preview')
        return raw
    text=call('ffmpeg',args+['-pix_fmt','rgb24','-f','hash','-hash','sha256','pipe:1']).decode().strip()
    need(text.startswith('SHA256=') and DIGEST.fullmatch(text[7:]) and
         text[7:]!=hashlib.sha256(b'').hexdigest(),'missing frame zero')
    return text[7:]


def score(a,b):
    """Equal-sized previews detect gross mismatches only. Not a full-size quality score."""
    need(len(a)>0 and len(a)==len(b),'different preview sizes')
    sq=sum((x-y)**2 for x,y in zip(a,b))
    return None if not sq else 10*math.log10(255**2*len(a)/sq)


def check(plan, *, root, sources=None, source_root=None, publish=None, expect=DEFAULT,
          bind=False, min_preview_psnr=None):
    """Existing manifests always verify. A fresh binding takes an unpinned recipe only."""
    root=Path(root).resolve(strict=True)
    base=Path(source_root or root).resolve(strict=True)
    need(root.is_dir() and base.is_dir(), 'bad media root')
    if min_preview_psnr is not None:
        need(math.isfinite(min_preview_psnr) and min_preview_psnr>0,'invalid project threshold')
    src_map = sources or {}
    by_ratio = {ratio(k):v for k,v in src_map.items()}
    wanted={ratio(r) for r in expect}
    need(len(wanted)==len(expect)>0 and ratio('16:9') in wanted, 'include 16:9 and unique ratios')
    need(len(by_ratio)==len(src_map) and set(by_ratio)<=wanted-{ratio('16:9')},
         'unexpected, duplicated or horizontal layout source')
    need(type(plan.get('frame')) is int and plan['frame']==0 and isinstance(plan.get('art'),list),
         'require a frame-zero plan')
    for key in ('videoSha256','pngSha256','decodedRGBIdentical'):
        need((key in plan) != bind, 'do not repin an existing receipt')
    need(not bind or publish is None, 'verify a frozen plan before comparing a publish manifest')
    art=plan['art']
    need(len(art)==len(wanted) and {ratio(a['ratio']) for a in art}==wanted, 'missing or duplicate ratio')
    marks={}
    def pin(p,expected=None):
        before=stamp(p)
        need(before[2]>0, 'empty file')
        need(p not in marks and all(sig[:2]!=before[:2] for sig in marks.values()), 'one file used twice')
        marks[p]=before
        digest=sha(p)
        need(stamp(p)==before, 'media changed during hashing')
        need(bind or digest==expected, 'media differs from frozen SHA-256')
        return digest
    movie=require_local(root,plan['video'],{'.mp4','.mov'})
    png=require_local(root,plan['png'],{'.png'})
    movie_sha=pin(movie,plan.get('videoSha256'))
    png_sha=pin(png,plan.get('pngSha256'))
    size=dimensions(movie)
    need(size==dimensions(png) and Fraction(*size)==ratio('16:9'), 'reference must match 16:9 export')
    need(first(movie)==first(png), 'PNG differs from the actual first decoded frame')
    need(bind or plan.get('decodedRGBIdentical') is True, 'missing frame reference receipt')
    if publish is not None:
        need(publish['video_sha256']==movie_sha and require_local(root,publish['video'],{'.mp4','.mov'})==movie
             and publish.get('resolution')==list(size),'different publication master or dimensions')
        covers={ratio(k):v for k,v in publish['covers'].items()}
        need(set(covers)==wanted and len(covers)==len(publish['covers']), 'publication ratio mismatch')
    rows=[]
    observations=[]
    for item in art:
        key=item['ratio']
        r=ratio(key)
        is_full=r==ratio('16:9')
        how='original_full_frame' if is_full else 'source_layers_recomposed'
        need(item.get('mode')==how and type(item.get('frame')) is int and item['frame']==0,
             'unexpected layout method or frame')
        need(not bind or not {'sha256','sourceSha256','width','height','bytes'} & item.keys(),
             'cannot silently relock an existing layout')
        target=require_local(root,item['path'],{'.jpeg','.jpg'})
        digest=pin(target,item.get('sha256'))
        w,h=dimensions(target)
        need(Fraction(w,h)==r and (not is_full or (w,h)==size), 'wrong cover dimensions')
        need(bind or (w,h)==(item['width'],item['height']), 'cover geometry changed')
        if publish is not None:
            need(require_local(root,covers[r],{'.jpg','.jpeg'})==target, 'publisher selected a different cover')
            pinned=publish.get('approved_covers',{}).get('all_sha256')
            if pinned is not None:
                need(pinned.get(key.replace('x',':'))==digest, 'publication cover hash differs')
        layout=png if is_full else require_local(base,by_ratio[r],{'.png'}) if r in by_ratio else None
        if layout is None:
            need(not bind and min_preview_psnr is None, 'supply all source PNGs to bind or apply a threshold')
            source_sha=item['sourceSha256']
            need(DIGEST.fullmatch(source_sha), 'missing layout source hash')
            preview='unavailable'
        else:
            source_sha=png_sha if is_full else pin(layout,item.get('sourceSha256'))
            need(bind or item['sourceSha256']==source_sha, 'wrong referenced source')
            need(is_full or dimensions(layout)==(w,h), 'layout raster and JPEG dimensions differ')
            number=score(first(layout,thumbnail=True),first(target,thumbnail=True))
            need(min_preview_psnr is None or number is None or number>=min_preview_psnr,
                 'review the mismatched thumbnail pair')
            preview=round(number,2) if number is not None else 'equal'
        rows.append(dict(path=item['path'],ratio=key,mode=how,frame=0,width=w,height=h,bytes=marks[target][2],
                         sha256=digest,sourceSha256=source_sha))
        observations.append(dict(ratio=key,source_rechecked=layout is not None,preview_psnr_db=preview))
    need(all(stamp(p)==v for p,v in marks.items()),'a bound file changed while checking')
    manifest=dict(video=plan['video'],videoSha256=movie_sha,png=plan['png'],pngSha256=png_sha,
                  frame=0,decodedRGBIdentical=True,art=rows)
    return manifest if bind else dict(status='files_verified',video_sha256=movie_sha,resolution=list(size),
        first_frame_identical=True,publication_paths_checked=publish is not None,layouts=observations,
        all_layout_sources_rechecked=all(x['source_rechecked'] for x in observations),
        preview_threshold_db=min_preview_psnr,bytes=marks[movie][2],
        aesthetic_checked=False,privacy_checked=False,authorization_granted=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['bind','verify'])
    p.add_argument('plan',type=Path)
    p.add_argument('--root',type=Path,help='base for the plan and publication media paths, default plan directory')
    p.add_argument('--layouts',type=Path,help='optional ratio to rendered source PNG map, relative to map directory')
    p.add_argument('--publisher',type=Path,help='read-only publish manifest, using the same media root')
    p.add_argument('--expect',default=','.join(DEFAULT))
    p.add_argument('--min-preview-psnr',type=float,help='project-specific dB floor for 160x90 comparisons only')
    p.add_argument('--plan-sha256',help='externally preserved hash of an already reviewed manifest')
    args=p.parse_args()
    try:
        paths=[x for x in (args.plan,args.layouts,args.publisher) if x]
        marks={p:stamp(p) for p in paths}
        if args.plan_sha256:
            need(args.action=='verify' and sha(args.plan)==args.plan_sha256, 'unrecognized frozen receipt')
        result=check(read(args.plan),root=args.root or args.plan.resolve().parent,bind=args.action=='bind',
            sources=read(args.layouts) if args.layouts else None,
            source_root=args.layouts.resolve().parent if args.layouts else None,
            publish=read(args.publisher) if args.publisher else None,expect=args.expect.split(','),
            min_preview_psnr=args.min_preview_psnr)
        need(all(stamp(p)==mark for p,mark in marks.items()), 'input JSON changed during inspection')
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError,TypeError,AttributeError,KeyError,IndexError,OSError,subprocess.SubprocessError) as e:
        reason=str(e) if type(e) is ValueError else type(e).__name__
        print(json.dumps(dict(status='inspect',reason=reason),ensure_ascii=False),file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':
    raise SystemExit(main())
