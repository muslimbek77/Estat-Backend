"""TY kodlarini estat tuzilmasiga o'tkazish (mapping.json).

  form_id  "1-TM"       → app_formtype.form_id ("820")         forms.<id>.estat_form_id, bo'lmasa o'zi
  period   "41"         → app_period.id (17 = Yillik)           periods
  section  "01"         → app_reporttype                        forms.<id>.sections, bo'lmasa json_form_id,
                                                                 bo'lmasa varaq tartibi: Titul = "00", keyingisi "01" …
  column   "03"         → data_report_cells.g?                  forms.<id>.columns, bo'lmasa B ustunidan (satr kodi
                                                                 turgan g ustun) keyingi N-ustun
  code_2…7              → pastki (parent_id) satrlardagi kalit ustun   forms.<id>.levels.<json_form_id>,
                                                                 bo'lmasa B ustuni
"""
import json
import re

GCOLUMNS = {'g{}'.format(i) for i in range(1, 46)}
_TITUL_RE = re.compile(r'^\s*(titul|титул)', re.IGNORECASE)


def is_titul(chapter, title):
    return bool(_TITUL_RE.match(chapter or '') or _TITUL_RE.match(title or ''))


def number_sections(types):
    """Varaqlarga TY section kodini beradi: {"00": (id, json_form_id), "01": …}.

    types — [(id, json_form_id, order, chapter, title), …]. Birinchi varaq Titul bo'lsa u "00", qolganlari "01" dan;
    Titul bo'lmasa birinchi varaq "01". 820-formadagi kelishuv bilan bir xil (01 = 1-BOB = form_820_2).
    """
    ordered = sorted(types, key=lambda t: (t[2] if t[2] is not None else 10 ** 6, t[0]))
    start = 0 if ordered and is_titul(ordered[0][3], ordered[0][4]) else 1
    return {'{:02d}'.format(i + start): (t[0], t[1]) for i, t in enumerate(ordered)}


class Mapping:
    def __init__(self, data):
        self.periods = {str(k): int(v) for k, v in data.get('periods', {}).items()}
        cols = data.get('columns', {})
        self.column_offset = int(cols.get('offset', 1))
        self.column_letters = {k.upper(): v for k, v in cols.get('letters', {}).items()}
        self.strip_leading_zeros = bool(data.get('match_without_leading_zeros', True))
        self.forms = {str(k): v for k, v in data.get('forms', {}).items()}
        self._validate()

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf-8') as fh:
            return cls(json.load(fh))

    def _validate(self):
        for form_id, form in self.forms.items():
            for col in list(form.get('columns', {}).values()) + [c for lv in form.get('levels', {}).values() for c in lv]:
                if col not in GCOLUMNS:
                    raise ValueError('mapping.json: {} formasida noto\'g\'ri ustun {}'.format(form_id, col))
        for col in self.column_letters.values():
            if col not in GCOLUMNS:
                raise ValueError('mapping.json: columns.letters da noto\'g\'ri ustun {}'.format(col))

    def _form(self, form_id):
        return self.forms.get(form_id, {})

    def estat_form_id(self, form_id):
        return str(self._form(form_id).get('estat_form_id', form_id))

    def period_id(self, period):
        return self.periods.get(period)

    def explicit_section(self, form_id, section):
        return self._form(form_id).get('sections', {}).get(section)

    def column(self, form_id, column, code_column=None):
        """TY ustun kodi → g ustun. code_column — shu satrda satr kodi (B ustun) turgan g ustun, aniqlangan bo'lsa."""
        explicit = self._form(form_id).get('columns', {}).get(column)
        if explicit:
            return explicit
        code_index = int(code_column[1:]) if code_column else None
        upper = column.upper()
        if upper in ('B', 'Б') and code_column:
            return code_column
        letter = self.column_letters.get(upper)
        if letter:
            return letter
        if re.fullmatch(r'\d{1,3}', column):
            n = int(column)
            if n < 1:
                return None
            name = 'g{}'.format(code_index + n if code_index else n + self.column_offset)
            return name if name in GCOLUMNS else None
        return None

    def level_columns(self, form_id, json_form_id):
        """code_2, code_3 … qaysi ustundan qidirilishi (pastki satrlarda). Bo'sh bo'lsa — B ustuni."""
        return self._form(form_id).get('levels', {}).get(json_form_id, [])

    def row_codes(self, code):
        """Satr kodi variantlari: "0100" → ["0100", "100"] (aniq moslik birinchi)."""
        out = [code]
        if self.strip_leading_zeros:
            short = code.lstrip('0')
            if short and short != code:
                out.append(short)
        return out

    def same_code(self, a, b):
        a, b = (a or '').strip(), (b or '').strip()
        if not a or not b:
            return False
        if a == b:
            return True
        return self.strip_leading_zeros and a.lstrip('0') == b.lstrip('0') and a.lstrip('0') != ''
