"""So'rov/javob jurnali (TY 5: kamida 1 yil saqlanadi).

Har doim: LOG_DIR/requests.jsonl (kunlik aylanadi, LOG_RETENTION_DAYS kun saqlanadi).
LOG_DATABASE_URL berilsa: qo'shimcha ravishda report_check_log jadvaliga (sql/001_report_check_log.sql).
INN jurnalda ochiq yozilmaydi — estat dagi kabi shifrlangan ko'rinishda. Hisobotdagi asl qiymat hech qayerga yozilmaydi.
"""
import json
import logging
import logging.handlers
from datetime import datetime, timezone

CREATE_SQL = '''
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
'''

INSERT_SQL = '''INSERT INTO report_check_log (client, ip, http_status, duration_ms, request, response, reason)
                VALUES (%s, %s, %s, %s, %s, %s, %s)'''

errors = logging.getLogger('report_check.audit')


class AuditLog:
    def __init__(self, log_dir, retention_days, database_url=''):
        log_dir.mkdir(parents=True, exist_ok=True)
        self.file = logging.getLogger('report_check.requests')
        self.file.propagate = False
        self.file.setLevel(logging.INFO)
        if not self.file.handlers:
            handler = logging.handlers.TimedRotatingFileHandler(
                str(log_dir / 'requests.jsonl'), when='midnight', backupCount=retention_days, encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(message)s'))
            self.file.addHandler(handler)
        self.pool = None
        if database_url:
            from psycopg2.pool import ThreadedConnectionPool
            self.pool = ThreadedConnectionPool(1, 5, database_url, application_name='report_check_api_log')
            self._execute(CREATE_SQL)

    def _execute(self, query, params=None):
        conn = self.pool.getconn()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(query, params)
        finally:
            self.pool.putconn(conn)

    def write(self, client, ip, status, duration_ms, request, response, reason=''):
        record = {
            'ts': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
            'client': client, 'ip': ip, 'status': status, 'ms': duration_ms,
            'request': request, 'response': response, 'reason': reason,
        }
        self.file.info(json.dumps(record, ensure_ascii=False, default=str))
        if self.pool:
            try:
                self._execute(INSERT_SQL, (client, ip, status, duration_ms,
                                           json.dumps(request, ensure_ascii=False, default=str),
                                           json.dumps(response, ensure_ascii=False), reason[:255]))
            except Exception:
                errors.exception('report_check_log ga yozilmadi (fayl jurnalida bor)')

    def close(self):
        if self.pool:
            self.pool.closeall()
