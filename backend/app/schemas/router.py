import uuid
from datetime import datetime

from pydantic import BaseModel, computed_field

_CAPABILITIES: dict[str, list[str]] = {
    "mikrotik_routeros": [
        "provision",
        "suspend",
        "restore",
        "speed",
        "deprovision",
        "ping",
        "diagnostics",
        "bootstrap",
    ],
    "freeradius": [
        "provision",
        "suspend",
        "restore",
        "speed",
        "deprovision",
    ],
}

_MONITOR_ONLY_CAPABILITIES = ["health"]


def capabilities_for_type(router_type: str | None) -> list[str]:
    """Return the honest capability list for a router type.

    Unknown and generic device types are monitoring-only: advertising
    provisioning capabilities they cannot honour would be misleading.
    """
    return list(_CAPABILITIES.get(router_type or "", _MONITOR_ONLY_CAPABILITIES))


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

    @computed_field
    @property
    def capabilities(self) -> list[str]:
        return capabilities_for_type(self.type)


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


class RouterBootstrapPreview(BaseModel):
    router_id: uuid.UUID
    actions: list[dict]
    warnings: list[str] = []


class RouterBootstrapApplyRequest(BaseModel):
    portal_host: str | None = None
    server_ip: str | None = None
    radius_secret: str | None = None
    actions: list[str] | None = None


class RouterBootstrapResult(BaseModel):
    success: bool
    applied: list[str] = []
    skipped: list[str] = []
    errors: list[dict] = []
    entries: list[dict] = []


class RouterBootstrapRollbackResult(BaseModel):
    success: bool
    removed: list[str] = []
    errors: list[dict] = []
