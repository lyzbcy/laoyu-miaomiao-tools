"""Build a video-only series plan from the two approved lists. CLI is offline."""
import argparse
from local_queue_policy import paused
from collections import Counter
from dataclasses import replace
from pathlib import Path
import json
import time
from batch_pipeline import Assets, bind, budget, group, require, run, stamp
from series_batch import PLATFORMS, ACCEPTED, check, read, batch_lock


def prior(folder, row, j):
    """Import legacy evidence as a stop signal. Never promote it to a fresh native readback."""
    k = j.site
    if k in PLATFORMS:
        status = check(folder.parent,row)
        if status not in ('ready','local_pause'):
            return 'recorded' if status in ACCEPTED else status
    if (folder/(k+'-4k-schedule.json')).exists():
        data = read(folder/(k+'-4k-schedule.json'))
        if (data.get('video_sha256') == j.sha and data.get('status') in ACCEPTED and
                data.get('schedule') == j.when and data.get('submission_attempted') is True):
            return 'recorded'
        return 'readback_only'
    for pattern in ('-selection.lock','-state.json','-attempt*','-*-immediate.json','-*-schedule.json','-plan.json'):
        if any(folder.glob(k+pattern)):
            return 'readback_only'
    if (folder.parent/'扩展上传记录'/(k+'-'+j.sha+'.json')).exists():
        return 'readback_only'
    events = folder/'本轮操作.jsonl'
    if events.exists():
        require(events.is_file() and not events.is_symlink(),'Unexpected operation log')
        for line in events.read_text(encoding='utf-8-sig').splitlines():
            if line.strip() and json.loads(line)['site'] == k:
                return 'readback_only'
    return 'candidate'


def inspect(folder, *, mbps=None, reserve=120, baseline=None):
    """No network calls. A candidate still needs a full native duplicate and source check."""
    folder = Path(folder).resolve()
    bank = Assets()
    stages, rows = {}, []
    baseline = set(baseline or ())
    blocks = folder/'发布限制.json'
    paths = (folder/'发布清单-已授权.json', folder/'扩展视频-已授权.json', blocks, folder/'X-1080p-授权.json')
    require(not any(p.is_symlink() for p in paths), 'Use local control files')
    controls = tuple((p, stamp(p) if p.exists() else None) for p in paths)
    if blocks.exists():
        hold = read(blocks)
        require(hold['scope']=='hold_only','Only negative constraints allowed')
        baseline.update((item['day'],item['platform']) for item in hold['rows'] if item['reason'].strip())
    sources = [folder/'发布清单-已授权.json']
    extra = folder/'扩展视频-已授权.json'
    if extra.exists():
        sources.append(extra)
    for file in sources:
        value = read(file)
        require(value.get('authorizedToPublish') is True and value.get('scope') == 'video_only',
                'Explicit video-only scope required')
        rows.extend(value['rows'])
    seen = set()
    jobs = []
    for row in sorted(rows,key=lambda r:(r['day'],r['key'])):
        k, day = row['key'], row['day']
        require(type(day) is int and day>0 and (day,k) not in seen,'Duplicate or invalid episode')
        seen.add((day,k))
        home = folder/f'day{day}'
        src = home/'manifest.json'
        m = read(src)
        cfg = m['platforms'][k]
        require(row['title']==cfg['title'] and row['description']==cfg['description'] and
                row['videoSha256']==m['video_sha256'] and row['video']==m['video'] and
                row['resolution']==m['resolution'] and row['timezone']=='Asia/Shanghai',
                'Series manifest mismatch')
        mode = cfg['publication_mode']
        target = row['plannedDate']+'T'+row['suggestedTime']+':00+08:00'
        require((mode=='schedule' and cfg['scheduled_at']==target and
                 row['status']=='authorized_for_schedule_only') or
                (k=='weibo' and mode=='immediate' and row.get('publication_mode')==mode and
                 row['status']=='authorized_for_immediate'), 'Bad mode or slot')
        derivative = None
        if k=='x' and cfg.get('derivative_sha256'):
            grant=read(folder/'X-1080p-授权.json')
            require(grant.get('authorized') is True and grant.get('scope')=='X only' and day in grant['days']
                    and row['xOnlySha256']==cfg['derivative_sha256'] and row['xOnlyResolution']==[1920,1080],
                    'Missing exact X grant')
            choices = [p for p in home.glob('*.mp4') if bank.check(p)[0]==row['xOnlySha256']]
            require(len(choices)==1,'Need one matching X derivative')
            derivative=choices[0]
        account,=cfg['expected_account_markers']
        j=bind(src,home/'视频授权指纹.json',k,account,str(day),derivative,assets=bank)
        require(j.fingerprint==row['review_fingerprint'], 'Series approval changed')
        j=replace(j,controls=controls if derivative else controls[:-1])
        jobs.append(j)
        phase=prior(home,row,j)
        if baseline and (day,k) in baseline:
            require(phase=='candidate','Conflicting evidence')
            phase='blocked'
        if phase=='candidate' and paused(k):
            phase='local_pause'
        stages[j.key]=phase
    require(baseline.issubset(seen),'Blocked item is not part of this batch')
    require(all((stamp(p) if p.exists() else None)==mark for p,mark in controls),
            'Series scope changed during preflight')
    lanes=group(jobs)
    candidates=[j for j in jobs if stages[j.key]=='candidate']
    summary=dict(total=len(jobs), counts=dict(Counter(stages.values())), hashes=len(bank.cache),
                 sites={s:dict(Counter(stages[j.key] for j in lane)) for s,lane in lanes.items()},
                 planning={s:dict(items=len(lane), mean_cycle_limit_s=round(600/len(lane),2),
                                  **budget([j.size for j in lane],reserve=reserve)) for s,lane in lanes.items()},
                 all_uploads=budget([j.size for j in jobs],mbps=mbps,reserve=reserve),
                 remaining_upper=budget([j.size for j in candidates],mbps=mbps,reserve=reserve))
    return summary,jobs,stages


def dispatch(folder, *, drivers, state_dir, mbps=None, max_uploads=3, execute=False):
    """Native drivers are passed by the project, never imported from writable JSON."""
    start=time.monotonic()
    folder=Path(folder).resolve()
    with batch_lock(folder):
        preflight,jobs,states=inspect(folder,mbps=mbps)
        issues={j.site for j in jobs if states[j.key] not in ('candidate','recorded')}
        active=[j for j in jobs if j.site not in issues and states[j.key]=='candidate' and j.site in drivers]
        if execute is not True or not active:
            return dict(status='offline_only' if not execute else 'no_active_routes',preflight=preflight)
        picked={j.site:drivers[j.site] for j in active}
        report=run(active,drivers=picked,root=state_dir,started=start,mbps=mbps,
                   execute=True,max_uploads=max_uploads,scope=jobs)
        missing={j.site for j in jobs if states[j.key]=='candidate' and j.site not in picked}
        return dict(status='needs_review' if missing or issues or len(active)<len(jobs) else report['status'],
                    unresolved=sorted(missing|issues),preflight=preflight,active=report)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('--mbps',type=float)
    ap.add_argument('--reserve',type=int,default=120)
    args=ap.parse_args()
    start=time.monotonic()
    result=inspect(args.folder,mbps=args.mbps,reserve=args.reserve)[0]
    print(json.dumps(dict(result,offline_s=round(time.monotonic()-start,3),status='offline_only'),
                     ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
