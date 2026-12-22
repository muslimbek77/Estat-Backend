"""Differensial test: o'girilgan qoida (estat-core engine) va eski JS funksiyasi bir xil ma'lumotda.

python harness.py gen <out_602.json> <v602.json> <cases.json> [--n 40] [--seed 1]
python harness.py cmp <out_602.json> <cases.json> <legacy_results.json> <report.txt>   (estat-core/app PYTHONPATH da)
"""
import json
import random
import re
import sys
from pathlib import Path

ROW_CODE_RE = re.compile(r'^\d+(\.\d+)?$')


def walk_terms(x, out):
    if isinstance(x, dict):
        if 'c' in x and ('r' in x or 's' in x or 'src' in x):
            out.append(x)
        for v in x.values():
            walk_terms(v, out)
    elif isinstance(x, list):
        for v in x:
            walk_terms(v, out)


def consts(x, out):
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ('r', 'c', 'round'):
                continue
            consts(v, out)
    elif isinstance(x, list):
        for v in x:
            consts(v, out)
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        out.add(x)


def org_patterns(x, out):
    if isinstance(x, dict):
        if isinstance(x.get('left'), dict) and 'org' in x['left'] and x.get('op') == 'in':
            out.setdefault(x['left']['org'], []).extend(str(p).rstrip('*') for p in x['right'])
        for v in x.values():
            org_patterns(v, out)
    elif isinstance(x, list):
        for v in x:
            org_patterns(v, out)


def gen(args):
    out_path, version_path, cases_path = args[:3]
    n = int(args[args.index('--n') + 1]) if '--n' in args else 40
    rnd = random.Random(int(args[args.index('--seed') + 1]) if '--seed' in args else 1)
    rules = json.loads(Path(out_path).read_text(encoding='utf-8'))
    harness = json.loads(Path(out_path).with_suffix('.harness.json').read_text(encoding='utf-8'))
    version = json.loads(Path(version_path).read_text(encoding='utf-8'))
    sections = {s['code']: s for s in version['sections']}

    def layout_rows(code):
        s = sections[code]
        return [b for b in s['body'] if b.get('row') is not None]

    def code_col(code):
        return next((c['key'] for c in sections[code]['columns'] if c.get('role') == 'row_code'), None)

    def num_cols(code):
        return [c['key'] for c in sections[code]['columns']
                if c.get('role') != 'row_code' and c.get('value_type') in ('number', 'integer', 'decimal', None)]

    only = None
    if '--rules' in args:
        only = set(json.loads(Path(args[args.index('--rules') + 1]).read_text(encoding='utf-8')))
    cases = []
    for h in harness['rules']:
        if only is not None and h['index'] not in only:
            continue
        rule = rules['rules'][h['index']]
        spec = rule['spec']
        if h.get('calc') and '--calc' not in args:
            continue
        if not h.get('calc') and '--calc' in args:
            continue
        terms = []
        walk_terms(spec, terms)
        pool = {0, 1, 2, 3, 5, 10, 20, 50, 100, 500, 1000}
        cs = set()
        consts(spec, cs)
        for c in cs:
            pool.update({c, c + 1, max(c - 1, 0)} if isinstance(c, int) else {c})
        pool = sorted(pool)
        orgp = {}
        org_patterns(spec, orgp)
        refs = harness['files'][h['file']]['refs']
        # manbalar: (nom, bo'lim) -> satrlar ro'yxati / ustunlar
        keys = {}
        if h['dom_section']:
            keys[('cur', h['dom_section'])] = None
        for t in terms:                      # faqat qoida murojaat qiladigan bo'limlar
            if t.get('s'):
                keys[(t.get('src') or 'cur', t['s'])] = None
        for var, ref in refs.items():
            name = ref['src'] or 'cur'
            if (name, ref['s']) in keys:
                continue
        foreign_rows = {}
        for t in terms:
            if t.get('src') and t['src'] != 'prev_year':
                rs = t['r'] if isinstance(t['r'], list) else [t['r']]
                d = foreign_rows.setdefault(t['src'], {'rows': set(), 'cols': set()})
                d['rows'].update(str(r) for r in rs)
                d['cols'].add(t['c'])
        for i in range(n):
            mode = rnd.random()
            sparse = mode < 0.35          # ko'p kataklar bo'sh/0
            data = {}

            wide = '--wide' in args

            def val():
                if sparse and rnd.random() < 0.7:
                    return rnd.choice(['', 0])
                if rnd.random() < 0.08:
                    return ''
                if wide:
                    x = rnd.random()
                    if x < 0.1:
                        return -rnd.choice([1, 5, 100])
                    if x < 0.35:
                        return rnd.choice([10000, 50000, 100000, 1000000, 5000000])
                return rnd.choice(pool)

            for (name, s) in keys:
                if s is None:
                    continue
                if name != 'cur' and name != 'prev_year':
                    continue
                cc = code_col(s)
                rows = []
                codes = [str(b['row']) for b in layout_rows(s)]
                cols = list(num_cols(s))
                for t in terms:      # o'tgan yil / dinamik bo'lim: qoida murojaat qiladigan satrlar ham
                    if t.get('s') == s and (t.get('src') or 'cur') == name and 'r' in t:
                        for r in (t['r'] if isinstance(t['r'], list) else [t['r']]):
                            if str(r) not in codes:
                                codes.append(str(r))
                        if t['c'] not in cols:
                            cols.append(t['c'])
                for code in codes:
                    row = {'row': code}
                    if cc:
                        row[cc] = code
                    for c in cols:
                        v = val()
                        # tashqi manba (o'tgan yil) "bor" holati: bo'sh katak o'rniga 0 - aks holda `when: filled`
                        # qoidani ataylab o'chiradi va eski JS bilan farq shu sababdan bo'ladi
                        row[c] = 0 if (v == '' and name == 'prev_year') else v
                    rows.append(row)
                data[f'{name}|{s}'] = rows
            for src, d in foreign_rows.items():
                rows = []
                for r in sorted(d['rows']):
                    row = {'row': r, 'g1': r}
                    for c in d['cols'] | {'g2', 'g3'}:
                        v = val()
                        row[c] = 0 if v == '' else v      # manba bor (yuqoridagi izoh)
                    rows.append(row)
                data[f'{src}|'] = rows
            org = {'oked': '01110', 'soato': '1703401', 'inn': '300000001', 'okpo': '12345678'}
            for f, pats in orgp.items():
                if pats and rnd.random() < 0.6:
                    p = rnd.choice(pats)
                    org[f] = p + ('0' * max(0, 5 - len(p)) if f == 'oked' else '')
            case = {'rule': h['index'], 'file': h['file'], 'call': h['call'], 'dom_section': h['dom_section'],
                    'section': rule['section'], 'data': data, 'org': org}
            if h.get('calc'):
                case['target'] = {'r': str(spec['target']['r']), 'c': spec['target']['c']}
            cases.append(case)
    # DOM tuzilishi (bo'lim -> satrlar: [{code, cells:[{col}|{text}]}])
    dom = {}
    for code, s in sections.items():
        dom[code] = [{'code': str(b['row']), 'cells': [{'col': c['column']} if 'column' in c else {'text': 1}
                                                     for c in b['cells']]} for b in layout_rows(code)] \
            if all(b.get('row') is not None or not b.get('template') for b in s['body']) else None
    Path(cases_path).write_text(json.dumps({'dom': dom, 'files': harness['files']}, ensure_ascii=False),
                                encoding='utf-8')
    with open(Path(cases_path).with_suffix('.jsonl'), 'w', encoding='utf-8') as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + '\n')
    print('cases:', len(cases))


def cmp(args):
    out_path, cases_path, legacy_path, report_path = args[:4]
    from apps.forms.rules.engine import Context, Row, Source, run_calc, run_check

    rules = json.loads(Path(out_path).read_text(encoding='utf-8'))['rules']
    cases = (json.loads(line) for line in open(Path(cases_path).with_suffix('.jsonl'), encoding='utf-8'))
    legacy = (json.loads(line) for line in open(legacy_path, encoding='utf-8'))
    numeric = re.compile(r'^\s*-?\d+([.,]\d+)?\s*$')

    def make_source(items):
        rows, ids = [], set()
        for item in items:
            values = {k: v for k, v in item.items() if re.match(r'^g\d+$', k) and v not in ('', None)}
            ids.update(k for k in item if re.match(r'^g\d+$', k))
            rows.append(Row(key=str(item.get('row', '')).strip(), values=values,
                            number_cols=frozenset(k for k, v in values.items() if numeric.match(str(v)))))
        cols = [c for c in ids if not all(str(item.get(c, '')) == str(item.get('row')) for item in items)]
        return Source(rows=rows, cols=sorted(cols, key=lambda c: int(c[1:])))

    per_rule = {}
    for case, leg in zip(cases, legacy):
        sources = {}
        for key, items in case['data'].items():
            name, s = key.split('|')
            sources[(name, s or None)] = make_source(items)

        def resolve(name, section, sources=sources):
            if name in ('cur', 'prev_year', 'prev_period'):
                return sources.get((name, section))
            return sources.get((name, None))

        rule = rules[case['rule']]
        ctx = Context(resolve=resolve, section=rule['section'], org=case['org'], year=2025, period=None)
        if 'target' in case:
            st = per_rule.setdefault(case['rule'], {'agree': 0, 'differ': 0, 'na': 0, 'legacy_err': 0, 'ours_err': 0,
                                                    'hits': 0, 'examples': []})
            if isinstance(leg, dict) and 'err' in leg:
                st['legacy_err'] += 1
                continue
            try:
                run_calc(rule['spec'], ctx)
                _, src = ctx.source(None, None)
                found = src.by_key().get(case['target']['r'])
                ours_v = found[0].get(case['target']['c']) if found else None
            except Exception as e:  # noqa: BLE001
                st['ours_err'] += 1
                st['examples'].append({'ours_err': f'{type(e).__name__}: {e}'})
                continue

            def as_num(v):
                if v in (None, ''):
                    return None
                try:
                    return float(v)
                except (TypeError, ValueError):
                    return v
            a, b = as_num(leg['calc']), as_num(ours_v)
            same = (a == b) or (a in (None, 0.0) and b in (None, 0.0)) or \
                (isinstance(a, float) and isinstance(b, float) and abs(a - b) <= 1e-6 * max(1, abs(a)))
            st['hits'] += 1 if a not in (None, 0.0) else 0
            if same:
                st['agree'] += 1
            else:
                st['differ'] += 1
                if len(st['examples']) < 2:
                    st['examples'].append({'legacy': leg['calc'], 'ours': ours_v})
            continue
        try:
            vio = run_check(rule['spec'], ctx)
            ours = True if vio else ('NA' if ctx.skipped else False)
        except Exception as e:  # noqa: BLE001
            ours = f'ERR {type(e).__name__}: {e}'
        st = per_rule.setdefault(case['rule'], {'agree': 0, 'differ': 0, 'na': 0, 'legacy_err': 0, 'ours_err': 0,
                                                'hits': 0, 'examples': []})
        if isinstance(leg, dict) and 'err' in leg:
            st['legacy_err'] += 1
            if len(st['examples']) < 1:
                st['examples'].append({'legacy_err': leg['err']})
            continue
        if isinstance(ours, str) and ours.startswith('ERR'):
            st['ours_err'] += 1
            if len(st['examples']) < 1:
                st['examples'].append({'ours_err': ours})
            continue
        if ours == 'NA':
            st['na'] += 1
            continue
        lv = bool(leg)
        st['hits'] += 1 if lv else 0
        if lv == ours:
            st['agree'] += 1
        else:
            st['differ'] += 1
            if len(st['examples']) < 2:
                st['examples'].append({'legacy': leg, 'ours': ours,
                                       'data': {k: v for k, v in case['data'].items()}})
    total = {k: sum(v[k] for v in per_rule.values()) for k in ('agree', 'differ', 'na', 'legacy_err', 'ours_err')}
    bad = {i: v for i, v in per_rule.items() if v['differ']}
    lerr = {i: v for i, v in per_rule.items() if v['legacy_err'] and not v['agree'] and not v['differ']}
    never = [i for i, v in per_rule.items() if v['agree'] and not v['hits'] and not v['differ']]
    lines = [f"qoidalar: {len(per_rule)}, holatlar: {total}",
             f"mos (hech farqsiz): {sum(1 for v in per_rule.values() if v['agree'] and not v['differ'])}",
             f"farq bor: {len(bad)}", f"eski JS xato (taqqoslab bo'lmadi): {len(lerr)}",
             f"testda hech xato chiqmagan (faqat 'o'tdi' tasdiqlandi): {len(never)}", '']
    for i, v in sorted(bad.items(), key=lambda x: -x[1]['differ'])[:60]:
        r = rules[i]
        lines.append(f"## {i} {r['no']} {r['note']}  agree={v['agree']} differ={v['differ']} na={v['na']}")
        lines.append('spec: ' + json.dumps(r['spec'], ensure_ascii=False)[:600])
        for ex in v['examples'][:1]:
            lines.append('misol: ' + json.dumps(ex, ensure_ascii=False)[:1500])
        lines.append('')
    lines.append('--- eski JS xatolari')
    for i, v in list(lerr.items())[:30]:
        lines.append(f"{i} {rules[i]['note']}: {json.dumps(v['examples'], ensure_ascii=False)[:300]}")
    Path(report_path).write_text('\n'.join(lines), encoding='utf-8')
    print('\n'.join(lines[:5]))
    json.dump(per_rule, open(Path(report_path).with_suffix('.json'), 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    {'gen': gen, 'cmp': cmp}[sys.argv[1]](sys.argv[2:])
