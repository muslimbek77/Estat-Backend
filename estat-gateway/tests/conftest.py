"""
Servislararo end-to-end smoke testlar: gateway orqali auth -> core / inspector.

Talab: barcha servislar ishlab turgan bo'lsin (`inv run-all`). Ishga tushirish:
    pip install pytest httpx
    pytest tests -v
Gateway manzili: SMOKE_GATEWAY (default http://127.0.0.1:${NGINX_PORT}). Vaqtinchalik foydalanuvchilar
estat-auth konteynerida `python cli.py smoke-user ...` bilan yaratiladi va test oxirida o'chiriladi.
"""

import os
import secrets
import subprocess
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
AUTH_CONTAINER = os.getenv('SMOKE_AUTH_CONTAINER', 'estat_auth_app')


def _nginx_port() -> str:
    env = ROOT / '.env'
    if env.exists():
        for line in env.read_text(encoding='utf-8').splitlines():
            if line.startswith('NGINX_PORT='):
                return line.split('=', 1)[1].strip() or '80'
    return '80'


GATEWAY = os.getenv('SMOKE_GATEWAY', f'http://127.0.0.1:{_nginx_port()}')


def _cli(*args: str) -> None:
    subprocess.run(['docker', 'exec', AUTH_CONTAINER, 'python', 'cli.py', 'smoke-user', *args],
                   check=True, capture_output=True, text=True, timeout=60)


@pytest.fixture(scope='session')
def client():
    with httpx.Client(base_url=GATEWAY, timeout=15, headers={'Host': 'localhost'}) as c:
        yield c


class SmokeUser:
    def __init__(self, role: str):
        self.username = f'smoke_{role}_{secrets.token_hex(4)}'
        # `-` bilan boshlanmasin: cli.py argparse uni opsiya deb o'qiydi
        self.password = 'P' + secrets.token_urlsafe(16)
        self.role = role

    def login(self, client: httpx.Client) -> dict:
        response = client.post('/auth/api/v1/auth/login/',
                               json={'username': self.username, 'password': self.password})
        assert response.status_code == 200, response.text
        return response.json()


def _make_user(role: str):
    user = SmokeUser(role)
    _cli('create', user.username, user.password, role)
    try:
        yield user
    finally:
        _cli('delete', user.username)


@pytest.fixture(scope='session')
def user():
    yield from _make_user('user')


@pytest.fixture(scope='session')
def admin():
    yield from _make_user('admin')


def bearer(token: str) -> dict:
    return {'Authorization': f'Bearer {token}'}
