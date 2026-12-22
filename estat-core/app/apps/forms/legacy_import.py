"""
Eski e-Stat forma JSON'larini (`stat_backend/forms/<kod>[/<yil>]/<n>.json`) yangi tuzilmaga o'tkazish.

Eski fayl - bitta bo'lim (jadval). Uning ichida ko'rinish va ma'no aralash:
    {"id": "form_602_3", "type": "vertical_horizontal",
     "fields": {"static":  [ {"class": "static-row", "columns": [ <katak>, ... ]}, ... ],   <- sarlavha
                "dynamic": [ {"class": "dynamic-row", "columns": [ <katak>, ... ]}, ... ],  <- jadval tanasi
                "extra":   {"rows": [...tugmalar...], "codes": {"<guruh>": [...]}}}}
    <katak> = {"type": "static", "data": "<p>matn</p>", "data_ru": "...", "colspan": "2", "rowspan": "3"}
            | {"type": "dynamic", "column_id": "g2", "mode": "editable", "input_type": "number",
               "store_type": "unique_id", "data": "101", "group_name": "country"}

Eski tizim (`project/modules.py` FormGenerator) jadvalni aynan shu tartibda chizardi: satr kodi -
`store_type: unique_id` katagidagi `data` ("101"), kodi yo'q satrlar saqlanmasdi.

Bu yerda ikkiga ajratiladi:
- ko'rinish -> `FormSection.layout = {"header": [...], "body": [...]}`: kataklar ketma-ketligi, colspan /
  rowspan, statik matnlar, kiritish katagi o'rnida faqat havola `{"column": "g2"}`. Frontend jadvalni eski
  tizimdagidek aniq chizadi (oraliq sarlavhalar, bir nechta satrga cho'zilgan nomlar va h.k.).
- ma'no -> `FormColumn` (g1, g2 ... turi, rejimi, klassifikatori, nomi) va `FormRow` (satr kodlari, nomi,
  chekinishi, ustundan farq qiladigan kataklar). Server qiymatlarni shular bo'yicha tekshiradi.

Faqat o'qiydigan, bazaga bog'liq bo'lmagan qism (`parse_section`) alohida: uni test qilish oson.
"""

__all__ = (
    'ColumnSpec',
    'RowSpec',
    'ParsedSection',
    'parse_section',
    'load_section_file',
    'section_files',
    'clean_legacy_html',
    'to_latin',
)

import html
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Optional

from .constants import (
    CLOSED_CELL_MARKS, LEGACY_CELL_MODES, LEGACY_INPUT_TYPES, CellMode, ColumnRole, ColumnScope, RowKind,
    SectionKind, ValueType,
)

# ---------------------------------------------------------------------------------------------------------------
# Matn
# ---------------------------------------------------------------------------------------------------------------

_BLOCK_TAGS = frozenset({'p', 'div', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'table'})
_KEEP_TAGS = frozenset({'b', 'i', 'u', 'sup', 'sub'})
_ALIAS = {'strong': 'b', 'em': 'i'}


class _Cleaner(HTMLParser):
    """
    Eski HTML ni ruxsat etilgan ko'rinishga keltiradi (ARCHITECTURE.md 8-bo'lim: b, i, u, sup, sub, br).
    `<p style='font-weight:bold'>` -> `<b>`, `font-style:italic` -> `<i>`; blok teglar (p, div) -> qator ko'chishi;
    qolgan teglar va barcha atributlar tashlanadi, matn qoladi.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[list[str]] = []   # har ochilgan teg uchun: u ochgan b/i/u teglar

    def _br(self):
        if self.out and self.out[-1] != '<br>':
            self.out.append('<br>')

    def handle_starttag(self, tag, attrs):
        tag = _ALIAS.get(tag, tag)
        if tag == 'br':
            self.out.append('<br>')
            return
        if tag in _BLOCK_TAGS:
            self._br()
        opened = []
        if tag in _KEEP_TAGS:
            opened.append(tag)
        style = (dict(attrs).get('style') or '').replace(' ', '').lower()
        if 'font-weight:bold' in style or 'font-weight:700' in style or 'font-weight:600' in style:
            opened.append('b')
        if 'font-style:italic' in style:
            opened.append('i')
        for item in opened:
            self.out.append(f'<{item}>')
        self.stack.append(opened)

    def handle_endtag(self, tag):
        tag = _ALIAS.get(tag, tag)
        if tag == 'br' or not self.stack:
            return
        opened = self.stack.pop()
        for item in reversed(opened):
            self.out.append(f'</{item}>')
        if tag in _BLOCK_TAGS:
            self._br()

    def handle_startendtag(self, tag, attrs):
        if tag == 'br':
            self.out.append('<br>')

    def handle_data(self, data):
        self.out.append(html.escape(data, quote=False))

    def result(self) -> str:
        while self.stack:
            for item in reversed(self.stack.pop()):
                self.out.append(f'</{item}>')
        text = ''.join(self.out).replace('\xa0', ' ')
        text = re.sub(r'[ \t\r\n]+', ' ', text)
        text = re.sub(r'\s*<br>\s*', '<br>', text)
        text = re.sub(r'(<br>)+', '<br>', text)
        # Bo'sh b/i juftlari va boshdagi/oxiridagi <br>
        for _ in range(3):
            text = re.sub(r'<(b|i|u|sup|sub)>(\s|<br>)*</\1>', r'\2', text)
        text = re.sub(r'^(\s|<br>)+|(\s|<br>)+$', '', text)
        return text.strip()


def clean_legacy_html(value: Any) -> str:
    if value is None:
        return ''
    value = str(value)
    if '<' not in value and '&' not in value:
        return re.sub(r'\s+', ' ', value.replace('\xa0', ' ')).strip()
    parser = _Cleaner()
    try:
        parser.feed(value)
        parser.close()
    except Exception:   # buzilgan HTML: teglarni oddiy olib tashlash
        return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', value))).strip()
    return parser.result()


def plain_text(value: str) -> str:
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', value or '')).strip()


_CYR = re.compile(r'[А-Яа-яЁёЎўҚқҒғҲҳ]')
_UZ_CYR_ONLY = re.compile(r'[ЎўҚқҒғҲҳ]')
_TRANSLIT = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'ё': 'yo', 'ж': 'j', 'з': 'z', 'и': 'i', 'й': 'y',
    'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
    'ф': 'f', 'х': 'x', 'ц': 's', 'ч': 'ch', 'ш': 'sh', 'щ': 'sh', 'ъ': 'ʼ', 'ы': 'i', 'ь': '', 'э': 'e',
    'ю': 'yu', 'я': 'ya', 'ў': 'oʻ', 'қ': 'q', 'ғ': 'gʻ', 'ҳ': 'h',
}
_VOWELS = set('аеёиоуўэюяaeiou')


def to_latin(text: str) -> str:
    """O'zbek kirill -> lotin (rasmiy alifbo). HTML teglari ichiga tegilmaydi."""
    def convert(chunk: str) -> str:
        out = []
        for index, char in enumerate(chunk):
            lower = char.lower()
            if lower == 'е':
                # So'z boshida va unlidan keyin "ye": yer, oyerda
                prev = chunk[index - 1].lower() if index else ''
                latin = 'ye' if (not prev or not prev.isalpha() or prev in _VOWELS or prev in 'ъь') else 'e'
            elif lower == 'ц':
                prev = chunk[index - 1].lower() if index else ''
                latin = 's' if (not prev or not prev.isalpha()) else 'ts'
            elif lower in _TRANSLIT:
                latin = _TRANSLIT[lower]
            else:
                out.append(char)
                continue
            if char != lower and latin:
                nxt = chunk[index + 1] if index + 1 < len(chunk) else ''
                # SHAHAR (hammasi katta) -> SH, Shahar -> Sh
                latin = latin.upper() if (nxt.isupper() and len(latin) > 1) else latin[0].upper() + latin[1:]
            out.append(latin)
        return ''.join(out)
    return ''.join(part if part.startswith('<') else convert(part) for part in re.split(r'(<[^>]*>)', text))


def _norm_key(key: str) -> str:
    return re.sub(r'[\s\-_]', '', key.lower())


# Eski JSON'da ruscha matn kaliti har xil yozilgan: data_ru, data_RU, "data_ru ", dataru, dat_ru, dara_ru, data_tu ...
_RU_KEYS = frozenset({'dataru', 'datru', 'dararu', 'datatu', 'dataru1'})


def cell_texts(cell: dict) -> dict[str, Optional[str]]:
    """Katak matni 5 tilga: text_uz (lotin), text_cyr, text_ru. Eski `data` o'zbekcha (lotin yoki kirill)."""
    uz_raw, ru_raw, cyr_raw = cell.get('data'), None, None
    for key, value in cell.items():
        normalized = _norm_key(key)
        if normalized in _RU_KEYS:
            ru_raw = value
        elif normalized == 'datacyrillic':
            cyr_raw = value
        elif normalized == 'datauz' and not uz_raw:
            uz_raw = value
    # Statik katakda ruscha matn ba'zan "dynamic" kalitida yozilgan
    if ru_raw is None and cell.get('type') == 'static' and isinstance(cell.get('dynamic'), str):
        ru_raw = cell['dynamic']
    uz, ru, cyr = clean_legacy_html(uz_raw), clean_legacy_html(ru_raw), clean_legacy_html(cyr_raw)
    if uz and _CYR.search(plain_text(uz)) and not re.search(r'[A-Za-z]{3}', plain_text(uz)):
        # Eski formalarning ko'pi o'zbek kirillida: asl matn cyr ga, lotinchasi uz ga
        cyr = cyr or uz
        uz = to_latin(uz)
    if ru and ru == uz:
        ru = ''
    return {'text_uz': uz, 'text_cyr': cyr or None, 'text_ru': ru or None}


def _int(value: Any, default: int = 1) -> int:
    try:
        return max(1, int(str(value).strip()))
    except (TypeError, ValueError):
        return default


_INDENT = re.compile(r'(?:padding|margin)-left\s*:\s*(\d+)\s*px', re.I)


def indent_level(raw: Any) -> int:
    """'shu jumladan' satrlari eski HTML'da `padding-left:20px` yoki `&nbsp;` bilan surilgan."""
    if not isinstance(raw, str):
        return 0
    match = _INDENT.search(raw)
    if match:
        return max(0, min(10, int(match.group(1)) // 20))
    nbsp = len(re.match(r'^(?:\s|&nbsp;|\xa0)*', raw).group(0).replace('&nbsp;', '\xa0').replace(' ', ''))
    return min(10, nbsp // 3)


# ---------------------------------------------------------------------------------------------------------------
# Natija
# ---------------------------------------------------------------------------------------------------------------

_KEY = re.compile(r'^(?:sub_)?g(\d{1,3})$')


@dataclass
class ColumnSpec:
    key: str
    number: int
    scope: str = ColumnScope.ROW.value
    role: str = ColumnRole.VALUE.value
    value_types: Counter = field(default_factory=Counter)
    modes: Counter = field(default_factory=Counter)
    code_group: Optional[str] = None
    titles: Counter = field(default_factory=Counter)   # (uz, cyr, ru) -> necha marta
    is_required: bool = False

    @property
    def value_type(self) -> str:
        return self.value_types.most_common(1)[0][0] if self.value_types else ValueType.TEXT.value

    @property
    def mode(self) -> str:
        return self.modes.most_common(1)[0][0] if self.modes else CellMode.EDITABLE.value

    @property
    def title(self) -> tuple[Optional[str], Optional[str], Optional[str]]:
        return self.titles.most_common(1)[0][0] if self.titles else (None, None, None)


@dataclass
class RowSpec:
    code: str
    order: int
    kind: str
    title_uz: Optional[str] = None
    title_cyr: Optional[str] = None
    title_ru: Optional[str] = None
    level: int = 0
    has_children: bool = False
    cells: dict[str, dict] = field(default_factory=dict)   # ustun -> {"mode": ..., "value_type": ..., "default": ...}


@dataclass
class ParsedSection:
    code: str
    order: int
    kind: str
    header: list[list[dict]]
    body: list[dict]
    columns: dict[tuple[str, str], ColumnSpec]
    rows: list[RowSpec]
    inline_codes: dict[str, list[dict]]
    warnings: list[str]


# ---------------------------------------------------------------------------------------------------------------
# Tahlil
# ---------------------------------------------------------------------------------------------------------------

def _section_kind(raw_type: Any) -> str:
    """Eski `type` 12 xil yozilgan (dynamic-vertical, diynamic_vertical, vertical-horizantal ...)."""
    normalized = str(raw_type or '').lower().replace('-', '_')
    if 'dyn' in normalized or 'dnamic' in normalized:
        return SectionKind.DYNAMIC.value
    return SectionKind.FIXED.value


def _value_type(cell: dict) -> str:
    input_type = str(cell.get('input_type') or '').strip().lower()
    if cell.get('group_name') or input_type == 'select':
        return ValueType.CODE.value
    mapped = LEGACY_INPUT_TYPES.get(input_type)
    return (mapped or ValueType.TEXT).value


def _cell_mode(cell: dict) -> str:
    raw = str(cell.get('mode') or 'editable').strip().lower().rstrip('`')
    if raw in ('readyonly', 'disable'):
        raw = 'readonly'
    mapped = LEGACY_CELL_MODES.get(raw)
    return (mapped or CellMode.EDITABLE).value


def _static_cell(cell: dict) -> dict:
    out: dict[str, Any] = {key: value for key, value in cell_texts(cell).items() if value}
    out.setdefault('text_uz', '')
    if _int(cell.get('colspan')) > 1:
        out['colspan'] = _int(cell.get('colspan'))
    if _int(cell.get('rowspan')) > 1:
        out['rowspan'] = _int(cell.get('rowspan'))
    return out


class _Grid:
    """Jadval kataklarining gorizontal o'rnini (x) colspan/rowspan bo'yicha hisoblaydi - ustun nomini topish uchun."""

    def __init__(self):
        self.busy: dict[tuple[int, int], bool] = {}
        self.y = 0

    def place(self, cells: list[dict]) -> list[tuple[int, int]]:
        positions, x = [], 0
        for cell in cells:
            while self.busy.get((self.y, x)):
                x += 1
            width, height = _int(cell.get('colspan')), _int(cell.get('rowspan'))
            for dy in range(height):
                for dx in range(width):
                    self.busy[(self.y + dy, x + dx)] = True
            positions.append((x, width))
            x += width
        self.y += 1
        return positions


def parse_section(data: dict, order: int, form_code: str) -> ParsedSection:
    warnings: list[str] = []
    code = str(data.get('id') or f'form_{form_code}_{order}').strip()
    kind = _section_kind(data.get('type'))
    fields_ = data.get('fields') if isinstance(data.get('fields'), dict) else {}
    static_rows = [row for row in fields_.get('static') or [] if isinstance(row, dict)]
    dynamic_rows = [row for row in fields_.get('dynamic') or [] if isinstance(row, dict)]
    extra = fields_.get('extra') if isinstance(fields_.get('extra'), dict) else {}
    if not fields_:
        warnings.append("bo'lim bo'sh (fields yo'q)")

    grid = _Grid()

    # Sarlavha: static qatorlar. Ulardagi x o'rinlari ustun nomini topish uchun eslab qolinadi.
    header: list[list[dict]] = []
    header_marks: list[tuple[int, int, int, dict]] = []   # (qator, x, kenglik, katak)
    for row in static_rows:
        cells = [cell for cell in row.get('columns') or [] if isinstance(cell, dict)]
        converted = [_static_cell(cell) for cell in cells]
        for (x, width), cell in zip(grid.place(cells), converted):
            header_marks.append((len(header), x, width, cell))
        header.append(converted)

    def header_title(x: int) -> tuple[Optional[str], Optional[str], Optional[str]]:
        """Shu x ustidagi eng pastki ma'noli sarlavha katagi ("A", "1" kabi raqamlash qatori emas)."""
        best = None
        for row_index, start, width, cell in header_marks:
            if start <= x < start + width:
                text = plain_text(cell.get('text_uz') or cell.get('text_ru') or '')
                if len(text) > 3 and (best is None or row_index >= best[0]):
                    best = (row_index, cell)
        if not best:
            return None, None, None
        cell = best[1]
        return cell.get('text_uz') or None, cell.get('text_cyr'), cell.get('text_ru')

    columns: dict[tuple[str, str], ColumnSpec] = {}
    rows: list[RowSpec] = []
    seen_codes: set[str] = set()
    body: list[dict] = []
    template_no = 0

    def column_for(raw_id: Any, scope: str) -> Optional[ColumnSpec]:
        match = _KEY.match(str(raw_id or '').strip())
        if not match:
            return None
        key = f'g{int(match.group(1))}'
        spec = columns.get((scope, key))
        if spec is None:
            spec = columns[(scope, key)] = ColumnSpec(key=key, number=int(match.group(1)), scope=scope)
        return spec

    for row_no, row in enumerate(dynamic_rows):
        cells = [cell for cell in row.get('columns') or [] if isinstance(cell, dict)]
        positions = grid.place(cells)
        inputs = [cell for cell in cells if str(cell.get('type') or '').strip() == 'dynamic' and cell.get('column_id')]
        uniques = [cell for cell in inputs if cell.get('store_type') == 'unique_id']
        if len(uniques) > 1:
            warnings.append(f"{row_no + 1}-satrda bir nechta satr kodi katagi, birinchisi olindi")
        unique = uniques[0] if uniques else None
        row_code = clean_legacy_html(unique.get('data')) if unique else ''
        row_code = plain_text(row_code)

        body_row: dict[str, Any] = {}
        spec: Optional[RowSpec] = None
        if unique is not None and row_code:
            if row_code in seen_codes:
                warnings.append(f"satr kodi takrorlangan: {row_code} (ikkinchisi faqat ko'rinishda qoladi)")
            else:
                seen_codes.add(row_code)
                spec = RowSpec(code=row_code, order=len(rows) + 1, kind=RowKind.FIXED.value)
            body_row['row'] = row_code
        elif unique is not None:
            # Kodini tashkilot tanlaydigan qolip satr (dinamik bo'lim)
            template_no += 1
            spec = RowSpec(code=f't{template_no}', order=len(rows) + 1, kind=RowKind.TEMPLATE.value)
            body_row['template'] = spec.code
            if kind == SectionKind.FIXED.value:
                warnings.append(f"{row_no + 1}-satr: belgilangan bo'limda kodsiz satr, qolip sifatida olindi")
        elif inputs:
            warnings.append(f"{row_no + 1}-satr: satr kodi katagi yo'q - eski tizimda ham saqlanmagan, "
                            f"faqat ko'rinish sifatida olindi")

        body_cells: list[dict] = []
        title_cell = None
        for (x, width), cell in zip(positions, cells):
            cell_type = str(cell.get('type') or '').strip()
            column = column_for(cell.get('column_id'), ColumnScope.ROW.value) \
                if cell_type == 'dynamic' and spec is not None else None
            if column is None:
                converted = _static_cell(cell)
                # Kodsiz satrdagi kiritish katagi: eski ko'rinishidagi qiymatini matn sifatida ko'rsatamiz
                if cell_type == 'dynamic' and not converted.get('text_uz'):
                    converted['text_uz'] = ''
                body_cells.append(converted)
                if title_cell is None and plain_text(converted.get('text_uz', '')):
                    title_cell = (cell, converted)
                continue

            ref: dict[str, Any] = {'column': column.key}
            if width > 1:
                ref['colspan'] = width
            if _int(cell.get('rowspan')) > 1:
                ref['rowspan'] = _int(cell.get('rowspan'))
            body_cells.append(ref)

            is_unique = cell is unique
            value_type = _value_type(cell)
            mode = _cell_mode(cell)
            raw_data = plain_text(clean_legacy_html(cell.get('data')))
            override: dict[str, Any] = {}
            if is_unique:
                column.role = ColumnRole.ROW_CODE.value
                if kind == SectionKind.FIXED.value or spec.kind == RowKind.FIXED.value:
                    # Belgilangan satr kodi: forma o'zi beradi
                    value_type, mode = ValueType.TEXT.value, CellMode.READONLY.value
                else:
                    mode = CellMode.AUTO.value
            elif raw_data in CLOSED_CELL_MARKS:
                override['mode'] = CellMode.CLOSED.value
            elif raw_data:
                override['default'] = raw_data
            if cell.get('group_name'):
                column.code_group = column.code_group or str(cell['group_name']).strip()
            if cell.get('is_required'):
                column.is_required = True
            column.value_types[value_type] += 1
            column.modes[mode] += 1
            title = header_title(x)
            if title[0] or title[2]:
                column.titles[title] += 1
            if spec is not None:
                spec.cells[column.key] = {'_mode': mode, '_type': value_type, **override}

        if spec is not None:
            if title_cell is not None:
                raw, converted = title_cell
                spec.title_uz = converted.get('text_uz') or None
                spec.title_cyr = converted.get('text_cyr')
                spec.title_ru = converted.get('text_ru')
                spec.level = indent_level(raw.get('data'))
            nested = row.get('nested') if isinstance(row.get('nested'), dict) else None
            if nested and nested.get('enabled'):
                spec.has_children = True
                body_row['children'] = True
                for child in nested.get('columns') or []:
                    if not isinstance(child, dict) or str(child.get('type')) != 'dynamic':
                        continue
                    child_column = column_for(child.get('column_id'), ColumnScope.CHILD.value)
                    if child_column is not None:
                        child_column.value_types[_value_type(child)] += 1
                        child_column.modes[_cell_mode(child)] += 1
                        texts = cell_texts(child)
                        if texts['text_uz'] or texts['text_ru']:
                            child_column.titles[(texts['text_uz'] or None, texts['text_cyr'], texts['text_ru'])] += 1
            rows.append(spec)
        body_row['cells'] = body_cells
        body.append(body_row)

    # Satr kataklari: faqat ustun ta'rifidan farq qiladiganlari qoladi
    for spec in rows:
        cleaned = {}
        for key, info in spec.cells.items():
            column = columns[(ColumnScope.ROW.value, key)]
            diff = {k: v for k, v in info.items() if not k.startswith('_')}
            if info['_mode'] != column.mode and 'mode' not in diff:
                diff['mode'] = info['_mode']
            if info['_type'] != column.value_type:
                diff['value_type'] = info['_type']
            if diff:
                cleaned[key] = diff
        spec.cells = cleaned

    inline_codes: dict[str, list[dict]] = {}
    codes = extra.get('codes') if isinstance(extra.get('codes'), dict) else {}
    for group, items in codes.items():
        if isinstance(items, list):
            inline_codes[str(group)] = [item for item in items if isinstance(item, dict)]
    if isinstance(fields_.get('codes'), dict):
        for group, items in fields_['codes'].items():
            if isinstance(items, list):
                inline_codes.setdefault(str(group), [item for item in items if isinstance(item, dict)])

    return ParsedSection(
        code=code, order=order, kind=kind, header=header, body=body, columns=columns, rows=rows,
        inline_codes=inline_codes, warnings=warnings,
    )


# ---------------------------------------------------------------------------------------------------------------
# Fayllar
# ---------------------------------------------------------------------------------------------------------------

def section_files(forms_root: Path, form_code: str, year: Optional[int]) -> tuple[Path, list[tuple[int, Path]]]:
    """
    Eski tizimdagidek: `forms/<kod>/<yil>/` papkasi bo'lsa shundan, bo'lmasa `forms/<kod>/` dan.
    Fayl nomi - bo'lim tartibi (`ReportType.order`).
    """
    base = forms_root / form_code
    if year is not None and (base / str(year)).is_dir():
        base = base / str(year)
    if not base.is_dir():
        raise FileNotFoundError(f'papka topilmadi: {base}')
    files = []
    for path in base.glob('*.json'):
        if path.stem.isdigit():
            files.append((int(path.stem), path))
    return base, sorted(files)


def load_section_file(path: Path) -> dict:
    text = path.read_text(encoding='utf-8-sig').strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # Eski fayllarda `}` yoki `]` oldidan ortiqcha vergul uchraydi
        data = json.loads(re.sub(r',\s*([}\]])', r'\1', text))
    return data if isinstance(data, dict) else {}
