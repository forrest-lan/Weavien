"""OpenAI-compatible remote chat transport; no editor/file access.

The caller explicitly selects this provider; it does not silently fall back to
cloud. Network requests are constrained to HTTPS (or loopback HTTP for testing).
"""
from __future__ import annotations

import http.client
import json
import threading
from urllib.parse import urlsplit

from .base import ModelCapabilities, ProviderCapabilities, ProviderError


class OpenAICompatibleProvider:
    id = 'openai-compatible'

    def __init__(self, config):
        base = str(config.get('api_base_url') or '').rstrip('/')
        parsed = urlsplit(base)
        if (parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1'))) or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ProviderError('invalid_api_url', '云端 API 地址必须为 HTTPS（本机服务可使用 HTTP）', category='configuration')
        self.base = base
        self.parsed = parsed
        self.model = str(config.get('api_model') or '').strip()
        self.key = str(config.get('_api_key') or '')
        if not self.model or not self.key:
            raise ProviderError('api_config_missing', '请配置模型 ID 和 API Key', category='configuration')
        self.timeout = max(5, min(int(config.get('api_timeout') or 90), 600))
        self._active = {}
        self._lock = threading.RLock()
        self._closed = False

    @property
    def loaded(self):
        return not self._closed

    def _connect(self, request_id=None):
        if self._closed:
            raise ProviderError('provider_shutdown', '模型连接已经关闭')
        cls = http.client.HTTPSConnection if self.parsed.scheme == 'https' else http.client.HTTPConnection
        conn = cls(self.parsed.hostname, port=self.parsed.port, timeout=self.timeout)
        if request_id:
            with self._lock:
                if request_id in self._active:
                    raise ProviderError('duplicate_request', '重复请求')
                self._active[request_id] = conn
        return conn

    def _path(self, resource):
        return (self.parsed.path.rstrip('/') + '/' + resource.lstrip('/')) or '/'

    def _send(self, conn, messages, *, stream=False, max_tokens=2048, temperature=None, tools=None):
        payload = {'model': self.model, 'messages': messages, 'stream': stream, 'max_tokens': max_tokens}
        if temperature is not None:
            payload['temperature'] = temperature
        if tools is not None:
            payload.update(tools=tools, tool_choice='auto')
        conn.request('POST', self._path('chat/completions'), body=json.dumps(payload, ensure_ascii=False).encode('utf-8'), headers={
            'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.key,
            'Accept': 'text/event-stream' if stream else 'application/json',
        })
        response = conn.getresponse()
        if response.status < 200 or response.status >= 300:
            response.read(2048)  # Never return remote error bodies: they may echo secrets.
            raise ProviderError('api_http_error', f'外部模型请求失败（HTTP {response.status}）', retryable=response.status in (429, 500, 502, 503, 504))
        return response

    def _json(self, messages, *, max_tokens=2048, tools=None, request_id=None):
        conn = self._connect(request_id)
        try:
            response = self._send(conn, messages, max_tokens=max_tokens, tools=tools)
            raw = response.read(4_000_001)
            if len(raw) > 4_000_000:
                raise ProviderError('api_response_too_large', '外部模型返回内容过大')
            data = json.loads(raw.decode('utf-8'))
            if not isinstance(data, dict):
                raise ValueError('not object')
            return data
        except (OSError, http.client.HTTPException, ValueError, UnicodeError, json.JSONDecodeError) as exc:
            raise ProviderError('api_connection_error', '外部模型连接或返回数据异常', retryable=True) from exc
        finally:
            conn.close()
            if request_id:
                with self._lock:
                    self._active.pop(request_id, None)

    def chat(self, messages, *, temperature=None, max_tokens=2048):
        choices = self._json(messages, max_tokens=max_tokens).get('choices') or []
        return str((choices[0].get('message') or {}).get('content') or '') if choices else ''

    def complete(self, prompt, *, max_tokens=2048):
        return self.chat([{'role': 'user', 'content': str(prompt)}], max_tokens=max_tokens)

    def stream(self, messages, *, request_id, cancelled=lambda: False, temperature=None, max_tokens=2048):
        conn = self._connect(request_id)
        try:
            response = self._send(conn, messages, stream=True, max_tokens=max_tokens, temperature=temperature)
            while True:
                if cancelled():
                    return {'complete': False, 'finishReason': 'cancelled'}
                line = response.readline(1024 * 1024)
                if not line:
                    return {'complete': False, 'finishReason': 'connection_closed'}
                if len(line) >= 1024 * 1024:
                    raise ProviderError('api_stream_too_large', '外部模型数据块过大')
                line = line.strip()
                if not line.startswith(b'data:'):
                    continue
                data = line[5:].strip()
                if data == b'[DONE]':
                    return {'complete': True, 'finishReason': 'stop'}
                try:
                    event = json.loads(data.decode('utf-8'))
                    choice = (event.get('choices') or [])[0]
                    delta = choice.get('delta') or {}
                    if delta.get('content'):
                        yield str(delta['content'])
                    if choice.get('finish_reason'):
                        return {'complete': choice['finish_reason'] == 'stop', 'finishReason': choice['finish_reason']}
                except (ValueError, IndexError, AttributeError):
                    continue
        except (OSError, http.client.HTTPException) as exc:
            if cancelled():
                return {'complete': False, 'finishReason': 'cancelled'}
            raise ProviderError('api_stream_failed', '外部模型流式连接中断', retryable=True) from exc
        finally:
            conn.close()
            with self._lock:
                self._active.pop(request_id, None)

    def complete_with_tools(self, messages, *, tools, max_tokens=1024, cancelled=lambda: False, request_id=None):
        if cancelled():
            raise ProviderError('cancelled', 'AI 请求已取消', category='cancelled')
        choices = self._json(messages, max_tokens=max_tokens, tools=tools, request_id=request_id).get('choices') or []
        if cancelled():
            raise ProviderError('cancelled', 'AI 请求已取消', category='cancelled')
        return (choices[0].get('message') or {}) if choices else {}

    def cancel(self, request_id):
        with self._lock:
            conn = self._active.get(str(request_id))
        if not conn:
            return False
        conn.close()
        return True

    def health(self):
        return {'ok': not self._closed, 'state': 'configured', 'remote': True, 'verified': False}

    def list_models(self):
        return [{'id': self.model, 'local': False, 'available': True}]

    def capabilities(self):
        return {'provider': ProviderCapabilities(tool_calling=True).public_dict(),
                'model': ModelCapabilities(model_id=self.model, tool_calling=True).public_dict()}

    def shutdown(self):
        with self._lock:
            self._closed = True
            conns = list(self._active.values())
            self._active.clear()
        for conn in conns:
            conn.close()


def build_openai_compatible_provider(config):
    return OpenAICompatibleProvider(config)
