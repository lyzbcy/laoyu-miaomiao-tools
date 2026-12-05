"""scan_notify.py: one reminder for one gate, the webhook read from a private file at run time and never printed."""
import contextlib,io,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scan_notify

URL='https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key='+'a'*32     # shaped like the real thing, made up

class ScanNotify(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.source=self.root/'private-notes.md';self.source.write_text('feedback rules\n'+URL+'\nmore rules\n',encoding='utf-8')
  self.config=self.root/'scan-notify.json';self.config.write_text(json.dumps({'webhook_source_file':str(self.source)}),encoding='utf-8')
  self.run_dir=self.root/'run';self.requests=[]
  def opener(req,timeout):
   marked=[json.loads(p.read_text(encoding='utf-8'))['status'] for p in self.run_dir.glob('scan-notify-*.json')]
   assert marked.count('attempted')==1,'the receipt of this gate must be on disk, marked attempted, before the request goes out'
   self.requests.append((req.full_url,json.loads(req.data)))
   return io.BytesIO(json.dumps({'errcode':0}).encode())
  self.opener=opener
 def notify(self,gate='publish-verify',opener=None):
  return scan_notify.notify(self.run_dir,gate,'公众号','发表验证','Example episode',opener=opener or self.opener,config=self.config)
 def command(self,*extra,home_config=True):
  # Path.home() of the child process is the temporary folder: the real configuration of this machine is never read
  home=self.root/'home';(home/'.config'/'laoyu-video-publish').mkdir(parents=True,exist_ok=True)
  if home_config:(home/'.config'/'laoyu-video-publish'/'scan-notify.json').write_text(self.config.read_text(encoding='utf-8'),encoding='utf-8')
  env=dict(os.environ,USERPROFILE=str(home),HOME=str(home))
  r=subprocess.run([sys.executable,scan_notify.__file__,'--run-dir',str(self.run_dir),'--platform','公众号','--stage','发表验证',
                    '--title','Example episode',*extra],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env)
  return r.returncode,(r.stdout+r.stderr).strip()
 def test_the_webhook_is_the_one_address_the_private_file_holds(self):
  self.assertEqual(scan_notify.resolve_webhook(self.config),URL)
  self.source.write_text('two\n'+URL+'\n'+URL.replace('a'*32,'b'*32)+'\n',encoding='utf-8')
  with self.assertRaises(ValueError):scan_notify.resolve_webhook(self.config)
  self.source.unlink()
  with self.assertRaises(OSError):scan_notify.resolve_webhook(self.config)
 def test_a_gate_is_reminded_once_and_its_receipt_says_how_it_went(self):
  self.assertEqual(self.notify(),'sent');self.assertEqual(len(self.requests),1)
  url,payload=self.requests[0];self.assertEqual(url,URL);self.assertEqual(payload['msgtype'],'text')
  text=payload['text']['content']
  self.assertIn('Example episode',text);self.assertIn('扫码',text);self.assertNotIn('http',text)      # a nudge to come over, nothing to scan from afar
  self.assertEqual(self.notify(),'existing_receipt');self.assertEqual(len(self.requests),1)
  self.assertEqual(json.loads((self.run_dir/'scan-notify-publish-verify.json').read_text(encoding='utf-8')),{'status':'sent','platform':'公众号','stage':'发表验证'})
  self.assertEqual(self.notify('login-qr'),'sent');self.assertEqual(len(self.requests),2)              # another gate, another reminder
 def test_an_unknown_result_is_not_sent_again_and_the_address_reaches_no_output(self):
  def opener(req,timeout):
   marked=[json.loads(p.read_text(encoding='utf-8'))['status'] for p in self.run_dir.glob('scan-notify-*.json')]
   assert marked==['attempted'],'the receipt is written before the request, so a crash can never send twice'
   self.requests.append(req);raise OSError('connection lost')
  out=io.StringIO()
  with contextlib.redirect_stdout(out):
   first=self.notify(opener=opener)
  self.assertEqual(first,'unknown_delivery')
  with contextlib.redirect_stdout(out):self.assertEqual(self.notify(opener=opener),'existing_receipt')
  self.assertEqual(len(self.requests),1)
  for p in self.run_dir.iterdir():self.assertNotIn(URL,p.read_text(encoding='utf-8'))
  self.assertEqual(out.getvalue(),'')
 def test_a_gate_id_is_a_plain_identifier_and_the_receipt_comes_before_the_request(self):
  for bad in ('../x','a b','','g/x','..'):
   with self.assertRaises(ValueError):self.notify(bad)
  self.assertEqual(self.requests,[]);self.assertFalse(self.run_dir.exists())
  self.assertEqual(self.notify(),'sent');self.assertTrue((self.run_dir/'scan-notify-publish-verify.json').is_file())
 def test_a_failed_request_exits_non_zero_and_a_sent_one_exits_zero(self):
  for failing,gate,code,status in ((True,'exit-code-fails',1,'unknown_delivery'),(False,'exit-code',0,'sent')):   # the entry point, the network replaced
   fake='import io,json,runpy,sys,urllib.request;import scan_notify;sys.argv=[scan_notify.__file__]+sys.argv[1:];'+('urllib.request.urlopen=lambda *a,**k:(_ for _ in ()).throw(OSError("down"));'
        if failing else 'urllib.request.urlopen=lambda *a,**k:io.BytesIO(json.dumps({"errcode":0}).encode());')+'runpy.run_path(scan_notify.__file__,run_name="__main__")'
   r=self.command_code(fake,'--gate-id',gate)
   self.assertEqual((r.returncode,r.stdout.strip()),(code,status),r.stderr[-300:])
  self.assertEqual([json.loads((self.run_dir/f'scan-notify-{g}.json').read_text(encoding='utf-8'))['status'] for g in ('exit-code-fails','exit-code')],['unknown_delivery','sent'])
 def command_code(self,code,*extra):
  # the entry point run from a snippet, so that the network call can be replaced; home and config as in command()
  home=self.root/'home';(home/'.config'/'laoyu-video-publish').mkdir(parents=True,exist_ok=True)
  (home/'.config'/'laoyu-video-publish'/'scan-notify.json').write_text(self.config.read_text(encoding='utf-8'),encoding='utf-8')
  env=dict(os.environ,USERPROFILE=str(home),HOME=str(home),PYTHONPATH=str(Path(scan_notify.__file__).parent),PYTHONIOENCODING='utf-8')
  return subprocess.run([sys.executable,'-c',code,'--run-dir',str(self.run_dir),'--platform','公众号','--stage','发表验证','--title','Example episode',*extra],
                        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env)
 def test_the_command_line_says_a_status_and_nothing_of_the_address(self):
  code,out=self.command('--gate-id','another-gate',home_config=False)          # nothing to read: it stops before any request
  self.assertNotEqual(code,0);self.assertIn('configuration unavailable',out);self.assertNotIn('a'*32,out)
  self.assertEqual(self.notify(),'sent')
  code,out=self.command('--gate-id','publish-verify')                          # this gate was reminded already: no second request
  self.assertEqual((code,out),(0,'existing_receipt'))
  code,out=self.command('--gate-id','bad id')
  self.assertNotEqual(code,0);self.assertIn('configuration unavailable',out)

if __name__=='__main__':unittest.main()
