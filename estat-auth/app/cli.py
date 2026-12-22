"""
Xizmat buyruqlari.

    python cli.py create-admin     # ADMIN_USERNAME / ADMIN_PASSWORD bo'yicha (mavjud bo'lsa tegilmaydi)
    python cli.py smoke-user create smoke_x <parol> [rol]   # smoke testlar uchun; delete faqat smoke_* ga
"""

import argparse
import asyncio
import os
import sys

import sqlalchemy as sa

from apps.users.constants import UserRole
from apps.users.models import User
from config.db import db_helper
from estat_common.utils import utcnow
from utils.security import make_pass
from utils.validators import PASSWORD_MIN


async def create_admin() -> int:
    username = os.getenv('ADMIN_USERNAME', '').strip()
    password = os.getenv('ADMIN_PASSWORD', '')
    if not username or not password:
        print("create-admin: ADMIN_USERNAME yoki ADMIN_PASSWORD berilmagan, o'tkazib yuborildi")
        return 0
    if len(password) < PASSWORD_MIN:
        print(f"create-admin: ADMIN_PASSWORD kamida {PASSWORD_MIN} belgi bo'lishi kerak", file=sys.stderr)
        return 1

    async with db_helper.session() as session:
        exists = await session.scalar(sa.select(sa.exists().where(User.username == username)))
        if exists:
            print(f"create-admin: '{username}' allaqachon mavjud, tegilmadi")
            return 0
        session.add(User(
            username=username,
            password=make_pass(password),
            password_changed_at=utcnow(),
            role=UserRole.ADMIN.value,
            must_change_password=True,
        ))
        await session.commit()
    await db_helper.dispose()
    print(f"create-admin: '{username}' yaratildi (birinchi kirishda parolni almashtirish talab qilinadi)")
    return 0


# Smoke testlar vaqtinchalik foydalanuvchini shu prefiks bilan yaratadi; o'chirish faqat ularga ruxsat
SMOKE_PREFIX = 'smoke_'


async def smoke_user(args) -> int:
    """Smoke test uchun vaqtinchalik foydalanuvchi: `smoke-user create <username> <password> [role]` / `delete <username>`."""
    if not args.username.startswith(SMOKE_PREFIX):
        print(f"smoke-user: username '{SMOKE_PREFIX}' bilan boshlanishi kerak", file=sys.stderr)
        return 1
    async with db_helper.session() as session:
        if args.action == 'create':
            if not args.password or len(args.password) < PASSWORD_MIN:
                print("smoke-user: parol kerak", file=sys.stderr)
                return 1
            session.add(User(username=args.username, password=make_pass(args.password),
                             role=args.role, password_changed_at=utcnow()))
        else:
            await session.execute(sa.delete(User).where(User.username == args.username))
        await session.commit()
    await db_helper.dispose()
    print(f"smoke-user: {args.action} {args.username}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description='estat-auth buyruqlari')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('create-admin')
    smoke = commands.add_parser('smoke-user')
    smoke.add_argument('action', choices=['create', 'delete'])
    smoke.add_argument('username')
    smoke.add_argument('password', nargs='?')
    smoke.add_argument('role', nargs='?', default=UserRole.USER.value, choices=[r.value for r in UserRole])
    args = parser.parse_args()
    if args.command == 'create-admin':
        return asyncio.run(create_admin())
    return asyncio.run(smoke_user(args))


if __name__ == '__main__':
    sys.exit(main())
