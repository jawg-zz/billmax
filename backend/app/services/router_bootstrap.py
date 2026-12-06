"""Safe, reversible MikroTik router self-configuration ("bootstrap").

This is deliberately *not* subscription provisioning.  It only makes the
handful of changes a newly added router needs before BillMax can talk to it
and before the captive portal can be reached:

* allow the portal host through the hotspot walled garden,
* allow the RouterOS API ports from the BillMax server, and
* optionally register BillMax as a RADIUS client.

Every change is described as an action first (:func:`build_preview`) so an
administrator can review it, then applied on confirmation
(:func:`apply_bootstrap`).  Each created entry is tagged with
``billmax:bootstrap:<router_id>`` and recorded on the router so it can be
removed again by :func:`rollback_bootstrap`.  One failing action never aborts
the others.
"""

from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.router import Router
from app.provisioning.routeros import MikroTikBackend
from app.utils.security import decrypt_secret

WALLED_GARDEN_PATH = "/ip/hotspot/walled-garden"
FIREWALL_PATH = "/ip/firewall/filter"
RADIUS_PATH = "/radius"

API_PORTS = ("8728", "8729")

TAG_PREFIX = "billmax:bootstrap"


def bootstrap_tag(router: Router) -> str:
    return f"{TAG_PREFIX}:{router.id}"


def _build_backend(router: Router) -> MikroTikBackend:
    """Build a real backend from the saved router credentials."""
    return MikroTikBackend(
        host=router.ip_address,
        port=router.api_port,
        username=router.username,
        password=decrypt_secret(router.password_encrypted),
        use_tls=router.use_tls,
    )


def _host_from_url(value: str | None) -> str | None:
    """Extract a hostname from a URL, origin, or bare host string."""
    raw = (value or "").strip()
    if not raw:
        return None
    parsed = urlparse(raw if "://" in raw else f"//{raw}")
    return parsed.hostname or parsed.netloc or parsed.path or None


def _derive_portal_host(portal_host: str | None) -> str | None:
    if portal_host and portal_host.strip():
        return _host_from_url(portal_host)
    derived = _host_from_url(settings.MPESA_CALLBACK_URL)
    if derived:
        return derived
    for origin in settings.CORS_ORIGINS or []:
        derived = _host_from_url(origin)
        if derived:
            return derived
    return None


def _entry_matches(entry: dict, params: dict) -> bool:
    """Whether a RouterOS row already satisfies the desired parameters."""
    compared = False
    for key, value in params.items():
        if key == "comment":
            continue
        if key not in entry:
            continue
        compared = True
        if str(entry.get(key)) != str(value):
            return False
    if not compared:
        return False
    tag = params.get("comment")
    if tag and str(entry.get("comment") or "") == str(tag):
        return True
    return compared


async def _exists(
    backend: MikroTikBackend, path: str, params: dict, tag: str
) -> bool:
    rows = await backend.list_entries(path)
    for row in rows or []:
        if str(row.get("comment") or "") == str(tag):
            return True
        if _entry_matches(row, params):
            return True
    return False


def _make_action(
    *,
    action_id: str,
    title: str,
    description: str,
    risk: str,
    path: str,
    params: dict,
    exists: bool,
    blocked: bool = False,
    hint: str | None = None,
) -> dict:
    action = {
        "id": action_id,
        "title": title,
        "description": description,
        "risk": risk,
        "exists": exists,
        "blocked": blocked,
        "path": path,
        "params": params,
    }
    if hint:
        action["hint"] = hint
    return action


async def build_preview(
    router: Router,
    *,
    portal_host: str | None = None,
    server_ip: str | None = None,
    radius_secret: str | None = None,
    backend: MikroTikBackend | None = None,
) -> list[dict]:
    """Describe the changes needed to bootstrap ``router``.

    ``exists`` is derived from the live router; a missing ``portal_host`` or
    ``server_ip`` produces a blocked action with a hint instead of guessing.
    """
    backend = backend or _build_backend(router)
    tag = bootstrap_tag(router)
    actions: list[dict] = []

    resolved_portal = _derive_portal_host(portal_host)
    if resolved_portal:
        params = {
            "dst-host": resolved_portal,
            "action": "accept",
            "comment": tag,
        }
        actions.append(
            _make_action(
                action_id="walled_garden",
                title="Allow portal in hotspot walled garden",
                description=(
                    f"Allow guests to reach the captive portal host "
                    f"{resolved_portal} before they are authorized."
                ),
                risk="low",
                path=WALLED_GARDEN_PATH,
                params=params,
                exists=await _exists(backend, WALLED_GARDEN_PATH, params, tag),
            )
        )
    else:
        actions.append(
            _make_action(
                action_id="walled_garden",
                title="Allow portal in hotspot walled garden",
                description=(
                    "Allow guests to reach the captive portal before they are "
                    "authorized."
                ),
                risk="low",
                path=WALLED_GARDEN_PATH,
                params={},
                exists=False,
                blocked=True,
                hint=(
                    "Set portal_host, or configure MPESA_CALLBACK_URL / "
                    "CORS_ORIGINS with the portal URL."
                ),
            )
        )

    resolved_ip = (server_ip or "").strip() or None
    for port in API_PORTS:
        if resolved_ip:
            params = {
                "chain": "input",
                "protocol": "tcp",
                "dst-port": port,
                "src-address": f"{resolved_ip}/32",
                "action": "accept",
                "comment": tag,
            }
            actions.append(
                _make_action(
                    action_id=f"api_access_{port}",
                    title=f"Allow RouterOS API on TCP {port}",
                    description=(
                        f"Allow the BillMax server {resolved_ip} to reach the "
                        f"RouterOS API on TCP {port}."
                    ),
                    risk="medium",
                    path=FIREWALL_PATH,
                    params=params,
                    exists=await _exists(
                        backend, FIREWALL_PATH, params, tag
                    ),
                )
            )
        else:
            actions.append(
                _make_action(
                    action_id=f"api_access_{port}",
                    title=f"Allow RouterOS API on TCP {port}",
                    description=(
                        f"Allow the BillMax server to reach the RouterOS API "
                        f"on TCP {port}."
                    ),
                    risk="medium",
                    path=FIREWALL_PATH,
                    params={},
                    exists=False,
                    blocked=True,
                    hint="Provide the BillMax server's public IP.",
                )
            )

    if radius_secret:
        if resolved_ip:
            params = {
                "address": resolved_ip,
                "secret": radius_secret,
                "service": "hotspot,ppp",
                "comment": tag,
            }
            actions.append(
                _make_action(
                    action_id="radius",
                    title="Register BillMax as a RADIUS client",
                    description=(
                        f"Add the BillMax server {resolved_ip} as a RADIUS "
                        f"client for hotspot and PPP."
                    ),
                    risk="medium",
                    path=RADIUS_PATH,
                    params=params,
                    exists=await _exists(backend, RADIUS_PATH, params, tag),
                )
            )
        else:
            actions.append(
                _make_action(
                    action_id="radius",
                    title="Register BillMax as a RADIUS client",
                    description=(
                        "Add the BillMax server as a RADIUS client for hotspot "
                        "and PPP."
                    ),
                    risk="medium",
                    path=RADIUS_PATH,
                    params={},
                    exists=False,
                    blocked=True,
                    hint="Provide the BillMax server's public IP.",
                )
            )

    return actions


def _merge_entries(existing: list | None, created: list[dict]) -> list[dict]:
    merged = [item for item in (existing or []) if isinstance(item, dict)]
    seen = {
        (item.get("path"), item.get("entry_id"))
        for item in merged
        if item.get("entry_id")
    }
    for item in created:
        key = (item.get("path"), item.get("entry_id"))
        if item.get("entry_id") and key in seen:
            continue
        merged.append(item)
        if item.get("entry_id"):
            seen.add(key)
    return merged


async def apply_bootstrap(
    db: AsyncSession,
    router: Router,
    actions: list[dict],
    *,
    backend: MikroTikBackend | None = None,
) -> dict:
    """Execute the selected preview actions and remember what was created.

    Existing entries are skipped, and a failure on one action is recorded
    without preventing the remaining actions from being attempted.
    """
    backend = backend or _build_backend(router)
    applied: list[str] = []
    skipped: list[str] = []
    errors: list[dict] = []
    created: list[dict] = []

    for action in actions or []:
        action_id = action.get("id")
        if action.get("blocked"):
            errors.append(
                {
                    "id": action_id,
                    "error": action.get("hint")
                    or "Action requires more configuration",
                }
            )
            continue
        if action.get("exists"):
            skipped.append(action_id)
            continue

        path = action.get("path")
        params = dict(action.get("params") or {})
        result = await backend.add_entry(path, **params)
        if result.get("success"):
            applied.append(action_id)
            created.append(
                {
                    "action_id": action_id,
                    "title": action.get("title"),
                    "path": path,
                    "entry_id": result.get("id"),
                    "params": params,
                }
            )
        else:
            errors.append(
                {
                    "id": action_id,
                    "error": result.get("error") or "Failed to add entry",
                }
            )

    router.bootstrap_entries = _merge_entries(
        router.bootstrap_entries, created
    )
    router.bootstrap_applied_at = datetime.now(timezone.utc)
    try:
        await db.commit()
        await db.refresh(router)
    except Exception as exc:  # pragma: no cover - defensive
        await db.rollback()
        errors.append({"id": None, "error": f"Failed to save bootstrap state: {exc}"})

    return {
        "success": not errors,
        "applied": applied,
        "skipped": skipped,
        "errors": errors,
        "entries": created,
    }


async def rollback_bootstrap(
    db: AsyncSession,
    router: Router,
    *,
    backend: MikroTikBackend | None = None,
) -> dict:
    """Remove every entry BillMax created for this router, best effort."""
    backend = backend or _build_backend(router)
    tag = bootstrap_tag(router)
    removed: list[str] = []
    errors: list[dict] = []

    for entry in list(router.bootstrap_entries or []):
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        entry_id = entry.get("entry_id")

        if not entry_id:
            rows = await backend.list_entries(path)
            for row in rows or []:
                if str(row.get("comment") or "") == tag:
                    entry_id = row.get(".id")
                    break

        if not entry_id:
            errors.append(
                {
                    "path": path,
                    "id": None,
                    "error": "Entry id is unknown",
                }
            )
            continue

        result = await backend.remove_entry(path, entry_id)
        if result.get("success"):
            removed.append(entry_id)
        else:
            errors.append(
                {
                    "path": path,
                    "id": entry_id,
                    "error": result.get("error") or "Failed to remove entry",
                }
            )

    router.bootstrap_entries = None
    router.bootstrap_applied_at = None
    try:
        await db.commit()
        await db.refresh(router)
    except Exception as exc:  # pragma: no cover - defensive
        await db.rollback()
        errors.append({"path": None, "id": None, "error": str(exc)})

    return {
        "success": not errors,
        "removed": removed,
        "errors": errors,
    }
