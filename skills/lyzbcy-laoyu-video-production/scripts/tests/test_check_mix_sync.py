"""Small synthetic PCM and AAC fixtures, no real recordings or network calls."""
from pathlib import Path
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
import wave

try:
    import numpy as np
except ImportError:
    np = None

SCRIPT = Path(__file__).resolve().parents[1] / 'check_mix_sync.py'
if np is not None:
    spec = importlib.util.spec_from_file_location('mix_sync', SCRIPT)
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)


@unittest.skipUnless(np is not None, 'needs NumPy')
class Arithmetic(unittest.TestCase):
    def test_priming_is_not_a_break_but_a_gap_is(self):
        p = [{'pts': i, 'duration': 1024} for i in (-1024, 0, 1024, 3072)]
        p[0]['side_data_list'] = [{'skip_samples': 1024}]
        self.assertEqual(sync.packet_check(p)['first_breaks'], [3])
        self.assertEqual(sync.packet_check(p)['skip_samples'], 1024)

    def test_overlapping_packets(self):
        p = [{'pts': 0, 'duration': 32}, {'pts': 30, 'duration': 32}]
        self.assertEqual(sync.packet_check(p)['pts_breaks'], 1)

    def test_both_lag_directions(self):
        x = np.random.default_rng(2).normal(size=16000)
        for n in (-91, 0, 143):
            self.assertEqual(sync.measure(x, np.roll(x, n), 32000)[1], n)

    def test_no_packets_or_constant_active_signal(self):
        with self.assertRaises(ValueError):
            sync.packet_check([])
        with self.assertRaises(ValueError):
            sync.measure(np.ones(100), np.ones(100), 48000)


@unittest.skipUnless(np is not None and shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs FFmpeg and NumPy')
class Encoded(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        # Filter broadband noise so the known answer survives perceptual coding.
        x = np.random.default_rng(7).normal(size=(96000, 2))
        self.data = np.stack([np.convolve(c, np.hanning(24)/12, 'same') for c in x.T], axis=1)
        self.data[:33000] = 0
        self.mix = self.wav('mix.wav', self.data)

    def wav(self, name, data):
        path = self.root / name
        with wave.open(str(path), 'wb') as w:
            w.setparams((data.shape[1], 2, 48000, len(data), 'NONE', ''))
            w.writeframes((data*12000).astype('<i2').tobytes())
        return path

    def movie(self, data):
        path = self.root / 'encoded.mp4'
        audio = self.wav('bus.wav', data)
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=64x64:r=25:d=2',
                        '-i', str(audio), '-c:v', 'mpeg4', '-c:a', 'aac', '-b:a', '192k', str(path)], check=True)
        return path

    def test_identical_with_silence_and_final_partial_aac_packet(self):
        result = sync.check(self.mix, self.movie(self.data), .85, 2)
        self.assertTrue(result['passed'], result)
        self.assertGreaterEqual(result['quiet_channel_windows'], 2)
        self.assertEqual(result['reference_samples'], 96000)
        self.assertEqual(result['decoded_samples']-result['trailing_padding_observed'], 96000)

    def test_delayed_second_channel_at_same_duration(self):
        bad = self.data.copy()
        bad[48000:, 1] = bad[48000-960:-960, 1]
        result = sync.check(self.mix, self.movie(bad), .85, 2)
        self.assertFalse(result['passed'])
        self.assertEqual(result['duration_delta_samples'], 0)
        self.assertTrue(any(i['channel'] == 1 and i.get('lag_samples') == 960 for i in result['first_failures']))

    def test_missing_channel(self):
        bad = self.data.copy()
        bad[:, 0] = 0
        result = sync.check(self.mix, self.movie(bad), .85, 2)
        self.assertIn('missing_audio', [f['issue'] for f in result['first_failures']])

    def test_unexpected_audio_in_quiet_window(self):
        bad = self.data.copy()
        bad[:24000] = bad[-24000:]
        result = sync.check(self.mix, self.movie(bad), .85, 2)
        self.assertIn('unexpected_audio', [f['issue'] for f in result['first_failures']])

    def test_truncation(self):
        result = sync.check(self.mix, self.movie(self.data[:-16000]), .85, 2)
        self.assertIn('decoded_length', result['errors'])
        self.assertIn('track_duration', result['errors'])

    def test_silent_reference_cannot_pass(self):
        z = np.zeros_like(self.data)
        result = sync.check(self.wav('empty.wav', z), self.movie(z), .85, 2)
        self.assertIn('no_measurable_audio', result['errors'])

    def test_matching_audio_with_longer_picture(self):
        shorter = self.data[:72000]
        result = sync.check(self.wav('short.wav', shorter), self.movie(shorter), .85, 2)
        self.assertEqual(result['errors'], ['picture_duration'])

    def test_mono_round_trip(self):
        mono = self.data[:, :1]
        result = sync.check(self.wav('mono.wav', mono), self.movie(mono), .85, 2)
        self.assertTrue(result['passed'], result)

    def test_channel_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'matching'):
            sync.check(self.mix, self.movie(self.data[:, :1]), .85, 2)


if __name__ == '__main__':
    unittest.main()
