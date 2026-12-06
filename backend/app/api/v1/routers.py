import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import AdminOnly, AnyStaff
from app.models.router import Router
from app.models.user import User
from app.provisioning.generic import GenericHttpBackend
from app.provisioning.routeros import MikroTikBackend
from app.schemas.router import (
    RouterBootstrapApplyRequest,
    RouterBootstrapPreview,
    RouterBootstrapResult,
    RouterBootstrapRollbackResult,
    RouterCreate,
    RouterProbeRequest,
    RouterProbeResponse,
    RouterRead,
    RouterTestConnectionResponse,
    RouterUpdate,
)
from app.services.audit_service import log_audit
from app.services import router_bootstrap as bootstrap_service
from app.services.router_health import record_router_health
from app.utils.security import decrypt_secret, encrypt_secret

router = APIRouter(prefix="/routers", tags=["routers"])

_ERROR_PRIORITY = ("auth_failed", "tls_error", "refused", "timeout", "unknown")


def _classify_connection_error(error_text: str | None) -> str:
    """Map a driver/socket error message to a user-facing diagnostic code."""
    text = (error_text or "").lower()
    if any(
        keyword in text
        for keyword in (
            "authentication",
            "auth failed",
            "invalid user",
            "invalid password",
            "bad password",
            "login failed",
            "cannot log in",
            "permission denied",
        )
    ):
        return "auth_failed"
    if any(
        keyword in text
        for keyword in (
            "ssl",
            "tls",
            "certificate",
            "handshake",
            "wrong version number",
            "record layer",
        )
    ):
        return "tls_error"
    if any(
        keyword in text
        for keyword in (
            "refused",
            "econnrefused",
            "errno 111",
        )
    ):
        return "refused"
    if any(
        keyword in text
        for keyword in (
            "timed out",
            "timeout",
            "etimedout",
            "errno 110",
            "no route to host",
            "network is unreachable",
            "unreachable",
        )
    ):
        return "timeout"
    return "unknown"


def _error_hint(code: str) -> str:
    return {
        "auth_failed": "Check the username/password",
        "refused": (
            "Enable the API service on the router: /ip service enable api"
        ),
        "timeout": "Server cannot reach the router — check firewall/VPN",
        "tls_error": "Try API-SSL on port 8729",
        "unknown": (
            "Check the host and port, and confirm the RouterOS API service "
            "is enabled on the router"
        ),
    }[code]


def _probe_candidates(port: int | None, use_tls: bool | None):
    """Return (port, use_tls) pairs to try for an ad-hoc probe.

    With neither value supplied we try plain API then API-SSL.  When only the
    port is supplied, port 8729 is treated as TLS by default.
    """
    if port is None and use_tls is None:
        return [(8728, False), (8729, True)]
    if port is None:
        port = 8729 if use_tls else 8728
    if use_tls is None:
        use_tls = port == 8729
    return [(port, bool(use_tls))]


def _classify_generic_error(error_text: str | None) -> str:
    """Map a GenericHttpBackend/socket error to a device diagnostic code."""
    text = (error_text or "").lower()
    if any(
        keyword in text
        for keyword in (
            "ssl",
            "tls",
            "certificate",
            "handshake",
            "wrong version number",
            "record layer",
        )
    ):
        return "tls_error"
    if any(
        keyword in text
        for keyword in (
            "name or service not known",
            "nodename nor servname",
            "getaddrinfo",
            "name resolution",
            "no address associated",
            "temporary failure in name resolution",
        )
    ):
        return "dns"
    if any(
        keyword in text
        for keyword in (
            "refused",
            "econnrefused",
            "errno 111",
        )
    ):
        return "refused"
    if any(
        keyword in text
        for keyword in (
            "timed out",
            "timeout",
            "etimedout",
            "errno 110",
            "no route to host",
            "network is unreachable",
            "unreachable",
        )
    ):
        return "timeout"
    return "unknown"


def _generic_error_hint(code: str) -> str:
    return {
        "timeout": (
            "Device did not respond in time — check the LAN/VPN path and firewall"
        ),
        "refused": (
            "Connection refused — confirm the device web UI is enabled and the "
            "port is correct"
        ),
        "dns": "Host name could not be resolved — use an IP address or fix DNS",
        "tls_error": "TLS handshake failed — try HTTPS on 443 or disable TLS",
        "unknown": (
            "Check the host and port and confirm the device web UI is reachable"
        ),
    }[code]


def _generic_probe_port(port: int | None, use_tls: bool | None) -> tuple[int, bool]:
    tls = bool(use_tls)
    if port is not None:
        return port, tls
    return (443 if tls else 80), tls


@router.get("", response_model=list[RouterRead])
async def list_routers(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    query = (
        select(Router)
        .where(Router.organization_id == user.organization_id)
        .order_by(Router.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    return list(result.scalars().all())


@router.post("", response_model=RouterRead, status_code=201)
async def create_router(
    data: RouterCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    # Handle password encryption
    password_plain = data.password
    encrypted = data.password_encrypted
    if password_plain:
        encrypted = encrypt_secret(password_plain)

    router_obj = Router(
        organization_id=user.organization_id,
        name=data.name,
        ip_address=data.ip_address,
        api_port=data.api_port,
        username=data.username,
        password_encrypted=encrypted,
        secret=data.secret,
        type=data.type,
        location=data.location,
        is_active=data.is_active,
        use_tls=data.use_tls,
    )
    db.add(router_obj)
    await db.commit()
    await db.refresh(router_obj)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="create",
        resource_type="router",
        resource_id=str(router_obj.id),
        new_values={"name": router_obj.name, "ip_address": router_obj.ip_address},
    )
    return router_obj


@router.post("/probe", response_model=RouterProbeResponse)
async def probe_router(
    data: RouterProbeRequest,
    user: User = Depends(AdminOnly),
):
    """Probe an unconfigured router before saving it.

    When neither port nor use_tls is supplied, plain API (8728) is tried
    first and API-SSL (8729) second, so a single call works for either setup.
    Failures return HTTP 200 with structured diagnostics for the setup UI.
    """
    if data.type == "freeradius":
        return RouterProbeResponse(
            success=False,
            message="RADIUS is not a device and cannot be probed over HTTP",
            diagnostics={
                "code": "unknown",
                "hint": "Use the MikroTik probe for routers or save RADIUS settings directly",
            },
        )

    if data.type != "mikrotik_routeros":
        port, use_tls = _generic_probe_port(data.port, data.use_tls)
        backend = GenericHttpBackend(
            host=data.host,
            port=port,
            username=data.username,
            password=data.password,
            use_tls=use_tls,
        )
        result = await backend.test_connection()
        raw = result.get("details") or {}
        details = {
            "host": data.host,
            "port": raw.get("port", port),
            "use_tls": use_tls,
            "reachable": raw.get("reachable", False),
            "http_status": raw.get("http_status"),
            "title": raw.get("title"),
            "server": raw.get("server"),
            "latency_ms": raw.get("latency_ms"),
            "tls": raw.get("tls", use_tls),
        }
        if result.get("success"):
            return RouterProbeResponse(
                success=True,
                message=result.get("message", "Device is reachable"),
                details=details,
            )
        code = _classify_generic_error(
            result.get("error") or result.get("message")
        )
        return RouterProbeResponse(
            success=False,
            message=result.get("message", "Connection failed"),
            details=details,
            diagnostics={"code": code, "hint": _generic_error_hint(code)},
        )

    attempts: list[tuple[int, bool, dict]] = []
    for port, use_tls in _probe_candidates(data.port, data.use_tls):
        backend = MikroTikBackend(
            host=data.host,
            port=port,
            username=data.username,
            password=data.password,
            use_tls=use_tls,
        )
        result = await backend.test_connection()
        if result.get("success"):
            raw = result.get("details") or {}
            return RouterProbeResponse(
                success=True,
                message=result.get("message", "Successfully connected to router"),
                details={
                    "host": data.host,
                    "port": port,
                    "use_tls": use_tls,
                    "identity": raw.get("identity"),
                    "version": raw.get("version"),
                    "board_name": raw.get("board_name"),
                    "services": raw.get("services") or {},
                },
            )
        attempts.append((port, use_tls, result))

    diagnosed = [
        (_classify_connection_error(res.get("error") or res.get("message")), res)
        for _, _, res in attempts
    ]
    for code in _ERROR_PRIORITY:
        for attempt_code, res in diagnosed:
            if attempt_code == code:
                return RouterProbeResponse(
                    success=False,
                    message=res.get("message", "Connection failed"),
                    diagnostics={"code": code, "hint": _error_hint(code)},
                )
    return RouterProbeResponse(
        success=False,
        message="Connection failed",
        diagnostics={"code": "unknown", "hint": _error_hint("unknown")},
    )


@router.get("/{router_id}", response_model=RouterRead)
async def get_router(
    router_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")
    return router_obj


@router.put("/{router_id}", response_model=RouterRead)
async def update_router(
    router_id: uuid.UUID,
    data: RouterUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")

    update_dict = data.model_dump(exclude_unset=True)
    if "password" in update_dict:
        raw_pw = update_dict.pop("password")
        if raw_pw:
            router_obj.password_encrypted = encrypt_secret(raw_pw)

    for field, value in update_dict.items():
        setattr(router_obj, field, value)

    await db.commit()
    await db.refresh(router_obj)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="update",
        resource_type="router",
        resource_id=str(router_obj.id),
        new_values=data.model_dump(exclude_unset=True, exclude={"password"}),
    )
    return router_obj


@router.delete("/{router_id}", status_code=204)
async def delete_router(
    router_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="delete",
        resource_type="router",
        resource_id=str(router_obj.id),
    )
    await db.delete(router_obj)
    await db.commit()


async def _bootstrap_router(
    router_id: uuid.UUID, db: AsyncSession, user: User
) -> Router:
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")
    return router_obj


def _bootstrap_warnings(actions: list[dict], radius_secret: str | None) -> list[str]:
    warnings = [
        f"{action['id']}: {action.get('hint')}"
        for action in actions
        if action.get("blocked") and action.get("hint")
    ]
    if not radius_secret:
        warnings.append(
            "RADIUS is optional; provide radius_secret to register this "
            "router as a RADIUS client."
        )
    return warnings


@router.get(
    "/{router_id}/bootstrap/preview",
    response_model=RouterBootstrapPreview,
)
async def preview_router_bootstrap(
    router_id: uuid.UUID,
    portal_host: str | None = Query(None),
    server_ip: str | None = Query(None),
    radius_secret: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    router_obj = await _bootstrap_router(router_id, db, user)
    actions = await bootstrap_service.build_preview(
        router_obj,
        portal_host=portal_host,
        server_ip=server_ip,
        radius_secret=radius_secret,
    )
    return RouterBootstrapPreview(
        router_id=router_obj.id,
        actions=actions,
        warnings=_bootstrap_warnings(actions, radius_secret),
    )


@router.post(
    "/{router_id}/bootstrap/apply",
    response_model=RouterBootstrapResult,
)
async def apply_router_bootstrap(
    router_id: uuid.UUID,
    data: RouterBootstrapApplyRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    router_obj = await _bootstrap_router(router_id, db, user)
    actions = await bootstrap_service.build_preview(
        router_obj,
        portal_host=data.portal_host,
        server_ip=data.server_ip,
        radius_secret=data.radius_secret,
    )
    if data.actions is None:
        selected = [action for action in actions if not action.get("blocked")]
    else:
        wanted = set(data.actions)
        selected = [action for action in actions if action.get("id") in wanted]

    result = await bootstrap_service.apply_bootstrap(db, router_obj, selected)
    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="bootstrap",
        resource_type="router",
        resource_id=str(router_obj.id),
        new_values={
            "applied": result.get("applied"),
            "skipped": result.get("skipped"),
            "errors": result.get("errors"),
        },
    )
    return RouterBootstrapResult(**result)


@router.post(
    "/{router_id}/bootstrap/rollback",
    response_model=RouterBootstrapRollbackResult,
)
async def rollback_router_bootstrap(
    router_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    router_obj = await _bootstrap_router(router_id, db, user)
    result = await bootstrap_service.rollback_bootstrap(db, router_obj)
    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="bootstrap_rollback",
        resource_type="router",
        resource_id=str(router_obj.id),
        new_values={"removed": result.get("removed")},
    )
    return RouterBootstrapRollbackResult(**result)


@router.post("/{router_id}/test-connection", response_model=RouterTestConnectionResponse)
async def test_router_connection(
    router_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")

    password = decrypt_secret(router_obj.password_encrypted)
    if router_obj.type == "mikrotik_routeros":
        # A saved Router row is a real device, so always use the real backend
        # regardless of the global PROVISIONING_BACKEND setting.
        backend = MikroTikBackend(
            host=router_obj.ip_address,
            port=router_obj.api_port,
            username=router_obj.username,
            password=password,
            use_tls=router_obj.use_tls,
        )
        test_res = await backend.test_connection()
        success = bool(test_res.get("success", False))
        await record_router_health(
            db,
            router_obj,
            success,
            None if success else test_res.get("error") or test_res.get("message"),
        )
        return RouterTestConnectionResponse(
            success=success,
            message=test_res.get("message", "Test completed"),
            details=test_res,
        )
    elif router_obj.type == "freeradius":
        return RouterTestConnectionResponse(
            success=True,
            message=f"RADIUS host {router_obj.ip_address}:{router_obj.api_port} configured",
            details={"type": "freeradius", "ip": router_obj.ip_address},
        )
    else:
        # Generic/unknown device: monitoring-only HTTP(S) reachability check.
        port = router_obj.api_port
        if port in (None, 8728):
            # 8728 is the RouterOS default; a generic device normally serves
            # its web UI on 80/443.
            port = 443 if router_obj.use_tls else 80
        backend = GenericHttpBackend(
            host=router_obj.ip_address,
            port=port,
            username=router_obj.username,
            password=password,
            use_tls=router_obj.use_tls,
        )
        test_res = await backend.test_connection()
        success = bool(test_res.get("success", False))
        await record_router_health(
            db,
            router_obj,
            success,
            None if success else test_res.get("error") or test_res.get("message"),
        )
        return RouterTestConnectionResponse(
            success=success,
            message=test_res.get("message", "Test completed"),
            details=test_res,
        )
