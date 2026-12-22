"""estat bazasidan o'qish (faqat read-only). Barcha so'rovlar mavjud indekslarga tayanadi:
app_organization(inn, okpo), app_reportroot(organization_id), data_report(root_id),
data_report_cells(data_report), data_report_cells(parent_id).
"""
import threading
import time
from contextlib import contextmanager

from psycopg2 import sql
from psycopg2.pool import ThreadedConnectionPool

_G_COLS = sql.SQL(', ').join(sql.Identifier('g{}'.format(i)) for i in range(1, 46))


class Repository:
    def __init__(self, dsn, statement_timeout_ms=4000, pool_max=20, cache_ttl=600):
        options = '-c statement_timeout={} -c default_transaction_read_only=on'.format(int(statement_timeout_ms))
        self.pool = ThreadedConnectionPool(1, pool_max, dsn, options=options, application_name='report_check_api')
        self.cache_ttl = cache_ttl
        self._cache = {}
        self._lock = threading.Lock()

    def close(self):
        self.pool.closeall()

    @contextmanager
    def cursor(self):
        conn = self.pool.getconn()
        try:
            conn.autocommit = True
            with conn.cursor() as cur:
                yield cur
        except Exception:
            self.pool.putconn(conn, close=True)
            raise
        else:
            self.pool.putconn(conn)

    def ping(self):
        with self.cursor() as cur:
            cur.execute('SELECT 1')
            return cur.fetchone()[0] == 1

    def _cached(self, key, loader):
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(key)
            if hit and hit[0] > now:
                return hit[1]
        value = loader()
        with self._lock:
            self._cache[key] = (now + self.cache_ttl, value)
        return value

    # --- ma'lumotnomalar (keshlanadi) ---

    def form_type_id(self, form_id, year):
        def load():
            with self.cursor() as cur:
                cur.execute('SELECT id FROM app_formtype WHERE form_id = %s AND year = %s', (form_id, year))
                row = cur.fetchone()
                return row[0] if row else None
        return self._cached(('ft', form_id, year), load)

    def report_types(self, form_type_id):
        """[(id, json_form_id, order, chapter, title), …]"""
        def load():
            with self.cursor() as cur:
                cur.execute('SELECT id, json_form_id, "order", chapter, title FROM app_reporttype '
                            'WHERE form_type_id = %s', (form_type_id,))
                return cur.fetchall()
        return self._cached(('rt', form_type_id), load)

    # --- hisobot ma'lumotlari (keshlanmaydi) ---

    def latest_root_id(self, inn_variants, form_type_id, year, period_id, statuses):
        with self.cursor() as cur:
            cur.execute(
                '''SELECT rr.id
                     FROM app_reportroot rr
                    WHERE rr.organization_id IN (SELECT id FROM app_organization WHERE inn = ANY(%s))
                      AND rr.form_type_id = %s AND rr.year = %s AND rr.period = %s AND rr.status = ANY(%s)
                    ORDER BY rr.checked_at DESC NULLS LAST, rr.last_updated DESC NULLS LAST, rr.id DESC
                    LIMIT 1''',
                (list(inn_variants), form_type_id, year, period_id, list(statuses)))
            row = cur.fetchone()
            return row[0] if row else None

    def report_id(self, root_id, report_type_id):
        with self.cursor() as cur:
            cur.execute('SELECT id FROM data_report WHERE root_id = %s AND report_type = %s ORDER BY id DESC LIMIT 1',
                        (root_id, report_type_id))
            row = cur.fetchone()
            return row[0] if row else None

    def _one(self, cur):
        row = cur.fetchone()
        if not row:
            return None
        return dict(zip([d[0] for d in cur.description], row))

    def find_row(self, report_id, row_codes):
        """Asosiy satr (code_1): {'id', 'row', 'g1'…'g45'} yoki None. row_codes — variantlar, birinchisi aniq moslik."""
        with self.cursor() as cur:
            cur.execute(
                sql.SQL('''SELECT id, "row", {cols} FROM data_report_cells
                            WHERE data_report = %s AND "row" = ANY(%s)
                            ORDER BY ("row" = %s) DESC, parent_id NULLS FIRST, row_index
                            LIMIT 1''').format(cols=_G_COLS),
                (report_id, list(row_codes), row_codes[0]))
            return self._one(cur)

    def find_child(self, parent_ids, key_column, codes):
        """parent_ids ostidagi pastki satr: key_column = codes dan biri (birinchisi aniq moslik)."""
        with self.cursor() as cur:
            cur.execute(
                sql.SQL('''SELECT id, "row", {cols} FROM data_report_cells
                            WHERE parent_id = ANY(%s) AND {key} = ANY(%s)
                            ORDER BY ({key} = %s) DESC, row_index, id
                            LIMIT 1''').format(cols=_G_COLS, key=sql.Identifier(key_column)),
                (list(parent_ids), list(codes), codes[0]))
            return self._one(cur)

    def sub_row_ids(self, report_id, row_codes):
        """code_1 ning "101.1", "101.2" … kabi "ulardan" satrlari (pastki satrlar odatda shularga ilinadi)."""
        patterns = [code.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '.%' for code in row_codes]
        with self.cursor() as cur:
            cur.execute('''SELECT id FROM data_report_cells
                            WHERE data_report = %s AND parent_id IS NULL AND "row" LIKE ANY(%s)
                            ORDER BY row_index''', (report_id, patterns))
            return [r[0] for r in cur.fetchall()]
