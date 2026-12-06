import asyncio
import ssl

from librouteros import connect

from app.config import settings
from app.provisioning.base import ProvisioningBackend


def _unverified_ssl_context() -> ssl.SSLContext:
    """Build an SSL context for RouterOS API-SSL.

    RouterOS ships a self-signed certificate that is unique per device and is
    not issued by a public CA, so hostname and certificate verification are
    intentionally disabled.  This protects against accidental plaintext API
    traffic (the password is still sent over TLS), but it does *not* protect
    against an active man-in-the-middle.  Prefer a VPN or private network
    between BillMax and the router when confidentiality matters.
    """
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def _table_base(path: str) -> str:
    """Normalise a RouterOS table path by removing an operation suffix."""
    base = (path or "").strip().rstrip("/")
    for suffix in ("/print", "/add", "/remove", "/set"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return base.rstrip("/")


class MikroTikBackend(ProvisioningBackend):
    name = "routeros"

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        use_tls: bool = False,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.use_tls = use_tls

    def _get_connection(self):
        ssl_wrapper = None
        if self.use_tls:
            ssl_wrapper = _unverified_ssl_context().wrap_socket
        return connect(
            host=self.host or settings.ROUTEROS_HOST or "127.0.0.1",
            port=self.port or settings.ROUTEROS_PORT or 8728,
            username=self.username or settings.ROUTEROS_USERNAME or "admin",
            password=self.password or settings.ROUTEROS_PASSWORD or "",
            timeout=10,
            ssl_wrapper=ssl_wrapper,
        )

    async def _call(self, method: str, *args, **kwargs) -> dict:
        api = None
        try:
            api = await asyncio.to_thread(self._get_connection)
            if method == "add_ppp_secret":
                result = await asyncio.to_thread(
                    lambda: api("/ppp/secret/add", **kwargs)
                )
            elif method == "enable_ppp_secret":
                result = await asyncio.to_thread(
                    lambda: api("/ppp/secret/enable", **kwargs)
                )
            elif method == "disable_ppp_secret":
                result = await asyncio.to_thread(
                    lambda: api("/ppp/secret/disable", **kwargs)
                )
            elif method == "remove_ppp_secret":
                result = await asyncio.to_thread(
                    lambda: api("/ppp/secret/remove", **kwargs)
                )
            elif method == "set_queue":
                result = await asyncio.to_thread(
                    lambda: api("/queue/simple/set", **kwargs)
                )
            elif method == "add_queue":
                result = await asyncio.to_thread(
                    lambda: api("/queue/simple/add", **kwargs)
                )
            elif method == "remove_queue":
                result = await asyncio.to_thread(
                    lambda: api("/queue/simple/remove", **kwargs)
                )
            else:
                raise ValueError(f"Unknown method: {method}")
            return {"success": True, "result": str(result)}
        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def _detect_services(self, api) -> dict:
        """Best-effort detection of the services configured on the router."""

        async def _exists(paths: tuple[str, ...]) -> bool:
            for path in paths:
                try:
                    await asyncio.to_thread(lambda p=path: list(api(p)))
                    return True
                except Exception:
                    continue
            return False

        return {
            "hotspot": await _exists(
                ("/ip/hotspot/server/print", "/ip/hotspot/print")
            ),
            "ppp": await _exists(
                ("/ppp/secret/print", "/interface/pppoe-server/print")
            ),
            "dhcp": await _exists(("/ip/dhcp-server/print",)),
            "wireless": await _exists(("/interface/wireless/print",)),
        }

    async def test_connection(self) -> dict:
        api = None
        try:
            api = await asyncio.to_thread(self._get_connection)

            identity_rows = await asyncio.to_thread(
                lambda: list(api("/system/identity/print"))
            )
            name = (
                identity_rows[0].get("name")
                if identity_rows
                else None
            ) or "MikroTik"

            resource: dict = {}
            try:
                resource_rows = await asyncio.to_thread(
                    lambda: list(api("/system/resource/print"))
                )
                if resource_rows:
                    resource = resource_rows[0]
            except Exception:
                resource = {}

            services = await self._detect_services(api)
            details = {
                "identity": name,
                "version": resource.get("version"),
                "board_name": resource.get("board-name"),
                "uptime": resource.get("uptime"),
                "services": services,
            }
            return {
                "success": True,
                "message": f"Successfully connected to MikroTik router ({name})",
                "details": details,
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Connection failed: {e}",
                "error": str(e),
            }
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def collect_state(self) -> dict:
        """Read PPP, DHCP and hotspot tables needed for CPE diagnostics.

        Each endpoint is queried independently so a missing service (for
        example hotspot not configured) does not fail the whole call.
        """
        api = None
        state: dict = {
            "success": True,
            "ppp_active": [],
            "dhcp_leases": [],
            "hotspot_active": [],
            "error": None,
        }
        endpoints = {
            "ppp_active": "/ppp/active/print",
            "dhcp_leases": "/ip/dhcp-server/lease/print",
            "hotspot_active": "/ip/hotspot/active/print",
        }
        try:
            api = await asyncio.to_thread(self._get_connection)
            for key, path in endpoints.items():
                try:
                    state[key] = await asyncio.to_thread(
                        lambda p=path: list(api(p))
                    )
                except Exception:
                    state[key] = []
            return state
        except Exception as e:
            state["success"] = False
            state["error"] = str(e)
            return state
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def add_hotspot_binding(
        self, mac: str, ip: str | None = None, comment: str | None = None
    ) -> dict:
        """Create an ``/ip/hotspot/ip-binding`` bypass for a device.

        Idempotent: when a binding already exists for the MAC address it is
        returned instead of creating a duplicate.  Never raises.
        """
        api = None
        target = (mac or "").strip()
        if not target:
            return {"success": False, "error": "MAC address is required"}
        try:
            api = await asyncio.to_thread(self._get_connection)
            bindings = await asyncio.to_thread(
                lambda: list(api("/ip/hotspot/ip-binding/print"))
            )
            wanted = target.lower()
            for binding in bindings:
                if str(binding.get("mac-address") or "").strip().lower() == wanted:
                    return {
                        "success": True,
                        "existing": True,
                        "id": binding.get(".id"),
                        "binding": binding,
                    }

            params = {"type": "bypassed", "mac-address": target}
            if ip:
                params["address"] = ip
            if comment:
                params["comment"] = comment
            added = await asyncio.to_thread(
                lambda: list(api("/ip/hotspot/ip-binding/add", **params))
            )
            return {
                "success": True,
                "existing": False,
                "id": added[0].get(".id") if added else None,
                "binding": added[0] if added else None,
            }
        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def remove_hotspot_binding(
        self, mac: str, comment: str | None = None
    ) -> dict:
        """Remove hotspot IP bindings matching the MAC address or comment.

        A missing binding is treated as success.  Never raises.
        """
        api = None
        target = (mac or "").strip().lower()
        try:
            api = await asyncio.to_thread(self._get_connection)
            bindings = await asyncio.to_thread(
                lambda: list(api("/ip/hotspot/ip-binding/print"))
            )
            removed: list[str] = []
            for binding in bindings:
                mac_matches = target and (
                    str(binding.get("mac-address") or "").strip().lower() == target
                )
                comment_matches = bool(comment) and (
                    str(binding.get("comment") or "") == str(comment)
                )
                if not (mac_matches or comment_matches):
                    continue
                binding_id = binding.get(".id")
                if binding_id is None:
                    continue
                await asyncio.to_thread(
                    lambda bid=binding_id: list(
                        api("/ip/hotspot/ip-binding/remove", **{".id": bid})
                    )
                )
                removed.append(binding_id)
            return {"success": True, "removed": len(removed), "ids": removed}
        except Exception as e:
            return {"success": False, "error": str(e), "removed": 0}
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def kick_hotspot_active(self, mac: str) -> dict:
        """Best-effort removal of an active hotspot session for a MAC."""
        api = None
        target = (mac or "").strip().lower()
        if not target:
            return {"success": True, "kicked": 0, "ids": []}
        try:
            api = await asyncio.to_thread(self._get_connection)
            sessions = await asyncio.to_thread(
                lambda: list(api("/ip/hotspot/active/print"))
            )
            kicked: list[str] = []
            for session in sessions:
                if str(session.get("mac-address") or "").strip().lower() != target:
                    continue
                session_id = session.get(".id")
                if session_id is None:
                    continue
                await asyncio.to_thread(
                    lambda sid=session_id: list(
                        api("/ip/hotspot/active/remove", **{".id": sid})
                    )
                )
                kicked.append(session_id)
            return {"success": True, "kicked": len(kicked), "ids": kicked}
        except Exception as e:
            return {"success": False, "error": str(e), "kicked": 0}
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def ping(self, address: str, count: int = 4) -> dict:
        """Ping an address from the router and return the raw summary row."""
        api = None
        try:
            api = await asyncio.to_thread(self._get_connection)
            rows = await asyncio.to_thread(
                lambda: list(api("/ping", address=address, count=str(count)))
            )
            summary = {}
            for row in rows:
                if any(k in row for k in ("avg-rtt", "packet-loss", "received")):
                    summary = row
            return {"success": True, "summary": summary}
        except Exception as e:
            return {"success": False, "error": str(e), "summary": {}}
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def list_entries(self, path: str) -> list[dict]:
        """Return every row in a RouterOS table. Never raises."""
        api = None
        base = _table_base(path)
        if not base:
            return []
        try:
            api = await asyncio.to_thread(self._get_connection)
            rows = await asyncio.to_thread(
                lambda: list(api(f"{base}/print"))
            )
            return [dict(row) for row in rows]
        except Exception:
            return []
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def add_entry(self, path: str, **attrs) -> dict:
        """Add a row to a RouterOS table. Never raises."""
        api = None
        base = _table_base(path)
        if not base:
            return {"success": False, "error": "A table path is required"}
        try:
            api = await asyncio.to_thread(self._get_connection)
            added = await asyncio.to_thread(
                lambda: list(api(f"{base}/add", **attrs))
            )
            row = added[0] if added else {}
            return {
                "success": True,
                "id": row.get(".id"),
                "entry": row,
            }
        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def remove_entry(self, path: str, entry_id: str) -> dict:
        """Remove a single RouterOS table row by its ``.id``. Never raises."""
        api = None
        base = _table_base(path)
        if not base or not entry_id:
            return {
                "success": False,
                "error": "A table path and entry id are required",
            }
        try:
            api = await asyncio.to_thread(self._get_connection)
            await asyncio.to_thread(
                lambda: list(api(f"{base}/remove", **{".id": entry_id}))
            )
            return {"success": True, "id": entry_id}
        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            if api:
                await asyncio.to_thread(api.close)

    async def provision(
        self, username: str, password: str, download_speed: int, upload_speed: int
    ) -> dict:
        secret_res = await self._call(
            "add_ppp_secret",
            name=username,
            password=password,
            service="pppoe",
        )
        if not secret_res.get("success"):
            return secret_res
        queue_res = await self._call(
            "add_queue",
            name=f"queue-{username}",
            target=username,
            max_limit=f"{upload_speed}M/{download_speed}M",
        )
        return {"success": True, "secret": secret_res, "queue": queue_res}

    async def suspend(self, username: str) -> dict:
        return await self._call("disable_ppp_secret", numbers=username)

    async def restore(self, username: str) -> dict:
        return await self._call("enable_ppp_secret", numbers=username)

    async def change_speed(
        self, username: str, download_speed: int, upload_speed: int
    ) -> dict:
        return await self._call(
            "set_queue",
            numbers=f"queue-{username}",
            max_limit=f"{upload_speed}M/{download_speed}M",
        )

    async def deprovision(self, username: str) -> dict:
        await self._call("remove_queue", numbers=f"queue-{username}")
        return await self._call("remove_ppp_secret", numbers=username)


class MockMikroTikBackend(ProvisioningBackend):
    name = "mock_routeros"

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password

    async def test_connection(self) -> dict:
        target = self.host or "127.0.0.1"
        return {"success": True, "message": f"Successfully connected to router at {target} (mock)"}

    async def collect_state(self) -> dict:
        return {
            "success": True,
            "ppp_active": [
                {
                    "name": "mock-user",
                    "address": "10.10.0.10",
                    "uptime": "1h2m3s",
                    "caller-id": "AA:BB:CC:DD:EE:FF",
                }
            ],
            "dhcp_leases": [
                {
                    "address": "10.10.0.10",
                    "mac-address": "AA:BB:CC:DD:EE:FF",
                    "status": "bound",
                    "last-seen": "10s",
                    "host-name": "mock-cpe",
                }
            ],
            "hotspot_active": [],
            "error": None,
        }

    async def ping(self, address: str, count: int = 4) -> dict:
        return {
            "success": True,
            "summary": {
                "sent": str(count),
                "received": str(count),
                "packet-loss": "0%",
                "min-rtt": "5ms",
                "avg-rtt": "8ms",
                "max-rtt": "12ms",
            },
        }

    async def provision(
        self, username: str, password: str, download_speed: int, upload_speed: int
    ) -> dict:
        return {
            "success": True,
            "username": username,
            "action": "provision",
            "speed": f"{download_speed}/{upload_speed}",
            "router_host": self.host or "default",
        }

    async def suspend(self, username: str) -> dict:
        return {
            "success": True,
            "username": username,
            "action": "suspend",
            "router_host": self.host or "default",
        }

    async def restore(self, username: str) -> dict:
        return {
            "success": True,
            "username": username,
            "action": "restore",
            "router_host": self.host or "default",
        }

    async def change_speed(
        self, username: str, download_speed: int, upload_speed: int
    ) -> dict:
        return {
            "success": True,
            "username": username,
            "action": "change_speed",
            "speed": f"{download_speed}/{upload_speed}",
            "router_host": self.host or "default",
        }

    async def deprovision(self, username: str) -> dict:
        return {
            "success": True,
            "username": username,
            "action": "deprovision",
            "router_host": self.host or "default",
        }
