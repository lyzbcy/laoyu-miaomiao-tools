"""Minimal native observations for English X and Simplified Chinese TikTok Studio.
The caller verifies ownership, allowed source, time zone and original attempt separately.
"""
import re
from datetime import datetime, timedelta
from pathlib import Path
from browser import UIError

DAYS = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
MONTHS = ('January February March April May June July August September October '
          'November December').split()


def shanghai(value):
    t = datetime.fromisoformat(value)
    if t.utcoffset() != timedelta(hours=8) or t.second or t.microsecond:
        raise UIError('Use explicit Shanghai time to the minute')
    return t


def x_clock(value):
    t = shanghai(value)
    weekday, month = DAYS[t.weekday()], MONTHS[t.month-1]
    clock = f"{t.hour%12 or 12}:{t.minute:02} " + ('PM' if t.hour>=12 else 'AM')
    return (f'{weekday}, {month} {t.day}, {t.year}',clock,
            f'Will send on {weekday[:3]}, {month[:3]} {t.day}, {t.year} at {clock}')


def x_ready(view, *, text, when, file, dimensions, duration, ai):
    """Character counters are not upload progress. Hidden retry templates are ignored by the reader."""
    name = Path(file).name
    if (view.get('text') != text or view.get('schedule') != [x_clock(when)[2]]
            or view.get('ai') is not ai or view.get('retry') is not False):
        raise UIError('Inspect text/time/disclosure or visible error; no retry')
    if (view.get('modal') is not False or view.get('files') != ['Preview of '+name]
            or view.get('edit') != ['Edit '+name] or view.get('controls') != [['Schedule',False]]):
        return False
    for _,label,_ in view['labels']:
        c = re.fullmatch(r'(\d+) of 280 characters',label or '')
        if not c or int(c[1])>280:
            return False
    v = view['video']
    return bool(len(v)==1 and v[0][:2]==list(dimensions) and
                abs(v[0][2]-duration)<.06 and v[0][3]>=2)


X_ROWS = r"""(()=>{
 if(location.origin!=='https://x.com'||Intl.DateTimeFormat().resolvedOptions().timeZone!=='Asia/Shanghai')
   throw Error('Wrong account page or timezone');
 let d=[...document.querySelectorAll('[role=dialog]')].filter(e=>e.getClientRects().length&&
   e.innerText.trim().startsWith('Scheduled posts'));
 if(d.length!==1)throw Error('Ambiguous schedule list');
 return JSON.stringify([...d[0].querySelectorAll('li')].filter(e=>e.getClientRects().length).map(e=>({
    text:e.innerText,media:[...e.querySelectorAll('img[alt="Attached media"]')].map(x=>[x.naturalWidth,x.naturalHeight])
 })));
})()"""


def x_receipt(rows, text, when):
    label = x_clock(when)[2]
    hits = [r for r in rows if r.get('text','').partition('\n')[0] == label and
            r['text'].partition('\n')[2].strip() == text.strip()]
    if len(hits)>1:
        raise UIError('More than one matching scheduled post')
    if hits:
        m = hits[0]['media']
        if len(m)==1 and len(m[0])==2 and min(m[0])>0:
            return hits[0]
    return None


def tt_ready(view, *, file, text, when, ratio_sha, self_promo, partner, ai, quality='4K'):
    """Check an approved AI/promotion decision; never infer an endorsement or music licence."""
    t = shanghai(when)
    if not all(type(x) is bool for x in (self_promo,partner,ai)):
        raise UIError('Explicit disclosure decisions required')
    fields = [f'{t.year}年{t.month}月{t.day}日',t.strftime('%H:%M')]
    if not (all(x in view['source'] for x in [Path(file).name, quality, '已上传']) and
            view['duration'] and view['identity'] and view['native']==view['text']==view['preview']==text and
            view['radio']==[['post_now',False],['schedule',True]] and view['timezone']=='(GMT+8) 本地时间' and
            view['when']==fields and view['public'] and view['ai'] is ai and view['music'] and
            view['can']==1 and not view['dialog'] and not view['tags'] and view['hd']==[True] and
            view['declared']==[self_promo or partner] and view['self']==[self_promo] and view['partner']==[partner]
            and re.fullmatch('[0-9a-f]{64}',ratio_sha) and view['cover_sha256']==ratio_sha and
            0<=view['preview_rgb_mae']<13):
        raise UIError('Check original caption, cover, disclosure, rights, identity or scheduling')
    return True


def tt_receipt(rows, *, account, text, when, duration_label):
    """The native list omits year. A bound editor preflight with the full year is required."""
    t = shanghai(when)
    stamp = f'{t.month}月{t.day}日 {t:%H:%M} (GMT+8) Shanghai'
    url = r'https://www\.tiktok\.com/@'+re.escape(account.lstrip('@'))+r'/video/([0-9]{15,24})'
    matching = []
    for row in rows:
        m = re.fullmatch(url, row['url'])
        labels = row['text'].splitlines()
        if not m or row['caption']!=text or not all(s in labels for s in (stamp,'所有人',duration_label)):
            continue
        if any(bad in row['text'] for bad in ('审查中','审核中','未通过','仅自己','违规','下架')):
            raise UIError('Native status is not a clean schedule')
        matching.append(m[1])
    if len(matching)>1:
        raise UIError('Ambiguous video ID')
    return matching[0] if matching else None


def route_hold(site, ui, *, want_4k=True, schedule=True):
    """Return only a *known* block. No block does not imply authenticated or eligible."""
    if site=='zhihu' and want_4k and re.search(r'最大支持\s*1080[pP]|压缩为\s*1920\s*\*\s*1080',ui):
        return 'resolution'
    if site=='dailymotion' and schedule and 'Become a Creator' in ui:
        return 'creator_schedule'
    if site=='bluesky' and schedule and '发布帖文' in ui and not re.search('定时|预约|Schedule',ui):
        return 'no_schedule_seen'
    if site=='netease' and ('未上线' in ui or re.search(r'已发布\s*\d+\s*/\s*0(?!\d)',ui)):
        return 'no_quota'
    return None

TT_ROWS = r"""(()=>{
 if(location.origin!=='https://www.tiktok.com'||location.pathname!=='/tiktokstudio/content')
   throw Error('Use the creator content page');
 const links=[...document.querySelectorAll('a[href*="/video/"]')];
 const rows=[];
 for(const link of links){
   if(!link.getClientRects().length||!link.innerText.trim())continue;
   let row=link;
   for(let level=0;level<14&&row;level++,row=row.parentElement){
     const items=[...row.querySelectorAll('a[href*="/video/"]')];
     if(items.length>2||items.some(e=>e.pathname!==link.pathname))break;
     const text=row.innerText;
     if(!text.includes('(GMT+8) Shanghai')||!text.split('\n').includes('所有人'))continue;
     rows.push({text,caption:link.innerText.trim(),url:link.origin+link.pathname});
     break;
   }
 }
 return JSON.stringify(rows);
})()"""
