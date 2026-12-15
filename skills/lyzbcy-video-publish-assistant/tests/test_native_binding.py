"""Local fake drivers only. No account, browser or service is involved."""
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock
from test_batch_pipeline import Driver, b, example, proof

A = 'A0000000001'
B = 'B0000000002'


class NativeBinding(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.j = example(self.home, 'youtube')
        self.d = Driver(self.j.site)
        self.root = self.home/'local'

    def execute(self, *jobs, **opts):
        return b.run(jobs or [self.j], root=self.root, drivers={'youtube': self.d},
                     execute=True, **opts)

    def prior(self):
        data = b.Ledger(self.root)
        try:
            return data.prior(self.j)
        finally:
            data.close()

    def test_replaced_processing_object_cannot_submit(self):
        self.d.poll = Mock(side_effect=[proof(self.j,A,status='processing',transferred=True),
                                       proof(self.j,B,status='ready',transferred=True)])
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.assertFalse(self.d.sent)
        self.assertEqual(self.prior()[1], A)
        self.d.readback = Mock(return_value=None)
        self.assertEqual(self.execute()['counts'], {'readback_only':1})
        self.d.readback.assert_called_once_with(self.j, A)
        self.assertEqual(self.d.log.count('upload 1'), 1)

    def test_disappearing_or_missing_id_cannot_submit(self):
        self.d.prepare = lambda j:proof(j,A,status='bound')
        self.d.poll = lambda j,n:proof(j,None,status='ready',transferred=True)
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.assertEqual(self.prior()[1], A)
        self.assertFalse(self.d.sent)

    def test_new_youtube_submission_requires_id(self):
        self.d.poll = lambda j,n:proof(j,None,status='ready',transferred=True)
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.assertFalse(self.d.sent)

    def test_reject_url_blank_and_bad_ids(self):
        for i, bad in enumerate(['https://example.org/item', '', True, 'a b', 'not11', 'abc\ndeFgHij'], 2):
            job = example(self.home, 'youtube', i)
            self.d.poll = lambda j,n:proof(j,bad,status='ready',transferred=True)
            self.assertEqual(self.execute(job)['counts'], {'inspect':1})
        self.assertFalse(self.d.sent)

    def test_id_cannot_be_recycled_across_episodes(self):
        j2 = example(self.home, 'youtube', 2)
        self.d.poll = lambda j,n:proof(j,A,status='ready',transferred=True)
        self.assertEqual(self.execute(self.j,j2)['counts'], {'scheduled':1, 'inspect':1})
        self.assertNotIn('submit 2', self.d.log)

    def test_abort_if_changed_at_final(self):
        self.d.poll = lambda j,n:proof(j,A,status='ready',transferred=True)
        self.d.final_check = lambda j,n:Driver.final_check(self.d,j,B)
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.assertEqual(self.prior()[1], A)
        self.assertFalse(self.d.sent)

    def test_keep_id_if_preparation_or_final_times_out(self):
        self.d.upload = lambda j:proof(j,A,status='bound')
        self.d.prepare = Mock(side_effect=TimeoutError())
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.assertEqual(self.prior(), ('upload_attempted',A))
        self.assertFalse(self.d.sent)

    def test_no_new_click_after_slow_gate(self):
        def final(j,n):
            time.sleep(.15)
            return Driver.final_check(self.d,j,n)
        self.d.final_check = final
        self.assertEqual(self.execute(timeout=.09)['counts'], {'inspect':1})
        self.assertFalse(self.d.sent)

    def test_optional_edit_after_transfer_is_once_and_fresh(self):
        self.d.poll = Mock(side_effect=[proof(self.j,A,status='edit_ready',transferred=True),
                                       proof(self.j,A,status='ready',transferred=True)])
        self.d.finish_prepare = Mock(return_value=proof(self.j,A,status='prepared'))
        result = self.execute(timeout=1)
        self.assertEqual(result['counts'], {'scheduled':1})
        self.d.finish_prepare.assert_called_once_with(self.j,A)
        self.assertIsNotNone(result['rows'][0]['finish_prepare_s'])
        self.assertEqual(self.d.log.count('submit 1'),1)

    def test_only_one_edit_even_after_crash(self):
        self.d.poll = Mock(return_value=proof(self.j,A,status='edit_ready',transferred=True))
        self.d.finish_prepare = Mock(return_value=proof(self.j,A,status='prepared'))
        self.assertEqual(self.execute(timeout=.4)['counts'], {'inspect':1})
        self.assertEqual(self.execute(timeout=.4)['counts'], {'readback_only':1})
        self.d.finish_prepare.assert_called_once()
        self.assertFalse(self.d.sent)

    def test_no_edit_on_uncertain_context(self):
        self.d.poll = Mock(return_value=proof(self.j,A,status='edit_ready',transferred=False))
        self.d.finish_prepare = Mock()
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.d.finish_prepare.assert_not_called()

    def test_edit_does_not_hold_upload_slot_or_final_lock(self):
        first = self.d
        second = Driver('douyin', 2)
        j2 = example(self.home, 'douyin')
        finished = threading.Event()
        def edit(j,n):
            if not finished.wait(2):
                raise TimeoutError('Other site never submitted')
            return proof(j,n,status='prepared')
        first.finish_prepare = edit
        first.poll = Mock(side_effect=[proof(self.j,A,status='edit_ready',transferred=True),
                                      proof(self.j,A,status='ready',transferred=True)])
        original = second.submit
        def delivered(j,n):
            original(j,n)
            finished.set()
        second.submit = delivered
        result = b.run([self.j,j2], root=self.root, drivers={'youtube':first,'douyin':second},
                       max_uploads=1, workers=2, execute=True)
        self.assertEqual(result['counts'], {'scheduled':2})

    def test_mismatched_id_in_post_edit_stops(self):
        self.d.poll = Mock(return_value=proof(self.j,A,status='edit_ready',transferred=True))
        self.d.finish_prepare = Mock(return_value=proof(self.j,B,status='prepared'))
        self.assertEqual(self.execute(timeout=.4)['counts'], {'inspect':1})
        self.d.finish_prepare.assert_called_once()
        self.assertEqual(self.prior()[1], A)
        self.assertFalse(self.d.sent)


    def test_ambiguous_probe_still_blocks_a_new_selection(self):
        self.d.probe = lambda j:dict(status='existing',account=j.account,native_id='invalid')
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.d = Driver('youtube')
        self.assertEqual(self.execute()['counts'], {'readback_only':1})
        self.assertEqual(self.d.log,['read 1'])

    def test_after_transfer_cannot_revert_to_uploading(self):
        self.d.poll = Mock(side_effect=[proof(self.j,A,status='processing',transferred=True),
                                       proof(self.j,A,status='processing',transferred=False),
                                       proof(self.j,A,status='ready',transferred=True)])
        self.assertEqual(self.execute()['counts'], {'inspect':1})
        self.assertFalse(self.d.sent)
