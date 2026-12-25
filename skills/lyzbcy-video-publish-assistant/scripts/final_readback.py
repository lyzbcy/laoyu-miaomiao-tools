"""Compare a reviewed plan with an observed draft. Offline only, never authorization."""
import argparse
import json
import math
from pathlib import Path
import re
import sys


def check(plan, observed):
    if not isinstance(plan, dict) or not isinstance(observed, dict):
        return ['invalid record']
    errors = []
    for key in ('account', 'title', 'visibility', 'ai', 'cover_sha256'):
        value = plan.get(key)
        if not isinstance(value, str) or not value.strip() or observed.get(key) != value:
            errors.append(key)
        elif key == 'cover_sha256' and not re.fullmatch('[0-9a-fA-F]{64}', value):
            errors.append(key)
    for key, source in [('duration', plan), ('preview_duration', observed)]:
        n = source.get(key)
        if type(n) not in (int, float) or not 0 < n < math.inf:
            errors.append(key)
    if not {'duration', 'preview_duration'}.intersection(errors):
        if abs(plan['duration'] - observed['preview_duration']) > 1:
            errors.append('duration mismatch')
    if observed.get('ready') is not True:
        errors.append('upload incomplete')
    if observed.get('attempted') is not False:
        errors.append('receipt only')
    if 'tags' in plan and (not isinstance(plan['tags'], list) or plan['tags'] != observed.get('tags')):
        errors.append('tags')
    if 'max_bytes' in observed:
        limit = observed['max_bytes']
        if type(limit) != int or type(plan.get('bytes')) != int or not 0 < plan['bytes'] <= limit:
            errors.append('size limit')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path)
    args = parser.parse_args()
    try:
        record = json.loads(args.record.read_text(encoding='utf-8-sig'))
        issues = check(record['plan'], record['observed'])
    except (OSError, KeyError, ValueError, TypeError):
        issues = ['invalid record']
    print(json.dumps(issues))
    return int(bool(issues))


if __name__ == '__main__':
    sys.exit(main())
