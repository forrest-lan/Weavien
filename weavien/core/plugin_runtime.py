"""The single lifecycle and governance authority for every plugin."""
import asyncio
import inspect
import json
from dataclasses import dataclass, field
from copy import deepcopy
from pathlib import Path
from threading import RLock
from typing import Callable

from weavien.contracts import PluginManifest, PluginCapability
from .content_registry import ContentRegistry
from .product_kernel import DocumentCapability


@dataclass(frozen=True)
class Plugin:
    manifest: PluginManifest
    activate: Callable
    deactivate: Callable | None = None
    dispose: Callable | None = None
    install: Callable | None = None
    user_toggleable: bool = False  # Product shell may toggle this plugin; kernel plugins stay pinned.
    structure_parser: object = None
    format_parsers: tuple = ()  # (format_id, StructureParserPort) pairs
    presentation_plugins: tuple = ()
    interaction_handlers: tuple = ()

    def __post_init__(self):
        caps = set(self.manifest.capabilities)
        if self.format_parsers and PluginCapability.STRUCTURE not in caps:
            raise ValueError("format parsers require structure capability")
        keys = [str(key).strip().lower() for key, _ in self.format_parsers]
        if len(keys) != len(set(keys)) or any(not key for key in keys):
            raise ValueError("invalid or duplicate format parser id")
        for value, cap in ((self.structure_parser, PluginCapability.STRUCTURE), (self.presentation_plugins, PluginCapability.PRESENTATION), (self.interaction_handlers, PluginCapability.INTERACTION)):
            if value and cap not in caps: raise ValueError(f"{cap} contribution requires capability")
        if len({str(p.node_type) for p in self.presentation_plugins}) != len(self.presentation_plugins): raise ValueError("duplicate presentation node_type")
        if len({str(h.intent_type) for h in self.interaction_handlers}) != len(self.interaction_handlers): raise ValueError("duplicate interaction intent_type")


@dataclass
class _Record:
    plugin: Plugin
    grants: frozenset[str]
    state: str = 'installed'
    cleanups: list = field(default_factory=list)
    capability: object = None


@dataclass(frozen=True)
class AgentTool:
    """Public, provider-neutral Agent tool contract."""
    id: str
    name: str
    description: str
    parameters: dict
    handler: Callable
    permissions: tuple[str, ...] = ()
    side_effects: bool = False
    binding: str = 'none'  # none | document | revision


class PluginContext:
    """Only scoped document and declared registration capabilities are public."""
    __slots__ = ('documents', 'settings', '__runtime', '__record', '__active')

    def __init__(self, runtime, record):
        self.documents = DocumentCapability(runtime._kernel, record.plugin.manifest.id, record.grants)
        self.settings = _SettingsCapability(runtime, record)
        self.__runtime, self.__record, self.__active = runtime, record, True

    def _register(self, kind, key, value):
        if not self.__active: raise RuntimeError('plugin capability revoked')
        permission = f'{kind[:-1]}.register' if kind != 'integrations' else 'integration.register'
        if permission not in self.__record.grants: raise PermissionError(permission)
        if key not in getattr(self.__record.plugin.manifest.contributes, kind):
            raise ValueError(f'undeclared {kind}: {key}')
        self.__runtime._register(self.__record, kind, key, value)

    def register_command(self, key, handler):
        if not callable(handler): raise TypeError('command handler must be callable')
        self._register('commands', key, handler)

    def register_panel(self, key, descriptor): self._register('panels', key, descriptor)
    def register_renderer(self, key, renderer): self._register('renderers', key, renderer)
    def register_service(self, key, service): self._register('services', key, service)
    def register_integration(self, key, integration): self._register('integrations', key, integration)
    def register_tool(self, key, tool):
        if not isinstance(tool, AgentTool) or tool.id != key: raise TypeError('AgentTool id mismatch')
        if tool.binding not in ('none', 'document', 'revision'):
            raise ValueError('invalid AgentTool binding')
        self._register('tools', key, tool)
    def subscribe(self, event, listener):
        if not self.__active: raise RuntimeError('plugin capability revoked')
        if 'document.events' not in self.__record.grants: raise PermissionError('document.events')
        if event not in ('document.activated', 'document.changed', 'document.closed'): raise ValueError('unsupported document event')
        cleanup = self.__runtime._subscribe(event, listener)
        self.__record.cleanups.append(cleanup)
        return cleanup

    def _revoke(self):
        self.__active = False
        self.documents._revoke()
        self.settings._revoke()
        self.documents = None


class _SettingsCapability:
    __slots__ = ('_runtime', '_record', '_active')
    def __init__(self, runtime, record): self._runtime, self._record, self._active = runtime, record, True
    def _check(self):
        if not self._active: raise RuntimeError('plugin capability revoked')
        if 'settings.access' not in self._record.grants: raise PermissionError('settings.access')
    def get(self): self._check(); return self._runtime._settings_get(self._record)
    def update(self, values): self._check(); return self._runtime._settings_update(self._record, values)
    def _revoke(self): self._active = False


class PluginRuntime:
    """In-process contract isolation, not a sandbox for hostile Python code."""
    _CONTROL_KEY = "__weavien_plugin_control__"
    DEFAULT_PERMISSIONS = frozenset({'document.read', 'proposal.create', 'command.register', 'panel.register', 'renderer.register'})
    ALLOWED_PERMISSIONS = DEFAULT_PERMISSIONS | {
        'service.register', 'integration.register', 'document.events', 'settings.access',
        'workspace.read', 'tool.register', 'notes.read', 'knowledge.read',
    }

    def __init__(self, kernel, *, content_registry=None, registrars=None, settings_path=None):
        self._kernel = kernel
        self.content = content_registry or ContentRegistry()
        self._registrars = dict(registrars or {})
        self._records = {}
        self._disposed = set()
        self._contributions = {kind: {} for kind in ('commands', 'panels', 'renderers', 'services', 'integrations', 'tools')}
        self._listeners = {event: [] for event in ('document.activated', 'document.changed', 'document.closed')}
        self._settings_path = Path(settings_path) if settings_path else None
        self._settings = self._load_settings()
        control = self._settings.get(self._CONTROL_KEY, {})
        stored_disabled = control.get("disabled", ()) if isinstance(control, dict) else ()
        self._user_disabled = {name for name in stored_disabled if isinstance(name, str)} if isinstance(stored_disabled, list) else set()
        workspace = getattr(kernel, '_workspace', None)
        self._workspace_cleanup = workspace.subscribe(self._dispatch) if workspace and hasattr(workspace, 'subscribe') else None
        self._lock = RLock()
        self._generation = 0

    def _validate_plugin(self, plugin, allowed, available):
        if not isinstance(plugin, Plugin): raise TypeError('Plugin required')
        manifest = plugin.manifest
        if manifest.api_version != 1: raise ValueError('unsupported plugin API version')
        if manifest.id == self._CONTROL_KEY or manifest.id in available:
            raise ValueError(f'plugin already installed: {manifest.id}')
        if not callable(plugin.activate): raise ValueError('activate callback required')
        requested = frozenset(manifest.permissions)
        granted = self.DEFAULT_PERMISSIONS if allowed is None else frozenset(allowed)
        if requested - granted or granted - self.ALLOWED_PERMISSIONS:
            raise PermissionError('unsupported or ungranted capability')
        return requested

    @staticmethod
    def _reject_cycles(manifests, core_ids):
        visiting, visited = set(), set()
        def visit(key):
            if key in visited or key in core_ids: return
            if key in visiting: raise ValueError('circular plugin dependency')
            visiting.add(key)
            for dependency in manifests[key].requires: visit(dependency)
            visiting.remove(key)
            visited.add(key)
        for key in manifests: visit(key)

    def install(self, plugin: Plugin, *, grants=None):
        self.install_many(((plugin, grants),))

    def install_many(self, plugins):
        """Atomically install a dependency set; activation remains explicit."""
        entries = [(item if isinstance(item, tuple) else (item, None)) for item in plugins]
        entries = [(plugin, grants) for plugin, grants in entries]
        with self._lock:
            available = set(self._records)
            prepared = []
            batch_ids = {plugin.manifest.id for plugin, _ in entries}
            if len(batch_ids) != len(entries): raise ValueError('duplicate plugin in install batch')
            all_available = available | batch_ids
            for plugin, grants in entries:
                requested = self._validate_plugin(plugin, grants, available | {key for key, _, _ in prepared})
                missing = set(plugin.manifest.requires) - all_available
                if missing: raise ValueError(f'missing dependencies: {sorted(missing)}')
                prepared.append((plugin.manifest.id, plugin, requested))
            manifests = {key: record.plugin.manifest for key, record in self._records.items()}
            manifests.update({key: plugin.manifest for key, plugin, _ in prepared})
            self._reject_cycles(manifests, set())
            installed = []
            try:
                for key, plugin, requested in prepared:
                    if plugin.install:
                        try: plugin.install()
                        except Exception:
                            if plugin.dispose:
                                try: plugin.dispose()
                                except Exception: pass
                            raise
                    self._records[key] = _Record(plugin, requested)
                    self._disposed.discard(key)
                    installed.append(key)
            except Exception:
                for key in reversed(installed):
                    record = self._records.pop(key)
                    if record.plugin.dispose:
                        try: record.plugin.dispose()
                        except Exception: pass
                raise

    def state(self, extension_id):
        if extension_id in self._disposed: return 'disposed'
        record = self._records.get(extension_id)
        if record is None: raise KeyError(f'plugin not installed: {extension_id}')
        return record.state

    def status(self, extension_id=None):
        with self._lock:
            if extension_id is not None:
                if extension_id in self._disposed: return {'id': extension_id, 'state': 'disposed'}
                record = self._records.get(extension_id)
                if record is None: raise KeyError(f'plugin not installed: {extension_id}')
                return {'id': extension_id, 'name': record.plugin.manifest.name,
                        'state': record.state, 'userToggleable': record.plugin.user_toggleable,
                        'userEnabled': extension_id not in self._user_disabled,
                        'permissions': sorted(record.grants),
                        'contributions': record.plugin.manifest.contributes.to_dict()}
            return [self.status(key) for key in self._records]

    def manifests(self):
        return tuple(record.plugin.manifest for record in self._records.values())

    def is_user_enabled(self, extension_id):
        """Read saved user preference; callers still own activation on startup."""
        with self._lock:
            if extension_id not in self._records: raise KeyError(extension_id)
            return extension_id not in self._user_disabled

    def set_user_enabled(self, extension_id, enabled):
        """User-facing state transition with persistent preference and contribution cleanup.

        Only explicitly opt-in product plugins are controllable; cannot disable
        kernel services or dependencies still required by running plugins.
        """
        if type(enabled) is not bool: raise ValueError('enabled must be a boolean')
        with self._lock:
            record = self._records.get(extension_id)
            if not record: raise KeyError(extension_id)
            if not record.plugin.user_toggleable: raise PermissionError('plugin_not_user_toggleable')
            running_before = {key for key, item in self._records.items() if item.state == 'running'}
            if not enabled:
                dependents = [key for key, value in self._records.items()
                              if key != extension_id and value.state == 'running'
                              and extension_id in value.plugin.manifest.requires]
                if dependents: raise ValueError(f'plugin_required_by: {sorted(dependents)}')
                errors = self.deactivate(extension_id)
                if errors: raise RuntimeError(f'plugin_deactivation_failed: {errors}')
            previous = set(self._user_disabled)
            if enabled:
                # Temporarily authorize this one explicitly re-enabled plugin.
                # Dependency traversal must still reject any other disabled plugin.
                self._user_disabled.discard(extension_id)
                try:
                    self.activate(extension_id)
                except Exception:
                    self._user_disabled = previous
                    raise
            else:
                self._user_disabled.add(extension_id)
            self._settings[self._CONTROL_KEY] = {'disabled': sorted(self._user_disabled)}
            try:
                self._save_settings()
            except Exception:
                self._user_disabled = previous
                self._settings[self._CONTROL_KEY] = {'disabled': sorted(previous)}
                # Restore exactly the pre-operation runtime visibility. In
                # particular, do not start an inactive plugin if a failed
                # 'disable' never had one running. Revoke dependencies that
                # were activated solely for this failed 'enable'.
                if enabled:
                    new_running = {key for key, item in self._records.items()
                                   if item.state == 'running' and key not in running_before}
                    for key in tuple(new_running):
                        for dependent in self._dependents_first(key):
                            if dependent in new_running:
                                self._deactivate_one(dependent)
                elif extension_id in running_before:
                    self.activate(extension_id)
                raise
            return self.status(extension_id)


    def _register(self, record, kind, key, value):
        items = self._contributions[kind]
        if key in items: raise ValueError(f'{kind} already registered: {key}')
        if kind in ('panels', 'renderers'):
            if not isinstance(value, dict):
                raise TypeError(f'{kind} descriptor must be an object')
            # A contribution is a declarative, detached Shell descriptor.
            # Callers cannot mutate it behind the generation counter.
            try:
                value = json.loads(json.dumps(value, ensure_ascii=False))
            except (TypeError, ValueError) as error:
                raise ValueError(f'{kind} descriptor must be JSON serializable') from error
        registrar = self._registrars.get(kind)
        cleanup = None
        if registrar:
            try:
                cleanup = registrar(key, value)
                if not callable(cleanup):
                    raise TypeError('registrar must return a cleanup callback')
            except Exception:
                # A registrar that mutated external state before failing must
                # expose a compensating rollback(key, value). Opaque callbacks
                # without that hook cannot promise atomic external registration.
                rollback = getattr(registrar, 'rollback', None)
                if callable(rollback):
                    try:
                        rollback(key, value)
                    except Exception:
                        # Preserve the original registration failure. A broken
                        # compensator is outside our internal ownership model.
                        import logging
                        logging.getLogger(__name__).exception('registrar rollback failed for %s', key)
                raise
        # Publish ownership only after registration and cleanup are valid.
        items[key] = (record.plugin.manifest.id, value)
        self._generation += 1
        def remove():
            items.pop(key, None)
            self._generation += 1
            if cleanup: cleanup()
        record.cleanups.append(remove)

    def _subscribe(self, event, listener):
        if not callable(listener): raise TypeError('listener must be callable')
        entry = [listener, True]
        self._listeners[event].append(entry)
        def cleanup():
            if entry[1]:
                entry[1] = False
                if entry in self._listeners[event]: self._listeners[event].remove(entry)
        return cleanup

    def _dispatch(self, payload):
        for listener, active in tuple(self._listeners.get(payload.get('type'), ())):
            if active:
                try: listener(deepcopy(payload))
                except Exception:
                    import logging
                    logging.getLogger(__name__).exception('extension document event listener failed')

    def _load_settings(self):
        if not self._settings_path or not self._settings_path.exists(): return {}
        try:
            value = json.loads(self._settings_path.read_text(encoding='utf-8'))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError): return {}

    def _save_settings(self):
        if not self._settings_path: return
        self._settings_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._settings_path.with_suffix(self._settings_path.suffix + '.tmp')
        temporary.write_text(json.dumps(self._settings, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(self._settings_path)

    @staticmethod
    def _validate_settings(schema, values):
        if not isinstance(values, dict): raise ValueError('settings must be an object')
        properties = (schema or {}).get('properties', {})
        unknown = set(values) - set(properties)
        if unknown: raise ValueError(f'unknown settings: {sorted(unknown)}')
        for key, value in values.items():
            expected = properties[key].get('type')
            types = {'string': str, 'boolean': bool, 'integer': int, 'number': (int, float), 'object': dict, 'array': list}
            if expected in types and (isinstance(value, bool) if expected in ('integer', 'number') else False): raise ValueError(f'invalid setting: {key}')
            if expected in types and not isinstance(value, types[expected]): raise ValueError(f'invalid setting: {key}')

    def _settings_get(self, record):
        schema = getattr(record.plugin.manifest, 'settings', None) or {}
        defaults = {key: deepcopy(spec.get('default')) for key, spec in schema.get('properties', {}).items() if 'default' in spec}
        stored = self._settings.get(record.plugin.manifest.id, {})
        if isinstance(stored, dict):
            # A malformed or hand-edited user setting must never break plugin activation.
            for key, value in stored.items():
                try:
                    self._validate_settings(schema, {key: value})
                except (ValueError, TypeError, AttributeError):
                    continue
                defaults[key] = deepcopy(value)
        return defaults

    def _settings_update(self, record, values):
        schema = getattr(record.plugin.manifest, 'settings', None) or {}
        self._validate_settings(schema, values)
        key = record.plugin.manifest.id
        was_present = key in self._settings
        previous = deepcopy(self._settings.get(key, {}))
        current = deepcopy(previous) if isinstance(previous, dict) else {}
        current.update(deepcopy(values))
        self._settings[key] = current
        try:
            self._save_settings()
        except Exception:
            if was_present: self._settings[key] = previous
            else: self._settings.pop(key, None)
            raise
        return self._settings_get(record)

    def _cleanup(self, record):
        errors = []
        if record.capability: record.capability._revoke()
        for callback in reversed(record.cleanups):
            try: callback()
            except Exception as error: errors.append(error)
        record.cleanups.clear()
        record.capability = None
        return errors

    def activate(self, extension_id):
        with self._lock:
            activated = []
            try:
                self._activate(extension_id, activated, set())
            except Exception:
                for key in reversed(activated):
                    self._deactivate_one(key)
                raise

    def _activate(self, extension_id, activated, visiting):
        record = self._records.get(extension_id)
        if record is None:
            if extension_id in self._disposed:
                raise ValueError(f'plugin disposed: {extension_id}')
            raise ValueError(f'missing dependency: {extension_id}')
        if record.state == 'running': return
        if record.plugin.user_toggleable and extension_id in self._user_disabled:
            raise ValueError(f'plugin_user_disabled: {extension_id}')
        if record.state != 'installed':
            raise RuntimeError(f'plugin transition in progress: {extension_id}')
        if extension_id in visiting: raise ValueError('circular plugin dependency')
        visiting.add(extension_id)
        for dependency in record.plugin.manifest.requires:
            self._activate(dependency, activated, visiting)
        visiting.remove(extension_id)
        record.state = 'activating'
        context = record.capability = PluginContext(self, record)
        try:
            if record.plugin.structure_parser is not None or record.plugin.format_parsers or record.plugin.presentation_plugins or record.plugin.interaction_handlers:
                record.cleanups.append(self.content._attach(record.plugin))
            cleanup = record.plugin.activate(context)
            if cleanup is not None:
                if not callable(cleanup): raise TypeError('activate must return cleanup or None')
                record.cleanups.append(cleanup)
        except Exception:
            self._cleanup(record)
            record.state = 'installed'
            raise
        record.state = 'running'
        activated.append(extension_id)

    def _deactivate_one(self, extension_id):
        record = self._records[extension_id]
        if record.state != 'running': return []
        record.state = 'deactivating'
        errors = []
        try:
            if record.plugin.deactivate: record.plugin.deactivate()
        except Exception as error: errors.append(error)
        errors.extend(self._cleanup(record))
        record.state = 'installed'
        return errors

    def _dependents_first(self, extension_id):
        """Order each dependent before its dependency, visiting it only once.

        A plugin may depend on more than one ancestor (a diamond graph).
        Recursive uninstall used to revisit and pop the same plugin twice.
        Keep this traversal in the existing runtime; no second registry.
        """
        if extension_id not in self._records:
            raise KeyError(extension_id)
        visited = set()
        ordered = []

        def visit(current):
            if current in visited:
                return
            visited.add(current)
            for key, record in tuple(self._records.items()):
                if current in record.plugin.manifest.requires:
                    visit(key)
            ordered.append(current)

        visit(extension_id)
        return ordered

    def _stop(self, extension_id, *, disposing):
        """One dependents-first transition for both stop and uninstall."""
        with self._lock:
            if extension_id not in self._records:
                if extension_id in self._disposed:
                    return []
                # Preserve the public error contracts of deactivate/dispose.
                raise KeyError(extension_id if disposing else f'plugin not installed: {extension_id}')
            if any(record.state in ('activating', 'deactivating') for record in self._records.values()):
                raise RuntimeError('plugin transition in progress')
            errors = []
            for key in self._dependents_first(extension_id):
                errors.extend(self._deactivate_one(key))
                if disposing:
                    record = self._records.pop(key)
                    try:
                        if record.plugin.dispose:
                            record.plugin.dispose()
                    except Exception as error:
                        errors.append(error)
                    record.state = 'disposed'
                    self._disposed.add(key)
            return errors

    def deactivate(self, extension_id):
        return self._stop(extension_id, disposing=False)

    def dispose(self, extension_id):
        return self._stop(extension_id, disposing=True)

    def dispose_all(self):
        errors = []
        with self._lock:
            while self._records:
                errors.extend(self.dispose(next(iter(self._records))))
        return errors

    def run_command(self, key, *args, **kwargs):
        try:
            command = self._contributions['commands'][key][1]
        except KeyError as exc:
            raise ValueError(f'command unavailable: {key}') from exc
        return command(*args, **kwargs)

    @staticmethod
    def _validate_tool_arguments(schema, arguments):
        if not isinstance(arguments, dict): raise ValueError('tool arguments must be an object')
        required = set(schema.get('required', ()))
        properties = schema.get('properties', {})
        if required - set(arguments): raise ValueError('missing required tool arguments')
        if schema.get('additionalProperties') is False and set(arguments) - set(properties): raise ValueError('unknown tool arguments')
        for key, value in arguments.items():
            expected = properties.get(key, {}).get('type')
            valid = {'string': str, 'integer': int, 'number': (int, float), 'boolean': bool, 'object': dict, 'array': list}.get(expected)
            if valid and (not isinstance(value, valid) or expected in ('integer', 'number') and isinstance(value, bool)):
                raise ValueError(f'invalid tool argument: {key}')

    async def invoke_tool(self, key, arguments, *, grants=(), document_id=None, revision=None, confirmed=False, timeout=30):
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 120:
            raise ValueError('invalid_tool_timeout')
        tool = self.contribution('tools', key)
        self._validate_tool_arguments(tool.parameters, arguments)
        if set(tool.permissions) - set(grants): raise PermissionError('tool capability denied')
        if tool.side_effects and not confirmed: raise PermissionError('user confirmation required')
        binding = getattr(tool, 'binding', 'none')
        call_document_id = document_id if binding != 'none' else None
        call_revision = revision if binding != 'none' else None
        if binding == 'revision':
            if call_document_id is None or type(call_revision) is not int or call_revision < 0:
                raise ValueError('document_binding_required')
            document = self._kernel.document(str(call_document_id))
            if document.revision != call_revision: raise ValueError('revision_mismatch')
        elif binding == 'document' and call_document_id is not None:
            self._kernel.document(str(call_document_id))
        try:
            value = tool.handler(deepcopy(arguments), {'documentId': call_document_id, 'revision': call_revision})
            if inspect.isawaitable(value): value = await asyncio.wait_for(value, timeout=timeout)
            # A revision-bound tool must not return an apparently current result
            # after an edit or tab change while it was running. Pure retrieval
            # tools remain usable even when the active note changes.
            if binding == 'revision':
                if self._kernel._workspace.active_document_id != str(call_document_id):
                    raise ValueError('document_mismatch')
                if self._kernel.document(str(call_document_id)).revision != call_revision:
                    raise ValueError('revision_mismatch')
            if self._contributions['tools'].get(key, (None, None))[1] is not tool:
                raise ValueError('tool_unavailable')
            return {'ok': True, 'result': value}
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            return {'ok': False, 'error': 'timeout'}
        except Exception as error:
            return {'ok': False, 'error': type(error).__name__, 'reason': str(error)}

    def contribution(self, kind, key):
        if kind not in self._contributions: raise ValueError(f'unknown contribution type: {kind}')
        try: value = self._contributions[kind][key][1]
        except KeyError as exc: raise ValueError(f'{kind} contribution unavailable: {key}') from exc
        # Panel/renderer descriptors are values, not mutable shared objects.
        return deepcopy(value) if kind in ('panels', 'renderers') else value

    def contributions(self, kind):
        if kind not in self._contributions: raise ValueError(f'unknown contribution type: {kind}')
        return {key: owner for key, (owner, _) in self._contributions[kind].items()}

    def shell_snapshot(self, generation=None):
        """One locked projection: activation/rollback can never leak partial entries."""
        with self._lock:
            result = {'ok': True, 'generation': self._generation}
            if generation == self._generation:
                return result
            result['contributions'] = {
                kind: [{'id': key, 'owner': owner, **(
                    {'descriptor': deepcopy(value)} if kind in ('panels', 'renderers') else {})}
                    for key, (owner, value) in sorted(self._contributions[kind].items())]
                for kind in ('commands', 'panels', 'renderers', 'services', 'integrations', 'tools')
            }
            return result
