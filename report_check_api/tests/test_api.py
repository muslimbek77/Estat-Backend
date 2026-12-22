import base64
import os
from decimal import Decimal

import psycopg2
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault('API_TOKENS', 'egov:test-token-0123456789')
os.environ.setdefault('ALLOWED_IPS', '*')

from app import crypto  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.mapping import Mapping  # noqa: E402
from app.security import MemoryLimiter, client_ip  # noqa: E402
from app.service import CheckService  # noqa: E402
from app.validation import BadRequest, parse_request, to_decimal  # noqa: E402

KEY = base64.b64encode(b'k' * 32).decode()
TOKEN = 'test-token-0123456789'
AUTH = {'Authorization': 'Bearer ' + TOKEN}

MAPPING = Mapping({
    'periods': {'41': 17, '21': 13},
    'columns': {'offset': 1, 'letters': {'B': 'g1'}},
    'forms': {
        '1-TM': {'estat_form_id': '820', 'sections': {'01': 'form_820_2'},
                 'levels': {'form_820_3': ['g2', 'g3']}},
    },
})


class FakeRepo:
    """form 820/2026: root 10 (inn 301234567).

    Varaqlar: form_820_1 Titul ("00"), form_820_2 ("01"), form_820_3 ("02"), form_820_4 ("03").
    form_820_4 — 215-forma kabi: g1 = nomi, g2 = satr kodi (B), g3 = 1-ustun; "101.1" ostida faoliyat turlari.
    """

    def __init__(self):
        self.enc_inn = crypto.encrypt(crypto.load_key(KEY), '301234567')
        self.cells = {
            # report_id: [(id, row, parent_id, {g: value})]
            100: [(1, '101', None, {'g2': '1'}), (2, '117', None, {'g2': ''})],
            101: [(3, '201', None, {'g2': '49', 'g3': '12,5', 'g4': 'abc'}),
                  (4, '201.1_1', 3, {'g2': '26', 'g3': '13'}),
                  (5, '201.1_1_1', 4, {'g3': '0101', 'g4': '7'})],
            102: [(10, '101', None, {'g1': '', 'g2': '101', 'g3': '5', 'g4': '4'}),
                  (11, '101.1', None, {'g1': '', 'g2': '101.1', 'g3': '×'}),
                  (12, '101.1_1', 11, {'g1': 'Sog‘liqni saqlash', 'g2': '86', 'g3': '7', 'g4': '3'}),
                  (13, '101.1_2', 11, {'g1': 'Ta’lim', 'g2': '85', 'g3': '2'})],
        }
        self.calls = []

    def form_type_id(self, form_id, year):
        return 5 if (form_id, year) == ('820', 2026) else None

    def report_types(self, form_type_id):
        return [(52, 'form_820_4', 4, '3-BOB.', ''), (49, 'form_820_1', 1, 'Titul', 'Titul'),
                (50, 'form_820_2', 2, '1-BOB.', ''), (51, 'form_820_3', 3, '2-BOB.', '')]

    def latest_root_id(self, inn_variants, form_type_id, year, period_id, statuses):
        self.calls.append(('root', tuple(inn_variants), statuses))
        if self.enc_inn in inn_variants and period_id == 17 and 2 in statuses:
            return 10
        return None

    def report_id(self, root_id, report_type_id):
        return {50: 100, 51: 101, 52: 102}.get(report_type_id)

    def _all(self):
        return [c for cells in self.cells.values() for c in cells]

    @staticmethod
    def _row(c):
        return dict(c[3], id=c[0], row=c[1]) if c else None

    def find_row(self, report_id, row_codes):
        cells = self.cells.get(report_id, [])
        return self._row(next((c for code in row_codes for c in cells if c[1] == code), None))

    def find_child(self, parent_ids, key_column, codes):
        return self._row(next((c for code in codes for c in self._all()
                               if c[2] in parent_ids and c[3].get(key_column) == code), None))

    def sub_row_ids(self, report_id, row_codes):
        return [c[0] for c in self.cells.get(report_id, [])
                if c[2] is None and any(c[1].startswith(code + '.') for code in row_codes)]


def make_settings(**overrides):
    s = Settings()
    s.tokens = {TOKEN: 'egov'}
    s.allowed_ips = None
    s.trusted_proxies = []
    s.maintenance = False
    s.rate_limit_per_minute = 1000
    s.indicator_limit_per_day = 1000
    for k, v in overrides.items():
        setattr(s, k, v)
    return s


class MemoryAudit:
    def __init__(self):
        self.records = []

    def write(self, *args):
        self.records.append(args)

    def close(self):
        pass


@pytest.fixture
def audit():
    return MemoryAudit()


def client_for(audit=None, repo=None, **overrides):
    service = CheckService(repo or FakeRepo(), MAPPING, KEY, [2])
    app = create_app(make_settings(**overrides), service=service, audit=audit or MemoryAudit(),
                     limiter=MemoryLimiter())
    return TestClient(app)


def body(**kw):
    base = {'inn': '301234567', 'form_id': '1-TM', 'yil': 2026, 'period': '41', 'section': '01',
            'code_1': '101', 'code_2': '', 'code_3': None, 'column': '01', 'value': 1, 'condition': 'teng'}
    base.update(kw)
    return base


def post(c, payload, headers=AUTH):
    return c.post('/api/v1/report/check', json=payload, headers=headers)


# --- solishtirish ---

@pytest.mark.parametrize('condition,value,expected', [
    ('teng', 1, True), ('teng', '1.00', True), ('teng emas', 1, False),
    ('katta', 0.99, True), ('katta', 1, False), ('katta yoki teng', 1, True),
    ('kichik', 1.01, True), ('kichik yoki teng', 0.5, False),
    ('KATTA  NOL', None, True), ('Katta Yoki Teng', 2, False),
])
def test_conditions(condition, value, expected):
    r = post(client_for(), body(condition=condition, value=value))
    assert r.status_code == 200
    assert r.json() == {'not_found': False, 'result': expected, 'code': 200, 'message': 'OK'}


def test_empty_cell_is_zero():
    r = post(client_for(), body(code_1='117', value=0, condition='teng'))
    assert r.json()['result'] is True and r.json()['not_found'] is False


def test_decimal_comma_and_rounding():
    c = client_for()
    assert post(c, body(section='form_820_3', code_1='201', column='02', value=12.5)).json()['result'] is True
    assert post(c, body(section='form_820_3', code_1='201', column='02', value=12.499, condition='katta')).json()['result'] is False


def test_section_by_order_and_leading_zeros():
    # Titul = "00", shuning uchun "02" = form_820_3 (820 dagi kelishuv bilan bir xil)
    r = post(client_for(), body(section='02', code_1='0201', column='01', value=49))
    assert r.json()['result'] is True
    r = post(client_for(), body(section='2', code_1='0201', column='01', value=49))
    assert r.json()['result'] is True


def test_code_column_detected():
    # form_820_4: satr kodi g2 da, demak 1-ustun = g3, 2-ustun = g4, "B" = g2
    c = client_for()
    assert post(c, body(section='03', code_1='101', column='01', value=5)).json()['result'] is True
    assert post(c, body(section='03', code_1='101', column='02', value=4)).json()['result'] is True
    assert post(c, body(section='03', code_1='101', column='B', value=101)).json()['result'] is True


def test_hierarchy_by_code_column_without_mapping():
    c = client_for()
    # code_1 = "101.1" (ulardan satri), code_2 = faoliyat kodi
    r = post(c, body(section='03', code_1='101.1', code_2='86', column='01', value=7))
    assert r.json() == {'not_found': False, 'result': True, 'code': 200, 'message': 'OK'}
    assert post(c, body(section='03', code_1='101.1', code_2='86', column='02', value=3)).json()['result'] is True
    # code_1 = "101" bo'lsa ham "101.1" ostidan topiladi; boshida 0 bo'lsa ham
    assert post(c, body(section='03', code_1='101', code_2='085', column='01', value=2)).json()['result'] is True
    assert post(c, body(section='03', code_1='101', code_2='99', column='01', value=2)).json()['not_found'] is True


def test_hierarchy_levels():
    c = client_for()
    r = post(c, body(section='form_820_3', code_1='201', code_2='26', column='02', value=13))
    assert r.json() == {'not_found': False, 'result': True, 'code': 200, 'message': 'OK'}
    r = post(c, body(section='form_820_3', code_1='201', code_2='26', code_3='0101', column='03', value=7))
    assert r.json()['result'] is True
    r = post(c, body(section='form_820_3', code_1='201', code_2='99', column='02', value=13))
    assert r.json()['not_found'] is True


def test_code_2_without_children():
    r = post(client_for(), body(code_2='5'))
    assert r.json() == {'not_found': True, 'result': False, 'code': 404, 'message': 'Korsatkich topilmadi'}


def test_non_numeric_cell():
    r = post(client_for(), body(section='form_820_3', code_1='201', column='03', value=1))
    assert r.status_code == 200 and r.json()['not_found'] is False and r.json()['result'] is False


@pytest.mark.parametrize('override', [
    {'inn': '301234568'}, {'yil': 2025}, {'period': '21'}, {'section': '09'},
    {'code_1': '999'}, {'column': '45'}, {'column': 'Z'}, {'form_id': '999'},
])
def test_not_found(override):
    r = post(client_for(), body(**override))
    assert r.status_code == 200
    assert r.json() == {'not_found': True, 'result': False, 'code': 404, 'message': 'Korsatkich topilmadi'}


def test_raw_value_never_returned():
    r = post(client_for(), body(section='form_820_3', code_1='201', column='01', value=1, condition='katta nol'))
    assert '49' not in r.text


def test_inn_searched_encrypted():
    repo = FakeRepo()
    post(client_for(repo=repo), body())
    assert repo.calls[0][1][0] == repo.enc_inn


# --- 400 ---

@pytest.mark.parametrize('override,message', [
    ({'condition': 'katta yoki'}, 'condition maydoni notogri qiymatga ega'),
    ({'condition': None}, 'condition maydoni majburiy'),
    ({'inn': '12345'}, "inn maydoni 9 xonali raqam bo'lishi kerak"),
    ({'inn': None}, 'inn maydoni majburiy'),
    ({'yil': 'abc'}, 'yil maydoni notogri qiymatga ega'),
    ({'period': '99'}, 'period maydoni notogri qiymatga ega'),
    ({'period': '13'}, 'period maydoni notogri qiymatga ega'),
    ({'period': '1'}, 'period maydoni notogri qiymatga ega'),
    ({'code_1': ''}, 'code_1 maydoni majburiy'),
    ({'code_3': '5'}, "code_3 to'ldirilgan, lekin code_2 bo'sh"),
    ({'value': None}, 'value maydoni majburiy'),
    ({'value': 'abc'}, 'value maydoni notogri qiymatga ega'),
    ({'column': 'x' * 11}, 'column maydoni notogri qiymatga ega'),
    ({'section': "01' OR 1=1"}, 'section maydoni notogri qiymatga ega'),
])
def test_bad_request(override, message):
    r = post(client_for(), body(**override))
    assert r.status_code == 400
    assert r.json() == {'not_found': False, 'result': False, 'code': 400, 'message': message}


def test_bad_json():
    r = client_for().post('/api/v1/report/check', content=b'{bad', headers=AUTH)
    assert r.status_code == 400 and r.json()['code'] == 400


def test_value_ignored_for_katta_nol():
    r = post(client_for(), body(condition='katta nol', value='abc'))
    assert r.status_code == 200 and r.json()['result'] is True


# --- xavfsizlik ---

def test_auth_required():
    c = client_for()
    assert post(c, body(), headers={}).status_code == 401
    assert post(c, body(), headers={'Authorization': 'Bearer wrong-token-000000'}).status_code == 401
    assert post(c, body(), headers={'X-API-Key': TOKEN}).status_code == 200
    basic = base64.b64encode(('egov:' + TOKEN).encode()).decode()
    assert post(c, body(), headers={'Authorization': 'Basic ' + basic}).status_code == 200
    bad_basic = base64.b64encode(('other:' + TOKEN).encode()).decode()
    assert post(c, body(), headers={'Authorization': 'Basic ' + bad_basic}).status_code == 401


def test_ip_whitelist():
    import ipaddress
    c = client_for(allowed_ips=[ipaddress.ip_network('10.190.0.0/16')])
    r = post(c, body())  # TestClient manzili: testclient
    assert r.status_code == 403 and r.json()['code'] == 403


def test_client_ip_behind_proxy():
    import ipaddress
    proxies = [ipaddress.ip_network('127.0.0.1/32')]
    assert str(client_ip('127.0.0.1', '1.2.3.4, 10.190.0.5', proxies)) == '10.190.0.5'
    assert str(client_ip('8.8.8.8', '10.190.0.5', proxies)) == '8.8.8.8'  # ishonchsiz manbadan XFF e'tiborsiz


def test_rate_limit_per_minute():
    c = client_for(rate_limit_per_minute=2)
    assert [post(c, body()).status_code for _ in range(3)] == [200, 200, 429]


def test_indicator_limit():
    c = client_for(indicator_limit_per_day=2)
    codes = [post(c, body(value=v, condition='katta')).status_code for v in (1, 2, 3)]
    assert codes == [200, 200, 429]
    assert post(c, body(code_1='117', value=0)).status_code == 200  # boshqa ko'rsatkich


def test_maintenance():
    assert post(client_for(maintenance=True), body()).status_code == 503


def test_db_down_is_503():
    class Broken(FakeRepo):
        def latest_root_id(self, *a):
            raise psycopg2.OperationalError('down')
    r = post(client_for(repo=Broken()), body())
    assert r.status_code == 503 and r.json()['code'] == 503


def test_unknown_url_and_method():
    c = client_for()
    assert c.post('/api/v1/nope', headers=AUTH).json() == {
        'not_found': False, 'result': False, 'code': 404, 'message': 'Resurs topilmadi'}
    assert c.get('/api/v1/report/check').status_code == 405


def test_audit_log_has_no_plain_inn(audit):
    c = client_for(audit=audit)
    post(c, body())
    client, ip, status, ms, request, response, reason = audit.records[-1]
    assert client == 'egov' and status == 200
    assert '301234567' not in str(request) and request['inn_enc']
    assert response == {'not_found': False, 'result': True, 'code': 200, 'message': 'OK'}


def test_to_decimal():
    assert to_decimal(None) == Decimal(0)
    assert to_decimal(' 1 234,567 ') == Decimal('1234.57')
    assert to_decimal('1e5') is None
    with pytest.raises(BadRequest):
        parse_request([])
