"""Opt-in YouTube Studio scheduling for an approved desktop workflow.

No CLI. The project supplies live account and history checks, evidence storage,
review decisions and browser ownership. This adapter never closes an active draft.
"""
from datetime import datetime
from pathlib import Path
import json
import re
from batch_pipeline import require, load
import studio_checks as audit

ROOT = 'ytcp-uploads-dialog'
TITLE = ROOT+' [contenteditable=true][aria-label^="添加一个可描述你视频的标题"]'
DESC = ROOT+' [contenteditable=true]:is([aria-label^="向观众介绍你的视频"],[aria-label^="向观看者介绍你的视频"])'
TIME = ROOT+' input[aria-labelledby^=paper-input-label-]'
UPLOAD = 'input[name=Filedata]'
COVER = 'input#file-loader[type=file]'
KIDS = 'tp-yt-paper-radio-button[name=VIDEO_MADE_FOR_KIDS_NOT_MFK]'
AI = 'tp-yt-paper-radio-button[name=VIDEO_HAS_ALTERED_CONTENT_YES]'
CATEGORY = 'ytcp-form-select#category ytcp-text-dropdown-trigger'
# Capture only the upload dialog, never a link belonging to a background list.
PANEL = r"""(()=>{
 const show=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
 const a=[...document.querySelectorAll('ytcp-uploads-dialog')].filter(show);
 if(!a.length)return null;
 if(a.length!==1)throw Error('Ambiguous upload dialog');
 const r=a[0], ids=new Set();
 const param=new URL(location.href).searchParams.get('udvid');
 if(param)ids.add(param);
 for(const link of r.querySelectorAll('a[href]')){
   const u=new URL(link.href);
   if(u.origin==='https://youtu.be' && /^\/[A-Za-z0-9_-]{11}$/.test(u.pathname))ids.add(u.pathname.slice(1));
 }
 if(ids.size>1)throw Error('Mismatched video IDs');
 const date=r.querySelector('ytcp-text-dropdown-trigger#datepicker-trigger');
 const fields=[...r.querySelectorAll('input[aria-labelledby^="paper-input-label-"]')].filter(show);
 return JSON.stringify({native_id:[...ids][0]||null,text:r.innerText,date:date&&show(date)?date.innerText:null,
   clock:fields.length===1?fields[0].value:null,active:fields.includes(document.activeElement)});
})()"""

FIELDS = r"""(()=>{
 const cfg=CONFIG;
 const show=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
 const roots=[...document.querySelectorAll('ytcp-uploads-dialog')].filter(show);
 if(roots.length!==1)throw Error('No unique upload dialog');
 const root=roots[0],one=sel=>{const nodes=[...document.querySelectorAll(sel)].filter(e=>show(e)&&root.contains(e));
   if(nodes.length!==1)throw Error('Not one field');return nodes[0]};
 const links=[...new Set([...root.querySelectorAll('a[href]')].map(e=>e.href)
   .filter(x=>/^https:\/\/youtu\.be\/[A-Za-z0-9_-]{11}$/.test(x)))];
 const noAd=[...root.querySelectorAll('[role=radio],tp-yt-paper-radio-button')].filter(e=>show(e)&&
   ((e.ariaLabel||'').trim()==='否，我的视频不包含付费宣传内容'||e.innerText.trim()==='否，我的视频不包含付费宣传内容'));
 return JSON.stringify({title:one(cfg.title).innerText,desc:one(cfg.desc).innerText,
   ai:one(cfg.ai).getAttribute('aria-checked'),kids:one(cfg.kids).getAttribute('aria-checked'),
   paid_no:noAd.length===1&&noAd[0].getAttribute('aria-checked')==='true',
   dropdowns:[...root.querySelectorAll('ytcp-text-dropdown-trigger')].filter(show).map(e=>e.innerText),
   native_url:links.length===1?links[0]:null});
})()""".replace('CONFIG',json.dumps(dict(title=TITLE,desc=DESC,ai=AI,kids=KIDS)))

# Browser command does a final same-page check. It never chooses an alternate button.
SCHEDULE = r"""(()=>{
 const q=CONFIG;
 if(location.origin!=='https://studio.youtube.com'||!location.pathname.startsWith('/channel/'+q.channel+'/'))
   throw Error('Wrong channel');
 const show=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
 const roots=[...document.querySelectorAll('ytcp-uploads-dialog')].filter(show);
 if(roots.length!==1)throw Error('No unique upload dialog');
 const r=roots[0],t=r.innerText.split('\n').map(x=>x.trim());
 const param=new URL(location.href).searchParams.get('udvid');
 const links=[...new Set([...r.querySelectorAll('a[href]')].map(e=>e.href).filter(x=>x.startsWith('https://youtu.be/')))];
 const times=[...r.querySelectorAll('input[aria-labelledby^=paper-input-label-]')].filter(show);
 const buttons=[...r.querySelectorAll('button')].filter(e=>show(e)&&e.innerText.trim()==='预定');
 if((param&&param!==q.id)||links.length!==1||links[0]!=='https://youtu.be/'+q.id||
    !t.includes(q.title)||!t.includes('已保存为私享视频')||!t.includes('安排设为公开视频的时间')||
    r.querySelector('ytcp-text-dropdown-trigger#datepicker-trigger')?.innerText!==q.date||
    times.length!==1||times[0].value!==q.hm||times[0]===document.activeElement||
    buttons.length!==1||buttons[0].disabled||buttons[0].ariaDisabled==='true')throw Error('Schedule changed');
 const box=buttons[0].getBoundingClientRect(),hit=document.elementFromPoint(box.x+box.width/2,box.y+box.height/2);
 if(!hit||!buttons[0].contains(hit))throw Error('Button covered');
 buttons[0].click();return true;
})()"""


class StudioDriver:
    """One Studio tab, one active editor. No bearer tokens or implicit approval."""
    site = 'youtube'

    def __init__(self,browser,binding,*,probe_existing,review,save_receipt,category,language):
        require(browser.session==binding[0] and category and language, 'Missing explicit profile')
        self.b = browser.pin_owned(binding[2],binding[1])
        self.binding = binding
        self.probe_existing = probe_existing
        self.review = review
        self.save_receipt = save_receipt
        self.category, self.language = category,language
        self.records = {}
        self.permit = None
        self.sent = set()

    def item(self,j):
        m = json.loads(load(j.manifest))
        item = m['platforms'][self.site]
        require(j.site==self.site and j.mode=='schedule' and j.original==j.sha and
                m['resolution']==[3840,2160] and item['ai_disclosure'] is True and
                re.fullmatch(r'UC[A-Za-z0-9_-]{22}',item['channel_id']) and
                item['series'].strip() and not any(x in item['series'] for x in ('"','\n')),
                'Requires approved landscape 4K, AI, channel, series and schedule')
        audit.clock(j.when)
        return item

    def identity(self,j):
        self.b.assert_owned()
        item = self.item(j)
        origin = self.b.js("""JSON.stringify([location.origin,location.pathname,
                                      Intl.DateTimeFormat().resolvedOptions().timeZone])""")
        require(origin[0]=='https://studio.youtube.com' and origin[1].startswith('/channel/'+item['channel_id']+'/')
                and origin[2]=='Asia/Shanghai', 'Account, Studio URL or timezone changed')
        return item

    def proof(self,j,uid,status,**extra):
        return dict(site=j.site,account=j.account,media_sha256=j.sha,fingerprint=j.fingerprint,
                    native_id=uid,one_match=True,mode=j.mode,when=j.when,visibility='public',
                    status=status,**extra)

    def tree(self):
        return self.b.send('snapshot',{'format':'aria','max_chars':42000})['tree_text']

    def panel(self,uid):
        current = self.b.js(PANEL)
        require(current and current['native_id']==uid and audit.ID.fullmatch(uid or ''),
                'Studio no longer shows this video')
        return current

    def probe(self,j):
        self.identity(j)
        return self.probe_existing(j)

    def before_upload(self,j):
        self.identity(j)
        result = self.review(j,'source',{})
        if not isinstance(result,dict) or not all(result.get(k) is True for k in
                ('source_ok','account_ok','no_submission','authorization_ok','not_for_kids','no_paid_promotion')):
            return False
        return not self.b.js(PANEL) and j.key not in self.records and j.key not in self.sent

    def upload(self,j):
        self.identity(j)
        b = self.b
        require(j.key not in self.records and not b.js(PANEL), 'Do not replace a draft')
        self.records[j.key] = {'selection_attempted':True}
        if not b.js("!!document.querySelector('input[name=Filedata]')"):
            b.tap(selector='ytcp-icon-button[aria-label="上传视频"]')
        b.wait(lambda:b.js("document.querySelectorAll('input[name=Filedata]').length===1"),timeout=12)
        self.identity(j)
        j.unchanged(live=True)
        b.upload(UPLOAD,j.media)
        def match():
            v = b.js(PANEL)
            if v and v.get('native_id') and j.media.name in v['text'].splitlines():
                return v['native_id']
        uid = b.wait(match, timeout=45)
        require(audit.ID.fullmatch(uid),'Missing video reference after selection')
        self.records[j.key]['id'] = uid
        return self.proof(j,uid,'bound')

    def option(self, name):
        b = self.b
        target = """(()=>{const a=[...document.querySelectorAll('tp-yt-paper-item')].filter(e=>
                  e.getClientRects().length&&e.innerText.trim()===EXPECTED);
                  if(a.length>1)throw Error('Ambiguous option');
                  if(!a.length)return false;if(COMMIT)a[0].click();return true})()"""
        def select(commit):
            return b.js(target.replace('COMMIT',json.dumps(commit)).replace('EXPECTED',json.dumps(name)))
        b.wait(lambda:select(False),timeout=10)
        require(select(True), 'Option changed')

    def details(self,j,uid,item):
        b = self.b
        for selector in (TITLE,DESC):
            b.wait(lambda:b.js("[...document.querySelectorAll("+json.dumps(selector)+
                               ")].filter(e=>e.getClientRects().length).length===1"),timeout=12)
        self.panel(uid)
        b.edit(TITLE,item['title'])
        b.edit(DESC,item['description'])
        b.tap(selector=KIDS)
        cover = (j.manifest.parent/json.loads(load(j.manifest))['covers']['16:9']).resolve()
        j.unchanged(live=True)
        self.panel(uid)
        b.upload(COVER,cover)
        b.wait(lambda:cover.name in audit.dialog(self.tree()),timeout=20)
        b.semantic('button','显示高级设置')
        b.tap(selector=AI)
        b.semantic('radio','否，我的视频不包含付费宣传内容')
        if b.js('document.querySelector('+json.dumps(CATEGORY)+').innerText.trim()')!=self.category:
            b.tap(selector=CATEGORY)
            self.option(self.category)
        lang = b.js("""[...document.querySelectorAll('ytcp-text-dropdown-trigger')].find(
               e=>e.getClientRects().length&&e.innerText.startsWith('视频语言'))?.innerText""")
        if lang!='视频语言\n'+self.language:
            b.semantic('button','视频语言 选择')
            self.option(self.language)
        self.panel(uid)
        b.semantic('button','选择播放列表')
        label = 'checkbox "'+item['series']+'"'
        def row():
            matches = [x for x in self.tree().splitlines() if label in x]
            require(len(matches)<=1,'Playlist ambiguous')
            return matches[0] if matches else None
        choice = b.wait(row,timeout=12)
        if 'checked=false' in choice:
            b.semantic('checkbox',item['series'])
        b.wait(lambda:'checked=true' in (row() or ''),timeout=6)
        b.semantic('button','完成',scope='ytcp-playlist-dialog')
        def verify():
            data = b.js(FIELDS)
            if not data['paid_no'] or item['series'] not in data['dropdowns']:
                return None
            return data if audit.metadata(data,item,uid,self.category,self.language) else None
        meta = b.wait(verify,timeout=10)
        self.panel(uid)
        b.semantic('tab','检查')
        return meta

    def prepare(self,j):
        current = self.records[j.key]
        uid = current['id']
        item = self.identity(j)
        require('metadata' not in current,'Already edited')
        current['metadata'] = self.details(j,uid,item)
        return self.proof(j,uid,'bound')


    def observe(self,j,uid,item):
        current = self.records[j.key]
        require(current['id']==uid,'Unexpected video in progress')
        audit.metadata(current['metadata'],item,uid,self.category,self.language)
        panel = self.panel(uid)
        tree = self.tree()
        self.panel(uid)
        if 'rights' in current:
            if '正在保存' in panel['text'] or '已保存为私享视频' not in panel['text']:
                return self.proof(j,uid,'processing',transferred=True)
            date, hm = audit.clock(j.when)
            require(panel['date']==date and panel['clock']==hm and not panel['active'],
                    'Actual schedule fields changed')
            current['schedule_preflight'] = audit.schedule(tree,uid,item['title'],j.when,current['rights'])
            return self.proof(j,uid,'ready',transferred=True)
        transferred, rights = audit.checks(dict(panel,tree=tree),uid,item['title'])
        return self.proof(j,uid,'processing' if rights=='waiting' else 'edit_ready',
                          transferred=transferred,rights=rights)

    def poll(self,j,native):
        return self.observe(j,native,self.identity(j))

    def set_time(self,j,uid):
        b = self.b
        date, hm = audit.clock(j.when)
        self.panel(uid)
        b.semantic('tab','公开范围')
        b.semantic('button','Click to expand')
        day = datetime.fromisoformat(j.when)
        b.wait(lambda:'安排设为公开视频的时间' in self.panel(uid)['text'],timeout=12)
        if self.panel(uid)['date']!=date:
            b.semantic('button',self.panel(uid)['date'])
            cfg = json.dumps(dict(month=f'{day.year}年{day.month}月',day=str(day.day)))
            select = """(()=>{const q=CONFIG,items=[...document.querySelectorAll('ytcp-date-picker .calendar-day')]
              .filter(e=>e.getClientRects().length&&e.innerText.trim()===q.day&&
               e.closest('[role=listitem]')?.getAttribute('aria-label')===q.month);
              if(items.length>1)throw Error('Ambiguous date');
              if(!items.length||items[0].disabled||items[0].ariaDisabled==='true')return false;
              if(COMMIT)items[0].click();return true})()""".replace('CONFIG',cfg)
            b.wait(lambda:b.js(select.replace('COMMIT','false')),timeout=12)
            self.panel(uid)
            require(b.js(select.replace('COMMIT','true')), 'Date unavailable')
        b.wait(lambda:self.panel(uid)['date']==date,timeout=12)
        j.unchanged(live=True)
        b.edit(TIME,hm)
        b.js("document.activeElement?.blur();true")
        b.wait(lambda:self.panel(uid)['clock']==hm and not self.panel(uid)['active'],timeout=10)

    def finish_prepare(self,j,uid):
        b = self.b
        item = self.identity(j)
        current = self.records[j.key]
        require('rights' not in current, 'Do not repeat the edit')
        v = self.observe(j,uid,item)
        require(v['status']=='edit_ready','Upload or checks changed')
        rights = v['rights']
        current['copyright_check'] = self.panel(uid)['text']
        if rights=='review_claim':
            b.semantic('button','查看详情')
            tree = b.wait(lambda:t if '返回上传流程' in (t:=self.tree()) else None,timeout=20)
            current['copyright_claim'] = audit.unrestricted_claim(tree,item['title'])
            b.semantic('button','返回上传流程')
            b.wait(lambda:self.b.js(PANEL) and '版权' in self.panel(uid)['text'],timeout=10)
        current['rights'] = rights
        decision = self.review(j,'rights',dict(current))
        require(decision.get('rights_ok') is True and (rights=='clear' or
                decision.get('allow_unrestricted_claim') is True), 'Copyright review not approved')
        self.identity(j)
        j.unchanged(live=True)
        self.set_time(j,uid)
        return self.proof(j,uid,'prepared')

    def final_check(self,j,uid):
        self.permit = None
        v = self.poll(j,uid)
        require(v['status']=='ready' and j.key not in self.sent, 'Recheck schedule')
        current = self.records[j.key]
        review = self.review(j,'final',dict(current))
        required = ('account_ok','quality_ok','copy_ok','cover_ok','ai_ok','collection_ok',
                    'activity_ok','rights_ok','no_submission','authorization_ok')
        require(all(review.get(k) is True for k in required),'Missing final review')
        if current['rights']=='review_claim':
            require(review.get('allow_unrestricted_claim') is True,'Claim not explicitly accepted')
        self.permit = (j.key,uid,j.fingerprint)
        return dict(v,**{k:True for k in required})

    def submit(self,j,uid):
        require(j.key not in self.sent and self.permit==(j.key,uid,j.fingerprint),'Need fresh review')
        self.permit = None
        item = self.identity(j)
        require(self.observe(j,uid,item)['status']=='ready','Schedule no longer ready')
        date, hm = audit.clock(j.when)
        cfg = dict(id=uid,channel=item['channel_id'],title=item['title'],date=date,hm=hm)
        j.unchanged(live=True)
        self.sent.add(j.key)
        require(self.b.js(SCHEDULE.replace('CONFIG',json.dumps(cfg))) is True,
                'Verify result on original video')

    def readback(self,j,uid):
        item = self.identity(j)
        if not uid:
            return None
        part = audit.receipt(self.tree(),uid,item['title'],j.when)
        if not part:
            return None
        result = self.proof(j,uid,'scheduled',native_readback=True)
        require(self.save_receipt(j,dict(result),dict(self.records.get(j.key,{}),native_receipt=part))
                is True,'Persist receipt first')
        if j.key in self.sent:
            # Do not touch another tab or a dialog recovered from an earlier run.
            fresh = audit.receipt(self.tree(),uid,item['title'],j.when)
            refs = re.findall(r'button "关闭" \[ref=([a-zA-Z0-9_-]+)\]',fresh or '')
            if len(refs)==2:
                self.b.send('click',{'selector':refs[-1]})
                self.b.wait(lambda:not self.b.js(PANEL),timeout=10)
        return result
