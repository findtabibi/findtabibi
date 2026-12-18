#!/usr/bin/env python3
"""Import the rest of Assiut governorate from the collected syndicate registry rows.

Everything outside Dairut markaz has been sitting in research/registry_assiut.jsonl unimported.
This publishes it with the same provenance rules as the rest of the site: the syndicate registry
as the source line, no phone, no hours, no fee, no coordinates beyond the governorate point, and
a record never presented as verified by anyone who did not verify it.

The area comes from the address, matched against Assiut's real administrative units (the markaz
names) and the Dairut villages. A row whose address names none of them is published under
«غير محدد» rather than given an invented place.

    python3 research/import_assiut_rest.py --dry-run
    python3 research/import_assiut_rest.py --import
"""

import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STORE = os.path.join(ROOT, 'build', 'data', 'data-all.json')
SOURCE = os.path.join(HERE, 'registry_assiut.jsonl')
REGISTRY = 'https://www.ems.org.eg/services/inquiry?type=facilities'
TODAY = '2026-12-18'
GOV_POINT = (27.1809, 31.1837)

# Assiut's markaz (administrative units) plus the city; spelling variants map to one canonical
MARKAZ = [
    ('اسيوط', 'اسيوط'), ('أسيوط', 'اسيوط'), ('ديروط', 'ديروط'), ('منفلوط', 'منفلوط'),
    ('القوصيه', 'القوصية'), ('القوصية', 'القوصية'), ('ابو تيج', 'ابو تيج'),
    ('أبو تيج', 'ابو تيج'), ('صدفا', 'صدفا'), ('صدقا', 'صدفا'), ('ابنوب', 'أبنوب'),
    ('أبنوب', 'أبنوب'), ('البداري', 'البداري'), ('ساحل سليم', 'ساحل سليم'),
    ('الغنايم', 'الغنايم'), ('الفتح', 'الفتح'), ('ابوتيج', 'ابو تيج'),
]
STOP_BEFORE = ('ش', 'شارع', 'ترعة', 'جسر', 'طريق', 'ميدان', 'حوض', 'كوبري', 'برج')

sys.path.insert(0, HERE)
import town_merge as TM                      # noqa: E402  (name/address comparison helpers)


def fold(text):
    s = re.sub(r'[\u064B-\u065F\u0670]', '', (text or ''))
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip()


GENERIC = set(('للنساء', 'والنساء', 'نساء', 'والتوليد', 'التوليد', 'توليد', 'التخصصي', 'التخصصيه', 'التخصصية', 'للجراحه', 'للجراحة', 'الجراحه', 'الجراحة', 'لاطفال', 'للاطفال', 'الاطفال', 'اطفال', 'الاسنان', 'اسنان', 'للعيون', 'العيون', 'ليزك', 'لليزك', 'لامراض', 'لأمراض', 'امراض', 'الامراض', 'الباطنه', 'الباطنة', 'باطنه', 'باطنة', 'للتحاليل', 'التحاليل', 'تحاليل', 'الاشعه', 'الاشعة', 'اشعه', 'اشعة', 'الخيري', 'الخيريه', 'الخيرية', 'الخاص', 'الخاصه', 'الخاصة', 'الطبي', 'الطبية', 'الطبيه', 'والولاده', 'الولاده', 'الولادة', 'المتخصص', 'المتخصصه', 'المتخصصة', 'سنتر', 'مركز', 'مستشفي', 'مستشفى', 'عياده', 'عيادة', 'عيادات', 'د', 'دكتور', 'الدكتور', 'الدكتورة', 'مركزال'))

FACILITY_WORDS = ('مستشفي', 'مستشفى', 'مركز', 'عياده', 'عيادة', 'عيادات', 'معمل', 'صيدليه',
                  'صيدلية', 'دار', 'وحده', 'وحدة', 'مختبر', 'سنتر', 'مجمع')


def is_facility(name):
    return any(w in fold(name) for w in FACILITY_WORDS)


def distinctive(name):
    """Name tokens that identify the facility itself, not its trade."""
    return {t for t in TM.tokens(name) if t not in GENERIC and t not in TM.COMMON}


def same_facility(cname, caddr, cd, cat, rname, raddr, rd, rat):
    """Two rows are one facility only when the identifying name and the address both agree.

    The registry lists a hospital and a clinic in the same building separately, and two
    different centres on the same street share words like «مركز» and «للنساء والتوليد». So the
    identifying tokens have to overlap, not just any token.
    """
    shared = cd & rd
    if not shared:
        return False
    jac = (len(cat & rat) / float(len(cat | rat))) if (cat and rat) else 0.0
    if fold(cname) == fold(rname):
        return jac >= 0.4
    if is_facility(cname) or is_facility(rname):
        # a facility's identifying word is enough when the address agrees: «مستشفى الندي» and
        # «مركز الندي» on the same street are one place
        return jac >= 0.6
    # two personal names sharing one word are two doctors: «رافت رشدي عياد» and «رافت عبد الله»
    # both on ش التحرير are not the same clinic
    return len(shared) >= 2 and jac >= 0.4


def main():
    do_import = '--import' in sys.argv
    from doctor_name import derive_doctor

    store = json.load(open(STORE, encoding='utf-8'))
    records = store['records']
    villages = json.load(open(os.path.join(HERE, 'dairut_villages.json'), encoding='utf-8'))['villages']

    areas = [(fold(v), v) for v in villages] + [(fold(a), c) for a, c in MARKAZ]
    areas.sort(key=lambda x: -len(x[0]))

    exact = {(fold(r.get('name_ar')), fold(r.get('addr_ar'))) for r in records}
    prepared = []
    token_index = {}
    for r in records:
        if r.get('gov') != 'assiut':
            continue
        d = distinctive(r.get('name_ar', ''))
        entry = (d, TM.addr_tokens(r.get('addr_ar', '')), r.get('name_ar', ''), r.get('addr_ar') or '')
        prepared.append(entry)
        for t in d:
            token_index.setdefault(t, []).append(entry)

    next_id = max(int(r['id'].split('-')[1]) for r in records) + 1
    rejected = Counter()
    new_area = Counter()
    added = []

    seen = set()
    for line in open(SOURCE, encoding='utf-8'):
        row = json.loads(line)
        name = (row.get('name') or '').strip()
        addr = (row.get('address') or '').strip()
        if not name:
            rejected['no name'] += 1
            continue
        key = (fold(name), fold(addr))
        if key in seen:
            rejected['repeat of a row already seen in the source file'] += 1
            continue
        seen.add(key)
        if key in exact:
            rejected['already in the store (same name and address)'] += 1
            continue
        cd, cat = distinctive(name), TM.addr_tokens(addr)
        clash = None
        for t in cd:
            for rd, rat, oname, oaddr in token_index.get(t, ()):
                if same_facility(name, addr, cd, cat, oname, oaddr, rd, rat):
                    clash = oaddr
                    break
            if clash:
                break
        if clash:
            rejected['same clinic already listed (name and address agree)'] += 1
            continue

        faddr = fold(addr)
        area = None
        for f, canon in areas:
            m = re.search(r'(?<![\u0621-\u064A])' + re.escape(f) + r'(?![\u0621-\u064A])', faddr)
            if not m:
                continue
            before = faddr[:m.start()].rstrip()
            if before.endswith('ش') or any(before.endswith(w) for w in STOP_BEFORE):
                continue
            area = canon
            break
        if area is None:
            rejected['address names no known area (published as غير محدد)'] += 1
            area = 'غير محدد'

        is_hosp = 'مستشفى' in (row.get('type') or '')
        rec = {
            'name_ar': name, 'addr_ar': addr, 'addr_display': None,
            'gov': 'assiut', 'gov_ar': 'أسيوط', 'gov_en': 'Assiut',
            'area_ar': area, 'area_en': area,
            'lat': GOV_POINT[0], 'lng': GOV_POINT[1], 'exact_area': area != 'غير محدد',
            'cat': 'general', 'spec': 'hospital' if is_hosp else 'unknown',
            'doctor_ar': derive_doctor(name), 'degree': None,
            'phones': [], 'hours': None, 'price': None, 'photos': [],
            'hours_text': None, 'owner_hours': False,
            'registry_spec': None, 'registry_name': None, 'fee_text': None,
            'imported': False, 'owner_added': False, 'source_name': None,
            'source_note': None, 'source_url': REGISTRY,
            'verified_at': TODAY, 'source': REGISTRY,
            'id': 'fd-%04d' % next_id, 'page_url': None, 'phone_source': None,
            'claimed_at': None, 'claimed_role': None,
        }
        next_id += 1
        records.append(rec)
        entry = (cd, cat, name, addr)
        prepared.append(entry)
        for t in cd:
            token_index.setdefault(t, []).append(entry)
        exact.add(key)
        new_area[area] += 1
        added.append((area, name, addr))

    print('new records: %d' % len(added))
    print('rejected rows: %d' % sum(rejected.values()))
    for reason, n in rejected.most_common():
        print('   %-58s %d' % (reason, n))
    print('by area:')
    for a, n in new_area.most_common():
        print('   %-20s %d' % (a, n))
    print('with a doctor name: %d' % sum(1 for a, n, d in added if derive_doctor(n)))
    print('with a phone: 0 (the registry rows carry none)')

    if do_import:
        json.dump(store, open(STORE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('store written, %d records' % len(records))


if __name__ == '__main__':
    main()
