"""Synthetic ARIA fixtures for the Chinese desktop workflow. No live actions."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock
from test_batch_pipeline import b, example, sha, proof
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from gates import review_fingerprint
import studio_native as s
import studio_checks as c

UID = 'abcdefghijk'
OTHER = 'zzzzzzzzzzz'
CHANNEL = 'UC'+'x'*22
TITLE = 'Episode 1'
DATE = '2098年11月1日'
WHEN = '2098-11-01T12:00:00+08:00'
HEADER = '- dialog\n  - text: Episode 1\n  - text: 已保存为私享视频'
TRANSFER = HEADER+'\n  - image "上传完毕"'
LINK = 'https://youtu.be/'+UID
COPYRIGHT = 'Episode 1\n已保存为私享视频\n版权\n此视频包含已声明版权的内容。目前视频不受影响。\n查看详情\n检查完毕。'
CLAIM = '''- dialog "版权主张概览" [focused]
  - text: 视频： Episode 1
  - region "不会影响视频的覆盖面"
  - region "对频道没有影响"
  - text: 这并非版权警示
  - button "返回上传流程" [ref=n]'''
SCHEDULE = TRANSFER+'''
  - tab "公开范围" [ref=g, selected]
  - text: 安排设为公开视频的时间
  - button "2098年11月1日" [ref=e]
  - textbox [ref=g]: 12:00
  - button "默认设置为本地时区 (格林尼治标准时间 +0800)" [ref=c]
  - checkbox "设为首映" [ref=p, checked=false]
  - image "处理完成"
  - image "检查完毕。发现了已声明版权的内容。"
  - link "https://youtu.be/abcdefghijk"
  - button "预定" [ref=s]'''
RECEIPT = '''- dialog "已安排好视频发布时间" [focused]
  - text: 视频将于
  - text: 2098年11月1日 12:00
  - text: 公开
  - text: Episode 1
  - link "https://youtu.be/abcdefghijk" [ref=aa]'''
META = dict(title=TITLE,desc='test copy',native_url=LINK,kids='true',ai='true',paid_no=True,
            dropdowns=['Collection','人物和博客','视频语言\n中文（简体）'])
LABEL = dict(title=TITLE,description='test copy',series='Collection',ai_disclosure=True)


def view(status=COPYRIGHT,tree=TRANSFER):
    return dict(text=status,tree=tree,native_id=UID)


class DialogChecks(unittest.TestCase):
    def test_transfer_is_not_release(self):
        for tree,body,expected in [(HEADER,TITLE+'\n正在上传，已完成 80%',(False,'waiting')),
                (TRANSFER,TITLE+'\n正在检查',(True,'waiting')),(TRANSFER,COPYRIGHT,(True,'review_claim')),
                (TRANSFER,TITLE+'\n已保存为私享视频\n版权\n检查完毕\n未发现任何问题',(True,'clear'))]:
            self.assertEqual(c.checks(view(body,tree),UID,TITLE),expected)

    def test_mixed_signal_and_restricted(self):
        for body in (TITLE+'\n正在上传',TITLE+'\n处理失败',COPYRIGHT+'已遭屏蔽',
                     COPYRIGHT.replace('目前视频不受影响','受到限制'),COPYRIGHT.replace(TITLE,'Another')):
            with self.assertRaises(ValueError):
                c.checks(view(body),UID,TITLE)
        for uid in ('',OTHER):
            with self.assertRaises(ValueError):
                c.checks(view(),uid,TITLE)

    def test_metadata_is_scoped(self):
        def parse(m):
            return c.metadata(m,LABEL,UID,'人物和博客','中文（简体）')
        self.assertTrue(parse(META))
        for key,value in (('title',TITLE+'x'),('ai','false'),('kids','false'),('desc','wrong'),
                          ('dropdowns',[]),('native_url',LINK+'x')):
            with self.assertRaises(ValueError):
                parse(dict(META,**{key:value}))

    def test_only_matching_claim(self):
        self.assertTrue(c.unrestricted_claim(CLAIM,TITLE))
        for change in ('这并非版权警示',TITLE,'对频道没有影响','不会影响视频的覆盖面'):
            with self.assertRaises(ValueError):
                c.unrestricted_claim(CLAIM.replace(change,'不明'),TITLE)

    def test_schedule_fields_must_belong_together(self):
        def check(t):
            return c.schedule(t,UID,TITLE,WHEN,'review_claim')
        self.assertTrue(check(SCHEDULE))
        for src,dst in (('12:00','00:00'),('11月1日','11月11日'),('+0800','+0000'),('checked=false','checked=true'),
                ('处理完成','正在处理'),(UID,OTHER),('已声明版权','未发现任何问题'),
                ('[ref=s]','[ref=s, disabled]'),('私享','公开'),(TITLE,'x')):
            with self.assertRaises(ValueError,msg=src):
                check(SCHEDULE.replace(src,dst))
        with self.assertRaises(ValueError):
            c.clock(WHEN.replace('+08','+02'))

    def test_receipt_not_from_neighbor(self):
        def rec(t):
            return c.receipt(t,UID,TITLE,WHEN)
        self.assertIsNone(rec(HEADER))
        self.assertTrue(rec(RECEIPT))
        for value in (RECEIPT+'\n'+RECEIPT,RECEIPT.replace(UID,OTHER)+'\n- link "'+LINK+'"',
                      RECEIPT.replace('12:00','00:00'),RECEIPT.replace(TITLE,TITLE+'b')):
            with self.assertRaises(ValueError):
                rec(value)

    def test_js_compiles(self):
        source = [s.PANEL,s.FIELDS,s.SCHEDULE.replace('CONFIG','{}')]
        subprocess.run(['node','-e','for(const text of JSON.parse(process.argv[1]))new Function("return "+text)',
                        json.dumps(source)], check=True)


class Page:
    """A minimal deterministic Studio page. Never invokes a browser."""
    session = 'sim'
    def __init__(self):
        self.uploads = []
        self.buttons = []
        self.state = 'empty'
        self.submit_count = 0

    def pin_owned(self,tab,work):
        if tab!=1 or work!='test':
            raise ValueError()
        return self

    def assert_owned(self):
        return True

    def send(self,action,args):
        if action!='snapshot':
            raise AssertionError(action)
        return dict(tree_text={'details':HEADER+'\n  - text: wide.jpg','list':'- checkbox "Collection" [checked=true]',
            'empty':'','checks':TRANSFER,'claim':CLAIM,'scheduled':RECEIPT,
            'visibility':SCHEDULE,'schedule':SCHEDULE}[self.state])

    def wait(self,fn,**kw):
        result = fn()
        if not result:
            raise TimeoutError()
        return result

    def js(self,code):
        if code==s.PANEL:
            if self.state in ('empty','scheduled'):
                return None
            return dict(native_id=UID,text=(COPYRIGHT if self.state in ('checks','claim') else
                TITLE+'\n已保存为私享视频\nv.mp4\n安排设为公开视频的时间'),date=DATE,clock='12:00',active=False)
        if code==s.FIELDS:
            return META.copy()
        if 'location.pathname,' in code:
            return ['https://studio.youtube.com','/channel/'+CHANNEL+'/videos/upload','Asia/Shanghai']
        if 'Button covered' in code:
            if self.state!='schedule' or CHANNEL not in code or UID not in code:
                raise ValueError()
            self.submit_count+=1
            self.state='scheduled'
            return True
        if '视频语言' in code:
            return '视频语言\n中文（简体）'
        if 'category' in code:
            return '人物和博客'
        if any(k in code for k in ('input[name=Filedata]','contenteditable','activeElement?.blur')):
            return True
        raise ValueError('Unknown command')

    def upload(self,selector,file):
        self.uploads.append(Path(file).name)
        self.state='details'

    def edit(self,sel,val):
        if sel not in (s.TITLE,s.DESC,s.TIME):
            raise ValueError()

    def tap(self,selector):
        if selector not in (s.KIDS,s.AI):
            raise ValueError()

    def semantic(self,role,label,**kw):
        self.buttons.append(label)
        self.state={'选择播放列表':'list','完成':'details','检查':'checks','查看详情':'claim',
                    '返回上传流程':'checks','公开范围':'visibility','Click to expand':'schedule'}.get(label,self.state)


class Studio(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        self.state = root/'db'
        j = example(root,'youtube')
        m = json.loads(j.manifest.read_text())
        m['platforms']['youtube'].update(series='Collection',channel_id=CHANNEL)
        m.update(resolution=[3840,2160],covers={'16:9':'wide.jpg'})
        (j.manifest.parent/'wide.jpg').write_bytes(b'art')
        j.manifest.write_text(json.dumps(m))
        fp = review_fingerprint(m,'youtube',{'16:9':sha(b'art')})
        auth = json.loads(j.authorization.read_text())
        auth['platforms']['youtube']['review_fingerprint'] = fp
        j.authorization.write_text(json.dumps(auth))
        self.j = b.bind(j.manifest,j.authorization,j.site,j.account,j.episode)
        self.page = Page()
        self.receipts = []
        self.flags = dict.fromkeys(('source_ok','account_ok','no_submission','authorization_ok','not_for_kids',
            'no_paid_promotion','quality_ok','copy_ok','cover_ok','ai_ok','collection_ok','activity_ok',
            'rights_ok','allow_unrestricted_claim'),True)
        self.driver = s.StudioDriver(self.page,('sim','test',1),category='人物和博客',language='中文（简体）',
            probe_existing=lambda j:dict(account=j.account,status='clear',no_attempt=True),
            review=lambda *args:self.flags,save_receipt=self.save)

    def save(self,j,result,evidence):
        self.receipts.append((result,evidence))
        return True

    def execute(self):
        return b.run([self.j],drivers={'youtube':self.driver},root=self.state,execute=True,timeout=2)

    def test_complete_then_read_again(self):
        self.assertEqual(self.execute()['counts'],{'scheduled':1})
        self.assertEqual(self.execute()['counts'],{'scheduled':1})
        self.assertEqual(self.page.submit_count,1)
        self.assertEqual(self.page.uploads,['v.mp4','wide.jpg'])
        self.assertEqual(self.receipts[0][0]['native_id'],UID)
        self.assertEqual(self.receipts[0][1]['native_receipt'],RECEIPT)

    def test_stop_on_unapproved_claim(self):
        self.flags['allow_unrestricted_claim'] = False
        self.assertEqual(self.execute()['counts'],{'inspect':1})
        self.assertNotIn('公开范围',self.page.buttons)
        self.assertEqual(self.page.submit_count,0)

    def test_live_final_review_still_required(self):
        self.flags.pop('cover_ok')
        self.assertEqual(self.execute()['counts'],{'inspect':1})
        self.assertEqual(self.page.submit_count,0)

    def test_receipt_failure_does_not_reissue(self):
        self.driver.save_receipt = Mock(return_value=False)
        self.assertEqual(self.execute()['counts'],{'inspect':1})
        self.driver.save_receipt = self.save
        self.assertEqual(self.execute()['counts'],{'scheduled':1})
        self.assertEqual(self.page.submit_count,1)

    def test_missing_channel_or_audience_stops_early(self):
        self.flags.pop('no_paid_promotion')
        self.assertEqual(self.execute()['counts'],{'inspect':1})
        self.assertFalse(self.page.uploads)

    def test_final_does_not_accept_early_call(self):
        with self.assertRaises(ValueError):
            self.driver.submit(self.j,UID)
        self.assertEqual(self.page.submit_count,0)
