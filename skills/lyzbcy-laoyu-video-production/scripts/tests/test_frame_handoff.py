"""Synthetic two-frame fixtures. No remote requests, genuine video or account state."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest import TestCase, mock, skipUnless

MODULE=Path(__file__).resolve().parents[1]/'frame_handoff.py'
spec=importlib.util.spec_from_file_location('frame_handoff', MODULE)
tool=importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class Arithmetic(TestCase):
    def test_exact_and_noisy_scores(self):
        self.assertIsNone(tool.score(b'\xff\x00',b'\xff\x00'))
        self.assertAlmostEqual(tool.score(b'\xff',b'\x00'),0)
        self.assertAlmostEqual(tool.score(b'\xff',b'\xfe'),48.1308,places=3)

    def test_aspect(self):
        self.assertEqual(tool.ratio('2.35x1'),tool.ratio('47:20'))
        for s in ('2:0','16/9','-1:2','1e3:2','9x16x3',None):
            with self.assertRaises(ValueError):
                tool.ratio(s)

    def test_bad_roots_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory()as tmp:
            home=Path(tmp)
            sub=home/'art'
            sub.mkdir()
            (home/'escape.png').write_bytes(b'placeholder')
            with self.assertRaises(ValueError):
                tool.require_local(sub,'../escape.png',{'.png'})
            with self.assertRaises(ValueError):
                tool.require_local(sub,'https://example.invalid/a.png',{'.png'})
            f=sub/'test.json'
            f.write_text('{"frame":1,"frame":0}')
            with self.assertRaises(ValueError):
                tool.read(f)

    def test_cli_requires_proof_when_pinned(self):
        with tempfile.TemporaryDirectory()as tmp:
            f=Path(tmp)/'recipe.json'
            f.write_text('{}')
            log=io.StringIO()
            with mock.patch.object(sys,'argv',['test','verify',str(f),'--plan-sha256','0'*64]),contextlib.redirect_stderr(log):
                self.assertEqual(tool.main(),2)
            self.assertEqual(json.loads(log.getvalue())['status'],'inspect')


@skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg and FFprobe required')
class Media(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root=Path(tmp.name)
        def run(*args):
            subprocess.run(['ffmpeg','-nostdin','-v','error','-filter_threads','1',*args],
                           cwd=tmp.name,timeout=20,check=True)
        run('-f','lavfi','-i','testsrc2=s=192x108:r=2:d=1','-threads','1','-c:v','mpeg4','take.mp4')
        run('-i','take.mp4','-threads','1','still-%d.png')
        run('-f','lavfi','-i','color=c=blue:s=108x192:r=1:d=1','-threads','1','-frames:v','1','-update','1','vertical.png')
        for src,name in [('still-1.png','wide'),('vertical.png','tall')]:
            run('-i',src,'-threads','1','-q:v','1','-frames:v','1','-update','1',name+'.jpg')
        (cls.root/'alias.jpg').write_bytes((cls.root/'wide.jpg').read_bytes())
        cls.recipe=dict(video='take.mp4',png='still-1.png',frame=0,art=[
            dict(ratio='16:9',path='wide.jpg',mode='original_full_frame',frame=0),
            dict(ratio='9x16',path='tall.jpg',mode='source_layers_recomposed',frame=0)])
        cls.args=dict(root=cls.root,expect=['16:9','9:16'],sources={'9:16':'vertical.png'})
        cls.locked=tool.check(cls.recipe,bind=True,**cls.args)
        cls.publish=dict(video='take.mp4',video_sha256=cls.locked['videoSha256'],resolution=[192,108],
                         covers={'16:9':'wide.jpg','9:16':'tall.jpg'})

    def test_real_frame_zero_and_derived_layout(self):
        r=tool.check(self.locked,publish=self.publish,min_preview_psnr=12,**self.args)
        self.assertTrue(r['first_frame_identical'] and r['all_layout_sources_rechecked'])
        self.assertTrue(r['publication_paths_checked'])
        self.assertFalse(r['aesthetic_checked']or r['privacy_checked']or r['authorization_granted'])
        self.assertEqual(r['bytes'],(self.root/'take.mp4').stat().st_size)

    def test_second_frame_is_not_first(self):
        with self.assertRaisesRegex(ValueError,'actual first'):
            tool.check(dict(self.recipe,png='still-2.png'),bind=True,**self.args)

    def test_post_review_byte_or_path_change(self):
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            tool.check(dict(self.locked,videoSha256='0'*64),**self.args)
        other=copy.deepcopy(self.publish)
        other['covers']['16:9']='alias.jpg'
        with self.assertRaisesRegex(ValueError,'different cover'):
            tool.check(self.locked,publish=other,**self.args)

    def test_mislabeled_geometry_and_missing_source(self):
        recipe=copy.deepcopy(self.recipe)
        recipe['art'][0]['path']='tall.jpg'
        with self.assertRaisesRegex(ValueError,'dimensions'):
            tool.check(recipe,bind=True,**self.args)
        args=dict(self.args,sources={})
        report=tool.check(self.locked,**args)
        self.assertFalse(report['all_layout_sources_rechecked'])
        self.assertEqual(report['layouts'][1]['preview_psnr_db'],'unavailable')
        with self.assertRaisesRegex(ValueError,'supply all'):
            tool.check(self.recipe,bind=True,**args)

    def test_wrong_frame_and_duplicate_grid(self):
        for field,value in [('frame',1),('art',[self.recipe['art'][0]]*2),('frame',False)]:
            with self.assertRaises(ValueError):
                tool.check({**self.recipe,field:value},bind=True,**self.args)
        with self.assertRaisesRegex(ValueError,'repin'):
            tool.check(self.locked,bind=True,**self.args)

    def test_review_threshold_not_assumed(self):
        r=copy.deepcopy(self.recipe)
        with mock.patch.object(tool,'score',return_value=12.0):
            with self.assertRaisesRegex(ValueError,'thumbnail'):
                tool.check(r,bind=True,min_preview_psnr=20,**self.args)
