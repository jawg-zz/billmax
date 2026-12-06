import uuid
from datetime import datetime

from pydantic import BaseModel


class RouterBase(BaseModel):
    name: str
    ip_address: str
    api_port: int = 8728
    username: str
    secret: str | None = None
    type: str = "mikrotik_routeros"
    location: str | None = None
    is_active: bool = True
    use_tls: bool = False


class RouterCreate(RouterBase):
    password: str | None = None
    password_encrypted: str | None = None


class RouterUpdate(BaseModel):
    name: str | None = None
    ip_address: str | None = None
    api_port: int | None = None
    username: str | None = None
    password: str | None = None
    password_encrypted: str | None = None
    secret: str | None = None
    type: str | None = None
    location: str | None = None
    is_active: bool | None = None
    use_tls: bool | None = None


class RouterRead(RouterBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    last_seen_at: datetime | None = None
    last_status: str | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RouterTestConnectionResponse(BaseModel):
    success: bool
    message: str
    details: dict | None = None


class RouterProbeRequest(BaseModel):
    host: str
    port: int | None = None
    username: str
    password: str
    type: str = "mikrotik_routeros"
    use_tls: bool | None = None


class RouterProbeResponse(BaseModel):
    success: bool
    message: str
    details: dict | None = None
    diagnostics: dict | None = None
