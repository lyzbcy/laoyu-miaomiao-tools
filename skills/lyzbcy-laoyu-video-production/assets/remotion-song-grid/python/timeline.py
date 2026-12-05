"""The whole cut of this episode, written in beats. This file is the single source of truth: picture, overlays,
sound effects, comments, the lyric caption and subtitles all read from it.

Clock
- The song plays once, start to finish, at one constant speed (consts.ATEMPO). Nothing is cut out and the tempo never changes.
- One beat in the film lasts BEAT_PERIOD / ATEMPO seconds (30.6 frames at 112 BPM and 1.05x). The grid is measured from
  the song's own drum onsets (python song_grid.py <song> <start> <end> prints period and phase for consts.py;
  python song_strip.py <first> <last> shows the hits under the lines by eye).
- The song itself is not placed by arithmetic: the tempo filter does not keep a straight time map, so mix.py measures
  where it put the onsets and centres them on the beat frames (single onsets still scatter about 20 ms, the filter's own).
- The film starts on a bar line (K0) and every shot, sticker, stamp, shake, flash and sound effect below is placed on
  the eighth-note grid (whole or half beat): the helpers snap what they are given, audit.py proves it.
- A hit shot starts `pre` frames before its beat and its impact frame is the frame of the beat. python hitcalib.py
  finds the start that does it for each one (the recording may drop frames, so it is measured, not assumed). The clip
  carries the wind-up and the whole shot, so `pre` may be as long as the shot needs.
- The lyric caption (optional, section E): one lyric() call per sung line, every character on the beat it is sung, on
  the quarter-note grid. python lyric_fit.py turns timed lyrics into those calls; audit.py checks them.
- The comments scroll the whole film and leave while the end card comes in: the end card is read, not watched.

Source facts of the episode go here, in source seconds, each one read from a still (python grid_still.py <t> <out.jpg>
gives a gridded half-size frame), for example:
  0.5   the opponent's board while scouting          3.3   their carry, centre (1170, 390)
  2.0   our first loss (impact frame)                6.0-7.5  four impacts, one per beat
Coordinates of things on screen are content pixels (the frame after CROP), read from the gridded stills, never guessed.

The example below is a short episode with every kind of event once. Replace the body, keep the helpers.
"""
import json
import math
from pathlib import Path

from consts import *

K0 = 0                                    # first beat of the film in the song's own count
END = 24                                  # last beat (the end card holds to the end of the film)
P_OUT = BEAT_PERIOD / ATEMPO              # seconds per beat in the film


def song_t(k):
    """Source time of beat k."""
    return BEAT_PHASE + k * BEAT_PERIOD


def out(k):
    """Film time of beat k (fractions allowed)."""
    return (k - K0) * P_OUT


def F(k):
    """Film frame of beat k."""
    return int(round(out(k) * FPS))


DURATION = F(END) + 18

SHOTS, STILLS, EVENTS, SOUNDS, DANMAKU, CUES, STICKERS, LYRICS = [], {}, [], [], [], [], {}, []
_counter = [0]


# ------------------------------------------------------------------ helpers
def still(name, t):
    STILLS[name] = t
    return name


def sticker(name, file=None):
    """A sticker: the name the events use, and its PNG file inside STICKER_DIR (default: <name>.png)."""
    STICKERS[name] = file or f'{name}.png'
    return name


def shot(id, b0, b1, src=None, hit=None, pre=4, speed=1.0, frozen=None, focus=(1170, 560), z=1.2, cam=None, tag=''):
    """One clip on screen from beat b0 to b1.

    src     source time of the first frame, played at `speed`.
    hit     source time (frame j at j/60 s) of the first frame that shows an impact; it lands exactly on beat b0.
            The clip starts `pre` frames earlier and the shot starts that much before the beat (Film.jsx), so the
            wind-up replaces the tail of the previous shot and the impact is on the beat itself. audit.py checks it.
            `pre` may be longer than a few frames: prep.py cuts the wind-up and the whole shot.
    frozen  name of a still (see still()) shown instead of video.
    focus/z camera centre and zoom; cam = [[beat, cx, cy, z], ...] overrides it with keyframes on beats.
    """
    n = F(b1) - F(b0)
    assert n > 0, id
    if hit is not None:
        assert src is None
        src = hit - pre / FPS
        lead_pre = pre
    else:
        lead_pre = 0
    keys = cam or [[b0, focus[0], focus[1], z]]
    SHOTS.append(dict(id=id, start=F(b0), end=F(b1), n=n, b0=b0, b1=b1, src=src, speed=speed, frozen=frozen,
                      hit=hit, pre=lead_pre, cam=[[float(v) for v in k] for k in keys], tag=tag))
    return id


def grid(k):
    """The eighth-note grid (whole or half beat). Everything that starts, lands or leaves sits on it."""
    return math.floor(k * 2 + 0.5) / 2


def ev(kind, beat, **kw):
    """A visual event that starts on a beat (rendered by Film.jsx; audited by audit.py)."""
    _counter[0] += 1
    if 'out' in kw:
        kw['out'] = max(grid(beat), grid(kw['out']))
    EVENTS.append(dict(kind=kind, beat=grid(beat), id=_counter[0], **kw))


def sfx(beat, name, gain=0.6, pan=0.0, lead=0.0):
    """A sound effect whose attack is on a beat. `lead` moves it earlier (for sounds that swell into the beat)."""
    SOUNDS.append(dict(beat=grid(beat), name=name, gain=gain, pan=pan, lead=lead))


def stamp(beat, text, x=960, y=420, size=150, color='#FF4D3D', rot=-10, hold=2.0, en=''):
    ev('stamp', beat, text=text, x=x, y=y, size=size, color=color, rot=rot, out=beat + hold, en=en)


def burst(beat, text, x=960, y=430, size=190, color='#FFD400', rot=-8, hold=0.9):
    ev('burst', beat, text=text, x=x, y=y, size=size, color=color, rot=rot, out=beat + hold)


def emoji(beat, glyph, x, y, size=180, out=None, anim='pop', on=None, to=None):
    """A big emoji on the canvas (x, y), or stuck to game point `on`; with `to` it travels between the two."""
    ev('emoji', beat, glyph=glyph, x=x, y=y, size=size, out=out if out is not None else beat + 2, anim=anim, on=on, to=to)


def stick(beat, name, slot='bl', h=250, out=None, rot=0.0):
    ev('sticker', beat, name=name, slot=slot, h=h, out=out if out is not None else beat + 4, rot=rot)


def label(beat, text, x=960, y=150, size=54, out=None, color='#fff7e2', en='', w=None):
    ev('label', beat, text=text, x=x, y=y, size=size, out=out if out is not None else beat + 3, color=color, en=en, w=w)


def box(beat, roi, color='#FFE08B', out=None, thick=8, r=22, dash=False):
    """Highlight frame around a content rectangle [x, y, w, h] (follows the camera)."""
    ev('box', beat, roi=list(roi), color=color, out=out if out is not None else beat + 2, thick=thick, r=r, dash=dash)


def detail(beat, name, roi, rect, out=None, stroke='#ffe6a3'):
    """Magnified crop [x, y, w, h] of a still, shown in a glass frame at canvas rect [left, top, width]."""
    ev('detail', beat, still=name, roi=list(roi), rect=list(rect), out=out if out is not None else beat + 2, stroke=stroke)


def shake(beat, amp=16, dur=0.6):
    ev('shake', beat, amp=amp, out=beat + dur)


def flash(beat, peak=0.5, color='#ffffff', dur=0.16):
    ev('flash', beat, peak=peak, color=color, out=beat + dur)


def punch(beat, amount=0.12):
    ev('punch', beat, amount=amount, out=beat + 0.4)


def danmaku(beat, text, size='m', color='w'):
    DANMAKU.append(dict(beat=grid(beat), text=text, size=size, color=color))


def cue(beat, text, en):
    """Optional bilingual subtitle line (shown from this beat to the next cue)."""
    CUES.append(dict(beat=grid(beat), zh=text, en=en))


def snap4(k):
    """The quarter-note grid. A sung character may sit between the half beats, and so may the end of its line."""
    return math.floor(k * 4 + 0.5) / 4


def latin(text):
    return any(c.isascii() and c.isalpha() for c in text)


def lyric(text, beats, en, key=(), emoji=None, hold=2.5):
    """One sung line of the caption (drawn by lyrics.jsx). It comes in with its first unit and leaves after its last
    one: half a beat later at least, `hold` beats later at most, and never later than the next line.

    text   the line as sung, phrases separated by '|'. A unit is a Chinese character or a Latin word.
    beats  one per unit: the beat it is sung on (quarter-note grid). None = spread evenly between its known neighbours.
    en     the other language, as many phrases (' | ' between them); each phrase appears with the first unit of its phrase.
    key    the units that are stressed (bigger, with a highlighter behind them).
    emoji  {unit: glyph}: a glyph that floats up from that unit on its beat.
    """
    phrases = [p.split(' ') if latin(p) else list(p.replace(' ', '')) for p in text.split('|')]
    units = [u for p in phrases for u in p]
    bs = list(beats)
    known = [i for i, b in enumerate(bs) if b is not None]
    for a, b in zip(known, known[1:]):                      # the unknown ones: evenly between the known ones, on the grid
        for i in range(a + 1, b):
            bs[i] = math.floor((bs[a] + (bs[b] - bs[a]) * (i - a) / (b - a)) * 4 + 0.5) / 4
    assert len(bs) == len(units) and all(b is not None for b in bs), (text, bs)
    assert all(a < b for a, b in zip(bs, bs[1:])), (text, bs)
    assert all(abs(b * 4 - round(b * 4)) < 1e-6 for b in bs), (text, bs)
    other = [t.strip() for t in en.split('|')]
    assert len(other) == len(phrases), (text, en)
    assert all(0 <= i < len(units) for i in list(key) + list(emoji or {})), (text, key, emoji)
    LYRICS.append(dict(text=text, units=units, phrase=[pi for pi, p in enumerate(phrases) for _ in p], beats=bs,
                       en=other, key=list(key), emoji=emoji or {}, hold=hold, other=' | '.join(other)))


# ------------------------------------------------------------------ geometry, read from gridded stills
TARGET = (1170, 540)            # something worth pointing at, in content pixels
PANEL = [1790, 78, 520, 150]    # a HUD element worth magnifying

S_PEEK, S_SMUG, S_CHEER, S_WAVE = sticker('peek'), sticker('smug'), sticker('cheer'), sticker('wave')

# ------------------------------------------------------------------ A. cold open (0-4): what is on the table
shot('wide', 0, 2, src=0.5, cam=[[0, 1170, 600, 1.2], [2, 1130, 480, 1.45]])
shot('hit_a', 2, 4, hit=2.0, pre=4, focus=TARGET, z=2.2, tag='slam')
stick(0, S_PEEK, 'bl', 230, out=1.5); sfx(0, 'whoosh', .6); sfx(0, 'pop', .5)
burst(2, '砰！', 960, 440, 200, '#FFD400', -10)
shake(2, 20, .55); flash(2, .45); punch(2, .16)
sfx(2, 'impact_big', .95); sfx(2, 'smack', .8)
danmaku(2.5, '来了来了')
cue(0, '先看一眼场面。', 'A look at the board first.')

# ------------------------------------------------------------------ B. the turn (4-12): a loss that pays
shot('loss', 4, 6, src=3.0, focus=(1170, 560), z=1.22)
shot('panel', 6, 9, frozen=still('panel', 3.5), focus=(2000, 330), z=1.8)
shot('reveal', 9, 12, src=4.2, cam=[[9, 1170, 560, 1.25], [12, 1210, 480, 2.2]])
stamp(4, '输了', 960, 470, 170, '#FF4D3D', -12, 1.5, 'LOST'); sfx(4, 'buzzer', .7); shake(4, 12, .5); punch(4, .1)
stick(4.5, S_SMUG, 'br', 250, out=6); sfx(4.5, 'giggle', .65)
label(6, '看到啥 · 拿到啥', 960, 150, 60, out=9, en='WHAT YOU SEE IS WHAT YOU GET'); sfx(6, 'ding', .7)
detail(7, 'panel', PANEL, [680, 96, 560]); sfx(7, 'ding', .6)
box(10, [1000, 300, 400, 400], '#FFE08B', out=12); sfx(10, 'ding', .75)
emoji(10.5, '👀', 0, 0, 120, out=12, on=[1200, 500]); sfx(10.5, 'blip', .45)
cue(4, '这一场，输了。', 'We lose this one.')
cue(6, '打输了，反而拿到东西。', 'Losing pays this time.')

# ------------------------------------------------------------------ C. four hits on four beats (12-16): the thumb interaction
for i in range(4):
    shot(f'slam{i + 1}', 12 + i, 13 + i, hit=6.0 + i * 0.5, pre=4, focus=TARGET, z=2.4, tag='slam')
    burst(12 + i, '怦！', 960, 440, 200, '#FFD400', -10 if i % 2 == 0 else 9)
    shake(12 + i, 20, .55); flash(12 + i, .45); punch(12 + i, .16)
    sfx(12 + i, 'impact_big', .95); sfx(12 + i, 'smack', .8)
danmaku(14, '这波稳了')
cue(12, '横握手机，拇指跟着轮廓练四拍，再跟着四下推。', 'Hold sideways, thumb on the outline: four practice beats, four pushes.')

# ------------------------------------------------------------------ D. result and end card (16-24)
shot('result', 16, 20, src=8.5, cam=[[16, 1170, 560, 1.25], [20, 1170, 560, 1.45]])
stamp(16, '第 1 名', 960, 300, 170, '#FFE08B', -8, 3, 'FIRST PLACE'); sfx(16, 'fanfare', .95); flash(16, .35, '#fff6d0')
ev('confetti', 16, out=22.0); sfx(16, 'gong', .9)
stick(16.5, S_CHEER, 'bl', 250, out=19.5); sfx(16.5, 'pop', .6)
stick(18, S_SMUG, 'br', 250, out=19.5); sfx(18, 'giggle', .7)
shot('endcard', 20, END + 1, frozen=still('podium', 8.0), focus=(1170, 560), z=1.3, tag='endcard')
ev('endcard', 20, out=float(END) + 1, title=('<标题一>', '<标题二>'), badge='🏆 第 1 名',
   chips=('主页粉丝群 · 免费领工具', '评论「教程」'))
sfx(20, 'chime', .8); punch(20, .1)
sfx(21, 'pop', .6); sfx(22, 'pop', .6); sfx(23, 'ding', .7)
stick(23.5, S_WAVE, 'bl', 260, out=END + 1, rot=-6)
cue(16, '第一名。', 'First place.')

# ------------------------------------------------------------------ E. the lyric caption (optional): every character on the beat it is sung
# One call per sung line; the text here is placeholder, not a song. Use the official lyrics of the song, time them with
# python lyric_fit.py, and keep both in the project: lyrics and their timing file never go into the skill.
# Without this section (or with it empty) the caption draws nothing.
lyric('第一句|示例歌词', [6, 6.5, 7, 7.5, 7.75, 8.5, 9], 'First phrase | example line', key=(2, 6), emoji={6: '💡'})
lyric('Words|on|the beat', [12, 13, 13.5, 14], '每个字 | 都 | 在拍点上', key=(2,), emoji={2: '👀'})

# the tally top right (counts the `tick` events), and the thumb interaction over section C
ev('counter', 4.5, out=16.0, label='拿到', glyph='🐻')
ev('tick', 10, side='me', value=1)
GRIP = dict(start=F(8), practice=[F(k) for k in (8.5, 9.5, 10.5, 11.5)], ready=F(11.6),
            hits=[F(k) for k in (12, 13, 14, 15)], fastFrom=2, release=F(15.55), end=F(16),
            poster=still('board', 0.5))         # the blurred still behind the pushed-up footage


# ------------------------------------------------------------------ export
def camera_at(shot_, beat):
    keys = shot_['cam']
    if beat <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys, keys[1:]):
        if beat <= b[0]:
            p = (beat - a[0]) / (b[0] - a[0])
            p = 1 - (1 - p) ** 3                       # fast out of the key beat, settles before the next
            return [a[i] + (b[i] - a[i]) * p for i in (1, 2, 3)]
    return keys[-1][1:]


def song_span():
    """Source seconds of the song the film uses: one unbroken stretch at one speed."""
    return song_t(K0), song_t(END)


def danmaku_lanes():
    """Lay the comments out like a real comment layer: fixed scroll time, never catching up in a lane."""
    lanes, out_list = [], []
    for d in DANMAKU:
        size = {'s': 32, 'm': 38, 'big': 46}[d['size']]
        width = size * (sum(1.0 if ord(c) > 0x2e80 else 0.56 for c in d['text']) + 0.3)
        dur = 8.4                                   # a comment crosses the screen in a fixed time, long ones move faster
        t0, v = out(d['beat']), (W + width) / dur
        chosen = None
        for lane in range(11):
            prev = lanes[lane] if lane < len(lanes) else None
            if prev:
                p0, pw, pv = prev
                age = t0 - p0
                gap = pv * age - pw                 # space between the earlier comment's end and this one's start
                leaves = (W + pw) / pv - age        # time until the earlier one is gone
                if gap < 60 or (v > pv and gap - (v - pv) * max(leaves, 0) < 60):
                    continue
            chosen = lane
            break
        if chosen is None:
            continue
        while chosen >= len(lanes):
            lanes.append(None)
        lanes[chosen] = (t0, width, v)
        out_list.append(dict(t=round(t0, 4), dur=dur, w=round(width), y=232 + chosen * 46, size=size, text=d['text'],
                             color={'w': '#ffffff', 'b': '#7fdcff', 'p': '#ffa6d5', 'y': '#ffe58a'}[d['color']]))
    return out_list


def lyric_rows():
    """The caption lines as the renderer and audit.py read them, each with the beat it leaves at (the last line: with
    the end card, like the comments)."""
    rows = []
    for i, l in enumerate(LYRICS):
        last = l['beats'][-1]
        nxt = LYRICS[i + 1]['beats'][0] if i + 1 < len(LYRICS) else next((e['beat'] for e in EVENTS if e['kind'] == 'endcard'), float(END))
        rows.append(dict(l, out=max(snap4(last + 0.5), min(snap4(nxt), snap4(last + l['hold'])))))
    return rows


def export():
    SHOTS.sort(key=lambda s: s['start'])
    # every frame has footage, except inside a full-frame number that stands in for it
    full = [(F(e['beat']), F(e['out'])) for e in EVENTS if e['kind'] in ('faceoff',)]
    for a, b in zip(SHOTS, SHOTS[1:]):
        if a['end'] != b['start']:
            assert any(g0 <= a['end'] and b['start'] <= g1 for g0, g1 in full), (a['id'], a['end'], b['id'], b['start'])
    clips = []
    for s in SHOTS:
        if s['frozen'] is not None:
            continue
        clips.append(dict(id=s['id'], start=s['start'], end=s['end'], src=s['src'], speed=s['speed'], pre=s['pre'],
                          src_file=f"clips/{s['id']}.mp4"))
    timeline = dict(fps=FPS, width=W, height=H, durationFrames=DURATION, cropW=CROP_W, cropH=CROP_H,
                    beat0=out(0), beatPeriod=P_OUT, endBeat=END,
                    shots=[dict(id=s['id'], start=s['start'], end=s['end'], b0=s['b0'], b1=s['b1'], frozen=s['frozen'], hit=s['hit'],
                                cam=s['cam'], pre=s['pre'], tag=s['tag']) for s in SHOTS],
                    events=sorted(EVENTS, key=lambda e: e['beat']),
                    danmaku=danmaku_lanes(), lyrics=lyric_rows(), grip=GRIP, editor=EDITOR, channel=CHANNEL,
                    stickers=STICKERS, stills=dict(STILLS), collection=COLLECTION, promo=PROMO.format(editor=EDITOR))
    sounds = [dict(t=round(out(s['beat']) - s['lead'], 5), name=s['name'], gain=s['gain'], pan=s['pan'], beat=s['beat']) for s in SOUNDS]
    return timeline, sounds, clips


def write():
    root = Path(__file__).resolve().parent
    timeline, sounds, clips = export()
    (root / 'src').mkdir(exist_ok=True)
    (root / 'src' / 'timeline.generated.json').write_text(json.dumps(timeline, ensure_ascii=False), 'utf-8')
    (root / 'src' / 'audio.generated.json').write_text(json.dumps(sounds), 'utf-8')
    # subtitle file: one bilingual line per cue
    def ts(k):
        ms = round(out(k) * 1000)
        return f'{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}'
    lines = []
    for i, c in enumerate(CUES):
        end = CUES[i + 1]['beat'] if i + 1 < len(CUES) else float(END)
        lines.append(f"{i + 1}\n{ts(c['beat'])} --> {ts(end)}\n{c['zh']}\n{c['en']}")
    (root / 'out').mkdir(exist_ok=True)
    (root / 'out' / 'subtitles.srt').write_text('\n\n'.join(lines) + '\n', 'utf-8-sig')
    print(f'{len(SHOTS)} shots, {len(clips)} clips, {len(EVENTS)} events, {len(SOUNDS)} sounds, '
          f'{len(timeline["danmaku"])} danmaku, {len(LYRICS)} lyric lines, {DURATION} frames = {DURATION / FPS:.2f}s')


if __name__ == '__main__':
    write()
