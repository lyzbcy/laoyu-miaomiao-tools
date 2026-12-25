import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from final_readback import check


class Readback(unittest.TestCase):
    def setUp(self):
        self.plan = dict(account='demo', title='film', visibility='public', ai='yes',
                         cover_sha256='a'*64, tags=['one','two'], duration=27.8, bytes=590000000)
        self.observed = dict(self.plan, ready=True, attempted=False, preview_duration=27)

    def test_required_evidence(self):
        self.assertEqual(check(self.plan, self.observed), [])
        for key in ['account','title','visibility','ai','cover_sha256','ready','attempted','preview_duration','tags']:
            with self.subTest(key=key):
                observation = self.observed.copy()
                del observation[key]
                self.assertTrue(check(self.plan, observation))

    def test_mismatch(self):
        for k,v in dict(account='', title='file.mp4', tags=['two','one'], ready=1, attempted=0,
                        ai='no', cover_sha256='', visibility='private', max_bytes=512000000,
                        preview_duration=30).items():
            with self.subTest(field=k):
                self.assertTrue(check(self.plan, dict(self.observed, **{k:v})))
        self.assertIn('receipt only', check(self.plan, dict(self.observed, attempted=True)))

    def test_invalid_or_ambiguous_values(self):
        for value in [False, None, 0, -1, float('nan'), float('inf')]:
            self.assertTrue(check(dict(self.plan, duration=value), self.observed))
        self.assertTrue(check(dict(self.plan, cover_sha256='x'), dict(self.observed, cover_sha256='x')))
        self.assertEqual(check(self.plan, dict(self.observed, max_bytes=self.plan['bytes'])), [])
