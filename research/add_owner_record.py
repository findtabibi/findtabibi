#!/usr/bin/env python3
"""Add a record the owner supplied by hand, with its own provenance.

The owner's rule: a record he gives us is published as «بمعرفة صاحب الدليل», never dressed up
as a registry row, and anything he did not give (a phone, a fee, GPS) stays empty instead of
being filled from somewhere else. Nothing is corrected silently: his spelling is kept, and a
registry spelling that differs is written into the note beside it.

    python3 research/add_owner_record.py rows.json            # report only
    python3 research/add_owner_record.py rows.json --import   # write
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STORE = os.path.join(ROOT, 'build', 'data', 'data-all.json')
TODAY = '2026-12-17'


def norm(text):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', (text or ''))
    s = re.sub(r'[إأآ]', 'ا', s).replace('ة', 'ه').replace('ى', 'ي')
    return re.sub(r'\s+', ' ', s).strip()


def main():
    path = sys.argv[1]
    do_import = '--import' in sys.argv
    rows = json.load(open(path, encoding='utf-8'))
    store = json.load(open(STORE, encoding='utf-8'))
    records = store['records']
    have = {(norm(r.get('name_ar')), norm(r.get('addr_ar'))) for r in records}
    next_id = max(int(r['id'].split('-')[1]) for r in records) + 1

    added = 0
    for row in rows:
        name = (row.get('name_ar') or '').strip()
        addr = (row.get('addr_ar') or '').strip()
        if not name:
            print('  skip (no name)')
            continue
        if (norm(name), norm(addr)) in have:
            print('  skip (already in store):', name)
            continue
        have.add((norm(name), norm(addr)))
        note = row.get('source_note') or 'يحتاج تأكيد — أُضيف بمعرفة صاحب الدليل.'
        records.append({
            'name_ar': name, 'addr_ar': addr, 'addr_display': row.get('addr_display'),
            'gov': row['gov'], 'gov_ar': row['gov_ar'], 'gov_en': row['gov_en'],
            'area_ar': row['area_ar'], 'area_en': row.get('area_en') or row['area_ar'],
            # no coordinates unless a real source gave them: a guessed point is a false claim
            'lat': row.get('lat'), 'lng': row.get('lng'),
            'exact_area': bool(row.get('exact_area', False)),
            'cat': row.get('cat') or 'general', 'spec': row.get('spec') or 'unknown',
            'doctor_ar': row.get('doctor_ar') or name, 'degree': None,
            'phones': row.get('phones') or [], 'hours': None,
            'price': row.get('price'), 'photos': [],
            'hours_text': None, 'owner_hours': False,
            'registry_spec': row.get('registry_spec'), 'registry_name': row.get('registry_name'),
            'fee_text': row.get('fee_text'),
            'imported': False, 'owner_added': True,
            'source_name': 'بمعرفة صاحب الدليل',
            'source_note': note,
            'source_url': None, 'verified_at': TODAY, 'source': None,
            'id': 'fd-%04d' % next_id, 'page_url': None,
            'phone_source': None, 'claimed_at': None, 'claimed_role': None,
        })
        next_id += 1
        added += 1
        print('  +', row['gov'], row['area_ar'], '|', name, '|', addr[:45])

    print('added %d' % added)
    if do_import and added:
        json.dump(store, open(STORE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('store written, %d records' % len(records))


if __name__ == '__main__':
    main()
