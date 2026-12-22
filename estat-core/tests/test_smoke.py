"""
Ishlab turgan estat-core (to'g'ridan-to'g'ri port). Servis o'chiq bo'lsa testlar o'tkazib yuboriladi.
Token bilan to'liq oqim estat-gateway/tests/test_e2e.py da.

    pip install pytest httpx && pytest tests
"""

import os

import httpx
import pytest

URL = os.getenv('SMOKE_URL', 'http://127.0.0.1:8051')


@pytest.fixture(scope='module')
def client():
    with httpx.Client(base_url=URL, timeout=10, headers={'Host': 'localhost'}) as c:
        try:
            c.get('/api/v1/common/health/')
        except httpx.TransportError:
            pytest.skip(f'estat-core ishlamayapti: {URL}')
        yield c


def test_health_checks_db(client):
    response = client.get('/api/v1/common/health/')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok', 'db': True}


@pytest.mark.parametrize('path', [
    '/api/v1/references/regions/',
    '/api/v1/references/spheres/',
    '/api/v1/references/periods/',
    '/api/v1/organizations/my/',
    '/api/v1/organizations/1/members/',
    '/api/v1/organizations/1/forms/',
    '/api/v1/forms/1/versions/',
    '/api/v1/forms/1/versions/1/',
    '/api/v1/reports/1/',
    '/api/v1/reports/1/sections/form_1_1/',
    '/api/v1/reports/1/events/',
    '/api/v1/references/codes/?group=x',
])
def test_requires_token(client, path):
    assert client.get(path).status_code == 401


def test_invalid_token(client):
    response = client.get('/api/v1/references/spheres/', headers={'Authorization': 'Bearer abc.def.ghi'})
    assert response.status_code == 401
