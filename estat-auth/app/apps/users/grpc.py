"""estat.auth.v1.UserService (kontrakt: estat-protos/estat_protos/auth/v1/users.proto)."""

import grpc
import jwt
import sqlalchemy as sa

from estat_common.security import get_verifier
from estat_protos.auth.v1 import users_pb2, users_pb2_grpc

from apps.users.models import User
from config.db import db_helper
from utils.sessions import sessions

SERVICE_NAME = users_pb2.DESCRIPTOR.services_by_name['UserService'].full_name
MAX_IDS = 500


def to_message(user: User) -> users_pb2.User:
    return users_pb2.User(
        id=user.id,
        username=user.username,
        full_name=user.full_name or '',
        phone=user.phone or '',
        email=user.email or '',
        role=user.role,
        is_active=user.is_active,
        language=user.language or '',
    )


class UserServicer(users_pb2_grpc.UserServiceServicer):

    async def GetUser(self, request, context: grpc.aio.ServicerContext):
        async with db_helper.session() as session:
            user = await session.get(User, request.id)
        if user is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, 'Foydalanuvchi topilmadi')
        return to_message(user)

    async def GetUsers(self, request, context: grpc.aio.ServicerContext):
        ids = list(dict.fromkeys(request.ids))
        if len(ids) > MAX_IDS:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, f"Ko'pi bilan {MAX_IDS} ta id")
        if not ids:
            return users_pb2.GetUsersResponse()
        async with db_helper.session() as session:
            users = (await session.scalars(sa.select(User).where(User.id.in_(ids)))).all()
        return users_pb2.GetUsersResponse(users=[to_message(user) for user in users])

    async def VerifyToken(self, request, context: grpc.aio.ServicerContext):
        try:
            payload = get_verifier().decode(request.token)
        except jwt.ExpiredSignatureError:
            return users_pb2.VerifyTokenResponse(valid=False, reason='expired')
        except jwt.InvalidTokenError:
            return users_pb2.VerifyTokenResponse(valid=False, reason='invalid')

        if not await sessions.is_active(payload.user_id, payload.sid):
            return users_pb2.VerifyTokenResponse(valid=False, reason='session_revoked')
        async with db_helper.session() as session:
            user = await session.get(User, payload.user_id)
        if user is None:
            return users_pb2.VerifyTokenResponse(valid=False, reason='not_found')
        if not user.is_active:
            return users_pb2.VerifyTokenResponse(valid=False, reason='inactive', user=to_message(user))
        return users_pb2.VerifyTokenResponse(valid=True, user=to_message(user))

    async def RevokeSessions(self, request, context: grpc.aio.ServicerContext):
        revoked = await sessions.revoke_all(request.user_id)
        return users_pb2.RevokeSessionsResponse(revoked=revoked)


def register(server: grpc.aio.Server) -> str:
    users_pb2_grpc.add_UserServiceServicer_to_server(UserServicer(), server)
    return SERVICE_NAME
