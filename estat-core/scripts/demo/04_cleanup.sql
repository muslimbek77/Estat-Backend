-- Namuna ma'lumotni o'chirish. Har bir bazada o'z qismi (psql -v db=core|inspector|auth).
\if :{?db}
\else
\echo 'psql -v db=core|inspector|auth bering'
\quit
\endif

BEGIN;

SELECT :'db' = 'core' AS is_core \gset
\if :is_core
DELETE FROM report_facts WHERE organization_id IN (SELECT id FROM organizations WHERE is_test AND name LIKE 'Namuna%');
-- reports -> sections -> rows -> comments, events, submissions, oked_changes -> logs, notifications: CASCADE
DELETE FROM notifications WHERE organization_id IN (SELECT id FROM organizations WHERE is_test AND name LIKE 'Namuna%');
DELETE FROM oked_changes WHERE organization_id IN (SELECT id FROM organizations WHERE is_test AND name LIKE 'Namuna%');
DELETE FROM reports WHERE organization_id IN (SELECT id FROM organizations WHERE is_test AND name LIKE 'Namuna%');
CREATE TEMP TABLE demo_orgs ON COMMIT DROP AS SELECT id FROM organizations WHERE is_test AND name LIKE 'Namuna%';
DELETE FROM organizations WHERE id IN (SELECT id FROM demo_orgs);
-- xodimlar CASCADE bilan o'chganda trigger ularni ham logga yozadi - log ham tozalanadi
DELETE FROM organization_member_logs WHERE organization_id IN (SELECT id FROM demo_orgs);
DELETE FROM forms WHERE code IN ('1-korxona', '4-invest', '1-savdo');
DELETE FROM codes WHERE group_id IN (SELECT id FROM code_groups WHERE slug IN ('products', 'country', 'OKED'));
DELETE FROM code_groups WHERE slug IN ('products', 'country', 'OKED');
DELETE FROM periods WHERE (period_type, number) IN (('annual', 1), ('quarter', 1), ('quarter', 2));
DELETE FROM spheres WHERE slug IN ('sanoat', 'investitsiya', 'savdo');
DELETE FROM regions WHERE code IN ('1726266', '1703', '1726');
DELETE FROM regions WHERE code = '1700';
\endif

SELECT :'db' = 'inspector' AS is_inspector \gset
\if :is_inspector
DELETE FROM inspectors WHERE department_id IN (SELECT id FROM departments WHERE name_uz LIKE 'Namuna:%');
DELETE FROM departments WHERE name_uz LIKE 'Namuna:%' AND parent_id IS NOT NULL;
DELETE FROM departments WHERE name_uz LIKE 'Namuna:%';
\endif

SELECT :'db' = 'auth' AS is_auth \gset
\if :is_auth
DELETE FROM login_attempts WHERE login LIKE 'demo\_%' OR login LIKE 'DEMO-%'
    OR user_id IN (SELECT id FROM users WHERE username LIKE 'demo\_%');
DELETE FROM users WHERE username LIKE 'demo\_%';
\endif

COMMIT;
