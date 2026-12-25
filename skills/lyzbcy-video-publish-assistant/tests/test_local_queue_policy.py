"""Synthetic settings, fake drivers, no system settings or actual uploads."""
import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from test_batch_pipeline import Driver, example
import batch_pipeline
import channel_routes
import fastlane
from fast_publish import platform_queues
import local_queue_policy as policy
from matrix_resume import pending
from publish import Publisher


class HoldTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        home = patch.object(Path, 'home', return_value=self.root)
        home.start()
        self.addCleanup(home.stop)
        self.config = self.root/'.config'/'lyzbcy-video-publish-assistant'/'queue.json'
        self.config.parent.mkdir(parents=True)

    def hold(self, *sites):
        self.config.write_text(json.dumps({'paused': list(sites)}), encoding='utf-8')

    def test_default_manual_and_aliases(self):
        self.assertFalse(policy.paused('youtube'))
        self.hold(' RedNote ', 'YouTube')
        for name in ('xhs','小红书','xiaohongshu','YOUTUBE'):
            self.assertTrue(policy.paused(name))
        self.assertFalse(policy.paused('x'))
        self.hold()
        self.assertFalse(policy.paused('youtube'))

    def test_malformed_settings_fail_closed(self):
        for bad in ['{', 'null', '{}', '{"paused":"x"}', '{"paused":[false]}', '{"paused":[" "]}']:
            self.config.write_text(bad)
            with self.assertRaises(ValueError):
                policy.require_active('x')

    def test_isolate_platform_and_keep_attempt_history(self):
        self.hold('x')
        worker = Mock(return_value=True)
        rows = [dict(platform=k,session=k,video_sha256='a'*64) for k in ['x','youtube']]
        r = platform_queues(rows,worker)
        worker.assert_called_once_with(rows[1])
        self.assertEqual(r['x'][0]['status'],'local_pause')
        self.assertEqual(platform_queues([dict(rows[0],upload_attempted=True)],worker)['x'][0]['status'],'readback_only')
        episodes = [dict(episode=i,platforms={'x':row}) for i,row in enumerate([{},dict(submission_attempted=True)])]
        self.assertEqual([r['next'] for r in pending(dict(episodes=episodes))],['query_only'])

    def test_preflight_and_submit_stop_before_browser(self):
        self.hold('douyin','tiktok')
        p = object.__new__(Publisher)
        p.p='douyin'
        p.j={}
        for action in ['save','submit','upload']:
            with self.assertRaisesRegex(ValueError,'paused'):
                p.run(action)
        with self.assertRaisesRegex(ValueError,'paused'):
            channel_routes.prepare(None,1,'tiktok',{},self.root,2)
        manifest=self.root/'manifest'
        manifest.write_text('{}')
        with patch.object(fastlane,'check',return_value={}),patch.object(fastlane,'stage') as stage:
            result=fastlane.batch(manifest,self.root,{'tabs':{'douyin':{}}},launch=True)
            self.assertEqual(result['blocked'],'no_active_routes')
            stage.assert_not_called()

    def test_generic_media_needs_destination_and_confirm_stays_readable(self):
        self.hold('x')
        policy.check_extension('x-confirm',{})
        policy.check_extension('image-sequential',dict(platform='douyin'))
        for action,plan in [('media-drop',{}),('x-prepare',dict(platform='youtube')),('image-sequential-drop',dict(platform='x'))]:
            with self.assertRaises(ValueError):
                policy.check_extension(action,plan)

    def test_pipeline_isolation(self):
        jobs=[example(self.root,'tiktok'), example(self.root,'youtube',2)]
        drivers={j.site:Driver(j.site,i+1) for i,j in enumerate(jobs)}
        self.hold('tiktok')
        self.assertEqual(batch_pipeline.run(jobs)['lanes'],{'youtube':1})
        out=batch_pipeline.run(jobs,root=self.root/'state',drivers=drivers,execute=True)
        self.assertEqual(drivers['tiktok'].log,[])
        self.assertEqual(out['counts'],{'local_pause':1,'scheduled':1})

    def test_pause_during_final_check_prevents_click_and_retry(self):
        j=example(self.root,'tiktok')
        d=Driver('tiktok')
        original=d.final_check
        def stop(job,native):
            self.hold('tiktok')
            return original(job,native)
        d.final_check=stop
        for _ in range(2):
            batch_pipeline.run([j],root=self.root/'state',drivers={j.site:d},execute=True)
        self.assertFalse(d.sent)
        self.assertEqual(d.log.count('upload 1'),1)
        self.assertEqual(d.log.count('probe 1'),1)
