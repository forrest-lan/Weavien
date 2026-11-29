# Weavien Plugin API 1 — current authoritative contract

Weavien has **one plugin type**: `Plugin` in `weavien/core/plugin_runtime.py`, and
**one manifest**: `PluginManifest` in `weavien/contracts/plugin.py`.
`PluginRuntime` exclusively owns identity, installation, dependency resolution,
activation, deactivation, permission grants, and disposal.

## Plugin declaration

```python
from weavien.contracts import PluginManifest, PluginContributions, PluginType
from weavien.core.plugin_runtime import Plugin

manifest = PluginManifest(
    id="sample.example", version="1.0.0", name="Example", type=PluginType.COMMAND,
    contributes=PluginContributions(commands=("sample.hello",)),
    permissions=("command.register",),
)

def activate(context):
    context.register_command("sample.hello", lambda: "hello")

plugin = Plugin(manifest, activate)
```

For Markdown/structural content contributions, the **same** `Plugin` may include
`structure_parser`, `presentation_plugins`, and `interaction_handlers`; their
corresponding `PluginCapability` entries are required in the manifest. They are
installed and removed atomically with the plugin's activation and cleanup.
There is no separate bundle/extension plugin type.

## Contributions and lifecycle

The activation context supports `register_command`, `register_panel`,
`register_renderer`, `register_service`, `register_integration`, `register_tool`,
`subscribe`, and scoped document/settings capabilities. Registered IDs must be
listed in the manifest, and permissions must be explicitly granted. Activation
may return an additional cleanup callback. The runtime owns its revocation.

```python
runtime.install(plugin, grants=manifest.permissions)
runtime.activate(manifest.id)
runtime.deactivate(manifest.id)  # reusable
runtime.dispose(manifest.id)     # final
```

`ContentRegistry` stores only typed parser/presentation/interaction contributions.
It does not manage plugins or lifecycle. `ExtensionPoint` describes a **host
contract**, not a competing plugin class. The term `extensions` in legacy content
module paths only means implementations, not another registration system.

Python plugins execute in-process; permission checks are capability gates,
**not a security sandbox**. Hosts (pywebview) and editors (CodeMirror) are
technology adapters, not the owners of canonical text Source.
