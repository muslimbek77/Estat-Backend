"""
`ReportFact` (analitika jadvali) ni to'ldirish: hisobot qabul qilinganda yoziladi, qayta ochilganda o'chiriladi.

Faqat sonli ko'rsatkich ustunlari (`FormColumn.is_numeric`). Ichki satr: `row_index` - ota satrniki,
`sub_index` - ichki satr tartibi + 1 (ota satrning o'zi - 0).
"""

__all__ = (
    'write_facts',
    'delete_facts',
)

from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from apps.forms.constants import ColumnScope
from apps.forms.models import FormColumn, FormSection
from apps.reports.models import Report, ReportFact, ReportRow, ReportSection

INSERT_BATCH = 5000


async def delete_facts(session: AsyncSession, report: Report) -> None:
    await session.execute(
        sa.delete(ReportFact).where(ReportFact.year == report.year, ReportFact.report_id == report.id)
        .execution_options(synchronize_session=False)
    )


async def write_facts(session: AsyncSession, report: Report) -> int:
    """Hisobotning sonli kataklarini qayta yozadi. Yozilgan qatorlar soni qaytadi."""
    await delete_facts(session, report)

    columns = (await session.execute(
        sa.select(FormColumn).join(FormSection, FormSection.id == FormColumn.section_id)
        .where(FormSection.form_version_id == report.form_version_id)
    )).scalars().all()
    numeric: dict[tuple[int, str, str], int] = {
        (column.section_id, column.scope, column.key): column.number for column in columns if column.is_numeric
    }
    if not numeric:
        return 0

    rows = (await session.execute(
        sa.select(ReportRow, ReportSection.form_section_id)
        .join(ReportSection, ReportSection.id == ReportRow.report_section_id)
        .where(ReportSection.report_id == report.id)
    )).all()
    by_id = {row.id: row for row, _ in rows}

    facts: list[dict] = []
    for row, section_id in rows:
        parent = by_id.get(row.parent_id) if row.parent_id else None
        scope = ColumnScope.CHILD.value if parent else ColumnScope.ROW.value
        for key, value in (row.values or {}).items():
            number = numeric.get((section_id, scope, key))
            if number is None or isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            facts.append({
                'year': report.year, 'period_id': report.period_id, 'report_id': report.id,
                'organization_id': report.organization_id, 'form_id': report.form_id,
                'form_section_id': section_id, 'row_code': row.row_code,
                'row_index': parent.row_index if parent else row.row_index,
                'sub_index': row.row_index + 1 if parent else 0,
                'column_no': number, 'value': Decimal(str(value)),
            })
    for start in range(0, len(facts), INSERT_BATCH):
        await session.execute(sa.insert(ReportFact), facts[start:start + INSERT_BATCH])
    return len(facts)
