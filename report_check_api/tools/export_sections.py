"""Bo'limlar ma'lumotnomasi: har bir forma/yil uchun TY `section` kodi → estat varag'i.

Raqamli hukumatga beriladi (TY 7.2: "Hisobot shakllari ma'lumotnomasidan"). Servis bilan bir xil qoidadan foydalanadi
(app.mapping.number_sections), mapping.json dagi aniq moslik (forms.<id>.sections) bo'lsa — o'sha ko'rsatiladi.

    python tools/export_sections.py                 → docs/bolimlar_malumotnomasi.csv
    python tools/export_sections.py --year 2025 out.csv
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg2  # noqa: E402

from app.config import settings  # noqa: E402
from app.mapping import Mapping, number_sections  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('out', nargs='?', default='docs/bolimlar_malumotnomasi.csv')
    parser.add_argument('--year', type=int)
    args = parser.parse_args()

    mapping = Mapping.load(settings.mapping_file)
    conn = psycopg2.connect(settings.database_url, options='-c default_transaction_read_only=on')
    cur = conn.cursor()
    cur.execute('''SELECT ft.form_id, ft.year, rt.id, rt.json_form_id, rt."order", rt.chapter, rt.title, rt.title_ru
                     FROM app_reporttype rt JOIN app_formtype ft ON ft.id = rt.form_type_id
                    WHERE %s IS NULL OR ft.year = %s
                    ORDER BY ft.form_id, ft.year, rt."order"''', (args.year, args.year))
    groups = {}
    for form_id, year, *rest in cur.fetchall():
        groups.setdefault((form_id, year), []).append(rest)
    conn.close()

    # TY form_id → estat form_id (mapping.json: forms.<ty>.estat_form_id)
    ty_ids = {}
    for ty_id in mapping.forms:
        ty_ids.setdefault(mapping.estat_form_id(ty_id), []).append(ty_id)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with open(out, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow(['form_id', 'yil', 'section', 'estat_varaq', 'bob', 'nomi', 'nomi_ru'])
        for (form_id, year), items in sorted(groups.items(), key=lambda kv: (kv[0][0].zfill(6), kv[0][1])):
            info = {rt_id: (chapter, title, title_ru) for rt_id, _, _, chapter, title, title_ru in items}
            numbered = number_sections([(rt_id, jf, order, chapter, title)
                                        for rt_id, jf, order, chapter, title, _ in items])
            for ty_form in ty_ids.get(form_id, [form_id]):
                explicit = {jf: code for code, jf in mapping.forms.get(ty_form, {}).get('sections', {}).items()}
                for code, (rt_id, jf) in numbered.items():
                    chapter, title, title_ru = info[rt_id]
                    w.writerow([ty_form, year, explicit.get(jf, code), jf, (chapter or '').strip(),
                                ' '.join((title or '').split()), ' '.join((title_ru or '').split())])
                    rows += 1
    print('{}: {} qator, {} forma/yil'.format(out, rows, len(groups)))


if __name__ == '__main__':
    main()
