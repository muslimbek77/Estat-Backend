"""
Ishlab turgan estat-inspector-service (to'g'ridan-to'g'ri port). Servis o'chiq bo'lsa testlar o'tkazib yuboriladi.
Token bilan to'liq oqim estat-gateway/tests/test_e2e.py da.

    pip install pytest httpx && pytest tests
"""

import os

import httpx
import pytest

URL = os.getenv('SMOKE_URL', 'http://127.0.0.1:8071')


@pytest.fixture(scope='module')
def client():
    with httpx.Client(base_url=URL, timeout=10, headers={'Host': 'localhost'}) as c:
        try:
            c.get('/api/v1/common/health/')
        except httpx.TransportError:
            pytest.skip(f'estat-inspector-service ishlamayapti: {URL}')
        yield c


def test_health(client):
    assert client.get('/api/v1/common/health/').status_code == 200


@pytest.mark.parametrize('path', ['/api/v1/inspectors/me/', '/api/v1/inspectors/', '/api/v1/inspectors/departments/'])
def test_requires_token(client, path):
    assert client.get(path).status_code == 401
