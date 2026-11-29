from __future__ import annotations

from dataclasses import dataclass, field
from copy import deepcopy
from enum import StrEnum
from typing import Any


class PluginType(StrEnum):
    CORE = 'core'
    LANGUAGE = 'language'
    RENDERER = 'renderer'
    SERVICE = 'service'
    UI = 'ui'
    COMMAND = 'command'
    INTEGRATION = 'integration'


@dataclass(frozen=True, slots=True)
class PluginContributions:
    commands: tuple[str, ...] = ()
    panels: tuple[str, ...] = ()
    renderers: tuple[str, ...] = ()
    services: tuple[str, ...] = ()
    integrations: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()

    def __post_init__(self):
        for kind in ('commands', 'panels', 'renderers', 'services', 'integrations', 'tools'):
            items = getattr(self, kind)
            if any(not isinstance(key, str) or not key.strip() for key in items) or len(items) != len(set(items)):
                raise ValueError(f'invalid or duplicate {kind} contribution')

    def to_dict(self):
        return {kind: list(getattr(self, kind)) for kind in ('commands', 'panels', 'renderers', 'services', 'integrations', 'tools')}


class PluginCapability(StrEnum):
    STRUCTURE = "structure"
    PRESENTATION = "presentation"
    INTERACTION = "interaction"
    RENDERER = "renderer"
    RESOURCE = "resource"
    COMMAND = "command"


@dataclass(frozen=True, slots=True)
class PluginManifest:
    id: str
    version: str
    name: str
    capabilities: tuple[PluginCapability, ...] = ()
    type: PluginType = PluginType.LANGUAGE
    api_version: int = 1
    requires: tuple[str, ...] = ()
    contributes: PluginContributions = field(default_factory=PluginContributions)
    permissions: tuple[str, ...] = ('document.read', 'proposal.create', 'command.register', 'panel.register', 'renderer.register')
    settings: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("plugin id is required")
        if not all(character.isalnum() or character in '._-' for character in self.id):
            raise ValueError('invalid plugin id')
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("plugin version is required")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError('plugin name is required')
        if isinstance(self.api_version, bool) or not isinstance(self.api_version, int):
            raise ValueError('invalid plugin API version')
        if self.api_version != 1:
            raise ValueError('unsupported plugin API version')
        PluginType(self.type)
        if any(not isinstance(item, PluginCapability) for item in self.capabilities) \
                or len(self.capabilities) != len(set(self.capabilities)):
            raise ValueError('invalid plugin capabilities')
        if any(not isinstance(item, str) or not item.strip() for item in self.requires) \
                or self.id in self.requires or len(self.requires) != len(set(self.requires)):
            raise ValueError('invalid plugin dependencies')
        if any(not isinstance(item, str) or not item.strip() for item in self.permissions) \
                or len(self.permissions) != len(set(self.permissions)):
            raise ValueError('invalid plugin permissions')
        if not isinstance(self.settings, dict):
            raise ValueError('settings schema must be an object')

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "name": self.name,
            "capabilities": [item.value for item in self.capabilities],
            'type': str(self.type), 'apiVersion': self.api_version,
            'requires': list(self.requires), 'contributes': self.contributes.to_dict(),
            'permissions': list(self.permissions),
            'settings': deepcopy(self.settings),
        }

    @classmethod
    def from_dict(cls, data: dict):
        contributions = data.get('contributes') or {}
        if not isinstance(contributions, dict): raise ValueError('contributes must be an object')
        valid = {'commands', 'panels', 'renderers', 'services', 'integrations', 'tools'}
        if set(contributions) - valid: raise ValueError('unknown contribution type')
        if any(not isinstance(value, list) for value in contributions.values()):
            raise ValueError('contributions must be arrays of IDs')
        capabilities = data.get('capabilities', ())
        if not isinstance(capabilities, (list, tuple)):
            raise ValueError('capabilities must be an array')
        return cls(str(data.get('id') or data.get('name') or ''), str(data.get('version') or ''),
                   str(data.get('name') or data.get('id') or ''),
                   capabilities=tuple(PluginCapability(value) for value in capabilities),
                   type=PluginType(data.get('type', 'service')),
                   api_version=data.get('apiVersion', 1), requires=tuple(data.get('requires', ())),
                   contributes=PluginContributions(**{key: tuple(value) for key, value in contributions.items()}),
                   permissions=tuple(data.get('permissions', cls.__dataclass_fields__['permissions'].default)),
                   settings=dict(data.get('settings') or {}))
