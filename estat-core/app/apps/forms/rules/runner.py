"""
Qoidalarni hisobot ma'lumoti bilan bajarish: bazadan manbalarni yuklaydi va `engine` ni chaqiradi.

Manbalar (termdagi `src` va `s`):
- `cur` (standart) - shu hisobotning bo'limi: qoidaning o'z bo'limi yoki `s` dagi bo'lim;
- `prev_year` / `prev_period` - shu tashkilotning o'tgan davrdagi hisoboti (ARCHITECTURE.md 10.3): avval
  `accepted`, bo'lmasa `in_review` / `submitted`; `draft` va `rejected` olinmaydi;
- `FormVersion.rule_sources` dagi nom - boshqa forma hisoboti (eski `EL.load`), masalan 4-fx IV chorak.
Hisobot topilmasa manba bo'sh (eski EL'dagi kabi qiymatlar 0).

Satrlar: faqat asosiy satrlar (ichki satrlar - `ch` - hali qo'llab-quvvatlanmaydi, eski EL ham ularni ko'rmasdi).
"""

__all__ = (
    'RuleRunner',
    'RuleIssue',
)

from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from apps.forms.constants import ColumnRole, ColumnScope, RuleKind, RuleSeverity, ValueType
from apps.forms.models import Form, FormColumn, FormRule, FormSection, FormVersion
from apps.organizations.models import Organization
from apps.references.models import Period
from apps.reports.constants import ReportStatus
from apps.reports.models import Report, ReportRow, ReportSection
from . import engine
from .engine import Context, Row, RuleConfigError, Source

PREV_STATUSES = (ReportStatus.ACCEPTED.value, ReportStatus.IN_REVIEW.value, ReportStatus.SUBMITTED.value)
# Boshqa forma hisoboti (eski EL.load har qanday holatdagisini olardi): avval tekshirilgani
OTHER_FORM_PRIORITY = (ReportStatus.ACCEPTED.value, ReportStatus.IN_REVIEW.value, ReportStatus.SUBMITTED.value,
                       ReportStatus.REJECTED.value, ReportStatus.DRAFT.value)
CHECK_KINDS = {RuleKind.CHECK.value, RuleKind.REQUIRED.value}


@dataclass
class RuleIssue:
    rule_id: int
    no: Optional[str]
    kind: str
    severity: str
    needs_comment: bool
    section: Optional[str]
    row_uid: Optional[str]
    row_code: Optional[str]
    column: Optional[str]
    message: str

    def as_dict(self) -> dict:
        return dict(self.__dict__)

    def key(self) -> tuple:
        """Warning tasdig'ini moslash uchun (ARCHITECTURE.md 10.5: rule_id + section + row_uid + column)."""
        return self.rule_id, self.section, self.row_uid, self.column


@dataclass
class ValidationResult:
    errors: list[RuleIssue] = field(default_factory=list)
    warnings: list[RuleIssue] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)


def _refs(node: Any, out: set) -> None:
    """Spec ichidagi barcha (src, s) juftlarini yig'adi - qaysi manbalarni yuklash kerakligi."""
    if isinstance(node, dict):
        if 'src' in node or 's' in node:
            out.add((node.get('src'), node.get('s')))
        for value in node.values():
            _refs(value, out)
    elif isinstance(node, list):
        for value in node:
            _refs(value, out)


class RuleRunner:
    def __init__(self, db: AsyncSession, report: Report, lang: str = 'uz'):
        self.db = db
        self.report = report
        self.lang = 'ru' if lang == 'ru' else 'uz'
        self.rules: list[FormRule] = []
        self.version: Optional[FormVersion] = None
        self.section_codes: dict[int, str] = {}           # form_section_id -> kod
        self.number_cols: dict[str, list[str]] = {}       # bo'lim kodi -> raqamli ustunlar
        self.sources: dict[tuple[str, Optional[str]], Source] = {}
        self.organization: Optional[Organization] = None
        self.period_number: Optional[int] = None

    # ---------------------------------------------------------------------------------------------------------
    # Yuklash
    # ---------------------------------------------------------------------------------------------------------

    async def load(self) -> 'RuleRunner':
        self.version = await self.db.get(FormVersion, self.report.form_version_id)
        self.rules = list((await self.db.scalars(
            sa.select(FormRule)
            .where(FormRule.form_version_id == self.report.form_version_id, FormRule.is_active.is_(True))
            .order_by(FormRule.order, FormRule.id)
        )).all())
        sections = (await self.db.execute(
            sa.select(FormSection.id, FormSection.code).where(FormSection.form_version_id == self.report.form_version_id)
        )).all()
        self.section_codes = {section_id: code for section_id, code in sections}
        self.number_cols = await self._number_cols(self.report.form_version_id)
        self.organization = await self.db.get(Organization, self.report.organization_id)
        self.period_number = await self.db.scalar(sa.select(Period.number).where(Period.id == self.report.period_id))
        self.sources.update(await self._report_sources(self.report.id, self.number_cols))
        await self._load_external()
        return self

    @property
    def has_rules(self) -> bool:
        return bool(self.rules)

    async def _number_cols(self, form_version_id: int) -> dict[str, list[str]]:
        rows = (await self.db.execute(
            sa.select(FormSection.code, FormColumn.key, FormColumn.number)
            .join(FormColumn, FormColumn.section_id == FormSection.id)
            .where(
                FormSection.form_version_id == form_version_id,
                FormColumn.scope == ColumnScope.ROW.value,
                FormColumn.role == ColumnRole.VALUE.value,
                FormColumn.value_type == ValueType.NUMBER.value,
            )
            .order_by(FormSection.code, FormColumn.number)
        )).all()
        out: dict[str, list[str]] = {}
        for code, key, _number in rows:
            out.setdefault(code, []).append(key)
        return out

    async def _report_sources(self, report_id: int, number_cols: dict[str, list[str]],
                              name: str = 'cur', title: Optional[dict] = None) -> dict:
        rows = (await self.db.execute(
            sa.select(FormSection.code, ReportRow)
            .join(ReportSection, ReportSection.form_section_id == FormSection.id)
            .join(ReportRow, ReportRow.report_section_id == ReportSection.id)
            .where(ReportSection.report_id == report_id, ReportRow.parent_id.is_(None))
            .order_by(ReportRow.row_index, ReportRow.id)
        )).all()
        by_section: dict[str, list[Row]] = {}
        for code, row in rows:
            cols = frozenset(number_cols.get(code, []))
            by_section.setdefault(code, []).append(
                Row(key=str(row.row_code).strip(), values=dict(row.values or {}), uid=str(row.row_uid), number_cols=cols)
            )
        codes = set(number_cols) | set(by_section)
        return {
            (name, code): Source(rows=by_section.get(code, []), cols=list(number_cols.get(code, [])), title=title)
            for code in codes
        }

    async def _load_external(self) -> None:
        refs: set = set()
        for rule in self.rules:
            _refs(rule.spec, refs)
        names = {name for name, _ in refs if name and name != 'cur'}
        for name in names:
            if name in ('prev_year', 'prev_period'):
                report = await self._prev_report(name)
                title = {'uz': "o'tgan yil", 'ru': 'прошлый год'} if name == 'prev_year' else \
                    {'uz': "o'tgan davr", 'ru': 'пред. период'}
                if report is not None:
                    # Versiya boshqa bo'lishi mumkin: kodlar bir xil deb olinadi (prev_map - keyin)
                    cols = await self._number_cols(report.form_version_id)
                    self.sources.update(await self._report_sources(report.id, cols, name, title))
            else:
                definition = (self.version.rule_sources or {}).get(name) if self.version else None
                if not definition:
                    raise RuleConfigError(f"Manba aniqlanmagan: {name!r} (FormVersion.rule_sources ga yozing)")
                report = await self._other_form_report(definition)
                section = definition.get('section')
                if report is not None:
                    cols = await self._number_cols(report.form_version_id)
                    loaded = await self._report_sources(report.id, cols, name, definition.get('title'))
                    self.sources[(name, None)] = loaded.get((name, section), Source(rows=[], cols=[]))
                else:
                    self.sources[(name, None)] = Source(rows=[], cols=[], title=definition.get('title'))

    async def _prev_report(self, kind: str) -> Optional[Report]:
        period = await self.db.get(Period, self.report.period_id)
        year, period_id = self.report.year - 1, self.report.period_id
        if kind == 'prev_period' and period is not None:
            same_type = (await self.db.scalars(
                sa.select(Period).where(Period.period_type == period.period_type).order_by(Period.order, Period.number)
            )).all()
            index = next((i for i, item in enumerate(same_type) if item.id == period.id), 0)
            if index > 0:
                year, period_id = self.report.year, same_type[index - 1].id
            else:
                year, period_id = self.report.year - 1, same_type[-1].id
        return await self._best_report(self.report.form_id, year, period_id, PREV_STATUSES)

    async def _other_form_report(self, definition: dict) -> Optional[Report]:
        form_id = await self.db.scalar(sa.select(Form.id).where(Form.code == str(definition.get('form'))))
        if form_id is None:
            return None
        year_def = definition.get('year', 0)
        year = year_def if isinstance(year_def, int) and year_def > 1000 else self.report.year + int(year_def or 0)
        period_def = definition.get('period', 'cur')
        period_id = self.report.period_id
        if isinstance(period_def, dict):
            period_id = await self.db.scalar(sa.select(Period.id).where(
                Period.period_type == period_def.get('type'), Period.number == period_def.get('number'),
            ))
            if period_id is None:
                return None
        return await self._best_report(form_id, year, period_id, OTHER_FORM_PRIORITY)

    async def _best_report(self, form_id: int, year: int, period_id: int, statuses: tuple) -> Optional[Report]:
        candidates = (await self.db.scalars(sa.select(Report).where(
            Report.organization_id == self.report.organization_id, Report.form_id == form_id,
            Report.year == year, Report.period_id == period_id, Report.status.in_(statuses),
        ))).all()
        return min(candidates, key=lambda report: statuses.index(report.status), default=None)

    # ---------------------------------------------------------------------------------------------------------
    # Kontekst
    # ---------------------------------------------------------------------------------------------------------

    def _resolve(self, name: str, section: Optional[str]) -> Source:
        if name not in ('cur', 'prev_year', 'prev_period'):
            return self.sources.get((name, None)) or Source(rows=[], cols=[])
        return self.sources.get((name, section)) or Source(rows=[], cols=list(self.number_cols.get(section or '', [])))

    def context(self, section: Optional[str], col_offset: Optional[int] = None) -> Context:
        org = {}
        if self.organization is not None:
            org = {key: getattr(self.organization, key, None) for key in ('inn', 'okpo', 'oked', 'soato', 'name')}
        label = (lambda col: str(int(col[1:]) + col_offset)) if col_offset is not None else None
        return Context(resolve=self._resolve, section=section, org=org, year=self.report.year,
                       period=self.period_number, lang=self.lang, col_label=label)

    def replace_section(self, section: str, rows: Iterable[Row]) -> None:
        """Saqlashda: joriy bo'lim manbasini bazadagi emas, kelgan (hali yozilmagan) satrlar bilan almashtiradi."""
        self.sources[('cur', section)] = Source(rows=list(rows), cols=list(self.number_cols.get(section, [])))

    def section_rules(self, section: Optional[str], kinds: Iterable[str]) -> list[FormRule]:
        kinds = set(kinds)
        return [
            rule for rule in self.rules
            if rule.kind in kinds and self.section_codes.get(rule.section_id) == section
            and (section is not None or rule.section_id is None)
        ]

    # ---------------------------------------------------------------------------------------------------------
    # Amallar
    # ---------------------------------------------------------------------------------------------------------

    def apply_on_save(self, section: str, old_values: dict[str, dict]) -> tuple[list[RuleIssue], set[tuple[str, str]]]:
        """
        Saqlashda joriy bo'limga (manba `replace_section` bilan kelgan satrlarga almashtirilgan bo'lishi kerak):
        - sanitize: manfiy son - xato, qiymat `precision` gacha yaxlitlanadi;
        - lock: faqat `clear: true` lar serverda majburlanadi - shart bajarilsa katak tozalanadi (masalan bob
          yopilganda). Oddiy bloklash frontendda (katakni o'chirib qo'yadi): bunday katakni ko'pincha frontend o'zi
          to'ldiradi (klassifikatordan nom va h.k.), server uni rad etsa katak bo'sh qolib ketardi;
        - calc: avto kataklar serverda qayta hisoblanadi (klient yuborgani e'tiborsiz).
        Natija: (xatolar, server yozgan kataklar {(row_uid, ustun)} - ular bo'lim versiyasiga kirmaydi).
        """
        errors: list[RuleIssue] = []
        server_cells: set[tuple[str, str]] = set()
        for rule in self.section_rules(section, [RuleKind.SANITIZE.value]):
            violations, fixes = engine.sanitize_violations(rule.spec, self.context(section))
            errors += [self._issue(rule, section, v) for v in violations]
            for row, col, value in fixes:
                row.set(col, value)
        for rule in self.section_rules(section, [RuleKind.LOCK.value]):
            if not rule.spec.get('clear'):
                continue
            for row, col, _clear in engine.locked_cells(rule.spec, self.context(section)):
                server_cells.add((row.uid, col))
                row.set(col, None)
        server_cells |= self.run_calcs(section)
        return errors, server_cells

    def run_calcs(self, section: str) -> set[tuple[str, str]]:
        specs = [rule.spec for rule in self.section_rules(section, [RuleKind.CALC.value])]
        if not specs:
            return set()
        ctx = self.context(section)
        engine.run_calcs_until_stable(specs, ctx)
        cells = set()
        for spec in specs:
            for b in engine.bindings(spec.get('each'), ctx):
                for row, col in engine._target_cells(spec.get('target'), b, ctx):
                    cells.add((row.uid, col))
        return cells

    def validate(self, sections: Optional[Iterable[str]] = None) -> ValidationResult:
        """Barcha (yoki berilgan) bo'limlar qoidalari + yakuniy (bo'limsiz) qoidalar. calc'lar avval hisoblanadi."""
        codes = list(sections) if sections is not None else sorted(set(self.section_codes.values()))
        for code in codes:
            self.run_calcs(code)
        result = ValidationResult()
        for code in codes + ([None] if sections is None else []):
            for rule in self.section_rules(code, [k.value for k in RuleKind]):
                ctx = self.context(code, rule.spec.get('col_offset'))
                try:
                    if rule.kind in CHECK_KINDS:
                        violations = engine.run_check({**rule.spec, 'no': rule.spec.get('no', rule.no)}, ctx)
                    elif rule.kind == RuleKind.UNIQUE.value:
                        violations = engine.run_unique(rule.spec, ctx)
                    elif rule.kind == RuleKind.ONE_OF.value:
                        violations = engine.run_one_of(rule.spec, ctx)
                    elif rule.kind == RuleKind.SANITIZE.value:
                        violations, _ = engine.sanitize_violations(rule.spec, ctx)
                    else:
                        continue
                except RuleConfigError as exc:
                    # Qoida noto'g'ri yozilgan bo'lsa hisobot bloklanmaydi, lekin bu ko'rinib turadi
                    result.skipped.append({'rule_id': rule.id, 'no': rule.no, 'section': code, 'row_uid': None,
                                           'column': None, 'reason': f'config_error: {exc}'})
                    continue
                for violation in violations:
                    issue = self._issue(rule, code, violation)
                    (result.warnings if issue.severity == RuleSeverity.WARNING.value else result.errors).append(issue)
                for skipped in ctx.skipped:
                    result.skipped.append({
                        'rule_id': rule.id, 'no': rule.no, 'section': code,
                        'row_uid': skipped.row.uid if skipped.row else None, 'column': skipped.column,
                        'reason': skipped.reason,
                    })
        return result

    def section_values(self, section: str) -> dict[str, dict]:
        """Hisoblangandan keyingi qiymatlar: row_uid -> values (bazaga yozish uchun)."""
        source = self.sources.get(('cur', section))
        return {row.uid: row.values for row in source.rows} if source else {}

    def _issue(self, rule: FormRule, section: Optional[str], violation: engine.Violation) -> RuleIssue:
        row = violation.row
        return RuleIssue(
            rule_id=rule.id, no=rule.no, kind=rule.kind,
            severity=rule.severity if rule.kind != RuleKind.SANITIZE.value else RuleSeverity.ERROR.value,
            needs_comment=rule.needs_comment, section=section,
            row_uid=row.uid if row is not None else None, row_code=row.key if row is not None else None,
            column=violation.column, message=violation.message,
        )
