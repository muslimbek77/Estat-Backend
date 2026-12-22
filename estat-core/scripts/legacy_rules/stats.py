import collections, json, sys

d = json.load(open(sys.argv[1], encoding='utf-8'))
rules = d['rules']
out = []
kinds = collections.Counter(r['kind'] for r in rules)
out.append(f'turlar: {dict(kinds)}')
checks = [r for r in rules if r['kind'] == 'check']
ops = collections.Counter(r['spec'].get('op') for r in checks)
out.append(f'op: {dict(ops)}')
out.append(f"each: {sum(1 for r in checks if 'each' in r['spec'])}, when: {sum(1 for r in checks if 'when' in r['spec'])}")
out.append(f"submit (section null): {sum(1 for r in checks if r['section'] is None)}")
dots = [r for r in checks if '…' in json.dumps(r['spec'].get('msg'), ensure_ascii=False)]
out.append(f"xabarda '…': {len(dots)}")
srcs = collections.Counter()
for r in checks:
    s = json.dumps(r['spec'])
    for name in d['sources']:
        if f'"src": "{name}"' in s:
            srcs[name] += 1
    if '"prev_year"' in s:
        srcs['prev_year'] += 1
out.append(f'manbalar: {dict(srcs)}')
out.append('sources: ' + json.dumps(d['sources'], ensure_ascii=False, indent=1))
out.append('\n--- misollar')
seen = set()
for r in checks:
    key = (r['spec'].get('op'), 'each' in r['spec'], 'when' in r['spec'])
    if key in seen:
        continue
    seen.add(key)
    out.append(json.dumps(r, ensure_ascii=False))
out.append("\n--- '…' li xabarlar (10)")
for r in dots[:10]:
    out.append(json.dumps(r, ensure_ascii=False)[:700])
open(sys.argv[2], 'w', encoding='utf-8').write('\n'.join(out))
