# Eski formalarni import qilish

Eski e-Stat (`stat_backend`) formalari ikki joyda turadi:

| Nima | Qayerda | Import |
|---|---|---|
| Jadval tuzilmasi: sarlavha, satrlar, kataklar, ustun turlari | `stat_backend/forms/<kod>[/<yil>]/<n>.json` | Fayldan |
| Forma nomi, muddat matni, bo'lim (tab) nomlari, bob, paragraf | Eski bazadagi `app_formtype`, `app_reporttype` jadvallari | Meta JSON fayldan (pastda SQL) |

## Ishga tushirish

estat-core papkasidan, eski `forms` papkasini konteynerga ulab:

```powershell
docker compose run --rm --no-deps --entrypoint python `
  -v "C:\...\stat_backend\forms:/legacy/forms:ro" -v "C:\...\meta:/meta:ro" `
  app cli.py import-forms --path /legacy/forms --code 602 --year 2025 --meta /meta/602.json --publish
```

| Parametr | Ma'nosi |
|---|---|
| `--year 2024 2025` | Bir nechta versiya. Fayllar `forms/<kod>/<yil>/` dan, papka bo'lmasa `forms/<kod>/` dan (eski tizimdagidek) |
| `--meta` | Nomlar va bo'lim sarlavhalari. Forma bazada yo'q bo'lsa unda (yoki parametrlarda) `name_uz`, `sphere_id`, `period_id` majburiy |
| `--sphere-id`, `--period-id`, `--name-uz`, `--name-ru` | Meta'dagi qiymat o'rniga |
| `--publish` | Versiyani darhol `published` qilish. Aks holda `draft`: tashkilotlarga ko'rinmaydi |
| `--replace` | `published` versiyani ham qayta yozish. Hisobot bog'langan versiyaga baribir tegilmaydi |
| `--dry-run` | Bazaga yozmaydi, faqat nechta bo'lim, satr, ustun chiqishini va ogohlantirishlarni ko'rsatadi |

Qayta ishga tushirish xavfsiz: `draft` versiyaning bo'limlari o'chirilib, qaytadan yoziladi.

## Nima qayerga tushadi

- `FormSection.layout.header`: `fields.static` qatorlari (sarlavha), colspan va rowspan bilan.
- `FormSection.layout.body`: `fields.dynamic` qatorlari aynan eski tartibda. Kiritish katagi o'rnida
  `{"column": "g2"}`, satrda `"row": "101"` (yoki dinamik bo'limda `"template": "t1"`). Oraliq sarlavhalar,
  bir nechta satrga cho'zilgan nomlar (rekvizitlar bo'limi) shu yerda saqlanadi. T3 javobida `sections[].body`.
- `FormColumn`: har bir `g<N>` uchun bitta. Turi va rejimi shu ustundagi kataklarning ko'pchiligi bo'yicha,
  nomi sarlavhadagi shu ustun ustidagi eng pastki katakdan ("A", "1" kabi raqamlash qatori hisobga olinmaydi).
  `store_type: unique_id` ustuni `role=row_code`. `group_name` -> `code_group` (bazada yo'q guruh bo'sh holda yaratiladi).
- `FormRow`: har bir satr kodi uchun bitta. Nomi satrdagi birinchi matnli katakdan, chekinishi `padding-left`
  (har 20px = 1 daraja) bo'yicha. `cells` da faqat ustundan farqi: yopiq "X" katak `mode: closed`, oldindan
  yozilgan qiymat `default`.
- Matn: HTML'dan faqat `b, i, u, sup, sub, br` qoladi (`font-weight:bold` -> `<b>`). Eski formalar o'zbek
  kirillida bo'lsa, asl matn `*_cyr` ga, lotinga o'girilgani `*_uz` ga yoziladi. Ruscha matn `data_ru` (va
  `data_RU`, `dataru`, `dat_ru` kabi xato yozilganlari) dan.

## Ogohlantirishlar

Barcha 5 252 ta faylda sinab ko'rilgan (2026-11-17), xato bilan to'xtagani yo'q. Uchraydigan ogohlantirishlar:

| Ogohlantirish | Soni | Ma'nosi |
|---|---|---|
| Bo'lim bo'sh (fields yo'q) | 641 | Faylda faqat `{"id": ...}` bor. Bo'lim sarlavhasiz va satrsiz yaratiladi |
| Satr kodi katagi yo'q | 175 | Satrda kiritish katagi bor, lekin `unique_id` yo'q. Eski tizim bunday satrni saqlamagan. Ko'rinish sifatida olinadi |
| Bir nechta satr kodi katagi | 60 | Birinchisi satr kodi bo'ladi |
| Satr kodi takrorlangan | 5 | Ikkinchi satr faqat ko'rinishda qoladi, qiymati birinchisiga tegishli bo'ladi |

## Meta fayl: eski bazadan olish

Eski bazada (faqat o'qish) har bir forma va yil uchun:

```sql
SELECT json_build_object(
    'name_uz', ft.title, 'name_ru', ft.title_ru,
    'deadline_note_uz', ft.deadline, 'deadline_note_ru', ft.deadline_ru,
    'legacy_formtype_id', ft.id, 'legacy_sphere_id', ft.sphere_id, 'legacy_period_id', ft.period_id,
    'sections', (
        SELECT json_object_agg(rt."order", json_build_object(
            'title_uz', rt.title, 'title_ru', rt.title_ru,
            'chapter_uz', rt.chapter, 'chapter_ru', rt.chapter_ru,
            'paragraph_uz', rt.paragraph, 'paragraph_ru', rt.paragraph_ru,
            'is_submittable', rt.is_submittable))
        FROM app_reporttype rt WHERE rt.form_type_id = ft.id)
)
FROM app_formtype ft
WHERE ft.form_id = '602' AND ft.year = 2025;
```

`legacy_*` kalitlari import qilinmaydi, ular eski id'lar. Yangi bazadagi soha va davr id'sini `sphere_id`,
`period_id` ga qo'lda yozing (yoki `--sphere-id`, `--period-id`).

## Hali qilinmagan

- Klassifikator kodlari (`app_code`, `app_codegroup`): import yaratgan guruhlar bo'sh. Ular alohida yuklanadi.
- Eski hisobotlar ma'lumoti (`data_report_cells`): satr kodi (`row`) shu import bergan `FormRow.code` bilan mos tushadi.
- Barcha formalarni bir yo'la import qilish. Hozir buyruq bitta forma uchun, meta bilan.
