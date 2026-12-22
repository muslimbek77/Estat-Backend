from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class RegionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    parent_id: Optional[int]
    level: str
    name_uz: str
    name_cyr: Optional[str]
    name_ru: Optional[str]
    name_kr: Optional[str]
    name_en: Optional[str]


class SphereOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: Optional[str]
    name_uz: str
    name_cyr: Optional[str]
    name_ru: Optional[str]
    name_kr: Optional[str]
    name_en: Optional[str]
    description: Optional[str]


class PeriodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    period_type: str
    number: int
    name_uz: str
    name_cyr: Optional[str]
    name_ru: Optional[str]
    name_kr: Optional[str]
    name_en: Optional[str]


class CodeOut(BaseModel):
    id: int
    code: str
    code_ru: Optional[str] = Field(description="Ruscha yorliq (kod o'rniga ko'rsatiladigan qisqa nom bo'lsa)")
    name_uz: Optional[str] = Field(description="Birinchi matn qatori (o'zbekcha)")
    name_ru: Optional[str]
    contents: list[dict[str, Optional[str]]] = Field(
        description='Barcha matn qatorlari [{"uz": ..., "ru": ...}] (ba\'zi kodlarda bir nechta qator)',
    )
    parent_id: Optional[int]


class CodePageOut(BaseModel):
    results: list[CodeOut]
    count: int
    page: int
    total_pages: int
    group: str
    restricted: bool = Field(description="Ro'yxat tashkilotga ruxsat etilgan kodlar bilan cheklangan (OrganizationCode)")
