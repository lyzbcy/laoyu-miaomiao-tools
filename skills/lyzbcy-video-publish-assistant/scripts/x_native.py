"""X English textarea composer, Shanghai scheduled video only. No immediate-post fallback.

Use inside batch_pipeline.run() with approved Jobs. Pass a pre-existing local
and native duplicate check. The loaded composer is never cleared on failure.
"""
import json
from browser import UIError
from batch_pipeline import require, load
from schedule_checks import X_ROWS, x_clock, x_ready, x_receipt, shanghai

VIEW = r"""(()=>{
 const visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible';
 const fields=[...document.querySelectorAll('textarea[aria-multiline=true]')].filter(visible);
 if(fields.length!==1)throw Error('Unique textarea required');
 let q=fields[0],root=q;
 while(root&&!(root.querySelector('input[type=file]')&&[...root.querySelectorAll('button')].some(b=>['Schedule','Post'].includes(b.innerText.trim()))))root=root.parentElement;
 if(!root||root.querySelectorAll('textarea').length!==1||root.querySelectorAll('input[type=file]').length!==1)throw Error('Ambiguous composer');
 const controls=[...root.querySelectorAll('button')].filter(visible), lines=root.innerText.split('\n'), f=root.querySelector('input[type=file]');
 const v=[...root.querySelectorAll('video')].filter(visible);
 return JSON.stringify({text:q.value,ai:lines.includes('Made with AI'),schedule:lines.filter(t=>t.startsWith('Will send on ')),
   video:v.map(x=>[x.videoWidth,x.videoHeight,x.duration,x.readyState]),files:v.map(x=>x.ariaLabel),
   controls:controls.filter(b=>['Schedule','Post'].includes(b.innerText.trim())).map(b=>[b.innerText.trim(),b.disabled||b.ariaDisabled==='true']),
   retry:controls.some(x=>x.ariaLabel?.startsWith('Retry ')),
   edit:controls.filter(x=>x.ariaLabel?.startsWith('Edit ')).map(x=>x.ariaLabel),
   modal:[...document.querySelectorAll('[role=dialog]')].some(visible),
   labels:[...root.querySelectorAll('[role=status],[role=progressbar],progress')].filter(visible).map(x=>[x.innerText,x.ariaLabel,x.ariaValueNow]),
   upload:document.querySelectorAll('input[type=file]').length===1&&!f.disabled&&f.accept.includes('video/mp4')&&!f.files.length});
})()"""

CLICK = r"""(()=>{
 const c=CONFIG;
 if(location.origin!=='https://x.com'||location.pathname!=='/home'||Intl.DateTimeFormat().resolvedOptions().timeZone!=='Asia/Shanghai'||
    !document.body.innerText.split('\n').includes(c.account))throw Error('Account, host or timezone changed');
 const a=[...document.querySelectorAll(c.selector)].filter(e=>e.getClientRects().length&&!e.disabled&&e.ariaDisabled!=='true'&&e.innerText.trim()===c.label);
 if(a.length!==1)throw Error('Ambiguous choice');
 a[0].click();return true;
})()"""

FINAL = r"""(()=>{
 const c=CONFIG, visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible';
 const fields=[...document.querySelectorAll('textarea[aria-multiline=true]')].filter(visible);
 if(location.origin!=='https://x.com'||location.pathname!=='/home'||Intl.DateTimeFormat().resolvedOptions().timeZone!=='Asia/Shanghai'||
    !document.body.innerText.split('\n').includes(c.account)||fields.length!==1||fields[0].value!==c.text||
    [...document.querySelectorAll('[role=dialog]')].some(visible))throw Error('Check editor');
 let root=fields[0];
 while(root&&!(root.querySelector('input[type=file]')&&[...root.querySelectorAll('button')].some(e=>e.innerText.trim()==='Schedule')))root=root.parentElement;
 if(!root||root.querySelectorAll('textarea').length!==1||root.querySelectorAll('input[type=file]').length!==1)throw Error('Ambiguous draft');
 const lines=root.innerText.split('\n'),v=[...root.querySelectorAll('video')].filter(visible),buttons=[...root.querySelectorAll('button')].filter(visible);
 if(v.length!==1||v[0].ariaLabel!==c.preview||v[0].videoWidth!==c.w||v[0].videoHeight!==c.h||v[0].readyState<2||
    Math.abs(v[0].duration-c.duration)>.06||!lines.includes(c.time)||lines.filter(t=>t.startsWith('Will send on ')).length!==1||
    lines.includes('Made with AI')!==c.ai||buttons.some(b=>b.ariaLabel?.startsWith('Retry ')))throw Error('Draft changed');
 const send=buttons.filter(e=>!e.disabled&&e.ariaDisabled!=='true'&&e.innerText.trim()==='Schedule');
 if(send.length!==1)throw Error('Schedule button missing or ambiguous');
 send[0].click();return true
})()"""


def unique(b, account, selector, label):
    cfg=json.dumps(dict(account=account,selector=selector,label=label))
    return b.js(CLICK.replace('CONFIG',cfg))


def empty(v):
    return not v['text'] and not v['video'] and not v['modal'] and v['upload'] and not v['retry']


def calendar(b,job):
    date,clock,stamp=x_clock(job.when)
    t=shanghai(job.when)
    v=b.js(VIEW)
    require(empty(v) and v['schedule'] in ([],[stamp]),'Do not clear an existing draft')
    if not v['schedule']:
        b.tap(selector='button[aria-label="Schedule post"]')
        zone=r"""(()=>{const m=[...document.querySelectorAll('[role=dialog]')].filter(e=>e.getClientRects().length);
        return m.length===1&&/GMT\+8(?!\d|:([1-9]|\d[1-9]))/.test(m[0].innerText)})()"""
        b.wait(lambda:b.js(zone),timeout=10)
        selector='[role=dialog] button[aria-label="'+date+'"]'
        cfg=json.dumps(dict(selector=selector,time=t.strftime('%H:%M')))
        b.js("""(()=>{const c=CONFIG,a=document.querySelectorAll(c.selector);
        if(a.length!==1||a[0].disabled||a[0].ariaDisabled==='true')throw Error('Day absent');
        a[0].click();return true})()""".replace('CONFIG',cfg))
        unique(b,job.account,'[role=dialog] button[role=option]',clock)
        checked="""(()=>{const c=CONFIG;return document.querySelector('[role=dialog] input[type=time]')?.value===c.time&&
        document.querySelector(c.selector)?.tabIndex===0})()""".replace('CONFIG',cfg)
        b.wait(lambda:b.js(checked) and b.js(zone),timeout=8)
        unique(b,job.account,'[role=dialog] button','Schedule')
        b.wait(lambda:b.js(VIEW)['schedule']==[stamp],timeout=12)
    b.wait(lambda:empty(b.js(VIEW)),timeout=8)


class XDriver:
    site='x'

    def __init__(self, browser, binding, *, probe_existing, review, save_receipt):
        self.b=browser.pin_owned(binding[2],binding[1])
        require(browser.session==binding[0], 'Unexpected task')
        self.binding=binding
        self.probe_existing=probe_existing
        self.review=review
        self.save_receipt=save_receipt
        self.sent=set()
        self.permit=None

    def identity(self,j):
        self.b.assert_owned()
        require(j.site==self.site and j.mode=='schedule' and j.account.startswith('@'),
                'Explicit scheduled X account needed')
        data=self.b.js(r"""(()=>{const account=ACCOUNT;
            return location.origin==='https://x.com'&&location.pathname==='/home'&&
            Intl.DateTimeFormat().resolvedOptions().timeZone==='Asia/Shanghai'&&
            document.body.innerText.split('\n').filter(t=>t===account).length===1})()""".replace('ACCOUNT',json.dumps(j.account)))
        require(data is True, 'Account, URL or timezone changed')

    def probe(self,j):
        self.identity(j)
        return self.probe_existing(j)

    def config(self,j):
        m=json.loads(load(j.manifest))
        cfg=m['platforms']['x']
        size=[1920,1080] if j.sha!=j.original else m['resolution']
        return dict(text=cfg['description'],when=j.when,file=str(j.media),dimensions=size,
                    duration=m['duration_s'],ai=cfg['ai_disclosure'])

    def before_upload(self,j):
        self.identity(j)
        require(self.review(j,'source') is True, 'Review missing')
        if self.b.js("""[...document.querySelectorAll('[role=dialog]')].some(e=>e.getClientRects().length&&e.innerText.startsWith('Scheduled posts'))"""):
            self.b.tap(selector='[role=dialog] button[aria-label="Back"]')
            self.b.wait(lambda:not self.b.js(VIEW)['modal'],timeout=10)
        return empty(self.b.js(VIEW))

    def upload(self,j):
        self.identity(j)
        cfg=self.config(j)
        calendar(self.b,j)
        if cfg['ai'] and not self.b.js(VIEW)['ai']:
            self.b.tap(selector='button[aria-label="Content Disclosures"]')
            menu='[role=menuitemcheckbox][aria-checked=false]'
            self.b.wait(lambda:self.b.js("document.querySelector('[role=menuitemcheckbox]')!==null"),timeout=8)
            unique(self.b,j.account,menu,'Made with AI')
            self.b.wait(lambda:self.b.js(VIEW)['ai'],timeout=8)
        v=self.b.js(VIEW)
        require(empty(v) and v['ai']==cfg['ai'] and v['schedule']==[x_clock(j.when)[2]],'Draft changed')
        self.b.js("""(()=>{const a=[...document.querySelectorAll('textarea[aria-multiline=true]')].filter(e=>e.getClientRects().length);
        if(a.length!==1||a[0].value)throw Error('Draft not empty');a[0].focus();if(document.activeElement!==a[0])throw Error('Lost focus');return true})()""")
        self.b.insert(cfg['text'])
        self.b.wait(lambda:self.b.js(VIEW)['text']==cfg['text'],timeout=8)
        self.identity(j)
        v=self.b.js(VIEW)
        require(v['text']==cfg['text'] and v['ai']==cfg['ai'] and not v['video'] and v['upload']
                and v['schedule']==[x_clock(j.when)[2]] and not v['modal'],'Inspect native text and file')
        j.unchanged(live=True)
        self.b.upload('input[type=file]',j.media)

    def prepare(self,j):
        # Text, native disclosure and schedule must be set before video selection on this UI.
        self.identity(j)

    def evidence(self,j):
        return dict(site='x',account=j.account,fingerprint=j.fingerprint,media_sha256=j.sha,
                    mode=j.mode,when=j.when,one_match=True,visibility='public')

    def poll(self,j,native):
        self.identity(j)
        if x_ready(self.b.js(VIEW),**self.config(j)):
            return dict(self.evidence(j),status='ready',transferred=True)
        return None

    def final_check(self,j,native):
        review=self.review(j,'final')
        current=self.poll(j,native)
        require(current and isinstance(review,dict),'Final independent review required')
        for name in ('cover_ok','collection_ok','activity_ok','rights_ok','no_submission','authorization_ok'):
            current[name]=review.get(name) is True
        self.permit=None
        if all(current[key] for key in ('cover_ok','collection_ok','activity_ok','rights_ok','no_submission','authorization_ok')):
            self.permit=j
        return dict(current,quality_ok=True,copy_ok=True,ai_ok=True)

    def submit(self,j,native):
        require(j.key not in self.sent and self.permit==j,'Read back the first attempt or recheck')
        self.permit=None
        j.unchanged(live=True)
        self.identity(j)
        cfg=self.config(j)
        args=dict(account=j.account,text=cfg['text'],time=x_clock(j.when)[2],preview='Preview of '+j.media.name,
                  w=cfg['dimensions'][0],h=cfg['dimensions'][1],duration=cfg['duration'],ai=cfg['ai'])
        self.sent.add(j.key)
        self.b.js(FINAL.replace('CONFIG',json.dumps(args)))

    def readback(self,j,native):
        self.identity(j)
        dialogs=self.b.js("""JSON.stringify([...document.querySelectorAll('[role=dialog]')].filter(e=>e.getClientRects().length).map(e=>e.innerText.slice(0,640)))""")
        if not dialogs:
            if not empty(self.b.js(VIEW)):
                return None
            self.b.tap(selector='button[aria-label="Schedule post"]')
            self.b.wait(lambda:self.b.js("""[...document.querySelectorAll('[role=dialog] button')].some(e=>e.innerText.trim()==='View Scheduled Posts')"""),timeout=12)
            unique(self.b,j.account,'[role=dialog] button','View Scheduled Posts')
            self.b.wait(lambda:self.b.js("""[...document.querySelectorAll('[role=dialog]')].some(e=>e.innerText.startsWith('Scheduled posts'))"""),timeout=12)
        cfg=self.config(j)
        item=x_receipt(self.b.js(X_ROWS),cfg['text'],j.when)
        if item:
            self.save_receipt(j,item)
            return dict(self.evidence(j),status='scheduled',native_readback=True)
        return None
