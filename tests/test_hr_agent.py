import runpy
import unittest
from pathlib import Path

decide = runpy.run_path(str(Path(__file__).resolve().parents[1] / "skills" /
                              "lyzbcy-hr-agent" / "scripts" / "check.py"))["decide"]


class QuotaTest(unittest.TestCase):
    def test_first_or_unchanged_full(self):
        self.assertEqual(decide(None, 100)["action"], "baseline")
        self.assertEqual(decide(100, 100)["action"], "check")

    def test_refill_and_stop_latch(self):
        for percent in (0, 38.5, 99):
            self.assertEqual(decide(percent, 100)["action"], "stop")
        self.assertEqual(decide(100, 97, stopped=True)["action"], "stop")
        self.assertEqual(decide(None, None, changed=True, stopped=True)["action"], "stop")

    def test_uncertain_or_unavailable(self):
        for percent in (None, -1, 101, float("nan"), 0):
            self.assertEqual(decide(25, percent)["action"], "hold")
        self.assertEqual(decide(25, 100, changed=True)["action"], "hold")
        self.assertEqual(decide(25, 98)["action"], "verify")

    def test_pace(self):
        self.assertEqual(decide(42, 40, minutes=120)["points_per_hour"], 20)
        self.assertEqual(decide(42, 40, minutes=-30), {"action": "check"})


if __name__ == "__main__":
    unittest.main()
