"""The tempo tool of the song-grid template against click tracks of a known tempo.

A measuring tool is itself something to test. One that answers the same tempo for every input, or whose residual is
exactly zero, looks precise and is broken; docs/delivery.md asks for a known answer before any measurement is trusted.
The click tracks are made here (numpy, the wave module and ffmpeg), so the answer is known before the tool runs, and
so are two inputs that have no beat at all: silence and white noise.
"""
import shutil
import tempfile
import types
import unittest
import wave
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None

SKILL = Path(__file__).resolve().parents[2]
SONG_GRID = SKILL / 'assets' / 'remotion-song-grid' / 'python' / 'song_grid.py'
SR, SECS, FIRST_CLICK = 22050, 14, 0.25
INSIDE = (84, 100, 118, 143)                 # inside the 80-150 BPM the tool searches on its own
START, END = 2.0, 12.0                       # ten seconds: the 60 BPM track still has ten beats in it
NOISE_SEEDS = (7, 8, 9)
needs = np is not None and shutil.which('ffmpeg')   # the tool reads audio through ffmpeg

song_grid = types.ModuleType('song_grid')   # run as a script it would measure sys.argv; executed here it only defines
song_grid.__file__ = str(SONG_GRID)
exec(compile(SONG_GRID.read_text(encoding='utf8'), str(SONG_GRID), 'exec'), song_grid.__dict__)
# compiled from the text on purpose: importing the file would write a .pyc into the template, which must ship without one


def write_wav(path, x):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype('<i2').tobytes())


def clicks(bpm):
    """A click on every beat from FIRST_CLICK on, over a quiet sustained tone (the way smoke_song_grid.py makes its song)."""
    x = 0.05 * np.sin(2 * np.pi * 220 * np.arange(SR * SECS) / SR)
    n = int(0.04 * SR)
    click = 0.5 * np.sin(2 * np.pi * 1000 * np.arange(n) / SR) * np.exp(-np.arange(n) / SR * 90)
    for beat in FIRST_CLICK + np.arange(int((SECS - FIRST_CLICK) * bpm / 60)) * 60 / bpm:
        i = int(round(beat * SR))
        x[i:i + n] += click
    return x


def distance_to_the_grid(phase, period, t):
    return min(abs(phase - t) % period, (t - phase) % period)


def measured(path, bpm=None):
    """What the tool answered, or why it did not. A stop and a crash both come back as text: the test that expected an
    answer (or a stop) then reports it, instead of every test failing inside the fixture."""
    try:
        return song_grid.measure(path, START, END, bpm=bpm)
    except SystemExit as stop:               # the tool stops and says why instead of answering
        return str(stop)
    except Exception as broken:
        return f'{type(broken).__name__}: {broken}'


@unittest.skipUnless(needs, 'needs ffmpeg and numpy')
class TempoKnownAnswer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.tracks = {bpm: Path(cls.tmp.name) / f'clicks-{bpm}.wav' for bpm in INSIDE + (60,)}
        for bpm, path in cls.tracks.items():
            write_wav(path, clicks(bpm))
        cls.without = {bpm: measured(path) for bpm, path in cls.tracks.items()}   # each track once: measuring is slow
        cls.sixty_given = measured(cls.tracks[60], bpm=60)
        silence = Path(cls.tmp.name) / 'silence.wav'
        write_wav(silence, np.zeros(SR * SECS))
        cls.silence = measured(silence)
        cls.noise = []
        for seed in NOISE_SEEDS:
            path = Path(cls.tmp.name) / f'noise-{seed}.wav'
            write_wav(path, np.random.default_rng(seed).uniform(-0.3, 0.3, SR * SECS))
            cls.noise.append(measured(path))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def click_tracks(self):
        """What the tool answered for the click tracks inside its range: each must be the answer for its own tempo."""
        answers = []
        for bpm in INSIDE:
            m = self.without[bpm]
            self.assertNotIsInstance(m, str, m)
            self.assertLess(abs(60 / m['period'] - bpm), 0.02, bpm)
            self.assertLess(distance_to_the_grid(m['phase'], m['period'], FIRST_CLICK), 0.003, bpm)
            self.assertLess(m['tight'], 2.0, bpm)               # 0 to 1 ms when this was written
            self.assertGreater(m['sharp'], 20.0, bpm)           # 47 to 50 when this was written
            answers.append(m)
        return answers

    def test_click_tracks_inside_the_search_range_measure_their_tempo_and_phase(self):
        """Four tracks of four tempos, each measured as its own: a tool that answers one number for every input fails here."""
        self.click_tracks()

    def test_a_tempo_outside_the_range_stops_until_it_is_given(self):
        self.assertIsInstance(self.without[60], str)            # 60 BPM: a window alone cannot tell a beat from its double
        m = self.sixty_given
        self.assertNotIsInstance(m, str, m)
        self.assertLess(abs(60 / m['period'] - 60), 0.02)
        self.assertLess(distance_to_the_grid(m['phase'], m['period'], FIRST_CLICK), 0.003)

    def test_something_without_a_beat_is_never_reported_as_solid(self):
        """Silence stops the tool. White noise does not: it answers, with every beat counted as clear (21 of 21 when
        this was written). What gives it away is the folded onset profile (flat: a sharpness near 2 where the click
        tracks have 47 to 50) and onsets scattered by more than 20 ms (click tracks: at most 1 ms)."""
        self.assertIsInstance(self.silence, str)
        click_sharpness = min(m['sharp'] for m in self.click_tracks())
        answered = [m for m in self.noise if not isinstance(m, str)]
        self.assertTrue(answered, 'the tool stopped on every noise track: fine, but then this test says nothing any more')
        for m in answered:
            self.assertLess(m['sharp'], click_sharpness / 10)
            self.assertGreater(m['tight'], 20.0)


if __name__ == '__main__':
    unittest.main()
