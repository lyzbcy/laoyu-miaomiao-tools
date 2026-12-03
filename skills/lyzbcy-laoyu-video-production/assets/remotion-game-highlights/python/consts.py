"""Shared constants for the 金铲铲「偷了两头熊」build (and the game-highlights template).

Layout of the project this file expects (checked below, so a wrong copy fails with a message, not a stack trace):
    <project>/素材/<footage>.MP4        source recording (SRC_NAME below)
    <project>/交付/                     finished files (created on demand)
    <project>/工程/_bgm/src/            songs + <song>.beats.json written by beats.py
    <project>/工程/tpl/                 this file and the other python/*.py, render.cjs, render.local.json
    <project>/工程/tpl/src/             Film.jsx, parts.jsx, lib.js, index.jsx  (generated JSON lands here too)

Source footage facts of the episode this template was cut on (verified with ffprobe / frame review, 2026-12-03):
- iPhone screen recording, HEVC 10-bit, BT.2020 / PQ (HDR), 1180x2556 with a 90° display matrix
  -> displayed 2556x1180 landscape, 60 fps, 269.8 s, AAC 44.1k stereo (quiet in-game audio, no speech).
- Left 216 px are the phone's pillarbox / Dynamic Island: cropped away as "content".
- The HDR->SDR chain was compared (clip / hable / mobius) on the decisive-round frame; clip matched
  the already-accepted look, so it stays.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # <project>
TPL = Path(__file__).resolve().parent               # <project>/工程/tpl
if not ((TPL / 'src' / 'Film.jsx').exists() and (TPL / 'render.cjs').exists()):
    sys.exit(f'layout: python/*.py go directly into 工程/tpl (src/ stays a subfolder next to render.cjs) - this file is in {TPL}')

# ---- the episode: change these for a new video ---------------------------------------------------------
TITLE = '偷了两头熊'                                 # output file names are derived from it
SRC_NAME = 'RPReplay_Final1796129072.sync-conflict-20261203-101418-BXYKCB3.MP4'   # the recording this cut reads
SRC = ROOT / '素材' / SRC_NAME
if not SRC.exists():
    sys.exit(f'footage: {SRC} not found - point SRC_NAME at the recording inside <project>/素材')
BGM_DIR = ROOT / '工程' / '_bgm' / 'src'
DELIVER = ROOT / '交付'
STICKER_DIR = Path(os.environ.get('STICKER_DIR') or 'stickers')   # the channel's sticker pack
EDITOR = 'GLM-5.4'   # the model that really produced this edit; shown in the end card
CHANNEL = '<channel-name>'   # the creator's channel name, scrolled in the corner ribbon

MEDIA = TPL / 'media'            # Remotion publicDir (generated)
CLIPS = MEDIA / 'clips'
STICKERS = MEDIA / 'stickers'
SFX = MEDIA / 'sfx'

# Source geometry (full frame after rotation) and the clean content window.
SRC_W, SRC_H = 2556, 1180
CROP_X, CROP_Y, CROP_W, CROP_H = 216, 0, 2340, 1144

# Output canvas.
W, H, FPS = 1920, 1080, 60
# "Contain" fit of the content crop inside the canvas.
FIT = W / CROP_W                      # 0.8205
PLATE_W, PLATE_H = W, CROP_H * FIT    # 1920 x 938.3
PLATE_Y = (H - PLATE_H) / 2           # 70.8
COVER = H / PLATE_H                   # 1.1509: zoom that fills the full canvas height

# HDR (BT.2020 / PQ) -> SDR. Set to None for an SDR recording; nothing is converted then.
TONEMAP = ('zscale=matrixin=bt2020nc:primariesin=bt2020:transferin=smpte2084:rangein=limited:'
           't=linear:npl=120,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=clip:peak=1.0:desat=0,'
           'zscale=t=bt709:m=bt709:r=tv,format=yuv420p')
GRADE = 'eq=saturation=1.08:contrast=1.02'
# Full crop -> SDR chain used for single-frame grabs (no content crop).
FULL_TONE = TONEMAP
