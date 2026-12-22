from pydantic import BaseModel


class FileUploadOut(BaseModel):
    key: str
    name: str
    content_type: str
    size: int
    url: str
    expires_in: int


class FileUrlOut(BaseModel):
    url: str
    expires_in: int
