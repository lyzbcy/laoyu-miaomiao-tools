import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import batch_pipeline as b
from browser import Browser, UIError
from gates import review_fingerprint

def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def example(root, site, episode=1, *, mode='schedule', day=None, derivative=False):
    folder=root/(site+str(episode))
    folder.mkdir()
    video=('master'+str(episode)).encode()
    (folder/'v.mp4').write_bytes(video)
    (folder/'cover.jpg').write_bytes(b'art')
    when=None if mode=='immediate' else f'2098-11-{day or episode:02}T12:00:00+08:00'
    cfg=dict(title='Episode '+str(episode),description='test copy',publication_mode=mode,scheduled_at=when,
             ai_disclosure=True,visibility='public',expected_account_markers=['Example'])
    if derivative:
        cfg.update(quality='1920x1080',derivative_sha256=sha(b'review copy'))
        (folder/'low.mp4').write_bytes(b'review copy')
    manifest=dict(platforms={site:cfg},video='v.mp4',video_sha256=sha(video),covers={'3:4':'cover.jpg'})
    fp=review_fingerprint(manifest,site,{'3:4':sha(b'art')})
    grant=dict(review_fingerprint=fp,visibility='public',mode=mode,scheduled_at=when,confirmed_this_video=True)
    auth=dict(kind='video',approved=True,platforms={site:grant})
    for name,v in [('manifest',manifest),('auth',auth)]:
        (folder/name).write_text(json.dumps(v))
    return b.bind(folder/'manifest',folder/'auth',site,'Example',str(episode),'low.mp4' if derivative else None)


def proof(j, native=None, **extra):
    return dict(account=j.account,site=j.site,media_sha256=j.sha,fingerprint=j.fingerprint,
                one_match=True,native_id=native,mode=j.mode,when=j.when,visibility='public',**extra)


class Driver:
    def __init__(self,site,tab=1):
        self.site=site
        self.binding=('task','work',tab)
        self.log=[]
        self.sent=False

    def probe(self,j):
        self.log.append('probe '+j.episode)
        return dict(status='clear',account=j.account,no_attempt=True)

    def before_upload(self,j):
        return True

    def upload(self,j):
        self.log.append('upload '+j.episode)

    def prepare(self,j):
        self.log.append('prepare '+j.episode)

    def poll(self,j,native):
        if j.site=='youtube' and not native:
            native = f'vid{int(j.episode):08d}'
        return proof(j,native,status='ready',transferred=True)

    def final_check(self,j,native):
        return proof(j,native,status='ready',copy_ok=True,quality_ok=True,ai_ok=True,cover_ok=True,
                     collection_ok=True,activity_ok=True,rights_ok=True,no_submission=True,authorization_ok=True)

    def submit(self,j,native):
        self.log.append('submit '+j.episode)
        self.sent=True

    def readback(self,j,native):
        self.log.append('read '+j.episode)
        if self.sent:
            return proof(j,native,status='scheduled' if j.when else 'public',native_readback=True)


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/'state'

    def run_jobs(self,jobs,*drivers,**kw):
        return b.run(jobs,root=self.state,drivers={d.site:d for d in drivers},execute=True,**kw)

    def test_offline_and_floor(self):
        j=example(self.root,'tiktok')
        self.assertEqual(b.run([j],root=self.state)['status'],'offline_only')
        self.assertFalse(self.state.exists())
        self.assertEqual(b.budget([600000000],reserve=120)['min_payload_mbps'],10)
        self.assertFalse(b.budget([600000000],mbps=7)['fits_bytes_only'])
        for v in (0,-1,float('nan')):
            with self.assertRaises(ValueError):
                b.budget([123],mbps=v)

    def test_duplicate_preflight_schedule_and_master(self):
        j=example(self.root,'youtube')
        other=example(self.root,'youtube',2,day=1)
        for entries in ([j,j],[j,other]):
            with self.assertRaises(ValueError):
                b.run(entries)
        with self.assertRaises(ValueError):
            b.instant('2098-11-01T12:00:00')

    def test_x_derivative_only(self):
        j=example(self.root,'x',derivative=True)
        self.assertNotEqual(j.sha,j.original)
        j.fresh()
        with self.assertRaises(ValueError):
            example(self.root,'bluesky',derivative=True)
        with self.assertRaises(ValueError):
            b.bind(j.manifest,j.authorization,'x',j.account,'1')

    def test_wrong_account_and_replaced_files(self):
        j=example(self.root,'bilibili')
        with self.assertRaises(ValueError):
            b.bind(j.manifest,j.authorization,j.site,'Other','1')
        (j.manifest.parent/'cover.jpg').write_bytes(b'new')
        with self.assertRaises(ValueError):
            j.fresh()
        with self.assertRaises(ValueError):
            b.bind(j.manifest,j.authorization,j.site,j.account,'1')

    def test_old_approval_or_missing_visibility(self):
        j=example(self.root,'x')
        a=json.loads(j.authorization.read_text())
        a['platforms']['x']['mode']='immediate'
        j.authorization.write_text(json.dumps(a))
        with self.assertRaises(ValueError):
            b.bind(j.manifest,j.authorization,j.site,j.account,'1')

    def test_durable_once_restarts_read_only(self):
        j=example(self.root,'tiktok')
        driver=Driver(j.site)
        self.assertEqual(self.run_jobs([j],driver)['status'],'verified')
        self.assertEqual(self.run_jobs([j],driver)['status'],'verified')
        self.assertEqual(driver.log,['probe 1','upload 1','prepare 1','submit 1','read 1','read 1'])

    def test_crash_after_network_uncertainty_and_halt_only_that_lane(self):
        d1,d2=Driver('douyin'),Driver('weibo',2)
        d1.upload=Mock(side_effect=TimeoutError())
        a,c=example(self.root,'douyin'),example(self.root,'douyin',2)
        y=example(self.root,'weibo',mode='immediate')
        self.assertEqual(self.run_jobs([a,c,y],d1,d2)['counts'],{'inspect':1,'held':1,'public':1})
        self.assertEqual(self.run_jobs([a],d1)['counts'],{'readback_only':1})
        d1.upload.assert_called_once()

    def test_no_resubmit_on_lost_response(self):
        j=example(self.root,'youtube')
        d=Driver(j.site)
        d.submit=Mock(side_effect=TimeoutError())
        self.assertIn('inspect',self.run_jobs([j],d)['counts'])
        d.sent=True
        self.assertEqual(self.run_jobs([j],d)['status'],'verified')
        d.submit.assert_called_once()

    def test_deadline_and_prior_local_attempt(self):
        j=example(self.root,'youtube')
        d=Driver(j.site)
        d.probe=lambda j:dict(status='existing',account=j.account)
        self.assertEqual(self.run_jobs([j],d)['counts'],{'readback_only':1})
        self.assertEqual(d.log,['read 1'])
        # The previous episode is now permanently readback-only. Test a fresh upload separately.
        j=example(self.root,'youtube',2)
        d=Driver(j.site)
        d.poll=lambda j,native:None
        out=self.run_jobs([j],d,timeout=.05)
        self.assertEqual(out['rows'][0]['error'],'timeout:poll')
        self.assertIn('upload 2',d.log)
        self.assertNotIn('submit 2',d.log)

    def test_wrong_pre_submit_and_receipt_objects(self):
        for i,key in enumerate(['account','when','media_sha256','cover_ok','one_match','visibility'],1):
            j=example(self.root,'x',i)
            d=Driver(j.site)
            d.final_check=lambda j,native:dict(Driver.final_check(d,j,native),**{key:False})
            self.assertIn('inspect',self.run_jobs([j],d)['counts'])
            self.assertFalse(d.sent)
        j=example(self.root,'tiktok')
        d=Driver('tiktok')
        d.readback=lambda j,native:proof(j,status='public',native_readback=True)
        self.assertIn('inspect',self.run_jobs([j],d)['counts'])

    def test_overlapping_uploads_with_serial_final_clicks(self):
        gate=threading.Barrier(2)
        active=threading.Lock()
        class D(Driver):
            def upload(self,j):
                gate.wait(2)
            def submit(self,j,native):
                if not active.acquire(blocking=False):
                    raise RuntimeError('Double final action')
                try:
                    time.sleep(.04)
                    super().submit(j,native)
                finally:
                    active.release()
        jobs=[example(self.root,k) for k in ('douyin','bilibili')]
        self.assertEqual(self.run_jobs(jobs,D('douyin'),D('bilibili',2))['counts'],{'scheduled':2})

    def test_release_only_private_verified_editor(self):
        class YouTube(Driver):
            def poll(self,j,native):
                if j.episode=='1' and not native:
                    return proof(j,'abcdefghijk',status='detached',transferred=True,private=True,
                                 saved=True,safe_to_leave=True,independent_readback=True)
                return super().poll(j,native)
        a=example(self.root,'youtube')
        c=example(self.root,'youtube',2)
        driver=YouTube(a.site)
        out=self.run_jobs([a,c],driver,max_uploads=1)
        self.assertEqual(out['counts'],{'scheduled':2})
        self.assertLess(driver.log.index('upload 2'),driver.log.index('submit 1'))
        self.assertLess(driver.log.index('read 1'),driver.log.index('submit 2'))
        self.assertEqual(driver.log.count('prepare 1'),1)

    def test_no_unverified_detach(self):
        j=example(self.root,'youtube')
        d=Driver(j.site)
        d.poll=lambda j,n:proof(j,'abcdefghijk',status='detached',private=False)
        self.assertIn('inspect',self.run_jobs([j],d)['counts'])
        self.assertFalse(d.sent)

    def test_fail_closed_duplicate_tab_or_nested_dispatch(self):
        jobs=[example(self.root,k) for k in ('youtube','tiktok')]
        a,c=Driver('youtube'),Driver('tiktok')
        with self.assertRaises(ValueError):
            self.run_jobs(jobs,a,c)
        first=b.Ledger(self.state)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                self.run_jobs(jobs,a,Driver('tiktok',2))
        finally:
            first.close()
        self.assertEqual(a.log,[])


class PinnedBrowser(unittest.TestCase):
    def setUp(self):
        self.b=Browser('task')
        self.commands=[]
        self.page={'workId':'w','tabs':[dict(tabId=7,borrowed=False,url='https://example.org/list')]}
        def curl(*args):
            data=json.loads(Path(args[-1][1:]).read_text(encoding='utf-8'))
            self.commands.append(data)
            return {'ok':True,'data':self.page if data['action']=='list_tabs' else {'value':'example.org'}}
        self.b.curl=curl

    def test_scoped_operations(self):
        self.b.pin_owned(7,'w')
        for op in ('cdp','evaluate','click','snapshot','upload','mouse_click','screenshot'):
            self.b.send(op)
            self.assertEqual(self.commands[-1]['args']['tabId'],7)
        for op in ('close_tab','close_session','finish_browser_work','find_tab'):
            with self.assertRaises(UIError):self.b.send(op)
        with self.assertRaises(UIError):self.b.open('https://example.org/','demo')
        with self.assertRaises(UIError):self.b.send('cdp',{'tabId':8})
        with self.assertRaises(UIError):self.b.pin_owned(8,'w')

    def test_borrowed_and_orphaned_tab_rejected(self):
        self.page['tabs'][0]['borrowed']=True
        with self.assertRaises(UIError):self.b.pin_owned(7,'w')
        self.page['tabs'][0]['borrowed']=False
        self.page['workId']='changed'
        with self.assertRaises(UIError):self.b.assert_owned()

    def test_listed_but_detached_cannot_mutate(self):
        self.b.js=Mock(side_effect=UIError('Detached'))
        with self.assertRaises(UIError):self.b.pin_owned(7,'w')
        with self.assertRaises(UIError):self.b.send('upload')
        self.assertEqual(len(self.commands),1)

    def test_restore_zero_view_even_on_failure(self):
        self.b.pin_owned(7,'w')
        self.b.js=Mock(side_effect=['example.org',[0,0],True])
        with self.assertRaises(TimeoutError):
            with self.b.task_view():raise TimeoutError()
        methods=[s['args']['method'] for s in self.commands if s['action']=='cdp']
        self.assertEqual(methods[-2:],
                         ['Emulation.clearDeviceMetricsOverride','Emulation.setFocusEmulationEnabled'])
        self.assertFalse(self.commands[-1]['args']['params']['enabled'])


class ThroughputAndRecovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/'state'

    def test_existing_record_never_reuploads_when_its_page_disappears(self):
        item=example(self.root,'youtube')
        old=Driver('youtube')
        old.probe=lambda j:dict(status='existing',account=j.account,native_id='abcdefghijk')
        b.run([item],root=self.state,drivers={item.site:old},execute=True)
        new=Driver('youtube')
        again=b.run([item],root=self.state,drivers={item.site:new},execute=True)
        self.assertEqual(again['counts'],{'readback_only':1})
        self.assertEqual(new.log,['read 1'])

    def test_batch_wall_time_includes_interruptions_and_freezes_first_receipt(self):
        item=example(self.root,'tiktok')
        d=Driver(item.site)
        kw=dict(root=self.state,drivers={item.site:d},execute=True)
        d.submit=Mock(side_effect=TimeoutError())
        first=b.run([item],started=time.monotonic()-10,**kw)
        self.assertIsNone(first['batch_clock']['first_verified_at'])
        self.assertGreaterEqual(first['batch_clock']['wall_s'],9.99)
        d.sent=True
        second=b.run([item],**kw)
        third=b.run([item],**kw)
        self.assertEqual(second['batch_clock']['started_at'],first['batch_clock']['started_at'])
        self.assertEqual(second['batch_clock'],third['batch_clock'])
        self.assertIsNotNone(second['batch_clock']['first_verified_at'])
        self.assertIsNone(second['rows'][0]['selected_to_transfer_seen_s'])
        d.submit.assert_called_once()

    def test_final_queue_leaves_one_worker_available_for_other_sites(self):
        jobs=[example(self.root,k) for k in ('youtube','bilibili','douyin')]
        active=threading.Event()
        observed=threading.Event()
        # Two workers, two submissions waiting, and a third site about to poll.
        class Scripted(b.Coordinator):
            def advance(self,step):
                site=step.job.site
                if step.phase=='probe':
                    step.started=time.monotonic()
                    if site=='douyin':
                        step.move('poll')
                        step.due=time.monotonic()+.12
                    else:
                        step.move('submit')
                    return
                if step.phase=='submit':
                    if active.is_set():
                        raise AssertionError('Second submit occupied the remaining worker')
                    active.set()
                    if not observed.wait(2):
                        raise AssertionError('Polling was starved')
                    active.clear()
                elif active.is_set():
                    observed.set()
                return 'scheduled'
        coordinator=Scripted(self.state,{},3,10)
        try:
            rows=coordinator.drive(b.group(jobs),2,2)
            self.assertTrue(observed.is_set())
            self.assertEqual([r['status'] for r in rows],['scheduled']*3)
        finally:
            coordinator.log.close()

    def test_timing_fields_keep_waits_separate(self):
        item=example(self.root,'tiktok')
        d=Driver(item.site)
        r=b.run([item],root=self.state,drivers={item.site:d},execute=True)
        row,=r['rows']
        for field in ('pre_upload_s','selected_to_transfer_seen_s','transfer_seen_to_ready_s',
                      'final_queue_s','final_check_s','submit_to_readback_s'):
            self.assertGreaterEqual(row[field],0)
