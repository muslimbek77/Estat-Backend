__all__ = (
    'ReportSection',
    'ReportRow',
    'ReportCellComment',
)

import uuid
from typing import Any, Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base, BaseModel

if TYPE_CHECKING:
    from apps.forms.models import FormSection
    from .reports import Report


class ReportSection(BaseModel):
    """
    Hisobotning bitta bo'limi (forma jadvali) uchun kiritilgan ma'lumot. Eski `data_report` (`app.Report`).

    Eski jadvalda `inn`, `year`, `period`, `status`, `inspector`, `inspector_review`, `attempts`,
    `section` - hammasi `ReportRoot` dagining takrori edi (va vaqt bilan bir-biridan farqlanib qolardi),
    `created_at`/`last_updated` esa unix timestamp (int) edi. Endi faqat bo'limga xos ma'lumot qoldi.

    (report_id, form_section_id) unique: eski `pre_save` signali ikkinchi nusxani jimgina o'chirardi.
    Satrlarda vaqt belgisi yo'q: bo'lim qachon o'zgargani shu yerdagi `updated_at` da.
    """
    __tablename__ = 'report_sections'
    __table_args__ = (
        sa.UniqueConstraint('report_id', 'form_section_id', name='uq_report_sections_report_section'),
    )

    report_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('reports.id', ondelete='CASCADE'))
    form_section_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_sections.id', ondelete='RESTRICT'), index=True,
    )
    # Optimistik lock (ARCHITECTURE.md 10.2): foydalanuvchi kiritgan qiymat o'zgarganda +1, API'da ETag
    version: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    # Oxirgi saqlagan foydalanuvchi va IP (audit)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(pg.INET, nullable=True)

    report: Mapped['Report'] = relationship(back_populates='sections')
    form_section: Mapped['FormSection'] = relationship()
    # Barcha satrlar (ota va ichki). Daraxt ko'rinishi uchun `root_rows`.
    rows: Mapped[list['ReportRow']] = relationship(
        back_populates='report_section', order_by='ReportRow.row_index',
        cascade='all, delete-orphan', passive_deletes=True,
    )

    @property
    def root_rows(self) -> list['ReportRow']:
        return [row for row in self.rows if row.parent_id is None]


class ReportRow(Base):
    """
    Bo'limdagi bitta satr va uning kataklari. Eski `data_report_cells` (`app.ReportCell`).

    Eski jadval: `g1` ... `g45` - 45 ta `varchar(255) NOT NULL` ustun. Har satrda 45 ta qiymat (ko'pi bo'sh
    satr), son ham matn bo'lib saqlanadi ("1250,5", "1 250.5", "x"), 46-ustun kerak bo'lsa migratsiya.

    Endi kataklar bitta `values` JSONB da, kalit - `FormColumn.key`:
        {"g1": "101", "g2": 1250.5, "g3": "0101", "g7": true}
    - Faqat to'ldirilgan kataklar saqlanadi; bo'sh katak - kalit yo'q ("" yoki null yozilmaydi).
    - Qiymat TIPLANGAN: saqlashdan oldin `FormColumn.value_type` bo'yicha tekshiriladi va keltiriladi.
      Son - JSON number (PostgreSQL uni `numeric` sifatida aniq saqlaydi, float yo'qotishi yo'q),
      klassifikator - element kodi (string), belgi - true/false, sana - 'YYYY-MM-DD'.
      Shunda `(values->'g2')::numeric` har doim ishlaydi, "x" yoki vergulli son uchramaydi.
    - Ustunlar soni cheklanmagan, yangi forma uchun migratsiya kerak emas.
    Bu - tahrirlash uchun saqlash (bo'limni bitta so'rovda o'qish/yozish). Ko'rsatkichlarni tashkilotlar
    bo'yicha yig'ish shu jadvaldan emas, `ReportFact` dan qilinadi.

    Satrni aniqlash: `row_code` + `row_index` (+ `parent_id`).
    - belgilangan satr: row_code = `FormRow.code` ('101'), row_index = 0;
    - dinamik satr: row_code = tashkilot tanlagan klassifikator kodi, row_index = bo'limdagi tartib raqami;
    - ichki satr: row_code = ota satrniki, row_index = ota ichidagi tartib raqami, `parent_id` = ota.
      (Eski `row` = "<ota>_<n>" matni olib tashlandi: u `parent_id` + `row_index` ning takrori edi.)

    Eng katta jadval, shuning uchun ataylab yengil: `created_at`/`updated_at` va ularning indeksi yo'q
    (vaqt `ReportSection.updated_at` da), jami 3 ta indeks (PK, bitta unique, ichki satrlar uchun partial).
    """
    __tablename__ = 'report_rows'
    __table_args__ = (
        # Bitta indeks ikki ishni qiladi: unique'lik va bo'limni o'qish (report_section_id - birinchi ustun).
        # NULLS NOT DISTINCT (PG 15+): ota satrlarda parent_id NULL bo'lsa ham takror yozilmaydi.
        sa.UniqueConstraint(
            'report_section_id', 'row_code', 'row_index', 'parent_id',
            name='uq_report_rows_section_code_index_parent', postgresql_nulls_not_distinct=True,
        ),
        # Ota o'chirilganda ichki satrlarni topish (CASCADE). Ichki satrlar kam, indeks kichik
        sa.Index(
            'ix_report_rows_parent_id', 'parent_id', postgresql_where=sa.text('parent_id IS NOT NULL'),
        ),
        # Satrning barqaror ID'si bo'lim ichida takrorlanmaydi; API satrni shu bo'yicha topadi
        sa.UniqueConstraint('report_section_id', 'row_uid', name='uq_report_rows_section_row_uid'),
    )

    # Base dagi `id` ga qo'shimcha indeks qo'yilgan (PK ustiga takror); bu jadvalda u ortiqcha yuk
    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    report_section_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('report_sections.id', ondelete='CASCADE'),
    )
    parent_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('report_rows.id', ondelete='CASCADE'), nullable=True,
    )
    # Barqaror ID: dinamik / ichki satrga frontend beradi (UUIDv7), belgilangan satrga server.
    # row_index o'zgarsa ham (satr o'chirildi, tartib almashdi) row_uid o'zgarmaydi.
    row_uid: Mapped[uuid.UUID] = mapped_column(
        sa.UUID, default=uuid.uuid4, server_default=sa.text('gen_random_uuid()'),
    )
    row_code: Mapped[str] = mapped_column(sa.String(64))
    row_index: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    values: Mapped[dict[str, Any]] = mapped_column(
        pg.JSONB, default=dict, server_default=sa.text("'{}'::jsonb"),
    )

    report_section: Mapped['ReportSection'] = relationship(back_populates='rows')
    parent: Mapped[Optional['ReportRow']] = relationship(remote_side='ReportRow.id', back_populates='children')
    children: Mapped[list['ReportRow']] = relationship(
        back_populates='parent', order_by='ReportRow.row_index', passive_deletes=True,
    )
    comments: Mapped[list['ReportCellComment']] = relationship(back_populates='row', passive_deletes=True)

    def get(self, column: str, default=None):
        return (self.values or {}).get(column, default)


class ReportCellComment(BaseModel):
    """
    Inspektorning aniq katakka (satr + ustun) izohi. Eski `app.ReportCellReview`.
    `is_resolved` qo'shildi: tashkilot tuzatgach izoh yopiladi, qayta tekshiruvda faqat ochiqlari ko'rinadi.
    """
    __tablename__ = 'report_cell_comments'

    row_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('report_rows.id', ondelete='CASCADE'), index=True,
    )
    column: Mapped[str] = mapped_column(sa.String(16))  # FormColumn.key: 'g5'
    comment: Mapped[str] = mapped_column(sa.Text)
    author_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)
    is_resolved: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())

    row: Mapped['ReportRow'] = relationship(back_populates='comments')
