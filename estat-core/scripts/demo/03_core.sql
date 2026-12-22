-- estat-core: har bir jadvalga 2-3 ta namuna yozuv.
-- psql o'zgaruvchilari (estat-auth users.id): insp1, insp2, bux, rahbar.
-- Namuna tashkilotlar `is_test = true`, nomlari "Namuna" bilan boshlanadi (04_cleanup.sql shular bo'yicha o'chiradi).
BEGIN;

SELECT set_config('demo.insp1', :'insp1', true),
       set_config('demo.insp2', :'insp2', true),
       set_config('demo.bux', :'bux', true),
       set_config('demo.rahbar', :'rahbar', true);

DO $$
DECLARE
    insp1  bigint := current_setting('demo.insp1')::bigint;
    insp2  bigint := current_setting('demo.insp2')::bigint;
    bux    bigint := current_setting('demo.bux')::bigint;
    rahbar bigint := current_setting('demo.rahbar')::bigint;

    r_uz bigint; r_tosh bigint; r_yunus bigint; r_andijon bigint;
    s_sanoat bigint; s_invest bigint; s_savdo bigint;
    p_year bigint; p_q1 bigint; p_q2 bigint;
    g_prod bigint; g_country bigint; g_oked bigint;
    c_wheat bigint; c_cotton bigint; c_cable bigint; c_uz bigint; c_ru bigint; c_cn bigint;
    f_korxona bigint; f_invest bigint; f_savdo bigint;
    v_k2023 bigint; v_k2026 bigint; v_i2025 bigint;
    sec_k1 bigint; sec_k2 bigint; sec_i1 bigint; sec_k23 bigint;
    o_zavod bigint; o_qurilish bigint; o_savdo bigint;
    rep_acc bigint; rep_sub bigint; rep_draft bigint;
    rs bigint; rs2 bigint; row101 bigint; row102 bigint; prow bigint; prow2 bigint;
    oc1 bigint; oc2 bigint;
BEGIN
    -- ================= references =================
    INSERT INTO regions (code, parent_id, level, name_uz, name_ru, "order", is_active, created_at, updated_at)
    VALUES ('1700', NULL, 'country', 'O''zbekiston Respublikasi', 'Республика Узбекистан', 0, true, now(), now())
    RETURNING id INTO r_uz;
    INSERT INTO regions (code, parent_id, level, name_uz, name_ru, "order", is_active, created_at, updated_at)
    VALUES ('1726', r_uz, 'region', 'Toshkent shahri', 'город Ташкент', 14, true, now(), now()) RETURNING id INTO r_tosh;
    INSERT INTO regions (code, parent_id, level, name_uz, name_ru, "order", is_active, created_at, updated_at)
    VALUES ('1703', r_uz, 'region', 'Andijon viloyati', 'Андижанская область', 2, true, now(), now()) RETURNING id INTO r_andijon;
    INSERT INTO regions (code, parent_id, level, name_uz, name_ru, "order", is_active, created_at, updated_at)
    VALUES ('1726266', r_tosh, 'district', 'Yunusobod tumani', 'Юнусабадский район', 1, true, now(), now()) RETURNING id INTO r_yunus;

    INSERT INTO spheres (slug, name_uz, name_ru, description, "order", is_active, created_at, updated_at)
    VALUES ('sanoat', 'Sanoat', 'Промышленность', 'Sanoat mahsulotlari ishlab chiqarish', 1, true, now(), now())
    RETURNING id INTO s_sanoat;
    INSERT INTO spheres (slug, name_uz, name_ru, description, "order", is_active, created_at, updated_at)
    VALUES ('investitsiya', 'Investitsiyalar', 'Инвестиции', 'Asosiy kapitalga investitsiyalar', 2, true, now(), now())
    RETURNING id INTO s_invest;
    INSERT INTO spheres (slug, name_uz, name_ru, description, "order", is_active, created_at, updated_at)
    VALUES ('savdo', 'Savdo', 'Торговля', 'Chakana va ulgurji savdo', 3, true, now(), now())
    RETURNING id INTO s_savdo;

    INSERT INTO periods (period_type, number, name_uz, name_ru, "order", created_at, updated_at)
    VALUES ('annual', 1, 'Yillik', 'Годовой', 100, now(), now()) RETURNING id INTO p_year;
    INSERT INTO periods (period_type, number, name_uz, name_ru, "order", created_at, updated_at)
    VALUES ('quarter', 1, 'I chorak', 'I квартал', 41, now(), now()) RETURNING id INTO p_q1;
    INSERT INTO periods (period_type, number, name_uz, name_ru, "order", created_at, updated_at)
    VALUES ('quarter', 2, 'II chorak', 'II квартал', 42, now(), now()) RETURNING id INTO p_q2;

    INSERT INTO code_groups (slug, name, description, is_active, created_at, updated_at)
    VALUES ('products', 'Mahsulotlar', 'Sanoat mahsulotlari klassifikatori (namuna)', true, now(), now())
    RETURNING id INTO g_prod;
    INSERT INTO code_groups (slug, name, description, is_active, created_at, updated_at)
    VALUES ('country', 'Mamlakatlar', 'Dunyo mamlakatlari klassifikatori (namuna)', true, now(), now())
    RETURNING id INTO g_country;
    INSERT INTO code_groups (slug, name, description, is_active, created_at, updated_at)
    VALUES ('OKED', 'OKED', 'Iqtisodiy faoliyat turlari (namuna)', true, now(), now())
    RETURNING id INTO g_oked;

    INSERT INTO codes (group_id, parent_id, code, code_ru, contents, "order", is_active, created_at, updated_at)
    VALUES (g_prod, NULL, '0101', NULL, '[{"uz": "Bug''doy", "ru": "Пшеница"}, {"uz": "tonna", "ru": "тонна"}]', 1, true, now(), now())
    RETURNING id INTO c_wheat;
    INSERT INTO codes (group_id, parent_id, code, code_ru, contents, "order", is_active, created_at, updated_at)
    VALUES (g_prod, NULL, '1320', NULL, '[{"uz": "Paxta tolasi", "ru": "Хлопковое волокно"}, {"uz": "tonna", "ru": "тонна"}]', 2, true, now(), now())
    RETURNING id INTO c_cotton;
    INSERT INTO codes (group_id, parent_id, code, code_ru, contents, "order", is_active, created_at, updated_at)
    VALUES (g_prod, NULL, '2732', NULL, '[{"uz": "Elektr kabellari", "ru": "Электрические кабели"}, {"uz": "km", "ru": "км"}]', 3, true, now(), now())
    RETURNING id INTO c_cable;
    INSERT INTO codes (group_id, parent_id, code, code_ru, contents, "order", is_active, created_at, updated_at)
    VALUES (g_country, NULL, '860', NULL, '[{"uz": "O''zbekiston", "ru": "Узбекистан"}]', 1, true, now(), now())
    RETURNING id INTO c_uz;
    INSERT INTO codes (group_id, parent_id, code, code_ru, contents, "order", is_active, created_at, updated_at)
    VALUES (g_country, NULL, '643', NULL, '[{"uz": "Rossiya", "ru": "Россия"}]', 2, true, now(), now())
    RETURNING id INTO c_ru;
    INSERT INTO codes (group_id, parent_id, code, code_ru, contents, "order", is_active, created_at, updated_at)
    VALUES (g_country, NULL, '156', NULL, '[{"uz": "Xitoy", "ru": "Китай"}]', 3, true, now(), now())
    RETURNING id INTO c_cn;
    INSERT INTO codes (group_id, parent_id, code, code_ru, contents, "order", is_active, created_at, updated_at)
    VALUES (g_oked, NULL, '27320', NULL, '[{"uz": "Boshqa elektr simlari va kabellari ishlab chiqarish", "ru": "Производство прочих проводов и кабелей"}]', 1, true, now(), now()),
           (g_oked, NULL, '41200', NULL, '[{"uz": "Turar va noturar binolar qurilishi", "ru": "Строительство жилых и нежилых зданий"}]', 2, true, now(), now()),
           (g_oked, NULL, '47190', NULL, '[{"uz": "Ixtisoslashmagan do''konlarda chakana savdo", "ru": "Розничная торговля в неспециализированных магазинах"}]', 3, true, now(), now());

    -- ================= forms =================
    -- Forma davri - periods ga FK (davriylik shu davrdan)
    INSERT INTO forms (code, sphere_id, period_id, name_uz, name_ru, "order", is_active, is_open, created_at, updated_at)
    VALUES ('1-korxona', s_sanoat, p_year, 'Korxona faoliyatining asosiy ko''rsatkichlari',
            'Основные показатели деятельности предприятия', 1, true, true, now(), now()) RETURNING id INTO f_korxona;
    INSERT INTO forms (code, sphere_id, period_id, name_uz, name_ru, "order", is_active, is_open, created_at, updated_at)
    VALUES ('4-invest', s_invest, p_q1, 'Asosiy kapitalga investitsiyalar',
            'Инвестиции в основной капитал', 1, true, true, now(), now()) RETURNING id INTO f_invest;
    INSERT INTO forms (code, sphere_id, period_id, name_uz, name_ru, "order", is_active, is_open, created_at, updated_at)
    VALUES ('1-savdo', s_savdo, p_q1, 'Chakana savdo aylanmasi', 'Оборот розничной торговли',
            1, true, false, now(), now()) RETURNING id INTO f_savdo;

    INSERT INTO form_versions (form_id, year, status, title_uz, title_ru, deadline_note_uz, deadline_note_ru, published_at, created_at, updated_at)
    VALUES (f_korxona, 2023, 'archived', NULL, NULL, 'Hisobot yilidan keyingi 1-martgacha', 'До 1 марта года, следующего за отчётным', '2023-01-10', now(), now())
    RETURNING id INTO v_k2023;
    INSERT INTO form_versions (form_id, year, status, title_uz, title_ru, deadline_note_uz, deadline_note_ru, published_at, created_at, updated_at)
    VALUES (f_korxona, 2026, 'published', 'Korxona faoliyatining asosiy ko''rsatkichlari (2026 tahriri)', NULL,
            'Hisobot yilidan keyingi 1-martgacha', 'До 1 марта года, следующего за отчётным', '2026-01-12', now(), now())
    RETURNING id INTO v_k2026;
    INSERT INTO form_versions (form_id, year, status, title_uz, title_ru, deadline_note_uz, deadline_note_ru, published_at, created_at, updated_at)
    VALUES (f_invest, 2025, 'published', NULL, NULL, 'Chorakdan keyingi oyning 15-sanasigacha', 'До 15 числа месяца, следующего за кварталом', '2025-01-05', now(), now())
    RETURNING id INTO v_i2025;

    INSERT INTO form_schedules (form_id, year, period_id, opens_on, deadline, is_open, created_at, updated_at)
    VALUES (f_korxona, 2026, p_year, '2027-01-01', '2027-03-01', true, now(), now()),
           (f_invest, 2026, p_q1, '2026-04-01', '2026-04-15', false, now(), now()),
           (f_invest, 2026, p_q2, '2026-07-01', '2026-07-15', true, now(), now());

    -- 1-korxona 2026: 1-bo'lim (belgilangan satrlar), 2-bo'lim (mahsulotlar - satr qo'shiladi)
    INSERT INTO form_sections (form_version_id, code, "order", kind, title_uz, title_ru, chapter_uz, chapter_ru,
                               paragraph_uz, paragraph_ru, instruction_file_uz, instruction_file_ru, is_submittable, layout, created_at, updated_at)
    VALUES (v_k2026, 'form_1korxona_1', 1, 'fixed', '1-bo''lim. Asosiy ko''rsatkichlar', 'Раздел 1. Основные показатели',
            'I bob', 'Глава I', NULL, NULL, 'instructions/1-korxona/2026/uz.pdf', 'instructions/1-korxona/2026/ru.pdf', false,
            '{"header": [["Ko''rsatkich", "Satr kodi", "Hisobot yili", "O''tgan yil"]], "column_order": ["title", "g1", "g2", "g3"]}',
            now(), now())
    RETURNING id INTO sec_k1;
    INSERT INTO form_sections (form_version_id, code, "order", kind, title_uz, title_ru, chapter_uz, chapter_ru,
                               paragraph_uz, paragraph_ru, instruction_file_uz, instruction_file_ru, is_submittable, layout, created_at, updated_at)
    VALUES (v_k2026, 'form_1korxona_2', 2, 'dynamic', '2-bo''lim. Mahsulot ishlab chiqarish', 'Раздел 2. Производство продукции',
            'II bob', 'Глава II', NULL, NULL, NULL, NULL, true,
            '{"header": [["Mahsulot kodi", "Hajmi", "Eksport qilingan mamlakat"]], "add_row_label": {"uz": "Mahsulot qo''shish", "ru": "Добавить продукцию"}}',
            now(), now())
    RETURNING id INTO sec_k2;
    INSERT INTO form_sections (form_version_id, code, "order", kind, title_uz, title_ru, chapter_uz, chapter_ru,
                               paragraph_uz, paragraph_ru, instruction_file_uz, instruction_file_ru, is_submittable, layout, created_at, updated_at)
    VALUES (v_k2023, 'form_1korxona_1', 1, 'fixed', '1-bo''lim. Asosiy ko''rsatkichlar (2023)', NULL,
            NULL, NULL, NULL, NULL, NULL, NULL, true, '{}', now(), now())
    RETURNING id INTO sec_k23;
    INSERT INTO form_sections (form_version_id, code, "order", kind, title_uz, title_ru, chapter_uz, chapter_ru,
                               paragraph_uz, paragraph_ru, instruction_file_uz, instruction_file_ru, is_submittable, layout, created_at, updated_at)
    VALUES (v_i2025, 'form_4invest_1', 1, 'fixed', '1-bo''lim. Investitsiyalar manbalari', 'Раздел 1. Источники инвестиций',
            NULL, NULL, NULL, NULL, NULL, NULL, true, '{"header": [["Manba", "Satr kodi", "Jami, mln so''m"]]}', now(), now())
    RETURNING id INTO sec_i1;

    INSERT INTO form_columns (section_id, scope, key, number, title_uz, title_ru, role, value_type, precision, unit,
                              code_group_id, mode, is_required, created_at, updated_at)
    VALUES
        (sec_k1, 'row', 'g1', 1, 'Satr kodi', 'Код строки', 'row_code', 'text', NULL, NULL, NULL, 'readonly', true, now(), now()),
        (sec_k1, 'row', 'g2', 2, 'Hisobot yili', 'Отчётный год', 'value', 'number', 1, 'mln so''m', NULL, 'editable', true, now(), now()),
        (sec_k1, 'row', 'g3', 3, 'O''tgan yil', 'Прошлый год', 'value', 'number', 1, 'mln so''m', NULL, 'editable', false, now(), now()),
        (sec_k2, 'row', 'g1', 1, 'Mahsulot kodi', 'Код продукции', 'row_code', 'code', NULL, NULL, g_prod, 'auto', true, now(), now()),
        (sec_k2, 'row', 'g2', 2, 'Ishlab chiqarilgan hajm', 'Объём производства', 'value', 'number', 2, 'natural birlikda', NULL, 'editable', true, now(), now()),
        (sec_k2, 'child', 'g1', 1, 'Eksport mamlakati', 'Страна экспорта', 'value', 'code', NULL, NULL, g_country, 'auto', true, now(), now()),
        (sec_k2, 'child', 'g2', 2, 'Eksport hajmi', 'Объём экспорта', 'value', 'number', 2, 'natural birlikda', NULL, 'editable', false, now(), now()),
        (sec_i1, 'row', 'g1', 1, 'Satr kodi', 'Код строки', 'row_code', 'text', NULL, NULL, NULL, 'readonly', true, now(), now()),
        (sec_i1, 'row', 'g2', 2, 'Jami', 'Всего', 'value', 'number', 1, 'mln so''m', NULL, 'editable', true, now(), now());

    INSERT INTO form_rows (section_id, code, "order", kind, title_uz, title_ru, has_children, cells, created_at, updated_at)
    VALUES
        (sec_k1, '101', 1, 'fixed', 'Mahsulot (ish, xizmat) sotishdan sof tushum', 'Чистая выручка от реализации продукции', false, '{}', now(), now()),
        (sec_k1, '102', 2, 'fixed', 'Xodimlarning o''rtacha ro''yxatdagi soni, kishi', 'Среднесписочная численность, чел.', false,
         '{"g2": {"precision": 0, "unit": "kishi"}, "g3": {"mode": "closed"}}', now(), now()),
        (sec_k1, '103', 3, 'fixed', 'Mehnatga haq to''lash fondi', 'Фонд оплаты труда', false, '{}', now(), now()),
        (sec_k2, 't1', 1, 'template', 'Mahsulot', 'Продукция', true, '{}', now(), now()),
        (sec_k23, '101', 1, 'fixed', 'Mahsulot sotishdan sof tushum', NULL, false, '{}', now(), now()),
        (sec_i1, '101', 1, 'fixed', 'Investitsiyalar - jami', 'Инвестиции - всего', false, '{}', now(), now()),
        (sec_i1, '102', 2, 'fixed', 'shu jumladan: korxonaning o''z mablag''lari', 'в том числе: собственные средства', false, '{}', now(), now()),
        (sec_i1, '103', 3, 'fixed', 'bank kreditlari', 'кредиты банков', false, '{}', now(), now());

    INSERT INTO form_codes (form_version_id, code_id, created_at, updated_at)
    VALUES (v_k2026, c_wheat, now(), now()), (v_k2026, c_cotton, now(), now()), (v_k2026, c_cable, now(), now());

    -- ================= organizations =================
    INSERT INTO organizations (inn, okpo, name, region_id, address, phone, email, soato, oked, soogu, skfs, opf, ptp,
                               is_active, is_test, contact_verified_at, synced_at, created_at, updated_at)
    VALUES ('309999001', '99990001', 'Namuna mexanika zavodi', r_yunus,
            'Toshkent sh., Yunusobod t., Amir Temur ko''chasi, 1-uy', '+998712000001', 'info@namuna-zavod.example',
            '1726266', '27320', '07194', '144', '153', '1', true, true, now() - interval '30 days', now() - interval '1 day', now(), now())
    RETURNING id INTO o_zavod;
    INSERT INTO organizations (inn, okpo, name, region_id, address, phone, email, soato, oked, soogu, skfs, opf, ptp,
                               is_active, is_test, contact_verified_at, synced_at, created_at, updated_at)
    VALUES ('309999002', '99990002', 'Namuna qurilish MChJ', r_tosh,
            'Toshkent sh., Chilonzor t., Bunyodkor shoh ko''chasi, 5-uy', '+998712000002', NULL,
            '1726294', '41200', NULL, '144', '152', '2', true, true, NULL, now() - interval '1 day', now(), now())
    RETURNING id INTO o_qurilish;
    INSERT INTO organizations (inn, okpo, name, region_id, address, phone, email, soato, oked, soogu, skfs, opf, ptp,
                               is_active, is_test, contact_verified_at, synced_at, created_at, updated_at)
    VALUES ('309999003', '99990003', 'Namuna savdo uyi', r_andijon,
            'Andijon sh., Navoiy shoh ko''chasi, 12-uy', '+998742000003', 'savdo@namuna.example',
            '1703401', '47190', NULL, '144', '110', '3', true, true, NULL, NULL, now(), now())
    RETURNING id INTO o_savdo;

    INSERT INTO organization_members (organization_id, user_id, position, added_by_user_id, created_at, updated_at)
    VALUES (o_zavod, rahbar, 'manager', NULL, now(), now()),
           (o_zavod, bux, 'accountant', rahbar, now(), now()),
           (o_qurilish, bux, 'accountant', NULL, now(), now());

    INSERT INTO organization_codes (organization_id, code_id, created_at, updated_at)
    VALUES (o_zavod, c_cable, now(), now()), (o_zavod, c_cotton, now(), now()), (o_qurilish, c_cable, now(), now());

    -- ================= reports =================
    -- 1) Zavod, 1-korxona 2026: qabul qilingan (2-urinishda)
    INSERT INTO reports (organization_id, form_id, form_version_id, year, period_id, soato, oked, status,
                         author_user_id, inspector_user_id, review_comment, attempts, submitted_at, assigned_at, reviewed_at, created_at, updated_at)
    VALUES (o_zavod, f_korxona, v_k2026, 2026, p_year, '1726266', '27320', 'accepted', bux, insp1,
            'Ma''lumotlar to''g''ri, qabul qilindi', 2, now() - interval '3 days', now() - interval '2 days 20 hours',
            now() - interval '2 days', now() - interval '10 days', now() - interval '2 days')
    RETURNING id INTO rep_acc;
    -- 2) Qurilish, 1-korxona 2026: yuborilgan, inspektor kutilmoqda
    INSERT INTO reports (organization_id, form_id, form_version_id, year, period_id, soato, oked, status,
                         author_user_id, inspector_user_id, review_comment, attempts, submitted_at, assigned_at, reviewed_at, created_at, updated_at)
    VALUES (o_qurilish, f_korxona, v_k2026, 2026, p_year, '1726294', '41200', 'submitted', bux, NULL,
            NULL, 1, now() - interval '5 hours', NULL, NULL, now() - interval '1 day', now() - interval '5 hours')
    RETURNING id INTO rep_sub;
    -- 3) Zavod, 4-invest 2026 II chorak: qoralama
    INSERT INTO reports (organization_id, form_id, form_version_id, year, period_id, soato, oked, status,
                         author_user_id, inspector_user_id, review_comment, attempts, submitted_at, assigned_at, reviewed_at, created_at, updated_at)
    VALUES (o_zavod, f_invest, v_i2025, 2026, p_q2, '1726266', '27320', 'draft', rahbar, NULL,
            NULL, 0, NULL, NULL, NULL, now() - interval '2 hours', now() - interval '1 hour')
    RETURNING id INTO rep_draft;

    -- 1-hisobot, 1-bo'lim
    INSERT INTO report_sections (report_id, form_section_id, updated_by_user_id, ip_address, created_at, updated_at)
    VALUES (rep_acc, sec_k1, bux, '10.0.0.33', now() - interval '10 days', now() - interval '3 days') RETURNING id INTO rs;
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs, NULL, '101', 0, '{"g1": "101", "g2": 18450.7, "g3": 16210.3}') RETURNING id INTO row101;
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs, NULL, '102', 0, '{"g1": "102", "g2": 214}') RETURNING id INTO row102;
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs, NULL, '103', 0, '{"g1": "103", "g2": 2980.4, "g3": 2610}');
    -- 1-hisobot, 2-bo'lim: ikki mahsulot, kabelning ikki eksport mamlakati (ichki satrlar)
    INSERT INTO report_sections (report_id, form_section_id, updated_by_user_id, ip_address, created_at, updated_at)
    VALUES (rep_acc, sec_k2, bux, '10.0.0.33', now() - interval '10 days', now() - interval '3 days') RETURNING id INTO rs2;
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs2, NULL, '2732', 1, '{"g1": "2732", "g2": 1250.5}') RETURNING id INTO prow;
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs2, prow, '2732', 1, '{"g1": "643", "g2": 300}'),
           (rs2, prow, '2732', 2, '{"g1": "156", "g2": 120.25}');
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs2, NULL, '1320', 2, '{"g1": "1320", "g2": 86}') RETURNING id INTO prow2;

    -- 2-hisobot, 1-bo'lim
    INSERT INTO report_sections (report_id, form_section_id, updated_by_user_id, ip_address, created_at, updated_at)
    VALUES (rep_sub, sec_k1, bux, '10.0.0.34', now() - interval '1 day', now() - interval '5 hours') RETURNING id INTO rs;
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs, NULL, '101', 0, '{"g1": "101", "g2": 7420, "g3": 6900.8}'),
           (rs, NULL, '102', 0, '{"g1": "102", "g2": 58}');

    -- 3-hisobot (qoralama), 1-bo'lim: hali to'liq emas
    INSERT INTO report_sections (report_id, form_section_id, updated_by_user_id, ip_address, created_at, updated_at)
    VALUES (rep_draft, sec_i1, rahbar, '10.0.0.44', now() - interval '2 hours', now() - interval '1 hour') RETURNING id INTO rs;
    INSERT INTO report_rows (report_section_id, parent_id, row_code, row_index, values)
    VALUES (rs, NULL, '101', 0, '{"g1": "101", "g2": 5200}'),
           (rs, NULL, '102', 0, '{"g1": "102", "g2": 3100}');

    -- Inspektor izohlari (1-urinishda qaytarilgan paytdagi)
    INSERT INTO report_cell_comments (row_id, "column", comment, author_user_id, is_resolved, created_at, updated_at)
    VALUES (row101, 'g3', 'O''tgan yil ko''rsatkichi 2025 yilgi hisobot bilan mos emas (16 210,3 bo''lishi kerak)', insp1, true,
            now() - interval '5 days', now() - interval '3 days'),
           (row102, 'g2', 'Xodimlar soni mehnat hisobotidagidan farq qiladi, tekshiring', insp1, true,
            now() - interval '5 days', now() - interval '3 days'),
           (prow2, 'g2', 'Hajm o''lchov birligini (tonna) tekshiring', insp1, false, now() - interval '2 days', now() - interval '2 days');

    -- Hisobot tarixi
    INSERT INTO report_events (created_at, report_id, action, from_status, to_status, actor_user_id, actor_role, comment, payload, ip_address)
    VALUES
        (now() - interval '10 days', rep_acc, 'created', NULL, 'draft', bux, 'user', NULL, '{}', '10.0.0.33'),
        (now() - interval '6 days', rep_acc, 'submitted', 'draft', 'submitted', bux, 'user', NULL, '{"attempt": 1}', '10.0.0.33'),
        (now() - interval '5 days 20 hours', rep_acc, 'assigned', 'submitted', 'in_review', insp1, 'inspector', NULL, '{}', '10.0.0.11'),
        (now() - interval '5 days', rep_acc, 'rejected', 'in_review', 'rejected', insp1, 'inspector',
         '101 va 102-satrlarni tuzating', '{"comments": 2}', '10.0.0.11'),
        (now() - interval '3 days', rep_acc, 'submitted', 'rejected', 'submitted', bux, 'user', NULL, '{"attempt": 2}', '10.0.0.33'),
        (now() - interval '2 days 20 hours', rep_acc, 'assigned', 'submitted', 'in_review', insp1, 'inspector', NULL, '{}', '10.0.0.11'),
        (now() - interval '2 days', rep_acc, 'accepted', 'in_review', 'accepted', insp1, 'inspector',
         'Ma''lumotlar to''g''ri, qabul qilindi', '{}', '10.0.0.11'),
        (now() - interval '1 day', rep_sub, 'created', NULL, 'draft', bux, 'user', NULL, '{}', '10.0.0.34'),
        (now() - interval '5 hours', rep_sub, 'submitted', 'draft', 'submitted', bux, 'user', NULL, '{"attempt": 1}', '10.0.0.34'),
        (now() - interval '2 hours', rep_draft, 'created', NULL, 'draft', rahbar, 'user', NULL, '{}', '10.0.0.44'),
        (now() - interval '1 hour', rep_draft, 'updated', 'draft', 'draft', rahbar, 'user', NULL, '{"section": "form_4invest_1"}', '10.0.0.44');

    -- Yuborilgan nusxalar
    INSERT INTO report_submissions (created_at, report_id, attempt, submitted_by_user_id, ip_address, snapshot)
    VALUES
        (now() - interval '6 days', rep_acc, 1, bux, '10.0.0.33',
         '{"form_1korxona_1": [{"code": "101", "index": 0, "values": {"g1": "101", "g2": 18450.7, "g3": 15980}},
                               {"code": "102", "index": 0, "values": {"g1": "102", "g2": 231}}],
           "form_1korxona_2": [{"code": "2732", "index": 1, "values": {"g1": "2732", "g2": 1250.5}, "children": []}]}'),
        (now() - interval '3 days', rep_acc, 2, bux, '10.0.0.33',
         '{"form_1korxona_1": [{"code": "101", "index": 0, "values": {"g1": "101", "g2": 18450.7, "g3": 16210.3}},
                               {"code": "102", "index": 0, "values": {"g1": "102", "g2": 214}},
                               {"code": "103", "index": 0, "values": {"g1": "103", "g2": 2980.4, "g3": 2610}}],
           "form_1korxona_2": [{"code": "2732", "index": 1, "values": {"g1": "2732", "g2": 1250.5},
                                "children": [{"index": 1, "values": {"g1": "643", "g2": 300}},
                                             {"index": 2, "values": {"g1": "156", "g2": 120.25}}]},
                               {"code": "1320", "index": 2, "values": {"g1": "1320", "g2": 86}}]}'),
        (now() - interval '5 hours', rep_sub, 1, bux, '10.0.0.34',
         '{"form_1korxona_1": [{"code": "101", "index": 0, "values": {"g1": "101", "g2": 7420, "g3": 6900.8}},
                               {"code": "102", "index": 0, "values": {"g1": "102", "g2": 58}}]}');

    -- Analitika faktlari: faqat qabul qilingan hisobotning sonli kataklari
    INSERT INTO report_facts (year, period_id, report_id, organization_id, form_id, form_section_id,
                              row_code, row_index, sub_index, column_no, value)
    VALUES
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k1, '101', 0, 0, 2, 18450.7),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k1, '101', 0, 0, 3, 16210.3),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k1, '102', 0, 0, 2, 214),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k1, '103', 0, 0, 2, 2980.4),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k1, '103', 0, 0, 3, 2610),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k2, '2732', 1, 0, 2, 1250.5),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k2, '2732', 1, 1, 2, 300),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k2, '2732', 1, 2, 2, 120.25),
        (2026, p_year, rep_acc, o_zavod, f_korxona, sec_k2, '1320', 2, 0, 2, 86);

    -- Bildirishnomalar: hisobotga oid xabar report_id (eski root) orqali, forma / yil hisobotdan olinadi
    INSERT INTO notifications (organization_id, report_id, kind, level, title, message,
                               sender_user_id, is_read, read_at, created_at, updated_at)
    VALUES
        (o_zavod, rep_acc, 'report_status', 'danger', 'Hisobot qaytarildi',
         '1-korxona (2026) hisobotingiz qaytarildi: 101 va 102-satrlarni tuzating', insp1, true,
         now() - interval '4 days', now() - interval '5 days', now() - interval '4 days'),
        (o_zavod, rep_acc, 'report_status', 'success', 'Hisobot qabul qilindi',
         '1-korxona (2026) hisobotingiz qabul qilindi', insp1, false, NULL, now() - interval '2 days', now() - interval '2 days'),
        (o_savdo, NULL, 'warning', 'warning', '1-savdo topshirilmagan',
         'II chorak uchun 1-savdo hisoboti hali topshirilmagan, muddat: 15-iyul', NULL, false, NULL, now() - interval '1 day', now() - interval '1 day'),
        (o_qurilish, NULL, 'announcement', 'info', 'Yangi forma tahriri',
         '2026 yildan 1-korxona formasining yangi tahriri amalda', NULL, false, NULL, now() - interval '20 days', now() - interval '20 days');

    -- OKED o'zgarishlari va registrga yuborish
    INSERT INTO oked_changes (organization_id, report_id, year, old_oked, new_oked, employees, belongs, ptp, is_latest,
                              report_status, sync_status, sync_attempts, synced_at, response_code, response_message,
                              registry_note_id, created_at, updated_at)
    VALUES (o_zavod, rep_acc, 2026, '27330', '27320', 214, true, 1, false, 'submitted', 'skipped', 0, NULL, NULL, NULL,
            NULL, now() - interval '6 days', now() - interval '3 days')
    RETURNING id INTO oc1;
    INSERT INTO oked_changes (organization_id, report_id, year, old_oked, new_oked, employees, belongs, ptp, is_latest,
                              report_status, sync_status, sync_attempts, synced_at, response_code, response_message,
                              registry_note_id, created_at, updated_at)
    VALUES (o_zavod, rep_acc, 2026, '27330', '27320', 214, true, 1, true, 'accepted', 'sent', 2, now() - interval '1 day', 200,
            'OK', 550012, now() - interval '3 days', now() - interval '1 day')
    RETURNING id INTO oc2;
    INSERT INTO oked_changes (organization_id, report_id, year, old_oked, new_oked, employees, belongs, ptp, is_latest,
                              report_status, sync_status, sync_attempts, synced_at, response_code, response_message,
                              registry_note_id, created_at, updated_at)
    VALUES (o_qurilish, rep_sub, 2026, '41200', '43999', 58, false, 2, true, 'submitted', 'pending', 0, NULL, NULL, NULL,
            NULL, now() - interval '5 hours', now() - interval '5 hours');

    INSERT INTO registry_sync_logs (created_at, oked_change_id, request_body, response_code, response_body, duration_ms)
    VALUES
        (now() - interval '1 day 2 hours', oc2, '{"tin": "309999001", "okpo": "99990001", "oked": "27320", "employees": 214}',
         503, 'Service Unavailable', 30012),
        (now() - interval '1 day', oc2, '{"tin": "309999001", "okpo": "99990001", "oked": "27320", "employees": 214}',
         200, '{"status": "ok", "note_id": 550012}', 842),
        (now() - interval '6 days', oc1, '{"tin": "309999001", "okpo": "99990001", "oked": "27320", "employees": 214}',
         409, '{"status": "superseded"}', 515);

    RAISE NOTICE 'sphere_sanoat=%', s_sanoat;
END $$;

COMMIT;

SELECT 'sphere_sanoat=' || id FROM spheres WHERE slug = 'sanoat';
