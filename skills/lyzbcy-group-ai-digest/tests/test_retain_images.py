import unittest, tempfile, pathlib, os, fcntl
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from retain_images import sweep,TTL,publish_finalized,release_after_delivery
class Retention(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
  self.home=pathlib.Path(self.tmp.name).resolve(); self.out=self.home/'.local/share/laoyu-group-ai-digest/outbox'; self.out.mkdir(parents=True,mode=0o700); self.now=1_800_000_000_000_000_000
 def put(self,n,age):
  p=self.out/n; p.write_bytes(b'fixture'); t=self.now-age; os.utime(p,ns=(t,t)); return p
 def go(self,apply=True): return sweep(str(self.home),apply,self.now)
 def generated(self,n):
  src=self.home/'source'; src.write_bytes(b'valid'); sha=publish_finalized(src,n,_home=str(self.home)); return self.out/n,sha
 def test_ownership_proof_and_queue(self):
  p,sha=self.generated('ai-digest-20261217-final.png'); self.now=p.stat().st_mtime_ns+TTL
  self.assertEqual(self.go()['deleted'],0)
  with self.assertRaises(ValueError): release_after_delivery(p.name,sha,_home=str(self.home))
  with self.assertRaises(ValueError): release_after_delivery(p.name,'wrong',no_pending_consumers=True,_home=str(self.home))
  release_after_delivery(p.name,sha,no_pending_consumers=True,_home=str(self.home)
  ); self.assertEqual(self.go()['deleted'],1)
 def test_no_clobber(self):
  p=self.put('ai-digest-20261217-final.png',TTL+1)
  with self.assertRaises(FileExistsError): self.generated(p.name)
  self.assertEqual(self.go()['deleted'],0); self.assertTrue(p.exists())
 def test_replaced(self):
  p,_=self.generated('ai-digest-20261217-preview.png'); p.unlink(); self.put(p.name,TTL+1)
  self.assertEqual(self.go()['deleted'],0)
 def test_threshold(self):
  p,_=self.generated('ai-digest-20261217-preview-qq.png'); q,_=self.generated('ai-digest-20261217-preview-douyin.webp')
  self.now=p.stat().st_mtime_ns+TTL-1; self.assertEqual(self.go()['eligible'],0)
  self.now=p.stat().st_mtime_ns+TTL; self.assertEqual(self.go(False)['eligible'],1); self.assertTrue(p.exists())
  self.assertEqual(self.go()['deleted'],1); self.assertFalse(p.exists())
  self.now=q.stat().st_mtime_ns-1; self.assertEqual(self.go()['eligible'],0)
  self.now=q.stat().st_mtime_ns+TTL+1; self.assertEqual(self.go()['deleted'],1)
 def test_unknown(self):
  for name in ['ai-digest-20260231-final.png','ai-digest-20261217-final.png.part','ai-digest-20261217-final.json','template.png','logo.png','receipt.json','selected.png']: self.put(name,TTL+1)
  self.assertEqual(self.go()['deleted'],0)
 def test_links(self):
  target=self.home/'external.png'; target.write_bytes(b'keep')
  (self.out/'ai-digest-20261217-final.png').symlink_to(target); p=self.put('ai-digest-20261217-preview.png',TTL+1); os.link(p,self.home/'keep'); self.assertEqual(self.go()['deleted'],0); self.assertTrue(target.exists() and p.exists())
 def test_path(self):
  old=self.out.rename(self.home/'old'); self.out.symlink_to(old,target_is_directory=True)
  with self.assertRaises(OSError): self.go()
 def test_ancestor(self):
  old=(self.home/'.local').rename(self.home/'old'); (self.home/'.local').symlink_to(old,target_is_directory=True)
  with self.assertRaises(OSError): self.go()
 def test_permissions(self):
  self.out.chmod(0o777)
  with self.assertRaises(PermissionError): self.go()
 def test_busy(self):
  p,_=self.generated('ai-digest-20261217-preview.png'); self.now=p.stat().st_mtime_ns+TTL
  with p.open() as h:
   fcntl.flock(h,fcntl.LOCK_EX); self.assertEqual(self.go()['busy'],1)
  d=os.open(self.out,os.O_RDONLY)
  try: fcntl.flock(d,fcntl.LOCK_EX); self.assertEqual(self.go()['busy'],1)
  finally: os.close(d)
  self.assertTrue(p.exists())
if __name__=='__main__': unittest.main()
