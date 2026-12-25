"""Show or resume an authorized diary batch. Status never opens a browser."""
import argparse
from local_queue_policy import paused
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from contextlib import contextmanager

PLATFORMS = ('douyin','bilibili','xiaohongshu','kuaishou','wechat_channels','youtube','weibo','x')
ACCEPTED = {'scheduled_verified','scheduled_verified_4k','scheduled_verified_1080',
            'scheduled_accepted_review_pending','immediate_public_verified'}

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def check(run, row):
    day, key = row['day'], row['key']
    if type(day) is not int or day < 1 or key not in PLATFORMS:
        raise ValueError('Unexpected day or platform')
    directory = run / f'day{day}'
    manifest = read(directory / 'manifest.json')
    config = manifest['platforms'][key]
    if (manifest['video_sha256'] != row['videoSha256'] or manifest['video'] != row['video']
            or config['title'] != row['title'] or config['description'] != row['description']):
        return 'hold_manifest_mismatch'
    target = row['plannedDate']+'T'+row['suggestedTime']+':00+08:00'
    if key!='weibo' and config.get('scheduled_at')!=target:
        return 'hold_schedule_mismatch'
    filename = f'{key}-4k-schedule.json'
    if key == 'weibo':
        legacy = directory / filename
        if legacy.exists() and read(legacy).get('submission_attempted'):
            return 'hold_previous_schedule'
        if row.get('publication_mode') != 'immediate' or row.get('status') != 'authorized_for_immediate':
            return 'hold_weibo_authorization'
        filename = 'weibo-4k-immediate.json'
    elif row.get('status') != 'authorized_for_schedule_only':
        return 'hold_schedule_authorization'
    elif key == 'x':
        permission = run / 'X-1080p-授权.json'
        if not permission.exists() or read(permission).get('authorized') is not True or read(permission).get('scope') != 'X only':
            return 'hold_x_quality_authorization'
        filename = 'x-1080p-schedule.json'
    receipt = directory / filename
    if not receipt.exists():
        if any(directory.glob(key+'-attempt*.json')) or (key=='x' and (directory/'x-plan.json').exists()):
            return 'hold_prior_attempt'
        return 'local_pause' if paused(key) else 'ready'
    state = read(receipt)
    if key == 'x':
        plan = read(directory / 'x-plan.json')
        digest = hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if digest != state.get('plan_sha256') or plan.get('text') != row['description']:
            return 'hold_plan_mismatch'
    elif state.get('video_sha256') != row['videoSha256']:
        return 'hold_receipt_mismatch'
    if key=='x' and plan.get('schedule_iso')!=target:
        return 'hold_plan_mismatch'
    if key not in ('weibo','x') and state.get('schedule') and state['schedule']!=target:
        return 'hold_schedule_mismatch'
    status = state.get('status')
    if status in ACCEPTED and (state.get('submission_attempted') or (key=='weibo' and state.get('native_id'))):
        return status
    return 'hold_' + (status or 'prior_attempt')

@contextmanager
def batch_lock(run):
    # OS releases this lock when the process exits, including after interruption.
    import os
    with (run/'.series-batch.lock').open('a+b') as stream:
        if stream.tell()==0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['status','run'])
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--run',required=True,type=Path)
    ap.add_argument('--platform',choices=PLATFORMS)
    args=ap.parse_args()
    project=args.project.resolve()
    run=(project/args.run).resolve()
    source=read(run/'发布清单-已授权.json')
    rows=[r for r in source['rows'] if not args.platform or r['key']==args.platform]
    if not rows or len({(r['day'],r['key']) for r in rows})!=len(rows):
        raise ValueError('Empty or duplicate batch selection')
    rows.sort(key=lambda r:(PLATFORMS.index(r['key']),r['day']))
    if args.action=='run':
        if source.get('authorizedToPublish') is not True:
            raise ValueError('Batch authorization missing')
        with batch_lock(run):
            for r in rows:
                if check(run,r)!='ready':
                    continue
                result=subprocess.run([sys.executable,'-X','utf8',str(project/'scripts/diary_publish.py'),
                    'dispatch','--run',str(run),'--day',str(r['day']),'--platform',r['key'],
                    '--session',f"diary-{r['day']}-{r['key']}"],cwd=project)
                if result.returncode:
                    print(f"{r['day']} {r['key']} exit={result.returncode}",file=sys.stderr)
            subprocess.run([sys.executable,'-X','utf8',str(project/'scripts/archive_diary_batch.py'),str(run)],cwd=project,check=True)
    results=[(r['day'],r['key'],check(run,r)) for r in rows]
    pending=[v for v in results if v[2] not in ACCEPTED]
    print(json.dumps({'total':len(rows),'counts':dict(Counter(v[2] for v in results)),'pending':pending},ensure_ascii=False))
    return int(args.action=='run' and bool(pending))

if __name__=='__main__':
    sys.exit(main())

