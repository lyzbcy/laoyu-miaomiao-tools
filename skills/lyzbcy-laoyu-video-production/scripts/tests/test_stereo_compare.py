"""stereo_compare.py on two made-up edits: the film that comes out is 1440x1920 at 60 fps, each edit sits in its own
panel, and each edit's sound goes to its own ear.

    python test_stereo_compare.py
The two edits are 12 frames long. The top one is a red picture with 440 Hz on its left channel and 660 Hz on its right;
the bottom one is a blue picture with 880 Hz and 1320 Hz. In the film made from them the upper panel is red and the
lower one blue; the film's left channel holds the top edit's two tones and none of the bottom edit's, the right
channel the other way round (both tones of an edit at half amplitude: its two channels are averaged). Two edits one
frame apart are composed all the same, as long as the shorter one, also when a container such as mkv carries no frame
count. A source edit of another size, two edits further apart, a run without --aligned, an output that exists already
and an empty label each stop with their message and write nothing. Needs ffmpeg, ffprobe, numpy, Pillow and the Windows
fonts the backdrop uses.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'assets' / 'remotion-song-grid' / 'python' / 'stereo_compare.py'
FRAMES = 12
LABEL = 'Narrative cut'
needs = shutil.which('ffmpeg') and shutil.which('ffprobe') and Path('C:/Windows/Fonts/seguisb.ttf').is_file()
try:
    import numpy as np
    import PIL
except ImportError:
    needs = False


def make_edit(path, colour, tones, frames=FRAMES, size='1920x1080'):
    """An edit of `frames` frames: one flat colour, a sine tone of its own on each channel."""
    inputs = [x for hz in tones for x in ('-f', 'lavfi', '-i', f'sine=frequency={hz}:sample_rate=48000:duration=1')]
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-y', *inputs, '-f', 'lavfi', '-i', f'color=c={colour}:s={size}:r=60:d=1',
                    '-filter_complex', '[0:a][1:a]join=inputs=2:channel_layout=stereo[a]', '-map', '2:v', '-map', '[a]',
                    '-frames:v', str(frames), '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
                    str(path)], check=True)


def compare(top, bottom, output, *flags, label=LABEL):
    return subprocess.run([sys.executable, str(SCRIPT), '--top', str(top), '--bottom', str(bottom), '--top-label', label,
                           '--bottom-label', label, '--output', str(output), *flags],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)]))


@unittest.skipUnless(needs, 'needs ffmpeg, ffprobe, numpy, Pillow and the Windows fonts')
class StereoCompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.folder = Path(cls.tmp.name)
        cls.top, cls.bottom, cls.film = (cls.folder / n for n in ('top.mp4', 'bottom.mp4', 'film.mp4'))
        make_edit(cls.top, 'red', (440, 660))
        make_edit(cls.bottom, 'blue', (880, 1320))
        cls.r = compare(cls.top, cls.bottom, cls.film, '--aligned')

    def test_the_film_is_3_to_4_with_each_edit_in_its_own_panel(self):
        self.assertEqual(self.r.returncode, 0, self.r.stderr[-600:])
        streams = probe(self.film)['streams']
        video = next(s for s in streams if s['codec_type'] == 'video')
        audio = next(s for s in streams if s['codec_type'] == 'audio')
        self.assertEqual((video['width'], video['height'], video['avg_frame_rate'], audio['channels']), (1440, 1920, '60/1', 2))
        raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-ss', '0.1', '-i', str(self.film), '-frames:v', '1', '-f', 'rawvideo',
                                       '-pix_fmt', 'rgb24', '-'])
        frame = np.frombuffer(raw, np.uint8).reshape(1920, 1440, 3).astype(float)
        upper = frame[340:680, 200:1200].mean((0, 1))                   # inside the upper panel
        lower = frame[1300:1640, 200:1200].mean((0, 1))                # inside the lower one
        self.assertTrue(upper[0] > 200 and upper[1] < 60 and upper[2] < 60, upper)       # the red edit on top
        self.assertTrue(lower[2] > 170 and lower[0] < 60 and lower[1] < 60, lower)       # the blue one underneath

    def test_each_edit_keeps_its_own_sound_in_its_own_ear(self):
        raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(self.film), '-vn', '-f', 'f32le', '-ac', '2', '-ar', '48000', '-'])
        sound = np.frombuffer(raw, '<f4').reshape(-1, 2)[:9600]          # the 0.2 s of the edits; what the encoder padded is left out
        n = len(sound)
        self.assertGreaterEqual(n, 8000, sound.shape)                   # the encoder keeps whole AAC frames: a little shorter
        hz = np.fft.rfftfreq(n, 1 / 48000)
        share = [(lambda p: p / p.sum())(np.abs(np.fft.rfft(sound[:, c] * np.hanning(n))) ** 2) for c in (0, 1)]
        for channel, own, other in ((0, (440, 660), (880, 1320)), (1, (880, 1320), (440, 660))):
            for f in own:
                self.assertGreater(share[channel][np.abs(hz - f) < 12].sum(), 0.3, (channel, f))      # both tones of its edit
            for f in other:
                self.assertLess(share[channel][np.abs(hz - f) < 12].sum(), 0.001, (channel, f))      # none of the other one's

    def test_a_source_edit_of_another_size_is_refused(self):
        small = self.folder / 'small.mp4'
        make_edit(small, 'red', (440, 660), size='1280x720')
        self.assertStopped((small, self.bottom), 'Use 1920x1080 60fps stereo source edits')

    def test_two_edits_one_frame_apart_are_composed_to_the_shorter_one(self):
        # the documented tolerance is one frame; 13 frames read as 0.216667 s used to count as more than one frame past 0.2 s
        longer, film = self.folder / 'one-frame-longer.mp4', self.folder / 'film-one-frame.mp4'
        make_edit(longer, 'blue', (880, 1320), frames=FRAMES + 1)
        r = compare(self.top, longer, film, '--aligned')
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        self.assertEqual(int(next(s for s in probe(film)['streams'] if s['codec_type'] == 'video')['nb_frames']), FRAMES)

    def test_an_edit_whose_container_carries_no_frame_count_is_measured_by_decoding(self):
        # mkv and flv: ffprobe prints N/A for the frame count and for the stream duration
        one, two, film = self.folder / 'one-frame-longer.mkv', self.folder / 'two-frames-longer.mkv', self.folder / 'film-from-mkv.mp4'
        make_edit(one, 'blue', (880, 1320), frames=FRAMES + 1)
        make_edit(two, 'blue', (880, 1320), frames=FRAMES + 2)
        r = compare(self.top, one, film, '--aligned')
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        self.assertEqual(int(next(s for s in probe(film)['streams'] if s['codec_type'] == 'video')['nb_frames']), FRAMES)
        self.assertStopped((self.top, two), 'Align the complete video durations and music first')

    def test_two_edits_of_different_lengths_are_refused(self):
        longer = self.folder / 'longer.mp4'
        make_edit(longer, 'blue', (880, 1320), frames=FRAMES + 2)
        self.assertStopped((self.top, longer), 'Align the complete video durations and music first')

    def test_a_run_without_the_alignment_flag_is_refused(self):
        self.assertStopped((self.top, self.bottom), 'Measure the music alignment first, then pass --aligned')

    def test_an_existing_output_and_an_empty_label_are_refused(self):
        output = self.folder / 'exists.mp4'
        output.write_bytes(b'')
        r = compare(self.top, self.bottom, output, '--aligned')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Output already exists; choose a new path', r.stderr)
        self.assertEqual(output.read_bytes(), b'')
        self.assertStopped((self.top, self.bottom), 'Model label is empty or too long', '--aligned', label=' ')

    def assertStopped(self, sources, message, *flags, output=None, label=LABEL):
        output = output or self.folder / f'stopped-{len(list(self.folder.iterdir()))}.mp4'
        r = compare(*sources, output, *flags, label=label)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(message, r.stderr)
        self.assertFalse(output.exists(), str(output))


if __name__ == '__main__':
    unittest.main()
