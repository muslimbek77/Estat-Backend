-- Jurnal jadvali (LOG_DATABASE_URL bazasida). Servis o'zi ham yaratadi.
CREATE TABLE IF NOT EXISTS report_check_log (
    id          bigserial PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    client      varchar(64),
    ip          varchar(64),
    http_status smallint NOT NULL,
    duration_ms integer,
    request     jsonb,
    response    jsonb,
    reason      varchar(255)
);
CREATE INDEX IF NOT EXISTS report_check_log_created_at_idx ON report_check_log (created_at);

-- 1 yildan eskisini tozalash (cron, oyiga bir marta):
-- DELETE FROM report_check_log WHERE created_at < now() - interval '400 days';
