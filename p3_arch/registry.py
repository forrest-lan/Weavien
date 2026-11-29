"""Small composition registry for replaceable Runtime services/providers."""
from __future__ import annotations


class ServiceRegistry:
    def __init__(self):
        self._services = {}
        self._frozen = False

    def register(self, key, service):
        if self._frozen:
            raise RuntimeError("service registry is frozen")
        key = str(key).strip()
        if not key or key in self._services:
            raise ValueError(f"service key is empty or already registered: {key!r}")
        self._services[key] = service
        return service

    def get(self, key, default=None):
        return self._services.get(str(key), default)

    def require(self, key):
        value = self.get(key)
        if value is None:
            raise LookupError(f"required Runtime service is not registered: {key}")
        return value

    def freeze(self):
        self._frozen = True
        return self

    @property
    def keys(self):
        return tuple(self._services)
