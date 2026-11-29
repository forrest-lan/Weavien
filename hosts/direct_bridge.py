"""Experimental serverless transport; no sockets or web-server startup."""
from __future__ import annotations

import base64
from dataclasses import replace
from pathlib import Path
from threading import RLock

from .native_shell_api import NativeShellAPI
from weavien.interfaces.resources import LocalResourceGateway


class DirectDocumentTransport:
    """Serialize protocol dispatch like RuntimeServer, without HTTP serialization."""
    def __init__(self, invoke):
        self._invoke = invoke
        self._lock = RLock()

    def invoke(self, method, args):
        if not isinstance(method, str) or not isinstance(args, list):
            return {'ok': False, 'error': 'invalid protocol request'}
        # DocumentProtocolAPI keeps its explicit endpoint allowlist.
        with self._lock:
            return self._invoke(method, args)


class DirectAssetReader:
    """Only generated, compressed UI bundles; never arbitrary local paths."""
    def __init__(self, root):
        self._root = Path(root).resolve()

    def read(self, name):
        if name not in {"main", "templates"}:
            return {"ok": False, "error": "UI bundle not allowed"}
        target = (self._root / 'public' / 'bridge' / (name + '.js.gz')).resolve()
        if self._root not in target.parents:
            return {"ok": False, "error": "UI bundle outside root"}
        try:
            if target.stat().st_size > 16 * 1024 * 1024:
                return {"ok": False, "error": "UI bundle too large"}
            return {"ok": True, "data": base64.b64encode(target.read_bytes()).decode('ascii')}
        except OSError as error:
            return {"ok": False, "error": str(error)}


class DirectShellAPI(NativeShellAPI):
    """Same controlled host API, plus document protocol and two help resources."""
    _HELP_FILES = frozenset({'docs/MARKDOWN_USER_GUIDE.md', 'docs/AI_PROMPT_GUIDE.md'})

    def __init__(self, bridge, transport, root):
        super().__init__(bridge)
        self._transport = transport
        self._assets = DirectAssetReader(root)
        self._root = Path(root).resolve()

    def read_ui_bundle(self, name):
        return self._assets.read(name)

    def protocol_invoke(self, method, args):
        return self._transport.invoke(method, args)

    def read_app_text(self, path):
        if path not in self._HELP_FILES:
            return {'ok': False, 'error': 'application resource not allowed'}
        target = (self._root / path).resolve()
        if self._root not in target.parents:
            return {'ok': False, 'error': 'application resource outside root'}
        try:
            return {'ok': True, 'text': target.read_text(encoding='utf-8')}
        except OSError as error:
            return {'ok': False, 'error': str(error)}


class InlineResourceGateway(LocalResourceGateway):
    """Retain existing document-directory bounds; send image bytes as data URIs."""
    _MAX_IMAGE_BYTES = 12 * 1024 * 1024

    def __init__(self, root):
        super().__init__()
        self._root = Path(root).resolve()

    def read(self, uri_path):
        token = str(uri_path)[len(self.route_prefix):].split('/', 1)[0]
        with self._lock:
            target = self._paths.get(token)
        try:
            if target is None or target.stat().st_size > self._MAX_IMAGE_BYTES:
                return None
        except OSError:
            return None
        return super().read(uri_path)

    def resolve(self, reference, *, document_path=None):
        result = super().resolve(reference, document_path=document_path)
        uri = result.uri or ''
        resource = None
        if self.handles(uri):
            resource = self.read(uri)
            if resource is None:
                return replace(result, uri=None)
        elif uri.startswith('/public/'):
            from weavien.contracts import ResourceContent
            import mimetypes
            target = (self._root / uri.lstrip('/')).resolve()
            public = (self._root / 'public').resolve()
            if public not in target.parents or not target.is_file():
                return replace(result, uri=None)
            if target.stat().st_size > self._MAX_IMAGE_BYTES:
                return replace(result, uri=None)
            mime = mimetypes.guess_type(str(target))[0] or ''
            resource = ResourceContent(target.read_bytes(), mime)
        if resource is not None:
            if not resource.media_type.startswith('image/') or len(resource.data) > self._MAX_IMAGE_BYTES:
                return replace(result, uri=None)
            payload = base64.b64encode(resource.data).decode('ascii')
            return replace(result, uri=f'data:{resource.media_type};base64,{payload}')
        return result
