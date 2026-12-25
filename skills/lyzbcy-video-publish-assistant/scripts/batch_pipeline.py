"""Video-only, receipt-first batch coordinator. No implicit authorization or browser startup.

Call run() with explicit, site-specific drivers. Never accept shell commands or
import paths from a plan. A driver is trusted code, not a user-supplied URL.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from threading import Lock
import time

from local_queue_policy import paused, require_active
from gates import authorize, review_fingerprint

SITES = frozenset('bilibili douyin kuaishou wechat_channels xiaohongshu youtube weibo x '
                  'zhihu tiktok dailymotion bluesky netease csdn'.split())
# Long processing starts first. Actual upload slots and server quotas are separate.
PRIORITY = ('youtube', 'tiktok', 'wechat_channels', 'bilibili', 'douyin', 'kuaishou')
DONE = ('scheduled', 'public')
SHA = re.compile('[0-9a-f]{64}')


def require(value, why):
    if not value:
        raise ValueError(why)


def load(path):
    return Path(path).read_text(encoding='utf-8-sig')


def stamp(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


class Assets:
    """RAM only. Reuse a digest for identical, unchanged bytes within one preflight."""
    def __init__(self):
        self.cache = {}

    def check(self, path, expected=None):
        path = Path(path).resolve(strict=True)
        mark = stamp(path)
        require(path.is_file() and mark[2] > 0, 'Missing/empty asset')
        if (path, mark) not in self.cache:
            h = hashlib.sha256()
            with path.open('rb') as f:
                for block in iter(lambda: f.read(1024*1024), b''):
                    h.update(block)
            require(stamp(path) == mark, 'File changed while hashing')
            self.cache[path, mark] = h.hexdigest()
        result = self.cache[path, mark]
        require(expected is None or expected == result, 'Asset digest mismatch')
        return result, (path, mark)


def instant(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(t.tzinfo is not None, 'Explicit timezone required')
    return t.astimezone(timezone.utc)


@dataclass(frozen=True)
class Job:
    site: str
    account: str
    episode: str
    fingerprint: str
    original: str
    media: Path
    sha: str
    size: int
    mode: str
    when: str | None
    manifest: Path
    authorization: Path
    stamps: tuple
    controls: tuple = field(default=(), compare=False, repr=False)

    @property
    def key(self):
        return self.site, self.account, self.original

    def unchanged(self, live=False):
        require(all(stamp(p) == signature for p, signature in self.stamps), 'Bound file changed')
        if live:
            for path, mark in self.controls:
                require(not path.is_symlink() and (stamp(path) if path.exists() else None)==mark,
                        'Series approval or hold list changed; inspect again')
        if live and self.when:
            require(instant(self.when) > datetime.now(timezone.utc), 'Slot expired; do not send now')

    def fresh(self):
        """Re-read the authorization, manifest and asset hashes for the final gate."""
        self.unchanged(live=True)
        require(bind(self.manifest, self.authorization, self.site, self.account, self.episode,
                     self.media if self.media != self.stamps[2][0] else None) == self,
                'Refresh review before sending')


def bind(manifest, authorization, site, account, episode, derivative=None, *, assets=None):
    """Create a job only from a locked manifest and its separately approved fingerprint."""
    bank = assets or Assets()
    require(site in SITES and isinstance(account, str) and account.strip() == account and account,
            'Missing account or unsupported site')
    require(isinstance(episode, str) and episode.strip(), 'Stable episode ID required')
    src, auth = Path(manifest).resolve(), Path(authorization).resolve()
    marks = [bank.check(p)[1] for p in (src, auth)]
    m, approval = (json.loads(load(p)) for p in (src, auth))
    item = m['platforms'][site]
    require(approval.get('kind', 'video') == 'video' and item.get('visibility') == 'public',
            'Only approved public video jobs')
    require(item.get('expected_account_markers') == [account], 'Bind one exact account')
    require(isinstance(item.get('title'), str) and item['title'].strip() and
            isinstance(item.get('description'), str) and isinstance(item.get('ai_disclosure'), bool),
            'Missing copy or AI decision')
    require(SHA.fullmatch(m['video_sha256']), 'No pinned master hash')
    original, master = bank.check(src.parent / m['video'], m['video_sha256'])
    marks.append(master)
    covers = {}
    for ratio, filename in sorted(m['covers'].items()):
        covers[ratio], mark = bank.check(src.parent / filename)
        marks.append(mark)
    require(covers, 'Missing reviewed cover')
    if m.get('content_review'):
        review = m['content_review']
        marks.append(bank.check(src.parent / review['path'], review['sha256'])[1])
    fp = review_fingerprint(m, site, covers)
    authorize(approval, site, fp)
    grant = approval['platforms'][site]
    mode, when = item['publication_mode'], item.get('scheduled_at')
    require(grant.get('mode') == mode and grant.get('scheduled_at') == when, 'Scope mismatch')
    require((mode == 'schedule' and when and instant(when)) or
            (mode == 'immediate' and when is None), 'Explicit mode/time required')
    media, digest = master, original
    if derivative is not None:
        require(site == 'x' and item.get('quality') == '1920x1080' and
                SHA.fullmatch(item.get('derivative_sha256', '')), 'Unapproved derivative')
        digest, media = bank.check(src.parent / derivative, item['derivative_sha256'])
        marks.append(media)
    else:
        require(not item.get('derivative_sha256'), 'Approved derivative missing')
    job = Job(site, account, episode, fp, original, media[0], digest, media[1][2], mode, when,
              src, auth, tuple(marks))
    job.unchanged()
    return job


def budget(sizes, *, mbps=None, target=600, reserve=0):
    """A physical lower bound, never a promise or an observed transfer time."""
    require(0 <= reserve < target and math.isfinite(target), 'Invalid budget')
    sizes = list(sizes)
    require(all(type(n) is int and n > 0 for n in sizes), 'Expected positive byte counts')
    bits = sum(sizes) * 8 / 1e6
    report = dict(videos=len(sizes), bytes=sum(sizes), target_s=target, reserve_s=reserve,
                  min_payload_mbps=math.ceil(bits / (target-reserve) * 100)/100)
    if mbps is not None:
        require(math.isfinite(mbps) and mbps > 0, 'Need measured positive Mbps')
        report.update(network_floor_s=round(bits/mbps, 2), fits_bytes_only=bits/mbps <= target-reserve)
    return report


def group(jobs):
    queues = defaultdict(deque)
    seen, slots, media, episodes = set(), set(), set(), set()
    for j in jobs:
        j.unchanged()
        slot = j.site, j.account, instant(j.when) if j.when else None
        unit = j.site, j.account, j.episode
        require(j.key not in seen and (j.site, j.account, j.sha) not in media and unit not in episodes,
                'Duplicate master, derivative or episode')
        require(not j.when or slot not in slots, 'Schedule collision')
        seen.add(j.key)
        slots.add(slot)
        media.add((j.site, j.account, j.sha))
        episodes.add(unit)
        queues[j.site].append(j)
    require(queues, 'Empty batch')
    for lane in queues.values():
        require(len({j.account for j in lane}) == 1, 'Separate account batches')
        times = [instant(j.when) for j in lane if j.when]
        require(times == sorted(times), 'Order each scheduled lane chronologically')
    return queues

def checked_id(j, value):
    """Only store a plain native identifier. A title, URL or signed query is not an ID."""
    if value is not None:
        require(isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,192}',value),
                'Expected plain native ID')
        if j.site == 'youtube':
            require(re.fullmatch(r'[A-Za-z0-9_-]{11}',value), 'Expected YouTube video ID')
    return value


def validate_proof(j, evidence, *, final=False, native_id=None):
    """Evidence must refer to one native object. An aggregate page string cannot pass."""
    require(isinstance(evidence, dict) and evidence.get('account') == j.account and
            evidence.get('site') == j.site and evidence.get('fingerprint') == j.fingerprint and
            evidence.get('media_sha256') == j.sha and evidence.get('one_match') is True,
            'Unbound native object')
    observed = checked_id(j, evidence.get('native_id'))
    if native_id is not None:
        require(observed == native_id, 'Native object changed')
    if final and j.site == 'youtube':
        require(observed is not None, 'YouTube video ID missing')
    if final:
        require('when' in evidence and evidence['when'] == j.when and
                evidence.get('mode') == j.mode and evidence.get('visibility') == 'public',
                'Final timing or visibility mismatch')


def terminal(j, evidence, native_id=None):
    validate_proof(j, evidence, final=True, native_id=native_id)
    expected = 'scheduled' if j.mode == 'schedule' else 'public'
    require(evidence.get('status') == expected and evidence.get('native_readback') is True,
            'No exact native receipt')
    return expected


class Ledger:
    """Persistent process exclusion + FULL-sync intent records. Keep on a local disk."""
    def __init__(self, root):
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        # A separate lease database lets SQLite release the lease after a crash.
        self.lease = sqlite3.connect(root/'dispatch.lock.db', timeout=0)
        try:
            self.lease.execute('BEGIN IMMEDIATE')
            self.db = sqlite3.connect(root/'attempts.db', check_same_thread=False)
            self.lock = Lock()
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('''CREATE TABLE IF NOT EXISTS jobs (
                site TEXT, account TEXT, original TEXT, media TEXT, episode TEXT, fp TEXT,
                stage TEXT, native TEXT, started REAL, updated REAL,
                PRIMARY KEY(site,account,original), UNIQUE(site,account,media),
                UNIQUE(site,account,episode))''')
            self.db.commit()
        except BaseException:
            self.lease.close()
            raise

    def clock(self, jobs, started, *, complete=False):
        """A frozen finish belongs to the first verified run of this exact set."""
        identity = sorted((*j.key, j.episode, j.fingerprint) for j in jobs)
        digest = hashlib.sha256(json.dumps(identity, separators=(',',':')).encode()).hexdigest()
        now = time.time()
        initial = now - (time.monotonic() - started)
        with self.lock, self.db:
            self.db.execute('''CREATE TABLE IF NOT EXISTS batch_clock (
                id TEXT PRIMARY KEY, first REAL NOT NULL, done REAL)''')
            self.db.execute('INSERT OR IGNORE INTO batch_clock VALUES (?,?,NULL)', (digest,initial))
            if complete:
                self.db.execute('UPDATE batch_clock SET done=COALESCE(done,?) WHERE id=?', (now,digest))
            first,done = self.db.execute('SELECT first,done FROM batch_clock WHERE id=?',(digest,)).fetchone()
        elapsed = (done or now) - first
        return dict(started_at=datetime.fromtimestamp(first, timezone.utc).isoformat(),
                    first_verified_at=datetime.fromtimestamp(done, timezone.utc).isoformat() if done else None,
                    wall_s=round(elapsed,3) if elapsed>=0 else None)

    def close(self):
        self.db.close()
        self.lease.close()

    def prior(self, j):
        with self.lock:
            r = self.db.execute('''SELECT original,media,episode,fp,stage,native FROM jobs
                WHERE site=? AND account=? AND (original=? OR media=? OR episode=?)''',
                (*j.key,j.sha,j.episode)).fetchall()
        if not r:
            return None
        require(len(r)==1 and r[0][:4] == (j.original,j.sha,j.episode,j.fingerprint),
                'Earlier attempt has different content')
        return r[0][4:]

    def mark(self, j, state, previous=None, native=None):
        now = time.time()
        with self.lock, self.db:
            if native is not None:
                checked_id(j,native)
                other = self.db.execute('''SELECT 1 FROM jobs WHERE site=? AND account=?
                    AND native=? AND original<>?''', (j.site,j.account,native,j.original)).fetchone()
                require(other is None, 'Native ID already belongs to a different episode')
            if previous is None:
                self.db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?)',
                                (*j.key,j.sha,j.episode,j.fingerprint,state,native,now,now))
            else:
                cursor = self.db.execute('''UPDATE jobs SET stage=?,updated=?,native=COALESCE(?,native)
                    WHERE site=? AND account=? AND original=? AND fp=? AND stage=?
                    AND (native IS NULL OR native=?)''',
                    (state,now,native,*j.key,j.fingerprint,previous,native))
                require(cursor.rowcount==1,'Wrong ledger phase')


@dataclass
class Step:
    job: Job
    phase: str = 'probe'
    previous: str | None = None
    native: str | None = None
    due: float = 0
    delay: float = .45
    started: float = 0
    sent: float | None = None
    selected: float | None = None
    transfer_seen: float | None = None
    ready_at: float | None = None
    final_started: float | None = None
    error: str | None = None
    parked: bool = False
    edit_started: float | None = None
    edit_done: float | None = None

    def later(self, ceiling=4):
        self.due = time.monotonic() + self.delay
        self.delay = min(ceiling, self.delay*1.6)

    def move(self, phase):
        self.phase, self.delay, self.due = phase, .45, 0


class Coordinator:
    def __init__(self, root, drivers, max_uploads, timeout):
        self.drivers = drivers
        self.mutex = Lock()
        self.timeout = timeout
        self.limit = max_uploads
        self.inflight = set()
        self.log = Ledger(root)

    def observe(self, step, evidence, *, final=False):
        """Persist the first verified ID even when the upload is still processing."""
        j = step.job
        validate_proof(j, evidence, native_id=step.native, final=final)
        native = evidence.get('native_id')
        if step.native is None and native is not None:
            self.log.mark(j, step.previous, step.previous, native)
            step.native = native

    def capture(self, step, evidence):
        # Existing upload/prepare callbacks return None. A new driver can return a bound ID.
        if evidence is not None:
            require(isinstance(evidence,dict) and evidence.get('status') == 'bound'
                    and evidence.get('native_id') is not None, 'Invalid early binding')
            self.observe(step,evidence)

    def check_time(self, step):
        require(time.monotonic()-step.started < self.timeout, 'Step timed out during check')

    def advance(self, step):
        j = step.job
        driver = self.drivers[j.site]
        now = time.monotonic()
        step.started = step.started or now
        if now-step.started >= self.timeout:
            step.error = 'timeout:' + step.phase
            return 'inspect'
        j.unchanged()
        if step.phase == 'probe':
            prior = self.log.prior(j)
            if prior:
                step.previous, step.native = prior
                checked_id(j,step.native)
                step.move('readback')
                return
            if paused(j.site):
                return 'local_pause'
            result = driver.probe(j)
            require(result.get('account') == j.account, 'Account mismatch')
            if result.get('status') == 'existing':
                # Even a malformed or conflicting ID is evidence of a possible prior upload.
                self.log.mark(j,'existing')
                step.previous = 'existing'
                step.native = checked_id(j,result.get('native_id'))
                if step.native is not None:
                    self.log.mark(j,'existing','existing',step.native)
                step.move('readback')
            elif result.get('status')=='clear' and result.get('native_id') is not None:
                self.log.mark(j,'existing')
                return 'readback_only'
            elif result.get('status') == 'clear' and result.get('no_attempt') is True:
                step.move('select')
            else:
                return 'blocked'
        elif step.phase == 'select':
            # The event loop reserves a transfer slot only when ready to select.
            j.unchanged(live=True)
            require(driver.before_upload(j) is True, 'Identity, duplicate, media or page check failed')
            j.unchanged(live=True)
            self.check_time(step)
            require_active(j.site)
            self.log.mark(j, 'upload_attempted')
            step.previous = 'upload_attempted'
            step.selected = time.monotonic()
            self.capture(step, driver.upload(j))
            step.move('prepare')
        elif step.phase == 'prepare':
            # Exactly one preparation call per selected file. Never mutate from poll().
            j.unchanged(live=True)
            require_active(j.site)
            self.capture(step, driver.prepare(j))
            step.move('poll')
        elif step.phase == 'finish_prepare':
            # A single native edit after asynchronous checks. No upload or submission lock.
            j.fresh()
            self.check_time(step)
            step.edit_started = time.monotonic()
            require_active(j.site)
            done = driver.finish_prepare(j, step.native)
            self.observe(step, done)
            require(done.get('status') == 'prepared', 'Post-transfer edit unverified')
            step.edit_done = time.monotonic()
            step.move('poll')
        elif step.phase == 'poll':
            state = driver.poll(j, step.native)
            if state is None:
                step.later()
                return
            self.observe(step, state)
            if step.transfer_seen is not None:
                require(state.get('transferred') is True, 'Transfer status regressed')
            if state.get('transferred') is True and step.transfer_seen is None:
                step.transfer_seen = time.monotonic()
            if state['status']=='processing':
                if state.get('transferred') is True:
                    return 'transferred'
                step.later()
            elif state['status']=='edit_ready':
                require(not step.parked and step.native is not None and step.edit_started is None and
                        state.get('transferred') is True and callable(getattr(driver,'finish_prepare',None)),
                        'Missing or repeated post-transfer edit')
                step.move('finish_prepare')
                return 'transferred'
            elif state['status']=='detached':
                native = state.get('native_id')
                require(j.site=='youtube' and not step.parked and
                        re.fullmatch(r'[A-Za-z0-9_-]{11}', native or '') and
                        all(state.get(k) is True for k in
                            ('transferred','private','saved','safe_to_leave','independent_readback')),
                        'Unsafe to release editor')
                self.log.mark(j, 'private_saved', step.previous, native)
                step.previous, step.native, step.parked = 'private_saved', native, True
                step.later()
                return 'park'
            elif state['status']=='ready':
                require(state.get('transferred') is True, 'Upload incomplete')
                if j.site == 'youtube':
                    require(step.native is not None, 'Need exact video before YouTube submission')
                step.ready_at = time.monotonic()
                step.move('submit')
                return 'transferred'
            else:
                return 'inspect'
        elif step.phase == 'submit':
            # Recheck before taking the short single-submit lock. Never wait for processing here.
            step.final_started = time.monotonic()
            j.fresh()
            with self.mutex:
                j.unchanged(live=True)
                check = driver.final_check(j, step.native)
                self.observe(step, check, final=True)
                require(check.get('status') == 'ready' and
                        all(check.get(k) is True for k in ('quality_ok','copy_ok','cover_ok','ai_ok',
                            'collection_ok','activity_ok','rights_ok','no_submission','authorization_ok')),
                        'Final native gate failed')
                j.unchanged(live=True)
                self.check_time(step)
                require_active(j.site)
                self.log.mark(j, 'submission_attempted', step.previous, step.native)
                step.previous = 'submission_attempted'
                step.sent = time.monotonic()
                driver.submit(j, step.native)
            step.move('readback')
        elif step.phase == 'readback':
            rec = driver.readback(j, step.native)
            if rec is None:
                # Old ambiguous attempts never occupy the batch for an entire upload timeout.
                if step.sent is None:
                    return 'readback_only'
                step.later()
                return
            result = terminal(j, rec, step.native)
            self.log.mark(j, result, step.previous, rec.get('native_id'))
            return result

    def guarded(self, step):
        try:
            return self.advance(step)
        except Exception as e:
            step.error = type(e).__name__ + ':' + step.phase
            return 'inspect'

    def drive(self, queues, workers, window):
        ready = {site:deque(Step(j) for j in items) for site,items in queues.items()}
        parked = defaultdict(deque)
        pool_jobs, busy = {}, set()
        order = sorted(ready, key=lambda s: PRIORITY.index(s) if s in PRIORITY else len(PRIORITY))
        rows = []
        final_future = None

        def finish(step, status):
            j = step.job
            now = time.monotonic()
            elapsed = lambda start,end: round(end-start, 3) if start and end else None
            rows.append(dict(site=j.site,episode=j.episode,status=status,error=step.error,
                             elapsed_s=elapsed(step.started,now),
                             pre_upload_s=elapsed(step.started,step.selected),
                             selected_to_transfer_seen_s=elapsed(step.selected,step.transfer_seen),
                             transfer_seen_to_ready_s=elapsed(step.transfer_seen,step.ready_at),
                             finish_prepare_s=elapsed(step.edit_started,step.edit_done),
                             final_queue_s=elapsed(step.ready_at,step.final_started),
                             final_check_s=elapsed(step.final_started,step.sent),
                             selected_to_submit_s=elapsed(step.selected,step.sent),
                             submit_to_readback_s=elapsed(step.sent,now)))
            self.inflight.discard(j.key)

        with ThreadPoolExecutor(max_workers=workers) as executor:
            while any(ready.values()) or any(parked.values()) or pool_jobs:
                now = time.monotonic()
                for site in list(order):
                    if len(pool_jobs) >= workers:
                        break
                    if site in busy:
                        continue
                    old, lane = parked[site], ready[site]
                    # Parked checks use only their native ID. They must not navigate the active editor.
                    if old and old[0].due <= now:
                        step = old[0]
                    elif lane and len(old) < window and lane[0].due <= now and not (
                            old and lane[0].phase == 'submit'):
                        step = lane[0]
                    else:
                        continue
                    # A queued final check must not occupy a worker needed by another site's upload.
                    if step.phase == 'submit' and final_future is not None:
                        continue
                    if step.phase == 'select':
                        if len(self.inflight) >= self.limit:
                            continue
                        self.inflight.add(step.job.key)
                    busy.add(site)
                    is_final = step.phase == 'submit'
                    future = executor.submit(self.guarded, step)
                    pool_jobs[future] = step
                    if is_final:
                        final_future = future
                    order.remove(site)
                    order.append(site)
                if not pool_jobs:
                    time.sleep(.05)
                    continue
                completed,_ = wait(pool_jobs,timeout=.1,return_when=FIRST_COMPLETED)
                for done in completed:
                    if done is final_future:
                        final_future = None
                    step = pool_jobs.pop(done)
                    site = step.job.site
                    busy.remove(site)
                    result = done.result()
                    if result is None:
                        continue
                    if result == 'transferred':
                        self.inflight.discard(step.job.key)
                        if step.phase=='poll':
                            step.later()
                    elif result == 'park':
                        self.inflight.discard(step.job.key)
                        parked[site].append(ready[site].popleft())
                    else:
                        (parked if step.parked else ready)[site].popleft()
                        finish(step, result)
                        if result not in DONE:
                            for q in (parked[site],ready[site]):
                                while q:
                                    held = q.popleft()
                                    finish(held,'readback_only' if held.previous else 'held')
        return rows


def run(jobs, *, root=None, drivers=None, execute=False, workers=4,
        max_uploads=3, window=2, timeout=600, mbps=None, started=None, scope=None):
    """Offline by default. Drivers must be supplied in code, never by the manifest."""
    start = time.monotonic() if started is None else started
    require(0 < start <= time.monotonic() and 0 < timeout <= 3600, 'Invalid timer')
    require(type(workers) is int and 1 <= workers <= 4 and type(max_uploads) is int and
            1 <= max_uploads <= 9 and type(window) is int and 1 <= window <= 5, 'Concurrency bounds')
    jobs = list(jobs)
    queues = group(jobs)
    network = budget([j.size for j in jobs],mbps=mbps)
    if execute is not True:
        held = {k for k in queues if paused(k)}
        active = {k:len(v) for k,v in queues.items() if k not in held}
        return dict(status='offline_only', lanes=active, paused=sorted(held),
                    budget=budget([j.size for j in jobs if j.site not in held], mbps=mbps))
    require(root and drivers and set(queues)==set(drivers), 'Bind all routes explicitly')
    contexts, tabs = set(), set()
    for site,driver in drivers.items():
        require(driver.site == site, 'Wrong driver')
        session,work,tab = driver.binding
        require(isinstance(session,str) and session.strip() and isinstance(work,str) and work.strip()
                and type(tab) is int and tab>0 and tab not in tabs, 'Missing or shared tab')
        tabs.add(tab)
        contexts.add((session,work))
    require(len(contexts)==1, 'One WebBridge task per run')
    runner = Coordinator(root, drivers, max_uploads, timeout)
    try:
        entire = list(scope) if scope is not None else jobs
        require(set(jobs).issubset(set(entire)), 'Active jobs must be part of this batch')
        runner.log.clock(entire,start)
        rows = runner.drive(queues, workers, window)
        complete = len(rows)==len(jobs) and all(row['status'] in DONE for row in rows)
        timing = runner.log.clock(entire,start,complete=complete and len(jobs)==len(entire))
    finally:
        runner.log.close()
    elapsed = time.monotonic()-start
    return dict(status='verified' if complete else 'needs_review', budget=network, batch_clock=timing,
                elapsed_s=round(elapsed,3),counts=dict(Counter(x['status'] for x in rows)),
                rows=rows)


def main():
    parser = argparse.ArgumentParser(description='Offline only. Never uploads or opens a tab.')
    parser.add_argument('plan', type=Path, help='Local JSON list of bind() keyword arguments')
    parser.add_argument('--mbps', type=float, help='Measured sustained payload throughput')
    args = parser.parse_args()
    cache = Assets()
    jobs = []
    for src in json.loads(load(args.plan)):
        for key in ('manifest','authorization'):
            src[key] = args.plan.resolve().parent / src[key]
        jobs.append(bind(**src,assets=cache))
    print(json.dumps(run(jobs,mbps=args.mbps),ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
