import uuid
from datetime import datetime

from pydantic import BaseModel


class CpeDiagnosticsRead(BaseModel):
    device_id: uuid.UUID | None = None
    subscription_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    router_id: uuid.UUID | None = None
    router_name: str | None = None
    status: str
    available: bool
    online: bool | None = None
    connection_type: str | None = None
    assigned_ip: str | None = None
    mac_address: str | None = None
    latency_ms: float | None = None
    packet_loss_pct: float | None = None
    uptime: str | None = None
    uptime_seconds: int | None = None
    last_seen: datetime | None = None
    error: str | None = None
    checked_at: datetime


class CpePingRead(BaseModel):
    success: bool
    target: str | None = None
    latency_ms: float | None = None
    packet_loss_pct: float | None = None
    packets_sent: int | None = None
    packets_received: int | None = None
    error: str | None = None
    checked_at: datetime
