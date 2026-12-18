import hashlib,io,json,os,sys,tempfile,unittest,hmac
from unittest.mock import patch
from datetime import datetime
from pathlib import Path
from PIL import Image

base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/"scripts"))
from render_board import joined, create
from render_radial import canonical

class BoardTests(unittest.TestCase):
    def setUp(self):
        self.r=json.loads((base/"examples"/"fictional-board.json").read_text())
        self.now=datetime.fromisoformat("2026-01-02T09:15:00+08:00")
    def go(self):
        return joined(self.r,self.now)
    def test_independent_nonconsecutive_ranks_with_editorial_refs(self):
        b=self.go(); self.assertEqual([[e["rank"] for e in x["entries"]] for x in b["boards"]],[[1,3,11],[2,8,17]])
        self.assertEqual([[e["news_index"] for e in x["entries"] if e["news_index"]] for x in b["boards"]],[[1],[3]])
        self.assertEqual(len(b["map_topics"]),3)
    def test_rank_does_not_equal_editorial_index(self):
        self.r["board_snapshots"][0]["ranked"][1]["rank"]=2
        with self.assertRaisesRegex(ValueError,"do not match"): self.go()
    def test_search_inside_rank_incorrect(self):
        self.r["board_snapshots"][0]["ranked"][1]["news_index"]=2
        with self.assertRaisesRegex(ValueError,"do not match"):self.go()
    def test_bad_tz_or_time_refuses(self):
        self.r["board_snapshots"][0]["observed_at"]="2026-01-02T08:16:40+08:00"
        with self.assertRaises(ValueError): self.go()
    def test_missing_snapshot_refuses(self):
        self.r["board_snapshots"].pop(0)
        with self.assertRaisesRegex(ValueError,"missing platform"):self.go()
    def test_unverified_or_none_claims_no_action(self):
        self.r["map_topics"][1]["audience_keywords"]["creator"]="去投放"
        with self.assertRaisesRegex(ValueError,"uncertain"):self.go()
    def test_not_faking_board_while_valid_non_ranked_entries(self):
        self.r["map_topics"]=self.r["map_topics"][1:2]
        self.r["board_snapshots"]=[]
        a=self.go()
        self.assertEqual(a["boards"],[]);self.assertEqual(a["map_topics"][0]["index"],2)
    def test_invalid_snapshot_evidence(self):
        self.r["board_snapshots"][0]["evidence_ref"]="private-looking"
        with self.assertRaises(ValueError):self.go()
    def test_duplicate_rank_is_not_silently_dropped(self):
        self.r["board_snapshots"][0]["ranked"][1]["rank"]=1
        with self.assertRaisesRegex(ValueError,"unique"):self.go()
    def test_live_without_external_receipt_refuses_and_signed_data_cannot_be_changed(self):
        self.r["kind"]="live"
        self.r["research"].update(model_id="example-model-test-only",evidence="runtime-response")
        with self.assertRaises(ValueError):self.go()
        key=b"_"*32;s={k:self.r["research"][k] for k in ("provider","model_id","completed_at","run_id")}
        s.update(schema=1,retrieval="public-web",report_sha256=hashlib.sha256(canonical(self.r)).hexdigest())
        s["hmac_sha256"]=hmac.new(key,canonical(s),hashlib.sha256).hexdigest()
        self.assertTrue(joined(self.r,self.now,s,key)["retrieval_verified"])
        self.r["board_snapshots"][0]["ranked"][0]["title"]="篡改后的标题"
        with self.assertRaisesRegex(ValueError,"signed research batch"):joined(self.r,self.now,s,key)
    def test_fixture_refused_before_outbox_or_files(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"forbidden"
            with self.assertRaisesRegex(ValueError,"QA folder"):
                create(self.r,Path("/no-font-required"),{},out,self.now,stage_preview=True)
            self.assertFalse(out.exists())
    @unittest.skipUnless(os.environ.get("DIGEST_TEST_FONT"),"set font for actual PNG and mock runtime receipt")
    def test_signed_preview_registers_only_in_isolated_outbox(self):
        self.r["kind"]="live"
        self.r["research"].update(model_id="example-integration-only",evidence="runtime-response")
        key=b"_"*32;s={k:self.r["research"][k] for k in ("provider","model_id","completed_at","run_id")}
        s.update(schema=1,retrieval="public-web",report_sha256=hashlib.sha256(canonical(self.r)).hexdigest())
        s["hmac_sha256"]=hmac.new(key,canonical(s),hashlib.sha256).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            box=root/".local"/"share"/"laoyu-group-ai-digest"/"outbox"
            box.mkdir(mode=0o700,parents=True)
            with patch("retain_images.production_home",return_value=str(root)):
                m=create(self.r,os.environ["DIGEST_TEST_FONT"],{},root/"isolated",self.now,s,key,stage_preview=True)
            staged=box/"ai-digest-20260102-preview.png"
            self.assertEqual(hashlib.sha256(staged.read_bytes()).hexdigest(),m["image_sha256"])
            self.assertFalse((box/"ai-digest-20260102-final.png").exists())
    @unittest.skipUnless(os.environ.get("DIGEST_TEST_FONT"),"set font for actual PNG QA")
    def test_png_dimensions_metadata_and_non_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/"qa";f=os.environ["DIGEST_TEST_FONT"]
            a=create(self.r,f,{"watermark":"示例工作室"},q,self.now)
            x=(q/"digest.png").read_bytes();m=Image.open(io.BytesIO(x))
            self.assertEqual(m.size,(1600,1940));self.assertFalse(m.info)
            self.assertEqual(hashlib.sha256(x).hexdigest(),a["image_sha256"])
            self.assertTrue(a["preview_only"]); self.assertEqual(a["output_kind"],"OFFLINE_FIXTURE")
            with self.assertRaises(FileExistsError): create(self.r,f,{},q,self.now)
if __name__=="__main__":unittest.main()
