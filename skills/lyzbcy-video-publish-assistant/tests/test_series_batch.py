import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from series_batch import check
from weibo_video import find_post
from youtube_existing_schedule import schedule


class Interfaces(unittest.TestCase):
    def test_weibo_readback(self):
        post=dict(uid='42',text='episode\ncaption',id='Ab12',type='video',duration=27,
                  media='123',visibility=0)
        class Feed:
            def js(self, unused):
                return [post]
        self.assertEqual(find_post(Feed(),'episode\ncaption','42',27.8)['id'],'Ab12')
        for name,value in [('visibility',1),('type','image'),('duration',12),('text','episode\nother')]:
            original=post[name]
            post[name]=value
            with self.assertRaises(RuntimeError):
                find_post(Feed(),'episode\ncaption','42',27.8)
            post[name]=original

    def test_existing_upload_schedule(self):
        when=(datetime.now(timezone.utc)+timedelta(days=8)).isoformat()
        state=dict(privacyStatus='private',containsSyntheticMedia=True,selfDeclaredMadeForKids=False)
        row=dict(account='Account',schedule=when,native_id='abc123',title='Title',description='Caption',
                 copyright_check='未发现任何问题',metadata_preflight=dict(dropdowns=['Series'],native_url='https://youtu.be/abc123'))
        writes=[]
        def api(method,url,headers,body=None):
            if method=='PUT':
                self.assertTrue(row['submission_attempted'])
                writes.append(method)
                state.update(json.loads(body)['status'])
                return 200,{},b'{}'
            items=[dict(id='channel',snippet=dict(title='Account'))] if '/channels?' in url else [
                dict(id='abc123',status=state,snippet=dict(channelId='channel',title='Title',description='Caption',categoryId='22'))]
            return 200,{},json.dumps(dict(items=items)).encode()
        for _ in range(2):
            schedule(row,'test',lambda _:None,api,series='Series')
        self.assertEqual(writes,['PUT'])
        del state['publishAt']
        with self.assertRaises(RuntimeError):
            schedule(row,'test',lambda _:None,api,series='Series')

    def test_previous_schedule_attempt_blocks_immediate(self):
        with tempfile.TemporaryDirectory() as temp:
            run=Path(temp)
            day=run/'day1'
            day.mkdir()
            row=dict(day=1,key='weibo',video='asset',videoSha256='abc',title='title',description='body',
                     plannedDate='2031-01-01',suggestedTime='12:00',publication_mode='immediate',status='authorized_for_immediate')
            (day/'manifest.json').write_text(json.dumps(dict(video='asset',video_sha256='abc',platforms={'weibo':row})))
            self.assertEqual(check(run,row),'ready')
            (day/'weibo-4k-schedule.json').write_text('{"submission_attempted":true}')
            self.assertEqual(check(run,row),'hold_previous_schedule')

