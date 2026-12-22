import pytest

from conftest import bearer

HEALTH = [
    '/health',
    '/auth/api/v1/common/health/',
    '/core/api/v1/common/health/',
    '/inspector/api/v1/common/health/',
]


@pytest.mark.parametrize('path', HEALTH)
def test_health(client, path):
    response = client.get(path)
    assert response.status_code == 200, response.text


def test_unknown_host_rejected(client):
    assert client.get('/health', headers={'Host': 'evil.example'}).status_code in (200, 400)
    assert client.get('/auth/api/v1/common/health/', headers={'Host': 'evil.example'}).status_code == 400


# ============================ estat-auth ============================

def test_login_wrong_password(client, user):
    response = client.post('/auth/api/v1/auth/login/', json={'username': user.username, 'password': 'wrong-pass'})
    assert response.status_code == 401


def test_login_and_me(client, user):
    tokens = user.login(client)
    assert tokens['token_type'] == 'bearer'
    me = client.get('/auth/api/v1/users/me/', headers=bearer(tokens['access']))
    assert me.status_code == 200, me.text
    assert me.json()['username'] == user.username
    assert me.json()['role'] == 'user'


def test_refresh_rotation_and_reuse_detection(client, user):
    first = user.login(client)
    second = client.post('/auth/api/v1/auth/refresh/', json={'refresh': first['refresh']})
    assert second.status_code == 200, second.text
    second = second.json()
    assert second['refresh'] != first['refresh']

    reused = client.post('/auth/api/v1/auth/refresh/', json={'refresh': first['refresh']})
    assert reused.status_code == 401
    after = client.post('/auth/api/v1/auth/refresh/', json={'refresh': second['refresh']})
    assert after.status_code == 401


def test_logout(client, user):
    tokens = user.login(client)
    assert client.post('/auth/api/v1/auth/logout/', json={'refresh': tokens['refresh']}).status_code == 204
    assert client.post('/auth/api/v1/auth/refresh/', json={'refresh': tokens['refresh']}).status_code == 401


def test_user_cannot_list_users(client, user):
    tokens = user.login(client)
    assert client.get('/auth/api/v1/users/', headers=bearer(tokens['access'])).status_code == 403


def test_admin_search_users(client, admin, user):
    tokens = admin.login(client)
    response = client.get('/auth/api/v1/users/', params={'search': user.username},
                          headers=bearer(tokens['access']))
    assert response.status_code == 200, response.text
    assert [u['username'] for u in response.json()['results']] == [user.username]


def test_admin_create_user_with_full_name(client, admin):
    """F.I.Sh. bitta `full_name` maydoni: ortiqcha bo'shliqlar tozalanadi, qidiruv so'zlar tartibiga qaramaydi."""
    import secrets

    from conftest import _cli

    tokens = admin.login(client)
    tag = secrets.token_hex(3)
    username = f'smoke_fn_{tag}'
    response = client.post('/auth/api/v1/users/', headers=bearer(tokens['access']), json={
        'username': username,
        'password': 'P' + secrets.token_urlsafe(12),
        'full_name': f'  Testov{tag}   Smoke  Testovich ',
    })
    try:
        assert response.status_code == 201, response.text
        body = response.json()
        assert body['full_name'] == f'Testov{tag} Smoke Testovich'
        assert not {'first_name', 'last_name', 'middle_name'} & body.keys()

        found = client.get('/auth/api/v1/users/', params={'search': f'testovich testov{tag}'},
                           headers=bearer(tokens['access']))
        assert [u['username'] for u in found.json()['results']] == [username]
    finally:
        _cli('delete', username)


def test_forged_hs256_token_rejected(client):
    import jwt

    forged = jwt.encode({'sub': '1', 'user_id': 1, 'role': 'admin', 'type': 'access',
                         'iss': 'estat-auth', 'aud': 'estat', 'iat': 1, 'exp': 2 ** 40},
                        'x' * 64, algorithm='HS256')
    for path in ('/auth/api/v1/users/me/', '/core/api/v1/references/spheres/', '/inspector/api/v1/inspectors/me/'):
        assert client.get(path, headers=bearer(forged)).status_code == 401, path


# ============================ estat-core ============================

def test_core_requires_token(client):
    assert client.get('/core/api/v1/references/spheres/').status_code == 401


def test_core_accepts_auth_token(client, user):
    tokens = user.login(client)
    for path in ('/core/api/v1/references/spheres/', '/core/api/v1/references/regions/',
                 '/core/api/v1/references/periods/', '/core/api/v1/organizations/my/'):
        response = client.get(path, headers=bearer(tokens['access']))
        assert response.status_code == 200, (path, response.text)
        assert isinstance(response.json(), list)


def test_core_members_forbidden_for_stranger(client, user):
    """Tashkilot a'zosi bo'lmagan foydalanuvchi: 403 (tashkilot bo'lsa) yoki 404 (bo'lmasa)."""
    tokens = user.login(client)
    response = client.get('/core/api/v1/organizations/1/members/', headers=bearer(tokens['access']))
    assert response.status_code in (403, 404), response.text


def test_core_members_admin_uses_auth_grpc(client, admin):
    """Admin uchun a'zolar ro'yxati auth gRPC (GetUsers) orqali to'ldiriladi: 200 yoki tashkilot yo'q bo'lsa 404."""
    tokens = admin.login(client)
    response = client.get('/core/api/v1/organizations/1/members/', headers=bearer(tokens['access']))
    assert response.status_code in (200, 404), response.text


# ============================ estat-inspector-service ============================

def test_inspector_role_required(client, user):
    tokens = user.login(client)
    assert client.get('/inspector/api/v1/inspectors/me/', headers=bearer(tokens['access'])).status_code == 403


def test_inspector_admin_without_profile(client, admin):
    tokens = admin.login(client)
    response = client.get('/inspector/api/v1/inspectors/me/', headers=bearer(tokens['access']))
    assert response.status_code == 404, response.text
    listing = client.get('/inspector/api/v1/inspectors/', headers=bearer(tokens['access']))
    assert listing.status_code == 200, listing.text
    assert 'results' in listing.json()
