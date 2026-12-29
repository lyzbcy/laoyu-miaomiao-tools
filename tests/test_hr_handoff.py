from pathlib import Path
import runpy
import unittest


decide = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                          "skills/lyzbcy-hr-agent/scripts/handoff.py"))["decide"]


class TestHandoff(unittest.TestCase):
    def test_warn(self):
        base = dict(slot=1000, end=1800, boot=100, eligible=True)
        for t in [699, 700, 999, 1000]:
            self.assertEqual(decide(now=t, **base), "warn" if 700 <= t < 1000 else "hold")
        self.assertEqual(decide(now=701, warned=True, **base), "hold")

    def test_resume(self):
        base = dict(now=1400, slot=1000, end=1800, boot=1001, previous=100,
                    eligible=True, checkpoint=True, warned=True)
        self.assertEqual(decide(**base), "resume")
        for change in [dict(boot=100), dict(boot=999), dict(boot=1300), dict(now=1800),
                       dict(previous=None), dict(previous=True), dict(now=1000),
                       dict(checkpoint=False), dict(warned=False), dict(eligible=False),
                       dict(resumed=True), dict(stopped=True), dict(eligible=1)]:
            with self.subTest(change=change):
                self.assertEqual(decide(**{**base, **change}), "hold")
