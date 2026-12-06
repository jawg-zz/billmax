"""Tests for safe, reversible MikroTik router bootstrap.

The librouteros layer is always mocked so the suite never needs a real device.
"""

import uuid

import pytest
from fastapi import HTTPException

from app.api.v1.routers import (
    apply_router_bootstrap,
    preview_router_bootstrap,
    rollback_router_bootstrap,
)
from app.config import settings
from app.models.organization import Organization
from app.models.router import Router
from app.models.user import User
from app.schemas.router import RouterBootstrapApplyRequest
from app.services import router_bootstrap
from app.utils.security import encrypt_secret


class FakeMikroTik:
    """In-memory stand-in for the RouterOS backend."""

    rows: dict[str, list[dict]] = {}
    calls: list[dict] = []
    fail_ports: set[str] = set()
    remove_fail_ids: set[str] = set()
    _next_id = 0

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

    async def list_entries(self, path):
        return [dict(row) for row in type(self).rows.get(path, [])]

    async def add_entry(self, path, **attrs):
        if str(attrs.get("dst-port")) in type(self).fail_ports:
            return {"success": False, "error": "simulated add failure"}
        type(self)._next_id += 1
        entry_id = f"*{type(self)._next_id}"
        row = {".id": entry_id, **attrs}
        type(self).rows.setdefault(path, []).append(row)
        return {"success": True, "id": entry_id, "entry": row}

    async def remove_entry(self, path, entry_id):
        if entry_id in type(self).remove_fail_ids:
            return {"success": False, "error": "simulated remove failure"}
        rows = type(self).rows.get(path, [])
        kept = [row for row in rows if row.get(".id") != entry_id]
        if len(kept) == len(rows):
            return {"success": False, "error": "not found"}
        type(self).rows[path] = kept
        return {"success": True, "id": entry_id}


@pytest.fixture
def fake_backend(monkeypatch):
    FakeMikroTik.rows = {}
    FakeMikroTik.calls = []
    FakeMikroTik.fail_ports = set()
    FakeMikroTik.remove_fail_ids = set()
    FakeMikroTik._next_id = 0
    monkeypatch.setattr(router_bootstrap, "MikroTikBackend", FakeMikroTik)
    return FakeMikroTik


async def _seed(db_session, *, name="Test ISP", same_org=True):
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    db_session.add(Organization(id=org_id, name=name))
    admin = User(
        id=user_id,
        email=f"admin-{user_id}@example.com",
        hashed_password="x",
        role="admin",
        is_active=True,
        is_superuser=False,
        is_verified=True,
        organization_id=org_id,
    )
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
    db_session.add(admin)
    db_session.add(router)
    await db_session.commit()
    await db_session.refresh(admin)
    await db_session.refresh(router)
    return admin, router, org_id


def _by_id(actions):
    return {action["id"]: action for action in actions}


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_preview_includes_walled_garden_and_firewall(
    db_session, fake_backend
):
    _, router_obj, _ = await _seed(db_session)

    actions = await router_bootstrap.build_preview(
        router_obj,
        portal_host="portal.example.test",
        server_ip="203.0.113.5",
    )
    found = _by_id(actions)

    assert set(found) == {"walled_garden", "api_access_8728", "api_access_8729"}
    assert found["walled_garden"]["path"] == "/ip/hotspot/walled-garden"
    assert found["walled_garden"]["params"]["dst-host"] == "portal.example.test"
    assert found["walled_garden"]["params"]["comment"] == (
        f"billmax:bootstrap:{router_obj.id}"
    )
    assert found["walled_garden"]["exists"] is False
    assert found["api_access_8728"]["path"] == "/ip/firewall/filter"
    assert found["api_access_8728"]["params"]["dst-port"] == "8728"
    assert found["api_access_8728"]["params"]["src-address"] == "203.0.113.5/32"
    assert found["api_access_8729"]["params"]["dst-port"] == "8729"
    assert all(action["blocked"] is False for action in actions)


@pytest.mark.asyncio
async def test_preview_marks_missing_hosts_as_blocked(
    db_session, fake_backend, monkeypatch
):
    monkeypatch.setattr(settings, "MPESA_CALLBACK_URL", "")
    monkeypatch.setattr(settings, "CORS_ORIGINS", [])
    _, router_obj, _ = await _seed(db_session)

    actions = await router_bootstrap.build_preview(
        router_obj, portal_host=None, server_ip=None
    )
    found = _by_id(actions)

    # No RADIUS action is offered when no secret is supplied.
    assert set(found) == {"walled_garden", "api_access_8728", "api_access_8729"}
    assert all(action["blocked"] is True for action in actions)
    assert "portal" in found["walled_garden"]["hint"].lower()
    assert "public ip" in found["api_access_8728"]["hint"].lower()


@pytest.mark.asyncio
async def test_preview_derives_portal_host_from_sources(
    db_session, fake_backend, monkeypatch
):
    _, router_obj, _ = await _seed(db_session)

    monkeypatch.setattr(settings, "MPESA_CALLBACK_URL", "")
    monkeypatch.setattr(settings, "CORS_ORIGINS", ["https://portal.example.test"])
    actions = await router_bootstrap.build_preview(
        router_obj, server_ip="203.0.113.5"
    )
    assert _by_id(actions)["walled_garden"]["params"]["dst-host"] == (
        "portal.example.test"
    )

    monkeypatch.setattr(
        settings, "MPESA_CALLBACK_URL", "https://pay.example.test/callback"
    )
    actions = await router_bootstrap.build_preview(
        router_obj, server_ip="203.0.113.5"
    )
    assert _by_id(actions)["walled_garden"]["params"]["dst-host"] == (
        "pay.example.test"
    )


@pytest.mark.asyncio
async def test_preview_adds_radius_only_with_secret(db_session, fake_backend):
    _, router_obj, _ = await _seed(db_session)

    without = await router_bootstrap.build_preview(
        router_obj, portal_host="portal.example.test", server_ip="203.0.113.5"
    )
    assert "radius" not in _by_id(without)

    with_secret = await router_bootstrap.build_preview(
        router_obj,
        portal_host="portal.example.test",
        server_ip="203.0.113.5",
        radius_secret="radius-pass",
    )
    radius = _by_id(with_secret)["radius"]
    assert radius["path"] == "/radius"
    assert radius["params"]["address"] == "203.0.113.5"
    assert radius["params"]["secret"] == "radius-pass"
    assert radius["params"]["service"] == "hotspot,ppp"


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_apply_creates_only_missing_and_persists_state(
    db_session, fake_backend
):
    _, router_obj, _ = await _seed(db_session)
    actions = await router_bootstrap.build_preview(
        router_obj,
        portal_host="portal.example.test",
        server_ip="203.0.113.5",
    )

    result = await router_bootstrap.apply_bootstrap(db_session, router_obj, actions)

    assert result["success"] is True
    assert set(result["applied"]) == {
        "walled_garden",
        "api_access_8728",
        "api_access_8729",
    }
    assert result["skipped"] == []
    assert result["errors"] == []
    assert len(result["entries"]) == 3

    persisted = await db_session.get(Router, router_obj.id)
    assert len(persisted.bootstrap_entries) == 3
    assert persisted.bootstrap_applied_at is not None
    assert len(fake_backend.rows["/ip/hotspot/walled-garden"]) == 1
    assert len(fake_backend.rows["/ip/firewall/filter"]) == 2

    # A fresh preview now recognises everything as already present.
    again = await router_bootstrap.build_preview(
        persisted,
        portal_host="portal.example.test",
        server_ip="203.0.113.5",
    )
    assert all(action["exists"] for action in again)
    assert len(again) == 3

    second = await router_bootstrap.apply_bootstrap(
        db_session, persisted, again
    )
    assert second["applied"] == []
    assert set(second["skipped"]) == {
        "walled_garden",
        "api_access_8728",
        "api_access_8729",
    }
    assert second["errors"] == []
    assert len(fake_backend.rows["/ip/firewall/filter"]) == 2


@pytest.mark.asyncio
async def test_apply_reports_per_action_failure(db_session, fake_backend):
    _, router_obj, _ = await _seed(db_session)
    fake_backend.fail_ports = {"8729"}
    actions = await router_bootstrap.build_preview(
        router_obj,
        portal_host="portal.example.test",
        server_ip="203.0.113.5",
    )

    result = await router_bootstrap.apply_bootstrap(db_session, router_obj, actions)

    assert result["success"] is False
    assert "api_access_8729" not in result["applied"]
    assert "api_access_8728" in result["applied"]
    assert "walled_garden" in result["applied"]
    assert [error["id"] for error in result["errors"]] == ["api_access_8729"]

    persisted = await db_session.get(Router, router_obj.id)
    assert len(persisted.bootstrap_entries) == 2
    assert persisted.bootstrap_applied_at is not None


@pytest.mark.asyncio
async def test_apply_passes_router_credentials_to_backend(
    db_session, fake_backend
):
    _, router_obj, _ = await _seed(db_session)
    actions = await router_bootstrap.build_preview(
        router_obj, portal_host="portal.example.test", server_ip="203.0.113.5"
    )
    await router_bootstrap.apply_bootstrap(db_session, router_obj, actions)

    assert fake_backend.calls
    assert fake_backend.calls[-1]["host"] == "198.51.100.7"
    assert fake_backend.calls[-1]["port"] == 8729
    assert fake_backend.calls[-1]["username"] == "api"
    assert fake_backend.calls[-1]["password"] == "api-pass"
    assert fake_backend.calls[-1]["use_tls"] is True


# ---------------------------------------------------------------------------
# Rollback
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_rollback_removes_tagged_entries_and_clears_state(
    db_session, fake_backend
):
    _, router_obj, _ = await _seed(db_session)
    actions = await router_bootstrap.build_preview(
        router_obj,
        portal_host="portal.example.test",
        server_ip="203.0.113.5",
        radius_secret="radius-pass",
    )
    await router_bootstrap.apply_bootstrap(db_session, router_obj, actions)
    router_obj = await db_session.get(Router, router_obj.id)
    assert len(router_obj.bootstrap_entries) == 4

    result = await router_bootstrap.rollback_bootstrap(db_session, router_obj)

    assert result["success"] is True
    assert len(result["removed"]) == 4
    assert result["errors"] == []
    assert fake_backend.rows["/ip/hotspot/walled-garden"] == []
    assert fake_backend.rows["/ip/firewall/filter"] == []
    assert fake_backend.rows["/radius"] == []

    persisted = await db_session.get(Router, router_obj.id)
    assert persisted.bootstrap_entries is None
    assert persisted.bootstrap_applied_at is None


@pytest.mark.asyncio
async def test_rollback_reports_best_effort_errors(db_session, fake_backend):
    _, router_obj, _ = await _seed(db_session)
    actions = await router_bootstrap.build_preview(
        router_obj, portal_host="portal.example.test", server_ip="203.0.113.5"
    )
    await router_bootstrap.apply_bootstrap(db_session, router_obj, actions)
    router_obj = await db_session.get(Router, router_obj.id)
    fake_backend.remove_fail_ids = {
        entry["entry_id"] for entry in router_obj.bootstrap_entries
    }

    result = await router_bootstrap.rollback_bootstrap(db_session, router_obj)

    assert result["success"] is False
    assert result["removed"] == []
    assert len(result["errors"]) == 3
    persisted = await db_session.get(Router, router_obj.id)
    # State is cleared even though the device calls failed (best effort).
    assert persisted.bootstrap_entries is None


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_preview_endpoint_returns_warnings_and_actions(
    db_session, fake_backend, monkeypatch
):
    monkeypatch.setattr(settings, "MPESA_CALLBACK_URL", "")
    monkeypatch.setattr(settings, "CORS_ORIGINS", [])
    admin, router_obj, _ = await _seed(db_session)

    response = await preview_router_bootstrap(
        router_obj.id, None, None, None, db_session, admin
    )

    assert response.router_id == router_obj.id
    assert len(response.actions) == 3
    assert any("portal" in warning.lower() for warning in response.warnings)
    assert any("radius" in warning.lower() for warning in response.warnings)


@pytest.mark.asyncio
async def test_apply_endpoint_applies_selected_actions_only(
    db_session, fake_backend
):
    admin, router_obj, _ = await _seed(db_session)

    result = await apply_router_bootstrap(
        router_obj.id,
        RouterBootstrapApplyRequest(
            portal_host="portal.example.test",
            server_ip="203.0.113.5",
            actions=["walled_garden"],
        ),
        db_session,
        admin,
    )

    assert result.applied == ["walled_garden"]
    assert len(fake_backend.rows["/ip/hotspot/walled-garden"]) == 1
    assert "/ip/firewall/filter" not in fake_backend.rows


@pytest.mark.asyncio
async def test_rollback_endpoint_clears_bootstrap(db_session, fake_backend):
    admin, router_obj, _ = await _seed(db_session)
    await apply_router_bootstrap(
        router_obj.id,
        RouterBootstrapApplyRequest(
            portal_host="portal.example.test",
            server_ip="203.0.113.5",
        ),
        db_session,
        admin,
    )

    result = await rollback_router_bootstrap(router_obj.id, db_session, admin)

    assert result.success is True
    assert len(result.removed) == 3
    persisted = await db_session.get(Router, router_obj.id)
    assert persisted.bootstrap_entries is None


@pytest.mark.asyncio
async def test_endpoints_are_org_scoped_and_404_unknown(
    db_session, fake_backend
):
    admin, _, _ = await _seed(db_session, name="Org A")
    other_admin, other_router, _ = await _seed(db_session, name="Org B")

    with pytest.raises(HTTPException) as exc:
        await preview_router_bootstrap(
            other_router.id, None, None, None, db_session, admin
        )
    assert exc.value.status_code == 404

    with pytest.raises(HTTPException) as exc:
        await apply_router_bootstrap(
            other_router.id,
            RouterBootstrapApplyRequest(),
            db_session,
            admin,
        )
    assert exc.value.status_code == 404

    with pytest.raises(HTTPException) as exc:
        await rollback_router_bootstrap(other_router.id, db_session, admin)
    assert exc.value.status_code == 404

    with pytest.raises(HTTPException) as exc:
        await preview_router_bootstrap(
            uuid.uuid4(), None, None, None, db_session, admin
        )
    assert exc.value.status_code == 404


# ---------------------------------------------------------------------------
# Generic backend table helpers
# ---------------------------------------------------------------------------


def test_table_base_normalises_operation_suffixes():
    from app.provisioning.routeros import _table_base

    assert _table_base("/ip/firewall/filter") == "/ip/firewall/filter"
    assert _table_base("/ip/firewall/filter/print") == "/ip/firewall/filter"
    assert _table_base("/radius/add/") == "/radius"
