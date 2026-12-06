"""Tests for generic (monitor-only) router support.

The HTTP and TCP layers are always mocked so the suite needs no network access.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select

from app.api.v1.routers import (
    _classify_generic_error,
    probe_router,
    test_router_connection as api_test_router_connection,
)
from app.models.customer import Customer
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.provisioning_log import ProvisioningLog
from app.models.router import Router
from app.models.settings import OrgSettings
from app.models.subscription import Subscription
from app.models.user import User
from app.provisioning import generic as generic_module
from app.schemas.router import RouterProbeRequest, RouterRead, capabilities_for_type
from app.services import auto_provisioning
from app.services.provisioning_service import (
    _get_backends_for_sub,
    provision_subscription,
)
from app.utils.security import encrypt_secret

MIKROTIK_CAPABILITIES = [
    "provision",
    "suspend",
    "restore",
    "speed",
    "deprovision",
    "ping",
    "diagnostics",
    "bootstrap",
]
FREERADIUS_CAPABILITIES = [
    "provision",
    "suspend",
    "restore",
    "speed",
    "deprovision",
]


# ---------------------------------------------------------------------------
# Capabilities
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "router_type, expected",
    [
        ("mikrotik_routeros", MIKROTIK_CAPABILITIES),
        ("freeradius", FREERADIUS_CAPABILITIES),
        ("generic", ["health"]),
        ("generic_http", ["health"]),
        ("totally_unknown", ["health"]),
        (None, ["health"]),
    ],
)
def test_capabilities_for_type(router_type, expected):
    assert capabilities_for_type(router_type) == expected


def test_router_read_exposes_health_only_for_generic():
    now = datetime.now(timezone.utc)
    read = RouterRead(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        name="ONT",
        ip_address="192.168.100.1",
        api_port=80,
        username="admin",
        type="generic",
        created_at=now,
        updated_at=now,
    )
    assert read.capabilities == ["health"]


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class _FakeResponse:
    def __init__(self, status_code=200, text="", headers=None):
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}


def _patch_http(monkeypatch, *, response=None, exc=None):
    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc_info):
            return False

        async def get(self, url, auth=None):
            if exc is not None:
                raise exc
            return response

    monkeypatch.setattr(generic_module.httpx, "AsyncClient", _FakeClient)


def _patch_tcp(monkeypatch, *, reachable=False):
    def fake_connect(host, port, timeout=3.0):
        if not reachable:
            raise OSError("connection refused")
        return True

    monkeypatch.setattr(
        generic_module.GenericHttpBackend,
        "_tcp_connect",
        staticmethod(fake_connect),
    )


def _probe_request(**overrides) -> RouterProbeRequest:
    data = {
        "host": "192.168.100.1",
        "username": "admin",
        "password": "admin",
        "type": "generic",
    }
    data.update(overrides)
    return RouterProbeRequest(**data)


async def _seed_admin(db_session, name="Generic ISP"):
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    db_session.add(Organization(id=org_id, name=name))
    user = User(
        id=user_id,
        email=f"admin-{user_id}@example.com",
        hashed_password="x",
        role="admin",
        is_active=True,
        is_superuser=False,
        is_verified=True,
        organization_id=org_id,
    )
    db_session.add(user)
    await db_session.commit()
    return user, org_id


# ---------------------------------------------------------------------------
# Probe
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [200, 401])
async def test_probe_generic_http_response_is_reachable(monkeypatch, status):
    _patch_http(
        monkeypatch,
        response=_FakeResponse(
            status,
            "<html><head><title>ONT Home</title></head></html>",
            {"server": "nginx"},
        ),
    )

    response = await probe_router(_probe_request(), user=object())

    assert response.success is True
    assert response.diagnostics is None
    assert response.details["reachable"] is True
    assert response.details["http_status"] == status
    assert response.details["title"] == "ONT Home"
    assert response.details["server"] == "nginx"
    assert response.details["port"] == 80
    assert response.details["tls"] is False
    assert isinstance(response.details["latency_ms"], int)


@pytest.mark.asyncio
@pytest.mark.parametrize("device_type", ["generic", "generic_http", "totolink_ont"])
async def test_probe_accepts_generic_and_unknown_types(monkeypatch, device_type):
    _patch_http(monkeypatch, response=_FakeResponse(200, "<title>Device</title>"))

    response = await probe_router(
        _probe_request(type=device_type), user=object()
    )

    assert response.success is True
    assert response.details["http_status"] == 200


@pytest.mark.asyncio
async def test_probe_use_tls_defaults_to_443(monkeypatch):
    _patch_http(monkeypatch, response=_FakeResponse(200, "<title>Device</title>"))

    response = await probe_router(
        _probe_request(use_tls=True), user=object()
    )

    assert response.success is True
    assert response.details["port"] == 443
    assert response.details["tls"] is True


@pytest.mark.asyncio
async def test_probe_timeout_maps_to_timeout(monkeypatch):
    _patch_http(monkeypatch, exc=httpx.ConnectTimeout("timed out"))
    _patch_tcp(monkeypatch, reachable=False)

    response = await probe_router(_probe_request(), user=object())

    assert response.success is False
    assert response.diagnostics["code"] == "timeout"
    assert "firewall" in response.diagnostics["hint"].lower()
    assert response.details["reachable"] is False


@pytest.mark.asyncio
async def test_probe_refused_maps_to_refused(monkeypatch):
    _patch_http(monkeypatch, exc=httpx.ConnectError("[Errno 111] Connection refused"))
    _patch_tcp(monkeypatch, reachable=False)

    response = await probe_router(_probe_request(), user=object())

    assert response.success is False
    assert response.diagnostics["code"] == "refused"
    assert "port" in response.diagnostics["hint"].lower()


@pytest.mark.asyncio
async def test_probe_tcp_fallback_marks_reachable(monkeypatch):
    _patch_http(monkeypatch, exc=httpx.ReadTimeout("read timed out"))
    _patch_tcp(monkeypatch, reachable=True)

    response = await probe_router(_probe_request(), user=object())

    assert response.success is True
    assert response.details["reachable"] is True
    assert response.details["latency_ms"] is not None


@pytest.mark.parametrize(
    "error_text, expected",
    [
        ("[Errno -2] Name or service not known", "dns"),
        ("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed", "tls_error"),
        ("[Errno 110] Connection timed out", "timeout"),
        ("[Errno 111] Connection refused", "refused"),
        ("something bizarre", "unknown"),
    ],
)
def test_generic_error_classification(error_text, expected):
    assert _classify_generic_error(error_text) == expected


# ---------------------------------------------------------------------------
# Per-router test-connection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_test_connection_generic_persists_health(db_session, monkeypatch):
    admin, org_id = await _seed_admin(db_session)
    _patch_http(
        monkeypatch,
        response=_FakeResponse(200, "<title>ONT</title>", {"server": "lighttpd"}),
    )
    router = Router(
        organization_id=org_id,
        name="Generic ONT",
        ip_address="192.168.100.1",
        api_port=80,
        username="admin",
        password_encrypted=encrypt_secret("admin"),
        type="generic",
        is_active=True,
    )
    db_session.add(router)
    await db_session.commit()

    response = await api_test_router_connection(router.id, db_session, admin)

    assert response.success is True
    persisted = await db_session.get(Router, router.id)
    assert persisted.last_status == "online"
    assert persisted.last_seen_at is not None
    assert persisted.last_error is None


@pytest.mark.asyncio
async def test_test_connection_generic_persists_offline(db_session, monkeypatch):
    admin, org_id = await _seed_admin(db_session)
    _patch_http(monkeypatch, exc=httpx.ConnectError("[Errno 111] Connection refused"))
    _patch_tcp(monkeypatch, reachable=False)
    router = Router(
        organization_id=org_id,
        name="Generic ONT",
        ip_address="192.168.100.1",
        api_port=80,
        username="admin",
        password_encrypted=encrypt_secret("admin"),
        type="generic",
        is_active=True,
    )
    db_session.add(router)
    await db_session.commit()

    response = await api_test_router_connection(router.id, db_session, admin)

    assert response.success is False
    persisted = await db_session.get(Router, router.id)
    assert persisted.last_status == "offline"
    assert persisted.last_seen_at is None


# ---------------------------------------------------------------------------
# Provisioning guard rails
# ---------------------------------------------------------------------------


async def _seed_subscription(db_session, *, router_type="generic"):
    org_id = uuid.uuid4()
    customer_id = uuid.uuid4()
    plan_id = uuid.uuid4()
    db_session.add(Organization(id=org_id, name="Monitor ISP"))
    db_session.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone="0700000000",
        )
    )
    db_session.add(
        Plan(
            id=plan_id,
            organization_id=org_id,
            name="Fiber 10",
            type="fiber",
            download_speed_mbps=10,
            upload_speed_mbps=10,
            price=1000,
            billing_cycle="monthly",
        )
    )
    router = Router(
        organization_id=org_id,
        name="Generic ONT",
        ip_address="192.168.100.1",
        api_port=80,
        username="admin",
        password_encrypted=encrypt_secret("admin"),
        type=router_type,
        is_active=True,
    )
    db_session.add(router)
    await db_session.commit()
    await db_session.refresh(router)

    sub = Subscription(
        organization_id=org_id,
        customer_id=customer_id,
        plan_id=plan_id,
        router_id=router.id,
        status="active",
        next_billing_date=date.today() + timedelta(days=30),
    )
    db_session.add(sub)
    await db_session.commit()
    await db_session.refresh(sub)
    return org_id, router, sub


@pytest.mark.asyncio
async def test_get_backends_returns_monitor_only_for_generic(db_session):
    _org_id, router, sub = await _seed_subscription(db_session)

    backends = await _get_backends_for_sub(db_session, sub)

    assert len(backends) == 1
    assert backends[0].name == "monitor_only"
    result = await backends[0].provision("u", "p", 10, 10)
    assert result["success"] is False
    assert "supports monitoring only" in result["error"]
    assert "generic" in result["error"]


@pytest.mark.asyncio
async def test_provision_generic_router_fails_clearly_and_logs(db_session):
    org_id, _router, sub = await _seed_subscription(db_session)

    result = await provision_subscription(db_session, sub.id, org_id)

    assert result["success"] is False
    assert "supports monitoring only" in result["error"]
    assert "RADIUS or a supported driver" in result["error"]
    assert result["details"][0]["result"]["success"] is False

    logs = (
        await db_session.execute(
            select(ProvisioningLog).where(
                ProvisioningLog.subscription_id == sub.id,
                ProvisioningLog.action == "provision",
            )
        )
    ).scalars().all()
    assert len(logs) == 1
    assert logs[0].status == "failed"
    assert "monitoring only" in logs[0].error_message


@pytest.mark.asyncio
async def test_auto_provision_skips_generic_router(db_session, monkeypatch):
    org_id, _router, sub = await _seed_subscription(db_session)
    db_session.add(
        OrgSettings(
            organization_id=org_id,
            config={"provisioning": {"auto_provision": True}},
        )
    )
    await db_session.commit()

    calls = []

    async def fake_provision(db, subscription_id, organization_id):
        calls.append(subscription_id)
        return {"success": True}

    monkeypatch.setattr(auto_provisioning, "provision_subscription", fake_provision)

    result = await auto_provisioning.maybe_auto_provision(db_session, sub)

    assert result is None
    assert calls == []
