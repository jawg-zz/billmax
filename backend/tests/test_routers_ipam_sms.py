"""Focused tests for multi-router provisioning, IPAM and SMS gateways."""

import uuid
from datetime import date, timedelta

import pytest

from app.api.v1 import routers as routers_api
from app.api.v1 import settings as settings_api
from app.api.v1.ipam import (
    allocate_ip,
    create_ip_pool,
    get_pool_utilization,
    release_ip_assignment,
)
from app.api.v1.routers import create_router
from app.api.v1.routers import test_router_connection as api_test_router_connection
from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.router import Router
from app.models.subscription import Subscription
from app.models.user import User
from app.schemas.ipam import IpAllocateRequest, IpPoolCreate
from app.schemas.router import RouterCreate
from app.services import dunning, sms_service
from app.services.provisioning_service import _get_backends_for_sub
from app.utils.security import decrypt_secret, encrypt_secret


async def _seed_admin(db_session, name="Test ISP"):
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    db_session.add(Organization(id=org_id, name=name))
    db_session.add(
        User(
            id=user_id,
            email=f"admin-{user_id}@example.com",
            hashed_password="x",
            role="admin",
            is_active=True,
            is_superuser=False,
            is_verified=True,
            organization_id=org_id,
        )
    )
    await db_session.commit()
    return await db_session.get(User, user_id), org_id


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------


def test_secret_encryption_roundtrip():
    cipher = encrypt_secret("s3cret-password")
    assert cipher and cipher != "s3cret-password"
    assert decrypt_secret(cipher) == "s3cret-password"


class _FakeRouterBackend:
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

    async def test_connection(self):
        return {
            "success": True,
            "message": f"Successfully connected to router at {self.host} (fake)",
            "details": {"identity": "fake", "services": {}},
        }


@pytest.mark.asyncio
async def test_router_create_encrypts_password_and_tests_connection(
    db_session, monkeypatch
):
    # Router rows now always use the real backend, so stub the network client.
    monkeypatch.setattr(routers_api, "MikroTikBackend", _FakeRouterBackend)
    admin, org_id = await _seed_admin(db_session)

    created = await create_router(
        RouterCreate(
            name="Core Router",
            ip_address="192.0.2.10",
            api_port=8728,
            username="admin",
            password="router-pass",
            type="mikrotik_routeros",
        ),
        db_session,
        admin,
    )

    assert created.organization_id == org_id
    assert created.password_encrypted != "router-pass"
    assert decrypt_secret(created.password_encrypted) == "router-pass"

    result = await api_test_router_connection(created.id, db_session, admin)
    assert result.success is True
    assert "192.0.2.10" in result.message


@pytest.mark.asyncio
async def test_provisioning_uses_assigned_router(db_session):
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
    assert backend.host == "198.51.100.7"
    assert backend.port == 8729
    assert backend.username == "api"
    assert backend.password == "api-pass"


# ---------------------------------------------------------------------------
# IPAM
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ip_pool_allocation_and_release(db_session):
    admin, org_id = await _seed_admin(db_session)
    pool = await create_ip_pool(
        IpPoolCreate(
            name="Subscriber Pool",
            subnet="10.10.0.0/24",
            range_start="10.10.0.10",
            range_end="10.10.0.20",
            gateway="10.10.0.1",
        ),
        db_session,
        admin,
    )

    first = await allocate_ip(
        pool.id, IpAllocateRequest(description="first"), db_session, admin
    )
    second = await allocate_ip(pool.id, IpAllocateRequest(), db_session, admin)

    assert first.ip_address == "10.10.0.10"
    assert second.ip_address == "10.10.0.11"

    utilization = await get_pool_utilization(pool.id, db_session, admin)
    assert utilization.total_ips == 11
    assert utilization.allocated_ips == 2
    assert utilization.free_ips == 9

    released = await release_ip_assignment(first.id, db_session, admin)
    assert released.status == "free"

    utilization = await get_pool_utilization(pool.id, db_session, admin)
    assert utilization.allocated_ips == 1
    assert utilization.free_ips == 10


@pytest.mark.asyncio
async def test_ip_pool_rejects_range_outside_subnet(db_session):
    from fastapi import HTTPException

    admin, _ = await _seed_admin(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await create_ip_pool(
            IpPoolCreate(
                name="Bad Pool",
                subnet="10.0.0.0/24",
                range_start="10.0.1.10",
                range_end="10.0.1.20",
            ),
            db_session,
            admin,
        )
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_allocation_specific_ip_and_exhaustion(db_session):
    from fastapi import HTTPException

    admin, _ = await _seed_admin(db_session)
    pool = await create_ip_pool(
        IpPoolCreate(
            name="Tiny Pool",
            subnet="10.20.0.0/24",
            range_start="10.20.0.5",
            range_end="10.20.0.5",
        ),
        db_session,
        admin,
    )

    assignment = await allocate_ip(
        pool.id,
        IpAllocateRequest(ip_address="10.20.0.5", status="reserved"),
        db_session,
        admin,
    )
    assert assignment.ip_address == "10.20.0.5"
    assert assignment.status == "reserved"

    with pytest.raises(HTTPException) as exc_info:
        await allocate_ip(pool.id, IpAllocateRequest(), db_session, admin)
    assert exc_info.value.status_code == 400
    assert "exhausted" in exc_info.value.detail.lower()


# ---------------------------------------------------------------------------
# SMS
# ---------------------------------------------------------------------------


class _FakeResponse:
    def __init__(self, status_code=200, text='{"ok": true}', json_data=None):
        self.status_code = status_code
        self.text = text
        self._json = json_data

    def json(self):
        if self._json is None:
            raise ValueError("no json")
        return self._json


class _FakeClient:
    calls: list = []
    response = _FakeResponse()

    def __init__(self, *args, **kwargs):
        self.init_args = (args, kwargs)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def request(self, method, url, **kwargs):
        type(self).calls.append(
            {"kind": "request", "method": method, "url": url, "init": self.init_args, **kwargs}
        )
        return type(self).response

    async def post(self, url, **kwargs):
        type(self).calls.append(
            {"kind": "post", "method": "POST", "url": url, "init": self.init_args, **kwargs}
        )
        return type(self).response


def _generic_config(**overrides):
    cfg = {
        "enabled": True,
        "provider": "generic_http",
        "sender_id": "BILLMAX",
        "generic_http": {
            "url": "https://sms.example.test/send",
            "method": "POST",
            "headers": {"X-Api-Key": "abc"},
            "body_template": (
                '{"to": "{phone}", "message": "{message}", "sender": "{sender_id}"}'
            ),
            "success_status_codes": "200,201",
            "success_contains": '"ok"',
        },
    }
    cfg.update(overrides)
    return cfg


@pytest.mark.asyncio
async def test_generic_http_sms_renders_placeholders(monkeypatch):
    _FakeClient.calls = []
    _FakeClient.response = _FakeResponse(
        200, '{"ok": true}', json_data={"ok": True}
    )
    monkeypatch.setattr(sms_service, "AsyncClient", _FakeClient)

    success, error = await sms_service.send_sms_via_config(
        _generic_config(), "0712345678", 'Hello "quoted" world'
    )

    assert success is True
    assert error is None
    call = _FakeClient.calls[-1]
    assert call["method"] == "POST"
    assert call["url"] == "https://sms.example.test/send"
    assert call["headers"]["X-Api-Key"] == "abc"
    assert call["headers"]["Content-Type"] == "application/json"
    assert call["json"] == {
        "to": "0712345678",
        "message": 'Hello "quoted" world',
        "sender": "BILLMAX",
    }


@pytest.mark.asyncio
async def test_generic_http_success_check_failure(monkeypatch):
    _FakeClient.calls = []
    _FakeClient.response = _FakeResponse(200, "not-the-marker")
    monkeypatch.setattr(sms_service, "AsyncClient", _FakeClient)

    success, error = await sms_service.send_sms_via_config(
        _generic_config(), "0712345678", "hello"
    )

    assert success is False
    assert "success marker" in error


@pytest.mark.asyncio
async def test_africastalking_provider(monkeypatch):
    _FakeClient.calls = []
    _FakeClient.response = _FakeResponse(
        201,
        '{"SMSMessageData": {"Recipients": [{"status": "Success"}]}}',
        json_data={
            "SMSMessageData": {"Recipients": [{"status": "Success"}]}
        },
    )
    monkeypatch.setattr(sms_service, "AsyncClient", _FakeClient)

    cfg = {
        "enabled": True,
        "provider": "africastalking",
        "sender_id": "BILLMAX",
        "africastalking": {
            "username": "sandbox",
            "api_key": "at-key",
        },
    }
    success, error = await sms_service.send_sms_via_config(
        cfg, "+254712345678", "hello"
    )

    assert success is True, error
    call = _FakeClient.calls[-1]
    assert call["url"] == sms_service.AFRICASTALKING_URL
    assert call["headers"]["apiKey"] == "at-key"
    assert call["data"]["to"] == "+254712345678"
    assert call["data"]["from"] == "BILLMAX"


@pytest.mark.asyncio
async def test_twilio_provider(monkeypatch):
    _FakeClient.calls = []
    _FakeClient.response = _FakeResponse(201, '{"sid": "SM123"}')
    monkeypatch.setattr(sms_service, "AsyncClient", _FakeClient)

    cfg = {
        "enabled": True,
        "provider": "twilio",
        "twilio": {
            "account_sid": "AC123",
            "auth_token": "token",
            "from_number": "+15550000000",
        },
    }
    success, error = await sms_service.send_sms_via_config(
        cfg, "+254712345678", "hello"
    )

    assert success is True, error
    call = _FakeClient.calls[-1]
    assert call["url"].endswith("/Accounts/AC123/Messages.json")
    assert call["auth"] == ("AC123", "token")
    assert call["data"]["From"] == "+15550000000"


@pytest.mark.asyncio
async def test_send_sms_records_notification(db_session, monkeypatch):
    admin, org_id = await _seed_admin(db_session)

    async def fake_send(cfg, phone, message):
        return True, None

    monkeypatch.setattr(sms_service, "send_sms_via_config", fake_send)

    sent = await sms_service.send_sms(
        db_session,
        organization_id=org_id,
        customer_id=None,
        recipient="0712345678",
        message="notification body",
        config=_generic_config(),
    )
    await db_session.commit()

    assert sent is True
    from sqlalchemy import select

    from app.models.notification import Notification

    result = await db_session.execute(
        select(Notification).where(Notification.channel == "sms")
    )
    notification = result.scalar_one()
    assert notification.status == "sent"
    assert notification.body == "notification body"


@pytest.mark.asyncio
async def test_sms_settings_test_endpoint_merges_overrides(db_session, monkeypatch):
    admin, _ = await _seed_admin(db_session)
    captured = {}

    async def fake_send(cfg, phone, message):
        captured["cfg"] = cfg
        captured["phone"] = phone
        captured["message"] = message
        return True, None

    monkeypatch.setattr(settings_api, "send_sms_via_config", fake_send)

    response = await settings_api.test_sms_settings(
        settings_api.SmsTestRequest(
            to="+254712345678",
            message="test",
            config={
                "provider": "twilio",
                "twilio": {"account_sid": "AC-override"},
            },
        ),
        db_session,
        admin,
    )

    assert response.success is True
    assert captured["phone"] == "+254712345678"
    assert captured["cfg"]["provider"] == "twilio"
    assert captured["cfg"]["twilio"]["account_sid"] == "AC-override"


@pytest.mark.asyncio
async def test_dunning_falls_back_to_sms_when_whatsapp_unavailable(
    db_session, monkeypatch
):
    org_id, customer_id, plan_id, subscription_id, invoice_id = (
        uuid.uuid4() for _ in range(5)
    )
    due_date = date.today() - timedelta(days=8)

    db_session.add(Organization(id=org_id, name="Test ISP"))
    db_session.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone="0712345678",
            email=None,
        )
    )
    db_session.add(
        Plan(
            id=plan_id,
            organization_id=org_id,
            name="Fiber 20",
            type="fiber",
            download_speed_mbps=20,
            upload_speed_mbps=20,
            price=3500,
            setup_fee=0,
            billing_cycle="monthly",
        )
    )
    db_session.add(
        Subscription(
            id=subscription_id,
            organization_id=org_id,
            customer_id=customer_id,
            plan_id=plan_id,
            status="active",
            next_billing_date=date.today() + timedelta(days=30),
        )
    )
    db_session.add(
        Invoice(
            id=invoice_id,
            organization_id=org_id,
            customer_id=customer_id,
            subscription_id=subscription_id,
            invoice_number="INV-SMS-1",
            issue_date=due_date,
            due_date=due_date,
            subtotal=3017.24,
            vat_amount=482.76,
            total=3500,
            balance_due=3500,
            status="sent",
        )
    )
    await db_session.commit()

    sms_calls = []

    async def fake_whatsapp(*args, **kwargs):
        return False

    async def fake_get_config(db, organization_id):
        return {"enabled": True, "provider": "generic_http"}

    async def fake_sms(*args, **kwargs):
        sms_calls.append(kwargs)
        return True

    monkeypatch.setattr(dunning, "send_whatsapp", fake_whatsapp)
    monkeypatch.setattr(dunning, "get_sms_config", fake_get_config)
    monkeypatch.setattr(dunning, "send_sms", fake_sms)

    actions = await dunning.process_overdue(db_session, organization_id=org_id)

    assert len(sms_calls) == 1
    assert sms_calls[0]["recipient"] == "0712345678"
    sms_actions = [a for a in actions if a["action"] == "sms_notification"]
    assert len(sms_actions) == 1
    assert sms_actions[0]["success"] is True
