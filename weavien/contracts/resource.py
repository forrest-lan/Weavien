from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ResourceResolution:
    """Result of resolving one source-level resource reference.

    ``reference`` remains the durable source spelling. ``uri`` is a transient
    presentation location and must never be written back into the document.
    """

    reference: str
    uri: str | None = None
    media_type: str | None = None

    @property
    def resolved(self) -> bool:
        return bool(self.uri)


@dataclass(frozen=True, slots=True)
class ResourceContent:
    data: bytes
    media_type: str = "application/octet-stream"


@runtime_checkable
class ResourceResolverPort(Protocol):
    def resolve(self, reference: str, *, document_path: str | None = None) -> ResourceResolution: ...


@runtime_checkable
class ResourceContentPort(Protocol):
    """Same-origin content route owned by a resource provider.

    ``route_prefix`` and ``handles()`` are part of the contract so URL ownership
    is declared instead of emerging from "``read`` happened to return
    something". The HTTP adapter consults ``handles()`` before static routing.
    """

    route_prefix: str

    def handles(self, uri_path: str) -> bool: ...
    def read(self, uri_path: str) -> ResourceContent | None: ...
