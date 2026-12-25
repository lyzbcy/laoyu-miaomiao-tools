"""Evidence-backed task list for a full production run; no media or network calls."""
from pathlib import Path
import argparse, hashlib, json, importlib.util, re

def lifecycle():
    path=Path(__file__).with_name('closeout.py')
    spec=importlib.util.spec_from_file_location('production_closeout',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


BASE=['requirements','hook','storyboard','motion_selection','representative_motion','audio','cover_design','media_qa','handoff_or_closeout']


def save(path,data):
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def plan(path,series=False,image_cover=False):
    path=Path(path)
    if path.exists():raise ValueError('Workflow exists; resume it instead of resetting evidence')
    steps=list(BASE)
    if series:steps.insert(2,'series_context')
    if image_cover:steps.insert(steps.index('media_qa'),'cover_generation')
    data={'schema':1,'series':series,'image_cover':image_cover,'steps':{name:{'status':'pending'} for name in steps}}
    ledger=path.parent/'closeout.json';helper=lifecycle()
    if ledger.exists():helper.audit(ledger)
    else:helper.plan(ledger)
    data['closeout_ledger']=str(ledger.resolve())
    save(path,data);return data


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def checked_issue(items):
    if not isinstance(items, list) or not items:
        return 'checked_file_invalid'
    seen = set()
    for pair in items:
        if not isinstance(pair, dict):
            return 'checked_file_invalid'
        name, expected = pair.get('path'), pair.get('sha256')
        if (not isinstance(name, str) or '\0' in name or not Path(name).is_absolute()
                or not isinstance(expected, str) or not re.fullmatch(r'[a-f0-9]{64}', expected)):
            return 'checked_file_invalid'
        # Keep the observed path so that switching a symbolic link is visible on recheck.
        file = Path(name)
        if file in seen:
            return 'checked_file_invalid'
        seen.add(file)
        if not file.is_file():
            return 'checked_file_missing'
        if digest(file) != expected:
            return 'checked_file_changed'


def record(path, step, evidence=None, blocked=None, checked=None):
    path = Path(path)
    data = json.loads(path.read_text(encoding='utf8'))
    if step not in data['steps']:
        raise ValueError('Step not in the agreed workflow')
    if bool(evidence) == bool(blocked):
        raise ValueError('Supply one evidence file or a blocking reason')
    previous = data['steps'][step]
    if blocked:
        if checked is not None:
            raise ValueError('Use --checked with --evidence only')
        item = {'status': 'blocked', 'reason': blocked}
        if 'checked' in previous:
            item['checked'] = previous['checked']
    else:
        evidence = Path(evidence).resolve()
        if not evidence.is_file():
            raise ValueError('Evidence file missing')
        item = {'status': 'done', 'evidence': str(evidence), 'sha256': digest(evidence)}
        if checked is None and 'checked' in previous:
            raise ValueError('Supply the checked files again with the new review')
        if checked is not None:
            items = [{'path': str(Path(name).absolute()), 'sha256': sha.lower()}
                     for name, sha in checked]
            issue = checked_issue(items)
            if issue:
                raise ValueError(issue)
            item['checked'] = items
    data['steps'][step] = item
    save(path, data)
    return item


def audit(path):
    data=json.loads(Path(path).read_text(encoding='utf8'))
    steps=data.get('steps',{})
    required=set(BASE)
    if data.get('series'):required.add('series_context')
    if data.get('image_cover'):required.add('cover_generation')
    if data.get('schema')!=1 or not required.issubset(steps):raise ValueError('Incomplete workflow schema')
    remaining={}
    for name,item in steps.items():
        if item.get('status')!='done':remaining[name]=item.get('reason') or 'pending';continue
        evidence=Path(item.get('evidence',''))
        if not evidence.is_file():remaining[name]='evidence_missing'
        elif digest(evidence)!=item.get('sha256'):remaining[name]='evidence_changed'
        elif 'checked' in item:
            issue = checked_issue(item['checked'])
            if issue:
                remaining[name] = issue
    closeout=lifecycle().audit(data['closeout_ledger']) if data.get('closeout_ledger') else {'complete':False,'remaining':{'ledger':'missing'}}
    return {'complete':not remaining and closeout['complete'],'production_complete':not remaining,'remaining':remaining,'closeout':closeout}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['init','record','audit']);parser.add_argument('workflow',type=Path)
    parser.add_argument('--series',action='store_true');parser.add_argument('--image-cover',action='store_true')
    parser.add_argument('--step');parser.add_argument('--evidence',type=Path);parser.add_argument('--blocked')
    parser.add_argument('--checked', nargs=2, action='append', metavar=('FILE','SHA256'),
                        help='File and its digest from the review. Repeat for each checked file.')
    args=parser.parse_args()
    if args.checked and args.action != 'record':
        parser.error('--checked belongs to record')
    try:
        if args.action=='init':result=plan(args.workflow,args.series,args.image_cover)
        elif args.action=='record':result=record(args.workflow,args.step,args.evidence,args.blocked,args.checked)
        else:result=audit(args.workflow)
        print(json.dumps(result,ensure_ascii=False,separators=(',',':')))
        if args.action=='audit' and not result['complete']:parser.exit(1)
    except (ValueError,OSError,KeyError) as error:parser.exit(2,str(error)+'\n')
