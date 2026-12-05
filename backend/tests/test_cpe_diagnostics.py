"""Tests for live CPE diagnostics.

Router calls are always mocked through ``_build_backend`` so the suite needs
no network access.  The online/offline/unavailable handling and the API
response contracts are what is being exercised here.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app.api.v1.cpe import get_cpe_diagnostics, ping_cpe_device
from app.api.v1.subscriptions import get_subscription_diagnostics
from app.models.cpe_device import CpeDevice
from app.models.customer import Customer
from app.models.ipam import IpAssignment
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.router import Router
from app.models.subscription import Subscription
from app.models.user import User
from app.schemas.cpe_diagnostics import CpeDiagnosticsRead, CpePingRead
from app.services import cpe_diagnostics_service


class FakeBackend:
    def __init__(self, state: dict, ping: dict):
        self.state = state
        self.ping_payload = ping
        self.pinged: list[str] = []

    async def collect_state(self) -> dict:
        return self.state

    async def ping(self, address: str, count: int = 4) -> dict:
        self.pinged.append(address)
        return self.ping_payload


class Seed:
    def __init__(self):
        self.org = None
        self.user = None
        self.customer = None
        self.plan = None
        self.router = None
        self.subscription = None
        self.device = None


def _online_state():
    return {
        "success": True,
        "ppp_active": [
            {
                "name": "ISP-ABC123",
                "address": "10.10.0.10",
                "uptime": "2h3m4s",
                "caller-id": "AA:BB:CC:DD:EE:FF",
            }
        ],
        "dhcp_leases": [],
        "hotspot_active": [],
        "error": None,
    }


def _empty_state():
    return {
        "success": True,
        "ppp_active": [],
        "dhcp_leases": [],
        "hotspot_active": [],
        "error": None,
    }


def _good_ping():
    return {
        "success": True,
        "summary": {
            "sent": "4",
            "received": "4",
            "packet-loss": "0%",
            "avg-rtt": "8ms",
            "min-rtt": "5ms",
            "max-rtt": "12ms",
        },
    }


async def _seed(db_session, *, with_router=True, with_assignment=True) -> Seed:
    seed = Seed()
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    seed.org = Organization(id=org_id, name="Test ISP")
    seed.user = User(
        id=user_id,
        email=f"admin-{user_id}@example.com",
        hashed_password="x",
        role="admin",
        is_active=True,
        is_superuser=False,
        is_verified=True,
        organization_id=org_id,
    )
    seed.customer = Customer(
        id=uuid.uuid4(),
        organization_id=org_id,
        first_name="Jane",
        last_name="Doe",
        phone="0712345678",
    )
    seed.plan = Plan(
        id=uuid.uuid4(),
        organization_id=org_id,
        name="Fiber 20",
        type="fiber",
        download_speed_mbps=20,
        upload_speed_mbps=20,
        price=3500,
        setup_fee=0,
        billing_cycle="monthly",
    )
    if with_router:
        seed.router = Router(
            id=uuid.uuid4(),
            organization_id=org_id,
            name="Edge Router",
            ip_address="198.51.100.7",
            api_port=8728,
            username="api",
            password_encrypted="encrypted",
            type="mikrotik_routeros",
            is_active=True,
        )
    seed.subscription = Subscription(
        id=uuid.uuid4(),
        organization_id=org_id,
        customer_id=seed.customer.id,
        plan_id=seed.plan.id,
        router_id=seed.router.id if seed.router else None,
        status="active",
        provisioned=True,
        provisioned_username="ISP-ABC123",
        next_billing_date=date.today() + timedelta(days=30),
    )
    seed.device = CpeDevice(
        id=uuid.uuid4(),
        organization_id=org_id,
        customer_id=seed.customer.id,
        subscription_id=seed.subscription.id,
        serial_number=f"SN-{uuid.uuid4().hex[:8]}",
        model="RB750",
        manufacturer="MikroTik",
        device_type="router",
        status="assigned",
    )

    for obj in (seed.org, seed.user, seed.customer, seed.plan):
        db_session.add(obj)
    if seed.router:
        db_session.add(seed.router)
    db_session.add(seed.subscription)
    db_session.add(seed.device)

    if with_assignment:
        db_session.add(
            IpAssignment(
                id=uuid.uuid4(),
                organization_id=org_id,
                pool_id=uuid.uuid4(),
                ip_address="10.10.0.10",
                mac_address="AA:BB:CC:DD:EE:FF",
                status="allocated",
                customer_id=seed.customer.id,
                subscription_id=seed.subscription.id,
                cpe_device_id=seed.device.id,
            )
        )

    await db_session.commit()
    return seed


def test_parse_duration_and_ping_summary():
    assert cpe_diagnostics_service.parse_duration_seconds("1w2d3h4m5s") == (
        604800 + 2 * 86400 + 3 * 3600 + 4 * 60 + 5
    )
    assert cpe_diagnostics_service.parse_duration_seconds("") is None
    assert cpe_diagnostics_service.parse_duration_seconds(None) is None

    parsed = cpe_diagnostics_service.parse_ping_summary(
        {"sent": "4", "received": "3", "packet-loss": "25%", "avg-rtt": "12.5ms"}
    )
    assert parsed == {
        "latency_ms": 12.5,
        "packet_loss_pct": 25.0,
        "packets_sent": 4,
        "packets_received": 3,
    }

    computed = cpe_diagnostics_service.parse_ping_summary(
        {"sent": "4", "received": "1"}
    )
    assert computed["packet_loss_pct"] == 75.0


@pytest.mark.asyncio
async def test_online_diagnostics_uses_ppp_active(db_session, monkeypatch):
    seed = await _seed(db_session)
    backend = FakeBackend(_online_state(), _good_ping())
    monkeypatch.setattr(
        cpe_diagnostics_service, "_build_backend", lambda router: (backend, None)
    )

    result = await cpe_diagnostics_service.run_diagnostics(
        db_session, seed.org.id, device=seed.device
    )

    assert result["status"] == "online"
    assert result["available"] is True
    assert result["online"] is True
    assert result["connection_type"] == "ppp"
    assert result["assigned_ip"] == "10.10.0.10"
    assert result["mac_address"].lower() == "aa:bb:cc:dd:ee:ff"
    assert result["latency_ms"] == 8.0
    assert result["packet_loss_pct"] == 0.0
    assert result["uptime"] == "2h3m4s"
    assert result["uptime_seconds"] == 2 * 3600 + 3 * 60 + 4
    assert result["last_seen"] is not None
    assert backend.pinged == ["10.10.0.10"]

    persisted = await db_session.get(CpeDevice, seed.device.id)
    assert persisted.last_online is True
    assert persisted.last_latency_ms == 8.0
    assert persisted.last_seen is not None


@pytest.mark.asyncio
async def test_offline_diagnostics_reports_last_seen(db_session, monkeypatch):
    seed = await _seed(db_session)
    previous = datetime.now(timezone.utc) - timedelta(hours=2)
    seed.device.last_seen = previous
    seed.device.last_online = True
    await db_session.commit()

    backend = FakeBackend(
        _empty_state(),
        {
            "success": True,
            "summary": {"sent": "4", "received": "0", "packet-loss": "100%"},
        },
    )
    monkeypatch.setattr(
        cpe_diagnostics_service, "_build_backend", lambda router: (backend, None)
    )

    result = await cpe_diagnostics_service.run_diagnostics(
        db_session, seed.org.id, device=seed.device
    )

    assert result["status"] == "offline"
    assert result["online"] is False
    assert result["connection_type"] is None
    assert result["latency_ms"] is None
    assert result["packet_loss_pct"] == 100.0
    assert result["last_seen"] is not None

    persisted = await db_session.get(CpeDevice, seed.device.id)
    assert persisted.last_online is False


@pytest.mark.asyncio
async def test_unreachable_router_degrades_to_unavailable(db_session, monkeypatch):
    seed = await _seed(db_session)
    backend = FakeBackend(
        {
            "success": False,
            "error": "connection timed out",
            "ppp_active": [],
            "dhcp_leases": [],
            "hotspot_active": [],
        },
        _good_ping(),
    )
    monkeypatch.setattr(
        cpe_diagnostics_service, "_build_backend", lambda router: (backend, None)
    )

    result = await cpe_diagnostics_service.run_diagnostics(
        db_session, seed.org.id, device=seed.device
    )

    assert result["status"] == "unavailable"
    assert result["available"] is False
    assert result["online"] is None
    assert "unreachable" in result["error"].lower()

    persisted = await db_session.get(CpeDevice, seed.device.id)
    assert persisted.last_online is False


@pytest.mark.asyncio
async def test_missing_router_returns_unavailable(db_session, monkeypatch):
    seed = await _seed(db_session, with_router=False)

    def _fail(router):  # pragma: no cover - must not be called
        raise AssertionError("backend should not be built without a router")

    monkeypatch.setattr(cpe_diagnostics_service, "_build_backend", _fail)

    result = await cpe_diagnostics_service.run_diagnostics(
        db_session, seed.org.id, device=seed.device
    )

    assert result["status"] == "unavailable"
    assert result["available"] is False
    assert "no router" in result["error"].lower()


@pytest.mark.asyncio
async def test_missing_router_credentials_returns_unavailable(db_session):
    seed = await _seed(db_session)
    seed.router.username = ""
    await db_session.commit()

    result = await cpe_diagnostics_service.run_diagnostics(
        db_session, seed.org.id, device=seed.device
    )

    assert result["status"] == "unavailable"
    assert "credentials" in result["error"].lower()


@pytest.mark.asyncio
async def test_cpe_diagnostics_api_response_shape(db_session, monkeypatch):
    seed = await _seed(db_session)
    backend = FakeBackend(_online_state(), _good_ping())
    monkeypatch.setattr(
        cpe_diagnostics_service, "_build_backend", lambda router: (backend, None)
    )

    payload = await get_cpe_diagnostics(seed.device.id, db_session, seed.user)
    model = CpeDiagnosticsRead.model_validate(payload)

    assert model.device_id == seed.device.id
    assert model.subscription_id == seed.subscription.id
    assert model.router_name == "Edge Router"
    assert model.status == "online"
    assert model.latency_ms == 8.0
    assert model.uptime_seconds == 7384


@pytest.mark.asyncio
async def test_ping_api_response_shape(db_session, monkeypatch):
    seed = await _seed(db_session)
    backend = FakeBackend(_online_state(), _good_ping())
    monkeypatch.setattr(
        cpe_diagnostics_service, "_build_backend", lambda router: (backend, None)
    )

    payload = await ping_cpe_device(seed.device.id, db_session, seed.user)
    model = CpePingRead.model_validate(payload)

    assert model.success is True
    assert model.target == "10.10.0.10"
    assert model.latency_ms == 8.0
    assert model.packet_loss_pct == 0.0
    assert model.packets_sent == 4
    assert model.packets_received == 4


@pytest.mark.asyncio
async def test_subscription_diagnostics_api_response_shape(db_session, monkeypatch):
    seed = await _seed(db_session)
    backend = FakeBackend(_online_state(), _good_ping())
    monkeypatch.setattr(
        cpe_diagnostics_service, "_build_backend", lambda router: (backend, None)
    )

    payload = await get_subscription_diagnostics(
        seed.subscription.id, db_session, seed.user
    )
    model = CpeDiagnosticsRead.model_validate(payload)

    assert model.subscription_id == seed.subscription.id
    assert model.device_id == seed.device.id
    assert model.status == "online"
