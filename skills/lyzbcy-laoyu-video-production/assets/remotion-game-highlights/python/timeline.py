"""Edit definition for 「偷了两头熊」 in musical beats, exported for Remotion and the mixer.

Everything is authored against the song's tracked beats so the whole cut re-times itself when the
BGM, its start beat or the tempo factor changes:
    B(k) -> output seconds of (fractional) beat k;  F(k) -> frame at 60 fps.

Source times below were verified frame by frame on 2026-12-03 (see 工程/_review_src):
  0.3s  augment card 「败者的智慧」 detail
  2.2-5.4s  spectating the opponent: 「夺得第1」 badge, ★★★ 提伯斯 6105 HP panel (3.6-4.85s)
  29.4-30.4s fire slam; 32.5-33.6s flaming bear; 33.6-34.2s last units die
  34.2-37.0s choice prompt (最强英雄的复制 / 最强英雄的三件装备), left card picked ~36.5s
  63.3-64.3s the copied bear is dropped on our board at content 1241,420
  136-137.5s / 153.5-154.5s bear-vs-bear
  round 6-1: planning timer 28->0 by 156s, combat timer 15s from 157.0s, reads 1 at 170.0-170.6s,
  0 from ~170.7s (content 1477,27), round ends as a draw -> second prompt 171.5-174.4s (right card picked 174.1s)
  HP from the sidebar: we 62 -> 45 (first loss, settled by 60s) -> 28 (the draw, by 176s);
  the opponent 41 -> 43 -> 45 (168s) -> 31 (176s, draw) -> 19 with a cross (262s, eliminated)
  our board 179.6-180.6s: copied bear at content 1228,497 (one sprite visible; the copies were rearranged)
  254.4s their giant flaming bear at content 1200,277
  259.8-261.0s their bear petrified; 261.1-261.4s shatters; 264.2-266.3s 「大桥已定」 #1
"""
import json, math, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from consts import *  # noqa

# ---------------------------------------------------------------- BGM
# Songs the author auditions (JCS_SONG=A|B|C). Every cut is written in beats of the tracked song, so the same
# edit re-times itself for each song. The default song's effective tempo (its tracked BPM times its `atempo`) is the
# reference every other song is brought to; their factor follows from the tempo beats.py tracked for them, so only
# `file` and `start` are written by hand. `start` is the raw source second of the first downbeat - read it off the
# waveform or take it from the author, and say which when reporting. Keep only songs you have a beats file for.
DEFAULT = 'A'
_SONGS = {
    'A': dict(file='cand1.m4a', title='不潮不用花钱', artist='林俊杰', start=58.143, atempo=1.05,                 # first chorus downbeat
              start_note='估的：波形上副歌第一个重拍'),
    'B': dict(file='cand2.m4a', title='改变自己', artist='王力宏', start=49.099, start_note='估的：能量跳变处'),
    'C': dict(file='cand3.m4a', title='万有引力', artist='汪苏泷', start=38.104, start_note='估的：能量跳变处'),
}


def _tracked(file):
    data = json.loads((BGM_DIR / (file + '.beats.json')).read_text())
    return data['bpm'], data['beats']


REF_BPM = _tracked(_SONGS[DEFAULT]['file'])[0] * _SONGS[DEFAULT]['atempo']
_SONGS = {k: dict(v, atempo=v.get('atempo', round(REF_BPM / _tracked(v['file'])[0], 4))) for k, v in _SONGS.items()}
KEY = os.environ.get('JCS_SONG', DEFAULT)
SONG = dict(_SONGS[KEY], key=KEY)
_raw_beats = _tracked(SONG['file'])[1]
B0 = min(range(len(_raw_beats)), key=lambda i: abs(_raw_beats[i] - SONG['start']))


def B(k):
    """Output seconds at (fractional) beat k from the film's first downbeat."""
    i = B0 + k
    lo = math.floor(i)
    frac = i - lo
    t = _raw_beats[lo] * (1 - frac) + _raw_beats[min(lo + 1, len(_raw_beats) - 1)] * frac
    return (t - _raw_beats[B0]) / SONG['atempo']


def F(k):
    return int(round(B(k) * FPS))


TOTAL_BEATS = 59            # first chorus, 59 beats
MAX_SECONDS = 30            # the brief's ceiling: 20-30 s
DURATION_FRAMES = min(F(TOTAL_BEATS), MAX_SECONDS * FPS)
if F(TOTAL_BEATS) > MAX_SECONDS * FPS:
    print(f'warning: {TOTAL_BEATS} beats take {F(TOTAL_BEATS) / FPS:.2f}s; the cut is truncated at {MAX_SECONDS}s')

# ---------------------------------------------------------------- clips (source ranges)
# (id, source in, source out, start beat, length in beats). Speed follows from the two ranges, so every
# clip lands exactly on beats; the frame count is what the cut has to deliver.
_CLIP_DEFS = [
    # S1-S2 spectating the opponent
    ('scout_wide', 2.25, 3.77, 0, 3),       # their board + 「夺得第1」 badge (content 1745,320)
    ('scout_panel', 3.55, 4.50, 3, 4),      # ★★★ 提伯斯 panel (slow motion of a still UI)
    # S3 first fight, we lose
    ('fight_a', 29.40, 30.42, 7, 2),        # the whole board goes up in flames
    ('fight_b', 32.55, 33.57, 9, 2),        # flaming bear in our face
    ('fight_c', 33.57, 34.20, 11, 2),       # last units fall (slow)
    # S4-S5 prompt, card, slam, first bear
    ('prompt1', 35.00, 36.02, 13, 2),
    ('arrive1', 63.30, 64.32, 20, 2),       # our board: the copied bear is dropped at content 1241,420
    # S6 bear vs bear, timer runs out, draw
    ('ours_plan', 185.85, 186.36, 22, 1),   # our copied bear on the planning board (split screen)
    ('theirs_fire', 254.30, 254.81, 22, 1), # their giant flaming bear (split screen)
    ('bvb_a', 136.00, 137.53, 23, 3),       # clash, big damage numbers
    ('overtime', 170.00, 171.45, 26, 3),    # combat timer 1 -> 0, both bears still standing
    # S7 second prompt, pick, second bear
    ('prompt2', 171.45, 172.21, 29, 1.5),
    ('pick2', 173.50, 174.40, 30.5, 1.5),   # right card clicked, flash
    ('arrive2', 179.60, 180.62, 32, 4),     # our board, the second copy (also the backdrop of S8)
    # S9 finger shakes: their bear petrifies then shatters
    ('statue', 259.70, 259.94, 36, 3),      # near-freeze for the tutorial
    ('ko', 260.52, 261.47, 39, 1.5),        # tremble -> shatter (replayed per shake)
    # S10 result
    ('win', 264.20, 266.24, 45, 4),         # 「大桥已定」 -> 最终排名：第1名
]
CLIPS = []
for cid, src_in, src_out, at, beats in _CLIP_DEFS:
    dur = B(at + beats) - B(at)
    speed = (src_out - src_in) / dur
    CLIPS.append(dict(id=cid, src_in=round(src_in, 3), src_out=round(src_out, 3),
                      speed=round(speed, 4), at=at, beats=beats, dur=round(dur, 4), frames=F(at + beats) - F(at),
                      src=F'clips/{cid}.mp4', poster=F'clips/{cid}.jpg'))
CLIP = {c['id']: c for c in CLIPS}

# Stills (source second -> media/stills/<name>.jpg). Each is also cut with alpha where noted.
STILLS = [
    ('prompt_still', 35.4, None),
    ('statue_still', 259.95, None),
    ('card', 0.3, dict(crop=(1040, 130, 560, 870), polygon=[(290, 25), (245, 50), (35, 175), (35, 565), (60, 710),
                                                              (290, 845), (520, 710), (545, 565), (545, 175), (335, 50)])),
    ('theirs_bear', 254.4, dict(crop=(1136, 0, 560, 560))),     # full-frame crops centred on the bears
    ('ours_bear1', 64.6, dict(crop=(1177, 140, 560, 560))),
    ('ours_bear2', 180.4, dict(crop=(1164, 217, 560, 560))),
    ('result', 265.9, None),                                       # 「最终排名：第1名」 settled
]

# Stickers from STICKER_DIR (matched by filename fragment -> ascii name); put your own pack's fragments here
STICKER_PICKS = {
    'peek': '<sticker_picks-placeholder>',          # peeking over a wall
    'spot': '<sticker_picks-placeholder>',     # magnifier
    'shock': '<sticker_picks-placeholder>',                 # hands on cheeks, jaw dropped
    'smug_girl': '<sticker_picks-placeholder>',
    'smug_boy': '<sticker_picks-placeholder>',
    'idea': '<sticker_picks-placeholder>',
    'pirate': '<sticker_picks-placeholder>',
    'giggle': '<sticker_picks-placeholder>',
    'whistle': '<sticker_picks-placeholder>',
    'doom': '<sticker_picks-placeholder>',
    'wronged': '<sticker_picks-placeholder>',
    'question': '<sticker_picks-placeholder>',
    'question_hd': '<sticker_picks-placeholder>',
    'what': '<sticker_picks-placeholder>',
    'cheer': '<sticker_picks-placeholder>',
    'ecstasy': '<sticker_picks-placeholder>',
    'hero': '<sticker_picks-placeholder>',
    'starry': '<sticker_picks-placeholder>',
    'giveup': '<sticker_picks-placeholder>',
    'letter': '<sticker_picks-placeholder>',
    'crown': '<sticker_picks-placeholder>',
    'stun': '<sticker_picks-placeholder>',
    'sob': '<sticker_picks-placeholder>',
}

# Scene boundaries (beats)
SCENES = dict(hook=(0, 3), scout=(3, 7), lose=(7, 13), card=(13, 19), steal1=(19, 22), bears=(22, 29),
              steal2=(29, 33), three=(33, 36), shake=(36, 45), win=(45, 49), outro=(49, TOTAL_BEATS))
SHAKES = [39, 40.5, 42, 43.5]          # start beat of each finger shake (1.5 beats each), dir alternates
SHAKE_BEATS = 1.5

# ---------------------------------------------------------------- danmaku (simulated, content-driven)
# (beat, text, size m/s/big, colour w=white b=blue p=pink y=yellow)
_D = [
    (0.0, '来了来了', 's'), (0.12, '前排', 's'), (0.4, '第一', 'm'), (0.8, '这歌有点上头', 'm'),
    (1.1, '又开始了', 's'), (1.6, '挑战第一 有点东西', 'm'), (1.9, '口气不小啊', 'm'), (2.3, '他凭什么', 's'),
    (2.6, '这表情 胜券在握啊', 'm'), (3.1, '狂', 's'), (3.4, '等下 这阵容', 'm'),
    (3.0, '等等', 's'), (3.15, '这是三星？', 'm'), (3.45, '三星提伯斯？？？', 'big'), (3.7, '完了完了', 'm'),
    (3.95, '这谁顶得住', 'm'), (4.2, '6', 's'), (4.45, '跑吧 没法打了', 'm'), (4.7, '对面all in了', 'm'),
    (5.95, '熊大熊二都来了', 'm'), (6.3, '三费卡而已至于吗', 's'), (6.55, '这下有好戏看了', 'm'),
    (7.05, '开打开打', 'm'), (7.4, '！！！', 'big'), (7.75, '这一下疼', 'm'), (8.0, '熊：都坐下', 'm'),
    (8.3, '火来了', 's'), (8.6, '烧起来了', 'm'), (8.95, 'woc', 's'), (9.2, '顶不住根本顶不住', 'm'),
    (9.55, '唉', 's'), (9.8, '这不比电影好看', 'm'), (10.2, '没了没了', 'm'), (10.6, '熊：一个能打的都没有', 'm'),
    (11.0, '寄', 'big'), (11.3, '意料之中', 's'), (11.6, '这不输没天理', 'm'), (11.9, '哈哈哈', 'm'),
    (12.3, '笑死 直接躺下', 'm'), (12.7, '正常', 's'),
    (13.05, '等等 这是什么', 'm'), (13.35, '还有这种卡？', 'big'), (13.6, '败者的智慧 好东西', 'm'),
    (13.85, '这卡我见过 神卡', 'm'), (14.1, '偷熊！偷熊！', 'big'), (14.35, '复制 复制', 'm'),
    (14.7, '让他狂', 's'), (14.95, '嘿嘿', 's', 'p'), (15.2, '这个坏笑我熟', 'm'), (15.6, '熊：感觉有不好的事发生', 'm'),
    (16.0, '对面还不知道', 'm'), (16.4, '偷了偷了', 'm'), (16.8, '0元购', 'big'), (17.2, '这主意太坏了', 'm'),
    (17.6, '学到了', 's'), (18.0, '这卡哪里领', 's'), (18.3, '我也想要这张卡', 'm'), (18.7, '对面要哭了', 'm'),
    (19.05, '按了按了', 'm'), (19.4, '！', 'big'), (19.7, '真偷来了', 'big'),
    (20.1, '熊：？我怎么在这', 'big'), (20.45, '到账了哈哈哈', 'm'), (20.8, '熊：我的工资谁发', 'm'), (21.2, '这哨吹得够无辜', 'm'),
    (21.6, '0元购成功', 'm'),
    (22.05, '熊打熊', 'big'), (22.35, '自己人啊', 'm'), (22.6, '双熊会师', 'm'), (22.9, '梦幻联动', 'm'),
    (23.2, '谁赢', 's'), (23.5, '这俩谁能打过谁啊', 'm'), (23.9, '神仙打架', 'm'), (24.3, '打得有来有回', 'm'),
    (24.7, '还在打', 's'), (25.0, '有完没完', 'm'), (25.4, '熊：菜就多练', 'm'), (25.8, '谁先倒下谁尴尬', 'm'),
    (26.05, '加时了加时了', 'big'), (26.35, '??', 's'), (26.6, '这游戏还能加时', 'm'), (26.9, '离谱', 's'),
    (27.5, '平了？？', 'big'), (27.8, '双输 哈哈哈哈', 'big'), (28.1, '各回各家', 'm'), (28.35, '谁都打不过谁', 'm'),
    (28.6, '五五开', 's'), (28.85, '菜鸡互啄', 'm'),
    (29.05, '等等 平局也算输？', 'big'), (29.3, '那岂不是', 'm'), (29.6, '还能偷第二次？？？', 'big'), (29.9, '啊？', 's'),
    (30.2, '再偷一个哈哈哈', 'm'), (30.5, '测试服都不敢这么写', 'm'), (30.8, '又是这张卡', 's'), (31.1, '对面心态崩了', 'm'),
    (31.4, '熊：兄弟你怎么也来了', 'big'), (31.75, '双胞胎', 'm'), (32.1, '再再再一次', 's'), (32.5, '这卡是不是坏了', 'm'),
    (32.9, '对面已经开始怀疑人生', 'm'),
    (33.05, '三只熊', 'big'), (33.35, '熊出没', 'big'), (33.6, '三英战吕布', 'm'), (33.9, '光头强呢', 'm'),
    (34.2, '这波叫什么', 's'), (34.5, '三熊争霸', 'big'), (34.8, '熊：我们是塑料兄弟', 'm'), (35.2, '场面一度非常熊', 'm'),
    (35.6, '直接开摇吧', 'm'),
    (36.05, '手指已就位', 'm'), (36.4, '准备摇', 's'), (36.75, '这互动有点东西', 'm'), (37.1, '摇起来！', 'big'), (37.5, '拇指已蓄力', 'm'),
    (39.2, '走你', 's'), (40.7, '碎了碎了', 'm'), (42.2, '再摇一下', 'm'), (43.7, '熊：我谢谢你', 'm'),
    (45.05, '第一！第一！', 'big'), (45.35, '真让他拿到了', 'm'), (45.65, '笑着笑着就第一了', 'big'), (45.95, '对面：我熊呢', 'big'),
    (46.25, '偷两头熊 还送个第一', 'm'), (46.55, '这剧本谁写的', 'm'), (46.85, '666', 'big'), (47.15, '我服了', 'm'),
    (47.45, '哈哈哈哈哈哈', 'big'), (47.8, '这都能赢', 'm'), (48.1, '经典', 's'), (48.4, '挑战达成 就是换个人', 'm'), (48.8, '下一把见', 's'),
    (49.2, '？', 's'), (49.6, 'AI剪的？', 'm'), (50.0, '这也太自动了吧', 'm'), (50.5, '结尾有工具', 's'), (51.0, '教程在哪看', 'm'),
    (51.5, '先收藏了', 's'), (52.0, '剪得还挺溜', 'm'), (52.6, '熊：下期偷什么', 'm'), (53.2, '可爱', 's'), (54.0, '蹲一个教程', 'm'),
    (54.8, 'BGM叫什么', 'm'), (55.6, '这歌好洗脑', 'm'), (56.6, '循环了', 's'), (57.6, '点关注了', 's'),
]
SIZE = dict(s=38, m=46, big=62)
COLOR = dict(w='#FFFFFF', b='#8FE3FF', p='#FFB3D1', y='#FFE680')


def text_width(text, size):
    w = 0.0
    for ch in text:
        o = ord(ch)
        if o >= 0x1F000 or o in (0x2764, 0x203C, 0x2049):
            w += 1.15
        elif o > 0x2E7F:
            w += 1.0
        elif ch == ' ':
            w += 0.3
        elif ch.isupper():
            w += 0.66
        else:
            w += 0.55
    return w * size


def layout_danmaku(lanes=5, top=96, lane_h=62, dur=8.2, gap=0.28):
    """Bilibili-style scroll: equal crossing time, top-most free lane, no overlap.
    A shorter text is faster and would catch up with the one ahead, so it also waits for the gap that
    is still left when both leave the screen: v_prev*dt - w_prev - (v - v_prev)*dur >= 0."""
    items, state = [], [None] * lanes
    for beat, text, size_key, *rest in _D:
        size = SIZE[size_key]
        color = COLOR[rest[0] if rest else 'w']
        w = text_width(text, size)
        v = (W + w) / dur
        t = B(beat)
        lane = 0
        for i in range(lanes):
            prev = state[i]
            if prev is None:
                lane = i
                break
            dt = t - prev['t']
            clear = prev['w'] / prev['v'] + gap
            catch = dur * max(0, v - prev['v']) / prev['v']
            if dt >= clear + catch:
                lane = i
                break
        else:
            continue  # all lanes busy: drop (keeps density believable instead of stacking)
        state[lane] = dict(t=t, w=w, v=v)
        items.append(dict(t=round(t, 4), dur=dur, w=round(w, 1), lane=lane, y=top + lane * lane_h,
                          size=size, color=color, text=text))
    return items


DANMAKU = layout_danmaku()

# ---------------------------------------------------------------- audio events
# SFX: (beat, name, gain, pan)
SFX_EVENTS = [
    (0, 'boom', .9, 0), (0, 'shimmer', .5, .2), (0.5, 'pop', .5, -.2), (0.9, 'boing', .6, -.4),
    (1.5, 'whoosh', .55, .3), (2.0, 'ding', .7, .3), (3.0, 'swipe', .5, 0), (3.45, 'impact', .7, -.3),
    (3.6, 'ding', .75, .3), (4.0, 'whoosh', .5, -.4), (4.6, 'alert', .8, 0), (4.9, 'boing', .7, .5),
    (7.0, 'whoosh', .7, 0), (7.6, 'impact_big', .9, 0), (8.0, 'hit', .7, .2), (8.5, 'rumble', .5, 0), (9.0, 'whoosh', .7, .2),
    (9.45, 'hit', .8, -.2), (10.0, 'impact', .8, .2), (10.5, 'hit', .7, -.1), (11.0, 'whoosh', .6, -.3), (11.6, 'impact', .7, 0),
    (12.4, 'scratch', .9, 0), (13.0, 'sad', .9, 0), (13.0, 'thud', .8, 0),
    (13.05, 'pop', .6, -.3), (13.5, 'ding', .75, -.3), (14.0, 'swoosh', .6, -.4), (14.15, 'flip', .6, -.2),
    (15.0, 'sparkle', .7, 0), (16.0, 'boing', .75, .45), (16.5, 'giggle', .6, .45), (17.0, 'pop', .5, .2), (17.5, 'coin', .5, .3),
    (18.5, 'riser', .55, 0),
    (19.0, 'smack', 1.0, -.3), (19.0, 'impact', .9, -.3), (20.0, 'whoosh', .7, 0), (20.05, 'chime', .9, .2), (20.5, 'whistle', .8, .45),
    (21.2, 'coin', .7, .3),
    (22.0, 'whoosh', .75, 0), (22.0, 'clang', .85, 0), (23.0, 'hit', .8, 0), (23.6, 'hit', .7, .2), (24.3, 'shield', .7, -.2),
    (25.0, 'hit', .8, .1), (25.6, 'hit', .7, -.2), (26.0, 'alarm', .9, 0), (26.5, 'tick', .4, 0), (27.0, 'tick', .45, 0),
    (27.5, 'buzzer', .9, 0), (27.5, 'thud', .85, 0), (27.7, 'thud', .7, -.3), (27.85, 'thud', .7, .3),
    (29.0, 'harp', .8, 0), (29.5, 'pop', .5, .2), (30.2, 'idea', .85, 0), (30.5, 'smack', 1.0, -.3), (30.5, 'impact', .9, -.3),
    (30.95, 'ding', .7, 0),
    (32.0, 'whoosh', .7, 0), (32.05, 'chime', .9, .2), (32.4, 'coin', .8, .35), (32.7, 'giggle', .6, .45),
    (33.0, 'pop', .6, -.4), (33.25, 'pop', .6, 0), (33.5, 'pop', .6, .4), (34.0, 'boom', .95, 0), (34.0, 'drum', .8, 0), (35.0, 'riser', .6, 0),
    (36.0, 'pop', .7, .3), (36.1, 'blip', .6, .3), (36.5, 'tick', .5, .3), (36.75, 'tock', .5, .3), (37.0, 'tick', .5, .3),
    (37.5, 'tock', .5, .3), (38.0, 'beep', .6, 0), (38.5, 'beep', .6, 0), (38.7, 'beep_hi', .8, 0),
    (39.0, 'swipe', .7, -.5), (39.45, 'impact_big', 1.0, -.5), (39.75, 'shatter', .95, -.4), (39.95, 'pow', .9, -.4),
    (40.5, 'swipe', .7, .5), (40.95, 'impact_big', 1.0, .5), (41.25, 'shatter', .95, .4), (41.45, 'pow', .9, .4),
    (42.0, 'swipe', .7, -.5), (42.45, 'impact_big', 1.0, -.5), (42.75, 'shatter', .95, -.4), (42.95, 'pow', .9, -.4),
    (43.5, 'swipe', .7, .5), (43.95, 'impact_big', 1.0, .5), (44.25, 'shatter', 1.0, .4), (44.45, 'pow', 1.0, .4), (44.6, 'boom', .9, 0),
    (45.0, 'fanfare', 1.0, 0), (45.0, 'gong', .9, 0), (45.5, 'pop', .6, -.4), (45.75, 'pop', .6, .4), (46.0, 'pop', .6, 0),
    (47.0, 'ding', .6, .2), (48.0, 'sparkle', .6, 0),
    (49.0, 'pop', .7, 0), (49.0, 'blip', .5, 0), (51.0, 'swoosh', .6, 0), (52.0, 'tick', .45, 0), (52.25, 'tick', .45, 0),
    (52.5, 'tick', .45, 0), (53.5, 'send', .7, 0), (54.0, 'chime', .6, .2), (57.5, 'pop', .4, 0),
]
# Original in-game audio under specific shots (clip id, gain): keeps real hits / the victory sting.
ORIGINAL = dict(fight_a=.5, fight_b=.5, fight_c=.45, bvb_a=.4, overtime=.35, arrive1=.35, arrive2=.3, ko=.6,
                win=.9, prompt1=.3, prompt2=.3, pick2=.5)

# Bilingual soft subtitles (YouTube / B站 subtitle track). Not burned in: the film itself is mute-pantomime.
SRT = [
    (0, 3, '对手放话：这局要拿第一。', 'Their opponent calls it: "First place is mine."'),
    (3, 7, '结果一看，对面三星提伯斯。', 'A quick scout reveals a 3-star Tibbers.'),
    (7, 13, '正面对线，毫无悬念地输了。', 'We fight them head-on. It goes exactly as expected.'),
    (13, 19, '等等——「败者的智慧」：前两次输给玩家，可以拿走对面最强的单位。',
     'Wait. "Underdog\'s Wisdom": the first 2 losses to a player grant the enemy\'s strongest unit.'),
    (19, 22, '复制！第一头熊到账。', 'Copy! Bear #1 delivered.'),
    (22, 29, '熊打熊，拖进加时，平局收场，各扣一阵血。', 'Bear vs bear drags into overtime. A draw. Both sides bleed.'),
    (29, 33, '平局也算输？那就再偷一头。', 'A draw still counts as a loss? Then we steal another one.'),
    (33, 36, '场上现在有三头熊。', 'Three bears on the board now.'),
    (36, 45, '拇指按住圆点左右摇，一起送熊回家。', 'Put your thumb on the dot and shake to send the bear home.'),
    (45, 49, '他想拿的第一，归我了。', 'The first place he wanted? Ours now.'),
    (49, 59, '本视频由 %s 自动剪辑与发布。主页粉丝群免费领自动剪辑工具，评论「教程」看完整教程。' % EDITOR,
     'Auto-edited and published by %s. Free auto-editing tool in the fan group on my profile. Comment "教程" for the full tutorial.' % EDITOR),
]

TIMELINE = dict(
    fps=FPS, width=W, height=H, durationFrames=DURATION_FRAMES, totalBeats=TOTAL_BEATS, beatSeconds=B(1),
    song=dict(SONG, b0=B0, raw_start=_raw_beats[B0]),
    beatsOut=[round((b - _raw_beats[B0]) / SONG['atempo'], 5) for b in _raw_beats[B0:B0 + TOTAL_BEATS + 2]],
    clips=CLIPS, scenes={k: [v[0], v[1]] for k, v in SCENES.items()}, shakes=SHAKES, shakeBeats=SHAKE_BEATS,
    danmaku=DANMAKU, editor=EDITOR, channel=CHANNEL,
    fit=dict(plateW=PLATE_W, plateH=PLATE_H, plateY=PLATE_Y, cover=COVER, cropW=CROP_W, cropH=CROP_H),
)


def audio_events():
    ev = []
    for beat, name, gain, pan in SFX_EVENTS:
        ev.append(dict(t=round(B(beat), 4), kind='sfx', name=name, gain=gain, pan=pan))
    for c in CLIPS:
        if c['id'] in ORIGINAL:
            ev.append(dict(t=round(B(c['at']), 4), kind='original', clip=c['id'], src_in=c['src_in'], src_out=c['src_out'],
                           speed=c['speed'], gain=ORIGINAL[c['id']]))
    return ev


if __name__ == '__main__':
    import hashlib
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else TPL / 'src' / 'timeline.generated.json'
    out.write_text(json.dumps(TIMELINE, ensure_ascii=False, indent=1), encoding='utf8')
    out.with_name('audio.generated.json').write_text(json.dumps(audio_events(), ensure_ascii=False, indent=1), encoding='utf8')
    lines = []
    for i, (a, b, zh, en) in enumerate(SRT, 1):
        def ts(k):
            s = B(k); h = int(s // 3600); m = int(s % 3600 // 60); sec = s % 60
            return f'{h:02d}:{m:02d}:{sec:06.3f}'.replace('.', ',')
        lines.append(f'{i}\n{ts(a)} --> {ts(b)}\n{zh}\n{en}\n')
    if SONG['key'] == 'A':                          # the deliverable's subtitle track follows the default song
        DELIVER.mkdir(parents=True, exist_ok=True)
        (DELIVER / f'{TITLE}-中英字幕.srt').write_text('\n'.join(lines), encoding='utf-8-sig')
    print(f'frames {DURATION_FRAMES} = {DURATION_FRAMES / FPS:.3f}s, {len(CLIPS)} clips, {len(DANMAKU)} danmaku, '
          f'{len(SFX_EVENTS)} sfx, beat0 source {_raw_beats[B0]:.3f}s')
    for c in CLIPS:
        print(f"  {c['id']:<12} src {c['src_in']:8.3f}-{c['src_out']:8.3f} x{c['speed']:<5} beats {c['at']:>5}->{c['at'] + c['beats']:<5} "
              f"out {B(c['at']):6.3f}s +{c['dur']:.3f}s frames {c['frames']}")
