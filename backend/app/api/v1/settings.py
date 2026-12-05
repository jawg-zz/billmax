import copy
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.dependencies import AdminOnly
from app.models.settings import OrgSettings
from app.models.user import User
from app.services.audit_service import log_audit

router = APIRouter(prefix="/settings", tags=["settings"])

DEFAULT_SETTINGS: dict[str, Any] = {
    # General
    "app_name": "BillMax",
    "portal_url": "",
    "notification_email": "",
    # Billing
    "billing": {
        "vat_rate": 16.0,
        "invoice_due_days": 7,
        "suspension_overdue_days": 30,
        "auto_send_invoice": False,
        "currency": "KES",
        "timezone": "Africa/Nairobi",
    },
    # M-Pesa
    "mpesa": {
        "environment": "sandbox",
        "consumer_key": "",
        "consumer_secret": "",
        "passkey": "",
        "shortcode": "",
        "initiator_name": "",
        "security_credential": "",
        "callback_url": "",
    },
    # SMTP / Email
    "email": {
        "smtp_host": "localhost",
        "smtp_port": 587,
        "smtp_user": "",
        "smtp_password": "",
        "from_address": "noreply@billmax.ke",
    },
    # Provisioning
    "provisioning": {
        "backend": "mock",
        "routeros_host": "",
        "routeros_port": 8728,
        "routeros_username": "admin",
        "routeros_password": "",
        "radius_db_url": "",
    },
    # WhatsApp
    "whatsapp": {
        "enabled": False,
        "api_url": "",
        "api_key": "",
    },
}

# Keys written by older versions of the API used a flat naming scheme. Map them
# back into the nested groups the frontend (and current API) expects.
_LEGACY_FLAT_KEYS: dict[str, tuple[str, ...]] = {
    "app_name": ("app_name",),
    "portal_url": ("portal_url",),
    "notification_email": ("notification_email",),
    "vat_rate": ("billing", "vat_rate"),
    "invoice_due_days": ("billing", "invoice_due_days"),
    "suspension_overdue_days": ("billing", "suspension_overdue_days"),
    "auto_send_invoice_email": ("billing", "auto_send_invoice"),
    "currency": ("billing", "currency"),
    "timezone": ("billing", "timezone"),
    "mpesa_environment": ("mpesa", "environment"),
    "mpesa_consumer_key": ("mpesa", "consumer_key"),
    "mpesa_consumer_secret": ("mpesa", "consumer_secret"),
    "mpesa_passkey": ("mpesa", "passkey"),
    "mpesa_shortcode": ("mpesa", "shortcode"),
    "mpesa_initiator_name": ("mpesa", "initiator_name"),
    "mpesa_security_credential": ("mpesa", "security_credential"),
    "mpesa_callback_url": ("mpesa", "callback_url"),
    "smtp_host": ("email", "smtp_host"),
    "smtp_port": ("email", "smtp_port"),
    "smtp_user": ("email", "smtp_user"),
    "smtp_password": ("email", "smtp_password"),
    "smtp_from": ("email", "from_address"),
    "provisioning_backend": ("provisioning", "backend"),
    "routeros_host": ("provisioning", "routeros_host"),
    "routeros_port": ("provisioning", "routeros_port"),
    "routeros_username": ("provisioning", "routeros_username"),
    "routeros_password": ("provisioning", "routeros_password"),
    "radius_database_url": ("provisioning", "radius_db_url"),
    "whatsapp_enabled": ("whatsapp", "enabled"),
    "whatsapp_api_url": ("whatsapp", "api_url"),
    "whatsapp_api_key": ("whatsapp", "api_key"),
}


def _deep_merge(base: dict[str, Any], *overrides: dict[str, Any]) -> dict[str, Any]:
    result = {key: copy.deepcopy(value) for key, value in base.items()}
    for override in overrides:
        for key, value in (override or {}).items():
            if isinstance(value, dict) and isinstance(result.get(key), dict):
                result[key] = _deep_merge(result[key], value)
            else:
                result[key] = copy.deepcopy(value)
    return result


def _normalize_config(config: dict[str, Any] | None) -> dict[str, Any]:
    if not config:
        return {}

    normalized: dict[str, Any] = {}
    # Apply legacy flat keys first so nested groups below take precedence.
    for key, value in config.items():
        path = _LEGACY_FLAT_KEYS.get(key)
        if not path:
            continue
        if len(path) == 1:
            normalized[path[0]] = value
        else:
            normalized.setdefault(path[0], {})[path[1]] = value

    for key, value in config.items():
        if key in _LEGACY_FLAT_KEYS:
            continue
        if isinstance(value, dict):
            existing = normalized.get(key)
            normalized[key] = (
                _deep_merge(existing, value) if isinstance(existing, dict) else copy.deepcopy(value)
            )
        else:
            normalized[key] = copy.deepcopy(value)
    return normalized


def _resolved_config(config: dict[str, Any] | None) -> dict[str, Any]:
    return _deep_merge(DEFAULT_SETTINGS, _normalize_config(config))


def _organization_payload(user: User) -> dict[str, Any]:
    org = user.organization
    return {
        "name": org.name if org else "BillMax",
        "address": org.address if org else "",
        "phone": org.phone if org else "",
        "email": org.email if org else "",
        "kra_pin": org.kra_pin if org else "",
        "logo_url": org.logo_url if org else "",
    }


class SettingsUpdate(BaseModel):
    config: dict[str, Any]


@router.get("")
async def get_settings(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    # Eagerly load organization relationship
    await db.refresh(user, ["organization"])
    result = await db.execute(
        select(OrgSettings).where(OrgSettings.organization_id == user.organization_id)
    )
    settings_row = result.scalar_one_or_none()

    return {
        "config": _resolved_config(settings_row.config if settings_row else None),
        "organization": _organization_payload(user),
    }


@router.put("")
async def update_settings(
    data: SettingsUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    await db.refresh(user, ["organization"])
    result = await db.execute(
        select(OrgSettings).where(OrgSettings.organization_id == user.organization_id)
    )
    settings_row = result.scalar_one_or_none()

    resolved = _deep_merge(
        DEFAULT_SETTINGS,
        _normalize_config(settings_row.config if settings_row else None),
        _normalize_config(data.config),
    )

    if settings_row:
        settings_row.config = resolved
    else:
        settings_row = OrgSettings(
            organization_id=user.organization_id,
            config=resolved,
        )
        db.add(settings_row)

    await db.commit()
    await db.refresh(settings_row)

    # Reload settings into the running application so changes take effect immediately
    from app.config import settings
    settings.load_from_db(settings_row.config)

    await log_audit(db, organization_id=user.organization_id, user_id=user.id,
                     action="update", resource_type="settings", resource_id=str(settings_row.id),
                     new_values={"updated_keys": list(data.config.keys())})

    return {
        "message": "Settings saved successfully",
        "config": _resolved_config(settings_row.config),
    }


@router.put("/organization")
async def update_organization_settings(
    data: dict[str, str],
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    """Update organization basic info (name, address, phone, email, kra_pin, logo_url)."""
    await db.refresh(user, ["organization"])
    org = user.organization
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    allowed_fields = {"name", "address", "phone", "email", "kra_pin", "logo_url"}
    for field, value in data.items():
        if field in allowed_fields and hasattr(org, field):
            setattr(org, field, value)

    await db.commit()
    await db.refresh(org)

    return {
        "message": "Organization updated",
        "organization": {
            "name": org.name,
            "address": org.address,
            "phone": org.phone,
            "email": org.email,
            "kra_pin": org.kra_pin,
            "logo_url": org.logo_url,
        },
    }
