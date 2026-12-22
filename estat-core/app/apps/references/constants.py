__all__ = (
    'RegionLevel',
    'PeriodType',
)

import enum


class RegionLevel(str, enum.Enum):
    """Hudud darajasi (SOATO ierarxiyasi). Eski `Region` da faqat mptt daraxti bor edi, daraja yo'q edi."""
    COUNTRY = 'country'      # 1700 - O'zbekiston
    REGION = 'region'        # viloyat / Qoraqalpog'iston / Toshkent sh.
    DISTRICT = 'district'    # tuman / shahar
    MAHALLA = 'mahalla'      # mahalla / qishloq fuqarolar yig'ini


class PeriodType(str, enum.Enum):
    """Hisobot davriyligi. Eski `Period.TYPES` bilan bir xil qiymatlar (ma'lumot ko'chirish oson bo'lsin)."""
    MONTHLY = 'monthly'          # oylik (12 ta davr)
    QUARTER = 'quarter'          # choraklik (4)
    THREETIMES = 'threetimes'    # yiliga 3 marta
    TWICE = 'twice'              # yarim yillik (2)
    ANNUAL = 'annual'            # yillik (1)
    INTWOYEARS = 'intwoyears'    # 2 yilda bir marta
