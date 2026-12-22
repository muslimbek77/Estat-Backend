__all__ = (
    'InspectorPosition',
)

import enum


class InspectorPosition(str, enum.Enum):
    INSPECTOR = 'inspector'      # oddiy inspektor: biriktirilgan hisobotlarni tekshiradi
    SENIOR = 'senior'            # bosh mutaxassis: boshqa inspektorlarga hisobot biriktira oladi
    HEAD = 'head'                # bo'lim/boshqarma rahbari: o'z boshqarmasidagi hamma narsani ko'radi
