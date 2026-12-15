import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from browser import UIError
from schedule_checks import x_clock, x_ready, x_receipt, tt_ready, tt_receipt, route_hold
from x_native import FINAL
TIME='2098-11-01T12:00:00+08:00'
LABEL=x_clock(TIME)[2]
CAP='Example caption'

class Native(unittest.TestCase):
    def test_locale_agnostic_clock(self):
        self.assertEqual(x_clock('2028-01-01T00:00:00+08:00'),
            ('Saturday, January 1, 2028','12:00 AM','Will send on Sat, Jan 1, 2028 at 12:00 AM'))
        self.assertTrue(LABEL.endswith('12:00 PM'))
        for bad in ['2098-11-01T12:00:00','2098-11-01T12:00:00+07:00','2098-11-01T12:00:01+08:00']:
            with self.assertRaises(UIError):x_clock(bad)

    def test_character_status_is_not_transfer(self):
        view=dict(text=CAP,modal=False,retry=False,ai=True,schedule=[LABEL],edit=['Edit v.mp4'],
                  controls=[['Schedule',False]],files=['Preview of v.mp4'],video=[[1920,1080,21.1,4]],
                  labels=[['','246 of 280 characters','246']])
        def ready(**changes):
            return x_ready(dict(view,**changes),text=CAP,when=TIME,file='v.mp4',ai=True,
                           dimensions=(1920,1080),duration=21.1)
        self.assertTrue(ready())
        self.assertTrue(ready(labels=[]))
        self.assertFalse(ready(labels=[['','Downloading','34']]))
        self.assertFalse(ready(controls=[['Post',False]]))
        self.assertFalse(ready(video=[[1280,720,21.1,4]]))
        self.assertFalse(ready(modal=True))
        for override in [dict(retry=True),dict(ai=False),dict(schedule=[]),dict(text='extra')]:
            with self.assertRaises(UIError):ready(**override)

    def test_one_post_owns_all_evidence(self):
        r=dict(text=LABEL+'\n'+CAP,media=[[360,200]])
        self.assertEqual(x_receipt([r],CAP,TIME),r)
        missing=[dict(r,text=LABEL+'\nother'),dict(r,text='other\n'+CAP)]
        self.assertIsNone(x_receipt(missing,CAP,TIME))
        self.assertIsNone(x_receipt([dict(r,media=[[0,0]])],CAP,TIME))
        with self.assertRaises(UIError):x_receipt([r,r],CAP,TIME)

    def test_tt_full_year_and_disclosure(self):
        v=dict(source='v.mp4\n4K\n已上传',text=CAP,native=CAP,preview=CAP,dialog=False,
               duration=True,identity=True,radio=[['post_now',False],['schedule',True]],
               timezone='(GMT+8) 本地时间',when=['2098年11月1日','12:00'],public=True,
               hd=[True],self=[True],partner=[False],declared=[True],ai=True,music=True,tags=[],
               can=1,cover_sha256='a'*64,preview_rgb_mae=2.5)
        def ready(**changes):
            return tt_ready(dict(v,**changes),file='v.mp4',text=CAP,when=TIME,ratio_sha='a'*64,
                            self_promo=True,partner=False,ai=True)
        self.assertTrue(ready())
        for bad in [dict(when=['2099年11月1日','12:00']),dict(partner=[True]),dict(preview=CAP+CAP),
                    dict(music=False),dict(can=2),dict(preview_rgb_mae=14),dict(tags=['requires rights'])]:
            with self.assertRaises(UIError):ready(**bad)

    def test_tt_single_row(self):
        uid='1234567891234567890'
        url='https://www.tiktok.com/@example/video/'+uid
        row=dict(caption=CAP,url=url,text='00:21\n'+CAP+'\n11月1日 12:00 (GMT+8) Shanghai\n所有人\n0')
        def which(rows):
            return tt_receipt(rows,account='example',text=CAP,when=TIME,duration_label='00:21')
        self.assertEqual(which([row]),uid)
        self.assertIsNone(which([dict(row,url=url.replace('example','other'))]))
        self.assertIsNone(which([dict(row,text=row['text'].replace('11月1','11月11'))]))
        with self.assertRaises(UIError):which([row,row])
        with self.assertRaises(UIError):which([dict(row,text=row['text']+'\n审核中')])

    def test_pre_upload_constraints(self):
        for p,txt in [('netease','今日已发布0/0'),('bluesky','发布帖文'),('zhihu','最大支持 1080P'),
                      ('dailymotion','Become a Creator')]:
            self.assertTrue(route_hold(p,txt))
        self.assertIsNone(route_hold('zhihu','最大支持 1080P',want_4k=False))
        self.assertIsNone(route_hold('bluesky','发布帖文 Schedule'))

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_click_guard_in_dom(self):
        # No network or live account. Exercise the single-click expression itself.
        cfg=dict(account='@example',text=CAP,preview='Preview of v.mp4',w=1920,h=1080,
                 duration=21.1,time=LABEL,ai=True)
        code=FINAL.replace('CONFIG',json.dumps(cfg))
        fixture=r"""
        const location={origin:'https://x.com',pathname:'/home'};
        const Intl={DateTimeFormat:()=>({resolvedOptions:()=>({timeZone:'Asia/Shanghai'})})};
        const getComputedStyle=()=>({visibility:'visible'});
        let clicks=0;
        const visible={getClientRects:()=>[{}]};
        const submit={...visible,innerText:'Schedule',click:()=>clicks++};
        const video={...visible,ariaLabel:'Preview of v.mp4',videoWidth:1920,videoHeight:1080,duration:21.1,readyState:4};
        const buttons=[submit];
        const root={innerText:LABEL+'\nMade with AI',querySelector:s=>({}),
            querySelectorAll:s=>s==='button'?buttons:s==='video'?[video]:[{}]};
        const q={...visible,value:'Example caption',parentElement:root,querySelector:s=>null};
        const document={body:{innerText:'@example'},querySelectorAll:s=>s.startsWith('textarea')?[q]:[]};
        """.replace('LABEL',json.dumps(LABEL))
        fixture+='\nfunction click(){try{'+code+'}catch(e){}}\n'
        fixture+=r"""
        click();q.value='different';click();q.value='Example caption';
        video.videoWidth=1280;click();video.videoWidth=1920;buttons.push(submit);click();buttons.pop();
        root.innerText='Made with AI';click();document.body.innerText='@another';click();
        if(clicks!==1)throw Error('unexpected final click count '+clicks);
        """
        subprocess.run(['node','-e',fixture],check=True,capture_output=True)
