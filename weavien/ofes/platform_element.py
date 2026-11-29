"""Platform capability adapter: a peer element, never a privileged owner.

The platform element exposes presentation/interaction capabilities through the
same FunctionalElement contract as every other OFES element. It does not own
business elements, relations, or their lifecycles.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .contracts import ElementManifest, OperationContract
from .element import FunctionalElement


class PlatformElement(FunctionalElement):
    """Wrap host presentation callbacks as an ordinary autonomous element.

    `present` produces a presentation description; `dispatch` forwards a
    user-originated interaction to the host's existing action boundary.
    The callbacks must not implement business discovery or composition logic.
    """

    def __init__(self, element_id: str, name: str,
                 present: Callable[[Mapping[str, Any]], Mapping[str, Any]],
                 dispatch: Callable[[Mapping[str, Any]], Mapping[str, Any]], *,
                 version: str = "1.0.0"):
        if not callable(present) or not callable(dispatch):
            raise TypeError("platform_callbacks_must_be_callable")
        manifest = ElementManifest(
            id=element_id,
            version=version,
            name=name,
            operations=(
                OperationContract("workspace.present", {"state": "object"}, {"presentation": "object"}),
                OperationContract("workspace.dispatch", {"action": "object"}, {"result": "object"}),
            ),
            capabilities=("presentation.render", "interaction.dispatch"),
        )
        super().__init__(manifest, {
            "workspace.present": lambda payload: {"presentation": dict(present(payload["state"]))},
            "workspace.dispatch": lambda payload: {"result": dict(dispatch(payload["action"]))},
        })
