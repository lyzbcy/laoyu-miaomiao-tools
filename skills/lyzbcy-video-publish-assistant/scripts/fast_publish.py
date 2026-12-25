"""Independent platform queues and exact native collection controls. No final clicks."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from browser import UIError
from local_queue_policy import paused as locally_paused

def platform_queues(rows, worker, workers=3):
    """worker(row) returns True only after receipt verification. No automatic retries."""
    if workers not in (1,2,3,4):raise ValueError('Use 1–4 workers')
    rows=list(rows)
    groups=defaultdict(list);seen=set();sessions=set()
    pinned=any('tab_id' in x or 'work_id' in x for x in rows)
    if pinned:
        scope={(x.get('session'),x.get('work_id')) for x in rows}
        if len(scope)!=1 or not all(next(iter(scope))):raise ValueError('Different task scopes')
    tabs={};sites={}
    for row in rows:
        platform=row['platform']
        if platform not in {'douyin','bilibili','xiaohongshu','youtube','wechat_channels','kuaishou','weibo','x'}:
            raise ValueError('Not a supported video channel')
        fingerprint=row['video_sha256'].lower()
        if len(fingerprint)!=64 or any(c not in '0123456789abcdef' for c in fingerprint):
            raise ValueError('A complete video SHA-256 is required')
        key=platform,fingerprint
        if key in seen or not row['session'] or (not pinned and row['session'] in sessions):
            raise ValueError('Duplicate video/platform or unpinned shared session')
        if pinned:
            tab=row.get('tab_id')
            if type(tab) is not int or tab<=0 or tabs.setdefault(tab,platform)!=platform or sites.setdefault(platform,tab)!=tab:
                raise ValueError('One owned page per platform')
        seen.add(key);sessions.add(row['session']);groups[platform].append(row)
    def lane(platform):
        results=[];paused=False
        for row in groups[platform]:
            state='held';reason=None
            if not paused:
                try:
                    if row.get('submission_attempted') or row.get('upload_attempted'):
                        state='readback_only'
                    elif locally_paused(platform):
                        state='local_pause'
                    else:state='verified' if worker(row) is True else 'pending'
                except Exception as exc:
                    state='inspect';reason=type(exc).__name__
                paused=state!='verified'
            results.append(dict(session=row['session'],status=state,reason=reason))
        return platform,results
    with ThreadPoolExecutor(max_workers=workers) as pool:return dict(pool.map(lane,groups))

# First line is the native name. Counts and episode numbers can change while the editor is open.
controls={
    'douyin':('div.semi-select[class*="select-collection-"]','.semi-select-option.collection-option','div.semi-select[class*="select-collection-"]'),
    'bilibili':('.video-season-content .season-enter','.season-item','.video-season-content'),
    'xiaohongshu':('.collection-plugin-button','div.item-label','.collection-name'),
    'youtube':('ytcp-video-metadata-playlists ytcp-dropdown-trigger','ytcp-checkbox-lit','ytcp-video-metadata-playlists ytcp-dropdown-trigger')
}

def ensure_collection(p,edit=False):
    name=p.item.get('collection') or p.item.get('series')
    if name is None and 'collection' not in p.item:return None
    if not isinstance(name,str) or not name.strip() or name!=name.strip() or '\n' in name:raise UIError('Expected exact native collection name')
    if p.item.get('series') and name!=p.item['series']:raise UIError('Conflicting collection names')
    entry,option,status=controls[p.p]
    current="JSON.stringify([...document.querySelectorAll("+json.dumps(status)+")].filter(e=>e.getClientRects().length).map(e=>e.innerText.trim().split('\\n')[0]))"
    b=p.b
    def selected():return b.js(current)==[name]
    if selected():return name
    if not edit:raise UIError('Current collection does not match the approved name')
    if p.p=='youtube':
        prior=b.js(current)
        if prior not in (['选择'],['选择播放列表'],['Select']):raise UIError('Inspect existing playlist before editing')
    b.tap(selector=entry)
    cfg=json.dumps({'selector':option,'name':name,'yt':p.p=='youtube'},ensure_ascii=False)
    code=r"""(()=>{const c=CONFIG,mode=MODE;
      const options=[...document.querySelectorAll(c.selector)].filter(e=>e.getClientRects().length&&
        (c.yt?e.parentElement:e).innerText.trim().split('\n')[0]===c.name);
      if(!options.length)return false;
      if(options.length!==1)throw Error('Duplicate collection');
      const opt=options[0],target=c.yt?opt.querySelector('[role=checkbox]'):opt;
      if(!target||target.disabled||target.getAttribute('aria-disabled')==='true')throw Error('Collection disabled');
      if(c.yt&&!['true','false'].includes(target.getAttribute('aria-checked')))throw Error('Checkbox state missing');
      if(mode===1&&(!c.yt||target.getAttribute('aria-checked')==='false'))target.click();
      return mode!==2||!c.yt||target.getAttribute('aria-checked')==='true';
    })()"""
    def action(mode):return code.replace('MODE',str(mode)).replace('CONFIG',cfg)
    b.wait(lambda:b.js(action(0)),timeout=10)
    # Never put a mutation in a polling callback.
    applied=b.js(action(1))
    if not applied:raise UIError('Collection control disappeared before selection')
    if p.p=='youtube':
        b.wait(lambda:b.js(action(2)),timeout=8)
        b.js("(()=>{const a=[...document.querySelectorAll('ytcp-button')].filter(e=>e.getClientRects().length&&e.innerText.trim()==='完成'&&e.getAttribute('aria-disabled')!=='true');if(a.length!==1)throw Error('Ambiguous Done');a[0].click();return true})()")
    b.wait(selected,timeout=12)
    return name

def check_channel(p):
    channel=p.item.get('channel_id')
    if p.p=='youtube' and channel:
        actual=p.b.js("location.hostname==='studio.youtube.com'&&location.pathname.startsWith('/channel/')?location.pathname.split('/')[2]:null")
        if not actual or actual!=channel:raise UIError('Studio channel ID differs or not visible')

def wait_for_douyin_row(b,title,description,duration):
    """One read, caller controls polling. No inferred public status, no repeat click."""
    code=r"""(()=>{const c=CONFIG;
      if(location.hostname!=='creator.douyin.com'||!location.pathname.endsWith('/content/manage'))return false;
      const norm=x=>x.replace(/[\s\u200b]+/g,'');
      const rows=[...document.querySelectorAll('article')].filter(e=>e.getClientRects().length&&
        norm(e.querySelector('button[class*=creator-work-card__title]')?.innerText||'')===norm(c.title+c.desc));
      if(rows.length!==1)return false;
      const stamp=rows[0].innerText.trim().match(/^(\d+):(\d+)\s/);
      return !!stamp&&Math.abs(Number(stamp[1])*60+Number(stamp[2])-c.duration)<1;
    })()"""
    return bool(duration and title and description and b.js(code.replace('CONFIG',json.dumps(dict(title=title,desc=description,duration=duration),ensure_ascii=False))))
