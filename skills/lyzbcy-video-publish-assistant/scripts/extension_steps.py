"""Reusable UI steps for experimentally supported X/Channels/Official Account.

No account, project, tab or credential is bundled. Plan and journal stay private.
"""
import argparse, hashlib, json, time, datetime
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from browser import Browser, UIError, digest
from local_queue_policy import check_extension


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def fingerprint(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_state(path, plan):
    state = json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).exists() else {}
    if state.get('plan_sha256', fingerprint(plan)) != fingerprint(plan):
        raise UIError('Plan changed: use a new journal; never reuse old submission authorization')
    return state


def mutation(path, plan, step, callback):
    state = read_state(path, plan)
    if state.get('published') or state.get(step + '_attempted'):
        raise UIError('Already attempted/published: query current object; do not repeat')
    state.update(plan_sha256=fingerprint(plan))
    state[step + '_attempted'] = True
    state[step + '_at'] = time.time()
    save(path, state)  # Persist BEFORE external mutation, including on callback failure.
    result = callback()
    state[step + '_result'] = result
    save(path, state)
    return result


def source(plan):
    p = Path(plan['video'])
    if digest(p) != plan['video_sha256']:
        raise UIError('Video fingerprint changed')
    return str(p.resolve())


def x_inspect(b):
    return b.js(r"""(()=>{const visible=e=>!!e?.getClientRects().length;
    const all=[...document.querySelectorAll('[data-testid=tweetTextarea_0]')].filter(visible);const modal=all.filter(e=>e.closest('[role=dialog]'));const editors=modal.length?modal:all;
    if(editors.length!==1)throw Error('Unique X composer not found');const q=editors[0];
    let d=q;while(d&&!d.querySelector('[data-testid=tweetButton],[data-testid=tweetButtonInline]'))d=d.parentElement;
    if(!d)throw Error('Composer submit missing');const btn=d.querySelector('[data-testid=tweetButton],[data-testid=tweetButtonInline]');
    const blocks=[...q.querySelectorAll('[data-block=true]')];const native=(blocks.length?blocks:[q]).map(e=>[...e.querySelectorAll('span[data-text=true]')].map(x=>x.innerText).join('')).join('\n');
    return JSON.stringify({text:q.innerText,native,body:d.innerText,dialog:!!q.closest('[role=dialog]'),button:btn.getAttribute('data-testid'),disabled:btn.disabled,
    status:[...d.querySelectorAll('[role=status]')].map(x=>x.innerText),
    video:!!d.querySelector('video'),duration:d.querySelector('video')?.duration,ready:d.querySelector('video')?.readyState,width:d.querySelector('video')?.videoWidth,height:d.querySelector('video')?.videoHeight,button_text:btn.innerText.trim(),schedule_labels:[...d.querySelectorAll('button,[role=button]')].map(e=>e.innerText.trim()).filter(t=>t.startsWith('Will send on ')),
    fileInput:!!d.querySelector('input[data-testid=fileInput]'),suggestions:[...document.querySelectorAll('[role=listbox]')].some(visible)})})()""")


def x_validate_ready(view, plan):
    norm=lambda s:' '.join((s or '').split())
    if norm(view.get('text')) != norm(plan['text']) or norm(view.get('native')) != norm(plan['text']):
        raise UIError('Native editor text differs; refocus and inspect, never post raw DOM text')
    if not view['video'] or not any(Path(plan['video']).name in s and 'Ready' in s for s in view['status']) or view.get('disabled'):
        raise UIError('Current video is not Ready or submit is disabled')
    if plan.get('duration_seconds') is not None and abs((view.get('duration') or 0)-plan['duration_seconds'])>1:
        raise UIError('Current video duration differs')
    if plan.get('resolution') is not None and [view.get('width'),view.get('height')]!=plan['resolution']:
        raise UIError('Current video preview resolution differs from approved release')
    if plan.get('schedule_iso'):
        expected=x_schedule_label(plan['schedule_iso'])
        if view.get('button_text')!='Schedule' or expected not in view.get('schedule_labels',[]):
            raise UIError('Native schedule button/date mismatch; do not submit')
    elif view.get('button_text')=='Schedule':
        raise UIError('Unexpected scheduled composer; do not submit immediate plan')


def x_dismiss_suggestions(b):
    if not x_inspect(b)['suggestions']:return
    # The autocomplete adds an overlay in front of the submit/disclosure controls.
    # Click real noninteractive space outside it; do not select a suggested tag.
    target=b.js(r"""(()=>{const q=document.querySelector('[role=dialog] [data-testid=tweetTextarea_0]')||document.querySelector('[data-testid=tweetTextarea_0]'),r=q.getBoundingClientRect();
    const x=Math.min(innerWidth-8,r.right+15),y=Math.max(8,r.bottom+10),e=document.elementFromPoint(x,y);
    return e&&!e.closest('a,button,input,[role=button],[role=listbox],[contenteditable=true]')?{x,y}:null})()""")
    if not target:raise UIError('Hashtag suggestions cover composer; dismiss without changing text')
    b.point(target['x'],target['y']);b.wait(lambda:not x_inspect(b)['suggestions'],timeout=5)


def x_native_ai(b, enabled=True):
    x_dismiss_suggestions(b)
    scope='[role=dialog] ' if x_inspect(b)['dialog'] else ''
    b.tap(selector=scope+'[data-testid=contentDisclosureButton]')
    def read():
        return b.js(r"""(()=>{const d=[...document.querySelectorAll('[role=dialog]')].find(e=>e.innerText.includes('Content disclosure')&&e.innerText.includes('Made with AI'));
        if(!d)return null;const a=[...d.querySelectorAll('input[role=switch]')].filter(x=>x.parentElement.parentElement.parentElement.innerText.trim().startsWith('Made with AI')||x.parentElement.parentElement.innerText.trim()==='Made with AI');
        if(a.length!==1)return null;const e=a[0],r=e.getBoundingClientRect();const done=[...d.querySelectorAll('button,[role=button]')].filter(x=>x.innerText.trim()==='Done');if(done.length!==1)return null;const dr=done[0].getBoundingClientRect();return {checked:e.checked,x:r.x+r.width/2,y:r.y+r.height/2,done:{x:dr.x+dr.width/2,y:dr.y+dr.height/2}}})()""")
    state=b.wait(read,timeout=8)
    if state['checked']!=enabled:
        b.point(state['x'],state['y']);b.wait(lambda:(read() or {}).get('checked')==enabled,timeout=5)
    done=read()['done'];b.point(done['x'],done['y'])
    b.wait(lambda:not read(),timeout=8)
    return enabled



def x_schedule_label(iso):
    dt=datetime.datetime.fromisoformat(iso)
    if dt.utcoffset()!=datetime.timedelta(hours=8) or dt.second or dt.microsecond:
        raise UIError('X scheduled plan must include UTC+08:00 and minute precision')
    wd=('Mon','Tue','Wed','Thu','Fri','Sat','Sun')[dt.weekday()]
    mo=('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec')[dt.month-1]
    return f"Will send on {wd}, {mo} {dt.day}, {dt.year} at {dt.hour%12 or 12}:{dt.minute:02d} {'AM' if dt.hour<12 else 'PM'}"


def x_set_schedule(b, plan, journal):
    # This touches only the native UI; no publication occurs here. Never accept
    # a default date or apply the China-time form to a different timezone.
    # x_prepare already verified the source fingerprint before entering this helper.
    expected=x_schedule_label(plan['schedule_iso']);dt=datetime.datetime.fromisoformat(plan['schedule_iso'])
    b.focus()
    if not b.js("document.querySelectorAll('select[aria-labelledby]').length>=5"):
        selector=('[role=dialog] ' if x_inspect(b)['dialog'] else '')+'button[aria-label="Schedule post"]'
        b.js("(()=>{const es=[...document.querySelectorAll("+json.dumps(selector)+")].filter(e=>e.getClientRects().length);if(es.length!==1)throw Error('schedule button');es[0].click();return true})()")
    b.wait(lambda:b.js("document.body.innerText.includes('China Standard Time')&&document.querySelectorAll('select[aria-labelledby]').length>=5"),timeout=12)
    for label,val in [('Month',dt.month),('Year',dt.year),('Day',dt.day),('Hour',dt.hour),('Minute',dt.minute)]:
        cfg=json.dumps({'label':label,'value':str(val)})
        b.js("(()=>{const c="+cfg+",a=[...document.querySelectorAll('select[aria-labelledby]')].filter(e=>e.getClientRects().length&&document.getElementById(e.getAttribute('aria-labelledby'))?.textContent===c.label);if(a.length!==1||![...a[0].options].some(o=>o.value===c.value))throw Error('Schedule field absent/ambiguous');a[0].value=c.value;a[0].dispatchEvent(new Event('change',{bubbles:true}));return a[0].value})()")
    b.wait(lambda:b.js("document.body.innerText.includes("+json.dumps(expected)+")"),timeout=8)
    b.tap(text='Confirm')
    b.wait(lambda:expected in x_inspect(b).get('schedule_labels',[]),timeout=10)
    return {'status':'schedule_set_not_submitted','native_schedule':expected,'timezone':'China Standard Time'}


def x_recover_selected_file(b, selector, video):
    # Only replay the standard input/change notification once when the actual
    # input still owns this exact selected file and no native preview exists.
    if x_inspect(b)['video']:return 'preview_present'
    name=Path(video).name;cfg=json.dumps({'selector':selector,'name':name})
    return b.js("(()=>{const c="+cfg+",a=[...document.querySelectorAll(c.selector)];if(a.length!==1)throw Error('Upload input absent/ambiguous');const e=a[0];if(e.files.length!==1||e.files[0].name!==c.name)return 'selection_consumed_or_absent';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return 'selected_file_notified_once'})()")


def x_prepare(b, plan, journal):
    check_extension('x-prepare', plan)
    video = source(plan)
    b.focus()  # Actual background-tab event delivery; measure after enabling.
    b.wait(lambda: x_inspect(b).get('fileInput'), timeout=20)
    current = x_inspect(b)
    if current['video'] or (current.get('text') or '').strip():
        raise UIError('Composer is not empty: inspect existing object instead')
    initial_dialog=current['dialog']
    if plan.get('schedule_iso'):
        x_set_schedule(b,plan,journal)
        expected=x_schedule_label(plan['schedule_iso'])
        b.wait(lambda: x_inspect(b)['dialog']==initial_dialog and expected in x_inspect(b)['schedule_labels'],timeout=15)
    if plan.get('ai_disclosure', True):
        x_native_ai(b)
        b.wait(lambda: x_inspect(b)['dialog']==initial_dialog and 'Made with AI' in x_inspect(b)['body'],timeout=15)
    current=x_inspect(b)
    editor=('[role=dialog] ' if current['dialog'] else '')+'[data-testid=tweetTextarea_0]'
    b.js("document.querySelector("+json.dumps(editor)+").focus()")
    b.insert(plan['text'])
    b.wait(lambda:x_inspect(b)['text'].strip()==plan['text'].strip(),timeout=10)
    current=x_inspect(b)
    if current.get('text','').strip()!=plan['text'].strip():
        raise UIError('Composer text changed after schedule selection; inspect before upload')
    selector=('[role=dialog] ' if current['dialog'] else '')+'input[data-testid=fileInput]'
    def select_and_notify():
        result=b.send('upload',{'selector':selector.strip(),'files':[video]})
        # Short bounded native preview observation, not another upload.
        try:b.wait(lambda:x_inspect(b)['video'],timeout=3)
        except UIError:x_recover_selected_file(b,selector.strip(),video)
        return result
    mutation(journal,plan,'upload',select_and_notify)
    return {'status': 'upload_selected', 'next': 'wait Ready; x-submit rechecks native AI, text, resolution and schedule'}


def x_submit(b, plan, journal):
    check_extension('x-submit', plan)
    source(plan)
    if not plan.get('confirmed_this_video') or plan.get('authorized_sha256') != plan['video_sha256']:
        raise UIError('Explicit authorization bound to this video fingerprint required')
    view=x_inspect(b);x_validate_ready(view,plan)
    if plan.get('ai_disclosure', True) and 'Made with AI' not in view['body']:x_native_ai(b)
    x_dismiss_suggestions(b)
    view=x_inspect(b);x_validate_ready(view,plan)
    if plan.get('ai_disclosure', True) and 'Made with AI' not in view['body']:raise UIError('Native AI disclosure missing')
    selector=('[role=dialog] ' if view['dialog'] else '')+'[data-testid='+view['button']+']'
    b.focus();target=b.target(selector=selector)
    if target['disabled']:raise UIError('Submit disabled')
    if plan.get('schedule_iso'):
        code="(()=>{const a=[...document.querySelectorAll("+json.dumps(selector)+")].filter(e=>e.getClientRects().length&&!e.disabled&&e.innerText.trim()==='Schedule');if(a.length!==1)throw Error('Schedule button ambiguous');a[0].click();return true})()"
        return mutation(journal,plan,'submission',lambda:b.js(code))
    return mutation(journal, plan, 'submission', lambda: b.point(target['x'],target['y']))


def x_confirm(b, plan, journal):
    if plan.get('schedule_iso'):raise UIError('Scheduled plan requires native Scheduled list readback, not public post confirmation')
    rows = b.js("""(()=>JSON.stringify([...document.querySelectorAll('article')].map(e=>({
    text:(()=>{const node=e.querySelector('[data-testid=tweetText]')?.cloneNode(true);if(!node)return null;node.querySelectorAll('img[alt]').forEach(i=>i.replaceWith(i.alt));node.querySelectorAll('br').forEach(i=>i.replaceWith('\\n'));return node.textContent})(),
    links:[...e.querySelectorAll('a[href*="/status/"]')].map(a=>a.href),
    video:!!e.querySelector('video'),ai:e.innerText.includes('Made with AI')}))))()""")
    norm = lambda s: ' '.join((s or '').split())
    candidates = [row for row in rows if norm(row['text']) == norm(plan['text']) and row['video']]
    if len(candidates) != 1:
        raise UIError('Unique public video not found: keep pending; never resubmit')
    row = candidates[0]
    prefix = 'https://x.com/' + plan['account'].lstrip('@') + '/status/'
    urls = [u for u in row['links'] if u.startswith(prefix) and u[len(prefix):].isdigit()]
    if len(set(urls)) != 1 or (plan.get('ai_disclosure', True) and not row['ai']):
        raise UIError('Account/status/AI identity mismatch')
    state = read_state(journal, plan)
    state.update(plan_sha256=fingerprint(plan), published=True, url=urls[0], native_id=urls[0].split('/')[-1])
    save(journal, state)
    return {'status': 'published', 'url': urls[0]}



def x_match_scheduled_list(text, plan):
    expected=x_schedule_label(plan['schedule_iso']);identity=plan.get('scheduled_identity')
    if not identity or not plan.get('duration_seconds'):raise UIError('Scheduled readback requires explicit visible identity and duration')
    blocks=[];current=[]
    for line in text.splitlines():
        if line.startswith('Will send on '):
            if current:blocks.append(current)
            current=[line.strip()]
        elif current:current.append(line.strip())
    if current:blocks.append(current)
    secs=int(plan['duration_seconds']);duration=f'{secs//60}:{secs%60:02d}'
    matches=[row for row in blocks if row[0]==expected and any(identity==line.strip() for line in row[1:]) and duration in row[1:]]
    if len(matches)!=1:raise UIError('Unique scheduled row, identity and video duration not found; never resubmit')
    return '\n'.join(matches[0])


def x_confirm_scheduled(b, plan, journal):
    state=read_state(journal,plan)
    if not state.get('submission_attempted'):raise UIError('No recorded submission attempt')
    b.focus()
    # Open the already-authorized user's native read-only schedule list.
    # No new draft, save or publication occurs.
    body=b.js("document.body.innerText")
    if 'Unsent posts' not in body or 'Scheduled' not in body:
        if 'Scheduled posts' not in body:
            selector=('[role=dialog] ' if x_inspect(b)['dialog'] else '')+'button[aria-label="Schedule post"]'
            b.js("(()=>{const es=[...document.querySelectorAll("+json.dumps(selector)+")].filter(e=>e.getClientRects().length);if(es.length!==1)throw Error('schedule button');es[0].click();return true})()")
        b.wait(lambda:'Scheduled posts' in b.js('document.body.innerText'),timeout=12)
        b.js("(()=>{const es=[...document.querySelectorAll('button')].filter(e=>e.getClientRects().length&&e.innerText.trim()==='Scheduled posts');if(es.length!==1)throw Error('scheduled list button');es[0].click();return true})()")
    def ready():
        return b.js("(()=>{let a=[...document.querySelectorAll('[role=dialog]')].filter(e=>e.getClientRects().length&&e.innerText.includes('Unsent posts')&&e.innerText.includes('Scheduled'));a=a.filter(e=>!a.some(o=>o!==e&&e.contains(o)));return a.length===1?a[0].innerText:null})()")
    text=b.wait(ready,timeout=12);row=x_match_scheduled_list(text,plan)
    state.update(plan_sha256=fingerprint(plan),status='scheduled_verified',scheduled_verified=True,native_scheduled_row=row,published=False)
    save(journal,state)
    return {'status':'scheduled_verified','native_scheduled_row':row,'published':False}


def validate_qzone_video_say(rows,plan):
    """Only a real owned feed row with a native video marker proves a say.

    Album IDs, unnamed optimistic rows, text-only rows and foreign accounts
    are not publication receipts. Unknown result is a read-only stop.
    """
    def norm(v):return ' '.join((v or '').split())
    expected=norm(plan['text']);owner=str(plan.get('account_id') or '').strip()
    def native_id(value):
        return isinstance(value, (str, int)) and not isinstance(value, bool) and str(value).strip().lower() not in {'', 'undefined', 'null', 'none', '0', 'nan'}
    if not expected or not native_id(owner):raise UIError('Qzone say needs approved text and owner')
    candidates=[row for row in rows if str(row.get('owner',''))==owner and norm(row.get('text'))==expected and native_id(row.get('tid')) and row.get('video_marker') is True]
    if len(candidates)!=1:raise UIError('No unique native video say ID: do not substitute album, retry upload or claim publication')
    return {'status':'published_video_say_verified','native_id':candidates[0]['tid'],'account_id':owner}


def approved_images(plan):
    manifest=Path(plan['image_manifest']).resolve()
    if plan.get('confirmed_this_image_set') is not True or digest(manifest)!=plan.get('authorized_image_manifest_sha256'):
        raise UIError('Image manifest must match explicit release authorization')
    data=json.loads(manifest.read_text('utf8'))
    if data['source_video_sha256']!=plan['video_sha256']:
        raise UIError('Image source is not the approved final video')
    entries=data['images'];files=[]
    if [e['order'] for e in entries]!=list(range(1,len(entries)+1)) or not entries:
        raise UIError('Image manifest is empty or out of order')
    for e in entries:
        file=(manifest.parent/e['path']).resolve()
        if file.parent!=manifest.parent or digest(file)!=e['sha256']:
            raise UIError('Image fingerprint/path differs')
        files.append(str(file))
    return files


def native_drop(b, selector, files):
    # Use only a previously observed, supported drop zone. A drag in an
    # unsupported uploader can navigate to file://; verify native readiness.
    b.focus();b.target(selector=selector)
    # Scrolling a long article can settle after target() returns. Re-measure
    # and hit-test the actual observed element before dispatching, not stale XY.
    r=b.wait(lambda:b.js("(()=>{const a=[...document.querySelectorAll("+json.dumps(selector)+")].filter(e=>e.getClientRects().length);if(a.length!==1)return null;const e=a[0],r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;return e.contains(document.elementFromPoint(x,y))?{x,y}:null})()"),timeout=8)
    data={'items':[],'files':files,'dragOperationsMask':1}
    for kind in ('dragEnter','dragOver','drop'):
        b.cdp('Input.dispatchDragEvent',type=kind,x=r['x'],y=r['y'],data=data)
    return {'selected':len(files),'upload_complete':False}


def image_route_check(b, plan):
    check_extension('media-drop', plan)
    if b.js('location.href')!=plan['observed_url']:
        raise UIError('Current editor URL changed; reconcile before upload')


def media_drop(b, plan, journal):
    image_route_check(b,plan)
    if 'image_manifest' not in plan and (plan.get('confirmed_this_video') is not True
            or plan.get('authorized_sha256') != plan.get('video_sha256')):
        raise UIError('Missing explicit authorization for this video')
    files=approved_images(plan) if 'image_manifest' in plan else [source(plan)]
    return mutation(journal,plan,'upload',lambda:native_drop(b,plan['observed_drop_selector'],files))


def image_sequential(b, plan, journal):
    files=approved_images(plan);image_route_check(b,plan)
    # ready_selector is scoped to native remote-backed, completed figures in
    # the current article editor, not placeholder/preview images.
    count=lambda:b.js('document.querySelectorAll('+json.dumps(plan['ready_selector'])+').length')
    for i,file in enumerate(files,1):
        image_route_check(b,plan)
        if count()!=i-1:raise UIError('Ready figure count differs; inspect before upload')
        mutation(journal,plan,'image_'+str(i),lambda:b.send('upload',{'selector':plan['file_input_selector'],'files':[file]}))
        b.wait(lambda:count()==i,timeout=plan.get('per_image_timeout_seconds',60))
    return {'selected':len(files),'ready_count':count(),'verify_order_and_full_article':True}


def data_image_fingerprints(b, selector):
    # A data URL in an actual editor is a local preview, not a server receipt.
    # Return only small hashes/dimensions; never print inline base64 images.
    cfg=json.dumps(selector)
    return b.js(r"""(async()=>{const out=[];for(const img of document.querySelectorAll(SEL)){const u=img.getAttribute('src')||'';
    if(!u.startsWith('data:')){out.push({src:u.slice(0,160),w:img.naturalWidth,h:img.naturalHeight});continue;}
    const a=Uint8Array.from(atob(u.split(',')[1]),c=>c.charCodeAt(0));
    const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a))).map(x=>x.toString(16).padStart(2,'0')).join('');
    out.push({sha,w:img.naturalWidth,h:img.naturalHeight});}return out})()""".replace('SEL',cfg))


def image_sequential_drop(b, plan, journal):
    files=approved_images(plan);image_route_check(b,plan)
    expected=[digest(f) for f in files];selector=plan['data_image_selector'];current=lambda:data_image_fingerprints(b,selector)
    # Only for an editor confirmed to accept native drag at its trailing
    # paragraph, e.g. Bilibili column. The journal protects each selection.
    for i,file in enumerate(files,1):
        image_route_check(b,plan)
        before=current()
        if [v.get('sha') for v in before]!=expected[:i-1]:raise UIError('Current image sequence differs; inspect the existing draft, do not replace or repeat')
        mutation(journal,plan,'image_'+str(i),lambda:native_drop(b,plan['observed_drop_selector'],[file]))
        b.wait(lambda:len(current())==i,timeout=plan.get('per_image_timeout_seconds',20))
        after=current()
        if [v.get('sha') for v in after]!=expected[:i]:raise UIError('Image preview fingerprint/order mismatch')
        state=read_state(journal,plan);state['confirmed_ordered_images']=after;save(journal,state)
    return {'selected':len(files),'verified_local_previews':len(files),'upload_complete':False,'next':'Save/reopen same draft and confirm remote image sequence, dimensions, caption, AI, cover and topic before submission'}


def shadow_upload(b, plan, journal):
    check_extension('channels-upload', plan)
    video = source(plan)
    expression = "document.querySelector('wujie-app').shadowRoot.querySelector('input[type=file][accept^=video]')"
    result = b.cdp('Runtime.evaluate', expression=expression, returnByValue=False)['result']
    if not result.get('objectId'):
        raise UIError('Visible Channels upload input missing')
    node = b.cdp('DOM.describeNode', objectId=result['objectId'])['node']
    if node['nodeName'] != 'INPUT':
        raise UIError('Upload target is not INPUT')
    return mutation(journal, plan, 'upload', lambda: b.cdp('DOM.setFileInputFiles',
        backendNodeId=node['backendNodeId'], files=[video]))


def article_check(b, plan):
    view = b.js("""(()=>{const e=document.querySelector('.rich_media_content');
    if(!e)throw Error('Article editor missing');return JSON.stringify({text:e.innerText,
    videoIds:[...e.querySelectorAll('mp-common-videosnap')].map(x=>x.getAttribute('data-id'))})})()""")
    clean = lambda s: ''.join(s.replace('\u200b', '').split())
    if view['videoIds'] != [plan['native_video_id']] or clean(plan['body']) not in clean(view['text']):
        raise UIError('Body/native video mismatch: do not publish')
    return {'status': 'native_article_verified', 'video_id': view['videoIds'][0], 'mobile_playback_verified': False}


def wechat_confirm(b, plan, journal):
    """Query a known home record and its public article. Never opens a publisher."""
    state = read_state(journal, plan)
    if not state.get('submission_attempted'):
        raise UIError('No recorded submission: do not infer publication from an old article')
    view = b.js("""(()=>{const title=TITLE;return JSON.stringify({
    account_visible:document.body.innerText.includes(ACCOUNT),
    rows:[...document.querySelectorAll('a.weui-desktop-mass-appmsg__title')]
      .filter(e=>e.innerText.trim().replace(/\\s+/g,' ')===title.trim().replace(/\\s+/g,' ')).map(e=>({title:e.innerText.trim(),url:e.href,
        record:e.closest('.publish_hover_content')?.innerText||''}))})})()""".replace('TITLE', json.dumps(plan['title'])).replace('ACCOUNT', json.dumps(plan['account'])))
    if not view.get('account_visible') or len(view.get('rows', [])) != 1:
        raise UIError('Account/current article row not unique; query only')
    row = view['rows'][0]
    lines = [x.strip() for x in row['record'].splitlines()]
    if '已发表' not in lines:
        return {'status': 'under_review' if '审核中' in lines else 'pending', 'published': False, 'next': 'query_only_never_resubmit'}
    url = urlparse(row['url'])
    q = parse_qs(url.query)
    permanent = url.path.startswith('/s/') and len(url.path) > 3 or url.path == '/s' and all(k in q for k in ('__biz', 'mid', 'idx', 'sn'))
    if url.scheme != 'https' or url.netloc != 'mp.weixin.qq.com' or not permanent or 'tempkey' in q:
        raise UIError('Published row has no permanent article URL yet; query only')
    if not (plan.get('native_video_nonce') or plan.get('native_video_id')):
        raise UIError('Current native video identity required')
    b.send('attach_tab', {'tabId': plan['article_tab_id']})
    article = b.js("""JSON.stringify({url:location.href,title:document.querySelector('#activity-name')?.innerText.trim(),
    account:document.querySelector('#js_name')?.innerText.trim(),
    videos:[...document.querySelectorAll('mp-common-videosnap')].map(e=>({id:e.getAttribute('data-id'),nonce:e.getAttribute('data-nonceid')}))})""")
    if article['url'].split('#')[0] != row['url'].split('#')[0] or ' '.join((article.get('title') or '').split()) != ' '.join(plan['title'].split()) or article['account'] != plan['account'] or len(article['videos']) != 1:
        raise UIError('Public article/account/title/video differs')
    video = article['videos'][0]
    if plan.get('native_video_nonce') and video['nonce'] != str(plan['native_video_nonce']):
        raise UIError('Native video nonce differs')
    if plan.get('native_video_id') and video['id'] != plan['native_video_id']:
        raise UIError('Native video component ID differs')
    state.update(plan_sha256=fingerprint(plan), published=True, status='published', url=row['url'], native_id=plan['draft_id'])
    save(journal, state)
    return {'status': 'published', 'url': row['url'], 'native_video_verified': True, 'mobile_playback_verified': False}


def channels_order(b, plan, journal):
    check_extension('channels-order', plan)
    # Start with the real 更改排序 dialog already open; no framework state mutation.
    code = """(()=>{const r=document.querySelector('wujie-app').shadowRoot;
    return JSON.stringify([...r.querySelectorAll('.collection-order-draggable-list .drag-feed')].map(e=>{
    const h=e.querySelector('.drag-icon-wrap').getBoundingClientRect();return {text:e.innerText,x:h.x+h.width/2,y:h.y+h.height/2}}))})()"""
    rows = b.js(code)
    labels = plan['episode_labels']
    if len(rows) != len(labels) or any(sum(label in row['text'] for row in rows) != 1 for label in labels):
        raise UIError('Collection episode identity mismatch')
    for target, label in enumerate(labels):
        rows = b.js(code)
        start = next(i for i, row in enumerate(rows) if label in row['text'])
        if start == target:
            continue
        x, y = rows[start]['x'], rows[start]['y']
        end = rows[target]['y'] - 12
        b.cdp('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y)
        b.cdp('Input.dispatchMouseEvent', type='mousePressed', x=x, y=y, button='left', clickCount=1)
        for i in range(1, 17):
            b.cdp('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y+(end-y)*i/16, buttons=1)
            time.sleep(.06)
        b.cdp('Input.dispatchMouseEvent', type='mouseReleased', x=x, y=end, button='left', clickCount=1)
        time.sleep(.3)
    rows = b.js(code)
    if not all(label in row['text'] for label, row in zip(labels, rows)):
        raise UIError('Drag did not establish requested order; not saved')
    return mutation(journal, plan, 'order_save', lambda: b.send('click', {'selector': plan['save_order_ref']}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['x-inspect', 'x-prepare', 'x-submit', 'x-confirm', 'x-confirm-scheduled', 'channels-upload', 'channels-order', 'article-check', 'wechat-confirm', 'media-drop', 'image-sequential', 'image-sequential-drop'])
    p.add_argument('--plan', required=True)
    p.add_argument('--journal', required=True)
    args = p.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding='utf-8'))
    check_extension(args.action, plan)
    read_state(args.journal, plan)
    b = Browser(plan['session'])
    b.send('attach_tab', {'tabId': plan['tab_id']})
    b.focus()
    try:
        fn = {'x-prepare': x_prepare, 'x-submit': x_submit, 'x-confirm': x_confirm, 'x-confirm-scheduled': x_confirm_scheduled, 'channels-upload': shadow_upload, 'channels-order': channels_order, 'wechat-confirm': wechat_confirm, 'media-drop':media_drop, 'image-sequential':image_sequential, 'image-sequential-drop': image_sequential_drop}
        result = fn[args.action](b, plan, args.journal) if args.action in fn else x_inspect(b) if args.action == 'x-inspect' else article_check(b, plan)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        b.focus(False)


if __name__ == '__main__':
    main()
