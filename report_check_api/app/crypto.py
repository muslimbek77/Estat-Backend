"""estat PII shifrlashi bilan bir xil: AES-256-CBC, IV=0 (deterministik), PKCS#7, base64.

estat_tester/apps/accounts/encryption.py dagi encrypt() ning Django'siz nusxasi.
Deterministik bo'lgani uchun app_organization.inn = encrypt('301234567') aniq qidiruvi ishlaydi.
"""
import base64

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

_IV = b'\x00' * 16


def load_key(raw):
    if not raw:
        raise RuntimeError("PII_ENCRYPTION_KEY .env da topilmadi")
    raw = raw.strip().strip('"').strip("'")
    raw += '=' * ((-len(raw)) % 4)
    key = base64.b64decode(raw)
    if len(key) != 32:
        raise RuntimeError("PII_ENCRYPTION_KEY 32 bayt (AES-256) bo'lishi shart, hozir: {}".format(len(key)))
    return key


def encrypt(key, plaintext):
    padder = PKCS7(128).padder()
    padded = padder.update(plaintext.encode('utf-8')) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(_IV)).encryptor()
    return base64.b64encode(enc.update(padded) + enc.finalize()).decode('ascii')
