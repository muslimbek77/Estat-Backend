"""estat.inspector.v1.InspectorService (kontrakt: estat-protos/estat_protos/inspector/v1/inspector.proto)."""

import grpc

from estat_protos.inspector.v1 import inspector_pb2, inspector_pb2_grpc

from config.db import db_helper
from .models import Inspector
from .services import get_by_user, list_department_inspectors

SERVICE_NAME = inspector_pb2.DESCRIPTOR.services_by_name['InspectorService'].full_name


def to_message(inspector: Inspector) -> inspector_pb2.Inspector:
    department = inspector.department
    scopes = []
    for scope in inspector.scopes:
        message = inspector_pb2.InspectorScope()
        # NULL maydon "cheklov yo'q" degani: proto3 optional'da o'rnatilmay qoladi
        if scope.sphere_id is not None:
            message.sphere_id = scope.sphere_id
        if scope.form_code is not None:
            message.form_code = scope.form_code
        if scope.region_code is not None:
            message.region_code = scope.region_code
        scopes.append(message)
    return inspector_pb2.Inspector(
        id=inspector.id,
        user_id=inspector.user_id,
        department_id=inspector.department_id,
        department_name=department.name_uz,
        department_region_code=department.region_code or '',
        department_is_central=department.is_central,
        position=inspector.position,
        is_active=inspector.is_active and department.is_active,
        scopes=scopes,
    )


class InspectorServicer(inspector_pb2_grpc.InspectorServiceServicer):

    async def GetInspectorByUser(self, request, context: grpc.aio.ServicerContext):
        async with db_helper.session() as session:
            inspector = await get_by_user(session, request.user_id)
        if inspector is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, 'Inspektor topilmadi')
        return to_message(inspector)

    async def ListDepartmentInspectors(self, request, context: grpc.aio.ServicerContext):
        async with db_helper.session() as session:
            inspectors = await list_department_inspectors(session, request.department_id)
        return inspector_pb2.ListDepartmentInspectorsResponse(inspectors=[to_message(item) for item in inspectors])


def register(server: grpc.aio.Server) -> str:
    inspector_pb2_grpc.add_InspectorServiceServicer_to_server(InspectorServicer(), server)
    return SERVICE_NAME
