"""Paths and fixed facts of this episode (song-grid template: one song at one speed, the whole cut written in beats).

Layout this file expects (checked below, so a wrong copy fails with a message, not a stack trace):
    <项目>/素材/<录屏>             the recording (SRC_NAME below)
    <项目>/交付/                   finished files
    <项目>/工程/_bgm/src/          the song (SONG_FILE below)
    <项目>/工程/<本期>/             this file and the other python files, render.cjs, render.local.json, src/
                                  media/ out/ review/ are generated here
Fill in every value marked with <-.

Source facts of the episode this template was cut on: an iPhone screen recording, HEVC 10-bit BT.2020 / PQ, stored
1180x2556 with a 90 degree display matrix -> 2556x1180, 60 fps nominal. It drops frames under load, so every look-up
is done by time (ffmpeg `-ss`: the first frame at or after the time), never by counting frames.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <项目>/工程/<本期>
PROJECT = HERE.parents[1]                       # <项目>
ROOT = HERE.parent                              # <项目>/工程
if not ((HERE / 'src' / 'Film.jsx').exists() and (HERE / 'render.cjs').exists()):
    sys.exit(f'layout: the python files go directly into 工程/<本期>, next to render.cjs and the src/ folder (this file is in {HERE})')

# ---- the episode: change these for a new video ----------------------------------------------------------
TITLE = '<片名>'                    # <- file name prefix of the film
SRC_NAME = '<录屏>.MP4'             # <- the recording, inside <项目>/素材/
SRC = PROJECT / '素材' / SRC_NAME
if not SRC.exists():
    sys.exit(f'footage: {SRC} not found - point SRC_NAME at the recording inside <项目>/素材')
BGM_DIR = ROOT / '_bgm' / 'src'
DELIVER = PROJECT / '交付'
STICKER_DIR = Path(os.environ.get('STICKER_DIR') or 'stickers')     # <- folder of PNG cut-outs, relative to this directory
if not STICKER_DIR.is_absolute():
    STICKER_DIR = HERE / STICKER_DIR

EDITOR = '<editor-model>'           # <- the model that really cut this film; named in the ribbon and on the end card
CHANNEL = '<channel-name>'          # <- the creator's channel name, scrolled in the corner ribbon
COLLECTION = '<合集名>'              # <- named on the end card
# The standing invitation, word for word. {editor} is filled in from EDITOR.
PROMO = ('本视频由{editor}自动剪辑与发布，如果你也有很多游戏的精彩瞬间，但是没有时间剪辑出来，可以加入主页粉丝群免费领取配套自动剪辑工具。'
         '如果需要完整的使用教程，可以评论「教程」')

MEDIA = HERE / 'media'              # Remotion publicDir (generated)
CLIPS = MEDIA / 'clips'
STILLS = MEDIA / 'stills'
STICKERS = MEDIA / 'stickers'
SFX = MEDIA / 'sfx'

# Source geometry (the frame after rotation) and the clean content window inside it.
SRC_W, SRC_H = 2556, 1180           # <-
CROP_X, CROP_Y, CROP_W, CROP_H = 216, 0, 2340, 1144   # <-

W, H, FPS = 1920, 1080, 60

# HDR (BT.2020 / PQ) -> SDR, done in linear light. None for an SDR recording: nothing is converted then.
TONEMAP = ('zscale=matrixin=bt2020nc:primariesin=bt2020:transferin=smpte2084:rangein=limited:'
           't=linear:npl=120,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=clip:peak=1.0:desat=0,'
           'zscale=t=bt709:m=bt709:r=tv,format=yuv420p')
GRADE = 'eq=saturation=1.08:contrast=1.02'
TO_SDR = (TONEMAP + ',') if TONEMAP else ''        # goes in front of a filter chain whenever the recording is decoded

# The song. One constant speed, never a cut.
# The grid is measured from the song itself: python song_grid.py <song> <start> <end> on a stretch of the song with
# drums (30 s or more) prints period and phase; copy both as printed, then look at them with python song_strip.py.
# Do not take them from a beat file or an editor export: on the episode this template was cut on the first cut used a
# phase that was 28 ms (1.7 frames) early, so every hit in the film was early by that much. audit.py measures it again.
SONG_FILE = '<song>.m4a'            # <- inside 工程/_bgm/src
ATEMPO = 1.05                       # <-
BEAT_PERIOD = 0.5357280725623679    # <- seconds per beat in the song file (here: the example's 112 BPM song)
BEAT_PHASE = 0.3378                 # <- source time of beat 0
