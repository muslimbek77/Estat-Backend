__all__ = (
    'ReportFact',
)

from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from config.db import Base

_id_seq = sa.Sequence('report_facts_id_seq')


class ReportFact(Base):
    """
    Analitika uchun: qabul qilingan hisobotlardagi har bir sonli katak - bitta qator.

    `ReportRow.values` (JSONB) hisobotni tahrirlash uchun qulay, lekin statistikaning asosiy savoli -
    "1-korxona, 2-bo'lim, 101-satr, 3-ustun: viloyatlar kesimida yig'indi" - unda yuz minglab JSONB'ni
    ochishni talab qiladi. Shu savol uchun ma'lumot bu yerda "uzun" ko'rinishda turadi:

        SELECT left(r.soato, 4), sum(f.value)
        FROM report_facts f JOIN reports r ON r.id = f.report_id
        WHERE f.year = 2026 AND f.form_section_id = 812 AND f.row_code = '101' AND f.column_no = 3
          AND f.period_id = 7
        GROUP BY 1;

    Qoidalar:
    - Hisobot QABUL QILINGANDA (`accepted`) uning sonli kataklari (`FormColumn.is_numeric`) shu yerga
      yoziladi; qayta ochilsa (`reopened`) - `report_id` bo'yicha o'chiriladi. Tashkilot tahrirlayotgan
      qoralama bu jadvalga tushmaydi, shuning uchun analitika tahrirlash yukiga xalaqit bermaydi.
    - Manba emas, hosila: istalgan payt `report_rows` dan qayta qurish mumkin.
    - Hudud / faoliyat turi kesimi `reports.soato` / `reports.oked` dan (bu yerda takrorlanmaydi).
    - `row_code` dinamik bo'limda klassifikator kodi (mahsulot, mamlakat), ya'ni mahsulot kesimida ham yig'iladi.
    - Ichki satr: `sub_index` > 0 (ota satrning o'zi - `sub_index` = 0).

    Jadval `year` bo'yicha RANGE partitsiyalangan: so'rov faqat kerakli yil bo'lagini o'qiydi, eski yil
    bitta buyruq bilan arxivlanadi. Partitsiyalarni migratsiya yaratadi (alembic autogenerate ularni
    ko'rmaydi):
        CREATE TABLE report_facts_y2026 PARTITION OF report_facts FOR VALUES FROM (2026) TO (2027);
    PostgreSQL 15 da partitsiyalangan jadvalda IDENTITY ishlamaydi, shuning uchun `id` - sequence'dan.
    """
    __tablename__ = 'report_facts'
    __table_args__ = (
        # Asosiy so'rov: bitta ko'rsatkich (bo'lim + satr + ustun) barcha tashkilotlar bo'yicha
        sa.Index('ix_report_facts_indicator', 'form_section_id', 'row_code', 'column_no', 'period_id'),
        # Hisobot qayta ochilganda o'chirish / tashkilotning o'z ko'rsatkichlari
        sa.Index('ix_report_facts_report_id', 'report_id'),
        {'postgresql_partition_by': 'RANGE (year)'},
    )

    # Partitsiya kaliti PK tarkibida bo'lishi shart
    id: Mapped[int] = mapped_column(
        sa.BigInteger, _id_seq, server_default=_id_seq.next_value(), primary_key=True,
    )
    year: Mapped[int] = mapped_column(sa.SmallInteger, primary_key=True)

    period_id: Mapped[int] = mapped_column(sa.BigInteger)
    # ForeignKey'lar ataylab yo'q: milliardlab qatorda har insert'da tekshiruv qimmat,
    # yaxlitlikni yuklovchi kod ta'minlaydi (qatorlar faqat `reports` dan hosil qilinadi)
    report_id: Mapped[int] = mapped_column(sa.BigInteger)
    organization_id: Mapped[int] = mapped_column(sa.BigInteger)
    form_id: Mapped[int] = mapped_column(sa.BigInteger)
    form_section_id: Mapped[int] = mapped_column(sa.BigInteger)

    row_code: Mapped[str] = mapped_column(sa.String(64))
    row_index: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    sub_index: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    column_no: Mapped[int] = mapped_column(sa.SmallInteger)   # FormColumn.number
    value: Mapped[Decimal] = mapped_column(sa.Numeric)
