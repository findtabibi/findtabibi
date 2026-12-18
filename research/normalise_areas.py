#!/usr/bin/env python3
"""One town is one area: merge spelling variants, and read the area out of the address.

Two faults the owner found on the live site:
- زفتي and زفتى were two dropdown entries for one town, so picking either showed half of it;
- a record whose area field was empty never appeared under any area filter, even when its
  address named the area.

This script rewrites the store's area field only. It never invents a place: the canonical
spelling is the one the store already uses most often in that governorate, and an address only
supplies an area when it names one that governorate already has.

    python3 research/normalise_areas.py            # report only
    python3 research/normalise_areas.py --import   # write
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STORE = os.path.join(ROOT, 'build', 'data', 'data-all.json')
EMPTY = ('', 'غير محدد', 'غير معروف', 'غير مذكور')
# an area named after a street, canal or square is that street, not the area
STOP_BEFORE = ('ش', 'شارع', 'ترعة', 'جسر', 'طريق', 'ميدان', 'حوض', 'كوبري', 'برج')


def fold(text):
    s = re.sub(r'[\u064B-\u065F\u0670]', '', (text or ''))
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip()


def main():
    do_import = '--import' in sys.argv
    store = json.load(open(STORE, encoding='utf-8'))
    records = store['records']

    # 1) canonical spelling per (governorate, folded area)
    fam = defaultdict(Counter)
    for r in records:
        a = (r.get('area_ar') or '').strip()
        if a in EMPTY:
            continue
        fam[(r['gov'], fold(a))][a] += 1
    canon = {}
    merged = []
    for (gov, f), counts in fam.items():
        best = counts.most_common(1)[0][0]
        canon[(gov, f)] = best
        if len(counts) > 1:
            merged.append((gov, best, dict(counts)))
    changed_spelling = 0
    for r in records:
        a = (r.get('area_ar') or '').strip()
        if a in EMPTY:
            continue
        best = canon.get((r['gov'], fold(a)))
        if best and best != a:
            r['area_ar'] = best
            r['area_en'] = best
            changed_spelling += 1

    # 2) read the area out of the address when the field is empty
    # only real areas can be read out of an address: not a street, not the governorate's own
    # name, and not a name the store uses once or twice (those are import debris like «ش يسري راغب»)
    JUNK = ('ش ', 'شارع', 'برج', 'عماره', 'عمارة', 'مول', 'سنتر', 'تقسيم', 'ميدان', 'طريق', 'محافظه', 'محافظة')
    gov_ar = {}
    for r in records:
        gov_ar.setdefault(r['gov'], fold(r.get('gov_ar')))
    known = defaultdict(list)
    for (gov, f), best in canon.items():
        if len(f) < 4:
            continue
        if any(w in f for w in JUNK) or f.startswith('ش ') or f == gov_ar.get(gov):
            continue
        if sum(fam[(gov, f)].values()) < 3:
            continue
        known[gov].append((f, best))
    for gov in known:
        known[gov].sort(key=lambda x: -len(x[0]))

    derived = Counter()
    for r in records:
        if (r.get('area_ar') or '').strip() not in EMPTY:
            continue
        addr = fold(r.get('addr_ar'))
        if not addr:
            continue
        for f, best in known.get(r['gov'], ()):
            m = re.search(r'(?<![\u0621-\u064A])' + re.escape(f) + r'(?![\u0621-\u064A])', addr)
            if not m:
                continue
            before = addr[:m.start()].rstrip()
            if before.endswith('ش') or any(before.endswith(w) for w in STOP_BEFORE):
                continue
            r['area_ar'] = best
            r['area_en'] = best
            r['exact_area'] = True
            derived[(r['gov'], best)] += 1
            break

    merges = []
    for gov, best, counts in merged:
        for variant in counts:
            if variant != best:
                merges.append({'gov': gov, 'variant': variant, 'canonical': best})
    json.dump(merges, open(os.path.join(HERE, 'area_merges.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('area spellings merged: %d groups, %d records re-spelled' % (len(merged), changed_spelling))
    for gov, best, counts in sorted(merged, key=lambda x: -sum(x[2].values())):
        print('   %-12s -> %s  %s' % (gov, best, counts))
    print('areas read from the address: %d records' % sum(derived.values()))
    for (gov, area), n in derived.most_common(15):
        print('   %-12s %-22s %d' % (gov, area, n))

    if do_import:
        json.dump(store, open(STORE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('store written, %d records' % len(records))


if __name__ == '__main__':
    main()
