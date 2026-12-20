"""Synthetic FFmpeg fixtures only."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_tail import compare


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class TailTests(unittest.TestCase):
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.root = Path(cache.name)
        self.before = self.clip('before')

    def clip(self, name, change=8, tone=440, frames=8):
        out = self.root / (name + '.mkv')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                        f'color=black:size=32x32:rate=8:duration={frames/8},'
                        f"drawbox=color=red:t=fill:enable='gte(n,{change})'",
                        '-f', 'lavfi', '-i', f'sine=f={tone}:d=1',
                        '-c:v', 'ffv1', '-c:a', 'pcm_s16le', str(out)], check=True)
        return out

    def test_tail(self):
        result = compare(self.before, self.clip('tail', 6), start=6)
        self.assertEqual(result['decoded_prefix_frames'], 6)
        self.assertIsNone(result['bridge_for_review'])

    def test_bridge_must_be_explicit(self):
        after = self.clip('bridge', 5)
        with self.assertRaisesRegex(ValueError, 'frame 5'):
            compare(self.before, after, start=6)
        self.assertEqual(compare(self.before, after, start=6, prefix=5)['bridge_for_review'], [5, 6])

    def test_wrong_audio(self):
        with self.assertRaisesRegex(ValueError, 'Audio'):
            compare(self.before, self.clip('audio', 6, 880), start=6)

    def test_duration_and_boundaries(self):
        with self.assertRaises(ValueError):
            compare(self.before, self.clip('short', 6, frames=7), start=6)
        for start, prefix in [(6, 7), (0, None), (6, -1), (8, 8), (6, True)]:
            with self.subTest(start=start, prefix=prefix), self.assertRaises(ValueError):
                compare(self.before, self.before, start=start, prefix=prefix)

    def test_no_edit(self):
        with self.assertRaisesRegex(ValueError, 'No changed pictures'):
            compare(self.before, self.before, start=6)
