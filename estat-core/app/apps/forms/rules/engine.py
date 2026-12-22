"""
EL spec bajaruvchisi - eski `static/js/estat_logic.js` (EL v1.2) ning Python nusxasi (ARCHITECTURE.md 10.1).

Bitta qoida (spec) frontendda (EL dvijoki) va serverda bir xil natija berishi kerak, shuning uchun funksiyalar
JS'dagi bilan bir xil nomlangan va tartibda yozilgan (`ev`, `evalCond`, `rowsOf`, `colIds` ...). JS'dan farqlar -
faqat ARCHITECTURE.md 10.1 "Qat'iy semantika" da kelishilganlari:
- taqqoslash tolerantligi nisbiy ham: d = max(1e-9, 1e-14 * max(|a|, |b|)) (JS'da faqat 1e-9);
- yaxlitlash `roundTo` JS'dagi `Math.round((v + EPSILON) * p) / p` bilan aynan (half-up, Python `round()` emas);
- NA (JS'dagi NaN): nolga bo'lish, bo'sh avg/min/max, topilmagan lookup. NA'li taqqoslash baholanmaydi va
  `skipped` ro'yxatiga tushadi (JS'da jim o'tkazib yuborilardi).
- `check` faqat birinchi buzilishni emas, hammasini qaytaradi (frontend har katakni belgilashi uchun).

Kengaytmalar (eski EL'da yo'q, ARCHITECTURE.md 10.1 "Murojaatlar"):
- termda `s` - shu hisobotning boshqa bo'limi: {"s": "form_602_2", "r": 20, "c": "g3"};
- `src: "prev_year" | "prev_period"` - o'tgan davr (10.3); `src` - `FormVersion.rule_sources` dagi nom ham bo'lishi mumkin;
- `op: "startsWith"` - chap qiymat o'ng qiymat bilan boshlanadi (masalan tuman SOATO kodi viloyat kodidan);
- kind `required` (shartli majburiylik), `unique` (EL.dedupe o'rniga: serverda takror - xato).

Ma'lumot `Context` orqali beriladi: manba nomi -> `Source` (satrlar: kod + qiymatlar). Bazadan yuklash `runner.py` da.
"""

__all__ = (
    'NA',
    'RuleConfigError',
    'Row',
    'Source',
    'Context',
    'Violation',
    'Skipped',
    'round_to',
    'num',
    'is_filled',
    'run_check',
    'run_calc',
    'run_unique',
    'run_one_of',
    'sanitize_violations',
    'locked_cells',
    'run_calcs_until_stable',
)

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional

NA = float('nan')
EPS = 1e-9              # ABS_EPS
REL_EPS = 1e-14
JS_EPSILON = 2.220446049250313e-16   # Number.EPSILON
MAX_PASSES = 10


class RuleConfigError(ValueError):
    """Spec noto'g'ri yozilgan (noma'lum operator, ustun ko'rsatilmagan ...)."""


def _isnan(v) -> bool:
    return isinstance(v, float) and math.isnan(v)


# ---------------------------------------------------------------------------------------------------------------
# Yordamchilar (EL: num, isFilled, roundTo, matchCode)
# ---------------------------------------------------------------------------------------------------------------

_JS_FLOAT = re.compile(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?')


def num(v: Any) -> float:
    """JS `num`: bo'sh -> 0, son -> o'zi, matn -> parseFloat (bo'shliqlar olib tashlanib, vergul -> nuqta)."""
    if v is None:
        return 0
    if isinstance(v, bool):
        return 0   # JS: parseFloat("true") = NaN -> 0
    if isinstance(v, (int, float)):
        return v if math.isfinite(v) else 0
    text = re.sub(r'[\s ]', '', str(v)).replace(',', '.', 1)
    match = _JS_FLOAT.match(text)
    if not match:
        return 0
    value = float(match.group(0))
    return value if math.isfinite(value) else 0


def is_filled(v: Any) -> bool:
    if v is None:
        return False
    s = _js_str(v).strip()
    return s != '' and s != '×' and s.lower() != 'x'


def _js_str(v: Any) -> str:
    """JS `String(v)` ga yaqin: 5.0 -> "5", True -> "true"."""
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float):
        if math.isnan(v):
            return 'NaN'
        if v == int(v) and abs(v) < 1e21:
            return str(int(v))
        return repr(v)
    return str(v)


_IS_NUMERIC = re.compile(r'^\s*-?\d+([.,]\d+)?\s*$')


def round_to(v: float, d: Optional[int]) -> float:
    """JS: Math.round((v + Number.EPSILON) * 10^d) / 10^d. Math.round - eng yaqin butun, teng masofada +∞ tomonga."""
    if d is None or _isnan(v):
        return v
    p = 10 ** d
    x = (v + JS_EPSILON) * p
    r = math.floor(x)
    if x - r >= 0.5:
        r += 1
    return r / p


def _fmt(v: Any) -> str:
    if isinstance(v, str):
        return v
    if v is None or _isnan(v):
        return '—'
    return _js_str(round_to(v, 3))


_RANGE = re.compile(r'^\s*(\d+)\s*[-÷]\s*(\d+)\s*$')


def match_code(value: Any, pattern: Any) -> bool:
    """'10*' - prefiks, '100-199' - oraliq, aks holda aniq tenglik (matn sifatida)."""
    v = ('' if value is None else _js_str(value)).strip()
    p = _js_str(pattern).strip()
    if p.endswith('*'):
        return v.startswith(p[:-1])
    m = _RANGE.match(p)
    if m and v.isdigit():
        return int(m.group(1)) <= int(v) <= int(m.group(2))
    return v == p


def _to_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _g_num(col_id: str) -> int:
    return int(col_id[1:])


def _spec_key(spec) -> str:
    return json.dumps(spec, sort_keys=True, ensure_ascii=False) if isinstance(spec, (dict, list)) else f'{type(spec).__name__}:{spec}'


# ---------------------------------------------------------------------------------------------------------------
# Ma'lumot
# ---------------------------------------------------------------------------------------------------------------

@dataclass(eq=False)
class Row:
    key: str                              # satr kodi
    values: dict[str, Any]
    uid: Optional[str] = None             # ReportRow.row_uid
    number_cols: frozenset = frozenset()  # isNumber() uchun

    def get(self, col: str):
        return self.values.get(col)

    def set(self, col: str, value):
        if value is None or value == '':
            self.values.pop(col, None)
        else:
            self.values[col] = value

    def is_number(self, col: str) -> bool:
        return col in self.number_cols


@dataclass(eq=False)
class Source:
    """Bitta bo'lim jadvali (joriy, boshqa bo'lim, o'tgan davr yoki boshqa forma)."""
    rows: list[Row]
    cols: list[str]                       # raqamli ustunlar (satr kodi ustunisiz), 'all' shu
    title: Optional[dict] = None          # xabarda: {"uz": "o'tgan yil", "ru": "..."}
    _index: Optional[dict] = field(default=None, repr=False)
    _row_sel: dict = field(default_factory=dict, repr=False)
    _col_sel: dict = field(default_factory=dict, repr=False)

    def by_key(self) -> dict[str, list[Row]]:
        if self._index is None:
            index: dict[str, list[Row]] = {}
            for row in self.rows:
                index.setdefault(row.key, []).append(row)
            self._index = index
        return self._index

    def refresh(self):
        self._index = None
        self._row_sel.clear()
        self._col_sel.clear()


EMPTY_SOURCE = Source(rows=[], cols=[])


@dataclass
class Context:
    """
    Qoidalar bajariladigan muhit.
    - `section`: qoidaning o'z bo'limi kodi (`cur`).
    - `resolve(src, section)`: manba nomi ('cur', 'prev_year', 'prev_period' yoki rule_sources dagi nom) va bo'lim
      kodi bo'yicha `Source` qaytaradi (topilmasa bo'sh manba - eski EL'da yuklanmagan hisobot kabi, qiymatlar 0).
    """
    resolve: Callable[[str, Optional[str]], Source]
    section: Optional[str] = None
    org: dict = field(default_factory=dict)
    year: Optional[int] = None
    period: Optional[int] = None
    lang: str = 'uz'
    col_label: Optional[Callable[[str], str]] = None
    skipped: list = field(default_factory=list)

    def source(self, name: Optional[str], section: Optional[str]) -> tuple[str, Source]:
        name = name or 'cur'
        section = section or self.section
        return f'{name}:{section}', self.resolve(name, section) or EMPTY_SOURCE


# Bog'lanish (EL'dagi `b`): joriy satr, ustun, manba
@dataclass
class B:
    row: Optional[Row] = None
    c: Optional[str] = None
    src_key: Optional[str] = None
    src_name: Optional[str] = None        # each.src
    src_section: Optional[str] = None     # each.s
    default_all_cols: bool = False

    def with_(self, **kwargs) -> 'B':
        data = dict(self.__dict__)
        data.update(kwargs)
        return B(**data)


# ---------------------------------------------------------------------------------------------------------------
# Tanlov: ustunlar va satrlar (EL: colIds, rowPred, rowsOf, select)
# ---------------------------------------------------------------------------------------------------------------

_COL_RANGE = re.compile(r'^g(\d+)\s*[-÷]\s*g?(\d+)$')
_COL = re.compile(r'^g\d+$')


def col_ids(src: Source, spec) -> list[str]:
    if spec is None:
        return []
    key = _spec_key(spec)
    if key in src._col_sel:
        return src._col_sel[key]
    if spec in ('all', '*') or isinstance(spec, dict):
        exc = col_ids(src, spec.get('except')) if isinstance(spec, dict) and spec.get('except') is not None else []
        out = [c for c in src.cols if c not in exc]
    else:
        out = []
        for p in _to_list(spec):
            s = _js_str(p).strip().lower()
            m = _COL_RANGE.match(s)
            if m:
                out.extend(f'g{i}' for i in range(int(m.group(1)), int(m.group(2)) + 1))
            elif _COL.match(s):
                out.append(s)
            else:
                raise RuleConfigError(f"Ustun faqat 'gN' ko'rinishida yoziladi ('g5', 'g2-g6', 'all'), berilgan: {p!r}")
    src._col_sel[key] = out
    return out


def row_pred(spec) -> Callable[[str], bool]:
    if spec is None or spec in ('all', '*'):
        return is_filled
    if isinstance(spec, dict):
        inc = row_pred(spec['only']) if spec.get('only') is not None else is_filled
        exc = row_pred(spec['except']) if spec.get('except') is not None else (lambda k: False)
        return lambda k: inc(k) and not exc(k)
    parts = _to_list(spec)
    return lambda k: is_filled(k) and any(match_code(k, p) for p in parts)


def rows_of(src: Source, spec) -> list[Row]:
    key = _spec_key(spec)
    if key in src._row_sel:
        return src._row_sel[key]
    parts = _to_list(spec)
    exact = spec is not None and spec not in ('all', '*') and not isinstance(spec, dict) and all(
        not _RANGE.match(_js_str(p)) and not _js_str(p).strip().endswith('*') for p in parts
    )
    if exact:
        index = src.by_key()
        res = [row for p in parts for row in index.get(_js_str(p).strip(), [])]
    else:
        pred = row_pred(spec)
        res = [row for row in src.rows if pred(row.key)]
    src._row_sel[key] = res
    return res


def _term_source(t: dict, b: B, ctx: Context) -> tuple[str, Source]:
    name = t.get('src') or b.src_name
    section = t.get('s') or b.src_section
    return ctx.source(name, section)


def select(t: dict, b: B, ctx: Context) -> tuple[list[Row], list[str]]:
    src_key, src = _term_source(t, b, ctx)
    if 'r' not in t and b.row is not None:
        rows = [b.row] if src_key == b.src_key else list(src.by_key().get(b.row.key, []))
    else:
        rows = rows_of(src, t.get('r'))
    if 'c' in t:
        cols = col_ids(src, t['c'])
    elif b.c is not None:
        cols = [b.c]
    elif b.default_all_cols:
        cols = col_ids(src, 'all')
    else:
        raise RuleConfigError("Ustun ko'rsatilmagan: termga c: 'gN' qo'shing yoki each.cols bering")
    return rows, cols


# ---------------------------------------------------------------------------------------------------------------
# Ifodalar (EL: ev, aggregate, lookup, raws)
# ---------------------------------------------------------------------------------------------------------------

COMPOUND = ('div', 'sub', 'mul', 'mod', 'len', 'org', 'int', 'abs', 'min', 'max', 'period', 'year', 'v', 'lookup', 'agg')


def _is_cell_term(t) -> bool:
    return isinstance(t, dict) and not any(k in t for k in COMPOUND)


def _specificity(p) -> float:
    s = _js_str(p).strip()
    if s.endswith('*'):
        return 1 + len(s)
    if _RANGE.match(s):
        return 0.5
    return math.inf


def lookup_raw(t: dict, b: B, ctx: Context):
    keys = [k for k in raws(t['lookup'], b, ctx) if is_filled(k)]
    best, best_score = None, -1
    for k in keys:
        for p, value in (t.get('table') or {}).items():
            if match_code(k, p):
                score = _specificity(p)
                if score > best_score:
                    best, best_score = value, score
    return best if best is not None else t.get('default')


def range_of(right, b: B, ctx: Context):
    if isinstance(right, list):
        return [ev(right[0], b, ctx), ev(right[1], b, ctx)]
    if isinstance(right, dict) and right.get('lookup') is not None:
        v = lookup_raw(right, b, ctx)
        return [ev(v[0], b, ctx), ev(v[1], b, ctx)] if isinstance(v, list) else None
    raise RuleConfigError("between uchun right [min, max] yoki {lookup, table} bo'lishi kerak")


def aggregate(t: dict, b: B, ctx: Context) -> float:
    src_key, src = _term_source(t, b, ctx)
    vals = []
    for row in rows_of(src, 'all' if 'r' not in t else t['r']):
        rb = b.with_(row=row, src_key=src_key, src_name=t.get('src') or b.src_name,
                     src_section=t.get('s') or b.src_section)
        if t.get('where') is not None and eval_cond(t['where'], rb, ctx) is not True:
            continue
        if t['agg'] == 'count':
            vals.append(1)
            continue
        x = ev(t.get('of'), rb, ctx)
        if not _isnan(x):
            vals.append(x)
    total = 0
    for x in vals:
        total += x
    kind = t['agg']
    if kind in ('sum', 'count'):
        return total
    if kind == 'avg':
        return total / len(vals) if vals else NA
    if kind == 'min':
        return min(vals) if vals else NA
    if kind == 'max':
        return max(vals) if vals else NA
    raise RuleConfigError(f"Noma'lum agregat: {kind!r} (sum, avg, min, max, count)")


def _js_min(values: list) -> float:
    if any(_isnan(v) for v in values):
        return NA
    return min(values) if values else math.inf


def _js_max(values: list) -> float:
    if any(_isnan(v) for v in values):
        return NA
    return max(values) if values else -math.inf


def ev(t, b: B, ctx: Context) -> float:
    if t is None:
        v = 0
    elif isinstance(t, bool):
        v = 0
    elif isinstance(t, (int, float)):
        v = t
    elif isinstance(t, str):
        v = num(t)
    elif isinstance(t, list):
        v = 0
        for x in t:
            v = v + ev(x, b, ctx)
    elif t.get('sub') is not None:
        v = ev(t['sub'][0], b, ctx) - ev(t['sub'][1], b, ctx)
    elif t.get('mul') is not None:
        v = ev(t['mul'][0], b, ctx) * ev(t['mul'][1], b, ctx)
    elif t.get('div') is not None:
        d = ev(t['div'][1], b, ctx)
        v = NA if d == 0 or _isnan(d) else ev(t['div'][0], b, ctx) / d
    elif t.get('mod') is not None:
        d = ev(t['mod'][1], b, ctx)
        v = NA if d == 0 or _isnan(d) else math.fmod(ev(t['mod'][0], b, ctx), d)
    elif t.get('agg'):
        v = aggregate(t, b, ctx)
    elif 'abs' in t:
        v = abs(ev(t['abs'], b, ctx))
    elif t.get('min'):
        v = _js_min([ev(x, b, ctx) for x in t['min']])
    elif t.get('max'):
        v = _js_max([ev(x, b, ctx) for x in t['max']])
    elif t.get('len'):
        v = sum(len(('' if x is None else _js_str(x)).strip()) for x in raws(t['len'], b, ctx))
    elif t.get('org'):
        v = num(ctx.org.get(t['org']))
    elif t.get('int'):
        v = 0   # eski "integratsiya" (#last_year_report) - yangi tizimda prev_year manbasi bilan almashtiriladi
    elif t.get('lookup') is not None:
        x = lookup_raw(t, b, ctx)
        v = NA if x is None or isinstance(x, list) else num(x)
    elif t.get('period'):
        v = ctx.period if ctx.period is not None else NA
    elif t.get('year'):
        v = ctx.year if ctx.year is not None else NA
    elif 'v' in t:
        v = num(t['v'])
    else:
        rows, cols = select(t, b, ctx)
        v = 0
        for row in rows:
            for c in cols:
                v = v + num(row.get(c))
    if isinstance(t, dict):
        if t.get('k') is not None:
            v = v * t['k']
        if t.get('round') is not None:
            v = round_to(v, t['round'])
    return v


def raws(t, b: B, ctx: Context) -> list:
    if isinstance(t, dict) and t.get('org'):
        return [ctx.org.get(t['org'])]
    if _is_cell_term(t):
        rows, cols = select(t, b, ctx)
        return [row.get(c) for row in rows for c in cols]
    return [_js_str(ev(t, b, ctx))]


# ---------------------------------------------------------------------------------------------------------------
# Shartlar (EL: cmp, evalCond). Natija: True / False / None (baholab bo'lmaydi - NA)
# ---------------------------------------------------------------------------------------------------------------

def cmp(a: float, op: str, c: float, tol: Optional[float]):
    if _isnan(a) or _isnan(c):
        return None
    d = max(EPS, REL_EPS * max(abs(a), abs(c)))
    t = d if tol is None else tol + d
    if op in ('=', '=='):
        return abs(a - c) <= t
    if op == '!=':
        return abs(a - c) > t
    if op == '>':
        return a > c + d
    if op == '>=':
        return a >= c - d
    if op == '<':
        return a < c - d
    if op == '<=':
        return a <= c + d
    raise RuleConfigError(f"Noma'lum operator: {op!r}")


def eval_cond(cond, b: B, ctx: Context):
    if not cond:
        return True
    if isinstance(cond, list):
        for c in cond:
            r = eval_cond(c, b, ctx)
            if r is not True:
                return r
        return True
    if cond.get('any') is not None:
        return any(eval_cond(c, b, ctx) is True for c in cond['any'])
    if cond.get('not') is not None:
        r = eval_cond(cond['not'], b, ctx)
        return None if r is None else not r
    op = cond.get('op')
    if op == 'filled':
        return any(is_filled(x) for x in raws(cond.get('left'), b, ctx))
    if op == 'empty':
        return not any(is_filled(x) for x in raws(cond.get('left'), b, ctx))
    if op in ('in', 'notIn'):
        vals = [x for x in raws(cond.get('left'), b, ctx) if is_filled(x)]
        if not vals:
            return None
        patterns = _to_list(cond.get('right'))

        def hit(v):
            return any(match_code(v, p) for p in patterns)
        return all(hit(v) for v in vals) if op == 'in' else not any(hit(v) for v in vals)
    if op in ('contains', 'containsAny'):
        vals = [x for x in raws(cond.get('left'), b, ctx) if is_filled(x)]

        def has(p):
            return any(match_code(v, p) for v in vals)
        patterns = _to_list(cond.get('right'))
        return all(has(p) for p in patterns) if op == 'contains' else any(has(p) for p in patterns)
    if op == 'match':
        vals = [x for x in raws(cond.get('left'), b, ctx) if is_filled(x)]
        if not vals:
            return None
        regex = re.compile(cond.get('right'))
        return all(regex.search(_js_str(v).strip()) for v in vals)
    if op == 'startsWith':
        vals = [x for x in raws(cond.get('left'), b, ctx) if is_filled(x)]
        prefixes = [x for x in raws(cond.get('right'), b, ctx) if is_filled(x)]
        if not vals or not prefixes:
            return None
        return all(any(_js_str(v).strip().startswith(_js_str(p).strip()) for p in prefixes) for v in vals)
    if op == 'between':
        a = ev(cond.get('left'), b, ctx)
        rg = range_of(cond.get('right'), b, ctx)
        if _isnan(a) or not rg or _isnan(rg[0]) or _isnan(rg[1]):
            return None
        return rg[0] - EPS <= a <= rg[1] + EPS
    if op == 'int':
        vals = [x for x in raws(cond.get('left'), b, ctx) if is_filled(x)]
        if not vals:
            return None
        return all(float(num(v)).is_integer() for v in vals)
    if op == 'fail':
        return False
    return cmp(ev(cond.get('left'), b, ctx), op, ev(cond.get('right'), b, ctx), cond.get('tol'))


def bindings(each: Optional[dict], ctx: Context) -> list[B]:
    e = each or {}
    name, section = e.get('src'), e.get('s')
    src_key, src = ctx.source(name, section)
    rows = rows_of(src, e['rows']) if e.get('rows') is not None else [None]
    cols = col_ids(src, e['cols']) if e.get('cols') is not None else [None]
    return [B(row=row, c=c, src_key=src_key, src_name=name, src_section=section) for row in rows for c in cols]


# ---------------------------------------------------------------------------------------------------------------
# Xabar matni (EL: describe, condText, autoText, fillMsg)
# ---------------------------------------------------------------------------------------------------------------

_OPS = {'=': '=', '==': '=', '!=': '≠', '>': '>', '>=': '≥', '<': '<', '<=': '≤'}
_UNARY = ('filled', 'empty', 'in', 'notIn', 'contains', 'containsAny', 'match', 'fail', 'int', 'startsWith')
_AGG_NAMES = {
    'sum': {'uz': "yig'indisi", 'ru': 'сумма'}, 'avg': {'uz': "o'rtachasi", 'ru': 'среднее'},
    'min': {'uz': 'eng kichigi', 'ru': 'минимум'}, 'max': {'uz': 'eng kattasi', 'ru': 'максимум'},
}


def _ru(ctx: Context) -> bool:
    return ctx.lang == 'ru'


def describe(t, b: B, ctx: Context) -> str:
    ru = _ru(ctx)
    if t is None:
        return '0'
    if isinstance(t, (int, float, str)) and not isinstance(t, bool):
        return _js_str(t)
    if isinstance(t, list):
        return ' + '.join(describe(x, b, ctx) for x in t)
    k = f" × {_js_str(t['k'])}" if t.get('k') is not None and t.get('k') != 1 else ''
    if t.get('sub') is not None:
        return f"({describe(t['sub'][0], b, ctx)} − {describe(t['sub'][1], b, ctx)}){k}"
    if t.get('mul') is not None:
        return f"{describe(t['mul'][0], b, ctx)} × {describe(t['mul'][1], b, ctx)}{k}"
    if t.get('div') is not None:
        return f"({describe(t['div'][0], b, ctx)} / {describe(t['div'][1], b, ctx)}{k})"
    if 'abs' in t:
        return f"|{describe(t['abs'], b, ctx)}|{k}"
    if t.get('min'):
        return f"min({', '.join(describe(x, b, ctx) for x in t['min'])}){k}"
    if t.get('max'):
        return f"max({', '.join(describe(x, b, ctx) for x in t['max'])}){k}"
    if t.get('len'):
        return f"длина текста {describe(t['len'], b, ctx)}" if ru else f"{describe(t['len'], b, ctx)} matni uzunligi"
    if t.get('org'):
        return str(t['org']).upper()
    if t.get('mod') is not None:
        return f"({describe(t['mod'][0], b, ctx)} mod {describe(t['mod'][1], b, ctx)}){k}"
    if t.get('agg'):
        inner = b.with_(row=None)
        rows = '' if 'r' not in t or t['r'] == 'all' else f" [{'+'.join(_js_str(x) for x in _to_list(t['r']))}]"
        where = ''
        if t.get('where') is not None:
            text = re.sub(r' \([^)]*\)', '', cond_text(t['where'], inner, ctx))
            where = f", где {text}" if ru else f", {text} bo'lgan"
        if t['agg'] == 'count':
            return (f'количество строк{rows}{where}' if ru else f'satrlar soni{rows}{where}') + k
        names = _AGG_NAMES.get(t['agg'], {'uz': t['agg'], 'ru': t['agg']})
        of = describe(t.get('of'), inner, ctx)
        return (f"{names['ru']} ({of}){rows}{where}" if ru else f"({of}){rows}{where} {names['uz']}") + k
    if t.get('lookup') is not None:
        return f"значение из таблицы по {describe(t['lookup'], b, ctx)}" if ru else f"{describe(t['lookup'], b, ctx)} bo'yicha jadval qiymati"
    if t.get('period'):
        return 'период' if ru else 'davr'
    if t.get('year'):
        return 'год' if ru else 'yil'
    if 'v' in t:
        return _js_str(t['v'])

    row_txt, many, all_rows = '', False, False
    if 'r' not in t:
        if b.row is not None:
            row_txt = b.row.key
    elif t['r'] in ('all', '*') or isinstance(t['r'], dict):
        all_rows = True
    else:
        parts = [_js_str(x).replace('-', '÷', 1) for x in _to_list(t['r'])]
        row_txt = '+'.join(parts)
        many = len(parts) > 1 or bool(re.search(r'÷|\*', row_txt))
    if 'c' not in t:
        col_txt = _col_text(b.c, ctx) if b.c is not None else ''
    elif t['c'] in ('all', '*'):
        col_txt = 'все графы' if ru else 'barcha ustunlar'
    else:
        col_txt = '+'.join(_js_str(x).replace('-', '÷', 1) for x in _to_list(t['c']))
    if all_rows:
        row_part = 'всех строк' if ru else 'barcha satrlar'
    elif not row_txt:
        row_part = ''
    elif ru:
        row_part = f'стр.({row_txt})' if many else f'стр.{row_txt}'
    else:
        row_part = f'({row_txt})-satrlar' if many else f'{row_txt}-satr'
    s = ' '.join(x for x in (row_part, col_txt) if x)
    if t.get('s'):
        s += f" [{t['s']}]"
    return s + k


def _col_text(col: str, ctx: Context) -> str:
    return ctx.col_label(col) if ctx.col_label else col


def cond_text(c, b: B, ctx: Context) -> str:
    ru = _ru(ctx)
    if not c:
        return ''
    if isinstance(c, list):
        return (' и ' if ru else ' va ').join(cond_text(x, b, ctx) for x in c)
    if c.get('any') is not None:
        return (' или ' if ru else ' yoki ').join(cond_text(x, b, ctx) for x in c['any'])
    if c.get('not') is not None:
        return ('не ' if ru else 'emas: ') + cond_text(c['not'], b, ctx)
    left = describe(c.get('left'), b, ctx)
    op = c.get('op')
    lv = '' if op in _UNARY else f" ({_fmt(ev(c.get('left'), b, ctx))})"
    lst = ', '.join(_js_str(x) for x in _to_list(c.get('right')))
    if op == 'filled':
        return f'{left} заполнена' if ru else f"{left} to'ldirilgan"
    if op == 'empty':
        return f'{left} пустая' if ru else f"{left} bo'sh"
    if op == 'in':
        return f'{left} ∈ {{{lst}}}'
    if op == 'notIn':
        return f'{left} ∉ {{{lst}}}'
    if op == 'match':
        return f'{left} в правильном формате' if ru else f"{left} to'g'ri formatda"
    if op == 'int':
        return f'{left} — целое число' if ru else f'{left} butun son'
    if op == 'contains':
        return f'указан код {lst}' if ru else f'{lst} kodi kiritilgan'
    if op == 'containsAny':
        return f'указан один из кодов {lst}' if ru else f'{lst} kodlaridan biri kiritilgan'
    if op == 'startsWith':
        return f'{left} начинается с {describe(c.get("right"), b, ctx)}' if ru else f'{left} {describe(c.get("right"), b, ctx)} bilan boshlanadi'
    if op == 'between':
        rg = range_of(c.get('right'), b, ctx) or [NA, NA]
        return f'{_fmt(rg[0])} ≤ {left}{lv} ≤ {_fmt(rg[1])}'
    right = c.get('right')
    rv = f' ({_fmt(ev(right, b, ctx))})' if isinstance(right, (dict, list)) else ''
    return f'{left}{lv} {_OPS.get(op, op)} {describe(right, b, ctx)}{rv}'


def auto_text(spec: dict, b: B, ctx: Context) -> str:
    ru = _ru(ctx)
    left = describe(spec.get('left'), b, ctx)
    op = spec.get('op')
    if op == 'filled':
        body = f'{left} должна быть заполнена' if ru else f"{left} to'ldirilishi shart"
    elif op == 'empty':
        body = f'{left} должна быть пустой' if ru else f"{left} bo'sh bo'lishi shart"
    elif op in ('contains', 'containsAny'):
        sep = ', ' if op == 'contains' else (' или ' if ru else ' yoki ')
        joined = sep.join(_js_str(x) for x in _to_list(spec.get('right')))
        body = f'должен быть указан код {joined}' if ru else f'{joined} kodi kiritilishi shart'
    else:
        body = cond_text({'left': spec.get('left'), 'op': op, 'right': spec.get('right')}, b, ctx) + \
            ('' if ru else " bo'lishi shart")
    if not spec.get('when'):
        return body
    when = cond_text(spec['when'], b, ctx)
    return f'Если {when}, то {body}' if ru else f"Agar {when} bo'lsa, {body}"


def _pick_msg(msg, lang: str) -> str:
    if isinstance(msg, str):
        return msg
    return msg.get(lang) or msg.get('uz') or msg.get('ru') or ''


def fill_msg(template: str, b: B, spec: dict, ctx: Context) -> str:
    out = template.replace('{row}', b.row.key if b.row is not None else '')
    out = out.replace('{col}', _col_text(b.c, ctx) if b.c is not None else '')
    if '{left}' in out:
        out = out.replace('{left}', _fmt(ev(spec.get('left'), b, ctx)))
    if '{right}' in out:
        if spec.get('op') != 'between':
            out = out.replace('{right}', _fmt(ev(spec.get('right'), b, ctx)))
        else:
            rg = range_of(spec.get('right'), b, ctx) or [NA, NA]
            out = out.replace('{right}', f'{_fmt(rg[0])}–{_fmt(rg[1])}')
    return out


# ---------------------------------------------------------------------------------------------------------------
# Qoidalar
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Violation:
    row: Optional[Row]
    column: Optional[str]
    message: str
    src_key: Optional[str] = None


@dataclass
class Skipped:
    row: Optional[Row]
    column: Optional[str]
    reason: str


def _column_of(t, b: B) -> Optional[str]:
    """Xato qaysi katakka tegishli: termdagi aniq bitta ustun yoki each'dagi joriy ustun."""
    if isinstance(t, dict) and isinstance(t.get('c'), str) and _COL.match(t['c']):
        return t['c']
    return b.c


def _row_of(t, b: B, ctx: Context) -> Optional[Row]:
    """Xato qaysi satrga tegishli: each'dagi joriy satr yoki termdagi aniq bitta satr (joriy bo'limda)."""
    if b.row is not None:
        return b.row
    if isinstance(t, dict) and 'r' in t and not t.get('src') and not t.get('s'):
        r = t['r']
        if isinstance(r, (int, str)) and not _RANGE.match(_js_str(r)) and not _js_str(r).endswith('*') and r not in ('all', '*'):
            _, src = ctx.source(None, None)
            found = src.by_key().get(_js_str(r).strip(), [])
            return found[0] if found else None
    return None


def run_check(spec: dict, ctx: Context) -> list[Violation]:
    """EL.check. `required` ham shu yerda: {target, when, each, msg} -> target to'ldirilgan bo'lishi shart."""
    assertion = {'left': spec.get('left'), 'op': spec.get('op'), 'right': spec.get('right'), 'tol': spec.get('tol')}
    if spec.get('op') is None and spec.get('target') is not None:
        assertion = {'left': spec['target'], 'op': 'filled'}
        spec = {**spec, 'left': spec['target'], 'op': 'filled'}
    out = []
    for b in bindings(spec.get('each'), ctx):
        if spec.get('when'):
            w = eval_cond(spec['when'], b, ctx)
            if w is not True:
                if w is None:
                    ctx.skipped.append(Skipped(b.row, b.c, 'not_applicable'))
                continue
        result = eval_cond(assertion, b, ctx)
        if result is None:
            ctx.skipped.append(Skipped(b.row or _row_of(spec.get('left'), b, ctx), _column_of(spec.get('left'), b),
                                       'not_evaluable'))
            continue
        if result is False:
            msg = spec.get('msg')
            text = fill_msg(_pick_msg(msg, ctx.lang), b, spec, ctx) if msg else auto_text(spec, b, ctx)
            if spec.get('no'):
                text = f"{spec['no']} | {text}"
            out.append(Violation(row=_row_of(spec.get('left'), b, ctx), column=_column_of(spec.get('left'), b),
                                 message=text, src_key=b.src_key))
    return out


def _target_cells(target, b: B, ctx: Context, all_by_default: bool = False) -> list[tuple[Row, str]]:
    t = {} if target == 'all' else dict(target or {})
    t.pop('src', None)
    t.pop('s', None)
    rows, cols = select(t, b.with_(default_all_cols=all_by_default, src_name=None, src_section=None,
                                   src_key=b.src_key or ctx.source(None, None)[0]), ctx)
    return [(row, c) for row in rows for c in cols]


def run_calc(spec: dict, ctx: Context) -> bool:
    """EL.calc: joriy bo'lim kataklariga qiymat yozadi. Biror katak o'zgarsa True."""
    changed = False
    for b in bindings(spec.get('each'), ctx):
        if spec.get('when') and eval_cond(spec['when'], b, ctx) is not True:
            continue
        v = ev(spec.get('value'), b, ctx)
        if spec.get('round') is not None:
            v = round_to(v, spec['round'])
        if _isnan(v) or (spec.get('emptyIfZero') and v == 0):
            out = None
        else:
            out = round_to(v, spec['round'] if spec.get('round') is not None else 6)
            if float(out).is_integer():
                out = int(out)
        for row, col in _target_cells(spec.get('target'), b, ctx):
            if row.get(col) != out:
                row.set(col, out)
                changed = True
    return changed


def run_calcs_until_stable(specs: Iterable[dict], ctx: Context) -> int:
    """EL runAuto: calc'lar qiymatlar o'zgarmay qolguncha (ichma-ich jamilar tartibdan qat'i nazar barqarorlashadi)."""
    specs = list(specs)
    if not specs:
        return 0
    for pass_no in range(1, MAX_PASSES + 1):
        changed = False
        for spec in specs:
            if run_calc(spec, ctx):
                changed = True
        if not changed:
            return pass_no
    raise RuleConfigError(f"calc qoidalari {MAX_PASSES} marta takrorlanganda ham barqarorlashmadi (aylanma bog'liqlik)")


def locked_cells(spec: dict, ctx: Context) -> list[tuple[Row, str, bool]]:
    """EL.lock: (satr, ustun, tozalanadimi) - shart bajarilgan (yoki shartsiz) bloklangan kataklar."""
    out = []
    for b in bindings(spec.get('each'), ctx):
        on = eval_cond(spec['when'], b, ctx) is True if spec.get('when') else True
        if not on:
            continue
        for row, col in _target_cells(spec.get('target'), b, ctx, all_by_default=True):
            out.append((row, col, bool(spec.get('clear'))))
    return out


def run_one_of(spec: dict, ctx: Context) -> list[Violation]:
    """EL.oneOf: serverda - guruhda bittadan ortiq tanlov bo'lsa xato (frontend o'zi bloklaydi)."""
    value = _js_str(spec.get('value', 1))
    by_col = spec.get('across') == 'rows'
    groups: dict = {}
    for row, col in _target_cells({'r': spec.get('r'), 'c': spec.get('c', 'all')}, B(), ctx, all_by_default=True):
        groups.setdefault(col if by_col else id(row), []).append((row, col))
    out = []
    for cells in groups.values():
        chosen = [(row, col) for row, col in cells if _js_str(row.get(col) if row.get(col) is not None else '').strip() == value]
        if len(chosen) > 1:
            row, col = chosen[1]
            msg = spec.get('msg')
            text = _pick_msg(msg, ctx.lang) if msg else (
                'Можно выбрать только один вариант' if ctx.lang == 'ru' else 'Faqat bitta variant tanlanishi mumkin')
            out.append(Violation(row=row, column=col, message=text))
    return out


def run_unique(spec: dict, ctx: Context) -> list[Violation]:
    """EL.dedupe o'rniga: `by` ustunlari birikmasi takrorlangan satr - xato (jimgina o'chirilmaydi)."""
    _, src = ctx.source(None, None)
    ids = col_ids(src, spec.get('by') or [])
    seen: set = set()
    out = []
    for row in src.rows:
        vals = tuple(_js_str(row.get(c)).strip() if row.get(c) is not None else '' for c in ids)
        if all(v == '' for v in vals):
            continue
        if vals in seen:
            msg = spec.get('msg')
            text = _pick_msg(msg, ctx.lang) if msg else (
                f'Код {", ".join(vals)} повторяется' if ctx.lang == 'ru' else f'{", ".join(vals)} kodi takrorlangan')
            out.append(Violation(row=row, column=ids[0] if ids else None, message=text))
        seen.add(vals)
    return out


def sanitize_violations(spec: dict, ctx: Context) -> tuple[list[Violation], list[tuple[Row, str, Any]]]:
    """
    EL.sanitize serverda: manfiy son - xato (frontend uni o'chiradi, server jimgina o'zgartirmaydi);
    aniqlik - qiymat `precision` gacha yaxlitlanadi (JS: toFixed). Natija: (xatolar, [(satr, ustun, yangi qiymat)]).
    """
    s0 = spec or {}
    prec = s0.get('precision') if isinstance(s0.get('precision'), dict) else {'default': s0.get('precision')}
    _, src = ctx.source(None, None)
    col_rules = [(col_ids(src, k.split(',')), p) for k, p in (prec.get('cols') or {}).items()]
    row_rules = [(row_pred(k.split(',')), p) for k, p in (prec.get('rows') or {}).items()]
    errors, fixes = [], []
    for row, col in _target_cells(s0.get('target') or {}, B(), ctx, all_by_default=True):
        if not row.is_number(col):
            continue
        raw = row.get(col)
        if not is_filled(raw):
            continue
        v = num(raw)
        if s0.get('noNegative', True) is not False and v < 0:
            errors.append(Violation(row=row, column=col, message=(
                f'Стр.{row.key} {col}: отрицательное число недопустимо' if ctx.lang == 'ru'
                else f"{row.key}-satr {col}: manfiy son kiritib bo'lmaydi")))
            continue
        p = prec.get('default')
        for ids, value in col_rules:
            if col in ids:
                p = value
        for pred, value in row_rules:
            if pred(row.key):
                p = value
        if p is not None:
            fixed = round_to(v, p)
            fixed = int(fixed) if float(fixed).is_integer() else fixed
            if fixed != raw:
                fixes.append((row, col, fixed))
    return errors, fixes
