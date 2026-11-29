"""Small explicit provider registry; this is not a plugin runtime."""
from __future__ import annotations

from typing import Callable

from .base import AIProvider, ProviderError


class ProviderRegistry:
    def __init__(self):
        self._factories: dict[str, Callable[[dict], AIProvider]] = {}

    def register(self, provider_id: str, factory: Callable[[dict], AIProvider]) -> None:
        key = str(provider_id).strip().lower()
        if not key or not callable(factory):
            raise TypeError("provider registration requires an id and factory")
        if key in self._factories:
            raise ValueError(f"AI provider already registered: {key}")
        self._factories[key] = factory

    def create(self, provider_id: str, config: dict) -> AIProvider:
        key = str(provider_id).strip().lower()
        factory = self._factories.get(key)
        if factory is None:
            raise ProviderError("provider_not_found", "不支持的 AI Provider", category="configuration")
        try:
            return factory(config)
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError("provider_init_failed", "AI Provider 初始化失败", category="configuration") from exc

    def ids(self) -> tuple[str, ...]:
        return tuple(self._factories)
