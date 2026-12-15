import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest import TestCase, mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import update_skill as u


class Update(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'example'
        self.root.mkdir()
        self.old=b"---\n  version: 0.9.0\n---\n"
        (self.root/'SKILL.md').write_bytes(self.old)
        (self.root/'personal.txt').write_bytes(b'keep')
        self.data={'SKILL.md':self.old.replace(b'0.9.0',b'1.4.0'),
                   **{f'scripts/mod{n}.py':str(n).encode() for n in range(10)}}
        self.hashes={k:hashlib.sha256(v).hexdigest() for k,v in self.data.items()}
        self.log=[]

    def fetch(self,key):
        self.log.append(key)
        if key=='update.json':
            return json.dumps(dict(name=self.root.name,version='1.4.0',sha256=self.hashes)).encode()
        return self.data[key]

    def test_concurrency_exact_hash_reuse_force_refresh(self):
        (self.root/'scripts').mkdir()
        (self.root/'scripts/mod0.py').write_bytes(self.data['scripts/mod0.py'])
        barrier=threading.Barrier(4)
        def remote(key):
            if key in ('SKILL.md','scripts/mod1.py','scripts/mod2.py','scripts/mod3.py'):
                barrier.wait(timeout=4)
            return self.fetch(key)
        self.assertEqual(u.check(self.root,remote),'updated')
        self.assertNotIn('scripts/mod0.py',self.log)
        self.assertEqual(u.check(self.root,remote),'already_checked')
        self.assertEqual(u.check(self.root,remote,force=True),'current')
        self.assertEqual(self.log.count('update.json'),2)
        self.assertEqual((self.root/'personal.txt').read_bytes(),b'keep')

    def test_no_mixed_release_after_stale_cache(self):
        self.data['scripts/mod3.py']=b'other release'
        self.assertEqual(u.check(self.root,self.fetch),'failed')
        self.assertEqual((self.root/'SKILL.md').read_bytes(),self.old)
        self.assertFalse((self.root/'scripts/mod0.py').exists())
        self.data['scripts/mod3.py']=b'3'
        self.assertEqual(u.check(self.root,self.fetch,force=True),'updated')

    def test_ambiguous_path_and_no_approval_from_cache(self):
        for invalid in ('../file','/bad','SKILL.MD','scripts//x','update.json'):
            self.hashes[invalid]='a'*64
            self.assertEqual(u.check(self.root,self.fetch,force=True),'failed')
            del self.hashes[invalid]
        self.assertEqual(self.log,['update.json']*5)

    def test_real_rollback(self):
        move=os.replace
        def replace(a,b):
            if Path(b).name=='SKILL.md':
                raise OSError('interrupted')
            return move(a,b)
        with mock.patch.object(os,'replace',replace):
            self.assertEqual(u.check(self.root,self.fetch),'failed')
        self.assertEqual((self.root/'SKILL.md').read_bytes(),self.old)
        self.assertFalse((self.root/'scripts/mod1.py').exists())
        self.assertFalse((self.root/'.update-journal.json').exists())

    def test_busy_live_process(self):
        f=self.root/'.update-check.lock'
        f.write_text(str(os.getpid()))
        os.utime(f,(time.time()-900,)*2)
        self.assertEqual(u.check(self.root,self.fetch,force=True),'busy')
        self.assertEqual(self.log,[])
