"""Live CPE diagnostics.

The service resolves a CPE device (and its subscription/router), queries the
assigned MikroTik router for PPP/DHCP/hotspot state plus ping statistics, and
returns a normalised result.  Every failure path degrades to an
``unavailable`` (or offline) result instead of raising, so the UI can always
render something useful.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.cpe_device import CpeDevice
from app.models.ipam import IpAssignment
from app.models.router import Router
from app.models.subscription import Subscription
from app.provisioning.routeros import MikroTikBackend, MockMikroTikBackend
from app.utils.security import decrypt_secret

STATUS_ONLINE = "online"
STATUS_OFFLINE = "offline"
STATUS_UNAVAILABLE = "unavailable"

_DURATION_RE = re.compile(r"(\d+)([wdhms])")
_DURATION_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


@dataclass
class _DiagnosticsContext:
    device: CpeDevice | None = None
    subscription: Subscription | None = None
    router: Router | None = None
    assigned_ip: str | None = None
    mac_address: str | None = None
    username: str | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def parse_duration_seconds(value: str | None) -> int | None:
    """Parse RouterOS durations such as ``1w2d3h4m5s`` into seconds."""
    if not value:
        return None
    total = 0
    matched = False
    for amount, unit in _DURATION_RE.findall(str(value)):
        total += int(amount) * _DURATION_UNITS[unit]
        matched = True
    return total if matched else None


def _to_float(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    text = text.replace("ms", "").replace("%", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def parse_ping_summary(summary: dict | None) -> dict:
    """Normalise a RouterOS ``/ping`` summary row."""
    summary = summary or {}
    sent = summary.get("sent")
    received = summary.get("received")
    sent = int(sent) if str(sent).isdigit() else None
    received = int(received) if str(received).isdigit() else None

    loss = _to_float(summary.get("packet-loss"))
    if loss is None and sent:
        loss = round(((sent - (received or 0)) / sent) * 100, 2)

    latency = (
        _to_float(summary.get("avg-rtt"))
        or _to_float(summary.get("avg_rtt"))
        or _to_float(summary.get("min-rtt"))
        or _to_float(summary.get("min_rtt"))
    )
    return {
        "latency_ms": latency,
        "packet_loss_pct": loss,
        "packets_sent": sent,
        "packets_received": received,
    }


def _mac(value: str | None) -> str:
    return (value or "").strip().lower()


def _matches(entry: dict, username: str | None, ip: str | None, mac: str | None) -> bool:
    if username and str(entry.get("name", "")).lower() == username.lower():
        return True
    if ip and entry.get("address") == ip:
        return True
    entry_mac = entry.get("mac-address") or entry.get("caller-id")
    if mac and _mac(entry_mac) == _mac(mac):
        return True
    return False


def _find_entry(entries: list[dict] | None, username, ip, mac) -> dict | None:
    for entry in entries or []:
        if _matches(entry, username, ip, mac):
            return entry
    return None


def _detect_connection(
    state: dict, username: str | None, ip: str | None, mac: str | None
) -> tuple[str | None, dict | None]:
    ppp = _find_entry(state.get("ppp_active"), username, ip, mac)
    if ppp is not None:
        return "ppp", ppp

    hotspot = _find_entry(state.get("hotspot_active"), username, ip, mac)
    if hotspot is not None:
        return "hotspot", hotspot

    lease = _find_entry(state.get("dhcp_leases"), username, ip, mac)
    if lease is not None:
        status = str(lease.get("status", "")).lower()
        if status in ("bound", "active", ""):
            return "dhcp", lease
        return None, lease
    return None, None


async def _load_context(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    device: CpeDevice | None = None,
    subscription: Subscription | None = None,
) -> _DiagnosticsContext:
    ctx = _DiagnosticsContext(device=device, subscription=subscription)

    if ctx.device is not None and ctx.subscription is None and ctx.device.subscription_id:
        result = await db.execute(
            select(Subscription).where(
                Subscription.id == ctx.device.subscription_id,
                Subscription.organization_id == organization_id,
            )
        )
        ctx.subscription = result.scalar_one_or_none()

    if ctx.subscription is not None and ctx.device is None:
        result = await db.execute(
            select(CpeDevice)
            .where(
                CpeDevice.subscription_id == ctx.subscription.id,
                CpeDevice.organization_id == organization_id,
            )
            .order_by(CpeDevice.created_at.desc())
        )
        ctx.device = result.scalars().first()

    if ctx.subscription is not None and ctx.subscription.router_id:
        result = await db.execute(
            select(Router).where(
                Router.id == ctx.subscription.router_id,
                Router.organization_id == organization_id,
            )
        )
        ctx.router = result.scalar_one_or_none()
        if ctx.router is not None and not ctx.router.is_active:
            ctx.router = None

    ctx.username = ctx.subscription.provisioned_username if ctx.subscription else None
    ctx.assigned_ip = ctx.subscription.assigned_ip if ctx.subscription else None

    if ctx.subscription is not None or ctx.device is not None:
        conditions = []
        if ctx.device is not None:
            conditions.append(IpAssignment.cpe_device_id == ctx.device.id)
        if ctx.subscription is not None:
            conditions.append(IpAssignment.subscription_id == ctx.subscription.id)
        if conditions:
            result = await db.execute(
                select(IpAssignment)
                .where(
                    IpAssignment.organization_id == organization_id,
                    IpAssignment.status == "allocated",
                    or_(*conditions),
                )
                .order_by(IpAssignment.allocated_at.desc())
            )
            assignment = result.scalars().first()
            if assignment is not None:
                ctx.assigned_ip = ctx.assigned_ip or assignment.ip_address
                ctx.mac_address = assignment.mac_address

    return ctx


def _build_backend(router: Router):
    """Build the router client, mirroring provisioning's mock/real switch."""
    if router.type != "mikrotik_routeros":
        return None, f"Diagnostics are not supported for router type '{router.type}'"

    password = decrypt_secret(router.password_encrypted)
    if not router.username:
        return None, "Router credentials are missing"

    backend_cls = (
        MikroTikBackend
        if settings.PROVISIONING_BACKEND == "routeros" and not settings.DEBUG
        else MockMikroTikBackend
    )
    return (
        backend_cls(
            host=router.ip_address,
            port=router.api_port,
            username=router.username,
            password=password,
        ),
        None,
    )


def _unavailable_result(
    ctx: _DiagnosticsContext, error: str, *, online: bool | None = None
) -> dict:
    return {
        "device_id": ctx.device.id if ctx.device else None,
        "subscription_id": ctx.subscription.id if ctx.subscription else None,
        "customer_id": ctx.device.customer_id if ctx.device else (
            ctx.subscription.customer_id if ctx.subscription else None
        ),
        "router_id": ctx.router.id if ctx.router else None,
        "router_name": ctx.router.name if ctx.router else None,
        "status": STATUS_UNAVAILABLE,
        "available": False,
        "online": online,
        "connection_type": None,
        "assigned_ip": ctx.assigned_ip,
        "mac_address": ctx.mac_address,
        "latency_ms": None,
        "packet_loss_pct": None,
        "uptime": None,
        "uptime_seconds": None,
        "last_seen": ctx.device.last_seen if ctx.device else None,
        "error": error,
        "checked_at": _now(),
    }


async def _persist(db: AsyncSession, ctx: _DiagnosticsContext, result: dict) -> None:
    if ctx.device is None:
        return
    if result["status"] != STATUS_UNAVAILABLE:
        ctx.device.last_online = result["online"]
        ctx.device.last_latency_ms = result["latency_ms"]
        if result["last_seen"] is not None:
            ctx.device.last_seen = result["last_seen"]
    else:
        ctx.device.last_online = False
    try:
        await db.commit()
    except Exception:
        await db.rollback()


async def run_diagnostics(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    device: CpeDevice | None = None,
    subscription: Subscription | None = None,
    ping: bool = True,
) -> dict:
    """Run a full diagnostics sweep for a device or subscription."""
    ctx = await _load_context(
        db, organization_id, device=device, subscription=subscription
    )

    if ctx.subscription is None and ctx.device is not None and ctx.device.status != "assigned":
        result = _unavailable_result(ctx, "Device is not assigned to a subscription")
        await _persist(db, ctx, result)
        return result
    if ctx.router is None:
        result = _unavailable_result(ctx, "No router is assigned to this CPE")
        await _persist(db, ctx, result)
        return result

    backend, error = _build_backend(ctx.router)
    if backend is None:
        result = _unavailable_result(ctx, error or "Router is not usable")
        await _persist(db, ctx, result)
        return result

    state = await backend.collect_state()
    if not state.get("success"):
        result = _unavailable_result(
            ctx, f"Router unreachable: {state.get('error') or 'connection failed'}"
        )
        await _persist(db, ctx, result)
        return result

    connection_type, entry = _detect_connection(
        state, ctx.username, ctx.assigned_ip, ctx.mac_address
    )
    online = connection_type is not None
    checked_at = _now()

    # Prefer IP/MAC reported by the router over the stored values.
    if entry is not None:
        ctx.assigned_ip = (
            ctx.assigned_ip or entry.get("address") or entry.get("active-address")
        )
        ctx.mac_address = (
            ctx.mac_address
            or entry.get("mac-address")
            or entry.get("caller-id")
        )

    # If the device was not found in an active table, look for a DHCP lease
    # anyway so we can still report the last-seen timestamp.
    lease = entry if connection_type == "dhcp" else _find_entry(
        state.get("dhcp_leases"), ctx.username, ctx.assigned_ip, ctx.mac_address
    )
    if ctx.assigned_ip is None and lease is not None:
        ctx.assigned_ip = lease.get("address")
    if ctx.mac_address is None and lease is not None:
        ctx.mac_address = lease.get("mac-address")

    uptime = entry.get("uptime") if entry is not None else None
    uptime_seconds = parse_duration_seconds(uptime)

    last_seen = checked_at if online else None
    if last_seen is None and lease is not None:
        lease_seconds = parse_duration_seconds(lease.get("last-seen"))
        if lease_seconds is not None:
            last_seen = checked_at - timedelta(seconds=lease_seconds)
    if last_seen is None and ctx.device is not None:
        last_seen = ctx.device.last_seen

    ping_result = {
        "latency_ms": None,
        "packet_loss_pct": None,
        "packets_sent": None,
        "packets_received": None,
        "error": None,
    }
    if ping and ctx.assigned_ip:
        raw_ping = await backend.ping(ctx.assigned_ip)
        if raw_ping.get("success"):
            ping_result.update(parse_ping_summary(raw_ping.get("summary")))
        else:
            ping_result["error"] = raw_ping.get("error")

    result = {
        "device_id": ctx.device.id if ctx.device else None,
        "subscription_id": ctx.subscription.id if ctx.subscription else None,
        "customer_id": ctx.device.customer_id if ctx.device else (
            ctx.subscription.customer_id if ctx.subscription else None
        ),
        "router_id": ctx.router.id,
        "router_name": ctx.router.name,
        "status": STATUS_ONLINE if online else STATUS_OFFLINE,
        "available": True,
        "online": online,
        "connection_type": connection_type,
        "assigned_ip": ctx.assigned_ip,
        "mac_address": ctx.mac_address,
        "latency_ms": ping_result["latency_ms"],
        "packet_loss_pct": ping_result["packet_loss_pct"],
        "uptime": uptime,
        "uptime_seconds": uptime_seconds,
        "last_seen": last_seen,
        "error": ping_result["error"],
        "checked_at": checked_at,
    }
    await _persist(db, ctx, result)
    return result


async def run_ping(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    device: CpeDevice | None = None,
    subscription: Subscription | None = None,
) -> dict:
    """Trigger a ping against the CPE's assigned IP."""
    ctx = await _load_context(
        db, organization_id, device=device, subscription=subscription
    )
    checked_at = _now()
    base = {
        "target": ctx.assigned_ip,
        "latency_ms": None,
        "packet_loss_pct": None,
        "packets_sent": None,
        "packets_received": None,
        "checked_at": checked_at,
    }

    if ctx.router is None:
        return {"success": False, "error": "No router is assigned to this CPE", **base}
    if not ctx.assigned_ip:
        return {"success": False, "error": "No assigned IP address for this CPE", **base}

    backend, error = _build_backend(ctx.router)
    if backend is None:
        return {"success": False, "error": error or "Router is not usable", **base}

    raw_ping = await backend.ping(ctx.assigned_ip)
    if not raw_ping.get("success"):
        return {
            "success": False,
            "error": raw_ping.get("error") or "Router unreachable",
            **base,
        }

    parsed = parse_ping_summary(raw_ping.get("summary"))
    base.update(parsed)
    return {"success": True, "error": None, **base}
