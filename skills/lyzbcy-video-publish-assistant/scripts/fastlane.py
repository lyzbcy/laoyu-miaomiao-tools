"""Kick off authorized uploads on pinned tabs. No navigation, submit or retries."""
import argparse,json,re,time
from pathlib import Path
from urllib.parse import urlsplit
from publish import Publisher,PROFILES,UIError,check

SUPPORTED={'douyin','bilibili','xiaohongshu'}

def short_title(title):
    proposed=re.sub(r'[,，\s]+',' ',title).strip()
    if not proposed:raise ValueError('Empty Channels title')
    return proposed

def validate(plan,manifest):
    if not manifest.get('video_sha256') or plan.get('video_sha256')!=manifest['video_sha256']:
        raise ValueError('Lock the exact video hash')
    seen=set()
    if not plan.get('tabs'):raise ValueError('No tabs')
    for k,t in plan['tabs'].items():
        if k not in SUPPORTED or k not in manifest['platforms']:raise ValueError('Unsupported route')
        if type(t['id']) is not int or t['id']<=0 or not t['session'].strip() or not t['account'].strip():
            raise ValueError('Missing pinned tab, session or exact account label')
        if t['id'] in seen or t['session'] in seen:raise ValueError('Duplicate tab/session')
        seen.update((t['id'],t['session']))

def stage(manifest,root,k,t,sha):
    lock=root/(k+'-selection.lock')
    if lock.exists() or (root/(k+'-state.json')).exists() or (root/(k+'-attempt.json')).exists():
        return 'inspect_existing_only'
    p=Publisher(manifest,k,root,t['session'],'http://127.0.0.1:10086')
    if p.hash!=sha:raise UIError('Manifest changed')
    p.j['tab_id']=t['id']
    p.select()
    p.b.focus()
    try:
        signal=p.b.signals()
        u=urlsplit(signal['url'])
        expected=urlsplit(PROFILES[k]['url'])
        if (u.scheme,u.netloc,u.path.rstrip('/'))!=('https',expected.netloc,expected.path.rstrip('/')) or signal.get('publication_hint') or 'published=true' in u.query:
            raise UIError('Wrong route or publication hint')
        if [s.strip() for s in p.body().splitlines()].count(t['account'].strip())!=1:
            raise UIError('Account not uniquely visible')
        if p.shown(p.cfg['title']):return 'inspect_editor_only'
        selector=json.dumps(p.cfg['video_input'])
        if not p.b.js("(()=>{const a=document.querySelectorAll("+selector+");return a.length===1&&!a[0].disabled&&a[0].files.length===0})()"):
            raise UIError('Need one empty upload control')
        with lock.open('x',encoding='utf8') as f:
            json.dump(dict(tab=t['id'],sha256=sha,started=time.time()),f)
        return p.upload(staged=True)['status']
    finally:
        p.b.focus(False)

def batch(path,root,plan,launch=False):
    report=check(path)
    manifest=json.loads(path.read_text('utf-8-sig'))
    validate(plan,manifest)
    if report['video']['sha256']!=plan['video_sha256']:raise ValueError('Media changed')
    title=plan.get('channels_title')
    if title is not None and short_title(title)!=title:
        return {'blocked':'review_channels_title','suggestion':short_title(title)}
    if not launch:return {'status':'offline_only','routes':list(plan['tabs'])}
    root.mkdir(parents=True,exist_ok=True)
    results={}
    for k,t in plan['tabs'].items():
        start=time.monotonic()
        try:status=stage(path,root,k,t,plan['video_sha256'])
        except Exception as exc:status='inspect_only:'+type(exc).__name__
        results[k]=dict(status=status,seconds=round(time.monotonic()-start,2))
        print(json.dumps({k:results[k]}),flush=True)
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('manifest','run_dir','plan'):parser.add_argument(name,type=Path)
    parser.add_argument('--stage',action='store_true')
    a=parser.parse_args()
    out=batch(a.manifest,a.run_dir,json.loads(a.plan.read_text('utf-8-sig')),a.stage)
    print(json.dumps(out,ensure_ascii=False))
    if 'blocked' in out or (a.stage and any(v['status']!='processing_pending' for v in out.values())):raise SystemExit(2)
