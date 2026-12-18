import copy
import hashlib
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from render_pair import create, normalize, sequence
from pair_layout import visuals


class PairTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT/"examples/fictional-pair.json").read_text(encoding="utf8"))
        self.now = datetime.fromisoformat("2026-01-02T09:05:00+08:00")
        self.a, self.b = self.raw["boards"]
        self.first, self.second = self.a["entries"][:2]

    def run_pair(self):
        return normalize(self.raw, self.now)

    def test_full_sample(self):
        pair = self.run_pair()
        self.assertEqual([len(b["entries"]) for b in pair["boards"]], [12, 12])
        self.assertEqual(sum("focus" in i for b in pair["boards"] for i in b["entries"]), 8)
        self.assertEqual(pair["actions"], 20)

    def test_rank_after_sort(self):
        self.first["value"] = 1
        pair = self.run_pair()
        self.assertEqual(pair["light"]["label"], "左榜 12")
        self.assertIn("左榜 12", sequence(pair, "new")[2])
        self.assertEqual(pair["boards"][1]["entries"][0]["label"], "右榜 01")

    def test_real_rank_gaps(self):
        self.b["scope"] = "original"
        for i, row in enumerate(self.b["entries"]):
            del row["value"]
            row["rank"] = 13+i*2
        self.raw["light"]["url"] = self.b["entries"][1]["url"]
        self.assertEqual(self.run_pair()["light"]["label"], "右榜 15")
        self.b["entries"][0]["rank"] = 15
        with self.assertRaises(ValueError):
            self.run_pair()

    def test_short_board_no_padding(self):
        self.raw["boards"] = [self.a]
        self.a["entries"] = [self.first]
        self.first["focus"]["people"] = self.first["focus"]["people"][:1]
        self.assertEqual(self.run_pair()["actions"], 1)
        self.a["entries"] = []
        with self.assertRaises(ValueError):
            self.run_pair()

    def test_ineligible(self):
        for changes in ({"verified": False}, {"url": self.second["url"]}, {"rank": 1},
                        {"value": -1}, {"event_at": "2026-01-01T09:00:00+08:00"},
                        {"event_at": "2026-01-02T08:59:00+08:00"}):
            with self.subTest(changes=changes):
                report = copy.deepcopy(self.raw)
                report["boards"][0]["entries"][0].update(changes)
                with self.assertRaises(ValueError):
                    normalize(report, self.now)

    def test_wrong_focus(self):
        del self.first["focus"]
        with self.assertRaises(ValueError):
            self.run_pair()

    def test_no_generic_duplicate_actions(self):
        people = self.first["focus"]["people"]
        people[0]["action"] = people[1]["action"]
        with self.assertRaises(ValueError):
            self.run_pair()

    def test_no_live_without_receipt(self):
        self.raw["kind"] = "live"
        self.raw["research"].update(model_id="test-run", evidence="runtime-response")
        with self.assertRaisesRegex(ValueError, "receipt"):
            self.run_pair()

    def test_prior(self):
        issue = self.run_pair()
        self.assertEqual(sequence(issue, "unknown"), [])
        self.assertEqual(sequence(issue, "both-seen"), [])
        self.assertNotIn("02-deep.svg", sequence(issue, "deep-seen"))
        self.assertEqual(sequence(issue, "new")[1::2], ["01-light.svg", "02-deep.svg"])

    def test_output_and_escaping(self):
        self.raw["light"]["hook"] = "<g>&"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"preview"
            data = create(self.raw, out, self.now)
            self.assertTrue(data["preview_only"])
            self.assertEqual(data["sequence"], [])
            for name, sha in data["sha256"].items():
                payload = (out/name).read_bytes()
                self.assertEqual(hashlib.sha256(payload).hexdigest(), sha)
                root = ET.fromstring(payload)
                text = "".join(root.itertext())
                self.assertIn("未联网，合成演练", text)
                self.assertIn("左榜 01", text)
                if name.startswith("01"):
                    self.assertIn("<g>&", text)
            with self.assertRaises(FileExistsError):
                create(self.raw, out, self.now)

    def test_private_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp).resolve()/"visual.json"
            for invalid in ({"hero": "../cover.png"}, {"account": "example"}):
                f.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    visuals(f)
