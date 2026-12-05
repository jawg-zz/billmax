import ipaddress
import uuid
from datetime import datetime

from pydantic import BaseModel, field_validator


class IpPoolBase(BaseModel):
    name: str
    subnet: str
    range_start: str
    range_end: str
    router_id: uuid.UUID | None = None
    gateway: str | None = None
    dns_servers: str | None = None
    is_active: bool = True


class IpPoolCreate(IpPoolBase):
    @field_validator("subnet")
    @classmethod
    def validate_subnet(cls, v: str) -> str:
        try:
            ipaddress.ip_network(v, strict=False)
        except ValueError as e:
            raise ValueError(f"Invalid subnet CIDR: {e}")
        return v

    @field_validator("range_start", "range_end")
    @classmethod
    def validate_ips(cls, v: str) -> str:
        try:
            ipaddress.ip_address(v)
        except ValueError as e:
            raise ValueError(f"Invalid IP address: {e}")
        return v


class IpPoolUpdate(BaseModel):
    name: str | None = None
    subnet: str | None = None
    range_start: str | None = None
    range_end: str | None = None
    router_id: uuid.UUID | None = None
    gateway: str | None = None
    dns_servers: str | None = None
    is_active: bool | None = None


class IpPoolRead(IpPoolBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IpPoolUtilization(BaseModel):
    pool_id: uuid.UUID
    pool_name: str
    subnet: str
    total_ips: int
    allocated_ips: int
    reserved_ips: int
    free_ips: int
    utilization_percentage: float


class IpAllocateRequest(BaseModel):
    ip_address: str | None = None
    customer_id: uuid.UUID | None = None
    subscription_id: uuid.UUID | None = None
    cpe_device_id: uuid.UUID | None = None
    mac_address: str | None = None
    description: str | None = None
    status: str = "allocated"  # "allocated" or "reserved"


class IpAssignmentRead(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    pool_id: uuid.UUID
    ip_address: str
    mac_address: str | None = None
    status: str
    customer_id: uuid.UUID | None = None
    subscription_id: uuid.UUID | None = None
    cpe_device_id: uuid.UUID | None = None
    description: str | None = None
    allocated_at: datetime
    released_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
