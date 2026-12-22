-- estat-inspector-service: boshqarmalar, inspektorlar, ish doirasi.
-- psql o'zgaruvchilari: insp1, insp2 (estat-auth users.id), sphere_sanoat (estat-core spheres.id).
-- estat-core skriptidan KEYIN ishga tushiriladi.
BEGIN;

INSERT INTO departments (parent_id, name_uz, name_ru, region_code, is_central, organization_id, is_active,
                         created_at, updated_at)
VALUES (NULL, 'Namuna: Statistika agentligi markaziy apparati',
        'Образец: Центральный аппарат агентства статистики', NULL, true, NULL, true, now(), now());

INSERT INTO departments (parent_id, name_uz, name_ru, region_code, is_central, organization_id, is_active,
                         created_at, updated_at)
SELECT c.id, v.name_uz, v.name_ru, v.code, false, NULL, true, now(), now()
FROM (VALUES
    ('Namuna: Toshkent shahar statistika boshqarmasi', 'Образец: Управление статистики г. Ташкента', '1726'),
    ('Namuna: Andijon viloyati statistika boshqarmasi', 'Образец: Управление статистики Андижанской области', '1703')
) AS v(name_uz, name_ru, code)
CROSS JOIN (SELECT id FROM departments WHERE name_uz LIKE 'Namuna: Statistika agentligi%') c;

INSERT INTO inspectors (user_id, department_id, position, is_active, created_at, updated_at)
SELECT v.user_id, d.id, v.position, true, now(), now()
FROM (VALUES
    (:insp1::bigint, '1726', 'senior'),
    (:insp2::bigint, '1703', 'inspector')
) AS v(user_id, code, position)
JOIN departments d ON d.region_code = v.code AND d.name_uz LIKE 'Namuna:%';

-- 1-inspektor: sanoat sohasi (butun boshqarma hududi) + 4-invest faqat Yunusobodda
-- 2-inspektor: faqat 1-korxona formasi
INSERT INTO inspector_scopes (inspector_id, sphere_id, form_code, region_code, created_at, updated_at)
SELECT i.id, v.sphere_id, v.form_code, v.region_code, now(), now()
FROM (VALUES
    (:insp1::bigint, :sphere_sanoat::bigint, NULL, NULL),
    (:insp1::bigint, NULL, '4-invest', '1726266'),
    (:insp2::bigint, NULL, '1-korxona', NULL)
) AS v(user_id, sphere_id, form_code, region_code)
JOIN inspectors i ON i.user_id = v.user_id;

COMMIT;
