import base64

import pytest
from cryptography.fernet import Fernet

# RFC 6238 ilova B: SHA1 siri "12345678901234567890"
RFC_SECRET = base64.b32encode(b'12345678901234567890').decode()
# (vaqt, 8 xonali kod) -> 6 xonali kod oxirgi 6 raqam
RFC_VECTORS = [(59, '94287082'), (1111111109, '07081804'), (1234567890, '89005924'), (2000000000, '69279037')]


@pytest.fixture
def totp(monkeypatch):
    key = Fernet.generate_key()
    from config.settings import SECURITY_SETTINGS
    monkeypatch.setattr(SECURITY_SETTINGS, 'TOTP_ENCRYPTION_KEY', key.decode())
    from apps.users.services import totp as module
    return module, Fernet(key).encrypt(RFC_SECRET.encode()).decode()


@pytest.mark.parametrize('now, code8', RFC_VECTORS)
def test_rfc6238_vectors(totp, now, code8):
    module, secret = totp
    assert module.verify_totp(secret, code8[-6:], None, now=now) == now // 30


def test_wrong_code(totp):
    module, secret = totp
    assert module.verify_totp(secret, '000000', None, now=59) is None


def test_replay_rejected(totp):
    module, secret = totp
    step = module.verify_totp(secret, '287082', None, now=59)
    assert module.verify_totp(secret, '287082', step, now=59) is None


def test_clock_skew_one_step(totp):
    module, secret = totp
    assert module.verify_totp(secret, '287082', None, now=59 + 30) == 1


def test_missing_key(monkeypatch):
    from config.settings import SECURITY_SETTINGS
    from apps.users.services import totp as module
    monkeypatch.setattr(SECURITY_SETTINGS, 'TOTP_ENCRYPTION_KEY', None)
    with pytest.raises(module.TOTPUnavailable):
        module.verify_totp('x', '123456', None)
