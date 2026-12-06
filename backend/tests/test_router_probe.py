"""Tests for ad-hoc router probes, TLS support and router health tracking.

The MikroTik/librouteros layer is always mocked so the suite needs no network
access.
"""

import uuid
from datetime import date, timedelta

import pytest

from app.api.v1 import routers as routers_api
from app.api.v1.routers import probe_router
from app.api.v1.routers import test_router_connection as api_test_router_connection
from app.models.organization import Organization
from app.models.router import Router
from app.models.subscription import Subscription
from app.models.user import User
from app.provisioning import routeros as routeros_module
from app.provisioning.routeros import MikroTikBackend
from app.schemas.router import RouterProbeRequest
from app.services.provisioning_service import (
    _get_backends_for_sub,
    _persist_health_for_sub,
)
from app.utils.security import encrypt_secret


class _FakeBackend:
    """Configurable stand-in for :class:`MikroTikBackend`."""

    results: list[dict] = []
    calls: list[dict] = []

    def __init__(
        self,
        host=None,
        port=None,
        username=None,
        password=None,
        use_tls=False,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.use_tls = use_tls
        type(self).calls.append(
            {
                "host": host,
                "port": port,
                "username": username,
                "password": password,
                "use_tls": use_tls,
            }
        )

    async def test_connection(self) -> dict:
        index = min(len(type(self).calls) - 1, len(type(self).results) - 1)
        return type(self).results[index]


def _install_fake_backend(monkeypatch, results: list[dict]) -> list[dict]:
    _FakeBackend.calls = []
    _FakeBackend.results = results
    monkeypatch.setattr(routers_api, "MikroTikBackend", _FakeBackend)
    return _FakeBackend.calls


SUCCESS_RESULT = {
    "success": True,
    "message": "Successfully connected to MikroTik router (Edge-RB5009)",
    "details": {
        "identity": "Edge-RB5009",
        "version": "7.15.2",
        "board_name": "RB5009UG+S+",
        "services": {
            "hotspot": False,
            "ppp": True,
            "dhcp": True,
            "wireless": False,
        },
    },
}


async def _seed_admin(db_session, name="Probe ISP"):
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


def _probe_request(**overrides) -> RouterProbeRequest:
    data = {
        "host": "192.0.2.10",
        "username": "admin",
        "password": "secret",
    }
    data.update(overrides)
    return RouterProbeRequest(**data)


# ---------------------------------------------------------------------------
# Ad-hoc probe endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_probe_success_returns_identity_and_services(monkeypatch):
    calls = _install_fake_backend(monkeypatch, [SUCCESS_RESULT])

    response = await probe_router(_probe_request(), user=object())

    assert response.success is True
    assert response.diagnostics is None
    assert response.details == {
        "host": "192.0.2.10",
        "port": 8728,
        "use_tls": False,
        "identity": "Edge-RB5009",
        "version": "7.15.2",
        "board_name": "RB5009UG+S+",
        "services": {
            "hotspot": False,
            "ppp": True,
            "dhcp": True,
            "wireless": False,
        },
    }
    assert calls[0]["host"] == "192.0.2.10"
    assert calls[0]["username"] == "admin"
    assert calls[0]["password"] == "secret"


@pytest.mark.asyncio
async def test_probe_auth_failure_maps_to_auth_failed(monkeypatch):
    _install_fake_backend(
        monkeypatch,
        [
            {
                "success": False,
                "message": "Connection failed: login failed: invalid user name or password",
                "error": "login failed: invalid user name or password",
            }
        ],
    )

    response = await probe_router(_probe_request(), user=object())

    assert response.success is False
    assert response.details is None
    assert response.diagnostics["code"] == "auth_failed"
    assert "username/password" in response.diagnostics["hint"].lower()


@pytest.mark.asyncio
async def test_probe_timeout_maps_to_timeout(monkeypatch):
    _install_fake_backend(
        monkeypatch,
        [
            {
                "success": False,
                "message": "Connection failed: timed out",
                "error": "[Errno 110] Connection timed out",
            }
        ],
    )

    response = await probe_router(
        _probe_request(port=8728, use_tls=False), user=object()
    )

    assert response.success is False
    assert response.diagnostics["code"] == "timeout"
    assert "firewall" in response.diagnostics["hint"].lower()


@pytest.mark.asyncio
async def test_probe_refused_maps_to_refused(monkeypatch):
    _install_fake_backend(
        monkeypatch,
        [
            {
                "success": False,
                "message": "Connection failed: [Errno 111] Connection refused",
                "error": "[Errno 111] Connection refused",
            }
        ],
    )

    response = await probe_router(
        _probe_request(port=8728, use_tls=False), user=object()
    )

    assert response.success is False
    assert response.diagnostics["code"] == "refused"
    assert "/ip service enable api" in response.diagnostics["hint"]


@pytest.mark.asyncio
async def test_probe_falls_back_from_plain_to_tls(monkeypatch):
    calls = _install_fake_backend(
        monkeypatch,
        [
            {
                "success": False,
                "message": "Connection failed: [Errno 111] Connection refused",
                "error": "connection refused",
            },
            SUCCESS_RESULT,
        ],
    )

    response = await probe_router(_probe_request(), user=object())

    assert response.success is True
    assert [(c["port"], c["use_tls"]) for c in calls] == [
        (8728, False),
        (8729, True),
    ]
    assert response.details["port"] == 8729
    assert response.details["use_tls"] is True


@pytest.mark.asyncio
async def test_probe_explicit_port_and_tls_pass_through(monkeypatch):
    calls = _install_fake_backend(monkeypatch, [SUCCESS_RESULT])

    response = await probe_router(
        _probe_request(port=8729, use_tls=True), user=object()
    )

    assert response.success is True
    assert len(calls) == 1
    assert calls[0]["port"] == 8729
    assert calls[0]["use_tls"] is True


@pytest.mark.parametrize(
    "error_text, expected",
    [
        ("[SSL: WRONG_VERSION_NUMBER] wrong version number", "tls_error"),
        ("certificate verify failed", "tls_error"),
        ("something unexpected", "unknown"),
        ("Authentication failed", "auth_failed"),
    ],
)
def test_error_classification(error_text, expected):
    assert routers_api._classify_connection_error(error_text) == expected


# ---------------------------------------------------------------------------
# MikroTikBackend TLS and connection details
# ---------------------------------------------------------------------------


class _FakeApi:
    def __init__(self, rows: dict):
        self.rows = rows
        self.closed = False

    def __call__(self, path, **kwargs):
        if path in self.rows:
            return list(self.rows[path])
        raise RuntimeError("no such command")

    def close(self):
        self.closed = True


@pytest.mark.asyncio
async def test_backend_test_connection_reads_resource_and_services(monkeypatch):
    api = _FakeApi(
        {
            "/system/identity/print": [{"name": "Edge-RB5009"}],
            "/system/resource/print": [
                {
                    "version": "7.15.2",
                    "board-name": "RB5009UG+S+",
                    "uptime": "1h2m3s",
                }
            ],
            "/ppp/secret/print": [{"name": "user1"}],
            "/ip/dhcp-server/print": [{"name": "dhcp1"}],
            "/interface/wireless/print": [],
        }
    )
    backend = MikroTikBackend(
        host="192.0.2.10", port=8728, username="admin", password="secret"
    )
    monkeypatch.setattr(backend, "_get_connection", lambda: api)

    result = await backend.test_connection()

    assert result["success"] is True
    assert result["details"]["identity"] == "Edge-RB5009"
    assert result["details"]["version"] == "7.15.2"
    assert result["details"]["board_name"] == "RB5009UG+S+"
    assert result["details"]["services"] == {
        "hotspot": False,
        "ppp": True,
        "dhcp": True,
        "wireless": True,
    }
    assert api.closed is True


def test_backend_passes_ssl_wrapper_only_for_tls(monkeypatch):
    captured: dict = {}

    def fake_connect(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(routeros_module, "connect", fake_connect)

    MikroTikBackend(
        host="192.0.2.10", port=8729, username="admin", password="secret", use_tls=True
    )._get_connection()
    assert captured["port"] == 8729
    assert callable(captured["ssl_wrapper"])

    captured.clear()
    MikroTikBackend(
        host="192.0.2.10", port=8728, username="admin", password="secret"
    )._get_connection()
    assert captured["ssl_wrapper"] is None


# ---------------------------------------------------------------------------
# Per-router backend selection and health persistence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_real_backend_selected_for_real_router_row(db_session):
    admin, org_id = await _seed_admin(db_session)
    router = Router(
        organization_id=org_id,
        name="Edge Router",
        ip_address="198.51.100.7",
        api_port=8729,
        username="api",
        password_encrypted=encrypt_secret("api-pass"),
        type="mikrotik_routeros",
        is_active=True,
        use_tls=True,
    )
    db_session.add(router)
    await db_session.commit()

    sub = Subscription(
        organization_id=org_id,
        customer_id=uuid.uuid4(),
        plan_id=uuid.uuid4(),
        router_id=router.id,
        status="active",
        next_billing_date=date.today() + timedelta(days=30),
    )

    backends = await _get_backends_for_sub(db_session, sub)

    assert len(backends) == 1
    backend = backends[0]
    assert isinstance(backend, MikroTikBackend)
    assert backend.host == "198.51.100.7"
    assert backend.port == 8729
    assert backend.username == "api"
    assert backend.password == "api-pass"
    assert backend.use_tls is True


@pytest.mark.asyncio
async def test_provisioning_attempt_persists_router_health(db_session):
    admin, org_id = await _seed_admin(db_session)
    router = Router(
        organization_id=org_id,
        name="Edge Router",
        ip_address="198.51.100.7",
        api_port=8728,
        username="api",
        password_encrypted=encrypt_secret("api-pass"),
        type="mikrotik_routeros",
        is_active=True,
    )
    db_session.add(router)
    await db_session.commit()
    sub = Subscription(
        organization_id=org_id,
        customer_id=uuid.uuid4(),
        plan_id=uuid.uuid4(),
        router_id=router.id,
        status="active",
        next_billing_date=date.today() + timedelta(days=30),
    )

    await _persist_health_for_sub(
        db_session, sub, [{"backend": "routeros", "result": {"success": True}}]
    )

    persisted = await db_session.get(Router, router.id)
    assert persisted.last_status == "online"
    assert persisted.last_seen_at is not None
    assert persisted.last_error is None


@pytest.mark.asyncio
async def test_test_connection_persists_online_health(db_session, monkeypatch):
    admin, org_id = await _seed_admin(db_session)
    calls = _install_fake_backend(monkeypatch, [SUCCESS_RESULT])
    router = Router(
        organization_id=org_id,
        name="Edge Router",
        ip_address="198.51.100.7",
        api_port=8729,
        username="api",
        password_encrypted=encrypt_secret("api-pass"),
        type="mikrotik_routeros",
        is_active=True,
        use_tls=True,
    )
    db_session.add(router)
    await db_session.commit()

    response = await api_test_router_connection(router.id, db_session, admin)

    assert response.success is True
    assert calls[0]["use_tls"] is True
    persisted = await db_session.get(Router, router.id)
    assert persisted.last_status == "online"
    assert persisted.last_seen_at is not None
    assert persisted.last_error is None


@pytest.mark.asyncio
async def test_test_connection_persists_offline_health(db_session, monkeypatch):
    admin, org_id = await _seed_admin(db_session)
    _install_fake_backend(
        monkeypatch,
        [
            {
                "success": False,
                "message": "Connection failed: timed out",
                "error": "timed out",
            }
        ],
    )
    router = Router(
        organization_id=org_id,
        name="Edge Router",
        ip_address="198.51.100.7",
        api_port=8728,
        username="api",
        password_encrypted=encrypt_secret("api-pass"),
        type="mikrotik_routeros",
        is_active=True,
    )
    db_session.add(router)
    await db_session.commit()

    response = await api_test_router_connection(router.id, db_session, admin)

    assert response.success is False
    persisted = await db_session.get(Router, router.id)
    assert persisted.last_status == "offline"
    assert persisted.last_seen_at is None
    assert "timed out" in persisted.last_error
