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


def similar(cand_tokens, rec_tokens, cand_streets, rec_streets, rec_area=''):
    """True when the two look like the same clinic under a different spelling.

    Common given names and patronymic words (محمد، احمد، عبد) are shared by thousands of people,
    so they do not count: only distinctive tokens decide, and the family name has to agree.
    """
    if not cand_tokens or not rec_tokens:
        return False
    shared = (set(cand_tokens) & set(rec_tokens)) - COMMON
    if not shared:
        return False
    if len(shared) >= 3:
        return True
    # one name is the other with extra trailing names: «محمود سامي فؤاد» vs «محمود سامي فؤاد داود مرسي»
    n = min(len(cand_tokens), len(rec_tokens), 3)
    if n >= 3 and cand_tokens[:n] == rec_tokens[:n]:
        return True
    # the same doctor listed under another clinic address: same distinctive given name
    # looser rules only inside the town itself: a Cairo clinic on a street called الجمهورية is
    # not the same clinic as one in ديروط
    if rec_area == TOWN:
        if cand_tokens[0] == rec_tokens[0] and cand_tokens[0] not in COMMON:
            return True
        if cand_streets & rec_streets:
            return True
    if cand_tokens[-1] == rec_tokens[-1]:
        if len(shared) >= 2:
            return True
        if cand_streets & rec_streets:
            return True
    if len(shared) >= 2 and cand_streets & rec_streets:
        return True
    return False


def main():
    path = sys.argv[1]
    do_import = '--import' in sys.argv

    sys.path.insert(0, HERE)
    from dairut_report import mentions
    from doctor_name import derive_doctor

    villages = json.load(open(os.path.join(HERE, 'dairut_villages.json'), encoding='utf-8'))['villages']
    store = json.load(open(STORE, encoding='utf-8'))
    records = store['records']

    exact = {(norm(r.get('name_ar', '')), norm(r.get('addr_ar', ''))) for r in records}

    prepared = []
    for r in records:
        prepared.append((tokens(r.get('name_ar', '')), streets(r.get('addr_ar', '')),
                         r.get('area_ar') or ''))

    seen, rows = set(), []
    for line in open(path, encoding='utf-8'):
        row = json.loads(line)
        key = (row.get('type'), row.get('name'), row.get('address'))
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)

    clear, dupes = [], []
    for row in rows:
        name = (row.get('name') or '').strip()
        addr = (row.get('address') or '').strip()
        if not name:
            continue
        if next((v for v in villages if mentions(addr, v)), None):
            continue                                  # village rows belong to the other importer
        if not re.search(r'(^|[^\u0621-\u064A])ديروط([^\u0621-\u064A]|$)', addr + ' ' + name):
            continue
        if (norm(name), norm(addr)) in exact:
            dupes.append((name, addr, 'an identical name and address'))
            continue
        ct, cs = tokens(name), streets(addr)
        clash = None
        for rt, rs, area in prepared:
            if similar(ct, rt, cs, rs, area):
                clash = area
                break
        if clash:
            dupes.append((name, addr, clash))
        else:
            clear.append(row)
            prepared.append((ct, cs, TOWN))

    print('clear additions: %d | possible duplicates of an existing record: %d'
          % (len(clear), len(dupes)))
    for row in clear:
        print('  +', row.get('type'), '|', row.get('name'), '|', (row.get('address') or '')[:55])
    print('--- held back as likely already listed:')
    for n, a, area in dupes:
        print('  =', n, '|', a[:45], '| looks like a record in', area)

    if not do_import or not clear:
        return
    next_id = max(int(r['id'].split('-')[1]) for r in records) + 1
    for row in clear:
        name = (row.get('name') or '').strip()
        addr = (row.get('address') or '').strip()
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
            'source_note': None, 'source_url': REGISTRY,
            'verified_at': '2026-12-15', 'source': REGISTRY,
            'id': 'fd-%04d' % next_id, 'page_url': None, 'phone_source': None,
            'claimed_at': None, 'claimed_role': None,
        })
        next_id += 1
    json.dump(store, open(STORE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('store written, %d records' % len(records))


if __name__ == '__main__':
    main()
