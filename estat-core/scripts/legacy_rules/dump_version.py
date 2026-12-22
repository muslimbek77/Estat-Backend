"""T3 javobini (forma versiyasi: bo'limlar, satrlar, body) faylga saqlaydi - convert.py uchun bo'limlar tuzilishi.

    ESTAT_USER=... ESTAT_PASSWORD=... python dump_version.py <form_id> <version_id> <out.json> [--base http://localhost:8088]

Akkaunt - forma versiyasini o'qiy oladigan istalgan foydalanuvchi (parol repoga yozilmaydi).
"""
import json
import os
import sys
import urllib.request

BASE = sys.argv[sys.argv.index('--base') + 1] if '--base' in sys.argv else 'http://localhost:8088'


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {'Content-Type': 'application/json', **({'Authorization': f'Bearer {token}'} if token else {})}
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, method=method, headers=h)) as r:
        return json.loads(r.read())


user, password = os.environ.get('ESTAT_USER'), os.environ.get('ESTAT_PASSWORD')
if not user or not password:
    sys.exit("ESTAT_USER va ESTAT_PASSWORD muhit o'zgaruvchilarini bering")
token = call('POST', '/auth/api/v1/auth/login/', {'username': user, 'password': password})['access']
v = call('GET', f'/core/api/v1/forms/{sys.argv[1]}/versions/{sys.argv[2]}/', token=token)
json.dump(v, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f"{len(v['sections'])} bo'lim -> {sys.argv[3]}")
