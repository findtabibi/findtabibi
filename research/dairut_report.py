#!/usr/bin/env python3
"""Match a Dairut village name in a record's area or address, without inventing one.

Rules this encodes, from the site's source rules:
- a village counts only when it is the area bucket or when the address names it as a place;
- a name that merely starts with the village (ساويرس for ساو) is not the village, so matches
  need a word boundary on both sides;
- a village name that only appears after ش / شارع / ترعة / جسر / طريق / ميدان / حوض / كوبري
  is a street or a canal, not the village.

    python3 research/dairut_report.py            # table for the 43 villages
"""

import json
import os
import re

AR = '\u0621-\u064A'
STOP = ('ش', 'شارع', 'ترعة', 'جسر', 'طريق', 'ميدان', 'حوض', 'كوبري')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def norm(text):
    return re.sub(r'[إأآ]', 'ا', (text or '')).replace('ة', 'ه').replace('ى', 'ي')


def mentions(text, village):
    """True when the address text names the village as a place."""
    t, v = norm(text), norm(village)
    if not v:
        return False
    pattern = r'(?<![%s])%s(?![%s])' % (AR, re.escape(v), AR)
    for m in re.finditer(pattern, t):
        before = t[:m.start()].rstrip()
        if before.endswith('ش') or any(before.endswith(w) for w in STOP):
            continue
        return True
    return False


def village_rows(records, villages):
    rows = []
    for v in villages:
        hit, seen = [], set()
        for r in records:
            if r.get('gov') != 'assiut':
                continue
            if norm(r.get('area_ar')) == norm(v) or mentions(r.get('addr_ar'), v):
                if r['id'] in seen:
                    continue
                seen.add(r['id'])
                hit.append(r)
        hosp = sum(1 for r in hit if (r.get('spec') or '') == 'hospital')
        rows.append({
            'village': v,
            'records': len(hit) - hosp,
            'hospitals': hosp,
            'doctor': sum(1 for r in hit if (r.get('doctor_ar') or '').strip()),
            'phone': sum(1 for r in hit if r.get('phones')),
            'fee': sum(1 for r in hit if r.get('price') or r.get('fee_text')),
        })
    return rows


def main():
    with open(os.path.join(ROOT, 'data-all.json'), encoding='utf-8') as fh:
        records = json.load(fh)['records']
    with open(os.path.join(HERE, 'dairut_villages.json'), encoding='utf-8') as fh:
        villages = json.load(fh)['villages']
    rows = village_rows(records, villages)
    for r in rows:
        if r['records']:
            extra = '  hospital %d' % r['hospitals'] if r.get('hospitals') else ''
            print('%-28s %3d  doctor %2d  phone %2d  fee %d%s'
                  % (r['village'], r['records'], r['doctor'], r['phone'], r['fee'], extra))
    empty = [r['village'] for r in rows if not r['records']]
    print('\n%d of %d villages hold nothing' % (len(empty), len(rows)))
    print(' · '.join(empty))


if __name__ == '__main__':
    main()
