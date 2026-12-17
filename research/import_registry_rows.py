#!/usr/bin/env python3
"""Import registry rows into the data store, safely.

Reads a JSONL of rows collected from the syndicate registry (research/registry_sweep.py or
research/village_query.py), keeps only rows whose address names one of the Dairut villages,
and skips anything already in the store — comparing on normalised name and address, because a
substring match on the name missed «العيادة التخصصية للجمعية الخيرية بدشلوط» once and put a
duplicate on the live site.

    python3 research/import_registry_rows.py research/village_query_assiut.jsonl --dry-run
    python3 research/import_registry_rows.py research/village_query_assiut.jsonl
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STORE = os.path.join(ROOT, 'build', 'data', 'data-all.json')
REGISTRY = 'https://www.ems.org.eg/services/inquiry?type=facilities'


def norm(text):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', (text or ''))
    s = re.sub(r'[إأآ]', 'ا', s)
    s = s.replace('ة', 'ه').replace('ى', 'ي')
    return re.sub(r'\s+', ' ', s).strip()


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    path = sys.argv[1]
    dry = '--dry-run' in sys.argv

    sys.path.insert(0, HERE)
    from dairut_report import mentions
    from doctor_name import derive_doctor

    with open(os.path.join(HERE, 'dairut_villages.json'), encoding='utf-8') as fh:
        vdata = json.load(fh)
    villages = vdata['villages']
    aliases = vdata.get('aliases') or {}
    with open(STORE, encoding='utf-8') as fh:
        store = json.load(fh)
    records = store['records']

    have = {(norm(r.get('name_ar')), norm(r.get('addr_ar'))) for r in records}
    next_id = max(int(r['id'].split('-')[1]) for r in records) + 1

    added, skipped_dup, skipped_no_village = [], 0, 0
    for line in open(path, encoding='utf-8'):
        row = json.loads(line)
        name = (row.get('name') or '').strip()
        addr = (row.get('address') or '').strip()
        if not name:
            continue
        village = next((v for v in villages if mentions(addr, v)), None)
        if not village:
            # everyday short forms, each with its source in dairut_villages.json
            village = next((canon for short, canon in aliases.items() if mentions(addr, short)), None)
        if not village:
            skipped_no_village += 1
            continue
        key = (norm(name), norm(addr))
        if key in have:
            skipped_dup += 1
            continue
        have.add(key)
        is_hosp = 'مستشفى' in (row.get('type') or '')
        rec = {
            'name_ar': name, 'addr_ar': addr, 'addr_display': None,
            'gov': 'assiut', 'gov_ar': 'أسيوط', 'gov_en': 'Assiut',
            'area_ar': village, 'area_en': village,
            'lat': 27.1809, 'lng': 31.1837, 'exact_area': True,
            'cat': 'general', 'spec': 'hospital' if is_hosp else 'unknown',
            'doctor_ar': derive_doctor(name), 'degree': None, 'phones': [], 'hours': None,
            'price': None, 'photos': [], 'hours_text': None, 'owner_hours': False,
            'registry_spec': None, 'registry_name': None, 'fee_text': None,
            'imported': False, 'owner_added': False, 'source_name': None,
            'source_note': None, 'source_url': REGISTRY,
            'verified_at': '2026-12-15', 'source': REGISTRY,
            'id': 'fd-%04d' % next_id, 'page_url': None, 'phone_source': None,
            'claimed_at': None, 'claimed_role': None,
        }
        next_id += 1
        records.append(rec)
        added.append((village, name, addr))

    print('added %d, already present %d, no village in address %d'
          % (len(added), skipped_dup, skipped_no_village))
    for v, n, a in added:
        print('  +', v, '|', n, '|', a[:60])
    if dry or not added:
        return
    json.dump(store, open(STORE, 'w', encoding='utf-8'), ensure_ascii=False,
              separators=(',', ':'))
    print('store written, %d records' % len(records))


if __name__ == '__main__':
    main()
