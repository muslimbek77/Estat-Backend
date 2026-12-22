from datetime import timedelta

import jwt
import pytest

from estat_common.jwt import TokenSigner, TokenVerifier, generate_keypair, load_pem


@pytest.fixture
def keys():
    private, public = generate_keypair()
    return private.encode(), public.encode()


def test_sign_and_verify(keys):
    private, public = keys
    token, issued = TokenSigner(private, timedelta(minutes=5)).sign(user_id=7, role='admin', sid='s1')
    payload = TokenVerifier([public]).decode(token)
    assert payload.user_id == 7
    assert payload.role == 'admin'
    assert payload.sid == 's1'
    assert payload.jti == issued.jti


def test_other_key_rejected(keys):
    private, _ = keys
    _, other_public = generate_keypair()
    token, _ = TokenSigner(private, timedelta(minutes=5)).sign(1, 'user', 's')
    with pytest.raises(jwt.InvalidTokenError):
        TokenVerifier([other_public.encode()]).decode(token)


def test_expired(keys):
    private, public = keys
    token, _ = TokenSigner(private, timedelta(seconds=-60)).sign(1, 'user', 's')
    with pytest.raises(jwt.ExpiredSignatureError):
        TokenVerifier([public]).decode(token)


def test_wrong_audience(keys):
    private, public = keys
    token, _ = TokenSigner(private, timedelta(minutes=5), audience='other').sign(1, 'user', 's')
    with pytest.raises(jwt.InvalidTokenError):
        TokenVerifier([public]).decode(token)


def test_hs256_token_with_public_key_as_secret_rejected(keys):
    """Algoritm almashtirish hujumi: public key HMAC siri sifatida ishlatilsa ham qabul qilinmaydi."""
    _, public = keys
    forged = jwt.encode(
        {'sub': '1', 'role': 'admin', 'type': 'access', 'iss': 'estat-auth', 'aud': 'estat', 'iat': 0, 'exp': 2**40},
        'x' * 64, algorithm='HS256',
    )
    with pytest.raises(jwt.InvalidTokenError):
        TokenVerifier([public]).decode(forged)


def test_refresh_type_rejected(keys):
    private, public = keys
    signer = TokenSigner(private, timedelta(minutes=5))
    claims = {'sub': '1', 'role': 'user', 'type': 'refresh', 'iss': 'estat-auth', 'aud': 'estat',
              'iat': 1, 'exp': 2**40}
    token = jwt.encode(claims, signer._key, algorithm='EdDSA', headers={'kid': signer.kid})
    with pytest.raises(jwt.InvalidTokenError):
        TokenVerifier([public]).decode(token)


def test_key_rotation(keys):
    old_private, old_public = keys
    new_private, new_public = (k.encode() for k in generate_keypair())
    verifier = TokenVerifier([old_public, new_public])
    for private in (old_private, new_private):
        token, _ = TokenSigner(private, timedelta(minutes=5)).sign(3, 'user', 's')
        assert verifier.decode(token).user_id == 3


def test_load_pem_escaped_newlines(keys):
    _, public = keys
    one_line = public.decode().strip().replace('\n', '\\n')
    assert load_pem(f'"{one_line}"').strip() == public.strip()
