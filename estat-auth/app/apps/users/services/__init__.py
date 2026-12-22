import ipaddress
from typing import Optional

from fastapi import Request

from .auth import ClientInfo


def client_info(request: Request) -> ClientInfo:
    """
    Mijoz IP manzili. Gateway (nginx) ortida: gunicorn `forwarded_allow_ips` orqali X-Forwarded-For dan
    olingan `request.client.host`. IP bo'lmagan qiymat (masalan test mijozi) saqlanmaydi.
    """
    host: Optional[str] = request.client.host if request.client else None
    try:
        ip = str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        ip = None
    return ClientInfo(ip=ip, user_agent=request.headers.get('user-agent'))
