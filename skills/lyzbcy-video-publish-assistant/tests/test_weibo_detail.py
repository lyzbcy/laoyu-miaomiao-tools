"""Synthetic offline readback cases. No account or network required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from weibo_detail import verify_detail


class DetailTests(unittest.TestCase):
    def setUp(self):
        self.r = dict(platform='weibo', mode='immediate', submission_attempted=True,
                      status='submission_pending_readback', description='Sample\nSecond line\n#Tag#')
        self.p = dict(uid='000', id='example', media='0001', visibility=0, type='video',
                      duration=12, text='Sample\nSec… \u200b')
        self.d = dict(self.p, url='https://weibo.com/000/example', text=self.r['description'])

    def check(self, items=None):
        return verify_detail(self.r, [self.p] if items is None else items, self.d,
                             uid='000', duration=12.4)

    def test_unique_and_read_only(self):
        before = deepcopy((self.r, self.p, self.d))
        self.assertEqual(self.check()['text'], self.r['description'])
        self.assertEqual(before, (self.r, self.p, self.d))

    def test_ambiguous_or_absent(self):
        for rows in ([], [self.p, dict(self.p, id='other')], [dict(self.p, uid='001')]):
            with self.assertRaises(ValueError):
                self.check(rows)

    def test_mismatches(self):
        for key, value in [('url', 'https://example.invalid'), ('uid', '001'), ('id', 'other'),
                           ('media', '0002'), ('text', 'Sample\nSecond line'), ('type', 'image'),
                           ('visibility', 1), ('visibility', False), ('duration', float('nan')),
                           ('duration', 15)]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                verify_detail(self.r, [self.p], {**self.d, key: value}, uid='000', duration=12.4)

    def test_bad_excerpt(self):
        for value in ('Sample\nWrong', 'Sample\nSecond line\n#Tag#', 'Other'):
            with self.assertRaises(ValueError):
                self.check([dict(self.p, text=value)])

    def test_pending_only(self):
        for key, value in [('mode', 'schedule'), ('native_id', 'other'), ('media_id', '0002'),
                           ('submission_attempted', False), ('status', 'upload_started')]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                verify_detail({**self.r, key: value}, [self.p], self.d, uid='000', duration=12.4)


    def test_similar_intro_is_a_different_post(self):
        adjacent = dict(self.p, text='Sample two\nSec…', id='adjacent')
        self.assertEqual(self.check([adjacent, self.p])['id'], self.p['id'])
        with self.assertRaises(ValueError):
            self.check([adjacent])
