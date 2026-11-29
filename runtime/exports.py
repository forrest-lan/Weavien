from __future__ import annotations

from typing import Any, Callable


class ExportRegistry:
    """Host-side sink for the export formats declared by product plugins.

    Formats are owned by ``PluginRuntime`` contributions. The runtime binds a
    plugin's declared ``services`` contribution here through :meth:`registrar`
    and keeps the returned cleanup callback, so deactivating, uninstalling or a
    rolled-back activation withdraws the format instead of leaving a second,
    independently registered export table behind.

    The registry never holds document Source: an exporter receives the text the
    caller already resolved, exactly like the host export service it wraps.
    """

    def __init__(self) -> None:
        self._exporters: dict[str, dict[str, Any]] = {}

    def register(
        self,
        fmt: str,
        exporter: Callable | None = None,
        *,
        label: str | None = None,
        available: bool = True,
    ) -> Callable[[], None]:
        """Bind one format and return the callback that withdraws it.

        Binding is last-writer-wins: the sink always describes the formats that
        are active right now, never a stack of historical owners. A withdrawal
        for a record that has already been replaced is a no-op, so order of
        teardown cannot resurrect a stale exporter.
        """
        key = str(fmt or "").lower().strip()
        if not key:
            raise ValueError("format is required")
        if exporter is not None and not callable(exporter):
            raise TypeError("exporter must be callable")
        record = {"format": key, "exporter": exporter, "label": label or key, "available": bool(available)}
        self._exporters[key] = record

        def unbind() -> None:
            if self._exporters.get(key) is record:
                self._exporters.pop(key, None)

        return unbind

    def registrar(self, key: str, value: Any) -> Callable[[], None]:
        """``PluginRuntime`` registrar for one declared export-format contribution.

        Validation happens before the format becomes visible, so a rejected
        contribution leaves the registry exactly as it was and the plugin
        activation that raised is rolled back by the runtime.
        """
        if not isinstance(value, dict):
            raise TypeError("export format contribution must be a mapping")
        exporter = value.get("exporter")
        if not callable(exporter):
            raise TypeError(f'export format "{key}" requires a callable exporter')
        return self.register(
            value.get("format") or key,
            exporter,
            label=value.get("label"),
            available=value.get("available", True),
        )

    def list(self) -> list[dict[str, Any]]:
        return [{k: v for k, v in item.items() if k != "exporter"} for item in self._exporters.values()]

    def export(self, fmt: str, *args, **kwargs):
        key = str(fmt or "").lower().strip()
        record = self._exporters.get(key)
        if record is None:
            raise ValueError(f'导出能力不可用：{key or "unknown"}')
        exporter = record["exporter"]
        if not record["available"] or not callable(exporter):
            raise RuntimeError(f'导出能力未启用：{key}')
        return exporter(*args, **kwargs)
