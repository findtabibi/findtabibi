#!/usr/bin/env python3
"""FindTabibi static site builder.

The whole site is generated from one data store: build/data/data-all.json.
Nothing else is a source. Edit records there, re-run this, commit.

Usage, from the repository root:

    python3 build/build.py

    OUT_DIR=/tmp/preview BASE_URL='http://localhost:8000' python3 build/build.py

Environment:
    OUT_DIR   where to write the site (default: the repository root)
    BASE_URL  absolute site URL used in canonical links, the sitemap and robots.txt
              (default: https://findtabibi.github.io/findtabibi)

Writes: index.html, data.json, data-<gov>.json (27), data-cg.json, data-all.json,
gov/<gov>.html (27), areas/<slug>.html (one per area), sitemap.xml, robots.txt,
terms.html, privacy.html, the Google verification file and fonts/.

Record fields consumed: name_ar, addr_ar, addr_display, gov, gov_ar, gov_en,
area_ar, area_en, spec, doctor_ar, phones, verified_at, source, id.
"""

import html
import json
import os
import re
import shutil
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, 'data', 'data-all.json')
TPL = os.path.join(HERE, 'templates')
STATIC = os.path.join(HERE, 'static')

OUT = os.environ.get('OUT_DIR') or os.path.dirname(HERE)
BASE = (os.environ.get('BASE_URL') or 'https://findtabibi.github.io/findtabibi').rstrip('/')

UNSPECIFIED = 'غير محدد'
AR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو',
             'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']

DEFAULT_SOURCE = 'https://www.ems.org.eg/services/inquiry?type=facilities'


def arabic_date(iso):
    """2026-12-15 -> 15 ديسمبر 2026"""
    y, m, d = iso.split('-')[:3]
    return '%d %s %s' % (int(d), AR_MONTHS[int(m) - 1], y)


def slug(text):
    """Area name -> filename stem. Runs of anything non-word become one dash."""
    s = re.sub(r'[^\w\u0621-\u064A0-9]+', '-', text, flags=re.U)
    return s.strip('-')


def esc(text):
    """Escape a data value for HTML. Only the characters that change meaning; quotes stay
    as published, and the map link keeps its own unescaped &."""
    return html.escape(text or '')


def jdump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def write(path, text):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full) or OUT, exist_ok=True)
    with open(full, 'w', encoding='utf-8') as fh:
        fh.write(text)


def gov_order():
    """Display order for governorate lists, kept in build/gov_order.txt.

    It is not a ranking: the order was set on the live site and is preserved here so a
    rebuild does not reshuffle every governorate page, the dropdown and the sitemap.
    Edit the file to change the order.
    """
    with open(os.path.join(HERE, 'gov_order.txt'), encoding='utf-8') as fh:
        return [line.strip() for line in fh if line.strip()]


def read_tpl(name):
    with open(os.path.join(TPL, name), encoding='utf-8') as fh:
        return fh.read()


def fill(template, tokens):
    out = template
    for key, value in tokens.items():
        out = out.replace('{{%s}}' % key, value)
    left = re.findall(r'\{\{[A-Z_]+\}\}', out)
    if left:
        raise SystemExit('unfilled template tokens: %s' % ', '.join(sorted(set(left))))
    return out


def count_phrase(rows):
    """'3 عيادات خاصة ومستشفى' — clinics first, hospitals named separately."""
    clinics = sum(1 for r in rows if (r.get('spec') or '') != 'hospital')
    hospitals = len(rows) - clinics
    if not hospitals:
        return '%d عيادة خاصة' % clinics
    if not clinics:
        return '%d مستشفى' % hospitals
    return '%d عيادة خاصة و%d مستشفى' % (clinics, hospitals)


def source_line(rec, date_ar):
    """The one line that credits where a record came from.

    Owner-supplied rows credit the owner first and mention the registry only when the row
    really is in it. Imported rows name their published source. Everything else is the
    syndicate registry.
    """
    if rec.get('owner_added'):
        line = 'بمعرفة صاحب الدليل'
        if rec.get('merged'):
            line += ' · ومسجلة كذلك في سجل النقابة'
        return line
    if rec.get('imported'):
        return 'من مصدر منشور · %s' % (rec.get('source_name') or '').strip()
    return 'مأخوذ من السجل المنشور · %s' % date_ar


def name_key(rec):
    """Same person, same key: normalised name inside one governorate."""
    s = re.sub(r'[\u064B-\u0652\u0640]', '', rec.get('name_ar') or '')
    s = re.sub(r'[إأآ]', 'ا', s).replace('ة', 'ه').replace('ى', 'ي')
    s = re.sub(r'[^\u0621-\u064A0-9 ]', ' ', s)
    return (rec.get('gov') or '', re.sub(r'\s+', ' ', s).strip())


def other_clinics(records):
    """name_key -> the other addresses the same doctor holds, for the «عنوان تاني» line.

    The owner's rule (17 Dec): a doctor with two clinics gets two cards, each one naming the
    other address, so a reader in the next street is not left wondering why the name repeats.
    Only exact normalised names inside one governorate are paired; two different doctors who
    merely share a family name are never joined.
    """
    index = OrderedDict()
    for r in records:
        index.setdefault(name_key(r), []).append(r)
    out = {}
    for key, rows in index.items():
        if len(rows) < 2:
            continue
        for r in rows:
            others = [o for o in rows if o is not r and address_line(o) != address_line(r)]
            if others:
                out[id(r)] = others
    return out


def address_line(rec):
    return (rec.get('addr_ar') or rec.get('addr_display') or '').strip()


def qualifier_notes(rec):
    """Short caveats that keep a field from reading as registry-confirmed when it is not.

    A record can carry a specialty that came from a published page or from the directory
    owner while the syndicate registry records a different one, and hours or a phone that
    only the owner supplied. The card in the app shows these; the generated page has to
    show them too, because that page is what a search result lands on.
    """
    notes = []
    if (rec.get('spec_pub') or '').strip():
        notes.append('التخصص كما نشره المصدر: %s' % esc(rec['spec_pub'].strip()))
    if (rec.get('facility_type_pub') or '').strip():
        notes.append('نوع المرفق كما نشره المصدر: %s' % esc(rec['facility_type_pub'].strip()))
    if (rec.get('registry_spec') or '').strip():
        line = 'التخصص المسجل في النقابة: %s' % esc(rec['registry_spec'].strip())
        if (rec.get('registry_name') or '').strip():
            line += ' · الاسم في السجل: %s' % esc(rec['registry_name'].strip())
        notes.append(line)
    if (rec.get('hours_text') or '').strip() and rec.get('owner_hours'):
        notes.append('المواعيد من صاحب الدليل، مش منشورة')
    if (rec.get('phone_source') or '').strip():
        notes.append('التليفون من: %s' % esc(rec['phone_source'].strip()))
    if (rec.get('source_note') or '').strip():
        notes.append('ملاحظة: %s' % esc(rec['source_note'].strip()))
    return notes


def card(rec, date_ar, others=None):
    name = esc(rec.get('name_ar') or '')
    addr = esc(address_line(rec))
    doctor = esc((rec.get('doctor_ar') or '').strip())
    link = '../c/%s.html' % rec.get('id') if rec.get('id') else None
    if link:
        parts = ['<li><span class="nm"><a href="%s">%s</a></span>' % (link, name)]
    else:
        parts = ['<li><span class="nm">%s</span>' % name]
    if doctor:
        parts.append('<span class="ad">الطبيب: %s</span>' % doctor)
    if addr:
        parts.append('<span class="ad">%s</span>' % addr)
    for o in (others or []):
        where = ' — '.join(x for x in ((o.get('area_ar') or '').strip(),
                                       address_line(o)) if x)
        parts.append('<span class="ad" style="display:block;color:#9fd0ff;margin-top:2px">'
                     'نفس الطبيب له عنوان تاني: %s</span>' % esc(where))
    for note in qualifier_notes(rec):
        parts.append('<span class="ad" style="display:block;color:#ffcc3d;margin-top:4px">%s</span>' % note)
    parts.append('<span class="meta">%s</span>' % source_line(rec, date_ar))
    query = ' '.join(x for x in (name, addr, esc(rec.get('gov_ar') or '')) if x)
    parts.append('<a class="ad" href="https://www.google.com/maps/search/?api=1&query=%s"'
                 ' target="_blank" rel="noopener">الموقع</a></li>' % query)
    return ''.join(parts)


def main():
    with open(STORE, encoding='utf-8') as fh:
        store = json.load(fh)

    records = store['records']
    specs = store['specs']
    cats = store['cats']
    gov_points = store['gov_points']

    others_map = other_clinics(records)

    verified_at = max((r.get('verified_at') or '') for r in records)
    date_ar = arabic_date(verified_at)

    gov_counts = Counter(r['gov'] for r in records)
    gov_meta = OrderedDict()
    for r in records:
        gov_meta.setdefault(r['gov'], (r.get('gov_ar') or r['gov'], r.get('gov_en') or r['gov']))
    govs = [{'code': code, 'ar': gov_meta[code][0], 'en': gov_meta[code][1], 'n': gov_counts[code]}
            for code in gov_order() if code in gov_meta]

    # hospitals are a separate category: never folded into clinic counts
    clinic_recs = [r for r in records if (r.get('spec') or '') != 'hospital']
    hospital_recs = [r for r in records if (r.get('spec') or '') == 'hospital']
    by_spec = Counter(r.get('spec') or 'unknown' for r in clinic_recs)
    stats_rich = OrderedDict()
    stats_rich['total'] = len(clinic_recs)
    stats_rich['by_spec'] = OrderedDict((k, by_spec.get(k, 0)) for k in specs)
    stats_rich['cairo'] = gov_counts.get('cairo', 0)
    stats_rich['giza'] = gov_counts.get('giza', 0)

    # area buckets: every (governorate, area) pair that is not the unspecified bucket
    area_order = OrderedDict()
    for r in records:
        area = (r.get('area_ar') or UNSPECIFIED).strip()
        area_known = area not in (UNSPECIFIED, '', 'غير محدد')
        if area == UNSPECIFIED:
            continue
        key = (r['gov'], area)
        area_order.setdefault(key, []).append(r)
    stats_rich['areas'] = len(area_order)
    stats_rich['phones'] = sum(1 for r in clinic_recs if r.get('phones'))
    stats_rich['hospitals'] = len(hospital_recs)

    stats_pub = OrderedDict([('total', len(records)), ('verified_at', verified_at),
                             ('hospitals', len(hospital_recs))])

    # ---------------- data files ----------------
    write('data-all.json', jdump(OrderedDict([
        ('records', records), ('stats', stats_pub), ('specs', specs),
        ('cats', cats), ('gov_points', gov_points)])))

    write('data.json', jdump(OrderedDict([
        ('govs', govs), ('records', records[:24]),
        ('stats', stats_rich), ('specs', specs), ('cats', cats)])))

    for g in govs:
        sub = [r for r in records if r['gov'] == g['code']]
        write('data-%s.json' % g['code'], jdump(OrderedDict([
            ('records', sub), ('stats', OrderedDict([('total', len(sub)), ('verified_at', verified_at)])),
            ('specs', specs), ('cats', cats), ('gov_points', gov_points)])))

    cg = [r for r in records if r['gov'] in ('cairo', 'giza')]
    write('data-cg.json', jdump(OrderedDict([
        ('records', cg), ('stats', OrderedDict([('total', len(cg)), ('verified_at', verified_at)])),
        ('specs', specs), ('cats', cats), ('gov_points', gov_points)])))

    # ---------------- area pages ----------------
    area_rows = []
    for (gov, area), rows in area_order.items():
        area_rows.append((gov, area, len(rows), slug(area), rows))
    for gov, area, n, stem, rows in area_rows:
        gov_ar = gov_meta[gov][0]
        groups = []
        for spec_key in specs:
            spec_recs = sorted((r for r in rows if (r.get('spec') or 'unknown') == spec_key),
                               key=lambda r: r.get('name_ar') or '')
            if not spec_recs:
                continue
            label = specs[spec_key][0]
            groups.append('<li style="background:none;border:0;padding:6px 2px 0">'
                          '<b style="font-size:14px">%s (%d)</b></li>' % (label, len(spec_recs)))
            groups.extend(card(r, date_ar, others_map.get(id(r))) for r in spec_recs)
        clinics_n = sum(1 for r in rows if (r.get('spec') or '') != 'hospital')
        hosp_n = len(rows) - clinics_n
        if hosp_n and not clinics_n:
            heading = 'مستشفى في %s' % area
        elif hosp_n:
            heading = 'عيادات ومستشفيات في %s' % area
        else:
            heading = 'عيادات خاصة في %s' % area
        page = fill(read_tpl('page_area.html'), {
            'TITLE': '%s — %s | FindTabibi' % (heading, gov_ar),
            'DESC': '%s في %s (%s) بعناوينها وتخصصاتها، مأخوذة من سجل المنشآت '
                    'الطبية المنشور بنقابة أطباء مصر.' % (count_phrase(rows), area, gov_ar),
            'CANON': '%s/areas/%s-%s.html' % (BASE, gov, stem),
            'CRUMB': '<a href="../">FindTabibi</a> › %s › %s' % (gov_ar, area),
            'H1': heading,
            'LEAD': '%s في %s — الاسم والعنوان من سجل المنشآت الطبية المنشور بنقابة '
                    'أطباء مصر، ومن مصادر منشورة أخرى (بيانات مستشفيات جامعية وأدلة عيادات '
                    'وروابط خرائط أرسلها صاحب الدليل)، بتاريخ %s. كل عيادة مكتوب تحتها مصدرها.'
                    % (count_phrase(rows), gov_ar, date_ar),
            'CARDS': ''.join(groups),
            'FOOTER': 'الاسم والعنوان من سجل المنشآت الطبية المنشور بنقابة أطباء مصر ومن مصادر '
                      'منشورة أخرى، وكل عيادة مكتوب تحتها مصدرها. التليفون والمواعيد لسه مش '
                      'متحققة، عشان كده مش مكتوبة إلا لو المصدر نفسه نشرها.',
        })
        write('areas/%s-%s.html' % (gov, stem), page)

    # ---------------- one page per clinic ----------------
    # Ten thousand records that only exist inside the single-page app cannot rank for a doctor
    # or a street; each one gets its own static page here, built from the same card data and the
    # same source and caveat lines, so it can never say more than the card says.
    by_area = {}
    for r in records:
        a = (r.get('area_ar') or '').strip()
        key = a if a not in (UNSPECIFIED, '', 'غير محدد') else '__gov__'
        by_area.setdefault((r['gov'], key), []).append(r)
    # one shared stylesheet for the ten thousand clinic pages instead of eleven kilobytes of
    # inline CSS in each of them
    write('c/clinic.css', read_tpl('clinic.css'))
    name_counts = Counter((r['gov'], (r.get('name_ar') or '').strip()) for r in records)
    sample = int(os.environ.get('CLINIC_SAMPLE') or 0)
    made = 0
    for r in records:
        if sample and made >= sample:
            break
        gov = r['gov']
        gov_ar = gov_meta[gov][0]
        area = (r.get('area_ar') or UNSPECIFIED).strip()
        area_known = area not in (UNSPECIFIED, '', 'غير محدد')
        spec_key = r.get('spec') or 'unknown'
        # a record can carry the specialty exactly as its source published it, while spec stays
        # the taxonomy key that groups and filters it (the owner's «طب نفسي وتربية الأبناء»)
        spec_ar = (r.get('spec_label') or '').strip() or specs.get(spec_key, ('',))[0]
        if 'غير مذكور' in spec_ar or spec_ar in ('غير محدد', 'غير معروف'):
            spec_ar = ''          # never print an invented specialty into a title
        is_hosp = spec_key == 'hospital'
        if is_hosp:
            spec_ar = 'مستشفى'
        name = (r.get('name_ar') or '').strip()
        addr = address_line(r)
        place = ('%s، %s' % (area, gov_ar)) if area_known else gov_ar
        title = ' — '.join([name, ('%s في %s' % (spec_ar, place)) if spec_ar else ('في %s' % place)])
        if name_counts[(gov, name)] > 1 and addr:
            # several records share this name in this governorate; the address is the only thing
            # that tells them apart, so it belongs in the title
            title += ' — %s' % addr[:60]
        if r.get('owner_added'):
            # the owner gave this one, so the page must not call it a published source
            desc_tail = 'الاسم والعنوان بمعرفة صاحب الدليل، وكل بيان على الصفحة مكتوب مصدره.'
        else:
            desc_tail = 'الاسم والعنوان من المصدر المنشور، وكل بيان على الصفحة مكتوب مصدره.'
        desc = '%s%s. %s' % (
            place, (' — ' + addr) if addr else '', desc_tail)
        facts = []
        if r.get('doctor_ar'):
            facts.append('<dt>الطبيب</dt><dd>%s</dd>' % esc(r['doctor_ar']))
        if addr:
            facts.append('<dt>العنوان</dt><dd>%s</dd>' % esc(addr))
        if area_known:
            facts.append('<dt>المنطقة</dt><dd><a href="../areas/%s-%s.html">%s</a>، %s</dd>' % (
                gov, slug(area), esc(area), esc(gov_ar)))
        else:
            # no area page exists for «غير محدد»; point at the governorate and say why
            facts.append('<dt>المنطقة</dt><dd>غير محددة في المصدر — '
                         '<a href="../gov/%s.html">%s</a></dd>' % (gov, esc(gov_ar)))
        if spec_ar:
            facts.append('<dt>%s</dt><dd>%s</dd>' % ('النوع' if is_hosp else 'التخصص', esc(spec_ar)))
        if r.get('phones'):
            facts.append('<dt>التليفون</dt><dd>%s</dd>' % esc(' / '.join(r['phones'])))
        if (r.get('hours_text') or '').strip():
            facts.append('<dt>المواعيد</dt><dd>%s</dd>' % esc(r['hours_text']))
        if (r.get('fee_text') or '').strip():
            facts.append('<dt>الكشف</dt><dd>%s</dd>' % esc(r['fee_text']))
        notes = ''.join('<span class="note">%s</span>' % n for n in qualifier_notes(r))
        query = ' '.join(x for x in (name, addr, gov_ar) if x)
        map_link = ('<a class="cta2" href="https://www.google.com/maps/search/?api=1&query=%s"'
                    ' target="_blank" rel="noopener">الموقع على الخريطة</a>' % query)
        near = [o for o in by_area[(gov, area if area_known else '__gov__')] if o is not r][:8]
        nearby = ''.join(card(o, date_ar) for o in near) or '<li>لا توجد عيادات أخرى مسجلة في هذه المنطقة بعد.</li>'
        ld = {'@context': 'https://schema.org',
              '@type': 'MedicalClinic' if spec_key == 'hospital' else 'MedicalClinic',
              'name': name,
              'address': {'@type': 'PostalAddress', 'streetAddress': addr,
                          'addressLocality': area, 'addressRegion': gov_ar, 'addressCountry': 'EG'},
              'url': '%s/c/%s.html' % (BASE, r['id'])}
        if r.get('phones'):
            ld['telephone'] = r['phones'][0]
        if spec_ar:
            ld['medicalSpecialty'] = spec_ar
        page = fill(read_tpl('page_clinic.html'), {
            'TITLE': '%s | FindTabibi' % title,
            'DESC': desc,
            'CANON': '%s/c/%s.html' % (BASE, r['id']),
            'CRUMB': ('<a href="../">FindTabibi</a> › <a href="../gov/%s.html">%s</a> › '
                      '<a href="../areas/%s-%s.html">%s</a>' % (gov, esc(gov_ar), gov, slug(area), esc(area))
                      if area_known else
                      '<a href="../">FindTabibi</a> › <a href="../gov/%s.html">%s</a>' % (gov, esc(gov_ar))),
            'H1': esc(name),
            'LEAD': esc(desc),
            'FACTS': ''.join(facts),
            'SOURCE': source_line(r, date_ar),
            'NOTES': notes,
            'MAP': map_link,
            'AREA': esc(area if area_known else gov_ar),
            'NEARBY': nearby,
            'JSONLD': json.dumps(ld, ensure_ascii=False),
            'FOOTER': 'الاسم والعنوان من سجل المنشآت الطبية المنشور بنقابة أطباء مصر ومن مصادر '
                      'منشورة أخرى، وكل عيادة مكتوب تحتها مصدرها. التليفون والمواعيد لسه مش '
                      'متحققة، عشان كده مش مكتوبة إلا لو المصدر نفسه نشرها.',
        })
        write('c/%s.html' % r['id'], page)
        made += 1
    print('clinic pages written: %d' % made)

    # ---------------- governorate pages ----------------
    for g in govs:
        code, gov_ar, n = g['code'], g['ar'], g['n']
        sub = [r for r in records if r['gov'] == code]
        gov_spec = Counter(r.get('spec') or 'unknown' for r in sub
                           if (r.get('spec') or '') != 'hospital')
        spec_rows = ''.join(
            '<tr><th>%s</th><td>%d</td></tr>' % (specs[k][0], gov_spec.get(k, 0))
            for k in specs if gov_spec.get(k, 0))
        gov_areas = [(area, len(rows), rows) for (gv, area), rows in area_order.items() if gv == code]
        first_seen = {}
        for i, r in enumerate(sub):
            first_seen.setdefault((r.get('area_ar') or UNSPECIFIED).strip(), i)
        gov_areas.sort(key=lambda t: (-t[1], first_seen.get(t[0], 0)))
        gov_hosp = [r for r in sub if (r.get('spec') or '') == 'hospital']
        hospitals_html = ''
        if gov_hosp:
            names = ' · '.join(esc(r.get('name_ar') or '') for r in gov_hosp)
            hospitals_html = ('<h2>المستشفيات في %s</h2>\n<p class="lead">%d مستشفى من سجل '
                              'المنشآت الطبية: %s</p>\n' % (gov_ar, len(gov_hosp), names))
        chips = ' '.join('<a class="chip" href="../areas/%s-%s.html">%s <b>%d</b></a>'
                         % (code, slug(area), area, cnt) for area, cnt, _ in gov_areas)
        page = fill(read_tpl('page_gov.html'), {
            'TITLE': 'عيادات خاصة في %s | FindTabibi' % gov_ar,
            'DESC': 'دليل عيادات خاصة في %s — %d عيادة، الاسم والعنوان مأخوذان من سجل المنشآت '
                    'الطبية المنشور بنقابة أطباء مصر.' % (gov_ar, n),
            'CANON': '%s/gov/%s.html' % (BASE, code),
            'CRUMB': '<a href="../">FindTabibi</a> › %s' % gov_ar,
            'H1': 'عيادات خاصة في %s' % gov_ar,
            'LEAD': '%d عيادة خاصة، الاسم والعنوان مأخوذان من سجل المنشآت الطبية المنشور بنقابة '
                    'أطباء مصر، بتاريخ %s.' % (n, date_ar),
            'SPECHEAD': 'التخصصات في %s' % gov_ar,
            'SPECROWS': spec_rows,
            'CHIPS': chips,
            'HOSPITALS': hospitals_html,
            'FOOTER': 'الاسم والعنوان من سجل المنشآت الطبية المنشور بنقابة أطباء مصر. التليفون '
                      'والمواعيد لسه مش متحققة، عشان كده مش مكتوبة.',
        })
        write('gov/%s.html' % code, page)

    # ---------------- homepage ----------------
    grid_rows = [(gov, area, n, stem) for gov, area, n, stem, _ in area_rows]
    grid_rows.sort(key=lambda t: (-t[2], t[1]))
    areagrid = ' '.join('<a href="areas/%s-%s.html">عيادات %s (%d)</a>' % (gov, stem, area, n)
                        for gov, area, n, stem in grid_rows)
    data_blob = jdump(OrderedDict([
        ('gov_points', gov_points), ('govs', govs),
        ('records', sample_one_per_gov(records)), ('cats', cats), ('specs', specs),
        ('verified_at', verified_at),
        ('source', store.get('source') or DEFAULT_SOURCE),
        ('stats', stats_rich)]))
    write('index.html', fill(read_tpl('index.html'), {'DATA': data_blob, 'AREAGRID': areagrid}))

    # ---------------- sitemap, robots, static ----------------
    urls = ['%s/' % BASE]
    urls += ['%s/gov/%s.html' % (BASE, code) for code in gov_points if code in gov_meta]
    urls += ['%s/areas/%s-%s.html' % (BASE, gov, stem) for gov, area, n, stem in grid_rows]
    # Clinic deep links are NOT in the sitemap. They all serve the same single-page shell and
    # that shell declares one canonical, the site root, so a search engine is told every one of
    # them duplicates the homepage. Listing ten thousand URLs that canonicalise elsewhere spends
    # crawl budget on pages that cannot be indexed and reads as noise. The pages that carry the
    # content, and are indexable, are the governorate and area pages below.
    urls += ['%s/c/%s.html' % (BASE, r['id']) for r in records]
    urls += ['%s/terms.html' % BASE, '%s/privacy.html' % BASE]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sitemap += ['  <url><loc>%s</loc><lastmod>%s</lastmod></url>' % (u, verified_at) for u in urls]
    sitemap.append('</urlset>')
    write('sitemap.xml', '\n'.join(sitemap))

    write('robots.txt', 'User-agent: *\nAllow: /\nSitemap: %s/sitemap.xml\n' % BASE)

    for name in sorted(os.listdir(STATIC)):
        src = os.path.join(STATIC, name)
        dst = os.path.join(OUT, name)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            os.makedirs(OUT, exist_ok=True)
            shutil.copy(src, dst)

    # an old spelling of a merged area keeps its URL, as a redirect to the merged page, so a
    # link someone already has does not dead-end
    merges_path = os.path.join(HERE, '..', 'research', 'area_merges.json')
    stubs = set()
    if os.path.exists(merges_path):
        for m in json.load(open(merges_path, encoding='utf-8')):
            old_name = '%s-%s.html' % (m['gov'], slug(m['variant']))
            new_name = '%s-%s.html' % (m['gov'], slug(m['canonical']))
            if old_name == new_name:
                continue
            write('areas/%s' % old_name,
                  '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
                  '<title>%s</title><link rel="canonical" href="%s">'
                  '<meta http-equiv="refresh" content="0; url=%s">'
                  '<meta name="robots" content="noindex"></head><body>'
                  '<p><a href="%s">%s</a></p></body></html>'
                  % (esc(m['variant']), new_name, new_name, new_name, esc(m['canonical'])))
            stubs.add(old_name)

    # a page the build no longer writes must not survive: a merged area or a removed record
    # would keep serving an old page with old data next to the fresh ones
    keep_areas = {'%s-%s.html' % (gov, stem) for gov, area, n, stem, _ in area_rows} | stubs
    for name in os.listdir(os.path.join(OUT, 'areas')):
        if name.endswith('.html') and name not in keep_areas:
            os.remove(os.path.join(OUT, 'areas', name))
    keep_clinics = {'%s.html' % r['id'] for r in records}
    for name in os.listdir(os.path.join(OUT, 'c')):
        if name.endswith('.html') and name not in keep_clinics:
            os.remove(os.path.join(OUT, 'c', name))

    print('built %d records, %d governorates, %d area pages into %s'
          % (len(records), len(govs), len(area_rows), OUT))


def sample_one_per_gov(records, cap=24):
    """The homepage's first screen: the first record of each governorate, capped."""
    seen = OrderedDict()
    for r in records:
        seen.setdefault(r['gov'], r)
    return list(seen.values())[:cap]


if __name__ == '__main__':
    main()
