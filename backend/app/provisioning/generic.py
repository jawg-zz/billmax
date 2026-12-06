"""Monitor-only driver for generic (non-RouterOS) devices.

Some deployments front subscribers with consumer ONT/ONU devices (for example
a GPON ONT with a web UI at ``192.168.100.1``).  These devices have no stable
API for provisioning, so BillMax treats them as first-class routers for
health, monitoring and diagnostics only.  Provisioning is delegated to RADIUS
or a supported driver, never faked here.
"""

import asyncio
import re
import socket
import time

import httpx

from app.provisioning.base import ProvisioningBackend

MONITOR_ONLY_ERROR = (
    "Generic devices are monitor-only; configure provisioning via RADIUS or a "
    "supported driver."
)

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


class GenericHttpBackend(ProvisioningBackend):
    """Reachability driver for any device that serves an HTTP(S) web UI."""

    name = "generic_http"

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        use_tls: bool = False,
        timeout: float = 6.0,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.timeout = timeout

    # -- helpers ---------------------------------------------------------

    @property
    def scheme(self) -> str:
        return "https" if self.use_tls else "http"

    def effective_port(self) -> int:
        return int(self.port or (443 if self.use_tls else 80))

    def _url(self, path: str = "/") -> str:
        host = self.host or "127.0.0.1"
        return f"{self.scheme}://{host}:{self.effective_port()}{path}"

    def _auth(self) -> tuple[str, str] | None:
        if self.username and self.password:
            return (self.username, self.password)
        return None

    @staticmethod
    def _extract_title(text: str | None) -> str | None:
        match = _TITLE_RE.search(text or "")
        if not match:
            return None
        title = re.sub(r"\s+", " ", match.group(1)).strip()
        return title or None

    @staticmethod
    def _tcp_connect(host: str, port: int, timeout: float = 3.0) -> bool:
        with socket.create_connection((host, port), timeout=timeout):
            return True

    async def _tcp_check(self) -> tuple[bool, int]:
        started = time.perf_counter()
        try:
            await asyncio.to_thread(
                self._tcp_connect, self.host or "127.0.0.1", self.effective_port()
            )
            reachable = True
        except Exception:
            reachable = False
        latency_ms = int((time.perf_counter() - started) * 1000)
        return reachable, latency_ms

    async def _http_probe(self) -> dict:
        """GET the device root, falling back to ``/login``.

        Any HTTP response (including 301/401/403) proves the device is
        reachable, so status codes are never treated as failures.
        """
        started = time.perf_counter()
        last_error: Exception | None = None
        auth = self._auth()
        try:
            async with httpx.AsyncClient(
                verify=False,
                follow_redirects=False,
                timeout=self.timeout,
            ) as client:
                for path in ("/", "/login"):
                    try:
                        response = await client.get(self._url(path), auth=auth)
                    except Exception as exc:  # transport errors, timeouts, TLS
                        last_error = exc
                        continue
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    return {
                        "reachable": True,
                        "http_status": response.status_code,
                        "title": self._extract_title(response.text),
                        "server": response.headers.get("server"),
                        "latency_ms": latency_ms,
                        "error": None,
                    }
        except Exception as exc:  # pragma: no cover - client construction guard
            last_error = exc

        return {
            "reachable": False,
            "http_status": None,
            "title": None,
            "server": None,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "error": last_error,
        }

    # -- reachability ----------------------------------------------------

    async def test_connection(self) -> dict:
        """Never raise: report HTTP reachability, then fall back to TCP."""
        probe = await self._http_probe()
        details = {
            "reachable": probe["reachable"],
            "http_status": probe["http_status"],
            "title": probe["title"],
            "server": probe["server"],
            "latency_ms": probe["latency_ms"],
            "tls": self.use_tls,
            "port": self.effective_port(),
        }

        if probe["reachable"]:
            status = probe["http_status"]
            return {
                "success": True,
                "message": f"Device responded with HTTP {status}",
                "details": details,
            }

        error = probe.get("error")
        error_text = str(error) if error else "Connection failed"
        tcp_reachable, tcp_latency = await self._tcp_check()
        details["reachable"] = tcp_reachable
        details["latency_ms"] = tcp_latency
        details["tcp_only"] = True

        if tcp_reachable:
            return {
                "success": True,
                "message": (
                    "Device is reachable over TCP but did not answer HTTP(S)"
                ),
                "details": details,
                "error": error_text,
            }

        return {
            "success": False,
            "message": f"Connection failed: {error_text}",
            "error": error_text,
            "details": details,
        }

    async def collect_state(self) -> dict:
        """Return a compact, JSON-friendly health snapshot."""
        probe = await self._http_probe()
        return {
            "success": probe["reachable"],
            "reachable": probe["reachable"],
            "latency_ms": probe["latency_ms"],
            "http_status": probe["http_status"],
            "title": probe["title"],
            "server": probe["server"],
        }

    async def ping(self, address: str, count: int = 4) -> dict:
        """TCP reachability check (no raw ICMP privileges required)."""
        host, port = self._split_address(address)
        started = time.perf_counter()
        try:
            await asyncio.to_thread(self._tcp_connect, host, port)
            reachable = True
        except Exception:
            reachable = False
        latency_ms = int((time.perf_counter() - started) * 1000)
        return {
            "success": reachable,
            "reachable": reachable,
            "address": address,
            "port": port,
            "latency_ms": latency_ms,
        }

    def _split_address(self, address: str) -> tuple[str, int]:
        host = (address or self.host or "127.0.0.1").strip()
        port = self.effective_port()
        if ":" in host and host.rsplit(":", 1)[1].isdigit():
            host, raw_port = host.rsplit(":", 1)
            port = int(raw_port)
        return host, port

    # -- provisioning is intentionally disabled --------------------------

    @staticmethod
    def _monitor_only() -> dict:
        return {"success": False, "error": MONITOR_ONLY_ERROR}

    async def provision(
        self, username: str, password: str, download_speed: int, upload_speed: int
    ) -> dict:
        return self._monitor_only()

    async def suspend(self, username: str) -> dict:
        return self._monitor_only()

    async def restore(self, username: str) -> dict:
        return self._monitor_only()

    async def change_speed(
        self, username: str, download_speed: int, upload_speed: int
    ) -> dict:
        return self._monitor_only()

    async def deprovision(self, username: str) -> dict:
        return self._monitor_only()


class UnsupportedRouterBackend(ProvisioningBackend):
    """Backend for router rows whose type has no provisioning driver.

    It never mutates anything; every operation returns an explicit,
    type-specific failure so callers cannot silently treat a no-op as success.
    """

    name = "monitor_only"

    def __init__(self, router_type: str | None):
        self.router_type = router_type or "unknown"

    def _failure(self) -> dict:
        return {
            "success": False,
            "error": (
                f"Router type '{self.router_type}' supports monitoring only "
                "(no provisioning driver). Use RADIUS or a supported driver."
            ),
        }

    async def provision(
        self, username: str, password: str, download_speed: int, upload_speed: int
    ) -> dict:
        return self._failure()

    async def suspend(self, username: str) -> dict:
        return self._failure()

    async def restore(self, username: str) -> dict:
        return self._failure()

    async def change_speed(
        self, username: str, download_speed: int, upload_speed: int
    ) -> dict:
        return self._failure()

    async def deprovision(self, username: str) -> dict:
        return self._failure()
