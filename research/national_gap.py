#!/usr/bin/env python3
"""Sample the syndicate registry per governorate and report what we do not have.

A bounded probe, not a full sweep: a few name prefixes per governorate, clinics only,
compared against the records already on the site. It answers "are our numbers an
undercount, and where" without pretending to be the full enumeration.

    python3 research/national_gap.py [prefixes] [types]
"""
import json, os, sys, time, urllib.parse, urllib.request

API='https://www.ems.org.eg/api/inquiry/clinic'
UA='Mozilla/5.0 (compatible; FindTabibi/1.0; +https://findtabibi.github.io/findtabibi/)'
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)

def query(gov_ar, ctype, name):
    p={'governorate':gov_ar,'clinicType':ctype}
    if name: p['name']=name
    req=urllib.request.Request(API+'?'+urllib.parse.urlencode(p),
        headers={'User-Agent':UA,'Accept':'application/json'})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r).get('data') or []

def main():
    prefixes = sys.argv[1].split(',') if len(sys.argv)>1 else ['ا','م','ع']
    types = sys.argv[2].split('|') if len(sys.argv)>2 else ['عيادة خاصة','عيادات تخصصية']
    recs = json.load(open(os.path.join(ROOT,'data-all.json'),encoding='utf-8'))['records']
    have = {}
    for r in recs:
        have.setdefault(r['gov'],set()).add((r.get('name_ar') or '').strip())
    gov_ar = {}
    for r in recs:
        gov_ar.setdefault(r['gov'], r.get('gov_ar') or r['gov'])
    out=[]
    for code, ar in gov_ar.items():
        found={}; queries=0
        for t in types:
            for pre in prefixes:
                try: rows=query(ar,t,pre)
                except Exception as e:
                    print('ERR',code,pre,e,file=sys.stderr); continue
                queries+=1
                for row in rows:
                    n=(row.get('NAME') or '').strip()
                    if n and n not in found: found[n]=(row.get('CLINIC_TYPE') or '').strip()
                time.sleep(0.3)
        new=[n for n in found if n not in have.get(code,set())]
        out.append({'gov':code,'gov_ar':ar,'queries':queries,'seen':len(found),'new':len(new)})
        print('%-14s queries %2d  seen %3d  new %3d' % (code,queries,len(found),len(new)), flush=True)
    json.dump(out, open(os.path.join(HERE,'national_gap.json'),'w',encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('TOTAL new in sample:', sum(o['new'] for o in out))

if __name__=='__main__': main()
