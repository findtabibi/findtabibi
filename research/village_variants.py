#!/usr/bin/env python3
"""Ask the registry for the Dairut villages that still hold nothing, using spelling variants.

The registry spells place names inconsistently (ة/ه, ى/ي, a dropped ال, a dropped نزلة/نجع),
and a facility in a village is often named after it. This asks for each variant as a name
prefix, keeps only rows whose address actually mentions the village or one of its variants,
and writes them to a JSONL file for the normal importer.

Paced, one request at a time. An empty answer is re-asked once before it is believed.

    python3 research/village_variants.py [max_requests]
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = 'https://www.ems.org.eg/api/inquiry/clinic'
UA = ('Mozilla/5.0 (compatible; FindTabibi/1.0; '
      '+https://findtabibi.github.io/findtabibi/)')
TYPES = ['عيادة خاصة', 'عيادات تخصصية', 'مركز تخصصي', 'مستشفى']
HERE = os.path.dirname(os.path.abspath(__file__))


def fold(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u065F\u0670]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip()


def variants(village):
    """Prefixes worth asking for: the name, its folded form, and the usual spelling drifts."""
    out = []
    base = village.strip()
    cands = {base}
    cands.add(base.replace('ة', 'ه'))
    cands.add(base.replace('ى', 'ي'))
    cands.add(base.replace('ه', 'ة'))
    cands.add(base.replace('عبد ', 'عبد'))
    cands.add(base.replace('عبدالله', 'عبد الله'))
    if base.startswith('ال') and len(base) > 4:
        cands.add(base[2:])
    else:
        cands.add('ال' + base)
    for c in cands:
        c = c.strip()
        if c and c not in out:
            out.append(c)
    return out


def query(gov, ctype, name):
    params = {'governorate': gov, 'clinicType': ctype, 'name': name}
    req = urllib.request.Request(API + '?' + urllib.parse.urlencode(params),
                                 headers={'User-Agent': UA, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.load(resp).get('data') or []


def main():
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    with open(os.path.join(HERE, 'dairut_villages.json'), encoding='utf-8') as fh:
        villages = [v['name'] if isinstance(v, dict) else v for v in json.load(fh)['villages']]
    with open(os.path.join(HERE, 'dairut_baseline.json'), encoding='utf-8') as fh:
        empty = set(json.load(fh)['empty'])
    targets = [v for v in villages if v in empty]

    out_path = os.path.join(HERE, 'village_variants_assiut.jsonl')
    state_path = os.path.join(HERE, 'village_variants_assiut.done.txt')
    done = set()
    if os.path.exists(state_path):
        with open(state_path, encoding='utf-8') as fh:
            done = {l.strip() for l in fh if l.strip()}

    seen = set()
    if os.path.exists(out_path):
        with open(out_path, encoding='utf-8') as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                seen.add((r.get('name'), r.get('address')))

    calls = 0
    written = 0
    jobs = [(v, var, t) for v in targets for var in variants(v) for t in TYPES]
    state = open(state_path, 'a', encoding='utf-8')
    out = open(out_path, 'a', encoding='utf-8')
    for village, var, ctype in jobs:
        key_job = '%s|%s|%s' % (village, var, ctype)
        if key_job in done:
            continue
        if calls >= budget:
            break
        rows = None
        for attempt in range(2):
            try:
                rows = query('اسيوط', ctype, var)
            except Exception as exc:
                print('ERR', village, var, ctype, exc, file=sys.stderr)
                rows = None
            calls += 1
            if rows:
                break
            time.sleep(0.8 + attempt)
        if rows is None:
            continue
        _ = var
        for row in rows:
            name = (row.get('NAME') or '').strip()
            addr = (row.get('CLINIC_DETAILS') or '').strip()
            # Accept only when the address itself names the village and places it in Dairut.
            # A name match alone is worthless here: «الرياض» is also a street in Assiut city
            # and a common family name, so a looser rule filled the file with the wrong town.
            faddr = fold(addr)
            if fold(village) not in faddr or 'ديروط' not in faddr:
                continue
            k = (name, addr)
            if k in seen:
                continue
            seen.add(k)
            out.write(json.dumps({
                'gov': 'assiut', 'gov_ar': row.get('GOV_NAME') or 'اسيوط',
                'type': (row.get('CLINIC_TYPE') or '').strip(),
                'name': name, 'address': addr, 'village_hint': village,
            }, ensure_ascii=False) + '\n')
            written += 1
        out.flush()
        state.write(key_job + '\n')
        state.flush()
        time.sleep(0.35)
        if calls % 25 == 0:
            print('calls', calls, 'new rows', written, flush=True)
    out.close()
    state.close()
    print('done: calls', calls, 'new rows', written)


if __name__ == '__main__':
    main()
