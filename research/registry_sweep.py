#!/usr/bin/env python3
"""Enumerate the Egyptian Medical Syndicate's public facility registry for one governorate.

The endpoint returns at most 19 rows per query, so a single query per governorate cannot
see the whole list. This walks name prefixes and, whenever a prefix comes back at the cap,
expands it one letter deeper. Every row is written to a JSONL file, deduplicated by
(clinic type, name, details).

Public endpoint, no login, one request at a time with a pause between them. Read-only.

    python3 research/registry_sweep.py assiut اسيوط out.jsonl [max_requests]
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
TYPES = ['عيادة خاصة', 'عيادات تخصصية', 'مستشفى', 'مركز تخصصي']
LETTERS = list('ابتثجحخدذرزسشصضطظعغفقكلمنهوي') + ['أ', 'إ', 'آ', 'ة', 'ى']
CAP = 19


def query(governorate, clinic_type, name):
    params = {'governorate': governorate, 'clinicType': clinic_type}
    if name:
        params['name'] = name
    url = API + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=25) as resp:
        payload = json.load(resp)
    return payload.get('data') or []


def main():
    gov_code, gov_ar, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    budget = int(sys.argv[4]) if len(sys.argv) > 4 else 400

    state_path = out_path.replace('.jsonl', '.done.txt')
    queue_path = out_path.replace('.jsonl', '.queue.txt')
    done = set()
    if os.path.exists(state_path):
        with open(state_path, encoding='utf-8') as fh:
            done = {line.strip() for line in fh if line.strip()}

    seen = set()
    requests = 0
    written = 0
    queue = [(t, p) for t in TYPES for p in LETTERS if '%s|%s' % (t, p) not in done]
    if os.path.exists(queue_path):
        with open(queue_path, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line or '|' not in line:
                    continue
                t, p = line.split('|', 1)
                if line not in done and (t, p) not in queue:
                    queue.append((t, p))
    out = open(out_path, 'a', encoding='utf-8')
    state = open(state_path, 'a', encoding='utf-8')

    while queue and requests < budget:
        clinic_type, prefix = queue.pop(0)
        rows = None
        # long prefixes rarely hold anything; one re-ask is enough there, three for short ones
        tries = 3 if len(prefix) <= 2 else 1
        for attempt in range(tries):
            try:
                rows = query(gov_ar, clinic_type, prefix)
            except Exception as exc:                 # network hiccup: skip, do not retry-loop
                print('ERR', clinic_type, prefix, exc, file=sys.stderr)
                rows = None
            requests += 1
            if rows:
                break
            # The API answers 200 with an empty list when it is throttling, so an empty
            # result is unknown, not zero. Re-ask before believing it.
            time.sleep(1.5 + attempt)
        if rows is None:
            continue
        state.write('%s|%s\n' % (clinic_type, prefix))
        state.flush()
        for row in rows:
            key = (row.get('CLINIC_TYPE'), (row.get('NAME') or '').strip(),
                   (row.get('CLINIC_DETAILS') or '').strip())
            if key in seen:
                continue
            seen.add(key)
            rec = {'gov': gov_code, 'gov_ar': row.get('GOV_NAME') or gov_ar,
                   'type': (row.get('CLINIC_TYPE') or '').strip(),
                   'name': (row.get('NAME') or '').strip(),
                   'address': (row.get('CLINIC_DETAILS') or '').strip()}
            out.write(json.dumps(rec, ensure_ascii=False) + '\n')
            written += 1
        if len(rows) >= CAP and len(prefix) < 4:
            for ch in LETTERS:
                if '%s|%s' % (clinic_type, prefix + ch) not in done:
                    queue.append((clinic_type, prefix + ch))
        time.sleep(0.35)
        if requests % 25 == 0:
            out.flush()
            print('requests', requests, 'rows', written, 'queued', len(queue), flush=True)

    out.close()
    state.close()
    with open(queue_path, 'w', encoding='utf-8') as fh:
        for t, p in queue:
            fh.write('%s|%s\n' % (t, p))
    print('done: requests', requests, 'rows', written, 'still queued', len(queue))


if __name__ == '__main__':
    main()
