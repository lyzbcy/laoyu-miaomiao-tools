from pathlib import Path
import sys
import unittest
import tempfile
import hashlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from channel_routes import check_plan, route, classify, receipts, claim, UIError

class ChannelTest(unittest.TestCase):
    def test_different_origins(self):
        for url in ['http://www.zhihu.com/creator','https://www.zhihu.com.evil.org/creator','https://www.zhihu.com/editor']:
            with self.assertRaises(UIError):route('zhihu',url)
    def test_per_platform(self):
        self.assertEqual(classify('netease','审核中 已发布0/0'),'hold:review-or-no-quota')
        self.assertEqual(classify('netease','今日已发布1/1'),'hold:unknown-or-full')
        self.assertEqual(classify('netease','今日已发布0/1 点击上传'),'check:video')
        self.assertEqual(classify('juejin','写文章'),'article-only')
        self.assertEqual(classify('producthunt','Draft created'),'existing-draft')
        self.assertEqual(classify('tiktok','已上传'),'media-present')
        self.assertEqual(classify('zhihu','上传成功'),'media-present')
    def test_no_public_guess(self):
        link='https://www.tiktok.com/@demo/video/8800'
        for text,expected in [('仅自己','private'),('内容审查中 仅自己','review'),('所有人','everyone'),('','listed')]:
            self.assertEqual(receipts('tiktok',[dict(url=link,line=text)]),{link:expected})
        url='https://www.zhihu.com/pin/2021'
        self.assertEqual(receipts('zhihu',[dict(url=url,line='审核中 发布于刚刚')]),{url:'review'})
        self.assertFalse(receipts('zhihu',[dict(url=url,line='')]))
    def test_csdn_noncommercial(self):
        self.assertEqual(classify('csdn','视频上传规范。'),'hold:exclude-advertising')
        self.assertEqual(classify('csdn','上传成功'),'check:technical-noncommercial-only')
        self.assertEqual(route('csdn','https://mp.csdn.net/mp_others/manage/video'),'/mp_others/manage/video')
        with self.assertRaises(UIError):check_plan('csdn',{})
    def test_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'v.mp4'
            f.write_bytes(b'unit')
            plan=dict(platform='zhihu',allow_prepare=True,account='test',title='title',caption='caption',video=str(f),sha256=hashlib.sha256(b'unit').hexdigest(),identity_page='https://www.zhihu.com/creator',source_receipt='check')
            self.assertEqual(check_plan('zhihu',plan),f.resolve())
            for key,value in [('sha256','bad'),('allow_prepare',1),('account',' '),('identity_page','https://www.zhihu.com/upload-video')]:
                with self.assertRaises(UIError):check_plan('zhihu',{**plan,key:value})
            claim(Path(d),'zhihu',plan)
            with self.assertRaises(FileExistsError):claim(Path(d),'zhihu',plan)
            with self.assertRaises(UIError):check_plan('netease',plan)