import uuid

from pydantic import BaseModel, Field


class VoucherGenerateRequest(BaseModel):
    count: int = Field(ge=1, le=500)
    price: float = Field(ge=0)
    plan_name: str = Field(default="Hotspot", min_length=1, max_length=100)
    data_limit_mb: int | None = Field(default=None, ge=0)
    time_limit_minutes: int | None = Field(default=None, ge=0)
    prefix: str | None = Field(default=None, max_length=12)


class HotspotVoucherRead(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    code: str
    plan_name: str
    data_limit_mb: int | None = None
    time_limit_minutes: int | None = None
    price: float
    status: str
    batch_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    phone: str | None = None
    mpesa_transaction_id: str | None = None
    created_at: str | None = None
    activated_at: str | None = None
    expires_at: str | None = None
    used_at: str | None = None


class HotspotRedeemRequest(BaseModel):
    code: str = Field(min_length=1)


class HotspotConnectRequest(BaseModel):
    code: str = Field(min_length=1)
    mac: str | None = Field(default=None, max_length=32)
    ip: str | None = Field(default=None, max_length=64)


class HotspotPurchaseRequest(BaseModel):
    phone: str = Field(min_length=7, max_length=20)
    organization_id: uuid.UUID | None = None
    plan_id: str | None = None
    plan_name: str | None = None
    price: float | None = Field(default=None, ge=0)
    data_limit_mb: int | None = Field(default=None, ge=0)
    time_limit_minutes: int | None = Field(default=None, ge=0)


class HotspotSendSmsRequest(BaseModel):
    phone: str | None = Field(default=None, min_length=7, max_length=20)
