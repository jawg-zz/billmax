"""SMS delivery through pluggable gateways.

Supported providers:

* ``generic_http``   - any HTTP gateway configured with a URL, method, headers,
  a body template and a success check.
* ``africastalking`` - Africa's Talking messaging API.
* ``twilio``         - Twilio Programmable SMS.

The body template recognises ``{phone}``, ``{message}`` and ``{sender_id}``
placeholders.  When the template looks like JSON (or ``body_is_json`` is set)
the substituted values are JSON-escaped so arbitrary message text cannot break
the payload.
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.notification import Notification
from app.models.settings import OrgSettings

AFRICASTALKING_URL = "https://api.africastalking.com/version1/messaging"
TWILIO_URL_TEMPLATE = (
    "https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
)

DEFAULT_GENERIC_BODY = (
    '{"to": "{phone}", "message": "{message}", "sender": "{sender_id}"}'
)


def _dig(config: dict[str, Any] | None, *keys: str, default: Any = None) -> Any:
    current: Any = config
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on", "enabled"}


def is_sms_enabled(config: dict[str, Any] | None) -> bool:
    """Return whether the resolved SMS config has delivery enabled."""
    if not config:
        return bool(settings.SMS_ENABLED)
    return _as_bool(config.get("enabled"), default=settings.SMS_ENABLED)


def _deep_merge(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    result = {key: (dict(value) if isinstance(value, dict) else value) for key, value in base.items()}
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _parse_headers(value: Any) -> dict[str, str]:
    if not value:
        return {}
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items()}
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            parsed = None
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items()}
        headers: dict[str, str] = {}
        for line in value.splitlines():
            if ":" in line:
                key, raw = line.split(":", 1)
                headers[key.strip()] = raw.strip()
        return headers
    return {}


def _parse_status_codes(value: Any) -> set[int]:
    if value is None or value == "":
        return set()
    if isinstance(value, int):
        return {value}
    codes: set[int] = set()
    for token in str(value).replace(",", " ").split():
        try:
            codes.add(int(token))
        except ValueError:
            continue
    return codes


def _render_body(template: str, values: dict[str, str], json_mode: bool) -> str:
    rendered = template
    for key, value in values.items():
        replacement = json.dumps(str(value))[1:-1] if json_mode else str(value)
        rendered = rendered.replace("{" + key + "}", replacement)
    return rendered


def _config_from_settings() -> dict[str, Any]:
    return {
        "enabled": settings.SMS_ENABLED,
        "provider": settings.SMS_PROVIDER,
        "sender_id": settings.SMS_SENDER_ID,
        "generic_http": {
            "url": settings.SMS_API_URL,
            "method": settings.SMS_API_METHOD,
            "headers": settings.SMS_API_HEADERS,
            "body_template": settings.SMS_BODY_TEMPLATE,
            "success_status_codes": settings.SMS_SUCCESS_STATUS_CODES,
            "success_contains": settings.SMS_SUCCESS_CONTAINS,
        },
        "africastalking": {
            "username": settings.AFRICASTALKING_USERNAME,
            "api_key": settings.AFRICASTALKING_API_KEY,
            "url": settings.AFRICASTALKING_URL,
        },
        "twilio": {
            "account_sid": settings.TWILIO_ACCOUNT_SID,
            "auth_token": settings.TWILIO_AUTH_TOKEN,
            "from_number": settings.TWILIO_FROM_NUMBER,
        },
    }


def resolve_sms_config(config: dict[str, Any] | None) -> dict[str, Any]:
    """Normalise a stored org config's ``sms`` section onto env defaults."""
    resolved = _config_from_settings()
    if not config:
        return resolved

    sms = config.get("sms")
    if isinstance(sms, dict):
        resolved = _deep_merge(resolved, sms)

    # Legacy flat keys written by older clients.
    legacy = {
        "sms_enabled": ("enabled",),
        "sms_provider": ("provider",),
        "sms_sender_id": ("sender_id",),
        "sms_api_url": ("generic_http", "url"),
        "sms_api_method": ("generic_http", "method"),
        "sms_api_headers": ("generic_http", "headers"),
        "sms_body_template": ("generic_http", "body_template"),
        "sms_success_status_codes": ("generic_http", "success_status_codes"),
        "sms_success_contains": ("generic_http", "success_contains"),
        "africastalking_username": ("africastalking", "username"),
        "africastalking_api_key": ("africastalking", "api_key"),
        "twilio_account_sid": ("twilio", "account_sid"),
        "twilio_auth_token": ("twilio", "auth_token"),
        "twilio_from_number": ("twilio", "from_number"),
    }
    for flat_key, path in legacy.items():
        if flat_key not in config:
            continue
        if len(path) == 1:
            resolved[path[0]] = config[flat_key]
        else:
            resolved.setdefault(path[0], {})[path[1]] = config[flat_key]
    return resolved


async def get_sms_config(
    db: AsyncSession, organization_id: uuid.UUID
) -> dict[str, Any]:
    result = await db.execute(
        select(OrgSettings).where(OrgSettings.organization_id == organization_id)
    )
    row = result.scalar_one_or_none()
    config = row.config if row else None
    return resolve_sms_config(config)


async def _send_generic_http(
    sms_cfg: dict[str, Any], phone: str, message: str, sender_id: str | None
) -> tuple[bool, str | None]:
    cfg = _dig(sms_cfg, "generic_http", default={}) or {}
    url = cfg.get("url") or ""
    if not url:
        return False, "generic_http.url is not configured"

    method = str(cfg.get("method") or "POST").upper()
    headers = _parse_headers(cfg.get("headers"))
    template = cfg.get("body_template") or DEFAULT_GENERIC_BODY
    json_mode = _as_bool(
        cfg.get("body_is_json"),
        default=template.strip().startswith(("{", "[")),
    )
    if not any(
        key in headers for key in ("Content-Type", "content-type")
    ):
        headers["Content-Type"] = (
            "application/json" if json_mode else "text/plain"
        )

    body = _render_body(
        template,
        {
            "phone": phone,
            "message": message,
            "sender_id": sender_id or "",
        },
        json_mode,
    )

    request_kwargs: dict[str, Any] = {"headers": headers, "timeout": 15}
    if json_mode:
        try:
            request_kwargs["json"] = json.loads(body)
        except (TypeError, ValueError) as exc:
            return False, f"Invalid JSON body template: {exc}"
    else:
        request_kwargs["content"] = body

    async with AsyncClient() as client:
        response = await client.request(method, url, **request_kwargs)

    status = response.status_code
    expected_codes = _parse_status_codes(cfg.get("success_status_codes"))
    if expected_codes:
        if status not in expected_codes:
            return False, f"Gateway returned HTTP {status}: {response.text[:300]}"
    elif not 200 <= status < 300:
        return False, f"Gateway returned HTTP {status}: {response.text[:300]}"

    contains = cfg.get("success_contains")
    if contains and contains not in response.text:
        return False, (
            f"Response did not contain success marker {contains!r}: "
            f"{response.text[:300]}"
        )
    return True, None


async def _send_africastalking(
    sms_cfg: dict[str, Any], phone: str, message: str, sender_id: str | None
) -> tuple[bool, str | None]:
    cfg = _dig(sms_cfg, "africastalking", default={}) or {}
    username = cfg.get("username") or ""
    api_key = cfg.get("api_key") or ""
    if not username or not api_key:
        return False, "Africa's Talking username/api_key is not configured"

    data = {"username": username, "to": phone, "message": message}
    if sender_id:
        data["from"] = sender_id

    async with AsyncClient() as client:
        response = await client.post(
            cfg.get("url") or AFRICASTALKING_URL,
            headers={
                "apiKey": api_key,
                "Accept": "application/json",
            },
            data=data,
            timeout=15,
        )

    if not 200 <= response.status_code < 300:
        return False, f"Africa's Talking returned HTTP {response.status_code}: {response.text[:300]}"

    try:
        payload = response.json()
    except (TypeError, ValueError):
        return True, None

    recipients = _dig(payload, "SMSMessageData", "Recipients", default=None)
    if isinstance(recipients, list) and recipients:
        failed = [
            r for r in recipients if str(r.get("status", "")).lower() != "success"
        ]
        if failed:
            return False, f"Africa's Talking rejected recipient: {failed[0]}"
    return True, None


async def _send_twilio(
    sms_cfg: dict[str, Any], phone: str, message: str, sender_id: str | None
) -> tuple[bool, str | None]:
    cfg = _dig(sms_cfg, "twilio", default={}) or {}
    account_sid = cfg.get("account_sid") or ""
    auth_token = cfg.get("auth_token") or ""
    from_number = cfg.get("from_number") or sender_id or ""
    if not account_sid or not auth_token or not from_number:
        return False, "Twilio account_sid/auth_token/from_number is not configured"

    url = cfg.get("url") or TWILIO_URL_TEMPLATE.format(account_sid=account_sid)
    async with AsyncClient() as client:
        response = await client.post(
            url,
            auth=(account_sid, auth_token),
            data={"To": phone, "From": from_number, "Body": message},
            timeout=15,
        )

    if 200 <= response.status_code < 300:
        return True, None
    return False, f"Twilio returned HTTP {response.status_code}: {response.text[:300]}"


async def send_sms_via_config(
    sms_cfg: dict[str, Any],
    phone: str,
    message: str,
    sender_id: str | None = None,
) -> tuple[bool, str | None]:
    """Deliver one SMS using the resolved SMS config, returning (ok, error)."""
    provider = str(sms_cfg.get("provider") or "generic_http").strip().lower()
    sender = sender_id or sms_cfg.get("sender_id")

    try:
        if provider in {"generic", "generic_http", "http"}:
            return await _send_generic_http(sms_cfg, phone, message, sender)
        if provider in {"africastalking", "africa's talking", "at"}:
            return await _send_africastalking(sms_cfg, phone, message, sender)
        if provider == "twilio":
            return await _send_twilio(sms_cfg, phone, message, sender)
        return False, f"Unknown SMS provider: {provider}"
    except Exception as exc:  # pragma: no cover - network failures
        return False, str(exc)[:500]


async def send_sms(
    db: AsyncSession,
    organization_id: uuid.UUID,
    customer_id: uuid.UUID | None,
    recipient: str,
    message: str,
    config: dict[str, Any] | None = None,
    subject: str = "SMS Message",
) -> bool:
    """Send an SMS and record a Notification row (caller commits)."""
    if config is None:
        config = await get_sms_config(db, organization_id)

    if not is_sms_enabled(config):
        db.add(
            Notification(
                organization_id=organization_id,
                customer_id=customer_id,
                recipient=recipient,
                subject=subject,
                body=message,
                channel="sms",
                status="pending",
                error_message="SMS integration not configured",
            )
        )
        return False

    sent, error_message = await send_sms_via_config(config, recipient, message)

    db.add(
        Notification(
            organization_id=organization_id,
            customer_id=customer_id,
            recipient=recipient,
            subject=subject,
            body=message,
            channel="sms",
            status="sent" if sent else "failed",
            sent_at=datetime.now(timezone.utc) if sent else None,
            error_message=error_message,
        )
    )
    return sent
