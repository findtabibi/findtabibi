#!/usr/bin/env python3
"""Dairut record count in a commit, so the hourly rate comes from the record, not from memory."""
import json, subprocess, sys

VILLAGES = json.load(open('research/dairut_villages.json', encoding='utf-8'))
AREAS = set(VILLAGES['villages']) | {'ديروط', 'ديروط الشريف'}


def count(ref):
    raw = subprocess.run(['git', 'show', '%s:build/data/data-all.json' % ref],
                         capture_output=True, text=True, check=True).stdout
    recs = json.loads(raw)['records']
    d = [r for r in recs if r.get('gov') == 'assiut' and r.get('area_ar') in AREAS]
    return len(d), len(recs)


if __name__ == '__main__':
    for ref in sys.argv[1:]:
        d, total = count(ref)
        print('%s  dairut=%d  store=%d' % (ref[:9], d, total))
