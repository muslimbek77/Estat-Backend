"""Mavjud rules/<forma>/<yil>.json (qo'lda o'girilgan bo'limlar) + convert.py natijasi -> yangi qoidalar fayli.

    python merge.py <repo rules.json | -> <out.json> <merged.json> [--keep form_602_2,form_602_3]

--keep: repodagi fayldan saqlanadigan (qo'lda o'girilgan) bo'limlar; convert.py ni shu bo'limlar uchun --skip bilan
ishga tushiring. Repoda fayl bo'lmasa (yangi forma) birinchi argument '-' - form/year out.json dan olinadi.
"""
import json
import sys

keep = set()
if '--keep' in sys.argv:
    keep = set(sys.argv[sys.argv.index('--keep') + 1].split(','))
gen = json.load(open(sys.argv[2], encoding='utf-8'))
base = json.load(open(sys.argv[1], encoding='utf-8')) if sys.argv[1] != '-' else \
    {'form': gen['form'], 'year': gen['year'], 'rules_status': 'partial', 'about': '', 'rules': []}
merged = dict(base)
sources = dict(base.get('sources') or {})
for name, d in gen['sources'].items():
    sources.setdefault(name, d)
merged['sources'] = sources
merged['rules'] = [r for r in base['rules'] if r['section'] in keep] + gen['rules']
note = "stat_backend logic_*.js dan avtomatik o'girildi (scripts/legacy_rules), har qoida note'ida manba chaqiruvi."
about = (base.get('about') or '').split(' Qolgan')[0]
merged['about'] = f"{about} Qolgan bo'limlar: {note}".strip() if keep else note
json.dump(merged, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('rules:', len(merged['rules']), 'sources:', len(sources))
