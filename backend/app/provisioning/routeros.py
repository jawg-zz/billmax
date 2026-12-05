import asyncio

from librouteros import connect

from app.config import settings
from app.provisioning.base import ProvisioningBackend


class MikroTikBackend(ProvisioningBackend):
    name = "routeros"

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

    def _get_connection(self):
        return connect(
            host=self.host or settings.ROUTEROS_HOST or "127.0.0.1",
            port=self.port or settings.ROUTEROS_PORT or 8728,
            username=self.username or settings.ROUTEROS_USERNAME or "admin",
            password=self.password or settings.ROUTEROS_PASSWORD or "",
            timeout=10,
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

    async def test_connection(self) -> dict:
        api = None
        try:
            api = await asyncio.to_thread(self._get_connection)
            identity = await asyncio.to_thread(lambda: list(api("/system/identity/print")))
            name = identity[0].get("name", "MikroTik") if identity else "MikroTik"
            return {"success": True, "message": f"Successfully connected to MikroTik router ({name})"}
        except Exception as e:
            return {"success": False, "message": f"Connection failed: {e}"}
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
