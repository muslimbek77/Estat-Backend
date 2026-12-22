"""Farqlarni turlarga ajratish: eski JS NaN/Infinity (bo'sh katak yoki 0 ga bo'lish) va boshqalar."""
import json, sys
from pathlib import Path

rules = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))['rules']
per = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
nan_rules, other = [], []
for i, v in per.items():
    if not v['differ']:
        continue
    exs = [e for e in v['examples'] if 'legacy' in e]
    if exs and all(isinstance(e['legacy'], str) and ('NaN' in e['legacy'] or 'Infinity' in e['legacy']) for e in exs):
        nan_rules.append(int(i))
    else:
        other.append(int(i))
print('NaN/Infinity (eski JS xatosi):', len(nan_rules))
print('boshqa:', len(other))
for i in other:
    v = per[str(i)]
    print(f"\n## {i} {rules[i]['no']} {rules[i]['note']} agree={v['agree']} differ={v['differ']}")
    print('spec:', json.dumps(rules[i]['spec'], ensure_ascii=False)[:500])
    for e in v['examples'][:1]:
        print('misol:', json.dumps(e, ensure_ascii=False)[:1800])
