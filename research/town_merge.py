#!/usr/bin/env python3
"""Decide which registry rows for the markaz capital (ديروط town) are new, safely.

The village importer drops every row whose address names no village, which also drops the town
itself: addresses like «ش بورسعيد - ديروط». The town already holds 43 records gathered from
other sources, and those carry names spelled differently from the registry
(«مركز د/ محمود حسين عبدالعظيم بدوىالشعيبى» vs «مركز د/ محمود حسين الشعيبي للجراحة»), so an
exact name+address dedupe would publish the same clinic twice. This script matches on name
tokens and street names instead, and refuses to import anything it cannot call new.

    python3 research/town_merge.py research/registry_assiut.jsonl            # report only
    python3 research/town_merge.py research/registry_assiut.jsonl --import   # write the clear ones
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STORE = os.path.join(ROOT, 'build', 'data', 'data-all.json')
REGISTRY = 'https://www.ems.org.eg/services/inquiry?type=facilities'
TOWN = 'ديروط'

TITLES = ['مركز', 'عياده', 'عيادة', 'عيادات', 'مستشفي', 'مستشفى', 'وحده', 'وحدة', 'د', 'دكتور',
          'الدكتور', 'الدكتورة', 'لل', 'التخصصية', 'التخصصي', 'الخيرية', 'التابعة']
COMMON = {'محمد', 'احمد', 'محمود', 'مصطفي', 'حسن', 'حسين', 'علي', 'سيد', 'عبد', 'الله',
          'ابراهيم', 'امين', 'فتحي', 'رمضان', 'سعد', 'يوسف', 'هاني', 'اشرف', 'شريف', 'طارق',
          'خالد', 'وليد', 'ايمن', 'ناصر', 'جمال', 'سمير', 'عادل', 'مجدي', 'ابو', 'عاطف', 'ماهر'}
STREETS = ['بورسعيد', 'الجمهورية', 'سعد زغلول', 'المعلمين', 'عثمان', 'الجلاء', 'المحطة',
           'السلام', 'الدلجاوي', 'الشريفة', 'الترعة', 'الساحة', 'العهد', 'التجارة', 'جمال الدين']


STREETS_RAW = STREETS


def norm(text):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', (text or ''))
    s = re.sub(r'[إأآ]', 'ا', s)
    s = s.replace('ة', 'ه').replace('ى', 'ي')
    return re.sub(r'\s+', ' ', s).strip()


STREETS = [norm(x) for x in STREETS_RAW]


def tokens(name):
    t = norm(name)
    t = re.sub(r'[^\u0621-\u064A0-9 ]', ' ', t)
    out = []
    for w in t.split():
        if w in TITLES or len(w) < 2:
            continue
        if w.startswith('ال') and len(w) > 4:
            w = w[2:]
        out.append(w)
    return out


def streets(addr):
    a = norm(addr)
    return {s for s in STREETS if s in a}


def addr_tokens(addr):
    a = norm(addr)
    a = re.sub(r'[^\u0621-\u064A0-9 ]', ' ', a)
    return {w for w in a.split() if len(w) > 1}


def similar(cand_tokens, rec_tokens, cand_streets, rec_streets, rec_area='', cand_addr='', rec_addr=''):
    """True when the two rows describe the same clinic, not merely the same doctor.

    The registry lists one row per clinic, and one doctor can hold two clinics on different
    streets; those are two entries in a directory, not a duplicate. So the addresses have to
    agree before a name match counts. A card is held back when the two addresses share at least
    half their words (same building, same street, same village) and the names overlap at all.
    """
    if not cand_tokens or not rec_tokens:
        return False
    shared = (set(cand_tokens) & set(rec_tokens)) - COMMON
    if not shared:
        return False
    a, b = addr_tokens(cand_addr), addr_tokens(rec_addr)
    if not a or not b:
        return False
    jac = len(a & b) / float(len(a | b))
    if jac < 0.5:
        return False
    if len(shared) >= 1:
        return True
    n = min(len(cand_tokens), len(rec_tokens), 3)
    if n >= 3 and cand_tokens[:n] == rec_tokens[:n]:
        return True
    return cand_tokens[-1] == rec_tokens[-1]


def same_doctor(cand_tokens, rec_tokens):
    """True when the two names are the same person, whatever the address says.

    Only ever asked about records inside Dairut markaz, and it wants two distinctive words in
    common or one name standing as the opening of the other. A shared family name alone is not
    enough: a Cairo clinic run by another family with the same name is not this doctor.
    """
    if not cand_tokens or not rec_tokens:
        return False
    shared = (set(cand_tokens) & set(rec_tokens)) - COMMON
    if len(shared) >= 2:
        return True
    n = min(len(cand_tokens), len(rec_tokens), 3)
    return n >= 3 and cand_tokens[:n] == rec_tokens[:n]


def main():
    path = sys.argv[1]
    do_import = '--import' in sys.argv
    # the owner's decision (17 Dec, via main): a doctor with two clinics has two cards, each
    # carrying the other address as a visible line. --import-second writes those rows too.
    do_second = '--import-second' in sys.argv

    # a reviewed row is one a human (the agent, with the evidence written down) has checked
    # against its nearest store records and called new, or a second clinic of a listed doctor.
    approved = {}
    if '--approved' in sys.argv:
        approved_path = sys.argv[sys.argv.index('--approved') + 1]
        for a in json.load(open(approved_path, encoding='utf-8')):
            approved[(norm(a['name']), norm(a['address']))] = a.get('note') or a.get('why') or 'reviewed'

    sys.path.insert(0, HERE)
    from dairut_report import mentions
    from doctor_name import derive_doctor

    villages = json.load(open(os.path.join(HERE, 'dairut_villages.json'), encoding='utf-8'))['villages']
    store = json.load(open(STORE, encoding='utf-8'))
    records = store['records']

    exact = {(norm(r.get('name_ar', '')), norm(r.get('addr_ar', ''))) for r in records}

    dairut_areas = set(villages) | {TOWN}
    prepared = []
    for r in records:
        prepared.append((tokens(r.get('name_ar', '')), streets(r.get('addr_ar', '')),
                         r.get('area_ar') or '', r.get('addr_ar') or ''))

    seen, rows = set(), []
    for line in open(path, encoding='utf-8'):
        row = json.loads(line)
        key = (row.get('type'), row.get('name'), row.get('address'))
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)

    clear, dupes, second = [], [], []
    for row in rows:
        name = (row.get('name') or '').strip()
        addr = (row.get('address') or '').strip()
        if not name:
            continue
        if next((v for v in villages if mentions(addr, v)), None):
            continue                                  # village rows belong to the other importer
        # «بديروط» and «بندرديروط» are the same town with a preposition or بندر glued on;
        # without this those rows are dropped before anything can look at them
        probe = (addr + ' ' + name).replace('بندرديروط', 'بندر ديروط').replace('بديروط', ' ديروط')
        if not re.search(r'(^|[^\u0621-\u064A])ديروط([^\u0621-\u064A]|$)', probe):
            continue
        if (norm(name), norm(addr)) in exact:
            dupes.append((name, addr, 'an identical name and address'))
            continue
        if (norm(name), norm(addr)) in approved:
            row['_why'] = approved[(norm(name), norm(addr))]
            clear.append(row)
            prepared.append((tokens(name), streets(addr), TOWN, addr))
            continue
        ct, cs = tokens(name), streets(addr)
        clash = same_doc = None
        for rt, rs, area, oaddr in prepared:
            if similar(ct, rt, cs, rs, area, addr, oaddr):
                clash = area
                break
            if same_doc is None and area in dairut_areas and same_doctor(ct, rt):
                same_doc = (area, oaddr)
        if clash:
            dupes.append((name, addr, clash))
        elif same_doc:
            # a second clinic for a doctor who is already listed somewhere else: a directory can
            # hold both, but that is the owner's call, not the importer's
            second.append((name, addr, same_doc[0], same_doc[1]))
        else:
            clear.append(row)
            prepared.append((ct, cs, TOWN, addr))

    print('clear additions: %d | same doctor, another address: %d | possible duplicates: %d'
          % (len(clear), len(second), len(dupes)))
    if second:
        print('--- same doctor already listed at another address (held for the owner):')
        for n, a, area, oaddr in second:
            print('  ~', n, '|', a[:45], '| already at', oaddr[:45], 'in', area)
    for row in clear:
        print('  +', row.get('type'), '|', row.get('name'), '|', (row.get('address') or '')[:55])
    print('--- held back as likely already listed:')
    for n, a, area in dupes:
        print('  =', n, '|', a[:45], '| looks like a record in', area)

    if do_second:
        for n, a, area, oaddr in second:
            clear.append({'type': '', 'name': n, 'address': a})
    if not do_import or not clear:
        return
    next_id = max(int(r['id'].split('-')[1]) for r in records) + 1
    written = set()
    for row in clear:
        name = (row.get('name') or '').strip()
        addr = (row.get('address') or '').strip()
        key = (norm(name), norm(addr))
        if key in exact or key in written:
            continue                      # belt and braces: never write the same row twice
        written.add(key)
        is_hosp = 'مستشفى' in (row.get('type') or '')
        records.append({
            'name_ar': name, 'addr_ar': addr, 'addr_display': None,
            'gov': 'assiut', 'gov_ar': 'أسيوط', 'gov_en': 'Assiut',
            'area_ar': TOWN, 'area_en': TOWN,
            'lat': 27.5563, 'lng': 30.8084, 'exact_area': True,
            'cat': 'general', 'spec': 'hospital' if is_hosp else 'unknown',
            'doctor_ar': derive_doctor(name), 'degree': None, 'phones': [], 'hours': None,
            'price': None, 'photos': [], 'hours_text': None, 'owner_hours': False,
            'registry_spec': None, 'registry_name': None, 'fee_text': None,
            'imported': False, 'owner_added': False, 'source_name': None,
            'source_note': row.get('_why'),
            'source_url': REGISTRY,
            'verified_at': '2026-12-15', 'source': REGISTRY,
            'id': 'fd-%04d' % next_id, 'page_url': None, 'phone_source': None,
            'claimed_at': None, 'claimed_role': None,
        })
        next_id += 1
    json.dump(store, open(STORE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('store written, %d records' % len(records))


if __name__ == '__main__':
    main()
