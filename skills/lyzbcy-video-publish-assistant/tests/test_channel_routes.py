from pathlib import Path
import sys
import unittest
import tempfile
import hashlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from channel_routes import check_plan, route, classify, receipts, claim, UIError

class ChannelTest(unittest.TestCase):
    def test_dailymotion_visibility(self):
        from public_video_check import videos
        x=dict(id='x1',owner='x2',private=False,published=True,status='published',title='clip',duration=15)
        items=[x,dict(x,private=True),dict(x,owner='x3'),dict(x,status='processing'),dict(x,published=False)]
        self.assertEqual([v['id'] for v in videos('dailymotion','x2',lambda *a,**kw:dict(list=items))],['x1'])
    def test_bluesky_own_video(self):
        from public_video_check import videos
        actor={'handle':'a.test','did':'did:plc:abc'}
        x={'author':actor,'record':{'text':'clip'},'uri':'at://did:plc:abc/app.bsky.feed.post/abc123','embed':{'$type':'app.bsky.embed.video#view'}}
        def fetch(url,**kw):
            if 'getProfile' in url:return actor
            return dict(feed=[dict(post=p) for p in [x,x,dict(x,embed={}),dict(x,author={'did':'other'})]])
        self.assertEqual([r['id'] for r in videos('bluesky','a.test',fetch)],['abc123'])
    def test_studio_drafts_and_quota(self):
        for t,v in [('视频已发布','check:studio-receipt'),('草稿/私密 正在上传 100%','hold:inspect-existing'),('已达到上传限制','hold:quota-or-failure'),('选择视频','check:picker')]:
            self.assertEqual(classify('dailymotion',t),v)
        self.assertEqual(route('dailymotion','https://www.dailymotion.com/partner/x123/media/video?upload=true'),'/partner/x123/media/video')
        with self.assertRaises(UIError):route('dailymotion','https://www.dailymotion.com/partner/x123/settings')
    def test_profile_verification(self):
        self.assertEqual(classify('bluesky','编辑个人资料 已发送电子邮件！'),'hold:email')
        self.assertEqual(route('bluesky','https://bsky.app/profile/test.bsky.social'),'/profile/test.bsky.social')
        with self.assertRaises(UIError):route('bluesky','https://bsky.app.invalid/profile/test.bsky.social')
        for p in ('dailymotion','bluesky'):
            with self.assertRaises(UIError):check_plan(p,{'platform':p,'allow_prepare':True})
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
