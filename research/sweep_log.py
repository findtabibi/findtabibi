#!/usr/bin/env python3
"""Append one line to research/sweep_log.jsonl: when, how far the walk got, how big the store is.

The morning rate question needs real elapsed sweeping time, not a guess, so every chunk logs
before and after. Rate = new Dairut records / hours of sweeping, computed from these lines.
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def snap(tag):
    done = 0
    p = os.path.join(HERE, 'registry_assiut.done.txt')
    if os.path.exists(p):
        done = sum(1 for line in open(p, encoding='utf-8') if line.strip())
    store = json.load(open(os.path.join(ROOT, 'build', 'data', 'data-all.json'), encoding='utf-8'))
    recs = store['records']
    dairut = [r for r in recs if r.get('gov') == 'assiut' and r.get('area_ar') and
              (r.get('area_ar') == 'ديروط' or True) and r.get('gov') == 'assiut']
    town = [r for r in recs if r.get('area_ar') == 'ديروط']
    line = {'ts': time.strftime('%Y-%m-%dT%H:%M:%S'), 'tag': tag, 'prefixes_done': done,
            'store': len(recs), 'town': len(town), 'assiut': len(dairut)}
    with open(os.path.join(HERE, 'sweep_log.jsonl'), 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + '\n')
    print(json.dumps(line, ensure_ascii=False))


if __name__ == '__main__':
    snap(sys.argv[1] if len(sys.argv) > 1 else 'snap')
