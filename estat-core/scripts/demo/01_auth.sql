-- estat-auth: namuna foydalanuvchilar (username `demo_` bilan boshlanadi, parol: Demo12345!)
-- Ishga tushirish: scripts/demo/README.md
BEGIN;

INSERT INTO users (username, password, full_name, pinfl, phone, email, language, role, schema_name,
                   is_active, must_change_password, created_at, updated_at)
VALUES
    ('demo_inspektor1', :'pass', 'Karimov Jasur Anvarovich', '30101900000011', '+998900000011',
     'demo.inspektor1@example.com', 'uz', 'inspector', 'public', true, false, now(), now()),
    ('demo_inspektor2', :'pass', 'Yusupova Dilnoza Rustamovna', '40202900000022', '+998900000022',
     'demo.inspektor2@example.com', 'uz', 'inspector', 'public', true, false, now(), now()),
    ('demo_buxgalter1', :'pass', 'Tursunov Bekzod Olimovich', '30303900000033', '+998900000033',
     'demo.buxgalter1@example.com', 'uz', 'user', 'public', true, false, now(), now()),
    ('demo_rahbar1', :'pass', 'Saidova Malika Botirovna', '40404900000044', '+998900000044',
     'demo.rahbar1@example.com', 'ru', 'user', 'public', true, false, now(), now());

-- ERI / OneID bog'lanishlari
INSERT INTO user_identities (user_id, provider, subject, organization_tin, expires_at, extra, last_used_at,
                             created_at, updated_at)
SELECT u.id, v.provider, v.subject, v.tin, v.expires_at::timestamptz, v.extra::jsonb, now() - interval '2 days',
       now(), now()
FROM (VALUES
    ('demo_buxgalter1', 'eri',   'DEMO-7A3F00C1', '309999001', '2027-06-30', '{"cn": "TURSUNOV BEKZOD", "o": "NAMUNA MEXANIKA ZAVODI"}'),
    ('demo_rahbar1',    'eri',   'DEMO-7A3F00C2', '309999001', '2026-12-31', '{"cn": "SAIDOVA MALIKA", "o": "NAMUNA MEXANIKA ZAVODI"}'),
    ('demo_rahbar1',    'oneid', 'demo-oneid-40404900000044', NULL, NULL, '{"user_type": "I"}')
) AS v(username, provider, subject, tin, expires_at, extra)
JOIN users u ON u.username = v.username;

-- TOTP: tasdiqlanmagan (confirmed_at NULL), shuning uchun kirishda kod so'ralmaydi.
-- Sir shifrlanmagan namuna matn: TOTP_ENCRYPTION_KEY berilmagan
INSERT INTO totp_devices (user_id, secret, is_active, confirmed_at, last_used_step, created_at, updated_at)
SELECT u.id, 'demo-secret-not-encrypted', v.is_active, NULL, NULL, now(), now()
FROM (VALUES ('demo_inspektor1', true), ('demo_inspektor2', false)) AS v(username, is_active)
JOIN users u ON u.username = v.username;

-- Kirish urinishlari jurnali
INSERT INTO login_attempts (created_at, user_id, login, provider, result, ip_address, user_agent)
SELECT now() - v.ago::interval, u.id, v.login, v.provider, v.result, v.ip::inet, 'Mozilla/5.0 (demo)'
FROM (VALUES
    ('demo_inspektor1', 'demo_inspektor1', 'password', 'success',             '10.0.0.11', '3 hours'),
    ('demo_inspektor1', 'demo_inspektor1', 'password', 'invalid_credentials', '10.0.0.11', '3 hours 1 minute'),
    ('demo_buxgalter1', 'DEMO-7A3F00C1',   'eri',      'success',             '10.0.0.33', '1 day'),
    (NULL,              'demo_nomalum',    'password', 'invalid_credentials', '10.0.0.99', '5 hours')
) AS v(username, login, provider, result, ip, ago)
LEFT JOIN users u ON u.username = v.username;

COMMIT;

SELECT username || '=' || id FROM users WHERE username LIKE 'demo\_%' ORDER BY username;
