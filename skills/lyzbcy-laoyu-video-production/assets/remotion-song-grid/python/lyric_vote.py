"""Hear every sung line in the song with the local speech model, to check the timed lyrics against the record.

One transcription of a line puts its characters a few hundred ms apart from run to run. So each line is transcribed
again from windows that start earlier or later (the line itself is the prompt), a unit's start is read only from the
windows in which the model heard the whole line in order, and what is kept is the median over those windows and how far
they disagree. A unit the windows agree on to a few tens of ms is where they put it; one they scatter over is not known.
What this settles is where each line starts (so the clock of a timing file, see lyric_fit.py) and most of its units; it
does not settle a unit to a quarter of a beat, and it does not replace listening.

Usage: python lyric_vote.py review/lyrics/timed.json --model <model dir> [--last-beat 232]
    -> review/lyrics/vote.json, and one line per sung line: each unit's start as heard, and the clock the line suggests
    python lyric_fit.py review/lyrics/timed.json --vote review/lyrics/vote.json      then sets the timing against it
Needs faster-whisper and an existing model directory (the small model is enough); nothing is downloaded, and without a
model directory the tool says so and exits. Chinese lines only (the model is told the language); other lines are skipped.
The model takes memory: run it alone, never next to a render.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consts import *  # noqa: E402,F403

PAD, STEP, EARLY = 2.0, 0.3, 1.5     # a window is the line plus PAD seconds; windows every STEP seconds, the first EARLY seconds early
STABLE_MS = 60                       # windows disagreeing by less than this: a unit they agree on
DEFAULT_MODEL = Path.home() / '.cache' / 'huggingface' / 'hub' / 'models--Systran--faster-whisper-small' / 'snapshots'


def is_cjk(text):
    return bool(text) and all(0x4e00 <= ord(c) <= 0x9fff for c in text)


def heard_chars(words, offset):
    """The Chinese characters the model heard in a window, each with its start in the song file's clock: a word of several
    characters is spread evenly over the word's span."""
    out = []
    for w in words or []:
        chars = [c for c in w.word if 0x4e00 <= ord(c) <= 0x9fff]
        out += [(c, offset + w.start + i * (w.end - w.start) / len(chars)) for i, c in enumerate(chars)]
    return out


def vote_line(model, pcm, units, start, dur):
    """Transcribe one line from every window; per unit, the start times the windows agreed on."""
    votes = [[] for _ in units]
    used = 0
    for offset in np.arange(-EARLY, 0.01, STEP):
        a = start + offset
        if a < 0:
            continue
        clip = pcm[int(a * 16000):int((a + dur + PAD) * 16000)].copy()
        try:                                   # on a machine near its memory limit a window can fail to allocate: that window is lost, not the run
            segments, _ = model.transcribe(clip, language='zh', beam_size=3, word_timestamps=True, temperature=0.0,
                                           condition_on_previous_text=False, vad_filter=False, initial_prompt=' '.join(units))
        except RuntimeError as e:
            print(f'   (the window at {a:.2f} s failed: {e})', flush=True)
            continue
        heard = []
        for s in segments:
            heard += heard_chars(s.words, a)
        text = ''.join(units)
        i = ''.join(h[0] for h in heard).find(text)
        if i < 0:
            continue                           # only the windows in which the whole line was heard, in order
        used += 1
        for k, h in enumerate(heard[i:i + len(text)]):
            votes[k].append(h[1])
    return votes, used


def shown(r):
    """One unit of the table: the character, the beat the model puts it on, and how far the windows disagree."""
    if r['beat'] is None:
        return f"{r['unit']}{'?' * (not r['n'])}"
    return f"{r['unit']}{r['beat']:.2f}" + ('' if r['iqr_ms'] is None else f"±{r['iqr_ms']}")


def find_model(folder):
    """The model directory: the one given, or the first snapshot inside the small model's usual cache place."""
    if folder.is_dir() and not (folder / 'model.bin').is_file():
        return next((p for p in sorted(folder.iterdir()) if (p / 'model.bin').is_file()), folder)
    return folder


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('timed')
    ap.add_argument('--model', default=str(DEFAULT_MODEL), help="an existing faster-whisper model directory (default: the small model's cache place)")
    ap.add_argument('--last-beat', type=float, default=None, help='skip lines that start after this beat of the song')
    ap.add_argument('--threads', type=int, default=4)
    a = ap.parse_args()
    model_dir = find_model(Path(a.model))
    if not (model_dir / 'model.bin').is_file():
        sys.exit(f'no speech model in {model_dir}: pass --model <an existing faster-whisper model directory>. Nothing is downloaded.')
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit('faster-whisper is not installed; this cross-check is optional, a caption can be timed without it')
    data = json.loads(Path(a.timed).read_text('utf-8-sig'))
    clock = float(data.get('clock', 0))
    model = WhisperModel(str(model_dir), device='cpu', compute_type='int8', cpu_threads=a.threads, local_files_only=True)
    pcm = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(BGM_DIR / SONG_FILE), '-vn', '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'],
                                       capture_output=True, check=True).stdout, '<f4')
    table, clocks = [], []
    for line in data['lines']:
        units = [c for c in line['text'] if is_cjk(c)]
        starts = line['start']
        if not is_cjk(line['text'].replace('|', '')) or len(starts) != len(units):
            print(f"{line['text']}: skipped (not a line of Chinese characters with one start each)")
            continue
        start = clock + starts[0] / 1000
        if a.last_beat is not None and (start - BEAT_PHASE) / BEAT_PERIOD > a.last_beat:
            continue
        votes, used = vote_line(model, pcm, units, start, (starts[-1] - starts[0]) / 1000 + 0.5)
        rows = []
        for u, t, v in zip(units, starts, votes):
            med = float(np.median(v)) if v else None
            spread = float(np.percentile(v, 75) - np.percentile(v, 25)) if len(v) >= 4 else None
            rows.append(dict(unit=u, timed=round(start - starts[0] / 1000 + t / 1000, 3), heard=None if med is None else round(med, 3), n=len(v),
                             iqr_ms=None if spread is None else round(spread * 1000),
                             beat=None if med is None else round((med - BEAT_PHASE) / BEAT_PERIOD, 3)))
        agreed = [r['heard'] - (r['timed'] - clock) for r in rows if r['heard'] is not None and r['iqr_ms'] is not None and r['iqr_ms'] <= STABLE_MS]
        line_clock = float(np.median(agreed)) if agreed else None    # heard (song clock) minus the timing's own time
        if line_clock is not None:
            clocks.append(line_clock)
        table.append(dict(text=line['text'], windows=used, clock=line_clock, rows=rows))
        print(f"{line['text']}   ({used} windows heard the whole line; clock {clock:g} s, "
              f"{'this line says ' + format(line_clock, '.3f') + ' s' if line_clock is not None else 'no clock from it'})", flush=True)
        print('    ' + '  '.join(shown(r) for r in rows), flush=True)
    out = Path(a.timed).with_name('vote.json')
    out.write_text(json.dumps(table, ensure_ascii=False, indent=1), 'utf-8')
    if clocks:
        print(f'clock by line: {min(clocks):.3f} to {max(clocks):.3f} s, median {float(np.median(clocks)):.3f} s')
    print(f'-> {out}')


if __name__ == '__main__':
    main()
