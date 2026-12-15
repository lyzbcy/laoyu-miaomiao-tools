import sys,unittest,threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fast_publish import *
from browser import Browser
from gates import review_fingerprint
class FastTests(unittest.TestCase):
    def row(self,p='douyin',v='a'):
        return dict(platform=p,session=p+v,video_sha256=v*64)
    def test_parallel_serial_and_isolation(self):
        gate=threading.Barrier(2);seen=[]
        def run(r):
            seen.append(r['session'])
            if r['session'].endswith('a'):gate.wait(timeout=2)
            if r['platform']=='douyin':raise RuntimeError
            return True
        out=platform_queues([self.row(p,v) for p in ['douyin','x'] for v in 'ab'],run,2)
        self.assertEqual(['inspect','held'],[x['status'] for x in out['douyin']])
        self.assertEqual(['xa','xb'],[x for x in seen if x.startswith('x')])
    def test_dedupe(self):
        for change in (dict(session='another'),dict(video_sha256='c'*64)):
            work=Mock()
            with self.assertRaises(ValueError):platform_queues([self.row(),dict(self.row(),**change)],work)
            work.assert_not_called()
    def test_exclusions(self):
        with self.assertRaises(ValueError):platform_queues([self.row('qq')],Mock())
    def test_no_retry(self):
        for state in ['upload_attempted','submission_attempted']:
            work=Mock();r=platform_queues([dict(self.row(),**{state:True})],work)
            self.assertEqual('readback_only',r['douyin'][0]['status']);work.assert_not_called()
    def test_one_focus(self):
        b=Browser('test');b.cdp=Mock();b.target=Mock(return_value=dict(disabled=False,text='选择',x=1,y=2))
        b.tap(text='选择')
        self.assertEqual([c.args[0] for c in b.cdp.call_args_list],['Emulation.setFocusEmulationEnabled']+['Input.dispatchMouseEvent']*3)
    def test_forbidden(self):
        b=Browser('test');b.cdp=Mock();b.target=Mock(return_value=dict(disabled=False,text='发布',x=1,y=2))
        with self.assertRaises(UIError):b.tap(text='发布')
        self.assertEqual(1,b.cdp.call_count)
    def test_exact(self):
        for key in controls:
            p=SimpleNamespace(item={'collection':'示例系列'},p=key,b=Mock())
            p.b.js.return_value=['示例系列加长版']
            with self.assertRaises(UIError):ensure_collection(p)
            p.b.js.return_value=['示例系列']
            self.assertEqual(ensure_collection(p,True),'示例系列')
            p.b.tap.assert_not_called()
    def test_bind(self):
        m={'platforms':{'douyin':{'collection':'A'}}}
        a=review_fingerprint(m,'douyin',[]);m['platforms']['douyin']['collection']='B'
        self.assertNotEqual(a,review_fingerprint(m,'douyin',[]))
    def test_channel(self):
        p=SimpleNamespace(item={'channel_id':'UC123'},p='youtube',b=Mock())
        p.b.js.return_value='UC123';check_channel(p)
        p.b.js.return_value='other'
        with self.assertRaises(UIError):check_channel(p)
    def test_collection_once(self):
        for key in controls:
            p=SimpleNamespace(item={'collection':'示例系列'},p=key,b=Mock())
            b=p.b;b.wait.side_effect=lambda f,**kw:f()
            b.js.side_effect=[[]]+([['选择']] if key=='youtube' else [])+[True,True]+([True,True] if key=='youtube' else [])+[['示例系列']]
            self.assertEqual(ensure_collection(p,True),'示例系列')
            self.assertEqual(sum('mode=1;' in c.args[0] for c in b.js.call_args_list),1)
