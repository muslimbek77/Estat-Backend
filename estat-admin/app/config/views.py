from django.db import connections
from django.db.utils import OperationalError
from django.http import JsonResponse


def check_db(alias: str) -> bool:
    try:
        with connections[alias].cursor() as cursor:
            cursor.execute('SELECT 1')
        return True
    except OperationalError:
        return False


def health(request):
    checks = {alias: 'ok' if check_db(alias) else 'error' for alias in ('default', 'auth', 'inspector')}
    # default (core) bazasisiz admin ishlamaydi (503). Qolganlari ishlamasa faqat o'sha servis bo'limi ochilmaydi
    return JsonResponse(
        {'status': 'ok' if all(v == 'ok' for v in checks.values()) else 'degraded', 'checks': checks},
        status=200 if checks['default'] == 'ok' else 503,
    )
