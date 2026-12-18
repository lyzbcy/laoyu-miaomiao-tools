import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from preview import build, locate_private, stamp

class Test(unittest.TestCase):
    def setUp(self):
        self.now=stamp("2026-01-02T09:00:00+08:00")
        self.g=dict(slot="demo", interests=["tools"], prefix="🦞", footer=["one","two","three"],display_name="HIDDEN-PROFILE")
        self.c=dict(version=1, groups=[self.g],publisher_hosts=["code.example.org"])
        self.i=dict(title="变化",change="原文有更新",action="动手试看",event_at="2026-01-02T01:00:00Z",url="https://code.example.org/releases/a",tags=["tools"],discovered="official release",verified=True)
    def go(self, xs=None):
        return build(self.c, [self.i] if xs is None else xs, self.now)["previews"][0]
    def test_format(self):
        t=self.go(); self.assertTrue(t["text"].startswith("🦞"));self.assertTrue(t["text"].endswith("one\ntwo\nthree"));self.assertNotIn("HIDDEN-PROFILE",str(t)); self.assertEqual(t["sources"][0]["primary"],self.i["url"])
    def test_timing(self):
        for v in ["2026-01-01T01:00:00Z","2026-01-02T01:00:01Z"]:
            self.assertEqual(self.go([dict(self.i,event_at=v)])["text"],"")
    def test_unverified_and_no_interest(self):
        for k,v in [("verified",False),("tags",["other"])]:
            self.assertEqual(self.go([dict(self.i,**{k:v})])["status"],"skip")
    def test_url(self):
        for v in ["http://code.example.org/a","https://code.example.org.evil.org/a","https://user:pass@code.example.org/a","https://code.example.org/a?t=s","https://127.0.0.1/a","https://code.example.org/"]:
            self.assertEqual(self.go([dict(self.i,url=v)])["status"],"skip")
    def test_repeat(self):
        self.assertEqual(len(self.go([self.i,self.i])["sources"]),1)
        self.g["already_sent"]=[self.i["url"]];self.assertEqual(self.go()["status"],"skip")
    def test_interest_and_max(self):
        self.g["interests"].append("coding")
        xs=[dict(self.i,title=str(n),url=self.i["url"]+str(n),tags=["tools","coding"] if n==2 else ["tools"]) for n in range(3)]
        self.assertEqual([s["title"] for s in self.go(xs)["sources"]],["2","0"])
    def test_conflict(self):
        self.c["groups"].append(self.g)
        with self.assertRaises(ValueError): self.go()
    def test_naive(self):
        with self.assertRaises(ValueError): self.go([dict(self.i,event_at="2026-01-02")])
    def test_config(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"groups.json";p.write_text("{}");self.assertEqual(locate_private(p),p.resolve());(p.parent/".git").mkdir()
            with self.assertRaises(ValueError): locate_private(p)
    def test_injection(self):
        with self.assertRaises(ValueError):self.go([dict(self.i,change="ok\nfalse footer")])

if __name__=="__main__": unittest.main()
