"""Tests for automatic hotspot device authorization after voucher activation.

The MikroTik backend is always mocked so the suite needs no network access.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.v1.hotspot import public_connect_device
from app.models.hotspot import HotspotVoucher
from app.models.organization import Organization
from app.models.router import Router
from app.models.settings import OrgSettings
from app.schemas.hotspot import HotspotConnectRequest
from app.services import hotspot_service
from app.services.hotspot_service import expire_overdue_vouchers
from app.utils.security import encrypt_secret

MAC = "AA:BB:CC:DD:EE:FF"
IP = "10.10.0.42"


class FakeMikroTikBackend:
    added: list[dict] = []
    removed: list[dict] = []
    kicked: list[str] = []
    add_result: dict = {"success": True}
    remove_result: dict = {"success": True}

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password

    async def add_hotspot_binding(self, mac, ip=None, comment=None):
        self.added.append(
            {
                "mac": mac,
                "ip": ip,
                "comment": comment,
                "host": self.host,
                "port": self.port,
                "username": self.username,
                "password": self.password,
            }
        )
        return self.add_result

    async def remove_hotspot_binding(self, mac, comment=None):
        self.removed.append(
            {
                "mac": mac,
                "comment": comment,
                "host": self.host,
                "port": self.port,
            }
        )
        return self.remove_result

    async def kick_hotspot_active(self, mac):
        self.kicked.append(mac)
        return {"success": True, "kicked": 1}


@pytest.fixture
def fake_routeros(monkeypatch):
    FakeMikroTikBackend.added = []
    FakeMikroTikBackend.removed = []
    FakeMikroTikBackend.kicked = []
    FakeMikroTikBackend.add_result = {"success": True}
    FakeMikroTikBackend.remove_result = {"success": True}
    monkeypatch.setattr(hotspot_service, "MikroTikBackend", FakeMikroTikBackend)
    return FakeMikroTikBackend


async def _seed_org(db_session, name="Hotspot ISP") -> uuid.UUID:
    org_id = uuid.uuid4()
    db_session.add(Organization(id=org_id, name=name))
    await db_session.commit()
    return org_id


async def _seed_router(
    db_session,
    org_id,
    *,
    name="Hotspot Router",
    ip_address="192.0.2.10",
    router_type="mikrotik_routeros",
    is_active=True,
    password="router-pass",
) -> Router:
    router = Router(
        organization_id=org_id,
        name=name,
        ip_address=ip_address,
        api_port=8728,
        username="admin",
        password_encrypted=encrypt_secret(password),
        type=router_type,
        is_active=is_active,
    )
    db_session.add(router)
    await db_session.commit()
    await db_session.refresh(router)
    return router


async def _seed_voucher(
    db_session,
    org_id,
    *,
    status="unused",
    time_limit_minutes=60,
    expires_at=None,
    authorized_mac=None,
    authorized_ip=None,
    router_id=None,
) -> HotspotVoucher:
    voucher = HotspotVoucher(
        organization_id=org_id,
        code=f"HS-{uuid.uuid4().hex[:10].upper()}",
        plan_name="Hourly",
        price=20,
        status=status,
        time_limit_minutes=time_limit_minutes,
        expires_at=expires_at,
        authorized_mac=authorized_mac,
        authorized_ip=authorized_ip,
        router_id=router_id,
    )
    db_session.add(voucher)
    await db_session.commit()
    await db_session.refresh(voucher)
    return voucher


async def _set_hotspot_config(db_session, org_id, hotspot: dict) -> None:
    db_session.add(OrgSettings(organization_id=org_id, config={"hotspot": hotspot}))
    await db_session.commit()


async def _get_voucher(db_session, voucher_id) -> HotspotVoucher:
    return (
        await db_session.execute(
            select(HotspotVoucher).where(HotspotVoucher.id == voucher_id)
        )
    ).scalar_one()


@pytest.mark.asyncio
async def test_connect_activates_and_authorizes_with_mac(db_session, fake_routeros):
    org_id = await _seed_org(db_session)
    router = await _seed_router(db_session, org_id)
    voucher = await _seed_voucher(db_session, org_id, time_limit_minutes=60)

    response = await public_connect_device(
        HotspotConnectRequest(code=voucher.code.lower(), mac=MAC, ip=IP),
        db_session,
    )

    assert response["status"] == "active"
    assert response["online"] is True
    assert response["authorized"] is True
    assert response["code"] == voucher.code
    assert response["expires_at"] is not None
    assert response["voucher"]["authorized_mac"] == MAC
    assert response["voucher"]["authorized_ip"] == IP
    assert response["voucher"]["router_id"] == str(router.id)

    assert fake_routeros.added == [
        {
            "mac": MAC,
            "ip": IP,
            "comment": f"hotspot:{voucher.code}",
            "host": router.ip_address,
            "port": router.api_port,
            "username": router.username,
            "password": "router-pass",
        }
    ]
    assert fake_routeros.kicked == [MAC]

    stored = await _get_voucher(db_session, voucher.id)
    assert stored.status == "active"
    assert stored.authorized_mac == MAC
    assert stored.authorized_ip == IP
    assert stored.router_id == router.id


@pytest.mark.asyncio
async def test_connect_without_mac_activates_but_stays_offline(
    db_session, fake_routeros
):
    org_id = await _seed_org(db_session)
    await _seed_router(db_session, org_id)
    voucher = await _seed_voucher(db_session, org_id)

    response = await public_connect_device(
        HotspotConnectRequest(code=voucher.code), db_session
    )

    assert response["status"] == "active"
    assert response["online"] is False
    assert response["authorized"] is False
    assert fake_routeros.added == []

    stored = await _get_voucher(db_session, voucher.id)
    assert stored.status == "active"
    assert stored.authorized_mac is None


@pytest.mark.asyncio
async def test_connect_without_configured_router_stays_offline(
    db_session, fake_routeros
):
    org_id = await _seed_org(db_session)
    voucher = await _seed_voucher(db_session, org_id)

    response = await public_connect_device(
        HotspotConnectRequest(code=voucher.code, mac=MAC, ip=IP), db_session
    )

    assert response["status"] == "active"
    assert response["online"] is False
    assert response["authorized"] is False
    assert "no hotspot router" in response["message"].lower()
    assert fake_routeros.added == []

    stored = await _get_voucher(db_session, voucher.id)
    assert stored.authorized_mac is None


@pytest.mark.asyncio
async def test_router_failure_does_not_fail_activation(db_session, fake_routeros):
    org_id = await _seed_org(db_session)
    await _seed_router(db_session, org_id)
    voucher = await _seed_voucher(db_session, org_id)
    fake_routeros.add_result = {"success": False, "error": "connection timed out"}

    response = await public_connect_device(
        HotspotConnectRequest(code=voucher.code, mac=MAC, ip=IP), db_session
    )

    assert response["status"] == "active"
    assert response["online"] is False
    assert response["authorized"] is False
    assert "router" in response["message"].lower()

    stored = await _get_voucher(db_session, voucher.id)
    assert stored.status == "active"
    assert stored.authorized_mac is None
    assert stored.router_id is None


@pytest.mark.asyncio
async def test_connect_rejects_revoked_used_and_expired(
    db_session, fake_routeros
):
    org_id = await _seed_org(db_session)
    await _seed_router(db_session, org_id)

    for status in ("revoked", "used", "expired"):
        voucher = await _seed_voucher(db_session, org_id, status=status)
        with pytest.raises(HTTPException) as exc_info:
            await public_connect_device(
                HotspotConnectRequest(code=voucher.code, mac=MAC), db_session
            )
        assert exc_info.value.status_code == 400

    assert fake_routeros.added == []


@pytest.mark.asyncio
async def test_connect_unknown_code_returns_404(db_session, fake_routeros):
    await _seed_org(db_session)

    with pytest.raises(HTTPException) as exc_info:
        await public_connect_device(
            HotspotConnectRequest(code="NOPE-NOPE", mac=MAC), db_session
        )

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_expiry_removes_binding_and_clears_fields(
    db_session, fake_routeros
):
    org_id = await _seed_org(db_session)
    router = await _seed_router(db_session, org_id)
    voucher = await _seed_voucher(
        db_session,
        org_id,
        status="active",
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        authorized_mac=MAC,
        authorized_ip=IP,
        router_id=router.id,
    )

    expired = await expire_overdue_vouchers(db_session)

    assert expired == 1
    assert fake_routeros.removed == [
        {
            "mac": MAC,
            "comment": f"hotspot:{voucher.code}",
            "host": router.ip_address,
            "port": router.api_port,
        }
    ]

    stored = await _get_voucher(db_session, voucher.id)
    assert stored.status == "expired"
    assert stored.authorized_mac is None
    assert stored.authorized_ip is None
    assert stored.router_id is None


@pytest.mark.asyncio
async def test_revoke_active_voucher_removes_binding(db_session, fake_routeros):
    org_id = await _seed_org(db_session)
    router = await _seed_router(db_session, org_id)
    voucher = await _seed_voucher(
        db_session,
        org_id,
        status="active",
        authorized_mac=MAC,
        authorized_ip=IP,
        router_id=router.id,
    )

    await hotspot_service.revoke_voucher(db_session, voucher)

    assert fake_routeros.removed and fake_routeros.removed[0]["mac"] == MAC
    stored = await _get_voucher(db_session, voucher.id)
    assert stored.status == "revoked"
    assert stored.authorized_mac is None
    assert stored.router_id is None


@pytest.mark.asyncio
async def test_configured_router_id_takes_precedence(db_session, fake_routeros):
    org_id = await _seed_org(db_session)
    await _seed_router(db_session, org_id, name="Fallback", ip_address="192.0.2.10")
    selected = await _seed_router(
        db_session, org_id, name="Configured", ip_address="192.0.2.99"
    )
    await _set_hotspot_config(db_session, org_id, {"router_id": str(selected.id)})
    voucher = await _seed_voucher(db_session, org_id)

    response = await public_connect_device(
        HotspotConnectRequest(code=voucher.code, mac=MAC, ip=IP), db_session
    )

    assert response["online"] is True
    assert fake_routeros.added[0]["host"] == "192.0.2.99"


@pytest.mark.asyncio
async def test_fallback_uses_first_active_mikrotik(db_session, fake_routeros):
    org_id = await _seed_org(db_session)
    await _seed_router(
        db_session,
        org_id,
        name="Inactive",
        ip_address="192.0.2.1",
        is_active=False,
    )
    await _seed_router(
        db_session,
        org_id,
        name="Radius",
        ip_address="192.0.2.2",
        router_type="freeradius",
    )
    active = await _seed_router(
        db_session, org_id, name="Active", ip_address="192.0.2.3"
    )
    voucher = await _seed_voucher(db_session, org_id)

    response = await public_connect_device(
        HotspotConnectRequest(code=voucher.code, mac=MAC, ip=IP), db_session
    )

    assert response["online"] is True
    assert fake_routeros.added[0]["host"] == active.ip_address
