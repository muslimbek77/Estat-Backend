"""TY 7.5 — solishtirish algoritmi."""
from dataclasses import dataclass

from . import crypto
from .mapping import number_sections
from .validation import compare, to_decimal


@dataclass
class CheckResult:
    not_found: bool
    result: bool
    code: int
    message: str
    reason: str = ''  # faqat jurnal uchun (javobga chiqmaydi)

    def body(self):
        return {'not_found': self.not_found, 'result': self.result, 'code': self.code, 'message': self.message}


def not_found(reason):
    return CheckResult(True, False, 404, 'Korsatkich topilmadi', reason)


class CheckService:
    def __init__(self, repository, mapping, pii_key, accepted_statuses):
        self.repo = repository
        self.mapping = mapping
        self.key = crypto.load_key(pii_key)
        self.statuses = accepted_statuses

    def inn_variants(self, inn):
        # Bazada shifrlangan; o'tish davridagi shifrlanmagan yozuvlar uchun ochiq ko'rinishi ham qidiriladi
        return [crypto.encrypt(self.key, inn), inn]

    def _report_type_id(self, form_type_id, form_id, section):
        """Bo'lim: mapping.json dagi aniq moslik → json_form_id → varaq tartibi (Titul = "00", keyingisi "01" …)."""
        types = self.repo.report_types(form_type_id)
        wanted = self.mapping.explicit_section(form_id, section) or section
        for t in types:
            if t[1] == wanted:
                return t[0], t[1]
        if section.isdigit():
            numbered = number_sections(types)
            hit = numbered.get('{:02d}'.format(int(section)))
            if hit:
                return hit
        return None, None

    @staticmethod
    def _code_column(row, mapping):
        """Satr kodi (B ustun) turgan g ustun: 820 da g1, 215/207 da g2 (g1 da nomi) va h.k."""
        for i in range(1, 46):
            name = 'g{}'.format(i)
            if mapping.same_code(row.get(name), row.get('row')):
                return name
        return None

    def _find(self, report_id, req, json_form_id):
        """(satr, B ustuni) yoki (None, sabab)."""
        m = self.mapping
        row = self.repo.find_row(report_id, m.row_codes(req.codes[0]))
        if not row:
            return None, 'satr topilmadi'
        code_column = self._code_column(row, m)
        explicit = m.level_columns(req.form_id, json_form_id)
        for level, code in enumerate(req.codes[1:]):
            key = explicit[level] if level < len(explicit) else code_column
            if not key:
                return None, 'code_{}: kalit ustun aniqlanmadi'.format(level + 2)
            child = self.repo.find_child([row['id']], key, m.row_codes(code))
            if child is None and level == 0:
                # pastki satrlar ko'pincha "101.1" ("ulardan") satriga ilingan, code_1 = "101" bo'lsa ham topiladi
                subs = self.repo.sub_row_ids(report_id, m.row_codes(req.codes[0]))
                if subs:
                    child = self.repo.find_child(subs, key, m.row_codes(code))
            if child is None:
                return None, 'code_{} topilmadi'.format(level + 2)
            row = child
        return (row, code_column), ''

    def check(self, req):
        m = self.mapping
        period_id = m.period_id(req.period)
        if period_id is None:
            return not_found('period kodi mapping.json da yo\'q')

        form_type_id = self.repo.form_type_id(m.estat_form_id(req.form_id), req.yil)
        if not form_type_id:
            return not_found('forma/yil topilmadi')

        report_type_id, json_form_id = self._report_type_id(form_type_id, req.form_id, req.section)
        if not report_type_id:
            return not_found('bo\'lim topilmadi')

        if not m.column(req.form_id, req.column, 'g1'):
            return not_found('ustun topilmadi')

        root_id = self.repo.latest_root_id(self.inn_variants(req.inn), form_type_id, req.yil, period_id,
                                           self.statuses)
        if not root_id:
            return not_found('tasdiqlangan hisobot topilmadi')

        report_id = self.repo.report_id(root_id, report_type_id)
        if not report_id:
            return not_found('hisobotda bo\'lim yo\'q')

        found, reason = self._find(report_id, req, json_form_id)
        if not found:
            return not_found(reason)
        row, code_column = found
        column = m.column(req.form_id, req.column, code_column)
        if not column:
            return not_found('ustun topilmadi')

        cell_value = to_decimal(row.get(column))
        if cell_value is None:
            return CheckResult(False, False, 200, 'Korsatkich qiymati sonli emas', 'katak qiymati son emas')

        return CheckResult(False, compare(cell_value, req.condition, req.value), 200, 'OK')
