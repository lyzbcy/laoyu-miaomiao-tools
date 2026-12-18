"""Contract and fail-closed tests. Rendering itself is verified on the build host."""
import copy, hmac, hashlib, io, json, os, sys, tempfile, unittest
from datetime import datetime
from pathlib import Path

from PIL import Image

base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/"scripts"))
from render_radial import canonical, create, local_profile, render, render_mobile, validated

class RadialTests(unittest.TestCase):
    def setUp(self):
        self.raw=json.loads((base/"examples"/"fictional-report.json").read_text())
        self.now=datetime.fromisoformat("2026-01-02T09:15:00+08:00")
    def validate(self):
        return validated(self.raw,self.now)
    def test_fixture_export_and_18_impacts(self):
        data=self.validate()
        self.assertEqual(data["kind"],"fixture")
        self.assertEqual(sum(len(it["impacts"]) for it in data["items"]),18)
        self.assertNotIn("live",str(data["research"]))
    def test_missing_audience_fails(self):
        del self.raw["items"][0]["impacts"]["creator"]
        with self.assertRaises(ValueError): self.validate()
    def test_false_impact_as_fact_fails(self):
        self.raw["items"][0]["impacts"]["opc"]["kind"]="fact"
        with self.assertRaises(ValueError): self.validate()
    def test_wrong_rank_fails(self):
        self.raw["items"][0]["discovery"]["method"]="站内搜索"
        with self.assertRaises(ValueError): self.validate()
    def test_stale_event_fails_independently(self):
        self.raw["items"][0]["event_at"]="2026-01-01T07:00:00+08:00"
        with self.assertRaises(ValueError): self.validate()
    def test_stale_discovery_fails_independently(self):
        self.raw["items"][0]["discovery"]["observed_at"]="2026-01-01T07:00:00+08:00"
        with self.assertRaises(ValueError): self.validate()
    def test_fixture_cannot_switch_to_live(self):
        self.raw["kind"]="live"
        self.raw["research"]["evidence"]="runtime-response"
        with self.assertRaises(ValueError): self.validate()
    def test_stale_real_run_fails_without_recycling(self):
        self.raw["kind"]="live"
        self.raw["research"].update(evidence="runtime-response",model_id="example-actual-test")
        self.now=self.now.replace(day=3)
        with self.assertRaises(ValueError): self.validate()
    def test_live_without_runtime_receipt_refuses_claims(self):
        self.raw["kind"]="live"
        self.raw["research"].update(evidence="runtime-response",model_id="example-test-actual")
        with self.assertRaises(ValueError): self.validate()
    def test_live_signing_contract_and_tamper(self):
        self.raw["kind"]="live"
        self.raw["research"].update(evidence="runtime-response",model_id="example-test-actual")
        key=b"synthetic-key-32-byte-test-only!"
        key=(key+b"_")[:32]
        r={k:self.raw["research"][k] for k in ("run_id","completed_at","provider","model_id")}
        r.update(schema=1,retrieval="public-web",report_sha256=hashlib.sha256(canonical(self.raw)).hexdigest())
        r["hmac_sha256"]=hmac.new(key,canonical(r),hashlib.sha256).hexdigest()
        self.assertTrue(validated(self.raw,self.now,r,key)["retrieval_verified"])
        self.raw["items"][0]["fact"]="手工修改后不能接受"
        with self.assertRaises(ValueError): validated(self.raw,self.now,r,key)
    def test_rank_snapshot_required_for_live(self):
        self.raw["kind"]="live"
        self.raw["research"].update(evidence="runtime-response",model_id="example-test-actual")
        del self.raw["items"][0]["discovery"]["evidence_ref"]
        key=b"_"*32
        r={k:self.raw["research"][k] for k in ("run_id","completed_at","provider","model_id")}
        r.update(schema=1,retrieval="public-web",report_sha256=hashlib.sha256(canonical(self.raw)).hexdigest())
        r["hmac_sha256"]=hmac.new(key,canonical(r),hashlib.sha256).hexdigest()
        with self.assertRaisesRegex(ValueError,"snapshot"): validated(self.raw,self.now,r,key)
    def test_original_url_only(self):
        self.raw["items"][0]["source"]["url"]="https://data.example.org/path?cookie=something"
        with self.assertRaises(ValueError): self.validate()
    def test_zero_stories_fails(self):
        self.raw["items"]=[]
        with self.assertRaises(ValueError): self.validate()
    def test_duplicate_source_fails(self):
        self.raw["items"][1]["source"]=self.raw["items"][0]["source"]
        with self.assertRaises(ValueError): self.validate()
    def test_profile_inside_repository_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d).resolve()
            (p/".git").mkdir();x=p/"private.json";x.write_text('{}')
            with self.assertRaises(ValueError): local_profile(x)
    @unittest.skipUnless(os.environ.get("DIGEST_TEST_FONT"),"set a CJK font to verify rendered PNG")
    def test_render_pair_exact_dimensions_evidence_and_no_overwrite(self):
        font=Path(os.environ["DIGEST_TEST_FONT"])
        batch=self.validate()
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"new"
            m=create(self.raw,font,{"watermark":"示例工作室"},out,self.now)
            self.assertEqual(m["output_kind"],"OFFLINE_FIXTURE")
            self.assertFalse(m["sender_invoked"])
            for name,width,k in [("preview.png",1440,"image_sha256"),("mobile.png",750,"mobile_sha256")]:
                p=out/name; b=p.read_bytes()
                im=Image.open(io.BytesIO(b));self.assertEqual(im.width,width);self.assertFalse(im.info)
                self.assertEqual(hashlib.sha256(b).hexdigest(),m[k])
            self.assertEqual(render(batch,font,{"watermark":"示例工作室"}),(out/"preview.png").read_bytes())
            with self.assertRaises(FileExistsError): create(self.raw,font,{},out,self.now)

if __name__=="__main__": unittest.main()
