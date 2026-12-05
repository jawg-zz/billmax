import ipaddress
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import AdminOnly, AnyStaff, BillingStaff
from app.models.customer import Customer
from app.models.ipam import IpAssignment, IpPool
from app.models.router import Router
from app.models.subscription import Subscription
from app.models.user import User
from app.schemas.ipam import (
    IpAllocateRequest,
    IpAssignmentRead,
    IpPoolCreate,
    IpPoolRead,
    IpPoolUpdate,
    IpPoolUtilization,
)
from app.services.audit_service import log_audit

router = APIRouter(prefix="/ipam", tags=["ipam"])


def _validate_pool_ranges(
    subnet_str: str,
    range_start_str: str,
    range_end_str: str,
    gateway_str: str | None = None,
) -> None:
    try:
        network = ipaddress.ip_network(subnet_str, strict=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid subnet CIDR: {e}")

    try:
        start_ip = ipaddress.ip_address(range_start_str)
        end_ip = ipaddress.ip_address(range_end_str)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid IP address: {e}")

    if start_ip not in network:
        raise HTTPException(
            status_code=400,
            detail=f"range_start {range_start_str} is not inside subnet {subnet_str}",
        )
    if end_ip not in network:
        raise HTTPException(
            status_code=400,
            detail=f"range_end {range_end_str} is not inside subnet {subnet_str}",
        )
    if start_ip > end_ip:
        raise HTTPException(
            status_code=400,
            detail="range_start cannot be greater than range_end",
        )
    if gateway_str:
        try:
            gw_ip = ipaddress.ip_address(gateway_str)
            if gw_ip not in network:
                raise HTTPException(
                    status_code=400,
                    detail=f"gateway {gateway_str} is not inside subnet {subnet_str}",
                )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid gateway IP: {e}")


@router.get("/pools", response_model=list[IpPoolRead])
async def list_ip_pools(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    query = (
        select(IpPool)
        .where(IpPool.organization_id == user.organization_id)
        .order_by(IpPool.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    return list(result.scalars().all())


@router.post("/pools", response_model=IpPoolRead, status_code=201)
async def create_ip_pool(
    data: IpPoolCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    _validate_pool_ranges(
        data.subnet, data.range_start, data.range_end, data.gateway
    )

    if data.router_id:
        r_res = await db.execute(
            select(Router).where(
                Router.id == data.router_id,
                Router.organization_id == user.organization_id,
            )
        )
        if not r_res.scalar_one_or_none():
            raise HTTPException(
                status_code=404, detail="Router not found in your organization"
            )

    pool = IpPool(
        organization_id=user.organization_id,
        name=data.name,
        subnet=data.subnet,
        range_start=data.range_start,
        range_end=data.range_end,
        router_id=data.router_id,
        gateway=data.gateway,
        dns_servers=data.dns_servers,
        is_active=data.is_active,
    )
    db.add(pool)
    await db.commit()
    await db.refresh(pool)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="create",
        resource_type="ip_pool",
        resource_id=str(pool.id),
        new_values={"name": pool.name, "subnet": pool.subnet},
    )
    return pool


@router.get("/pools/{pool_id}", response_model=IpPoolRead)
async def get_ip_pool(
    pool_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    result = await db.execute(
        select(IpPool).where(
            IpPool.id == pool_id,
            IpPool.organization_id == user.organization_id,
        )
    )
    pool = result.scalar_one_or_none()
    if not pool:
        raise HTTPException(status_code=404, detail="IP pool not found")
    return pool


@router.put("/pools/{pool_id}", response_model=IpPoolRead)
async def update_ip_pool(
    pool_id: uuid.UUID,
    data: IpPoolUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(IpPool).where(
            IpPool.id == pool_id,
            IpPool.organization_id == user.organization_id,
        )
    )
    pool = result.scalar_one_or_none()
    if not pool:
        raise HTTPException(status_code=404, detail="IP pool not found")

    new_subnet = data.subnet if data.subnet is not None else pool.subnet
    new_start = data.range_start if data.range_start is not None else pool.range_start
    new_end = data.range_end if data.range_end is not None else pool.range_end
    new_gw = data.gateway if data.gateway is not None else pool.gateway

    _validate_pool_ranges(new_subnet, new_start, new_end, new_gw)

    if data.router_id is not None:
        r_res = await db.execute(
            select(Router).where(
                Router.id == data.router_id,
                Router.organization_id == user.organization_id,
            )
        )
        if not r_res.scalar_one_or_none():
            raise HTTPException(
                status_code=404, detail="Router not found in your organization"
            )

    update_dict = data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(pool, field, value)

    await db.commit()
    await db.refresh(pool)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="update",
        resource_type="ip_pool",
        resource_id=str(pool.id),
        new_values=update_dict,
    )
    return pool


@router.delete("/pools/{pool_id}", status_code=204)
async def delete_ip_pool(
    pool_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(IpPool).where(
            IpPool.id == pool_id,
            IpPool.organization_id == user.organization_id,
        )
    )
    pool = result.scalar_one_or_none()
    if not pool:
        raise HTTPException(status_code=404, detail="IP pool not found")

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="delete",
        resource_type="ip_pool",
        resource_id=str(pool.id),
    )
    await db.delete(pool)
    await db.commit()


@router.get("/pools/{pool_id}/utilization", response_model=IpPoolUtilization)
async def get_pool_utilization(
    pool_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    result = await db.execute(
        select(IpPool).where(
            IpPool.id == pool_id,
            IpPool.organization_id == user.organization_id,
        )
    )
    pool = result.scalar_one_or_none()
    if not pool:
        raise HTTPException(status_code=404, detail="IP pool not found")

    start_int = int(ipaddress.ip_address(pool.range_start))
    end_int = int(ipaddress.ip_address(pool.range_end))
    total_ips = max(0, end_int - start_int + 1)

    assign_res = await db.execute(
        select(IpAssignment.status, func.count(IpAssignment.id))
        .where(
            IpAssignment.pool_id == pool.id,
            IpAssignment.organization_id == user.organization_id,
            IpAssignment.status.in_(["allocated", "reserved"]),
        )
        .group_by(IpAssignment.status)
    )
    status_counts = dict(assign_res.all())
    allocated_ips = status_counts.get("allocated", 0)
    reserved_ips = status_counts.get("reserved", 0)
    used_ips = allocated_ips + reserved_ips
    free_ips = max(0, total_ips - used_ips)
    utilization_pct = round((used_ips / total_ips * 100), 2) if total_ips > 0 else 0.0

    return IpPoolUtilization(
        pool_id=pool.id,
        pool_name=pool.name,
        subnet=pool.subnet,
        total_ips=total_ips,
        allocated_ips=allocated_ips,
        reserved_ips=reserved_ips,
        free_ips=free_ips,
        utilization_percentage=utilization_pct,
    )


@router.get("/pools/{pool_id}/assignments", response_model=list[IpAssignmentRead])
async def list_pool_assignments(
    pool_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    query = select(IpAssignment).where(
        IpAssignment.pool_id == pool_id,
        IpAssignment.organization_id == user.organization_id,
    )
    if status:
        query = query.where(IpAssignment.status == status)
    query = query.order_by(IpAssignment.allocated_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    return list(result.scalars().all())


@router.post("/pools/{pool_id}/allocate", response_model=IpAssignmentRead, status_code=201)
async def allocate_ip(
    pool_id: uuid.UUID,
    data: IpAllocateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(BillingStaff),
):
    result = await db.execute(
        select(IpPool).where(
            IpPool.id == pool_id,
            IpPool.organization_id == user.organization_id,
        )
    )
    pool = result.scalar_one_or_none()
    if not pool:
        raise HTTPException(status_code=404, detail="IP pool not found")
    if not pool.is_active:
        raise HTTPException(status_code=400, detail="IP pool is inactive")

    # Fetch currently active allocated/reserved IPs
    active_res = await db.execute(
        select(IpAssignment.ip_address).where(
            IpAssignment.pool_id == pool.id,
            IpAssignment.organization_id == user.organization_id,
            IpAssignment.status.in_(["allocated", "reserved"]),
        )
    )
    active_ips = set(active_res.scalars().all())

    start_ip = ipaddress.ip_address(pool.range_start)
    end_ip = ipaddress.ip_address(pool.range_end)

    if data.ip_address:
        try:
            req_ip = ipaddress.ip_address(data.ip_address)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid requested IP address: {e}")
        if req_ip < start_ip or req_ip > end_ip:
            raise HTTPException(
                status_code=400,
                detail=f"Requested IP {data.ip_address} is outside pool range [{pool.range_start} - {pool.range_end}]",
            )
        if data.ip_address in active_ips:
            raise HTTPException(
                status_code=409,
                detail=f"IP address {data.ip_address} is already allocated or reserved",
            )
        target_ip = data.ip_address
    else:
        # Find next available IP
        curr_int = int(start_ip)
        end_int = int(end_ip)
        target_ip = None
        while curr_int <= end_int:
            cand = str(ipaddress.ip_address(curr_int))
            if cand not in active_ips:
                target_ip = cand
                break
            curr_int += 1

        if not target_ip:
            raise HTTPException(
                status_code=400,
                detail="IP pool is exhausted; no free IP address available",
            )

    # Validate customer_id and subscription_id if provided
    sub_obj = None
    if data.customer_id:
        cust_res = await db.execute(
            select(Customer).where(
                Customer.id == data.customer_id,
                Customer.organization_id == user.organization_id,
            )
        )
        if not cust_res.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Customer not found in your organization")

    if data.subscription_id:
        sub_res = await db.execute(
            select(Subscription).where(
                Subscription.id == data.subscription_id,
                Subscription.organization_id == user.organization_id,
            )
        )
        sub_obj = sub_res.scalar_one_or_none()
        if not sub_obj:
            raise HTTPException(status_code=404, detail="Subscription not found in your organization")

    assignment = IpAssignment(
        organization_id=user.organization_id,
        pool_id=pool.id,
        ip_address=target_ip,
        mac_address=data.mac_address,
        status=data.status,
        customer_id=data.customer_id,
        subscription_id=data.subscription_id,
        cpe_device_id=data.cpe_device_id,
        description=data.description,
        allocated_at=datetime.now(timezone.utc),
    )
    db.add(assignment)

    if sub_obj:
        sub_obj.assigned_ip = target_ip

    await db.commit()
    await db.refresh(assignment)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="allocate",
        resource_type="ip_assignment",
        resource_id=str(assignment.id),
        new_values={"ip_address": target_ip, "pool_id": str(pool.id)},
    )
    return assignment


@router.post("/assignments/{assignment_id}/release", response_model=IpAssignmentRead)
async def release_ip_assignment(
    assignment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(BillingStaff),
):
    result = await db.execute(
        select(IpAssignment).where(
            IpAssignment.id == assignment_id,
            IpAssignment.organization_id == user.organization_id,
        )
    )
    assignment = result.scalar_one_or_none()
    if not assignment:
        raise HTTPException(status_code=404, detail="IP assignment not found")

    if assignment.status == "free":
        return assignment

    assignment.status = "free"
    assignment.released_at = datetime.now(timezone.utc)

    # If linked to a subscription, clear assigned_ip if it matches
    if assignment.subscription_id:
        sub_res = await db.execute(
            select(Subscription).where(
                Subscription.id == assignment.subscription_id,
                Subscription.organization_id == user.organization_id,
            )
        )
        sub = sub_res.scalar_one_or_none()
        if sub and sub.assigned_ip == assignment.ip_address:
            sub.assigned_ip = None

    await db.commit()
    await db.refresh(assignment)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="release",
        resource_type="ip_assignment",
        resource_id=str(assignment.id),
        new_values={"ip_address": assignment.ip_address, "status": "free"},
    )
    return assignment


@router.get("/assignments", response_model=list[IpAssignmentRead])
async def list_assignments(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    pool_id: uuid.UUID | None = None,
    status: str | None = None,
    customer_id: uuid.UUID | None = None,
    subscription_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    query = select(IpAssignment).where(
        IpAssignment.organization_id == user.organization_id
    )
    if pool_id:
        query = query.where(IpAssignment.pool_id == pool_id)
    if status:
        query = query.where(IpAssignment.status == status)
    if customer_id:
        query = query.where(IpAssignment.customer_id == customer_id)
    if subscription_id:
        query = query.where(IpAssignment.subscription_id == subscription_id)

    query = query.order_by(IpAssignment.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    return list(result.scalars().all())
