import sys,unittest,tempfile,json,hashlib
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import fastlane as f

class Fastlane(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.path=self.root/'manifest.json'
        self.sha=hashlib.sha256(b'video').hexdigest()
        (self.root/'v.mp4').write_bytes(b'video')
        self.m={'platforms':{'douyin':{'title':'Demo'},'bilibili':{}},'video':'v.mp4','video_sha256':self.sha}
        self.path.write_text(json.dumps(self.m))
        self.tab={'session':'a','id':3,'account':'Demo Account','work_id':'task-1'}
        self.plan={'video_sha256':self.sha,'tabs':{'douyin':self.tab}}
        from browser import Browser
        self.b=Mock(spec=Browser)
        from contextlib import nullcontext
        self.b.task_view.side_effect=lambda:nullcontext(self.b)
        url=f.PROFILES['douyin']['url']
        self.b.send.return_value={'url':url,'tabId':3}
        self.b.signals.return_value={'url':url}
        self.b.js.side_effect=lambda s:'Demo Account' if s=='document.body.innerText' else not s.startswith('!!')
        p=patch('publish.Browser',return_value=self.b);p.start();self.addCleanup(p.stop)

    def stage(self):
        return f.stage(self.path,self.root,'douyin',self.tab,self.sha)

    def test_upload_once(self):
        self.assertEqual(self.stage(),'processing_pending')
        self.assertEqual(self.stage(),'inspect_existing_only')
        self.b.upload.assert_called_once()
        self.assertTrue(json.loads((self.root/'douyin-state.json').read_text())['upload_attempted'])

    def test_uncertain_upload(self):
        self.b.upload.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):self.stage()
        self.assertEqual(self.stage(),'inspect_existing_only')
        self.b.upload.assert_called_once()

    def test_account(self):
        self.tab['account']='Other'
        with self.assertRaises(f.UIError):self.stage()
        self.b.upload.assert_not_called()

    def test_published(self):
        self.b.signals.return_value['publication_hint']='ok'
        with self.assertRaises(f.UIError):self.stage()
        self.b.upload.assert_not_called()

    def test_existing_attempt(self):
        (self.root/'douyin-attempt.json').touch()
        self.assertEqual(self.stage(),'inspect_existing_only')
        self.b.send.assert_not_called()

    def test_collision(self):
        self.plan['tabs']['bilibili']=dict(self.tab)
        with self.assertRaises(ValueError):f.validate(self.plan,self.m)

    def test_title_gate_and_default(self):
        with patch.object(f,'check',return_value={'video':{'sha256':self.sha}}):
            self.assertEqual(f.batch(self.path,self.root,self.plan)['status'],'offline_only')
            self.plan['channels_title']='第一步，下一步？'
            self.assertEqual(f.batch(self.path,self.root,self.plan,True)['suggestion'],'第一步 下一步？')
            self.b.upload.assert_not_called()

    def test_shared_task_distinct_tabs(self):
        self.plan['tabs']['bilibili']=dict(self.tab,id=10)
        f.validate(self.plan,self.m)
        self.plan['tabs']['bilibili']['work_id']='other'
        with self.assertRaises(ValueError):f.validate(self.plan,self.m)

    def test_bound_account(self):
        self.m['platforms']['douyin']['expected_account_markers']=['another']
        self.path.write_text(json.dumps(self.m))
        with self.assertRaises(f.UIError):self.stage()
        self.b.upload.assert_not_called()

    def test_changed_hash(self):
        self.plan['video_sha256']='different'
        with self.assertRaises(ValueError):f.validate(self.plan,self.m)

    def test_scheduled_or_ambiguous_legacy_upload_never_stages(self):
        other=self.root/'new'
        other.mkdir()
        for filename in ['douyin-4k-schedule.json','douyin-attempt-01.json','douyin-receipt.json']:
            marker=self.root/filename
            marker.touch()
            self.assertEqual(f.stage(self.path,other,'douyin',self.tab,self.sha),'inspect_existing_only')
            marker.unlink()
        self.b.send.assert_not_called()
