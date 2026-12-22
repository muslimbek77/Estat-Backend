from datetime import timedelta
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from estat_common.jwt import AccessPayload, TokenSigner, TokenVerifier, generate_keypair
from estat_common.middlewares import ForwardedPrefixMiddleware, SecurityHeadersMiddleware
from estat_common.security import HasRole, IsAuthenticated, Permissions, configure_verifier


@pytest.fixture(scope='module')
def signer():
    private, public = generate_keypair()
    configure_verifier(TokenVerifier([public.encode()]))
    return TokenSigner(private.encode(), timedelta(minutes=5))


@pytest.fixture(scope='module')
def client(signer):
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware, hsts=False, no_store=True)
    app.add_middleware(ForwardedPrefixMiddleware)

    @app.get('/me')
    async def me(payload: Annotated[AccessPayload, Depends(Permissions(IsAuthenticated))]):
        return {'user_id': payload.user_id}

    @app.get('/admin')
    async def admin(payload: Annotated[AccessPayload, Depends(Permissions(HasRole('admin')))]):
        return {'ok': True}

    @app.get('/root')
    async def root_path(request: __import__('fastapi').Request):
        return {'root_path': request.scope.get('root_path')}

    return TestClient(app)


def auth(signer, role='user'):
    token, _ = signer.sign(user_id=5, role=role, sid='s')
    return {'Authorization': f'Bearer {token}'}


def test_no_token_401(client):
    assert client.get('/me').status_code == 401


def test_bad_token_401(client):
    assert client.get('/me', headers={'Authorization': 'Bearer abc'}).status_code == 401


def test_authenticated(client, signer):
    response = client.get('/me', headers=auth(signer))
    assert response.status_code == 200
    assert response.json() == {'user_id': 5}


def test_role_forbidden(client, signer):
    assert client.get('/admin', headers=auth(signer, 'user')).status_code == 403


def test_role_allowed(client, signer):
    assert client.get('/admin', headers=auth(signer, 'admin')).status_code == 200


def test_security_headers(client, signer):
    response = client.get('/me', headers=auth(signer))
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['cache-control'] == 'no-store'
    assert 'strict-transport-security' not in response.headers


def test_forwarded_prefix(client):
    assert client.get('/root', headers={'X-Forwarded-Prefix': '/core'}).json() == {'root_path': '/core'}
    # Noto'g'ri qiymat e'tiborsiz qoldiriladi
    assert client.get('/root', headers={'X-Forwarded-Prefix': '/a"><script>'}).json() == {'root_path': ''}
