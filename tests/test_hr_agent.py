import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "lyzbcy-hr-agent"
SCRIPT = SKILL / "scripts" / "check.py"
decide = runpy.run_path(str(SCRIPT))["decide"]
SHELL = shutil.which("pwsh") or shutil.which("powershell")


class QuotaTest(unittest.TestCase):
    def test_first_or_unchanged_full(self):
        self.assertEqual(decide(None, 100)["action"], "baseline")
        self.assertEqual(decide(100, 100)["action"], "check")

    def test_full_without_epoch_evidence_freezes(self):
        for percent in (0, 38.5, 99):
            self.assertEqual(decide(percent, 100)["action"], "verify")
            self.assertEqual(decide(percent, 100, resets=(10, 20))["action"], "verify")
            self.assertEqual(decide(percent, 100, resets=(10, 10),
                                    recheck=[(100, 10)])["action"], "verify")

    def test_stop_latch_dominates_inconsistent_or_missing_data(self):
        self.assertEqual(decide(100, 97, stopped=True)["action"], "stop")
        self.assertEqual(decide(None, None, changed=True, stopped=True)["action"], "stop")

    def test_nonconsecutive_full_readings_do_not_end_watch(self):
        readings = [(40, 10), (100, 20), (40, 10), (39, 10)]
        for n in range(4):
            result = decide(40, 100, resets=(10, 20), recheck=readings[:n])
            self.assertEqual(result, {"action": "verify"})
        self.assertEqual(decide(40, 100, resets=(10, 20), recheck=readings,
                                minutes=120), {"action": "check", "points_per_hour": 19.5})

    def test_confirmed_new_period_even_after_partial_consumption(self):
        for base, first, second in [(0, 100, 100), (40, 100, 99), (47, 89, 88), (6, 7, 7)]:
            self.assertEqual(decide(base, first, resets=(10, 20),
                                    recheck=[(second, 20)]), {"action": "stop"})

    def test_epoch_shift_alone_or_two_different_epochs(self):
        self.assertEqual(decide(40, 39, resets=(10, 20),
                                recheck=[(38, 20)])["action"], "verify")
        self.assertEqual(decide(40, 100, resets=(10, 20),
                                recheck=[(100, 30)])["action"], "verify")
        self.assertEqual(decide(40, 100, resets=(10, 9))["action"], "hold")

    def test_uncertain_or_unavailable(self):
        for percent in (None, -1, 101, float("nan"), float("inf"), True, 0):
            self.assertEqual(decide(25, percent)["action"], "hold")
        self.assertEqual(decide(25, 100, changed=True, resets=(10, 20),
                                recheck=[(100, 20)])["action"], "hold")
        self.assertEqual(decide(25, 98)["action"], "verify")
        for invalid in ((None, 20), (99, None), (100, 0)):
            self.assertEqual(decide(25, 100, resets=(10, 20),
                                    recheck=[invalid])["action"], "hold")

    def test_pace(self):
        self.assertEqual(decide(42, 40, minutes=120)["points_per_hour"], 20)
        self.assertEqual(decide(42, 40, minutes=-30), {"action": "check"})

    def test_cli_replay(self):
        base = [sys.executable, str(SCRIPT), "40", "100", "--resets", "1000", "2000"]
        for args, expected in [
            (["--recheck", "40", "1000", "--recheck", "100", "2000"], "verify"),
            (["--recheck", "99", "2000"], "stop"),
            (["--changed"], "hold"),
        ]:
            self.assertEqual(json.loads(subprocess.check_output(base + args))["action"], expected)

    @unittest.skipUnless(SHELL, "PowerShell unavailable")
    def test_offline_resource_thresholds(self):
        subprocess.run([SHELL, "-NoProfile", "-NonInteractive", "-File",
                        str(SKILL / "scripts/resources.ps1"), "-Test"],
                       capture_output=True, check=True, timeout=20)


class PackageTest(unittest.TestCase):
    def test_manifest(self):
        entry = (SKILL / "SKILL.md").read_text(encoding="utf8")
        manifest = json.loads((SKILL / "update.json").read_text(encoding="utf8"))
        self.assertEqual(manifest["name"], SKILL.name)
        self.assertIn('version: "' + manifest["version"] + '"', entry)
        self.assertEqual(set(re.findall(r"^    - (\S+)$", entry, re.M)),
                         set(manifest["sha256"]) | {"update.json"})
        for path, digest in manifest["sha256"].items():
            data = (SKILL / path).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, path)

    def test_release_links_and_site_registry(self):
        site = (ROOT / "docs/index.html").read_text(encoding="utf8")
        info = json.loads((ROOT / "docs/version.json").read_text(encoding="utf8"))
        page = info["pages"]["laoyu-miaomiao-tools"]
        self.assertIn("version: '" + page["version"] + "'", site)
        self.assertIn(page["changes"][0], site)
        urls = re.findall(r'https://github.com/lyzbcy/laoyu-miaomiao-tools/releases/'
                          r'download/v[\d.]+/lyzbcy-hr-agent\.zip', site)
        self.assertGreaterEqual(len(urls), 3)
        self.assertEqual(len(set(urls)), 1)
        row = next(row for row in (ROOT / "README.md").read_text(encoding="utf8").splitlines()
                   if "`lyzbcy-hr-agent`" in row)
        self.assertIn(urls[0], row)
        version = re.search(r"v[\d.]+", row)[0]
        card = site.split('id="lyzbcy-hr-agent"', 1)[1].split("</article>", 1)[0]
        self.assertIn(version, card)
        self.assertIn("lyzbcy-hr-agent（HR Agent 管理员 · " + version + "）", site)


if __name__ == "__main__":
    unittest.main()
