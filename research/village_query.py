#!/usr/bin/env python3
"""Ask the registry for each Dairut village by name, across every clinic type.

A facility in a village is often named after it, so this reaches places an address-only
prefix sweep would need thousands of queries to find. Paced, and an empty answer is
re-asked twice before it is believed — the API answers 200 with an empty list when it is
throttling.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request

API = 'https://www.ems.org.eg/api/inquiry/clinic'
UA = ('Mozilla/5.0 (compatible; FindTabibi/1.0; '
      '+https://findtabibi.github.io/findtabibi/)')
TYPES = ['عيادة خاصة', 'عيادات تخصصية', 'مستشفى', 'مركز تخصصي', 'دار النقاهة',
         'معامل تحليل', 'معمل تحاليل (خاص)']
HERE = os.path.dirname(os.path.abspath(__file__))


def query(gov, ctype, name):
    params = {'governorate': gov, 'clinicType': ctype, 'name': name}
    req = urllib.request.Request(API + '?' + urllib.parse.urlencode(params),
                                 headers={'User-Agent': UA, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.load(resp).get('data') or []


def main():
    with open(os.path.join(HERE, 'dairut_villages.json'), encoding='utf-8') as fh:
        villages = json.load(fh)['villages']
    out_path = os.path.join(HERE, 'village_query_assiut.jsonl')
    state_path = os.path.join(HERE, 'village_query_assiut.done.txt')
    done = set()
    if os.path.exists(state_path):
        with open(state_path, encoding='utf-8') as fh:
            done = {l.strip() for l in fh if l.strip()}
    seen = set()
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    calls = 0
    state = open(state_path, 'a', encoding='utf-8')
    with open(out_path, 'a', encoding='utf-8') as out:
        for v in villages:
            for t in TYPES:
                if '%s|%s' % (v, t) in done or calls >= budget:
                    continue
                calls += 1
                rows = None
                for attempt in range(3):
                    try:
                        rows = query('اسيوط', t, v)
                    except Exception as exc:
                        print('ERR', v, t, exc, file=sys.stderr)
                        rows = None
                    if rows:
                        break
                    time.sleep(1.2 + attempt)
                for row in rows or []:
                    key = ((row.get('NAME') or '').strip(),
                           (row.get('CLINIC_DETAILS') or '').strip())
                    if key in seen:
                        continue
                    seen.add(key)
                    out.write(json.dumps({
                        'village_query': v,
                        'type': (row.get('CLINIC_TYPE') or '').strip(),
                        'name': key[0], 'address': key[1],
                        'gov': 'assiut', 'gov_ar': row.get('GOV_NAME') or 'اسيوط',
                    }, ensure_ascii=False) + '\n')
                out.flush()
                state.write('%s|%s\n' % (v, t))
                state.flush()
                time.sleep(0.35)
    state.close()
    print('rows', len(seen))


if __name__ == '__main__':
    main()
