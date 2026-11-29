# Legacy Runtime Command Registry

## Decision

`runtime.commands.CommandRegistry` and `HostRuntime.commands` remain available as a **legacy compatibility surface**. They are not the registration path for current product plugins. New product commands must be declared through `PluginRuntime` contributions so permissions, lifecycle, and withdrawal remain owned by the product-plugin kernel.

## Evidence from the current source

- `HostRuntime` constructs and exposes `commands`.
- `runtime.__init__` publicly exports `Command` and `CommandRegistry`.
- Current built-in product commands register through `ExtensionContext` in `weavien/product_plugins/builtins.py`.
- The current Shell consumes product command contributions from `product_shell_snapshot`; it does not register product commands in `HostRuntime.commands`.

## Cleanup decision

- **KEEP** the compatibility surface for now; removing it would be a public API break.
- **DO NOT EXTEND** it for new product features.
- **REMOVE only after** a versioned deprecation window, external-consumer review, and a migration plan.
- Do not merge it into `PluginRuntime`: the legacy host registry has no plugin manifests, grants, or lifecycle ownership.

This decision deliberately favors an explicit legacy boundary over speculative deletion.
