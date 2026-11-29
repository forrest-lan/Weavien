from __future__ import annotations

import mimetypes
import secrets
import threading
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from weavien.contracts import ResourceContent, ResourceResolution


class LocalResourceGateway:
    """Safe same-origin bridge for document-relative local resources.

    Source references remain untouched. A local relative reference is resolved
    only inside the current document directory and is exposed through an opaque
    transient ``/resource/...`` URI. Absolute paths, ``file:`` URIs and path
    traversal outside the document directory are rejected.
    """

    route_prefix = "/resource/"

    # Opaque URIs are transient capability handles, not a growing index of every
    # file the user ever looked at. Oldest tokens are dropped beyond the cap.
    _MAX_TOKENS = 512

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._paths: dict[str, Path] = {}
        self._tokens_by_path: dict[Path, str] = {}

    def handles(self, uri_path: str) -> bool:
        return str(uri_path or "").startswith(self.route_prefix)

    def resolve(self, reference: str, *, document_path: str | None = None) -> ResourceResolution:
        source = str(reference or "").strip()
        if not source:
            return ResourceResolution(reference=source)

        lowered = source.lower()
        if lowered.startswith("data:image/") or lowered.startswith("blob:"):
            return ResourceResolution(reference=source, uri=source)

        parsed = urlsplit(source)
        if parsed.scheme:
            if parsed.scheme.lower() in {"http", "https"}:
                return ResourceResolution(reference=source, uri=source)
            return ResourceResolution(reference=source)

        if source.startswith("/public/"):
            return ResourceResolution(reference=source, uri=source)
        if source.startswith("/") or source.startswith("\\"):
            return ResourceResolution(reference=source)
        if len(source) >= 3 and source[1] == ":" and source[0].isalpha() and source[2] in {"/", "\\"}:
            return ResourceResolution(reference=source)
        if document_path is None:
            return ResourceResolution(reference=source)

        document = Path(document_path).expanduser().resolve()
        base = document.parent
        relative_path = unquote(parsed.path).replace("\\", "/")
        candidate = (base / relative_path).resolve()
        try:
            candidate.relative_to(base)
        except ValueError:
            return ResourceResolution(reference=source)
        if not candidate.is_file():
            return ResourceResolution(reference=source)

        with self._lock:
            token = self._tokens_by_path.get(candidate)
            if token is None:
                token = secrets.token_urlsafe(18)
                self._tokens_by_path[candidate] = token
                self._paths[token] = candidate
                self._evict_oldest()

        mime, _ = mimetypes.guess_type(str(candidate))
        uri = f"{self.route_prefix}{token}/{quote(candidate.name)}"
        return ResourceResolution(reference=source, uri=uri, media_type=mime)

    def _evict_oldest(self) -> None:
        """Keep the token table bounded; dict order is insertion order."""
        while len(self._paths) > self._MAX_TOKENS:
            oldest = next(iter(self._paths))
            dropped = self._paths.pop(oldest)
            self._tokens_by_path.pop(dropped, None)

    def read(self, uri_path: str) -> ResourceContent | None:
        path = str(uri_path or "")
        if not self.handles(path):
            return None
        remainder = path[len(self.route_prefix):]
        token = remainder.split("/", 1)[0]
        if not token:
            return None
        with self._lock:
            target = self._paths.get(token)
        if target is None or not target.is_file():
            return None
        try:
            data = target.read_bytes()
        except OSError:
            return None
        mime, _ = mimetypes.guess_type(str(target))
        return ResourceContent(data=data, media_type=mime or "application/octet-stream")
