-- estat bazasida servis uchun faqat o'qish huquqli foydalanuvchi (DBA bajaradi).
-- Parolni o'zgartiring va .env DATABASE_URL ga yozing.
CREATE ROLE report_check_ro LOGIN PASSWORD 'CHANGE_ME' NOINHERIT;
ALTER ROLE report_check_ro SET default_transaction_read_only = on;
ALTER ROLE report_check_ro SET statement_timeout = '4s';
GRANT CONNECT ON DATABASE hisobot TO report_check_ro;
GRANT USAGE ON SCHEMA public TO report_check_ro;
GRANT SELECT (id, inn) ON app_organization TO report_check_ro;
GRANT SELECT (id, form_id, year) ON app_formtype TO report_check_ro;
GRANT SELECT (id, json_form_id, "order", form_type_id) ON app_reporttype TO report_check_ro;
GRANT SELECT (id, organization_id, form_type_id, year, period, status, checked_at, last_updated) ON app_reportroot TO report_check_ro;
GRANT SELECT (id, root_id, report_type) ON data_report TO report_check_ro;
GRANT SELECT ON data_report_cells TO report_check_ro;
