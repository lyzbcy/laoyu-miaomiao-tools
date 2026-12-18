#!/usr/bin/env python3
"""Retention of finalized local daily digest images. Linux, standard library only."""
import hashlib, tempfile, secrets, sqlite3, contextlib
import os, sys, re, stat, time, json, fcntl, pwd, datetime
from contextlib import ExitStack
from collections import Counter
TTL=72*3600*10**9
PAT=re.compile(r'ai-digest-([0-9]{8})-(final|preview)(?:-(qq|douyin))?\.(png|jpg|jpeg|webp)\Z')
D=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
@contextlib.contextmanager
def registry(fd, create=False):
    """Runtime-owned registry. Refuse symlink/hardlink; read-only on sweep."""
    path='/proc/self/fd/%d/.digest-retention-v1.sqlite'%fd
    if sys.platform=='darwin':
        base=os.fsdecode(fcntl.fcntl(fd,50,bytes(1024)).split(b'\0',1)[0])
        path=os.path.join(base,'.digest-retention-v1.sqlite')
    if create:
        try:
            k=os.open('.digest-retention-v1.sqlite',os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600,dir_fd=fd); os.close(k)
        except FileExistsError: pass
    s=os.stat('.digest-retention-v1.sqlite',dir_fd=fd,follow_symlinks=False)
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode&0o077 or s.st_nlink!=1: raise ValueError('unsafe registry')
    db=sqlite3.connect('file:'+path+'?mode='+('rw' if create else 'ro'),uri=True)
    try:
        if create:
            db.execute('create table if not exists produced (name text primary key, dev text, ino text, mtime text, ctime text, sha text, state text)')
        yield db
        if create: db.commit()
    finally: db.close()
def digest(fd):
    h=hashlib.sha256()
    with os.fdopen(os.dup(fd),'rb') as stream:
        for part in iter(lambda:stream.read(65536),b''): h.update(part)
    return h.hexdigest()
def production_home(): return pwd.getpwuid(os.geteuid()).pw_dir
def publish_finalized(source,name,*,_home=None):
    """Finalize a NEW rendered image. Only previews are immediately releasable."""
    return operation(production_home() if _home is None else _home, False, None, ('publish',source,name))
def release_after_delivery(name,sha,*,no_pending_consumers=False,_home=None):
    """Dispatcher calls ONLY after all destinations confirmed/abandoned, no pending uses."""
    if no_pending_consumers is not True: raise ValueError('queue status not confirmed')
    return operation(production_home() if _home is None else _home,False,None,('release',sha,name))
def sweep(home, apply=False, now=None):
    return operation(home,apply,now)
def operation(home, apply, now, action=None):
    uid=os.geteuid(); root=os.path.join(home,'.local','share','laoyu-group-ai-digest','outbox')
    if not os.path.isabs(home) or os.path.normpath(home)!=home or home=='/': raise ValueError("invalid home")
    now=time.time_ns() if now is None else now
    counts=Counter(eligible=0,deleted=0,kept=0,busy=0)
    with ExitStack() as st:
        def opened(fd): st.callback(os.close,fd); return fd
        fd=opened(os.open('/',D))
        for part in root.strip('/').split('/'):
            fd=opened(os.open(part,D,dir_fd=fd))
        directory=os.fstat(fd)
        if directory.st_uid!=uid or directory.st_mode&0o077: raise PermissionError("outbox not private")
        try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            if action: raise
            counts['busy']+=1; return counts
        if action:
            op,value,name=action; m=PAT.fullmatch(name)
            if not m: raise ValueError('invalid image name')
            datetime.datetime.strptime(m[1],'%Y%m%d')
            with registry(fd,True) as db:
                if op=='publish':
                    tmp='.digest-'+secrets.token_hex(12)+'.part'
                    raw=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600,dir_fd=fd)
                    try:
                        with os.fdopen(raw,'wb') as dest, open(value,'rb') as src:
                            h=hashlib.sha256()
                            for block in iter(lambda:src.read(65536),b''): dest.write(block); h.update(block)
                            dest.flush(); os.fsync(dest.fileno())
                        # Atomic no-clobber commit, temp unlinked before identity capture.
                        os.link(tmp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                    finally: os.unlink(tmp,dir_fd=fd)
                    s=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    db.execute('insert or replace into produced values (?,?,?,?,?,?,?)',(name,*map(str,(s.st_dev,s.st_ino,s.st_mtime_ns,s.st_ctime_ns)),h.hexdigest(),'released' if m[2]=='preview' else 'pending'))
                    return h.hexdigest()
                if op=='release':
                    cur=db.execute("update produced set state='released' where name=? and sha=? and state in ('pending','released')",(name,value))
                    if cur.rowcount!=1: raise ValueError('no matching generated receipt')
                    return True
        try: db=st.enter_context(registry(fd))
        except FileNotFoundError: counts['kept']=len(os.listdir(fd)); return counts
        for name in os.listdir(fd):
            m=PAT.fullmatch(name)
            if not m: counts['kept']+=1; continue
            try: datetime.datetime.strptime(m[1],'%Y%m%d')
            except ValueError: counts['kept']+=1; continue
            try: s=os.stat(name,dir_fd=fd,follow_symlinks=False)
            except FileNotFoundError: continue
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=uid or s.st_nlink!=1 or now-s.st_mtime_ns<TTL:
                counts['kept']+=1; continue
            try: file=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
            except FileNotFoundError: continue
            try:
                try: fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError: counts['busy']+=1; continue
                def ident(x): return (x.st_dev,x.st_ino,x.st_uid,x.st_mode,x.st_nlink,x.st_mtime_ns,x.st_ctime_ns)
                try: live=os.stat(name,dir_fd=fd,follow_symlinks=False)
                except FileNotFoundError: continue
                row=db.execute('select dev,ino,mtime,ctime,sha,state from produced where name=?',(name,)).fetchone()
                if not row or row[5]!='released' or row[:4]!=tuple(map(str,(s.st_dev,s.st_ino,s.st_mtime_ns,s.st_ctime_ns))) or row[4]!=digest(file):
                    counts['kept']+=1; continue
                if ident(live)!=ident(s) or ident(os.fstat(file))!=ident(s) or ident(os.stat(name,dir_fd=fd,follow_symlinks=False))!=ident(s): counts['busy']+=1; continue
                counts['eligible']+=1
                if apply: os.unlink(name,dir_fd=fd); counts['deleted']+=1
            finally: os.close(file)
    return counts
if __name__=='__main__':
    if sys.argv[1:] not in ([],['--apply']): sys.exit('Only --apply or no arguments supported')
    if os.geteuid()==0: sys.exit('Refusing to run as root')
    print(json.dumps(sweep(pwd.getpwuid(os.geteuid()).pw_dir,sys.argv[1:]==['--apply']),sort_keys=True))
