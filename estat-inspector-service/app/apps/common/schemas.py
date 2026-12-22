from pydantic import BaseModel


class HealthOut(BaseModel):
    status: str
    db: bool


class WhoAmIOut(BaseModel):
    user_id: int
    role: str
    schema_name: str
