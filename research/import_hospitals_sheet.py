#!/usr/bin/env python3
"""Import the hospital/مرافق tab of the owner's workbook into the store, as hospitals.

The owner sent a workbook on 16 Dec; its tab «مستشفيات ومرافق» lists the ministry's published
hospitals for Assiut governorate with a published address and phone per row, the ministry as the
source, and one caveat note per row. Everything here comes from that row: the phone is stored with
the ministry named as where it came from, the note is carried as the owner's note, and no hours,
specialty or fee are invented. The row for الفتح is not a facility ("no hospital name appeared in
the official list used"), so it is not imported; it is a gap in the sheet, not a place.

    python3 research/import_hospitals_sheet.py /downloads/<workbook>.xlsx [--dry-run]
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STORE = os.path.join(ROOT, 'build', 'data', 'data-all.json')

# the markaz name in the sheet -> the area string already used in the store
AREA = {
    'أسيوط': ('اسيوط', 'اسيوط'),
    'ديروط': ('ديروط', 'ديروط'),
    'القوصية': ('القوصية', 'القوصية'),
    'منفلوط': ('منفلوط', 'منفلوط'),
    'أبو تيج': ('أبو تيج', 'أبو تيج'),
    'صدفا': ('صدفا', 'صدفا'),
    'أبنوب': ('أبنوب', 'أبنوب'),
    'الغنايم': ('الغنايم', 'الغنايم'),
    'البداري': ('البداري', 'البداري'),
    'ساحل سليم': ('ساحل سليم', 'ساحل سليم'),
}


def norm(text):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', (text or ''))
    s = re.sub(r'[إأآ]', 'ا', s)
    s = s.replace('ة', 'ه').replace('ى', 'ي')
    return re.sub(r'\s+', ' ', s).strip()


def main():
    path = sys.argv[1]
    dry = '--dry-run' in sys.argv
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb['مستشفيات ومرافق']
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c or '').strip() for c in rows[0]]

    store = json.load(open(STORE, encoding='utf-8'))
    records = store['records']
    have = {(norm(r.get('name_ar')), norm(r.get('addr_ar'))) for r in records}
    next_id = max(int(r['id'].split('-')[1]) for r in records) + 1

    added = skipped = 0
    for row in rows[1:]:
        cells = [('' if c is None else str(c).strip()) for c in row]
        rec = dict(zip(head, cells))
        markaz = rec.get('المركز', '')
        name = rec.get('اسم المستشفى/المرفق', '')
        addr = rec.get('العنوان المنشور', '')
        phone = rec.get('هاتف منشور', '')
        kind = rec.get('نوع المرفق', '')
        source = rec.get('المصدر', '')
        note = rec.get('ملاحظة', '')
        if not name or name in ('—', '-') or 'لم يظهر' in name:
            skipped += 1
            print('  skip (not a facility):', markaz, '|', name[:60])
            continue
        area_ar, area_en = AREA.get(markaz, (markaz, markaz))
        if (norm(name), norm(addr)) in have:
            skipped += 1
            print('  skip (already in store):', name)
            continue
        have.add((norm(name), norm(addr)))
        phones = [re.sub(r'[^\d+]', '', phone)] if re.search(r'\d{6,}', phone) else []
        records.append({
            'name_ar': name, 'addr_ar': addr, 'addr_display': None,
            'gov': 'assiut', 'gov_ar': 'أسيوط', 'gov_en': 'Assiut',
            'area_ar': area_ar, 'area_en': area_en,
            'lat': 27.1809, 'lng': 31.1837, 'exact_area': True,
            'cat': 'general', 'spec': 'hospital',
            'doctor_ar': None, 'degree': None,
            'phones': phones, 'hours': None, 'price': None, 'photos': [],
            'hours_text': None, 'owner_hours': False,
            'registry_spec': None, 'facility_type_pub': kind or None, 'registry_name': None, 'fee_text': None,
            'imported': False, 'owner_added': True,
            'source_name': source or None,
            'source_note': note or None,
            'source_url': None,
            'verified_at': '2026-12-16', 'source': source or None,
            'id': 'fd-%04d' % next_id, 'page_url': None,
            'phone_source': ('%s (ملف صاحب الدليل)' % source) if phones and source else None,
            'claimed_at': None, 'claimed_role': None,
        })
        next_id += 1
        added += 1
        print('  +', area_ar, '|', name, '|', addr[:40], '|', phone or '-')

    print('added %d, skipped %d' % (added, skipped))
    if dry or not added:
        return
    json.dump(store, open(STORE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('store written, %d records' % len(records))


if __name__ == '__main__':
    main()
