from __future__ import annotations

import json
import logging
import mimetypes
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit

from weavien.contracts import ResourceContentPort

logger = logging.getLogger(__name__)


def request_host_name(value: str | None) -> str:
    """Extract the host name from a ``Host`` header value."""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    if text.startswith("["):
        end = text.find("]")
        return text[1:end] if end > 0 else text
    return text.split(":", 1)[0]


class RuntimeServer:
    """Same-origin HTTP interface.

    The adapter knows only a generic invoke callable and static files. It does
    not import Store, Core services, extensions, or editor semantics.
    """

    _MAX_BODY = 8 * 1024 * 1024
    _STATIC_PREFIXES = ("/js/", "/css/", "/public/", "/vendor/", "/demos/ofes-gui-lab/")
    _STATIC_FILES = {"/", "/index.html", "/template-editor.html", "/favicon.ico", "/docs/AI_PROMPT_GUIDE.md", "/docs/MARKDOWN_USER_GUIDE.md"}
    # Only loopback names are served. A browser page whose domain re-resolves to
    # 127.0.0.1 (DNS rebinding) arrives with its own Host name and is refused,
    # so it can neither read the bearer token nor reach a runtime capability.
    _LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
    _LOCAL_FETCH_SITES = frozenset({"same-origin", "none"})

    def __init__(
        self,
        root: Path,
        invoke: Callable[[str, list[Any]], Any],
        host: str = "127.0.0.1",
        port: int = 0,
        resources: ResourceContentPort | None = None,
        host_api=None,
    ) -> None:
        self.root = Path(root).resolve()
        self.invoke = invoke
        self.resources = resources
        self.host_api = host_api
        self.host = host
        self.requested_port = int(port)
        self.port: int | None = None
        self.token = secrets.token_urlsafe(24)
        self.host_token = secrets.token_urlsafe(24)
        self._navigation_token = secrets.token_urlsafe(24)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._invoke_lock = threading.RLock()

    @property
    def app_url(self) -> str:
        if self.port is None:
            raise RuntimeError("server is not started")
        return f"http://{self.host}:{self.port}/"

    @property
    def template_editor_url(self) -> str:
        # Navigation capability is distinct from the API bearer token.
        return self.app_url + "template-editor.html?wv-window=" + self._navigation_token

    @property
    def ofes_lab_url(self) -> str:
        return self.app_url + "demos/ofes-gui-lab/durable.html"

    @property
    def ofes_workbench_url(self) -> str:
        return self.app_url + "demos/ofes-gui-lab/workbench.html"

    def _trusted_template_navigation(self, path: str, mode: str, destination: str) -> bool:
        parsed = urlsplit(path)
        if parsed.path != "/template-editor.html" or mode not in {"", "navigate"} or destination not in {"", "document"}:
            return False
        values = parse_qs(parsed.query).get("wv-window", [])
        return len(values) == 1 and secrets.compare_digest(values[0].encode("utf-8"), self._navigation_token.encode("utf-8"))

    def start(self) -> int:
        if self._httpd is not None and self.port is not None:
            return self.port
        self._httpd = ThreadingHTTPServer((self.host, self.requested_port), self._handler())
        self._httpd.daemon_threads = True
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True, name="weavien-alpha-runtime")
        self._thread.start()
        return self.port

    def stop(self) -> None:
        if self._httpd is None:
            return
        self._httpd.shutdown()
        self._httpd.server_close()
        self._httpd = None
        self._thread = None
        self.port = None

    def _target(self, path: str) -> Path | None:
        if path not in self._STATIC_FILES and not path.startswith(self._STATIC_PREFIXES):
            return None
        relative = "index.html" if path in ("", "/") else unquote(path.lstrip("/"))
        target = (self.root / relative).resolve()
        try:
            target.relative_to(self.root)
        except ValueError:
            return None
        return target if target.is_file() else None

    def _is_local_host(self, host_header: str | None) -> bool:
        """True only for a loopback ``Host`` header.

        Binding to 127.0.0.1 does not by itself protect a local HTTP server: a
        remote page can make the browser resolve its own domain to 127.0.0.1 and
        then be treated as same-origin. Requiring a loopback Host (plus a
        same-origin fetch metadata when the browser sends it) removes that path.
        """
        return request_host_name(host_header) in self._LOCAL_HOSTS

    def _handler(self):
        runtime = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):
                logger.debug("%s - %s", self.address_string(), fmt % args)

            def _json(self, status: int, value: Any) -> None:
                body = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _empty(self, status: int) -> None:
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _allowed(self) -> bool:
                if not runtime._is_local_host(self.headers.get("Host")):
                    logger.warning("rejected non-loopback Host: %r", self.headers.get("Host"))
                    self._json(403, {"ok": False, "error": "forbidden_host"})
                    return False
                site = str(self.headers.get("Sec-Fetch-Site") or "").strip().lower()
                trusted_navigation = self.command == "GET" and runtime._trusted_template_navigation(
                    self.path, str(self.headers.get("Sec-Fetch-Mode") or "").strip().lower(),
                    str(self.headers.get("Sec-Fetch-Dest") or "").strip().lower())
                if site and site not in runtime._LOCAL_FETCH_SITES and not trusted_navigation:
                    logger.warning("rejected cross-site request: %r", site)
                    self._json(403, {"ok": False, "error": "cross_site_request"})
                    return False
                return True

            def do_GET(self):  # noqa: N802
                parsed = urlsplit(self.path)
                if not self._allowed():
                    return
                if parsed.path == "/health":
                    self._json(200, {"ok": True})
                    return
                if parsed.path == "/runtime-config":
                    self._json(200, {"ok": True, "api": "/api/invoke", "token": runtime.token})
                    return
                if parsed.path == "/host-api/config":
                    if runtime.host_api is None:
                        self._json(503, {"ok": False, "error": "host_api_unavailable"})
                    else:
                        self._json(200, {"ok": True, "version": "1.0",
                                         "api": "/host-api/invoke", "token": runtime.host_token,
                                         "endpoints": list(runtime.host_api.endpoint_names)})
                    return
                if runtime.resources is not None and runtime.resources.handles(parsed.path):
                    resource = runtime.resources.read(parsed.path)
                    if resource is not None:
                        self.send_response(200)
                        self.send_header("Content-Type", resource.media_type)
                        self.send_header("Content-Length", str(len(resource.data)))
                        self.send_header("Cache-Control", "no-cache")
                        self.end_headers()
                        self.wfile.write(resource.data)
                        return
                target = runtime._target(parsed.path)
                if target is None:
                    self._empty(404)
                    return
                try:
                    body = target.read_bytes()
                except OSError:
                    self._empty(404)
                    return
                mime, _ = mimetypes.guess_type(str(target))
                self.send_response(200)
                self.send_header("Content-Type", mime or "application/octet-stream")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):  # noqa: N802
                parsed = urlsplit(self.path)
                if parsed.path not in {"/api/invoke", "/host-api/invoke"}:
                    self._empty(404)
                    return
                if not self._allowed():
                    return
                host_call = parsed.path == "/host-api/invoke"
                if host_call and runtime.host_api is None:
                    self._json(503, {"ok": False, "error": "host_api_unavailable"})
                    return
                auth = str(self.headers.get("Authorization") or "")
                supplied = auth[7:].strip() if auth.startswith("Bearer ") else ""
                expected_token = runtime.host_token if host_call else runtime.token
                if not supplied or not secrets.compare_digest(supplied, expected_token):
                    self._json(403, {"ok": False, "error": "unauthorized"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "0")
                    if length <= 0 or length > runtime._MAX_BODY:
                        raise ValueError("invalid request size")
                    request = json.loads(self.rfile.read(length).decode("utf-8"))
                    method = str(request["method"])
                    args = request.get("args") or []
                    if not isinstance(args, list):
                        raise ValueError("args must be a list")
                    request_id = str(request.get("request_id") or "")
                    if host_call:
                        if request.get("version") != "1.0":
                            raise ValueError("unsupported host API protocol version")
                        if not request_id or len(request_id) > 128:
                            raise ValueError("host API request_id is required")
                except Exception as exc:  # noqa: BLE001
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                try:
                    if host_call:
                        future = runtime.host_api.invoke_async(method, args, request_id=request_id)
                        try:
                            result = future.result(timeout=180)
                        except TimeoutError:
                            future.cancel()
                            self._json(504, {"ok": False, "error": "timeout", "request_id": request_id})
                            return
                        self._json(200, result)
                        return
                    # Document protocol calls are serialised: structure parsing and
                    # presentation plugins own per-instance state. Host
                    # capabilities (files, AI, export) are invoked through the GUI
                    # host adapter and never queue behind this lock.
                    with runtime._invoke_lock:
                        result = runtime.invoke(method, args)
                except Exception:
                    # A protocol adapter failure is an interface fault, not a
                    # kernel verdict: log it and answer honestly.
                    logger.exception("invoke failed: %s", method)
                    self._json(500, {"ok": False, "error": "internal_error"})
                    return
                self._json(200, result)

        return Handler

