"""Read only a single YouTube Studio dialog. Simplified Chinese desktop layout."""
from datetime import datetime, timedelta
import re
from batch_pipeline import require
from gates import normalized

ID = re.compile(r'[A-Za-z0-9_-]{11}')


def clock(when):
    value = datetime.fromisoformat(when)
    require(value.utcoffset() == timedelta(hours=8) and not (value.second or value.microsecond),
            'Need China Standard Time to the minute')
    return f'{value.year}年{value.month}月{value.day}日', value.strftime('%H:%M')


def dialog(tree, title=''):
    """Discard other page sections; never join separate popups into evidence."""
    lines = tree.splitlines()
    starts = [(i,len(line)-len(line.lstrip())) for i,line in enumerate(lines)
              if re.match(r'^\s*- dialog(?:$| |")',line)]
    wanted = '- dialog' + (f' "{title}"' if title else '')
    options = [(i,n) for i,n in starts if lines[i].strip().split(' [',1)[0] == wanted]
    if not options:
        return ''
    require(len(options) == 1, 'Multiple matching dialogs')
    i,indent = options[0]
    end = len(lines)
    for pos in range(i+1,len(lines)):
        line = lines[pos]
        if not line.strip():
            continue
        if len(line)-len(line.lstrip()) <= indent:
            end = pos
            break
        require(not line.lstrip().startswith('- dialog'), 'Another dialog is open')
    return '\n'.join(line[indent:] for line in lines[i:end])


def assert_link(tree, uid):
    require(ID.fullmatch(uid or ''), 'No exact video ID')
    links = re.findall(r'^\s*- link "(https://youtu\.be/[^"]+)"',tree,re.M)
    require(links == ['https://youtu.be/'+uid], 'Expected one exact link for the current video')


def metadata(record, item, uid, category, language):
    require(ID.fullmatch(uid or '') and record['native_url'] == 'https://youtu.be/'+uid,
            'Wrong Studio video ID')
    require(record['title'] == item['title'] and normalized(record['desc']) == normalized(item['description'])
            and record['ai'] == ('true' if item['ai_disclosure'] else 'false')
            and record['kids'] == 'true', 'Read back metadata and disclosure')
    choices = record['dropdowns']
    require(all(value and choices.count(value)==1 for value in (item['series'],category,'视频语言\n'+language)),
            'Playlist, category or language mismatch')
    return True


def checks(view, uid, title):
    """Return (uploaded, result). Process completion alone does not mean rights clearance."""
    require(view.get('native_id') == uid and ID.fullmatch(uid or ''), 'Processing another video')
    body, tree = view['text'], dialog(view['tree'])
    require(body.splitlines()[:1] == [title] and tree, 'Inspect one current upload')
    status = body[len(title):]
    if any(flag in status for flag in ('上传失败','处理失败','无法处理','视频已被屏蔽','已遭屏蔽','已被移除')):
        raise ValueError('Inspect upload failure or restriction')
    uploaded = bool(re.search(r'^\s*- image "上传完毕"\s*$',tree,re.M))
    if any(s in status for s in ('正在上传','取消上传','正在重试','等待上传')):
        require(not uploaded,'Inconsistent upload signals')
        return False, 'waiting'
    if not uploaded or any(s in status for s in ('正在检查','正在处理','检查中','处理中','正在保存')):
        return uploaded, 'waiting'
    if '已保存为私享视频' not in status or '版权' not in status or '检查完毕' not in status:
        return True, 'waiting'
    section = status[status.index('版权'):]
    if ('已声明版权' in section and '目前视频不受影响' in section and
            '查看详情' in section and '未发现任何问题' not in section):
        return True, 'review_claim'
    if '未发现任何问题' in section and '已声明版权' not in section and '受限' not in section:
        return True, 'clear'
    raise ValueError('Unresolved or restricted copyright result')


def unrestricted_claim(tree, title):
    part = dialog(tree, '版权主张概览')
    require(part and '- text: 视频： '+title in [x.strip() for x in part.splitlines()] and
            all(label in part for label in ('region "不会影响视频的覆盖面"',
                'region "对频道没有影响"', '这并非版权警示','button "返回上传流程"')),
            'Review rights for this exact video')
    return part


def schedule(tree, uid, title, when, rights):
    date, hm = clock(when)
    part = dialog(tree)
    assert_link(part,uid)
    lines = [x.strip() for x in part.splitlines()]
    require('- text: '+title in lines and '已保存为私享视频' in part and '正在保存' not in part and
            '安排设为公开视频的时间' in part and 'tab "公开范围"' in part and
            re.search(r'- tab "公开范围" \[[^\]]*\bselected\]',part),
            'Need the actual schedule tab and saved video')
    require(set(re.findall(r'- button "(\d{4}年\d{1,2}月\d{1,2}日)"',part)) == {date} and
            re.findall(r'- textbox(?: \[[^\]]+\])?: (\d\d:\d\d)\s*$',part,re.M) == [hm] and
            re.findall(r'格林尼治标准时间 ([+-]\d{4})',part) == ['+0800'],
            'Studio date, time or timezone mismatch')
    require(re.findall(r'- checkbox "设为首映" \[[^\]]*checked=(\w+)\]',part)==['false']
            and re.findall(r'- button "预定" \[([^\]]+)\]',part) and
            part.count('- button "预定"')==1 and not re.search(r'button "预定"[^\n]*disabled',part),
            'Premiere or schedule button needs review')
    require('- image "上传完毕"' in lines and '- image "处理完成"' in lines,
            'No completed upload and processing')
    icons = [x for x in lines if x.startswith('- image "检查完毕')]
    require(len(icons)==1 and ((rights=='review_claim' and '已声明版权' in icons[0]) or
            (rights=='clear' and '未发现任何问题' in icons[0])),
            'Final copyright status differs')
    return part


def receipt(tree, uid, title, when):
    part = dialog(tree,'已安排好视频发布时间')
    if not part:
        return None
    date, hm = clock(when)
    lines = [x.strip() for x in part.splitlines()]
    assert_link(part,uid)
    require('- text: '+title in lines and '- text: 公开' in lines and '- text: 视频将于' in lines and
            re.findall(r'- text: (\d{4}年\d{1,2}月\d{1,2}日 \d\d:\d\d)\s*$',part,re.M) == [date+' '+hm],
            'Schedule confirmation differs')
    return part
