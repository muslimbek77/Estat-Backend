"""Boshqa forma / o'tgan yil manbasi bo'sh bo'lsa (bizda hali yo'q) qaysi qoidalar bekorga xato beradi.

PYTHONPATH=estat-core/app  python empty_sources.py <out_602.json> <cases.json> <out.txt>
"""
import collections, json, re, sys
from pathlib import Path
from apps.forms.rules.engine import Context, Row, Source, run_check

rules = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))['rules']
numeric = re.compile(r'^\s*-?\d+([.,]\d+)?\s*$')


def make_source(items):
    rows = []
    for item in items:
        values = {k: v for k, v in item.items() if re.match(r'^g\d+$', k) and v not in ('', None)}
        rows.append(Row(key=str(item.get('row', '')).strip(), values=values,
                        number_cols=frozenset(k for k, v in values.items() if numeric.match(str(v)))))
    ids = {k for item in items for k in item if re.match(r'^g\d+$', k)}
    cols = [c for c in ids if not all(str(item.get(c, '')) == str(item.get('row')) for item in items)]
    return Source(rows=rows, cols=sorted(cols, key=lambda c: int(c[1:])))


def external(spec):
    s = json.dumps(spec)
    return sorted(set(re.findall(r'"src": "([^"]+)"', s)))


fire = collections.Counter()
total = collections.Counter()
for line in open(Path(sys.argv[2]).with_suffix('.jsonl'), encoding='utf-8'):
    case = json.loads(line)
    rule = rules[case['rule']]
    if not external(rule['spec']):
        continue
    sources = {}
    for key, items in case['data'].items():
        name, s = key.split('|')
        if name == 'cur':                       # faqat joriy hisobot bor; boshqa manbalar bo'sh
            sources[(name, s or None)] = make_source(items)
    ctx = Context(resolve=lambda n, sec: sources.get((n, sec)) if n == 'cur' else None,
                  section=rule['section'], org=case['org'], year=2025)
    total[case['rule']] += 1
    if run_check(rule['spec'], ctx):
        fire[case['rule']] += 1
ext_rules = [i for i in total]
often = [i for i in ext_rules if fire[i] / total[i] >= 0.3]
by_src = collections.Counter(x for i in often for x in external(rules[i]['spec']))
lines = [f"tashqi manbali qoidalar: {len(ext_rules)}",
         f"manba bo'sh bo'lsa holatlarning >=30% ida xato beradiganlar: {len(often)}",
         f"ular manba bo'yicha: {dict(by_src)}",
         f"severity: {dict(collections.Counter(rules[i].get('severity') for i in often))}", '']
for i in often[:15]:
    lines.append(f"{rules[i]['no']} {rules[i]['severity']} {rules[i]['note'][:80]} -> {fire[i]}/{total[i]}")
Path(sys.argv[3]).write_text('\n'.join(lines), encoding='utf-8')
print('\n'.join(lines[:4]))
json.dump(often, open(Path(sys.argv[3]).with_suffix('.json'), 'w'))
