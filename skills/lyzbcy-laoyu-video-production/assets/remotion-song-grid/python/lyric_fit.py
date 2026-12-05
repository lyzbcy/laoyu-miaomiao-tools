"""Turn timed lyrics into the lyric() calls of timeline.py: one beat per unit, on the quarter-note grid.

Usage:
  python lyric_fit.py review/lyrics/timed.json                       the calls to copy into timeline.py, and a table of every unit
  python lyric_fit.py review/lyrics/timed.json --vote review/lyrics/vote.json   also set each unit against what the speech model heard
  -> review/lyrics/fit.json (the table, for the record)

timed.json is written by hand or by a script, from wherever the timing comes from (a lyrics service's per-character
timing, a forced alignment), in the clock of that source:
  {"clock": 8.425,
   "lines": [{"text": "…|…", "start": [32735, 33085, …], "en": "… | …"}, …]}
text      the line as the lyric() call will have it: phrases separated by '|'; a unit is a Chinese character or a Latin word
start     one time in ms per unit, in order
en        the other language, with as many phrases
clock     seconds added to every time to bring it onto the song file's clock: how much later the song file starts than
          the timing's zero (lyric_vote.py prints it, line by line)

What comes out is one beat per unit on the nearest quarter beat. Without --vote that is where the timing file has it.
With --vote (the speech model's hearing of the same line) a unit the model's windows agree on is put where they heard it,
and only the other units stay with the timing file, on the clock the line's own agreed units suggest (a timing file's
clock drifts from line to line by about a tenth of a second, a quarter of a beat).
A unit is marked LOOK when the timing is more than 0.06 beat from its beat, when two units fell on one beat, or when the
model and the timing disagree by a quarter beat or more: listen to those. Nothing here replaces listening.
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consts import *  # noqa: E402,F403

LOOK = 0.06                                          # beats between where the timing has a unit and its nearest quarter beat
STABLE_IQR_MS = 60                                   # speech-model windows disagreeing by less than this: a unit they agree on


def units_of(text):
    """The units of a line and the phrase each one belongs to, the way timeline.py's lyric() splits them."""
    phrases = [p.split(' ') if any(c.isascii() and c.isalpha() for c in p) else list(p.replace(' ', '')) for p in text.split('|')]
    return [u for p in phrases for u in p], [pi for pi, p in enumerate(phrases) for _ in p]


def beat_of(t):
    """The beat of a time in the song file's clock."""
    return (t - BEAT_PHASE) / BEAT_PERIOD


def snap(k):
    return math.floor(k * 4 + 0.5) / 4


def median(values):
    v = sorted(values)
    return v[len(v) // 2] if v else float('nan')


def stable(h):
    """A unit the speech model's windows agree on: it has a start, and they scatter by less than STABLE_IQR_MS."""
    return bool(h) and h.get('heard') is not None and h.get('iqr_ms') is not None and h['iqr_ms'] <= STABLE_IQR_MS


def fit(line, clock, heard=None):
    """One line: every unit on the nearest quarter beat, strictly rising; with the model's hearing, a unit its windows
    agree on goes where they heard it. Returns the row (with the units, their source and notes) and the lyric() call."""
    units, phrase = units_of(line['text'])
    starts = line['start']
    if len(starts) != len(units):
        sys.exit(f"{line['text']}: {len(units)} units but {len(starts)} start times")
    en = [p.strip() for p in line['en'].split('|')]
    if len(en) != len(set(phrase)):
        sys.exit(f"{line['text']}: {len(set(phrase))} phrases, the translation has {len(en)}")
    beats, rows = [], []
    for u, t, h in zip(units, starts + [None] * len(units), (heard or []) + [None] * len(units)):
        raw = beat_of(clock + t / 1000)            # where the timing file has it
        k, source, notes = snap(raw), 'timing', []
        if stable(h):                               # where the speech model's windows agree they heard it
            k, source = snap(beat_of(h['heard'])), 'model'
            if abs(raw - k) >= 0.25:               # the two sources a quarter beat or more apart
                notes.append(f'the timing has it at {snap(raw):g}')
        elif abs(raw - k) > LOOK:
            notes.append('loose')
        if beats and k <= beats[-1]:                # two units on one quarter beat: the later one moves on by a quarter
            k, source, notes = beats[-1] + 0.25, 'timing', notes + ['moved on']
        beats.append(k)
        rows.append(dict(unit=u, raw=round(raw, 3), beat=k, source=source, off_ms=round((raw - k) * BEAT_PERIOD * 1000),
                         note='; '.join(notes)))
    return dict(text=line['text'], units=units, beats=beats, en=line['en'], clock=clock, rows=rows), \
        f"lyric('{line['text']}', [{', '.join(f'{b:g}' for b in beats)}], '{line['en']}')"


def suggested_clock(line, heard, clock):
    """The clock a line's own units suggest: the given clock plus where the speech model heard each agreed unit minus
    where the timing file has it, over the units the model's windows agree on. None with fewer than three such units."""
    agreed = [clock + h['heard'] - h['timed'] for h in heard or [] if stable(h)]
    return round(float(median(agreed)), 3) if len(agreed) >= 3 else None


def in_order(votes, lines):
    """vote.json next to each line of timed.json, in order: lines the model skipped have no entry, a line sung twice
    has two (matching by text would set the second occurrence against the first)."""
    out, i = [], 0
    for line in lines:
        if i < len(votes) and votes[i]['text'] == line['text']:
            out.append(votes[i]['rows'])
            i += 1
        else:
            out.append(None)
    return out


def best_clock(lines, clock):
    """The clock, within a sixteenth of a beat of the one given, that puts the units closest to quarter beats."""
    step, n = 0.005, int(0.12 * BEAT_PERIOD / 0.005)   # 5 ms steps, +-0.12 beat

    def total(c):
        return sum(abs(x['raw'] - x['beat']) for line in lines for x in fit(line, c)[0]['rows'])
    return clock + min((total(clock + i * step), i * step) for i in range(-n, n + 1))[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('timed')
    ap.add_argument('--vote', help="vote.json of lyric_vote.py: a unit the model's windows agree on goes where they heard it, the others on the line's own clock")
    ap.add_argument('--fit-clock', action='store_true', help='move the clock within +-0.12 beat to the best fit (the timing file alone, all lines together)')
    a = ap.parse_args()
    src = Path(a.timed)
    data = json.loads(src.read_text('utf-8-sig'))
    lines = data['lines']
    clock = float(data.get('clock', 0))
    if a.fit_clock:
        fitted = round(best_clock(lines, clock), 3)
        print(f'clock {clock:g} s -> {fitted:g} s (the best fit within +-0.12 beat)')
        clock = fitted
    heard = in_order(json.loads(Path(a.vote).read_text('utf-8')), lines) if a.vote else [None] * len(lines)
    table, calls = [], []
    for line, h in zip(lines, heard):
        c = suggested_clock(line, h, clock)
        row, call = fit(line, clock if c is None else c, h)
        row['clock_global'] = clock
        table.append(row)
        calls.append(call)
    units = sum(len(r['units']) for r in table)
    look = sum(1 for r in table for x in r['rows'] if x['note'])
    heard_n = sum(1 for r in table for x in r['rows'] if x['source'] == 'model')
    print(f'{len(table)} lines, {units} units; clock {clock:g} s. ' + (f'{heard_n} units where the speech model\'s windows agree, '
          f'{units - heard_n} from the timing file. ' if a.vote else '') +
          f'LOOK = the timing more than {LOOK:g} beat ({LOOK * BEAT_PERIOD * 1000:.0f} ms) from its beat, two units on one beat, '
          f'or the model and the timing a quarter beat apart: {look} units')
    for r, call in zip(table, calls):
        from_timing = [x['off_ms'] for x in r['rows'] if x['source'] == 'timing']
        apart = [abs(x['off_ms']) for x in r['rows'] if x['source'] == 'model']      # how far the model's hearing is from the timing
        own = f"; this line's clock {r['clock']:g} s ({r['clock'] - clock:+.3f})" if r['clock'] != clock else ''
        grid = (f'the timing: median {median(from_timing):+d} ms off the grid, worst {max(abs(o) for o in from_timing)} ms'
                if from_timing else 'every unit from the model')
        far = f'; the model up to {max(apart)} ms from the timing' if apart else ''
        print(f"\n{r['text']}   {grid}{own}{far}")
        print('   ' + call)
        print('    ' + '  '.join(('*' if x['source'] == 'model' else '') + f"{x['unit']}{x['beat']:g}"
                                 + (f"({x['off_ms']:+d}ms)" if x['source'] == 'timing' and abs(x['off_ms']) >= 10 else '')
                                 + (f" LOOK: {x['note']}" if x['note'] else '') for x in r['rows'])
              + ("   (* where the speech model's windows agree)" if a.vote else ''))
    out = src.with_name('fit.json')
    out.write_text(json.dumps(dict(clock=clock, lines=table), ensure_ascii=False, indent=1), 'utf-8')
    print(f'\n{look} of {units} units to look at -> {out}')


if __name__ == '__main__':
    main()
