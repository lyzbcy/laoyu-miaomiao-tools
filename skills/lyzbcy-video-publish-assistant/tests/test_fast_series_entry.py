from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import batch_pipeline as q
from test_batch_pipeline import Driver,example
from series_fast import inspect,dispatch
from fast_publish import platform_queues


class Series(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.enterContext(patch.object(Path, "home", return_value=self.root))

    def make(self):
        site='tiktok'
        j=example(self.root,site)
        directory=self.root/'day1'
        j.manifest.parent.rename(directory)
        (directory/'auth').rename(directory/'视频授权指纹.json')
        m=json.loads((directory/'manifest').read_text())
        m['resolution']=[3840,2160]
        (directory/'manifest.json').write_text(json.dumps(m))
        cfg=m['platforms'][site]
        row=dict(day=1,key=site,video=m['video'],videoSha256=j.sha,title=cfg['title'],description=cfg['description'],
                 timezone='Asia/Shanghai',resolution=m['resolution'],plannedDate='2098-11-01',suggestedTime='12:00',
                 status='authorized_for_schedule_only',review_fingerprint=j.fingerprint)
        auth=dict(authorizedToPublish=True,scope='video_only',rows=[row])
        (self.root/'发布清单-已授权.json').write_text(json.dumps(auth))

    def test_local_pause_preserves_prior_attempts(self):
        self.make()
        config=self.root/'.config'/'lyzbcy-video-publish-assistant'/'queue.json'
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({'paused':['tiktok']}))
        report=inspect(self.root)[0]
        self.assertEqual(report['counts'],{'local_pause':1})
        self.assertEqual(report['remaining_upper']['bytes'],0)
        (self.root/'day1'/'tiktok-4k-schedule.json').write_text('{"status":"upload_attempted"}')
        self.assertEqual(inspect(self.root)[0]['counts'],{'readback_only':1})

    def test_log_without_receipt_means_readback_only(self):
        self.make()
        log = self.root/'day1/本轮操作.jsonl'
        log.write_text('{"site":"youtube","action":"started"}\n')
        self.assertEqual(inspect(self.root)[0]['counts'],{'candidate':1})
        log.write_text('{"site":"tiktok","action":"started"}\n')
        self.assertEqual(inspect(self.root)[0]['counts'],{'readback_only':1})
        d = Driver('tiktok')
        r = dispatch(self.root,drivers={d.site:d},state_dir=self.root/'state',execute=True)
        self.assertEqual(r['status'],'no_active_routes')
        self.assertEqual(d.log,[])

    def test_negative_grant_never_dispatches(self):
        self.make()
        d=Driver('tiktok')
        held=dict(scope='hold_only',rows=[dict(day=1,platform='tiktok',reason='resolution')])
        (self.root/'发布限制.json').write_text(json.dumps(held))
        self.assertEqual(inspect(self.root)[0]['counts'],{'blocked':1})
        r=dispatch(self.root,drivers={d.site:d},state_dir=self.root/'local',execute=True)
        self.assertEqual(r['status'],'no_active_routes')
        self.assertEqual(d.log,[])

    def test_stage_dedup_and_legacy_import(self):
        self.make()
        self.assertEqual(inspect(self.root)[0]['counts'],{'candidate':1})
        (self.root/'day1'/'tiktok-4k-schedule.json').write_text('{"status":"upload_attempted"}')
        self.assertEqual(inspect(self.root)[0]['counts'],{'readback_only':1})

    def test_legacy_pinned_shared_session_and_collision(self):
        rows=[dict(platform=p,video_sha256=letter*64,tab_id=tab,session='batch',work_id='w')
              for p,tab in [('douyin',1),('bilibili',2)] for letter in 'ab']
        self.assertEqual(len(platform_queues(rows,lambda _:True)),2)
        rows[-1]['tab_id']=1
        with self.assertRaises(ValueError):platform_queues(rows,lambda _:True)

    def test_full_matrix_stop_and_replay(self):
        sites='douyin bilibili kuaishou wechat_channels xiaohongshu weibo youtube x tiktok zhihu netease bluesky dailymotion'.split()
        jobs=[example(self.root,s,n,mode='immediate' if s=='weibo' else 'schedule') for n in range(1,6) for s in sites]
        class Guarded(Driver):
            def probe(self,j):
                if self.site in sites[-4:]:
                    return dict(account=j.account,status='blocked')
                return super().probe(j)
        drivers={s:Guarded(s,i+1)for i,s in enumerate(sites)}
        for _ in range(2):
            r=q.run(jobs,root=self.root/'state',drivers=drivers,execute=True)
            self.assertEqual(r['status'],'needs_review')
            self.assertEqual(r['counts'],{'scheduled':40,'public':5,'blocked':4,'held':16})
        log=sum((d.log for d in drivers.values()),[])
        self.assertEqual(sum(s.startswith('upload ')for s in log),45)
        self.assertEqual(sum(s.startswith('submit ')for s in log),45)
        self.assertEqual(sum(s.startswith('read ')for s in log),90)


    def test_revoke_during_native_checks(self):
        self.make()
        d=Driver('tiktok')
        def revoke(j,native):
            (self.root/'发布限制.json').write_text('{"scope":"hold_only","rows":[]}')
            return Driver.final_check(d,j,native)
        d.final_check=revoke
        r=dispatch(self.root,drivers={d.site:d},state_dir=self.root/'local',execute=True)
        self.assertEqual(r['active']['counts'],{'inspect':1})
        self.assertFalse(d.sent)

    def test_revoke_while_checking_page_before_upload(self):
        self.make()
        d=Driver('tiktok')
        def revoke(j):
            (self.root/'发布清单-已授权.json').write_text('{}')
            return True
        d.before_upload=revoke
        r=dispatch(self.root,drivers={d.site:d},state_dir=self.root/'local',execute=True)
        self.assertEqual(r['active']['counts'],{'inspect':1})
        self.assertEqual(d.log,['probe 1'])

    def test_time_budget_visible_for_each_site(self):
        self.make()
        p=inspect(self.root)[0]['planning']['tiktok']
        self.assertEqual((p['items'],p['mean_cycle_limit_s'],p['reserve_s']),(1,600,120))
