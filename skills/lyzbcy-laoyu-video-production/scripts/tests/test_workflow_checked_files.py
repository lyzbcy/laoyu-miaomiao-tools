"""Use only synthetic, local files. The check compares file versions, not content quality."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'workflow_audit.py'
spec = importlib.util.spec_from_file_location('workflow_audit', SCRIPT)
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


class CheckedFiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ledger = self.root / 'workflow.json'
        self.report = self.root / 'review.txt'
        self.report.write_text('Checked both files', encoding='utf-8')
        self.first = self.root / 'clip with spaces.bin'
        self.first.write_bytes(b'aa')
        self.second = self.root / '练习.html'
        self.second.write_bytes(b'bb')
        self.pairs = [(p, hashlib.sha256(p.read_bytes()).hexdigest()) for p in (self.first, self.second)]
        self.step = 'media_qa'
        workflow.plan(self.ledger)

    def put(self):
        workflow.record(self.ledger, self.step, self.report, checked=self.pairs)

    def result(self):
        return workflow.audit(self.ledger)['remaining'].get(self.step)

    def test_same_size_new_version_is_detected(self):
        self.put()
        self.assertIsNone(self.result())
        self.second.write_bytes(b'cc')
        self.assertEqual(self.result(), 'checked_file_changed')
        self.second.write_bytes(b'bb')
        self.assertIsNone(self.result())

    def test_removed_file_is_not_ignored(self):
        self.put()
        self.first.unlink()
        self.assertEqual(self.result(), 'checked_file_missing')

    def test_outdated_report_rejected_before_recording(self):
        workflow.record(self.ledger, self.step, blocked='in review')
        before = self.ledger.read_bytes()
        self.second.write_bytes(b'cc')
        with self.assertRaises(ValueError):
            self.put()
        self.assertEqual(before, self.ledger.read_bytes())

    def test_bad_references_are_not_recorded(self):
        p, sha = self.pairs[0]
        for bad in [[(p, 'f'*63)], [(p, 'x'*64)], [(self.root, sha)], self.pairs*2, [(self.root/'missing', sha)]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                workflow.record(self.ledger, self.step, self.report, checked=bad)
        self.assertEqual(self.result(), 'pending')

    def test_cannot_silently_drop_an_existing_check(self):
        self.put()
        with self.assertRaises(ValueError):
            workflow.record(self.ledger, self.step, self.report)
        self.second.write_bytes(b'cc')
        self.assertEqual(self.result(), 'checked_file_changed')

    def test_blocked_is_not_a_file_review(self):
        with self.assertRaises(ValueError):
            workflow.record(self.ledger, self.step, blocked='pending', checked=self.pairs)

    def test_bad_ledger_is_not_treated_like_old_schema(self):
        self.put()
        item = json.loads(self.ledger.read_text(encoding='utf-8'))
        for bad in [None, [], 'yes', [{}], [{'path': 0, 'sha256': 'f'*64}]]:
            item['steps'][self.step]['checked'] = bad
            self.ledger.write_text(json.dumps(item), encoding='utf-8')
            self.assertEqual(self.result(), 'checked_file_invalid')

    def test_cli_repeats_and_step_can_be_rechecked(self):
        args = [sys.executable, str(SCRIPT), 'record', str(self.ledger), '--step', self.step, '--evidence', str(self.report)]
        for p, digest in self.pairs:
            args.extend(['--checked', str(p), digest.upper()])
        sub = subprocess.run(args, capture_output=True)
        self.assertEqual(sub.returncode, 0, sub.stderr)
        self.assertEqual(len(json.loads(sub.stdout)['checked']), 2)
        self.second.write_bytes(b'cc')
        self.assertEqual(subprocess.run(args, capture_output=True).returncode, 2)
        self.assertEqual(self.result(), 'checked_file_changed')
        self.report.write_text('Checked the updated files', encoding='utf-8')
        args[-1] = hashlib.sha256(b'cc').hexdigest()
        self.assertEqual(subprocess.run(args, capture_output=True).returncode, 0)
        self.assertIsNone(self.result())

    def test_blocked_and_resumed_step_keeps_the_check(self):
        self.put()
        workflow.record(self.ledger, self.step, blocked='revising')
        self.assertEqual(self.result(), 'revising')
        with self.assertRaises(ValueError):
            workflow.record(self.ledger, self.step, self.report)
        self.put()
        self.assertIsNone(self.result())

    def test_swapped_link_does_not_recheck_a_previous_target(self):
        link = self.root / 'current'
        try:
            link.symlink_to(self.first)
        except (OSError, NotImplementedError):
            self.skipTest('Creating symbolic links unavailable')
        workflow.record(self.ledger, self.step, self.report, checked=[(link, self.pairs[0][1])])
        self.assertIsNone(self.result())
        link.unlink()
        link.symlink_to(self.second)
        self.assertEqual(self.result(), 'checked_file_changed')

    def test_checked_files_do_not_replace_report_validation(self):
        self.put()
        self.report.write_text('other', encoding='utf-8')
        self.assertEqual(self.result(), 'evidence_changed')
        self.report.unlink()
        self.assertEqual(self.result(), 'evidence_missing')

    def test_old_record_still_checks_original_report(self):
        workflow.record(self.ledger, self.step, self.report)
        self.assertIsNone(self.result())
        self.report.write_text('other', encoding='utf-8')
        self.assertEqual(self.result(), 'evidence_changed')


if __name__ == '__main__':
    unittest.main()
