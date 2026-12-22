from typing import Optional

from pydantic import BaseModel, ConfigDict


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inn: str
    okpo: Optional[str]
    name: Optional[str]
    soato: Optional[str]
    oked: Optional[str]
    is_active: bool


class MyOrganizationOut(OrganizationOut):
    position: str


class MemberOut(BaseModel):
    user_id: int
    position: str
    # estat-auth dan (gRPC GetUsers): shaxsiy ma'lumot core'da saqlanmaydi
    full_name: Optional[str] = None
    username: Optional[str] = None
