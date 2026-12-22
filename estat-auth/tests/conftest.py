"""
estat-auth testlari.

- test_totp.py   - unit (servis ishlashi shart emas)
- test_smoke.py  - ishlab turgan servisga to'g'ridan-to'g'ri port orqali (SMOKE_URL, default http://127.0.0.1:8061)

    pip install -r requirements/dev.txt
    pytest tests
"""

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / 'app'
sys.path.insert(0, str(APP_DIR))

# Unit testlar uchun: settings import qilinganda talab qilinadigan qiymatlar (haqiqiy ulanish ochilmaydi)
for key, value in {
    'DB_HOST': '127.0.0.1', 'DB_PORT': '5432', 'DB_NAME': 'test', 'DB_USER': 'test', 'DB_PASSWORD': 'test',
    'REDIS_URL': 'redis://127.0.0.1:6379/15',
    'JWT_REFRESH_SECRET_KEY': 'test-refresh-secret-key-at-least-32-chars',
}.items():
    os.environ.setdefault(key, value)
