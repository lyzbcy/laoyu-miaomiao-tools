"""Immediate Weibo publication with durable submit evidence and first-party readback."""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

SCOPE = '[class*=_publishCard_]'
CARD = "document.querySelector('textarea[placeholder]').closest('[class*=_publishCard_]')"


def now():
    return datetime.now().astimezone().isoformat(timespec='milliseconds')


def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), 'utf8')
    tmp.replace(path)


def posts(browser, uid):
    if not re.fullmatch(r"[0-9]+", uid):
        raise ValueError("Expected numeric Weibo UID")
    # Read the same account feed requested by the author's profile page.
    result = browser.js("""(async()=>{
        const r=await fetch('/ajax/statuses/mymblog?uid=%s&page=1&feature=0',{cache:'no-store'});
        if(!r.ok) throw Error('Author feed HTTP '+r.status);
        const j=await r.json();
        if(j.ok!==1 || !Array.isArray(j.data?.list)) throw Error('Author feed unavailable');
        return JSON.stringify(j.data.list.map(p=>({uid:String(p.user?.id),text:p.text_raw,
          id:p.mblogid,visibility:p.visible?.type,type:p.page_info?.object_type,duration:p.page_info?.media_info?.duration,
          media:p.page_info?.media_info?.media_id,created:p.created_at})));
    })()""" % uid)
    if not isinstance(result, list) or not result or not any(p['uid'] == uid for p in result):
        raise RuntimeError('Account feed could not be verified')
    return result


def find_post(browser, description, uid, duration):
    # The website may decorate hashtags or append its own video URL.
    key = description.splitlines()[0]
    matches = [p for p in posts(browser, uid) if p['uid'] == uid and key in (p['text'] or '')]
    if len(matches) > 1:
        raise RuntimeError('Multiple matching posts require inspection')
    if not matches:
        return None
    p = matches[0]
    if any(line.strip() not in p['text'] for line in description.splitlines()[1:] if line.strip() and not line.startswith('#')):
        raise RuntimeError('Caption identity ambiguous')
    if p.get('visibility') != 0 or p['type'] != 'video' or not p.get('media') or abs(float(p.get('duration') or 0) - duration) > 1.5 or not re.fullmatch(r'[a-zA-Z0-9]+', p['id']):
        raise RuntimeError('Matching text found, but video evidence is incomplete')
    return p


def set_text(browser, text):
    return browser.js("""(v=>{const e=document.querySelector('textarea[placeholder]');
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(e,v);
      e.dispatchEvent(new Event('input',{bubbles:true}));return e.value===v})(%s)""" % json.dumps(text))


def record_verified(path, receipt, post):
    receipt.update(status='immediate_public_verified', native_id=post['id'],
                   public_link=f"https://weibo.com/{post['uid']}/{post['id']}", media_id=post['media'],
                   duration_seconds=post['duration'], native_visibility=post['visibility'], platform_created_at=post['created'], verified_at=now())
    save(path, receipt)


def publish(browser, row, directory, *, account, uid, duration):
    if not re.fullmatch(r"[0-9]+", uid) or not account or duration <= 0:
        raise ValueError("Expected account, uid and positive duration")
    if row.get('publication_mode') != 'immediate' or row['key'] != 'weibo':
        raise ValueError('Immediate Weibo authorization required')
    path = directory / 'weibo-4k-immediate.json'
    description = row['description']
    with Path(row['video']).open('rb') as media:
        if hashlib.file_digest(media, 'sha256').hexdigest() != row['videoSha256'] or row['resolution'] != [3840,2160]:
            raise ValueError('Approved master differs')
    marker = browser.js("[...document.querySelectorAll('a[title]')].find(e=>e.title===%s)?.href" % json.dumps(account))
    if marker != f'https://weibo.com/u/{uid}':
        raise ValueError('Unexpected Weibo account')
    receipt = json.loads(path.read_text('utf-8-sig')) if path.exists() else {}
    if receipt and (receipt['video_sha256'] != row['videoSha256'] or receipt['description'] != description):
        raise ValueError('Receipt belongs to another master or caption')
    if receipt.get('status') == 'immediate_public_verified':
        return receipt
    post = find_post(browser, description, uid, duration)
    if post:
        record_verified(path, receipt or dict(day=row['day'],description=description,video_sha256=row['videoSha256'],submission_attempted=False), post)
        return
    if receipt:
        raise RuntimeError('Prior submission awaiting readback')
    from local_queue_policy import require_active
    require_active('weibo')
    text = lambda: browser.js(CARD + '.innerText')
    draft = directory / 'weibo-prior-draft.json'
    if not receipt:
        if not re.search(r'(?m)^公开$', text()) or re.search(r'(?m)^\d+:\d\d$|^\d+%$', text()):
            raise RuntimeError('Inspect existing media or visibility before changing the composer')
        prior = browser.js("document.querySelector('textarea[placeholder]').value")
        if prior:
            save(draft, {'text':prior})
        receipt = dict(day=row['day'], platform='weibo', mode='immediate', video=row['video'],
                       video_sha256=row['videoSha256'], resolution=row['resolution'], description=description,
                       started_at=now(), submission_attempted=False, status='upload_started')
        with path.open('x', encoding='utf8') as f:
            json.dump(receipt, f, ensure_ascii=False)
        if not set_text(browser, description):
            raise RuntimeError('Caption did not match')
        if '内容由AI生成' not in text().splitlines():
            browser.tap(text='内容声明', scope=SCOPE)
            browser.tap(text='内容由AI生成', scope=SCOPE)
        browser.send('upload', {'selector': SCOPE+' input[type=file]', 'files':[row['video']]})
    minutes, seconds = divmod(int(duration), 60)
    browser.wait(lambda: f'{minutes}:{seconds:02d}' in text().splitlines(), timeout=210)
    lines = text().splitlines()
    if ('公开' not in lines or '内容由AI生成' not in lines or
            browser.js("document.querySelector('textarea[placeholder]').value") != description):
        raise RuntimeError('Final visibility, disclosure or caption mismatch')
    require_active('weibo')
    receipt.update(submission_attempted=True, attempted_at=now(), status='submission_pending_readback',
                   ai_declaration='内容由AI生成')
    save(path, receipt)
    browser.js("""(()=>{const c=COMPOSER_CARD;const a=[...c.querySelectorAll('button')].filter(
      e=>e.innerText.trim()==='发送'&&e.getClientRects().length&&!e.disabled);
      if(a.length!==1)throw Error('Send button missing or ambiguous');a[0].click();return true})()""".replace('COMPOSER_CARD', CARD))
    post = browser.wait(lambda: find_post(browser, description, uid, duration), timeout=100, interval=1)
    record_verified(path, receipt, post)
    if draft.exists() and not browser.js("document.querySelector('textarea[placeholder]').value"):
        set_text(browser, json.loads(draft.read_text('utf8'))['text'])
    return receipt

