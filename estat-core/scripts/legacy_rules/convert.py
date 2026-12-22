"""Eski logic_<forma>_<bo'lim>.js -> FormRule spec'lari (estat-core/app/rules/<forma>/<yil>.json).

Usul: har bir errorChiqar / errorChiqarDop chaqiruvidagi funksiya chaqiruvdagi argumentlar bilan "quruq"
(simvolik) bajariladi: katak qiymatlari EL termlariga, `return SHART ? xabar : ''` esa
when + left/op/right ga aylanadi. DOM sikllari bo'limning haqiqiy satrlari ustida yoyiladi, bir xil shakldagi
satr shartlari `each: {rows}` ga qayta yig'iladi. Tanimagan narsada Unsupported - qoida chiqmaydi, sababi
hisobotga yoziladi. Batafsil: README.md.

python convert.py <stat_backend/static/js/<forma>/<yil>> <version.json> <out.json> <report.txt>
                  [--skip 0,2,3] [--only 9] [--debug '<chaqiruv matni>']

Natija: out.json (qoidalar + sources), out.harness.json (differensial test uchun), report.txt.
"""
from __future__ import annotations

import copy
import json
import pathlib
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Optional

import esprima


class Unsupported(Exception):
    pass


# ------------------------------------------------------------------------------------------------ qiymatlar

@dataclass
class Const:
    v: Any


@dataclass
class RowCodeConst(Const):
    """Yoyilgan siklda element.value - aniq satr kodi (xabarda {row} bo'lishi mumkin)."""
    section: Optional[str] = None


@dataclass
class RowCodeAny:
    """Turli satrlarda o'rnatilgan satr kodi (xabarda {row})."""


@dataclass
class Term:
    """Sonli EL termi."""
    t: Any


@dataclass
class Cond:
    """EL sharti (fail sharti emas - oddiy mantiqiy ifoda)."""
    c: Any


@dataclass
class Msg:
    parts: list           # str | qiymat


@dataclass
class LangPair:
    uz: Any
    ru: Any


@dataclass
class Result:
    fail: Any              # Cond | Const(bool)
    msg: Any               # LangPair | Msg | Const


@dataclass
class Lang:
    pass


@dataclass
class LangTest:
    uz_first: bool


@dataclass
class RowSet:
    code_col: str
    section: Optional[str] = None


@dataclass
class LoopRow:
    """querySelectorAll(kod ustuni) ichidagi element. code=None - har qanday satr (each)."""
    code: Any = None
    section: Optional[str] = None


@dataclass
class RowCode:
    row: LoopRow


@dataclass
class RowNode:
    row: LoopRow


@dataclass
class CellNode:
    row: LoopRow
    index: int


@dataclass
class InputNode:
    cell: CellNode


@dataclass
class DataIndex:
    r: int
    c: int


@dataclass
class SecRef:
    """Boshqa bo'lim / forma ma'lumoti (reportFetcher natijasi)."""
    s: Optional[str]
    src: Optional[str]


@dataclass
class SecItem:
    ref: SecRef
    row: Any = None


@dataclass
class SecRowCode:
    item: SecItem


@dataclass
class Undef:
    pass


@dataclass
class Opaque:
    """Ma'nosi muhim bo'lmagan obyekt (jQuery, DOM metodlari) - ishlatilsa Unsupported."""
    what: str


@dataclass
class Thrown:
    obj: dict


@dataclass
class OrgVal:
    """$('#organization_oked').val() - tashkilot maydoni."""
    field: str


@dataclass
class _Jq:
    selector: str


ORG_FIELDS = {'organization_oked': 'oked', 'organization_soato': 'soato', 'organization_inn': 'inn',
              'organization_okpo': 'okpo', 'organization_name': 'name'}


def _numeric(s) -> bool:
    try:
        float(str(s).strip())
        return str(s).strip() != ''
    except ValueError:
        return False


# ------------------------------------------------------------------------------------------------ termlar

def t_num(x) -> Any:
    if isinstance(x, Term):
        return x.t
    if isinstance(x, Const):
        v = x.v
        if v is None or v == '' or v is False:
            return 0
        if v is True:
            return 1
        if isinstance(v, (int, float)):
            return v
        try:
            f = float(str(v))
            return int(f) if f.is_integer() else f
        except ValueError:
            raise Unsupported(f'son emas: {v!r}')
    if isinstance(x, Undef):
        raise Unsupported('aniqlanmagan qiymat arifmetikada')
    raise Unsupported(f'arifmetikada {type(x).__name__}')


def is_num_const(x):
    return isinstance(x, Const) and isinstance(x.v, (int, float)) and not isinstance(x.v, bool)


def flatten_sum(items):
    out = []
    for it in items:
        if isinstance(it, list):
            out.extend(flatten_sum(it))
        elif it == 0:
            continue
        else:
            out.append(it)
    # bir ustundagi bir manba kataklari -> {"r": [...]}
    merged, index = [], {}
    for it in out:
        if isinstance(it, dict) and set(it) <= {'r', 'c', 's', 'src'} and 'r' in it and isinstance(it.get('c'), str):
            key = (it.get('c'), it.get('s'), it.get('src'))
            if key in index:
                cur = merged[index[key]]
                rs = cur['r'] if isinstance(cur['r'], list) else [cur['r']]
                cur['r'] = rs + (it['r'] if isinstance(it['r'], list) else [it['r']])
                continue
            index[key] = len(merged)
            merged.append(dict(it))
        else:
            merged.append(it)
    if not merged:
        return 0
    return merged[0] if len(merged) == 1 else merged


def arith(op, a, b):
    if isinstance(a, Const) and isinstance(b, Const):
        if op == '+' and (isinstance(a.v, str) or isinstance(b.v, str)):
            return Const(f'{js_str(a.v)}{js_str(b.v)}')
        x, y = t_num(a), t_num(b)
        if op == '+':
            return Const(x + y)
        if op == '-':
            return Const(x - y)
        if op == '*':
            return Const(x * y)
        if op == '/':
            return Const(float('nan') if y == 0 else x / y)
        if op == '%':
            return Const(x % y)
    x, y = t_num(a), t_num(b)
    if op == '+':
        return Term(flatten_sum([x, y]))
    if op == '-':
        if y == 0:
            return Term(x)
        return Term({'sub': [x, y]})
    if op == '*':
        if y == 1:
            return Term(x)
        if x == 1:
            return Term(y)
        return Term({'mul': [x, y]})
    if op == '/':
        if y == 1:
            return Term(x)
        return Term({'div': [x, y]})
    if op == '%':
        return Term({'mod': [x, y]})
    raise Unsupported(f'operator {op}')


def rounded(x, n):
    if isinstance(x, Const):
        if isinstance(x.v, (int, float)):
            return Const(round(x.v, n))
        return x
    t = copy.deepcopy(t_num(x))
    if isinstance(t, dict) and 'round' not in t:
        t['round'] = n
        return Term(t)
    if isinstance(t, dict) and t.get('round') == n:
        return Term(t)
    return Term({'sub': [t, 0], 'round': n})


NEG = {'<': '>=', '<=': '>', '>': '<=', '>=': '<', '=': '!=', '!=': '='}
JS_OPS = {'==': '=', '===': '=', '!=': '!=', '!==': '!=', '<': '<', '<=': '<=', '>': '>', '>=': '>='}


def c_and(items):
    flat = []
    for it in items:
        if it is True:
            continue
        if it is False:
            return False
        if isinstance(it, dict) and 'all' in it:
            flat.extend(it['all'])
        else:
            flat.append(it)
    if not flat:
        return True
    return flat[0] if len(flat) == 1 else {'all': flat}


def c_or(items):
    flat = []
    for it in items:
        if it is False:
            continue
        if it is True:
            return True
        if isinstance(it, dict) and 'any' in it:
            flat.extend(it['any'])
        else:
            flat.append(it)
    if not flat:
        return False
    return flat[0] if len(flat) == 1 else {'any': flat}


def combine_in(c):
    """any([org in [a], org in [b]]) -> org in [a, b]."""
    if not (isinstance(c, dict) and 'any' in c):
        return c
    items = c['any']
    if all(isinstance(x, dict) and x.get('op') == 'in' for x in items) and \
            len({json.dumps(x['left'], sort_keys=True) for x in items}) == 1:
        right = []
        for x in items:
            right.extend(x['right'])
        return {'left': items[0]['left'], 'op': 'in', 'right': right}
    return c


def c_not(c):
    if c is True:
        return False
    if c is False:
        return True
    if isinstance(c, dict) and 'op' in c and c['op'] in NEG:
        return {**c, 'op': NEG[c['op']]}
    if isinstance(c, dict) and 'not' in c:
        return c['not']
    if isinstance(c, dict) and 'all' in c:
        return c_or([c_not(x) for x in c['all']])
    if isinstance(c, dict) and 'any' in c:
        return c_and([c_not(x) for x in c['any']])
    return {'not': c}


def to_cond(x):
    if isinstance(x, Cond):
        return x.c
    if isinstance(x, Const):
        return bool(x.v) and not (isinstance(x.v, float) and x.v != x.v)
    if isinstance(x, Term):
        return {'left': x.t, 'op': '!=', 'right': 0}
    raise Unsupported(f'shart sifatida {type(x).__name__}')


def el_cond(c):
    """Ichki {'all': [...]} -> EL ko'rinishi (massiv = VA)."""
    if isinstance(c, dict) and 'all' in c:
        return [el_cond(x) for x in c['all']]
    if isinstance(c, dict) and 'any' in c:
        return {'any': [el_cond(x) for x in c['any']]}
    if isinstance(c, dict) and 'not' in c:
        return {'not': el_cond(c['not'])}
    return c


def js_str(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, list):
        return ','.join(js_str(x) for x in v)
    if v is None:
        return ''
    return str(v)


# ------------------------------------------------------------------------------------------------ bo'lim tuzilishi

class Layout:
    def __init__(self, version: dict):
        self.sections = {s['code']: s for s in version['sections']}

    def body_row(self, section: str, code) -> Optional[dict]:
        s = self.sections.get(section)
        if not s:
            raise Unsupported(f"bo'lim yo'q: {section}")
        for item in s['body']:
            if item.get('row') is not None and str(item['row']) == str(code):
                return item
        return None

    def column(self, section: str, code, index: int) -> str:
        """children[index] -> ustun (children[0] - satr raqami katagi)."""
        if code is None:
            cols = set()
            for item in self.sections[section]['body']:
                cells = item['cells']
                if 0 < index <= len(cells) and 'column' in cells[index - 1]:
                    cols.add(cells[index - 1]['column'])
            if len(cols) != 1:
                raise Unsupported(f'children[{index}] satrlarda turli ustun: {sorted(cols)}')
            return cols.pop()
        row = self.body_row(section, code)
        if row is None:
            raise Unsupported(f"{section}: {code}-satr body'da yo'q")
        cells = row['cells']
        if not (0 < index <= len(cells)) or 'column' not in cells[index - 1]:
            raise Unsupported(f'{section}: {code}-satr children[{index}] ustun emas')
        return cells[index - 1]['column']

    def data_index(self, section: str, r: int, c: int) -> tuple[str, str]:
        rows = [x for x in self.sections[section]['body'] if x.get('row') is not None]
        if r >= len(rows):
            raise Unsupported(f'data-index {r}:{c} satr yo\'q')
        row = rows[r]
        cells = row['cells']
        if not (0 < c <= len(cells)) or 'column' not in cells[c - 1]:
            raise Unsupported(f'data-index {r}:{c} ustun emas')
        return str(row['row']), cells[c - 1]['column']

    def row_codes(self, section: str, code_col: Optional[str] = None) -> list[str]:
        """DOM'dagi satrlar tartibida: kod ustuni katagi bor satrlar kodlari."""
        s = self.sections.get(section)
        if not s:
            raise Unsupported(f"bo'lim yo'q: {section}")
        if code_col is not None and code_col != self.row_code_col(section):
            raise Unsupported(f"{section}: {code_col} kod ustuni emas (dinamik bo'lim)")
        out = []
        for item in s['body']:
            if item.get('row') is None:
                if item.get('template'):
                    raise Unsupported(f"{section}: dinamik satrlar (template)")
                continue
            if code_col is None or any(c.get('column') == code_col for c in item['cells']):
                out.append(str(item['row']))
        return out

    def row_code_col(self, section: str) -> Optional[str]:
        s = self.sections.get(section)
        if not s:
            return None
        for c in s['columns']:
            if c.get('role') == 'row_code':
                return c['key']
        return None


# ------------------------------------------------------------------------------------------------ interpretator

class Frame:
    def __init__(self, parent: Optional['Frame'] = None):
        self.vars: dict = {}
        self.parent = parent
        self.changes: Optional[dict] = None     # _Tracker uchun

    def has(self, name):
        f = self
        while f is not None:
            if name in f.vars or (f.changes is not None and name in f.changes):
                return True
            f = f.parent
        return False

    def lookup(self, name):
        return self if self.has(name) else None

    def get(self, name):
        f = self
        while f is not None:
            if name in f.vars:
                return f.vars[name]
            if f.changes is not None and name in f.changes:
                return f.changes[name]
            f = f.parent
        return None

    def set(self, name, value):
        f = self
        while f is not None:
            if name in f.vars:
                f.vars[name] = value
                return
            if f.changes is not None and (name in f.changes or (f.parent is not None and f.parent.has(name))):
                f.changes[name] = value
                return
            f = f.parent
        # e'lon qilinmagan o'zgaruvchi - JS'da global
        root = self
        while root.parent is not None:
            root = root.parent
        root.vars[name] = value

    def declare(self, name, value):
        self.vars[name] = value


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


@dataclass
class Effects:
    results: list = field(default_factory=list)        # (path_cond, value) - return/throw
    writes: list = field(default_factory=list)         # (row, col, Term) - calc
    each: bool = False


class Interp:
    def __init__(self, layout: Layout, section: Optional[str], funcs: dict, globals_: dict):
        self.layout = layout
        self.section = section
        self.funcs = funcs
        self.globals = {**globals_, 'language': Lang()}
        self.depth = 0
        self.ctx: list = []          # ('fn' | 'cb', path uzunligi)
        self._each = False
        self.compared: dict = {}     # (bo'lim, satr kodi) -> biror marta mos keldimi

    # ---- funksiya chaqiruvi
    def call_function(self, fdef, args: list, eff: Effects, frame: Optional[Frame] = None):
        self.depth += 1
        if self.depth > 12:
            raise Unsupported('chuqur rekursiya')
        self.ctx.append(('fn', 0))
        try:
            fr = Frame(frame or self.globals_frame())
            for i, p in enumerate(fdef['params']):
                if p['type'] == 'AssignmentPattern':
                    name = p['left']['name']
                    val = args[i] if i < len(args) else self.eval(p['right'], fr, eff, [])
                else:
                    name = p['name']
                    val = args[i] if i < len(args) else Undef()
                fr.declare(name, val)
            body = fdef['body']
            if body['type'] != 'BlockStatement':
                return self.eval(body, fr, eff, [])
            local = Effects()
            final = Undef()
            try:
                self.exec_block(body['body'], fr, local, [])
            except ReturnSignal as r:
                final = r.value
            except _PathEnd:
                final = _Collected()
            eff.writes.extend(local.writes)
            return combine_results(local.results, final)
        finally:
            self.ctx.pop()
            self.depth -= 1

    def globals_frame(self):
        fr = Frame()
        fr.vars.update(self.globals)
        return fr

    # ---- operatorlar
    def exec_block(self, stmts, fr, eff, path):
        for st in stmts:
            self.exec(st, fr, eff, path)

    def exec(self, st, fr: Frame, eff: Effects, path):
        t = st['type']
        if t == 'VariableDeclaration':
            for d in st['declarations']:
                if d['id']['type'] != 'Identifier':
                    raise Unsupported('destructuring')
                fr.declare(d['id']['name'], self.eval(d.get('init'), fr, eff, path) if d.get('init') else Undef())
        elif t == 'ExpressionStatement':
            self.eval(st['expression'], fr, eff, path)
        elif t == 'BlockStatement':
            self.exec_block(st['body'], Frame(fr), eff, path)
        elif t == 'IfStatement':
            self.exec_if(st, fr, eff, path)
        elif t == 'ReturnStatement':
            kind, base = self.ctx[-1] if self.ctx else ('fn', 0)
            if kind == 'cb':
                if len(path) > base:
                    raise Unsupported('forEach ichida shartli return')
                raise _CbReturn()
            value = self.eval(st.get('argument'), fr, eff, path) if st.get('argument') else Undef()
            if path:
                eff.results.append((c_and(path), value))
                raise _PathEnd()
            raise ReturnSignal(value)
        elif t == 'ThrowStatement':
            value = self.eval(st.get('argument'), fr, eff, path)
            eff.results.append((c_and(path) if path else True, Thrown(value if isinstance(value, dict) else {'value': value})))
            raise _PathEnd()
        elif t == 'TryStatement':
            try:
                self.exec_block(st['block']['body'], Frame(fr), eff, path)
            except _PathEnd:
                if not path:
                    # throw/return dan keyingi kod (catch) - natija allaqachon olingan
                    raise ReturnSignal(_Collected())
                raise
        elif t == 'EmptyStatement':
            pass
        elif t == 'FunctionDeclaration':
            fr.declare(st['id']['name'], ('fn', st))
        elif t == 'ForStatement':
            sub = Frame(fr)
            if st.get('init'):
                if st['init']['type'] == 'VariableDeclaration':
                    self.exec(st['init'], sub, eff, path)
                else:
                    self.eval(st['init'], sub, eff, path)
            for _ in range(2000):
                if st.get('test'):
                    test = self.eval(st['test'], sub, eff, path)
                    if not isinstance(test, Const):
                        raise Unsupported('for sharti simvolik')
                    if not truthy(test.v):
                        break
                try:
                    self.exec(st['body'], Frame(sub), eff, path)
                except _Break:
                    break
                except _Continue:
                    pass
                if st.get('update'):
                    self.eval(st['update'], sub, eff, path)
            else:
                raise Unsupported('for: juda ko\'p takror')
        elif t == 'BreakStatement':
            raise _Break()
        elif t == 'ContinueStatement':
            raise _Continue()
        elif t in ('ForOfStatement', 'ForInStatement', 'WhileStatement', 'DoWhileStatement'):
            raise Unsupported(f'{t} sikli')
        elif t == 'SwitchStatement':
            raise Unsupported('switch')
        else:
            raise Unsupported(f'operator {t}')

    def exec_if(self, st, fr, eff, path):
        test = self.eval(st['test'], fr, eff, path)
        if isinstance(test, Const):
            branch = st['consequent'] if truthy(test.v) else st.get('alternate')
            if branch:
                self.exec(branch, fr, eff, path)
            return
        if isinstance(test, _Guard):
            # elem.value == R: tsikldagi element shu satrga bog'lanadi
            if test.kind == 'row':
                saved = test.target.code
                test.target.code = test.value
                try:
                    self.exec(st['consequent'], fr, eff, path)
                finally:
                    test.target.code = saved
                if st.get('alternate'):
                    raise Unsupported('satr shartida else')
                return
            if test.kind == 'rowin':
                saved = test.target.code
                try:
                    for code in test.value:
                        test.target.code = code
                        self.exec(st['consequent'], fr, eff, path)
                finally:
                    test.target.code = saved
                if st.get('alternate'):
                    raise Unsupported('satr shartida else')
                return
            if test.kind == 'secrowin':
                saved = test.target.row
                try:
                    for code in test.value:
                        test.target.row = code
                        self.exec(st['consequent'], fr, eff, path)
                finally:
                    test.target.row = saved
                if st.get('alternate'):
                    raise Unsupported('satr shartida else')
                return
            if test.kind == 'secrow':
                saved = test.target.row
                test.target.row = test.value
                try:
                    self.exec(st['consequent'], fr, eff, path)
                finally:
                    test.target.row = saved
                if st.get('alternate'):
                    raise Unsupported('satr shartida else')
                return
        cond = to_cond(test)
        # ikki tarmoq: o'zgaruvchilar birlashtiriladi
        res_then = self._branch(st['consequent'], fr, eff, path + [cond])
        res_else = self._branch(st.get('alternate'), fr, eff, path + [c_not(cond)]) if st.get('alternate') else ({}, False)
        (then_vars, then_end), (else_vars, else_end) = res_then, res_else
        if then_end and else_end:
            raise _PathEnd()
        names = set(then_vars) | set(else_vars)
        for name in names:
            if not fr.has(name):
                continue
            a = then_vars.get(name, fr.get(name))
            b = else_vars.get(name, fr.get(name))
            if then_end:
                a = b
            if else_end:
                b = a
            fr.set(name, merge(cond, a, b))
        if then_end:
            path.append(c_not(cond))       # keyingi kod faqat shart bajarilmaganda ishlaydi
        if else_end:
            path.append(cond)

    def _branch(self, node, fr, eff, path):
        if node is None:
            return {}, False
        tracker = _Tracker(fr)
        try:
            self.exec(node, tracker, eff, path)
            return tracker.changes, False
        except _PathEnd:
            return tracker.changes, True

    # ---- ifodalar
    def eval(self, n, fr, eff, path):
        t = n['type']
        if t == 'Literal':
            if n.get('regex'):
                return Opaque('regex')
            return Const(n['value'])
        if t == 'TemplateLiteral':
            parts = []
            for i, q in enumerate(n['quasis']):
                parts.append(q['value']['cooked'])
                if i < len(n['expressions']):
                    parts.append(self.eval(n['expressions'][i], fr, eff, path))
            return Msg(parts)
        if t == 'Identifier':
            name = n['name']
            if name == 'undefined':
                return Undef()
            if fr.has(name):
                v = fr.get(name)
                return Undef() if v is None else v
            if name in self.funcs:
                return ('fn', self.funcs[name])
            if name in ('document', 'window', 'Math', 'parseFloat', 'parseInt', 'Number', 'isNaN', 'console', '$',
                        'String', 'Array', 'Object', 'JSON'):
                return Opaque(name)
            return Undef()
        if t == 'ThisExpression':
            return Opaque('this')
        if t == 'ArrayExpression':
            items = [self.eval(x, fr, eff, path) for x in n['elements']]
            return Const([x.v if isinstance(x, Const) else x for x in items])
        if t == 'ObjectExpression':
            obj = {}
            for p in n['properties']:
                key = p['key'].get('name') or p['key'].get('value')
                obj[key] = self.eval(p['value'], fr, eff, path)
            return obj
        if t == 'UnaryExpression':
            a = self.eval(n['argument'], fr, eff, path)
            op = n['operator']
            if op == '-':
                if isinstance(a, Const):
                    return Const(-t_num(a))
                return arith('-', Const(0), a)
            if op == '+':
                return a if not isinstance(a, Const) else Const(t_num(a))
            if op == '!':
                if isinstance(a, Const):
                    return Const(not truthy(a.v))
                return Cond(c_not(to_cond(a)))
            if op == 'typeof':
                if isinstance(a, Const):
                    v = a.v
                    if isinstance(v, bool):
                        return Const('boolean')
                    if isinstance(v, (int, float)):
                        return Const('number')
                    if isinstance(v, str):
                        return Const('string')
                    return Const('object')
                if isinstance(a, Undef):
                    return Const('undefined')
                if isinstance(a, Term):
                    return Const('number')
                raise Unsupported('typeof')
            raise Unsupported(f'unar {op}')
        if t == 'BinaryExpression':
            return self.binary(n, fr, eff, path)
        if t == 'LogicalExpression':
            return self.logical(n, fr, eff, path)
        if t == 'ConditionalExpression':
            test = self.eval(n['test'], fr, eff, path)
            if isinstance(test, LangTest):
                a = self.eval(n['consequent'], fr, eff, path)
                b = self.eval(n['alternate'], fr, eff, path)
                return LangPair(a, b) if test.uz_first else LangPair(b, a)
            if isinstance(test, Const):
                return self.eval(n['consequent'] if truthy(test.v) else n['alternate'], fr, eff, path)
            a = self.eval(n['consequent'], fr, eff, path)
            b = self.eval(n['alternate'], fr, eff, path)
            if is_empty_msg(b):
                return Result(test, a)
            if is_empty_msg(a):
                return Result(Cond(c_not(to_cond(test))), b)
            return merge(to_cond(test), a, b)
        if t == 'AssignmentExpression':
            return self.assign(n, fr, eff, path)
        if t == 'UpdateExpression':
            name = n['argument'].get('name')
            if not name:
                raise Unsupported('++ obyektda')
            cur = fr.get(name)
            new = arith('+' if n['operator'] == '++' else '-', cur if cur is not None else Const(0), Const(1))
            fr.set(name, new)
            return new
        if t == 'MemberExpression':
            obj = self.eval(n['object'], fr, eff, path)
            if n.get('computed'):
                key = self.eval(n['property'], fr, eff, path)
                if not isinstance(key, Const):
                    raise Unsupported('hisoblanadigan indeks')
                key = key.v
            else:
                key = n['property']['name']
            return self.member(obj, key)
        if t == 'CallExpression':
            return self.call(n, fr, eff, path)
        if t in ('ArrowFunctionExpression', 'FunctionExpression'):
            return ('closure', n, fr)
        if t == 'AwaitExpression':
            return self.eval(n['argument'], fr, eff, path)
        if t == 'SequenceExpression':
            v = None
            for x in n['expressions']:
                v = self.eval(x, fr, eff, path)
            return v
        if t == 'NewExpression':
            raise Unsupported('new')
        raise Unsupported(f'ifoda {t}')

    def binary(self, n, fr, eff, path):
        op = n['operator']
        a = self.eval(n['left'], fr, eff, path)
        b = self.eval(n['right'], fr, eff, path)
        if op in JS_OPS:
            if isinstance(a, Lang) or isinstance(b, Lang):
                other = b if isinstance(a, Lang) else a
                text = other.v if isinstance(other, Const) else (msg_text(other) if isinstance(other, Msg) else None)
                if text in ('uz', 'ru'):
                    return LangTest(uz_first=(text == 'uz') == (op in ('==', '===')))
                raise Unsupported('til sharti')
            if isinstance(a, RowCode) and op in ('==', '==='):
                return self.guard_row(a, b)
            if isinstance(b, RowCode) and op in ('==', '==='):
                return self.guard_row(b, a)
            if isinstance(a, SecRowCode) and op in ('==', '==='):
                return self.guard_sec(a, b)
            if isinstance(b, SecRowCode) and op in ('==', '==='):
                return self.guard_sec(b, a)
            if isinstance(a, (Undef,)) or isinstance(b, (Undef,)):
                other = b if isinstance(a, Undef) else a
                if isinstance(other, (SecRef, RowSet)):
                    return Const(op in ('!=', '!=='))      # ma'lumot bor deb hisoblanadi
                if isinstance(other, Undef):
                    return Const(op in ('==', '==='))
                raise Unsupported('undefined bilan solishtirish')
            if isinstance(a, Const) and isinstance(b, Const):
                result = js_compare(a.v, op, b.v)
                if op in ('==', '===') and (isinstance(a, RowCodeConst) or isinstance(b, RowCodeConst)):
                    rc, other = (a, b) if isinstance(a, RowCodeConst) else (b, a)
                    if not isinstance(other, RowCodeConst):
                        key = (rc.section, js_str(other.v))
                        self.compared[key] = self.compared.get(key, False) or result
                return Const(result)
            if isinstance(a, OrgVal) or isinstance(b, OrgVal):
                org, other = (a, b) if isinstance(a, OrgVal) else (b, a)
                if isinstance(other, Const) and op in ('==', '===', '!=', '!=='):
                    c = {'left': {'org': org.field}, 'op': 'in', 'right': [js_str(other.v)]}
                    return Cond(c if op in ('==', '===') else c_not(c))
                if isinstance(other, Const) and is_num_const(other):
                    return Cond({'left': {'org': org.field}, 'op': JS_OPS[op], 'right': other.v})
                raise Unsupported('tashkilot maydoni bilan solishtirish')
            for x, y in ((a, b), (b, a)):
                # katak qiymati '×' (bloklangan katak belgisi) bilan solishtirish
                if isinstance(x, Term) and isinstance(y, Const) and isinstance(y.v, str) and not _numeric(y.v):
                    return Const(op in ('!=', '!=='))
            return Cond({'left': t_num(a), 'op': JS_OPS[op], 'right': t_num(b)})
        if op in ('+', '-', '*', '/', '%'):
            if isinstance(a, Const) and isinstance(b, Const):
                return arith(op, a, b)
            if op == '+' and (isinstance(a, Msg) or isinstance(b, Msg) or
                              (isinstance(a, Const) and isinstance(a.v, str)) or (isinstance(b, Const) and isinstance(b.v, str))):
                return Msg(msg_parts(a) + msg_parts(b))
            if isinstance(a, OrgVal):
                a = Term({'org': a.field})
            if isinstance(b, OrgVal):
                b = Term({'org': b.field})
            return arith(op, a, b)
        raise Unsupported(f'binar {op}')

    def guard_row(self, rc: RowCode, other):
        if not isinstance(other, Const):
            raise Unsupported('satr kodi simvolik qiymat bilan')
        if rc.row.code is not None:
            return Const(str(rc.row.code) == js_str(other.v))
        return _Guard('row', rc.row, js_str(other.v))

    def guard_sec(self, sc: SecRowCode, other):
        if not isinstance(other, Const):
            raise Unsupported('bo\'lim satri simvolik qiymat bilan')
        if sc.item.row is not None:
            return Const(str(sc.item.row) == js_str(other.v))
        return _Guard('secrow', sc.item, js_str(other.v))

    def logical(self, n, fr, eff, path):
        op = n['operator']
        a = self.eval(n['left'], fr, eff, path)
        if op == '||':
            if isinstance(a, Const):
                return a if truthy(a.v) else self.eval(n['right'], fr, eff, path)
            b = self.eval(n['right'], fr, eff, path)
            if isinstance(a, _Guard) and isinstance(b, _Guard) and a.target is b.target:
                kind = {'row': 'rowin', 'rowin': 'rowin', 'secrow': 'secrowin', 'secrowin': 'secrowin'}
                if kind.get(a.kind) and kind.get(a.kind) == kind.get(b.kind):
                    vals = (a.value if isinstance(a.value, list) else [a.value]) + \
                        (b.value if isinstance(b.value, list) else [b.value])
                    return _Guard(kind[a.kind], a.target, vals)
            if isinstance(a, _Guard) and isinstance(b, Const) and not truthy(b.v):
                return a
            if isinstance(a, Term) and isinstance(b, Const) and not truthy(b.v):
                return a                       # parseFloat(x) || 0
            if isinstance(a, Msg) and is_empty_msg(b):
                return a
            if isinstance(a, (Term, Cond)) and isinstance(b, (Term, Cond, Const)) and not isinstance(a, Term):
                return Cond(c_or([to_cond(a), to_cond(b)]))
            if isinstance(a, Term) and isinstance(b, Term):
                raise Unsupported('a || b sonlar')
            if isinstance(a, Undef):
                return b
            return Cond(c_or([to_cond(a), to_cond(b)]))
        if op == '&&':
            if isinstance(a, Const):
                return self.eval(n['right'], fr, eff, path) if truthy(a.v) else a
            b = self.eval(n['right'], fr, eff, path)
            if isinstance(a, _Guard) and isinstance(b, Const):
                return a if truthy(b.v) else b
            return Cond(c_and([to_cond(a), to_cond(b)]))
        raise Unsupported(f'mantiqiy {op}')

    def assign(self, n, fr, eff, path):
        op = n['operator']
        target = n['left']
        value = self.eval(n['right'], fr, eff, path)
        if target['type'] == 'Identifier':
            name = target['name']
            if op != '=':
                cur = fr.get(name)
                if cur is None or isinstance(cur, Undef):
                    cur = Const(0) if op in ('+=', '-=') else Const(1)
                if isinstance(cur, Msg) or isinstance(value, Msg):
                    value = Msg(msg_parts(cur) + msg_parts(value))
                else:
                    value = arith(op[0], cur, value)
            fr.set(name, value)
            return value
        if target['type'] == 'MemberExpression':
            obj = self.eval(target['object'], fr, eff, path)
            key = target['property'].get('name') if not target.get('computed') else None
            if key == 'value' and isinstance(obj, DataIndex):
                row, col = self.layout.data_index(self.section, obj.r, obj.c)
                eff.writes.append((path, row, col, value))
                return value
            if key == 'value' and isinstance(obj, InputNode):
                row, col = self.cell_address(obj.cell)
                eff.writes.append((path, row, col, value))
                return value
            if key in ('disabled', 'innerHTML', 'innerText', 'textContent', 'style', 'checked', 'className'):
                return value
            if isinstance(obj, dict):
                obj[key] = value
                return value
            raise Unsupported(f'obyektga yozish .{key}')
        raise Unsupported('yozish')

    def cell_address(self, cell: CellNode):
        row = cell.row
        section = row.section or self.section
        if row.code is None:
            raise Unsupported('har qanday satrga yozish')
        return str(row.code), self.layout.column(section, row.code, cell.index)

    def member(self, obj, key):
        if isinstance(obj, LoopRow):
            if key == 'value':
                return RowCodeConst(obj.code, obj.section or self.section) if obj.code is not None else RowCode(obj)
            if key == 'parentElement':
                return _Parent(obj, 1)
            raise Unsupported(f'element.{key}')
        if isinstance(obj, _Parent):
            if key == 'parentElement':
                return RowNode(obj.row) if obj.level == 1 else Opaque('parent')
            raise Unsupported(f'parentElement.{key}')
        if isinstance(obj, RowNode):
            if key == 'children':
                return _Children(obj.row)
            raise Unsupported(f'satr.{key}')
        if isinstance(obj, _Children):
            if isinstance(key, (int, float)):
                return CellNode(obj.row, int(key))
            raise Unsupported('children[..]')
        if isinstance(obj, CellNode):
            if key == 'children':
                return _CellChildren(obj)
            if key in ('firstElementChild', 'firstChild'):
                return InputNode(obj)
            raise Unsupported(f'katak.{key}')
        if isinstance(obj, _CellChildren):
            if key == 0:
                return InputNode(obj.cell)
            raise Unsupported(f'katak.children[{key}]')
        if isinstance(obj, InputNode):
            if key == 'value':
                return self.cell_term(obj.cell)
            raise Unsupported(f'input.{key}')
        if isinstance(obj, DataIndex):
            if key == 'value':
                row, col = self.layout.data_index(self.section, obj.r, obj.c)
                return Term({'r': num_code(row), 'c': col})
            raise Unsupported(f'data-index.{key}')
        if isinstance(obj, SecItem):
            code_col = self.layout.row_code_col(obj.ref.s) if obj.ref.s else None
            if key == 'row' or (key == (code_col or 'g1')):
                return RowCodeConst(obj.row, obj.ref.s) if obj.row is not None else SecRowCode(obj)
            if isinstance(key, str) and re.fullmatch(r'g\d+', key):
                if obj.row is None:
                    raise Unsupported("bo'lim ma'lumoti satrsiz")
                term = {'r': num_code(obj.row), 'c': key}
                if obj.ref.s:
                    term['s'] = obj.ref.s
                if obj.ref.src:
                    term['src'] = obj.ref.src
                return Term(term)
            raise Unsupported(f"bo'lim elementi .{key}")
        if isinstance(obj, Const):
            v = obj.v
            if key == 'length' and isinstance(v, (list, str)):
                return Const(len(v))
            if isinstance(v, list) and isinstance(key, (int, float)):
                x = v[int(key)] if int(key) < len(v) else None
                return x if is_obj(x) else Const(x)
            if isinstance(v, dict):
                return Const(v.get(key))
            return _Method(obj, key)
        if isinstance(obj, dict):
            return obj.get(key, Undef())
        if isinstance(obj, (Term, Msg, RowSet, SecRef, Opaque, Cond)):
            return _Method(obj, key)
        if isinstance(obj, Thrown):
            return obj.obj.get(key, Undef())
        if isinstance(obj, Undef):
            raise Unsupported(f'undefined.{key}')
        raise Unsupported(f'{type(obj).__name__}.{key}')

    def cell_term(self, cell: CellNode):
        row = cell.row
        section = row.section or self.section
        if section is None:
            raise Unsupported("DOM katagi yakuniy tekshiruvda (bo'lim noma'lum)")
        col = self.layout.column(section, row.code, cell.index)
        if row.code is None:
            self._each = True
            return Term({'c': col})
        return Term({'r': num_code(row.code), 'c': col})

    def call(self, n, fr, eff, path):
        callee = n['callee']
        args_nodes = n['arguments']
        if callee['type'] == 'MemberExpression':
            obj = self.eval(callee['object'], fr, eff, path)
            name = callee['property']['name'] if not callee.get('computed') else None
            if isinstance(obj, Opaque):
                return self.builtin(obj.what, name, args_nodes, fr, eff, path)
            if name == 'forEach':
                return self.for_each(obj, args_nodes[0], fr, eff, path)
            args = [self.eval(a, fr, eff, path) for a in args_nodes]
            if name in ('some', 'every', 'filter', 'map', 'find') and isinstance(obj, Const) and \
                    isinstance(obj.v, list) and args and isinstance(args[0], tuple):
                return self.list_hof(obj.v, name, args[0], eff)
            return self.method(obj, name, args)
        fn = self.eval(callee, fr, eff, path)
        args = [self.eval(a, fr, eff, path) for a in args_nodes]
        if isinstance(fn, Opaque):
            return self.builtin_fn(fn.what, args)
        if isinstance(fn, tuple) and fn[0] == 'fn':
            return self.call_function(fn[1], args, eff)
        if isinstance(fn, tuple) and fn[0] == 'closure':
            return self.call_function(fn[1], args, eff, fn[2])
        name = callee.get('name')
        if name in ('lang',):
            return Lang()
        raise Unsupported(f'noma\'lum funksiya {name or callee["type"]}')

    def list_hof(self, items, name, fn, eff):
        fdef = fn[1]
        frame = fn[2] if fn[0] == 'closure' else None
        results = [self.call_function(fdef, [x if is_obj(x) else Const(x), Const(i)], eff, frame)
                   for i, x in enumerate(items)]
        if name in ('map',):
            return Const([r.v if isinstance(r, Const) and not isinstance(r, RowCodeConst) else r for r in results])
        if all(isinstance(r, Const) for r in results):
            flags = [truthy(r.v) for r in results]
            if name == 'some':
                return Const(any(flags))
            if name == 'every':
                return Const(all(flags))
            if name == 'filter':
                return Const([x for x, f in zip(items, flags) if f])
            if name == 'find':
                return next((x if is_obj(x) else Const(x) for x, f in zip(items, flags) if f), Undef())
        guards = [r for r in results if isinstance(r, _Guard)]
        if guards and len(guards) == len([r for r in results if not (isinstance(r, Const) and not truthy(r.v))]) \
                and name == 'some' and len({(g.kind, id(g.target)) for g in guards}) == 1:
            g = guards[0]
            kind = {'row': 'rowin', 'secrow': 'secrowin'}.get(g.kind)
            if kind:
                return _Guard(kind, g.target, [x.value for x in guards])
        if name in ('some', 'every'):
            conds = [to_cond(r) for r in results]
            return Cond(combine_in(c_or(conds)) if name == 'some' else c_and(conds))
        raise Unsupported(f'.{name}(...) simvolik')

    def builtin_fn(self, what, args):
        if what == '$':
            sel = args[0].v if args and isinstance(args[0], Const) else None
            if not isinstance(sel, str):
                raise Unsupported('$() selektor')
            return _Jq(sel.strip())
        if what in ('parseFloat', 'Number', 'parseInt'):
            a = args[0]
            if isinstance(a, Const):
                try:
                    f = float(str(a.v).strip()) if a.v not in (None, '') else float('nan')
                except ValueError:
                    f = float('nan')
                if what == 'parseInt' and f == f:
                    f = float(int(f))
                return Const(int(f) if f == f and f.is_integer() else f)
            if isinstance(a, Term):
                return a
            if isinstance(a, OrgVal):
                return Term({'org': a.field})
            if isinstance(a, RowCode):
                raise Unsupported('satr kodi soni (each bo\'lmagan sikl)')
            raise Unsupported(f'{what}({type(a).__name__})')
        if what == 'isNaN':
            a = args[0]
            if isinstance(a, Term):
                return Const(False)
            raise Unsupported('isNaN')
        if what == 'String':
            return args[0]
        raise Unsupported(f'{what}()')

    def builtin(self, what, name, args_nodes, fr, eff, path):
        args = [self.eval(a, fr, eff, path) for a in args_nodes]
        if what == 'document':
            if name == 'querySelectorAll':
                sel = args[0].v if isinstance(args[0], Const) else (msg_text(args[0]) if isinstance(args[0], Msg) else None)
                m = re.fullmatch(r'\[data-column_id=["\']?(g\d+)["\']?\]', (sel or '').strip())
                if m:
                    return RowSet(m.group(1), self.section)
                raise Unsupported(f'querySelectorAll({sel})')
            if name == 'querySelector':
                sel = args[0].v if isinstance(args[0], Const) else (msg_text(args[0]) if isinstance(args[0], Msg) else None)
                m = re.fullmatch(r'\[data-index=["\']?(\d+):(\d+)["\']?\]', (sel or '').strip())
                if m:
                    return DataIndex(int(m.group(1)), int(m.group(2)))
                raise Unsupported(f'querySelector({sel})')
            raise Unsupported(f'document.{name}')
        if what == 'Math':
            if name == 'abs':
                a = args[0]
                return Const(abs(t_num(a))) if isinstance(a, Const) else Term({'abs': t_num(a)})
            if name in ('min', 'max'):
                if all(isinstance(a, Const) for a in args):
                    return Const((min if name == 'min' else max)(t_num(a) for a in args))
                return Term({name: [t_num(a) for a in args]})
            if name == 'round':
                return rounded(args[0], 0)
            raise Unsupported(f'Math.{name}')
        if what == 'console':
            return Undef()
        if what == 'Array' and name == 'isArray':
            return Const(isinstance(args[0], Const) and isinstance(args[0].v, list))
        if what == 'window' and name in ('reportFetcher', 'newreporttypeFetcher'):
            raise Unsupported('funksiya ichida reportFetcher')
        raise Unsupported(f'{what}.{name}')

    def method(self, obj, name, args):
        if isinstance(obj, _Jq):
            sel = obj.selector.lstrip('#')
            if name in ('val', 'text') and sel in ORG_FIELDS:
                return OrgVal(ORG_FIELDS[sel])
            if name == 'val' and sel == 'year':
                return Term({'year': 1})
            raise Unsupported(f'$({obj.selector}).{name}()')
        if isinstance(obj, OrgVal):
            if name in ('toString', 'trim'):
                return obj
            if name == 'startsWith' and args and isinstance(args[0], Const):
                return Cond({'left': {'org': obj.field}, 'op': 'in', 'right': [f'{js_str(args[0].v)}*']})
            if name == 'includes' and args and isinstance(args[0], Const):
                raise Unsupported('tashkilot maydoni includes')
            raise Unsupported(f'tashkilot maydoni .{name}()')
        if name == 'toFixed':
            n = int(args[0].v) if args and isinstance(args[0], Const) else 0
            return rounded(obj, n)
        if isinstance(obj, Const):
            v = obj.v
            if name == 'join' and isinstance(v, list):
                sep = args[0].v if args else ','
                return Const(sep.join(js_str(x) for x in v))
            if name == 'includes':
                other = args[0]
                if isinstance(other, Const):
                    return Const(other.v in v if isinstance(v, list) else str(other.v) in str(v))
                if isinstance(other, RowCode) and isinstance(v, list):
                    return _Guard('rowin', other.row, [js_str(x) for x in v])
                raise Unsupported('includes simvolik')
            if name == 'indexOf' and isinstance(args[0], Const):
                return Const(v.index(args[0].v) if args[0].v in v else -1)
            if name == 'toString':
                return Const(js_str(v))
            if name in ('trim',):
                return Const(str(v).strip())
        if isinstance(obj, Term) and name in ('toString', 'trim'):
            return obj
        raise Unsupported(f'.{name}() {type(obj).__name__}')

    def for_each(self, coll, fn_node, fr, eff, path):
        if fn_node['type'] not in ('ArrowFunctionExpression', 'FunctionExpression'):
            fn = self.eval(fn_node, fr, eff, path)
            if isinstance(fn, tuple) and fn[0] in ('fn', 'closure'):
                fn_node = fn[1]
            else:
                raise Unsupported('forEach(funksiya emas)')
        params = [p['name'] for p in fn_node['params']]

        def run(item, index=None):
            sub = Frame(fr)
            if params:
                sub.declare(params[0], item)
            if len(params) > 1:
                sub.declare(params[1], index if index is not None else Undef())
            body = fn_node['body']
            self.ctx.append(('cb', len(path)))
            try:
                if body['type'] == 'BlockStatement':
                    self.exec_block(body['body'], sub, eff, list(path))
                else:
                    self.eval(body, sub, eff, path)
            except _CbReturn:
                pass
            finally:
                self.ctx.pop()

        if isinstance(coll, RowSet):
            if coll.section is None:
                raise Unsupported("DOM satrlari yakuniy tekshiruvda (bo'lim noma'lum)")
            # sikl bo'limning haqiqiy satrlari ustida yoyiladi (DOM tartibida)
            for code in self.layout.row_codes(coll.section, coll.code_col):
                run(LoopRow(code, coll.section))
            return Undef()
        if isinstance(coll, SecRef):
            # faqat joriy hisobot bo'limlari yoyiladi: o'tgan yil hisobotining tuzilishi (versiyasi) boshqa
            if coll.s and coll.s in self.layout.sections and not coll.src:
                try:
                    codes = self.layout.row_codes(coll.s)
                except Unsupported:
                    codes = None
                if codes is not None:
                    for code in codes:
                        run(SecItem(coll, row=code))
                    return Undef()
            run(SecItem(coll))
            return Undef()
        if isinstance(coll, Const) and isinstance(coll.v, list):
            for i, x in enumerate(coll.v):
                run(x if is_obj(x) else Const(x), Const(i))
            return Undef()
        raise Unsupported(f'forEach {type(coll).__name__}')


class _PathEnd(Exception):
    pass


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


@dataclass
class _Collected:
    pass


@dataclass
class _Guard:
    kind: str
    target: Any
    value: Any


@dataclass
class _Parent:
    row: LoopRow
    level: int


@dataclass
class _Children:
    row: LoopRow


@dataclass
class _CellChildren:
    cell: CellNode


@dataclass
class _Method:
    obj: Any
    name: str


class _Tracker(Frame):
    """Shartli tarmoq: tashqi o'zgaruvchilarga yozishlar alohida (changes) yig'iladi."""

    def __init__(self, base: Frame):
        super().__init__(base)
        self.changes = {}


class _CbReturn(Exception):
    pass


def is_obj(x):
    return isinstance(x, (Term, Cond, Msg, LangPair, RowSet, SecRef, LoopRow, dict, Undef, Opaque, Const, RowCode,
                          SecItem, tuple))


def combine_results(results, final):
    """Funksiyaning shartli return/throw'lari + oxirgi qiymat -> bitta qiymat (odatda Result)."""
    if not results:
        return final
    items = []
    for c, v in results:
        if isinstance(v, Thrown):
            v = LangPair(v.obj.get('error_uz', Const('')), v.obj.get('error_ru', Const('')))
        items.append((c, v))
    if not isinstance(final, _Collected):
        items.append((c_not(c_or([c for c, _ in items])), final))
    msgs = [(c, v) for c, v in items if isinstance(v, (Msg, LangPair, Result)) and not is_empty_msg(v)]
    others = [(c, v) for c, v in items if (c, v) not in msgs and not is_empty_msg(v)]
    if msgs:
        if others:
            raise Unsupported('funksiya ham xabar, ham son qaytaradi')
        if len(msgs) > 1:
            raise Unsupported(f'{len(msgs)} xil xabar (bir nechta qoidaga ajratish kerak)')
        c, v = msgs[0]
        if isinstance(v, Result):
            return Result(Cond(c_and([c, to_cond(v.fail)])), v.msg)
        return Result(Cond(c), v)
    # sonli/mantiqiy qiymat: shartlar zanjiri
    value = None
    for c, v in reversed(items):
        value = v if value is None else merge(c, v, value)
    if isinstance(value, _Choice):
        raise Unsupported('funksiya shartga qarab turli son qaytaradi')
    return value


def merge(cond, a, b):
    """if (cond) x = a else x = b."""
    if a == b:
        return a
    if a is None or isinstance(a, Undef):
        return b
    if b is None or isinstance(b, Undef):
        return a
    if isinstance(a, (RowCodeConst, RowCodeAny)) and isinstance(b, (RowCodeConst, RowCodeAny)):
        return RowCodeAny()
    if isinstance(a, Const) and isinstance(b, Const) and isinstance(a.v, bool) and isinstance(b.v, bool):
        return Cond(cond if a.v else c_not(cond))
    if isinstance(a, Const) and isinstance(a.v, bool) and isinstance(b, Cond):
        return Cond(c_or([cond, b.c]) if a.v else c_and([c_not(cond), b.c]))
    if isinstance(b, Const) and isinstance(b.v, bool) and isinstance(a, Cond):
        return Cond(c_and([cond, a.c]) if not b.v else c_or([c_not(cond), a.c]))
    if isinstance(a, Cond) and isinstance(b, Cond):
        return Cond(c_or([c_and([cond, a.c]), c_and([c_not(cond), b.c])]))
    # sonli qiymat: xato bo'lgan holatdagi qiymati (faqat xabar uchun) - "guvoh"
    if isinstance(b, Const) and not isinstance(a, Const):
        return a
    if isinstance(a, Const) and not isinstance(b, Const):
        return b
    if isinstance(a, Msg) or isinstance(b, Msg):
        return a if isinstance(a, Msg) else b
    return _Choice(cond, a, b)


@dataclass
class _Choice:
    cond: Any
    a: Any
    b: Any


def truthy(v):
    if isinstance(v, float) and v != v:
        return False
    return bool(v)


def js_compare(a, op, b):
    def norm(x):
        if isinstance(x, str):
            try:
                return float(x)
            except ValueError:
                return x
        return x
    x, y = norm(a), norm(b)
    try:
        if op in ('==', '==='):
            return x == y
        if op in ('!=', '!=='):
            return x != y
        return {'<': x < y, '<=': x <= y, '>': x > y, '>=': x >= y}[op]
    except TypeError:
        return False


def num_code(code):
    s = js_str(code)
    return int(s) if s.isdigit() and not s.startswith('0') else s


def is_empty_msg(x):
    return isinstance(x, Const) and x.v in ('', None) or isinstance(x, Undef) or \
        (isinstance(x, Msg) and all(isinstance(p, str) and p == '' for p in x.parts))


def msg_parts(x):
    if isinstance(x, Msg):
        return list(x.parts)
    if isinstance(x, Const) and isinstance(x.v, str):
        return [x.v]
    return [x]


def msg_text(m: Msg):
    out = []
    for p in m.parts:
        if isinstance(p, str):
            out.append(p)
        elif isinstance(p, Const):
            out.append(js_str(p.v))
        else:
            return None
    return ''.join(out)


# ------------------------------------------------------------------------------------------------ fayl tahlili

def preprocess(src: str) -> str:
    return re.sub(r'\?\.(?!\d)', '.', src)


def walk(node, visit, parents=()):
    if isinstance(node, dict):
        if 'type' in node:
            visit(node, parents)
            parents = parents + (node,)
        for k, v in node.items():
            if k in ('loc', 'range'):
                continue
            walk(v, visit, parents)
    elif isinstance(node, list):
        for x in node:
            walk(x, visit, parents)


def callee_name(call):
    c = call['callee']
    if c['type'] == 'Identifier':
        return c['name']
    if c['type'] == 'MemberExpression' and not c.get('computed'):
        return c['property']['name']
    return None


def to_plain(node):
    return json.loads(json.dumps(node, default=lambda o: o.__dict__ if hasattr(o, '__dict__') else str(o)))


@dataclass
class RuleOut:
    spec: dict
    kind: str = 'check'
    severity: Optional[str] = None
    needs_comment: bool = False
    note: str = ''
    section: Optional[str] = None


class FileConverter:
    def __init__(self, path: pathlib.Path, form: str, layout: Layout, sources: dict, src_text: str):
        self.path = path
        self.form = form
        self.layout = layout
        self.sources = sources          # umumiy: nom -> ta'rif (fayllar bo'yicha)
        self.src = src_text
        self.ast = to_plain(esprima.parseScript(preprocess(src_text), {'range': True}).toDict())
        m = re.match(rf'logic_{form}_(\d+)\.js$', path.name)
        self.section_no = int(m.group(1)) if m else None
        sec = f'form_{form}_{self.section_no}'
        self.section = sec if sec in layout.sections else None
        self.funcs: dict = {}
        self.globals: dict = {}
        self.unsupported: list = []
        self.rules: list[RuleOut] = []

    def text(self, node):
        a, b = node['range']
        return preprocess(self.src)[a:b]

    # ---- 1) funksiyalar va bo'lim o'zgaruvchilari
    def collect(self):
        def visit(n, parents):
            if n['type'] == 'FunctionDeclaration' and n.get('id'):
                self.funcs[n['id']['name']] = n
            elif n['type'] == 'VariableDeclarator' and n['id']['type'] == 'Identifier' and n.get('init') and \
                    n['init']['type'] in ('ArrowFunctionExpression', 'FunctionExpression'):
                self.funcs[n['id']['name']] = n['init']
        walk(self.ast, visit)
        self.collect_fetchers()
        self.collect_constants()

    def collect_constants(self):
        """Fayl darajasidagi o'zgarmaslar: let exceptedOrgs = [...], const org_inn = parseInt($(...).val())."""
        self.const_decls = []

        def visit(n, parents):
            if n['type'] != 'VariableDeclarator' or n['id']['type'] != 'Identifier':
                return
            if any(p['type'] in ('FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression') and
                   not self._is_ready_callback(p, parents) for p in parents):
                return
            name = n['id']['name']
            if name in self.globals or name in self.funcs:
                return
            if not n.get('init'):
                # let prev; - keyin boshqa yo'l bilan to'ldiriladi (masalan eval(last_year_report)): noma'lum
                self.globals[name] = Opaque(f'aniqlanmagan global {name}')
                return
            if n['init']['type'] in ('ArrowFunctionExpression', 'FunctionExpression'):
                return
            it = Interp(self.layout, None, self.funcs, self.globals)
            try:
                value = it.eval(n['init'], it.globals_frame(), Effects(), [])
            except (Unsupported, RecursionError, KeyError, TypeError):
                self.globals[name] = Opaque(f'aniqlanmagan global {name}')
                return
            if isinstance(value, (Const, OrgVal, Term)):
                self.globals[name] = value
                self.const_decls.append(self.text(n))
            else:
                self.globals[name] = Opaque(f'aniqlanmagan global {name}')
        walk(self.ast, visit)

    @staticmethod
    def _is_ready_callback(node, parents):
        """$(document).ready(() => {...}) va addEventListener(..., function () {...}) - fayl qobig'i."""
        for p in parents:
            if p['type'] == 'CallExpression' and node in p.get('arguments', []):
                return callee_name(p) in ('ready', 'addEventListener')
        return False

    def collect_fetchers(self):
        """reportFetcher('form_X_N', yil, davr) -> natija yoziladigan o'zgaruvchi -> SecRef."""
        found = []

        def visit(n, parents):
            if n['type'] == 'CallExpression' and callee_name(n) == 'reportFetcher':
                found.append((n, parents))
        walk(self.ast, visit)
        for call, parents in found:
            args = call['arguments']
            if not args or args[0]['type'] != 'Literal':
                self.unsupported.append(('reportFetcher', self.text(call)[:120], 'argument literal emas'))
                continue
            section = args[0]['value']
            year = self.text(args[1]) if len(args) > 1 else ''
            period = self.text(args[2]) if len(args) > 2 else ''
            ref = self.make_ref(section, year, period)
            # natija o'zgaruvchisi: then(...) ichida X = elem.data_report yoki let P = await ...; P.forEach(e => X = e.data_report)
            targets = set()
            scope = None
            for p in reversed(parents):
                if p['type'] == 'CallExpression' and callee_name(p) == 'then':
                    scope = p['arguments'][0] if p['arguments'] else None
                    break
            if scope is None:
                for p in reversed(parents):
                    if p['type'] == 'VariableDeclarator':
                        holder = p['id']['name']

                        def v2(n, _):
                            if n['type'] == 'CallExpression' and callee_name(n) == 'forEach' and \
                                    n['callee']['object'].get('name') == holder:
                                self._data_report_targets(n['arguments'][0], targets)
                        walk(self.ast, v2)
                        break
            else:
                self._data_report_targets(scope, targets)
            if not targets:
                self.unsupported.append(('reportFetcher', section, "natija o'zgaruvchisi topilmadi"))
            for name in targets:
                self.globals[name] = ref

        # newreportFetcher(forma, yil, davr) -> forEach(elem => { if (elem.form_json_id == 'form_X_N') V = elem.data_report })
        def visit_all(n, parents):
            if n['type'] != 'IfStatement':
                return
            t = n['test']
            if t['type'] != 'BinaryExpression' or t['operator'] not in ('==', '===') or \
                    t['right']['type'] != 'Literal' or t['left']['type'] != 'MemberExpression' or \
                    t['left'].get('computed') or t['left']['property']['name'] != 'form_json_id':
                return
            section = t['right']['value']
            if not re.fullmatch(rf'form_{self.form}_\d+', str(section)):
                return
            targets = set()
            self._data_report_targets(n['consequent'], targets)
            for name in targets:
                self.globals[name] = SecRef(s=section, src=None)
        walk(self.ast, visit_all)

    @staticmethod
    def _data_report_targets(node, targets):
        def visit(n, _):
            if n['type'] == 'AssignmentExpression' and n['left']['type'] == 'Identifier' and \
                    n['right']['type'] == 'MemberExpression' and not n['right'].get('computed') and \
                    n['right']['property']['name'] == 'data_report':
                targets.add(n['left']['name'])
        walk(node, visit)

    def make_ref(self, section: str, year: str, period: str) -> SecRef:
        m = re.fullmatch(r'form_(\d+)_(\d+)', section)
        if not m:
            raise Unsupported(f'bo\'lim nomi {section}')
        form = m.group(1)
        year = re.sub(r'\s+', '', year)
        period = re.sub(r'\s+', '', period)
        prev_year = year.endswith('-1')
        per = LEGACY_PERIODS.get(period)
        # 602 yillik: aniq "yillik" davr ham joriy davr bilan bir xil
        same_period = 'period_id' in period or (form == self.form and per == {'type': 'annual', 'number': 1})
        if form == self.form and not prev_year and same_period:
            return SecRef(s=section, src=None)
        if form == self.form and prev_year and same_period:
            return SecRef(s=section, src='prev_year')
        # boshqa forma: sources ga ta'rif
        name = f"f{form}_{m.group(2)}" + ('_py' if prev_year else '') + (f'_p{period}' if per and not same_period else '')
        if section == 'form_622_4' and per == {'type': 'quarter', 'number': 4} and not prev_year:
            name = 'fx4'          # qoidalar faylidagi mavjud manba
        if name not in self.sources:
            self.sources[name] = {
                'form': form, 'section': section, 'year': -1 if prev_year else 0,
                **({'period': per} if per else {}),
                'note': f'{self.path.name}: reportFetcher({section!r}, {year}, {period})'
                        + ('' if per or same_period else " - DAVR ANIQLANMADI, qo'lda to'ldiring"),
            }
        return SecRef(s=None, src=name)

    # ---- 2) qoidalar
    def convert(self):
        self.collect()
        wrappers = []

        def visit(n, parents):
            if n['type'] == 'CallExpression' and callee_name(n) in ('errorChiqar', 'errorChiqarDop') and \
                    n['callee']['type'] == 'Identifier':
                submit = any(self._is_submit_handler(p) for p in parents)
                wrappers.append((n, submit))
        walk(self.ast, visit)
        # let dl03 = dop_logic03(104, "g3"); ... errorChiqar(dl03) - o'zgaruvchi orqali
        decl = {}

        def visit_decl(n, parents):
            if n['type'] == 'VariableDeclarator' and n['id']['type'] == 'Identifier' and n.get('init') and \
                    n['init']['type'] == 'CallExpression' and n['init']['callee']['type'] == 'Identifier':
                decl[n['id']['name']] = n['init']
            if n['type'] == 'AssignmentExpression' and n['operator'] == '=' and n['left']['type'] == 'Identifier' and \
                    n['right']['type'] == 'CallExpression' and n['right']['callee']['type'] == 'Identifier':
                decl[n['left']['name']] = n['right']
        walk(self.ast, visit_decl)
        seen = set()
        for call, submit in wrappers:
            severity = 'error' if callee_name(call) == 'errorChiqar' else 'warning'
            for arg in call['arguments']:
                if arg['type'] == 'Identifier' and arg['name'] in decl:
                    arg = decl[arg['name']]
                key = (self.text(arg), severity)
                if key in seen:
                    continue
                seen.add(key)
                self.convert_call(arg, severity, submit)
        self.convert_calcs()
        self.convert_locks()
        self.convert_sanitize()
        self.simplify_calcs()

    def simplify_calcs(self):
        """Siklda har qadamda yaxlitlangan yig'indi: qiymatlar sanitize aniqligida bo'lsa, oraliq yaxlitlash
        hech narsani o'zgartirmaydi - bitta yig'indi + oxirida round."""
        prec = next((r.spec['precision'] for r in self.rules if r.kind == 'sanitize'), None)
        if prec is None:
            return

        def leaves(t):
            if isinstance(t, dict) and set(t) <= {'sub', 'round'} and isinstance(t.get('sub'), list) and \
                    len(t['sub']) == 2 and t['sub'][1] == 0 and (t.get('round') is None or t['round'] >= prec):
                return leaves(t['sub'][0])
            if isinstance(t, list):
                out = []
                for x in t:
                    sub = leaves(x)
                    if sub is None:
                        return None
                    out.extend(sub)
                return out
            if isinstance(t, dict) and 'c' in t and set(t) <= {'r', 'c', 's', 'src', 'round'} and \
                    (t.get('round') is None or t['round'] >= prec):
                return [{k: v for k, v in t.items() if k != 'round'}]
            return None

        for r in self.rules:
            if r.kind != 'calc' or r.spec.get('round') is None or r.spec['round'] < prec:
                continue
            flat = leaves(r.spec['value'])
            if flat:
                r.spec['value'] = flatten_sum(flat)

    def prelude(self) -> dict:
        """Node'dagi solishtirish testi uchun: funksiyalar matni, o'zgarmaslar, bo'lim o'zgaruvchilari."""
        funcs = []
        for name, node in self.funcs.items():
            if node['type'] == 'FunctionDeclaration':
                funcs.append(self.text(node))
            else:
                funcs.append(f'var {name} = {self.text(node)};')
        refs = {name: {'s': v.s, 'src': v.src} for name, v in self.globals.items() if isinstance(v, SecRef)}
        return {'functions': '\n'.join(funcs), 'constants': [f'var {t};' for t in getattr(self, 'const_decls', [])],
                'refs': refs}

    def _is_submit_handler(self, node):
        if node['type'] == 'CallExpression' and callee_name(node) == 'addEventListener':
            obj = node['callee']['object']
            return 'btn-all-logic' in self.text(obj)
        return False

    def convert_call(self, arg, severity, submit):
        label = self.text(arg)
        try:
            if arg['type'] != 'CallExpression' or arg['callee']['type'] != 'Identifier':
                raise Unsupported('chaqiruv emas')
            fname = arg['callee']['name']
            fdef = self.funcs.get(fname)
            if fdef is None:
                raise Unsupported(f'funksiya topilmadi: {fname}')
            # satrsiz bo'lim (titul, yakuniy qism) - DOM yo'q, qoidalar yuborishda (section: null)
            if self.section and not self.layout.sections[self.section]['body']:
                submit = True
            section = None if submit else self.section
            if not submit and section is None:
                raise Unsupported("fayl bo'limi versiyada yo'q")
            it = Interp(self.layout, section, self.funcs, self.globals)
            it._each = False
            g = it.globals_frame()
            g.declare('language', Lang())
            args = [it.eval(a, g, Effects(), []) for a in arg['arguments']]
            eff = Effects()
            value = it.call_function(fdef, args, eff)
            if DEBUG and DEBUG in label:
                print('DEBUG', label, '\n  args:', args, '\n  value:', value, '\n  globals:', self.globals)
            if not isinstance(value, Result):
                missed = [f'{code} ({sec})' for (sec, code), hit in it.compared.items() if not hit]
                if missed:
                    raise Unsupported("shart doim yolg'on - satr bo'limda yo'q, eski tizimda ham ishlamagan: "
                                      + ', '.join(missed[:4]))
            spec = self.build(value, eff, it._each)
            missed = [f'{code} ({sec})' for (sec, code), hit in it.compared.items() if not hit]
            note_extra = ''
            if missed:
                # solishtiriladigan tomon faqat yo'q satr sababli o'zgarmas bo'lib qolgan - qoida ma'nosiz
                if any(isinstance(spec.get(k), (int, float)) and spec.get(k) == 0 for k in ('left', 'right')) or \
                        spec.get('op') == 'fail':
                    raise Unsupported("qoida aynigan: solishtiriladigan satr bo'limda yo'q (eski tizimda ham): "
                                      + ', '.join(missed[:4]))
                note_extra = f" | DIQQAT: bo'limda yo'q satrlar 0 deb olindi: {', '.join(missed[:6])}"
            rule = RuleOut(spec=spec, severity=severity, needs_comment=severity == 'warning',
                           note=f'{self.path.name} {label}{note_extra}', section=section)
            rule.harness = {'file': self.path.name, 'call': label, 'dom_section': self.section}
            self.rules.append(rule)
        except Unsupported as e:
            self.unsupported.append((self.path.name, label[:160], str(e)))
        except RecursionError:
            self.unsupported.append((self.path.name, label[:160], 'rekursiya'))

    def build(self, value, eff: Effects, each: bool) -> dict:
        if isinstance(value, (LangPair, Msg)) and not is_empty_msg(value):
            raise Unsupported('shartsiz xabar qaytaradi')
        if not isinstance(value, Result):
            if isinstance(value, _Choice):
                raise Unsupported('qaytariladigan qiymat shartli (ikki xil xabar)')
            raise Unsupported(f'xato qaytaradigan tarmoq topilmadi ({type(value).__name__})')
        res = value
        if is_empty_msg(res.msg):
            raise Unsupported("xabar bo'sh")
        fail = to_cond(res.fail)
        if fail is False:
            raise Unsupported('shart hech qachon bajarilmaydi')
        if fail is True:
            raise Unsupported('shart doim bajariladi')
        rows = None
        rolled = reroll(fail)
        if rolled is not None:
            fail, rows = rolled
            order = {c: i for i, c in enumerate(self.layout.row_codes(self.section))} if self.section else {}
            rows = sorted(rows, key=lambda r: order.get(r, 10 ** 9))
        spec = assertion_from_fail(fail)
        if rows is not None:
            spec = {'each': {'rows': [num_code(r) for r in rows]}, **spec}
        spec['msg'] = self.messages(res.msg, spec, rows)
        return spec

    def messages(self, msg, spec, rows):
        if isinstance(msg, LangPair):
            uz, ru = msg.uz, msg.ru
        else:
            uz = ru = msg
        out = {}
        for lang, m in (('uz', uz), ('ru', ru)):
            text = render_msg(m, spec, rows)
            if text:
                out[lang] = text
        if not out:
            raise Unsupported("xabar matni yo'q")
        return out

    # ---- calc: focusout ichidagi errorChiqar'dan tashqari chaqiruvlar (data-index ga yozadi)
    def convert_calcs(self):
        handlers = []

        def visit(n, parents):
            if n['type'] == 'CallExpression' and callee_name(n) == 'on' and len(n['arguments']) >= 3 and \
                    n['arguments'][0].get('value') in ('focusout', 'change', 'input', 'keyup'):
                handlers.append(n['arguments'][-1])
        walk(self.ast, visit)
        seen = set()
        calc_targets = {}
        for h in handlers:
            for st in h['body'].get('body', []):
                if st['type'] != 'ExpressionStatement' or st['expression']['type'] != 'CallExpression':
                    continue
                call = st['expression']
                name = callee_name(call)
                if call['callee']['type'] != 'Identifier' or name in SKIP_CALLS or name in ('errorChiqar', 'errorChiqarDop'):
                    continue
                label = self.text(call)
                if label in seen:
                    continue
                seen.add(label)
                fdef = self.funcs.get(name)
                if fdef is None:
                    self.unsupported.append((self.path.name, label[:160], f'calc: funksiya topilmadi {name}'))
                    continue
                try:
                    if self.section is None:
                        raise Unsupported("fayl bo'limi versiyada yo'q")
                    it = Interp(self.layout, self.section, self.funcs, self.globals)
                    it._each = False
                    g = it.globals_frame()
                    g.declare('language', Lang())
                    args = [it.eval(a, g, Effects(), []) for a in call['arguments']]
                    eff = Effects()
                    it.call_function(fdef, args, eff)
                    if not eff.writes:
                        raise Unsupported('calc: katakka yozmaydi')
                    # sikl ichida har qadamda yoziladi - katakdagi oxirgi qiymat natija
                    last = {}
                    for w in eff.writes:
                        last[(w[1], w[2])] = w
                    for path, row, col, value in last.values():
                        if path:
                            raise Unsupported('calc: shartli yozish')
                        if isinstance(value, Const) and isinstance(value.v, str):
                            raise Unsupported('calc: matn yozadi')
                        spec = {'target': {'r': num_code(row), 'c': col}, 'value': t_num(value)}
                        v = spec['value']
                        bare = {k: x for k, x in v.items() if k != 'round'} if isinstance(v, dict) else v
                        if bare == spec['target']:
                            continue          # katakni o'ziga yozadi (formatlash) - sanitize bajaradi
                        if isinstance(v, dict) and 'round' in v and set(v) - {'round'}:
                            spec['round'] = v.pop('round')
                        rule = RuleOut(spec=spec, kind='calc', note=f'{self.path.name} {label}', section=self.section)
                        rule.harness = {'file': self.path.name, 'call': label, 'dom_section': self.section,
                                        'calc': True}
                        key = (row, col)
                        old = calc_targets.get(key)
                        if old is not None and old in self.rules:
                            # eski tizimda keyingi chaqiruv katakni qayta yozadi - natija oxirgisi
                            self.rules.remove(old)
                            self.unsupported.append((self.path.name, old.note.split(' ', 1)[1][:160],
                                                     f'calc: {row}-satr {col} ni keyingi chaqiruv qayta yozadi ({label[:60]})'))
                        calc_targets[key] = rule
                        self.rules.append(rule)
                except Unsupported as e:
                    self.unsupported.append((self.path.name, label[:160], str(e)))

    def convert_locks(self):
        if self.section is None:
            return
        rows = []

        def visit(n, parents):
            if n['type'] == 'CallExpression' and callee_name(n) == 'doAsDisabledByRow' and n['arguments'] and \
                    n['arguments'][0]['type'] == 'Literal':
                conditional = any(p['type'] == 'IfStatement' for p in parents)
                rows.append((n['arguments'][0]['value'], conditional))
        walk(self.ast, visit)
        plain = sorted({num_code(r) for r, c in rows if not c}, key=str)
        if plain:
            self.rules.append(RuleOut(spec={'target': {'r': plain if len(plain) > 1 else plain[0], 'c': 'all'}},
                                      kind='lock', note=f'{self.path.name} doAsDisabledByRow (faqat frontend)',
                                      section=self.section))
        cond = sorted({num_code(r) for r, c in rows if c}, key=str)
        if cond:
            self.unsupported.append((self.path.name, f'doAsDisabledByRow({cond})', 'shartli bloklash (davr bo\'yicha)'))

    def convert_sanitize(self):
        if self.section is None:
            return
        m = re.search(r"focusout[\s\S]{0,400}?value\s*<\s*0[\s\S]{0,200}?toFixed\((\d)\)", self.src)
        if m:
            self.rules.append(RuleOut(spec={'precision': int(m.group(1)), 'noNegative': True}, kind='sanitize',
                                      note=f'{self.path.name} focusout: manfiy -> null, toFixed({m.group(1)})',
                                      section=self.section))


DEBUG = None

SKIP_CALLS = {'savefunction', 'writeSessionStoreAddRow', 'readSessionStoreAddRow', 'xInputs', 'lang'}

# eski bazadagi app_period.id -> yangi davr (period_type + number; turlar nomi bir xil)
LEGACY_PERIODS = {
    **{str(i): {'type': 'monthly', 'number': i} for i in range(1, 13)},
    **{str(12 + i): {'type': 'quarter', 'number': i} for i in range(1, 5)},
    '17': {'type': 'annual', 'number': 1},
    '18': {'type': 'twice', 'number': 1}, '19': {'type': 'twice', 'number': 2},
    '20': {'type': 'threetimes', 'number': 1}, '21': {'type': 'threetimes', 'number': 2},
    '22': {'type': 'threetimes', 'number': 3},
}


def assertion_from_fail(fail) -> dict:
    """Xato sharti F -> {when, left, op, right} (F bajarilsa - xato)."""
    def between(c):
        if isinstance(c, dict) and 'any' in c and len(c['any']) == 2:
            a, b = c['any']
            if all(isinstance(x, dict) and x.get('op') in ('<', '>') for x in (a, b)) and a['left'] == b['left']:
                lo = a if a['op'] == '<' else b
                hi = b if a['op'] == '<' else a
                if lo['op'] == '<' and hi['op'] == '>':
                    return {'left': lo['left'], 'op': 'between', 'right': [lo['right'], hi['right']]}
        return None

    items = fail['all'] if isinstance(fail, dict) and 'all' in fail else [fail]
    # oxirgi taqqoslash (yoki oraliq) - asosiy tasdiq, qolganlari when
    for i in range(len(items) - 1, -1, -1):
        x = items[i]
        b = between(x)
        if b is not None:
            when = items[:i] + items[i + 1:]
            return ({'when': el_cond(c_and(when))} if when else {}) | b
        if isinstance(x, dict) and x.get('op') in NEG:
            when = items[:i] + items[i + 1:]
            neg = c_not(x)
            return ({'when': el_cond(c_and(when))} if when else {}) | {
                'left': neg['left'], 'op': neg['op'], 'right': neg['right']}
    return {'when': el_cond(fail), 'op': 'fail'}


def _is_cell(x):
    return isinstance(x, dict) and 'c' in x and 'r' in x and not x.get('s') and not x.get('src')


def cell_rows(x, out=None):
    """Joriy bo'lim kataklari termlaridagi satr kodlari."""
    out = set() if out is None else out
    if isinstance(x, dict):
        if _is_cell(x):
            rs = x['r'] if isinstance(x['r'], list) else [x['r']]
            out.update(js_str(r) for r in rs)
        for k, v in x.items():
            if k != 'r':
                cell_rows(v, out)
    elif isinstance(x, list):
        for v in x:
            cell_rows(v, out)
    return out


def derow(x, row):
    if isinstance(x, dict):
        y = {k: derow(v, row) for k, v in x.items() if not (k == 'r' and _is_cell(x) and js_str(v) == row)}
        return y
    if isinstance(x, list):
        return [derow(v, row) for v in x]
    return x


def reroll(fail):
    """any([F(r1), F(r2), ...]) bir xil shaklda -> (F, [r1, r2, ...]) - each rows."""
    if not (isinstance(fail, dict) and 'any' in fail and len(fail['any']) >= 2):
        return None
    template, rows = None, []
    for d in fail['any']:
        rs = cell_rows(d)
        if len(rs) != 1:
            return None
        r = rs.pop()
        t = derow(d, r)
        if template is None:
            template = t
        elif t != template:
            return None
        rows.append(r)
    return template, list(dict.fromkeys(rows))


def _derow_value(x, rows):
    if isinstance(x, Term):
        rs = cell_rows(x.t)
        if len(rs) == 1 and rs <= set(rows):
            return derow(x.t, next(iter(rs)))
        return x.t
    if isinstance(x, _Choice):
        a, b = _derow_value(x.a, rows), _derow_value(x.b, rows)
        return a if a == b else None
    return None


def render_msg(m, spec, rows) -> str:
    each = rows is not None
    if isinstance(m, Const):
        return js_str(m.v)
    if isinstance(m, LangPair):
        raise Unsupported('ichma-ich til')
    if not isinstance(m, Msg):
        if isinstance(m, Undef):
            return ''
        raise Unsupported(f'xabar {type(m).__name__}')
    left, right = spec.get('left'), spec.get('right')
    out = []
    for p in m.parts:
        if isinstance(p, str):
            out.append(p)
        elif isinstance(p, (RowCodeConst, RowCodeAny)) and each:
            out.append('{row}')
        elif isinstance(p, Const):
            out.append(js_str(p.v))
        elif isinstance(p, Msg):
            out.append(render_msg(p, spec, rows))
        elif isinstance(p, (Term, _Choice)):
            t = _derow_value(p, rows) if each else (p.t if isinstance(p, Term) else None)
            if t is not None and left is not None and t == left:
                out.append('{left}')
            elif t is not None and right is not None and t == right and spec.get('op') != 'between':
                out.append('{right}')
            else:
                out.append('…')
        elif isinstance(p, Undef):
            out.append('')
        else:
            out.append('…')
    text = ''.join(out)
    # qoida xabarida faqat {left}/{right} qiymati bor: qolgan qiymatlar qavsi olib tashlanadi
    text = re.sub(r'\s*\(\s*…\s*\)', '', text)
    text = re.sub(r'[ \t]{2,}', ' ', text)
    return text.strip()


def external_terms(x, out=None):
    """Spec'dagi boshqa forma / o'tgan yil kataklari (src bor termlar), takrorsiz."""
    out = [] if out is None else out
    if isinstance(x, dict):
        if 'c' in x and x.get('src'):
            term = {k: v for k, v in x.items() if k in ('r', 'c', 's', 'src')}
            if term not in out:
                out.append(term)
            return out
        for k, v in x.items():
            if k != 'msg':
                external_terms(v, out)
    elif isinstance(x, list):
        for v in x:
            external_terms(v, out)
    return out


def guard_external_sources(spec: dict) -> Optional[dict]:
    """
    Tashqi manbali tekshiruvga `when` qo'shadi: shu manba kataklaridan biri to'ldirilgan bo'lsa.

    Eski tizimda 4-fx va o'tgan yil hisobotlari bazada bor edi; yangi tizimda ular hali yo'q, manba bo'sh -
    qiymatlar 0 va qoida har bir tashkilotda bekorga ishlardi (yuborishda har warning'ga izoh). Manba paydo
    bo'lgach qoida o'zi ishlay boshlaydi. Farq: manba bor, lekin aynan shu katak bo'sh bo'lsa ham tekshirilmaydi
    (eski JS bu holatda 0 yoki NaN bilan solishtirardi).
    """
    terms = external_terms(spec)
    if not terms:
        return None
    filled = [{'left': t, 'op': 'filled'} for t in terms]
    guard = filled[0] if len(filled) == 1 else {'any': filled}
    when = spec.get('when')
    if when is None:
        new_when = guard
    elif isinstance(when, list):
        new_when = [guard, *when]
    else:
        new_when = [guard, when]
    out = {}
    for k, v in spec.items():          # kalitlar tartibi: each, when, left ...
        if k == 'when':
            continue
        if k not in ('each',) and 'when' not in out:
            out['when'] = new_when
        out[k] = v
    if 'when' not in out:
        out['when'] = new_when
    return out


# ------------------------------------------------------------------------------------------------ main

def main():
    folder, version_path, out_path, report_path = map(pathlib.Path, sys.argv[1:5])
    global DEBUG
    if '--debug' in sys.argv:
        DEBUG = sys.argv[sys.argv.index('--debug') + 1]
    only = None
    if '--only' in sys.argv:
        only = {int(x) for x in sys.argv[sys.argv.index('--only') + 1].split(',')}
    guard_external = '--no-guard-external' not in sys.argv
    skip = set()
    if '--skip' in sys.argv:
        skip = {int(x) for x in sys.argv[sys.argv.index('--skip') + 1].split(',')}
    form = folder.parent.name
    layout = Layout(json.loads(version_path.read_text(encoding='utf-8')))
    sources: dict = {}
    all_rules, unsupported, stats = [], [], []
    harness_files, harness_rules = {}, []
    files = sorted(folder.glob(f'logic_{form}_*.js'), key=lambda p: int(re.search(r'_(\d+)\.js$', p.name).group(1)))
    for path in files:
        n = int(re.search(r'_(\d+)\.js$', path.name).group(1))
        if n in skip or (only is not None and n not in only):
            continue
        try:
            fc = FileConverter(path, form, layout, sources, path.read_text(encoding='utf-8', errors='replace'))
            fc.convert()
        except Exception as e:  # tahlil qilib bo'lmagan fayl
            unsupported.append((path.name, '*', f'fayl: {type(e).__name__}: {e}'))
            stats.append((path.name, 0, 0))
            continue
        checks = [r for r in fc.rules if r.kind == 'check']
        stats.append((path.name, len(checks), len([u for u in fc.unsupported if u[0] == path.name])))
        counter = {}
        for r in fc.rules:
            item = {'section': r.section, 'kind': r.kind}
            if r.kind == 'check':
                key = r.section or 'submit'
                counter[key] = counter.get(key, 0) + 1
                item['no'] = f"{n}.{counter[key]}" if r.section else f"Y{n}.{counter[key]}"
                item['severity'] = r.severity
                if r.needs_comment:
                    item['needs_comment'] = True
            else:
                item['no'] = None
            if r.kind == 'check' and guard_external:
                guarded = guard_external_sources(r.spec)
                if guarded is not None:
                    r.spec = guarded
                    r.note += ' | when: tashqi manba (boshqa forma / o\'tgan yil) katagi to\'ldirilgan bo\'lsa'
            item['spec'] = r.spec
            item['note'] = r.note
            all_rules.append(item)
            if getattr(r, 'harness', None):
                harness_rules.append({'index': len(all_rules) - 1, **r.harness})
        harness_files[path.name] = fc.prelude()
        unsupported.extend(fc.unsupported)
    out = {'form': form, 'year': int(folder.name) if folder.name.isdigit() else folder.name,
           'sources': sources, 'rules': all_rules}
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    out_path.with_suffix('.harness.json').write_text(
        json.dumps({'files': harness_files, 'rules': harness_rules}, ensure_ascii=False), encoding='utf-8')
    total_checks = sum(s[1] for s in stats)
    total_unsup = sum(s[2] for s in stats)
    lines = [f'qoidalar: {len(all_rules)} (check: {total_checks}), o\'girilmagan chaqiruvlar: {total_unsup}', '',
             'fayl\tcheck\to\'girilmagan']
    lines += [f'{a}\t{b}\t{c}' for a, b, c in stats]
    reasons = {}
    for f, label, why in unsupported:
        k = re.sub(r'\d+', 'N', why)[:80]
        reasons[k] = reasons.get(k, 0) + 1
    lines += ['', 'sabablar:'] + [f'{v}\t{k}' for k, v in sorted(reasons.items(), key=lambda x: -x[1])]
    lines += ['', "o'girilmaganlar:"] + [f'{f}\t{why}\t{label}' for f, label, why in unsupported]
    report_path.write_text('\n'.join(lines), encoding='utf-8')
    print(lines[0])


if __name__ == '__main__':
    main()
