"""Ishlab turgan estat-auth (to'g'ridan-to'g'ri port). Servis o'chiq bo'lsa testlar o'tkazib yuboriladi."""

import os

import httpx
import pytest

URL = os.getenv('SMOKE_URL', 'http://127.0.0.1:8061')


@pytest.fixture(scope='module')
def client():
    with httpx.Client(base_url=URL, timeout=10, headers={'Host': 'localhost'}) as c:
        try:
            c.get('/api/v1/common/health/')
        except httpx.TransportError:
            pytest.skip(f'estat-auth ishlamayapti: {URL}')
        yield c


def test_health(client):
    response = client.get('/api/v1/common/health/')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok', 'db': True, 'redis': True}


def test_me_requires_token(client):
    assert client.get('/api/v1/users/me/').status_code == 401


def test_login_validates_body(client):
    assert client.post('/api/v1/auth/login/', json={}).status_code == 422


def test_refresh_rejects_garbage(client):
    assert client.post('/api/v1/auth/refresh/', json={'refresh': 'garbage'}).status_code == 401


def test_no_store_header(client):
    assert client.get('/api/v1/common/health/').headers.get('cache-control') == 'no-store'
