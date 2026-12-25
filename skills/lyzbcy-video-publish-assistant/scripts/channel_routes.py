"""WebBridge page checks and single-video preparation. No final submit."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from browser import Browser, UIError
from local_queue_policy import require_active

ROUTES = {
    'bluesky': ('bsky.app', ('/', '/profile/')),
    'dailymotion': ('www.dailymotion.com', ('/partner','/partner/')),
    'csdn': ('mp.csdn.net', ('/', '/mp_others/creation/videoUpload', '/mp_others/creation/videoEditorial', '/mp_others/manage/video')),
    'zhihu': ('www.zhihu.com', ('/upload-video', '/creator', '/creator/manage/creation/zvideo')),
    'tiktok': ('www.tiktok.com', ('/tiktokstudio/upload', '/tiktokstudio/content', '/tiktokstudio')),
    'netease': ('mp.163.com', ('/',)),
    'juejin': ('juejin.cn', ('/creator/home', '/creator/content/article/essays', '/editor/drafts/')),
    'producthunt': ('www.producthunt.com', ('/posts/',)),
}
VIDEO = {
    'zhihu': ('拖放要上传的视频文件', 'input.VideoUploadButton-fileInput', '上传成功'),
    'tiktok': ('选择要上传的视频', 'input[accept="video/*"]', '已上传'),
}


def route(platform, url):
    u = urlsplit(url)
    host, paths = ROUTES[platform]
    if u.scheme != 'https' or u.netloc != host:
        raise UIError('Unexpected origin')
    if u.path not in paths and not any(p != '/' and p.endswith('/') and u.path.startswith(p) for p in paths):
        raise UIError('Unexpected creator route')
    if platform=='dailymotion' and not re.fullmatch(r'/partner(?:/x[a-z0-9]+/media/video(?:/details/x[a-z0-9]+)?)?',u.path):
        raise UIError('Unexpected Studio screen')
    if platform=='bluesky' and not re.fullmatch(r'/|/profile/[a-zA-Z0-9.:-]+(?:/post/[a-z0-9]+)?',u.path):
        raise UIError('Unexpected profile')
    return u.path


def classify(p, text):
    if p=='bluesky':
        if any(v in text for v in ('验证你的电子邮箱','已发送电子邮件','验证流程','Verify your email','Confirm your email')):
            return 'hold:email'
        if '编辑个人资料' in text or 'Edit Profile' in text:
            return 'check:own-profile'
        return 'inspect'
    if p=='dailymotion':
        if any(x in text for x in ('达到上传','上传限制','已达到','上传失败','upload limit','Upload failed')):
            return 'hold:quota-or-failure'
        if '视频已发布' in text:
            return 'check:studio-receipt'
        if '草稿/私密' in text or '正在上传' in text or '发布视频' in text:
            return 'hold:inspect-existing'
        if '选择视频' in text:
            return 'check:picker'
        return 'check:library' if '添加视频' in text else 'inspect'
    if p == 'csdn':
        if '上传成功' in text:
            return 'check:technical-noncommercial-only'
        if '视频上传规范' in text:
            return 'hold:exclude-advertising'
        return 'inspect'
    if p == 'netease':
        if '审核中' in text or re.search(r'已发布\s*\d+\s*/\s*0(?!\d)', text):
            return 'hold:review-or-no-quota'
        quota = re.search(r'已发布\s*(\d+)\s*/\s*(\d+)', text)
        if not quota or int(quota[1]) >= int(quota[2]):
            return 'hold:unknown-or-full'
        return 'check:video' if '点击上传' in text else 'check:account'
    if p == 'juejin':
        return 'article-only' if '写文章' in text or '文章管理' in text else 'unknown'
    if p == 'producthunt':
        if '草稿' in text or 'draft' in text.lower():
            return 'existing-draft'
        return 'check:launch'
    if VIDEO[p][0] in text:
        return 'empty-editor'
    if VIDEO[p][2] in text:
        return 'media-present'
    return 'inspect'


def receipts(p, items):
    output = {}
    for item in items:
        url = item['url'].split('?')[0]
        line = item['line']
        if p == 'zhihu':
            if not re.fullmatch(r'https://www\.zhihu\.com/pin/\d+',url) or '发布于' not in line:
                continue
            status = 'review' if '审核中' in line else 'listed'
        elif p == 'tiktok':
            if not re.fullmatch(r'https://www\.tiktok\.com/@[\w.-]+/video/\d+',url):
                continue
            status = ('review' if '审查中' in line or '审核中' in line else
                      'private' if '仅自己' in line else 'everyone' if '所有人' in line else 'listed')
        else:
            continue
        if re.search('未通过|违规|下架|违反',line):
            status = 'check:moderation'
        output[url] = status if url not in output or output[url] == status else 'check:conflict'
    return output


ROWS = """[...document.links].filter(a=>/\\/pin\\/|\\/video\\//.test(a.href)).map(a=>{
 let row=a;
 if(a.href.includes('tiktok.com/')){
  for(let i=0;i<12&&row.parentElement;i++){
   if(row.parentElement.querySelectorAll('a[href*="/video/"]').length>1)break;
   row=row.parentElement;
   if(/所有人|仅自己|好友/.test(row.innerText))break;
  }
 }
 return {url:a.href.split('?')[0],line:row.innerText.slice(0,2000)}
}).slice(0,150)"""


def current(b, tab, p):
    selected = b.send('attach_tab', {'tabId':tab})
    if selected.get('tabId') != tab:
        raise UIError('Tab changed')
    return route(p, selected['url'])


def inspect(b, tab, p):
    path = current(b, tab, p)
    text = b.js('document.body.innerText.slice(0,4500)') or ''
    out = {'platform':p, 'state':classify(p,text), 'account_verified':False}
    if path in ('/creator/manage/creation/zvideo','/tiktokstudio/content'):
        out['receipts'] = receipts(p,b.js(ROWS))
    if p=='dailymotion' and path.endswith('/media/video'):
        out['studio_ids']=sorted({link.split('/')[-1] for link in b.js(
            """[...document.links].map(a=>a.pathname).slice(0,500)""")
            if re.fullmatch(re.escape(path)+r'/details/x[a-z0-9]+',link)})
    if p=='csdn' and path=='/mp_others/manage/video':
        out['videos']=b.js("""[...document.querySelectorAll('.VideolistItem')].map(r=>{
         const s=r.innerText.split('\\n').map(v=>v.trim()).filter(Boolean);
         const state=s.find(v=>['审核','审核中','公开','未通过','已发布'].includes(v))||'check';
         return {title:r.querySelector('.item-h3')?.innerText,state,
                 date:s.find(v=>/^\\d{4}-/.test(v))||null};
         }).slice(0,50)""")
    return out


def check_plan(p, spec):
    if p not in VIDEO or spec.get('platform') != p or spec.get('allow_prepare') is not True:
        raise UIError('Only explicitly selected video preparation is supported')
    for key in ('account','caption','video','sha256','identity_page','source_receipt'):
        if not isinstance(spec.get(key),str) or not spec[key].strip():
            raise UIError('Missing '+key)
    if route(p,spec['identity_page']) != ROUTES[p][1][-1 if p=='tiktok' else 1]:
        raise UIError('Creator identity page required')
    if p=='zhihu' and (not spec.get('title') or len(spec['title'])>50):
        raise UIError('Missing or long title')
    file = Path(spec['video']).resolve(strict=True)
    if file.suffix.lower() != '.mp4':
        raise UIError('Use a checked MP4')
    with file.open('rb') as f:
        digest=hashlib.sha256()
        for block in iter(lambda:f.read(1024*1024),b''):
            digest.update(block)
    if digest.hexdigest() != spec['sha256']:
        raise UIError('Video hash mismatch')
    return file


def claim(folder,p,spec):
    require_active(p)
    folder.mkdir(parents=True,exist_ok=True)
    lock = folder/(p+'-'+spec['sha256']+'.json')
    with lock.open('x',encoding='utf8') as f:
        json.dump({'platform':p,'sha256':spec['sha256'],'state':'upload-attempt'},f)
    return lock


def prepare(b, tab, p, spec, folder, identity_tab, identity_browser=None):
    require_active(p)
    file=check_plan(p,spec)
    identity=identity_browser or b
    if identity_tab==tab or current(identity,identity_tab,p)!=urlsplit(spec['identity_page']).path:
        raise UIError('Verify account on a distinct creator tab')
    if [s.strip() for s in identity.js('document.body.innerText.slice(0,1000)').splitlines()].count(spec['account']) != 1:
        raise UIError('Account mismatch')
    if current(b,tab,p)!=ROUTES[p][1][0]:
        raise UIError('Open the empty upload page')
    empty,selector,ready=VIDEO[p]
    b.focus()
    try:
        def checked_text():
            if route(p,b.js('location.href')) != ROUTES[p][1][0]:
                raise UIError('Editor changed')
            return b.js('document.body.innerText') or ''
        if empty not in checked_text() or ready in checked_text():
            raise UIError('Inspect existing draft first')
        from schedule_checks import route_hold
        if route_hold(p,checked_text(),want_4k=spec.get('allow_1080') is not True):
            raise UIError('Resolution or account restriction')
        b.assert_owned()
        lock=claim(folder,p,spec)
        b.upload(selector,file)
        b.wait(lambda:ready in checked_text(),timeout=150,interval=1)
        if file.stem[:16] not in checked_text():
            raise UIError('Check uploaded filename')
        editor='div.public-DraftEditor-content[contenteditable=true]'
        if b.js("document.querySelectorAll('.public-DraftEditor-content[contenteditable=true]').length")!=1:
            raise UIError('Ambiguous caption editor')
        if p=='zhihu':
            b.send('fill',dict(selector='textarea[placeholder="标题"]',value=spec['title']))
        config=json.dumps({'selector':editor,'stem':file.stem})
        selection=r"""(()=>{const c=CONFIG,all=document.querySelectorAll(c.selector);
        if(all.length!==1||!all[0].getClientRects().length)throw Error('Caption editor missing');
        const e=all[0];e.focus();
        if(document.activeElement!==e)throw Error('Draft focus lost');
        if(!e.innerText.trim())return false;
        if(e.innerText.trim()!==c.stem)throw Error('Inspect current caption');
        document.execCommand('selectAll');
        const s=getSelection();if(!e.contains(s.anchorNode)||!e.contains(s.focusNode)||s.toString()!==e.innerText)throw Error('Selection escaped');
        return true})()"""
        if b.js(selection.replace('CONFIG',config)):
            b.cdp('Input.dispatchKeyEvent',type='rawKeyDown',key='Backspace',code='Backspace',windowsVirtualKeyCode=8)
            b.cdp('Input.dispatchKeyEvent',type='keyUp',key='Backspace',code='Backspace',windowsVirtualKeyCode=8)
        b.wait(lambda:b.js("document.activeElement.matches('.public-DraftEditor-content')&&!document.activeElement.innerText.trim()"),timeout=6)
        b.insert(spec['caption'])
        b.wait(lambda:b.js("document.querySelector('.public-DraftEditor-content').innerText").strip()==spec['caption'].strip(),timeout=6)
        if p=='tiktok':
            b.wait(lambda:b.js("document.querySelector('.caption')?.innerText")==spec['caption'],timeout=12)
            native=b.js("""[...document.querySelectorAll('.public-DraftEditor-content [data-text=true]')].map(e=>e.innerText).join('')""")
            if native!=spec['caption']:
                raise UIError('Native caption differs; do not append')
        if p=='zhihu' and b.js("document.querySelector('textarea[placeholder=标题]').value")!=spec['title']:
            raise UIError('Title mismatch')
        checked_text()
        return {'state':'prepared-not-submitted','ledger':lock.name,'pending':['cover','AI','marketing','visibility','authorization','receipt']}
    finally:
        b.focus(False)


def main():
    a=argparse.ArgumentParser()
    a.add_argument('platform',choices=ROUTES)
    a.add_argument('--tab',type=int,required=True)
    a.add_argument('--session',required=True)
    a.add_argument('--prepare',type=Path)
    a.add_argument('--identity-tab',type=int)
    a.add_argument('--ledger',type=Path)
    opt=a.parse_args()
    b=Browser(opt.session)
    work=b.send('list_tabs').get('workId')
    b.pin_owned(opt.tab,work)
    if opt.prepare:
        if not opt.identity_tab or not opt.ledger:
            a.error('Need --identity-tab and a persistent --ledger')
        identity=Browser(opt.session).pin_owned(opt.identity_tab,work)
        result=prepare(b,opt.tab,opt.platform,json.loads(opt.prepare.read_text(encoding='utf-8-sig')),opt.ledger,opt.identity_tab,identity)
    else:
        result=inspect(b,opt.tab,opt.platform)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    try:
        main()
    except (UIError,OSError,ValueError) as exc:
        sys.exit('Hold and inspect. No automatic retry. '+str(exc))
