import asyncio

from apps.inspectors.services import list_department_inspectors


class _ScalarsResult:
    def all(self):
        return []


class _Session:
    async def scalars(self, statement):
        self.statement = statement
        return _ScalarsResult()


def test_department_listing_loads_department_from_existing_join():
    session = _Session()

    assert asyncio.run(list_department_inspectors(session, 1)) == []

    statement = str(session.statement)
    assert "JOIN departments" in statement
    assert "departments.name_uz" in statement
