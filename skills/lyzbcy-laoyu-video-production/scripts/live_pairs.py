"""Read-only preflight of exported Live Photo resources. No library access, no uploads."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import unicodedata

PHOTOS = {'.jpg', '.jpeg', '.heic', '.heif', '.png'}
MOVIES = {'.mov', '.mp4', '.m4v'}


def normalized(name):
    return unicodedata.normalize('NFC', name).casefold()


def entries(root, extensions):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Expected a local folder')
    return {p.name: p for p in sorted(root.iterdir())
            if not p.name.startswith('.') and not p.is_symlink()
            and p.is_file() and p.suffix.lower() in extensions}


def inspect_motion(path):
    """Decode the selected video via ffprobe. A cover-art stream is not motion."""
    cmd = ['ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-f', 'mov',
           '-select_streams', 'V:0', '-count_frames', '-show_entries',
           'stream=width,height,nb_read_frames,duration', '-of', 'json', str(path.resolve())]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if proc.returncode or proc.stderr.strip():
            return {'issue': 'decode_failed'}
        stream = json.loads(proc.stdout)['streams'][0]
        n = int(stream.get('nb_read_frames', '0'))
        if n < 2:
            return {'issue': 'not_multiframe'}
        return {'decoded_frames': n, 'coded_size': [stream['width'], stream['height']],
                'duration': stream.get('duration')}
    except (ValueError, IndexError, TypeError, KeyError, subprocess.TimeoutExpired):
        return {'issue': 'unreadable_motion'}


def audit(stills_dir, movies_dir, inventory=None):
    pics = entries(stills_dir, PHOTOS)
    clips = entries(movies_dir, MOVIES)
    if not pics:
        raise ValueError('No supported stills in this folder')
    if inventory is None:
        inventory = {}
    if not isinstance(inventory, dict) or (set(inventory) - set(pics)):
        raise ValueError('Inventory must map known picture filenames to movie filenames or null')
    if any(v is not None and (not isinstance(v, str) or not v or '/' in v or chr(92) in v)
           for v in inventory.values()):
        raise ValueError('Use a filename without a path, or null for verified stills')
    counts = Counter(normalized(p.stem) for p in pics.values())
    results = []
    for name, photo in pics.items():
        record = {'photo': name}
        results.append(record)
        if name not in inventory:
            stem = normalized(photo.stem)
            same = [n for n, p in clips.items() if normalized(p.stem) == stem]
            if len(same) > 1 or (same and counts[stem] != 1):
                state = 'ambiguous'
            elif same:
                state = 'candidate_only'
            elif re.search('live[ _-]?photo', stem):
                state = 'missing_suspected'
            else:
                state = 'unknown'
            record.update(state=state, candidates=same)
            continue
        target = inventory[name]
        if target is None:
            record['state'] = 'declared_still'
        elif target not in clips:
            record['state'] = 'missing_motion'
        else:
            record.update(state='declared_pair', movie=target)
    freq = Counter((movies_dir / r['movie']).stat().st_ino for r in results if 'movie' in r)
    for r in results:
        if 'movie' not in r:
            continue
        p = clips[r['movie']]
        if freq[p.stat().st_ino] > 1:
            r['state'] = 'reused_motion'
            continue
        detail = inspect_motion(p)
        if 'issue' in detail:
            r['state'] = detail.pop('issue')
        r.update(detail)
    unresolved = sum(r['state'] not in ('declared_pair', 'declared_still') for r in results)
    return {'photos': len(pics), 'unresolved': unresolved, 'states': dict(Counter(r['state'] for r in results)),
            'ready_by_inventory': not unresolved, 'verified_visible_action': False, 'records': results}


def unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError('Duplicate inventory key')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pictures', type=Path)
    parser.add_argument('--movies', type=Path)
    parser.add_argument('--inventory', type=Path, help='JSON mapping of exact basenames. Use null for confirmed stills.')
    args = parser.parse_args()
    try:
        table = json.loads(args.inventory.read_text(encoding='utf-8-sig'), object_pairs_hook=unique) if args.inventory else {}
        if not isinstance(table, dict):
            raise ValueError('Expected an object as the inventory')
        result = audit(args.pictures, args.movies or args.pictures, table)
    except (OSError, ValueError) as exc:
        print(json.dumps({'ready_by_inventory': False, 'error': str(exc)}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['unresolved'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
