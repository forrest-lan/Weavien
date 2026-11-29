from __future__ import annotations

from weavien.contracts import StructureParserPort

from .interaction import InteractionHandlerRegistry
from .presentation import PresentationPluginRegistry


class ContentRegistry:
    """Typed contribution store used by the one PluginRuntime.

    This object deliberately has no plugin identity, dependency, permission, or
    lifecycle API.  The runtime is the sole governance entry point; it attaches
    and detaches typed content contributions here as an activation resource.
    """

    def __init__(self) -> None:
        self._structure_parser: StructureParserPort | None = None
        self._format_parsers: dict[str, StructureParserPort] = {}
        self.presentation = PresentationPluginRegistry()
        self.interaction = InteractionHandlerRegistry()

    def _attach(self, plugin):
        """Attach one plugin's content contributions atomically and return its cleanup callback."""
        if plugin.structure_parser is not None and self._structure_parser is not None:
            raise ValueError("a structure parser is already installed")

        # Validate conflicts before mutating registry state.
        for presentation in plugin.presentation_plugins:
            if self.presentation.plugin_for_type(presentation.node_type) is not None:
                raise ValueError(f"presentation plugin already registered: {presentation.node_type}")
        for handler in plugin.interaction_handlers:
            if self.interaction.get(handler.intent_type) is not None:
                raise ValueError(f"interaction handler already registered: {handler.intent_type}")

        for key, parser in plugin.format_parsers:
            normalized = str(key).strip().lower()
            if not normalized or parser is None or not callable(getattr(parser, "parse", None)):
                raise ValueError("valid format id and parser required")
            if normalized in self._format_parsers:
                raise ValueError(f"format parser already registered: {normalized}")

        attached_formats = []
        attached_plugins = []
        attached_handlers = []
        try:
            if plugin.structure_parser is not None:
                self._structure_parser = plugin.structure_parser
            for key, parser in plugin.format_parsers:
                attached_formats.append(self.register_format_parser(key, parser))
            for presentation in plugin.presentation_plugins:
                self.presentation.register(presentation)
                attached_plugins.append(str(presentation.node_type))
            for handler in plugin.interaction_handlers:
                self.interaction.register(handler)
                attached_handlers.append(str(handler.intent_type))
        except Exception:
            for cleanup in reversed(attached_formats):
                cleanup()
            for intent_type in reversed(attached_handlers):
                self.interaction.unregister(intent_type)
            for node_type in reversed(attached_plugins):
                self.presentation.unregister(node_type)
            if plugin.structure_parser is not None:
                self._structure_parser = None
            raise

        active = True
        def detach():
            nonlocal active
            if not active:
                return
            for intent_type in reversed(attached_handlers):
                self.interaction.unregister(intent_type)
            for node_type in reversed(attached_plugins):
                self.presentation.unregister(node_type)
            for cleanup in reversed(attached_formats):
                cleanup()
            if plugin.structure_parser is not None and self._structure_parser is plugin.structure_parser:
                self._structure_parser = None
            active = False
        return detach

    def register_format_parser(self, format_id: str, parser: StructureParserPort):
        """Register a format parser; return an idempotent lifecycle cleanup."""
        key = str(format_id).strip().lower()
        if not key or parser is None or not callable(getattr(parser, "parse", None)):
            raise ValueError("valid format id and parser required")
        if key in self._format_parsers:
            raise ValueError(f"format parser already registered: {key}")
        self._format_parsers[key] = parser
        def detach():
            if self._format_parsers.get(key) is parser:
                del self._format_parsers[key]
        return detach

    def require_format_parser(self, format_id: str) -> StructureParserPort:
        key = str(format_id).strip().lower()
        parser = self._format_parsers.get(key)
        if parser is None:
            raise LookupError(f"no structure parser for format: {key}")
        return parser

    def format_ids(self) -> tuple[str, ...]:
        return tuple(self._format_parsers)

    def require_structure_parser(self) -> StructureParserPort:
        if self._structure_parser is None:
            raise RuntimeError("no structure parser extension installed")
        return self._structure_parser

