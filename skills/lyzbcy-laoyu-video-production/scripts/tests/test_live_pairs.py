"""Synthetic fixtures only. No library or network connection."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('live_pairs', Path(__file__).resolve().parents[1] / 'live_pairs.py')
pairs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pairs)


class LiveTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)
        (self.base / 'a.JPG').touch()
        self.clip = self.base / 'a.mov'

    def run_check(self, table=None):
        return pairs.audit(self.base, self.base, table)

    def test_empty_evidence_unknown(self):
        self.assertEqual(self.run_check()['states'], {'unknown': 1})
        self.assertEqual(self.run_check({'a.JPG': None})['states'], {'declared_still': 1})

    def test_marker_only(self):
        (self.base/'x_LivePhoto.jpeg').touch()
        self.assertEqual(self.run_check()['states']['missing_suspected'], 1)

    def test_same_name_not_enough(self):
        self.clip.touch()
        self.assertEqual(self.run_check()['states'], {'candidate_only': 1})
        (self.base/'A.MP4').touch()
        self.assertEqual(self.run_check()['states'], {'ambiguous': 1})

    def test_both_photos_could_match(self):
        self.clip.touch()
        (self.base/'A.heic').touch()
        self.assertEqual(self.run_check()['states'], {'ambiguous': 2})

    def test_no_double_booking(self):
        self.clip.touch()
        (self.base/'b.heic').touch()
        self.assertEqual(self.run_check({'a.JPG':'a.mov', 'b.heic':'a.mov'})['states'], {'reused_motion':2})

    def test_required_missing(self):
        self.assertEqual(self.run_check({'a.JPG':'lost.mov'})['states'], {'missing_motion':1})

    def test_reject_stale_and_paths(self):
        for q in [{'z.png':None}, {'a.JPG':'../b.mov'}, {'a.JPG':False}, {'a.JPG':[]}, {'a.JPG':'a/b'}]:
            with self.assertRaises(ValueError):
                self.run_check(q)
        with self.assertRaises(ValueError):
            json.loads('{"photo":null,"photo":"b.mov"}', object_pairs_hook=pairs.unique)

    def test_explicit_resource_with_different_name(self):
        (self.base/'original.MOV').touch()
        with patch.object(pairs, 'inspect_motion', return_value={'decoded_frames': 10}):
            r = self.run_check({'a.JPG':'original.MOV'})
        self.assertTrue(r['ready_by_inventory'])
        self.assertFalse(r['verified_visible_action'])

    @unittest.skipUnless(shutil.which('ffprobe') and shutil.which('ffmpeg'), 'needs FFmpeg')
    def test_probe_real_container(self):
        def status():
            return self.run_check({'a.JPG':'a.mov'})['states']
        self.clip.write_bytes(b'bad file')
        self.assertEqual(status(), {'decode_failed': 1})
        for n, expected in ((1, 'not_multiframe'), (4, 'declared_pair')):
            subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc2=s=64x48:r=5',
                            '-frames:v',str(n),'-vcodec','mpeg4',str(self.clip)],check=True)
            self.assertEqual(status(), {expected: 1})
