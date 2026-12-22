"""
Xizmat buyruqlari.

    python cli.py import-forms --path /legacy/forms --code 602 --year 2025 --meta meta.json [--publish] [--dry-run]
    python cli.py import-rules --file rules/602/2025.json [--dry-run]

Eski e-Stat forma JSON'larini (`stat_backend/forms/<kod>/<yil>/<n>.json`) forma versiyasi sifatida import qiladi.
Konteynerda eski papkani ulab ishlatish (estat-core papkasidan):

    docker compose run --rm --no-deps --entrypoint python \
        -v <stat_backend>/forms:/legacy/forms:ro -v <meta papka>:/meta:ro \
        app cli.py import-forms --path /legacy/forms --code 602 --year 2025 --meta /meta/602.json

Meta fayl (ixtiyoriy, eski bazadagi `app_formtype` / `app_reporttype` ma'lumoti; forma bazada bo'lmasa
name_uz, sphere_id, period_id majburiy):

    {"name_uz": "...", "name_ru": "...", "sphere_id": 12, "period_id": 9,
     "deadline_note_uz": "...", "deadline_note_ru": "...",
     "sections": {"1": {"title_uz": "Titul", "title_ru": "Титул", "chapter_uz": "...", "is_submittable": false}}}
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from config.apps import load_models
from config.db import db_helper


async def import_forms(args) -> int:
    from apps.forms.importer import FormImportError, ImportOptions, describe, import_form_version

    meta = {}
    if args.meta:
        meta = json.loads(Path(args.meta).read_text(encoding='utf-8-sig'))
    for key in ('name_uz', 'name_ru', 'sphere_id', 'period_id'):
        if getattr(args, key) is not None:
            meta[key] = getattr(args, key)
    years = args.year
    exit_code = 0
    for year in years:
        options = ImportOptions(
            forms_root=Path(args.path), code=args.code, year=year, meta=meta,
            publish=args.publish, replace=args.replace, dry_run=args.dry_run,
        )
        async with db_helper.session() as session:
            try:
                result = await import_form_version(session, options)
            except (FormImportError, FileNotFoundError) as exc:
                await session.rollback()
                print(f'import-forms {args.code} ({year}): {exc}', file=sys.stderr)
                exit_code = 1
                continue
            if args.dry_run:
                await session.rollback()
            else:
                await session.commit()
        summary = describe(result)
        print(f"import-forms {args.code} ({year}){' [dry-run]' if args.dry_run else ''}: "
              + json.dumps(summary, ensure_ascii=False))
        for warning in result.warnings[:args.show_warnings]:
            print(f'  ! {warning}')
        if len(result.warnings) > args.show_warnings:
            print(f'  ... yana {len(result.warnings) - args.show_warnings} ta ogohlantirish (--show-warnings N)')
    await db_helper.dispose()
    return exit_code


async def import_forms_batch(args) -> int:
    # Batchdagi har bir yozuv manifestdagi bitta forma-yilni ifodalaydi.
    from apps.forms.importer import ImportOptions, describe, import_form_version

    # Manifestni DB sessiyasini ochishdan oldin to'liq tekshiramiz.
    manifest = json.loads(Path(args.manifest).read_text(encoding='utf-8-sig'))
    if not isinstance(manifest, list) or not manifest:
        raise ValueError("Manifest bo'sh bo'lmagan JSON ro'yxati bo'lishi kerak")

    seen = set()
    for index, item in enumerate(manifest):
        if not isinstance(item, dict) or not item.get('code') or not item.get('year'):
            raise ValueError(f"Manifestning {index + 1}-qatorida code va year bo'lishi shart")
        try:
            key = (str(item['code']), int(item['year']))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Manifestning {index + 1}-qatorida year butun son bo'lishi kerak") from exc
        if key in seen:
            raise ValueError(f'Manifestda takroriy forma/yil bor: {key[0]} ({key[1]})')
        seen.add(key)

    results = []
    failures = []
    async with db_helper.session() as session:
        for item in manifest:
            code, year = str(item['code']), int(item['year'])
            options = ImportOptions(
                forms_root=Path(args.path),
                code=code,
                year=year,
                meta=item,
                publish=args.publish,
                replace=args.replace,
                dry_run=args.dry_run,
            )
            try:
                if args.continue_on_error:
                    # Savepoint xato chiqqan formani bekor qiladi, batchdagi qolganlari davom etadi.
                    async with session.begin_nested():
                        result = await import_form_version(session, options)
                else:
                    result = await import_form_version(session, options)
                results.append(((code, year), result))
            except Exception as exc:
                failures.append((code, year, str(exc)))
                if not args.continue_on_error:
                    await session.rollback()
                    print(f'Batch import bekor qilindi: {code} ({year}): {exc}', file=sys.stderr)
                    await db_helper.dispose()
                    return 1

        # Dry-run butun batchni tahlil qiladi, lekin natijalarni bazaga yozmaydi.
        if args.dry_run:
            await session.rollback()
        else:
            await session.commit()

    # Muvaffaqiyatlar va xatolarni alohida ko'rsatib, tuzatish kerak bo'lgan formani topishni osonlashtiramiz.
    for (code, year), result in results:
        label = f'{code} ({year})' + (' [dry-run]' if args.dry_run else '')
        print(f'{label}: ' + json.dumps(describe(result), ensure_ascii=False))
        for warning in result.warnings[:args.show_warnings]:
            print(f'  ! {warning}')
        if len(result.warnings) > args.show_warnings:
            print(f'  ... yana {len(result.warnings) - args.show_warnings} ta ogohlantirish')

    for code, year, error in failures:
        print(f'XATO {code} ({year}): {error}', file=sys.stderr)

    await db_helper.dispose()
    return 1 if failures else 0


async def import_rules(args) -> int:
    from apps.forms.rules.loader import RulesFileError, load_rules_file

    exit_code = 0
    for file in args.file:
        async with db_helper.session() as session:
            try:
                summary = await load_rules_file(session, Path(file), dry_run=args.dry_run)
            except (RulesFileError, FileNotFoundError, json.JSONDecodeError) as exc:
                await session.rollback()
                print(f'import-rules {file}:\n{exc}', file=sys.stderr)
                exit_code = 1
                continue
            if args.dry_run:
                await session.rollback()
            else:
                await session.commit()
        print(f"import-rules {file}{' [dry-run]' if args.dry_run else ''}: {json.dumps(summary, ensure_ascii=False)}")
    await db_helper.dispose()
    return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(prog='cli.py')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('import-forms', help="eski forma JSON'larini import qilish")
    p.add_argument('--path', required=True, help="eski `forms` papkasi")
    p.add_argument('--code', required=True, help='forma kodi (papka nomi): 602')
    p.add_argument('--year', required=True, type=int, nargs='+', help="versiya yili (bir nechta: --year 2024 2025)")
    p.add_argument('--meta', help='meta JSON fayl (nomlar, soha, davr, bo\'lim sarlavhalari)')
    p.add_argument('--name-uz', dest='name_uz')
    p.add_argument('--name-ru', dest='name_ru')
    p.add_argument('--sphere-id', dest='sphere_id', type=int)
    p.add_argument('--period-id', dest='period_id', type=int)
    p.add_argument('--publish', action='store_true', help="versiyani darhol e'lon qilish (aks holda draft)")
    p.add_argument('--replace', action='store_true', help="e'lon qilingan versiyani ham qayta yozish")
    p.add_argument('--dry-run', action='store_true', help='bazaga yozmasdan faqat tahlil')
    p.add_argument('--show-warnings', type=int, default=20)

    # Ko'p forma/yilni bitta manifest bilan boshqarish uchun batch buyrug'i.
    b = sub.add_parser('import-forms-batch', help='manifest orqali forma-yillarni import qilish')
    b.add_argument('--path', required=True, help='eski forms papkasining yo‘li')
    b.add_argument('--manifest', required=True, help='code/year/meta yozuvlari bo‘lgan JSON fayl')
    b.add_argument('--publish', action='store_true', help="versiyalarni e'lon qilish")
    b.add_argument('--replace', action='store_true', help='mavjud versiyani almashtirish')
    b.add_argument('--dry-run', action='store_true', help='DB ga yozmasdan tahlil qilish')
    b.add_argument('--show-warnings', type=int, default=10)
    b.add_argument('--continue-on-error', action='store_true',
                   help='xato formani tashlab, qolganlarini alohida savepoint bilan davom ettirish')

    r = sub.add_parser('import-rules', help="forma qoidalari faylini (rules/<forma>/<yil>.json) yuklash")
    r.add_argument('--file', required=True, nargs='+', help='rules/602/2025.json (bir nechta bo\'lishi mumkin)')
    r.add_argument('--dry-run', action='store_true', help="bazaga yozmasdan faqat tekshirish")

    args = parser.parse_args()
    load_models()
    if args.command == 'import-forms':
        return asyncio.run(import_forms(args))
    if args.command == 'import-forms-batch':
        return asyncio.run(import_forms_batch(args))
    if args.command == 'import-rules':
        return asyncio.run(import_rules(args))
    return 2


if __name__ == '__main__':
    sys.exit(main())
