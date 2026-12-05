"""Tests for the portal usage graph endpoints (totals, cap, daily/hourly series)."""

import uuid
from datetime import date, datetime, time, timedelta, timezone

import pytest
from dateutil.relativedelta import relativedelta

from app.api.v1.portal import portal_usage
from app.models.customer import Customer
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.models.usage import UsageRecord

GIB = 1024**3


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _billing_period_start(next_billing_date: date) -> datetime:
    period_end = datetime.combine(next_billing_date, time.min, tzinfo=timezone.utc)
    return period_end - relativedelta(months=1)


async def _seed_customer(
    db,
    *,
    name: str = "Test ISP",
    phone: str | None = None,
    data_cap_gb: int | None = 10,
    next_billing_date: date | None = None,
    organization: Organization | None = None,
):
    org_id, customer_id, plan_id, subscription_id = (uuid.uuid4() for _ in range(4))
    org = organization or Organization(id=org_id, name=name)
    org_id = org.id
    customer = Customer(
        id=customer_id,
        organization_id=org_id,
        first_name="Jane",
        last_name="Doe",
        phone=phone or f"07{uuid.uuid4().int % 10**8:08d}",
        status="active",
    )
    plan = Plan(
        id=plan_id,
        organization_id=org_id,
        name=f"{name} Plan",
        type="fiber",
        download_speed_mbps=10,
        upload_speed_mbps=10,
        data_cap_gb=data_cap_gb,
        price=2000,
        setup_fee=0,
        billing_cycle="monthly",
    )
    subscription = Subscription(
        id=subscription_id,
        organization_id=org_id,
        customer_id=customer_id,
        plan_id=plan_id,
        status="active",
        next_billing_date=next_billing_date or (date.today() + timedelta(days=5)),
    )
    db.add_all([org, customer, plan, subscription])
    return org, customer, plan, subscription


def _add_usage(db, subscription: Subscription, started: datetime, download: int, upload: int):
    db.add(
        UsageRecord(
            organization_id=subscription.organization_id,
            subscription_id=subscription.id,
            period_start=started,
            period_end=started + timedelta(days=1),
            download_bytes=download,
            upload_bytes=upload,
            total_bytes=download + upload,
            source="test",
        )
    )


@pytest.mark.asyncio
async def test_portal_usage_aggregates_totals_and_zero_fills_daily_buckets(db_session):
    next_billing = date.today() + timedelta(days=5)
    _, customer, _, subscription = await _seed_customer(
        db_session, data_cap_gb=10, next_billing_date=next_billing
    )
    now = _utc_now()
    today = now.date()
    noon = time(hour=12)

    day_one = datetime.combine(today - timedelta(days=1), noon, tzinfo=timezone.utc)
    day_three = datetime.combine(today - timedelta(days=3), noon, tzinfo=timezone.utc)
    _add_usage(db_session, subscription, day_one, 2 * GIB, 1 * GIB)
    _add_usage(db_session, subscription, day_three, 1 * GIB, GIB // 2)
    await db_session.commit()

    result = await portal_usage(customer=customer, db=db_session)

    assert result["totals"]["download_bytes"] == 3 * GIB
    assert result["totals"]["upload_bytes"] == 3 * GIB // 2
    assert result["totals"]["total_bytes"] == 9 * GIB // 2
    assert result["totals"]["total_gb"] == 4.5

    assert result["cap"]["data_cap_gb"] == 10.0
    assert result["cap"]["has_cap"] is True
    assert result["cap"]["percent_used"] == 45.0
    assert result["cap"]["used_gb"] == 4.5

    period_start = _billing_period_start(next_billing)
    period_end = datetime.combine(next_billing, time.min, tzinfo=timezone.utc)
    expected_last_day = min(period_end.date() - timedelta(days=1), today)
    expected_days = (expected_last_day - period_start.date()).days + 1

    series = result["timeseries"]
    assert len(series) == expected_days
    assert series[0]["date"] == period_start.date().isoformat()
    assert series[-1]["date"] == expected_last_day.isoformat()

    by_date = {bucket["date"]: bucket for bucket in series}
    assert by_date[day_one.date().isoformat()]["total_bytes"] == 3 * GIB
    assert by_date[day_one.date().isoformat()]["download_bytes"] == 2 * GIB
    assert by_date[day_one.date().isoformat()]["upload_bytes"] == GIB
    assert by_date[day_three.date().isoformat()]["total_bytes"] == 3 * GIB // 2

    empty_day = (today - timedelta(days=2)).isoformat()
    assert by_date[empty_day]["total_bytes"] == 0
    assert by_date[empty_day]["download_bytes"] == 0
    assert by_date[empty_day]["upload_bytes"] == 0

    assert sum(bucket["total_bytes"] for bucket in series) == result["totals"]["total_bytes"]


@pytest.mark.asyncio
async def test_portal_usage_without_data_cap_reports_unlimited(db_session):
    _, customer, _, subscription = await _seed_customer(db_session, data_cap_gb=None)
    now = _utc_now()
    _add_usage(db_session, subscription, now - timedelta(hours=2), GIB, GIB // 2)
    await db_session.commit()

    result = await portal_usage(customer=customer, db=db_session)

    assert result["cap"]["data_cap_gb"] is None
    assert result["cap"]["has_cap"] is False
    assert result["cap"]["percent_used"] == 0.0
    assert result["cap"]["used_gb"] == 1.5
    assert result["totals"]["total_bytes"] == 3 * GIB // 2


@pytest.mark.asyncio
async def test_portal_usage_is_scoped_to_authenticated_customer(db_session):
    org_a, customer_a, _, sub_a = await _seed_customer(db_session, name="ISP A")
    _, _, _, sub_b = await _seed_customer(
        db_session, name="ISP A", phone="0700000000", organization=org_a
    )
    now = _utc_now()
    _add_usage(db_session, sub_a, now - timedelta(hours=3), GIB, GIB // 4)
    _add_usage(db_session, sub_b, now - timedelta(hours=3), 5 * GIB, 5 * GIB)
    await db_session.commit()

    assert sub_a.organization_id == sub_b.organization_id

    result = await portal_usage(customer=customer_a, db=db_session)

    assert result["totals"]["download_bytes"] == GIB
    assert result["totals"]["upload_bytes"] == GIB // 4
    assert result["totals"]["total_bytes"] == GIB + GIB // 4
    assert sum(bucket["total_bytes"] for bucket in result["timeseries"]) == GIB + GIB // 4


@pytest.mark.asyncio
async def test_portal_usage_returns_zero_filled_hourly_series(db_session):
    _, customer, _, subscription = await _seed_customer(db_session, data_cap_gb=50)
    now = _utc_now()
    target_hour = (now - timedelta(hours=2)).replace(
        minute=0, second=0, microsecond=0
    )
    _add_usage(db_session, subscription, target_hour + timedelta(minutes=10), 2 * GIB, GIB)
    await db_session.commit()

    result = await portal_usage(customer=customer, db=db_session)

    hourly = result["hourly"]
    assert len(hourly) == 24
    by_hour = {bucket["timestamp"]: bucket for bucket in hourly}
    bucket = by_hour[target_hour.isoformat()]
    assert bucket["download_bytes"] == 2 * GIB
    assert bucket["upload_bytes"] == GIB
    assert bucket["total_bytes"] == 3 * GIB
    zero_buckets = [b for b in hourly if b["total_bytes"] == 0]
    assert len(zero_buckets) == 23
