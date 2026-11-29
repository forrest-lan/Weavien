import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from services.ai.providers.local_server import LocalServerProvider


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def _send(self, status, body, content_type="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        elif self.path == "/v1/models":
            self._send(200, {"data": [{"id": "fixture-model"}]})
        else:
            self._send(404, {})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length))
        if payload.get("stream"):
            body = (
                b'data: {"choices":[{"delta":{"content":"hello "}}]}\n\n'
                b'data: {"choices":[{"delta":{"content":"world"}}]}\n\n'
                b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'
                b'data: [DONE]\n\n'
            )
            self._send(200, body, "text/event-stream")
        else:
            self._send(200, {"choices": [{"message": {
                "content": "ok", "tool_calls": [{"id": "call_1"}]
            }}]})


@pytest.fixture
def server_provider(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    provider = LocalServerProvider({
        "model_path": str(tmp_path / "fixture.gguf"),
        "llama_server_path": str(tmp_path / "llama-server.exe"),
    })
    provider.model_path.touch()
    provider._port = server.server_address[1]
    provider._state = "ready"
    provider._process.snapshot = lambda: type("S", (), {"returncode": None})()
    provider._process.stop = lambda: None
    provider._start = lambda: None
    yield provider
    server.shutdown()
    thread.join(timeout=2)
    server.server_close()


def test_chat_maps_openai_compatible_response(server_provider):
    result = server_provider.chat([{"role": "user", "content": "hi"}])
    assert result == "ok"


def test_stream_parses_sse_events(server_provider):
    chunks = list(server_provider.stream(
        [{"role": "user", "content": "hi"}],
        request_id="stream-1",
    ))
    assert "".join(chunks) == "hello world"


def test_tool_call_response_is_returned(server_provider):
    result = server_provider.complete_with_tools(
        [{"role": "user", "content": "use tool"}],
        tools=[{"type": "function", "function": {"name": "fixture"}}],
    )
    assert result["tool_calls"][0]["id"] == "call_1"


def test_models_endpoint(server_provider):
    assert server_provider.list_models()[0]["id"] == "fixture-model"


def test_duplicate_stream_request_id_rejected(server_provider):
    # Reserve the request ID with an in-flight connection before the
    # second call reaches the transport.
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", server_provider._port)
    server_provider._active["same"] = conn
    with pytest.raises(Exception, match="重复"):
        list(server_provider.stream([], request_id="same"))
    conn.close()


def test_tool_completion_registers_request_id(server_provider):
    seen = {}
    original = server_provider._post_json

    def capture(path, payload, request_id=None):
        seen["request_id"] = request_id
        return original(path, payload, request_id=request_id)

    server_provider._post_json = capture
    server_provider.complete_with_tools(
        [{"role": "user", "content": "use tool"}],
        tools=[],
        request_id="agent-request-1",
    )
    assert seen["request_id"] == "agent-request-1"
    assert "agent-request-1" not in server_provider._active


def test_cancel_closes_only_matching_connection(server_provider):
    class Connection:
        def __init__(self):
            self.closed = False
        def close(self):
            self.closed = True

    first, second = Connection(), Connection()
    server_provider._active["first"] = first
    server_provider._active["second"] = second
    assert server_provider.cancel("first") is True
    assert first.closed is True
    assert second.closed is False
    assert "first" in server_provider._active


def test_unload_refuses_while_request_active(server_provider):
    class Connection:
        def close(self):
            pass
    server_provider._active["busy"] = Connection()
    with pytest.raises(Exception, match="暂不能卸载"):
        server_provider.unload()
