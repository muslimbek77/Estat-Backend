"""
Umumiy test to'plami (fixtures.json) - Python tomoni. JS tomoni: el_parity.js (eski estat_logic.js bilan).

    pytest tests/rules            # yoki:  python tests/rules/test_engine_fixtures.py
"""

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'app'))

from apps.forms.rules.engine import B, Context, Row, Source, ev, run_calc, run_check  # noqa: E402

FIXTURES = json.loads((Path(__file__).parent / 'fixtures.json').read_text(encoding='utf-8'))['cases']
_NUMERIC = re.compile(r'^\s*-?\d+([.,]\d+)?\s*$')


def make_source(items: list[dict]) -> Source:
    """EL.reportSource bilan bir xil: kod ustuni (qiymati row ga teng) va matnli ustunlar `cols` ga kirmaydi."""
    rows, ids = [], set()
    for item in items:
        values = {k: v for k, v in item.items() if re.match(r'^g\d+$', k)}
        ids.update(values)
        rows.append(Row(key=str(item.get('row', '')).strip(), values=dict(values), number_cols=frozenset(values)))
    cols = []
    for c in ids:
        filled = [item for item in items if item.get(c) not in (None, '')]
        if any(not _NUMERIC.match(str(item[c])) for item in filled):
            continue
        if filled and all(str(item[c]).strip() == str(item.get('row')).strip() for item in filled):
            continue
        cols.append(c)
    return Source(rows=rows, cols=sorted(cols, key=lambda c: int(c[1:])))


def make_context(data: dict) -> Context:
    sources = {name: make_source(items) for name, items in data.items()}
    return Context(resolve=lambda name, section: sources.get(name), section='main')


def run_case(case: dict):
    ctx = make_context(case['data'])
    if case['kind'] == 'check':
        return len(run_check(case['spec'], ctx))
    if case['kind'] == 'calc':
        run_calc(case['spec'], ctx)
        _, src = ctx.source(None, None)
        return {key: {c: src.by_key()[key][0].get(c) for c in cols} for key, cols in case['expect']['values'].items()}
    value = ev(case['term'], B(), ctx)
    return None if isinstance(value, float) and math.isnan(value) else value


def expected(case: dict):
    exp = case['expect']
    if case['kind'] == 'check':
        return exp['violations']
    if case['kind'] == 'calc':
        return exp['values']
    return exp['value']


def same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-9 * max(1, abs(a), abs(b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return a == b


def test_fixtures():
    failures = [(case['name'], run_case(case), expected(case)) for case in FIXTURES
                if not same(run_case(case), expected(case))]
    assert not failures, failures


if __name__ == '__main__':
    bad = 0
    for case in FIXTURES:
        got, want = run_case(case), expected(case)
        ok = same(got, want)
        bad += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {case['name']}" + ('' if ok else f'  got={got!r} want={want!r}'))
    print(f'\n{len(FIXTURES) - bad} OK, {bad} FAIL')
    sys.exit(1 if bad else 0)
