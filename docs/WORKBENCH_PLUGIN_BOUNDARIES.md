# Workbench / UI Provider Boundaries — Workbench 与界面插件边界

**Markdown First / Markdown 优先**: Markdown is the primary/default document experience. Other resource editors (PDF, whiteboard, etc.) are future optional view extensions; none may require altering Markdown Source.

**Kernel owns authoritative data / 内核管理权威数据**: Document identity, Source, Revision, transaction, workspace, and Proposal confirmation are not owned by a view. CM6 is never a Source authority.

**Workbench owns layout / 主容器拥有布局**: Slots for menus, tabs, central content, left/right docks, status and focus are shell-owned. Product plugins contribute declarative panels and commands through the **existing** PluginRuntime, not a second registry.

**View owns its adapter / 视图拥有适配器**: `js/editor/cm/editor_client.js` now exports `markdownEditorProvider` as the built-in default view factory, reusing the stable `createEditorRuntime` entry point. The provider wraps existing CM6 and exposes the same editor client. This is **not** a promise that third-party central ViewProvider install/uninstall is implemented in Preview 2. Its lifecycle and routing require their own backward-compatible public contract and tests.

**Tab close is not plugin disable / 关闭标签不等于停用插件**: A panel can be dismissed and reopened while its plugin remains active. Disabling a plugin cleans up its registered contributions. A document Tab close does not disable Markdown. Dynamic central view contributions are not enabled yet.

**Editor boundary / 编辑器边界**: Selection, focus, scroll, measure, viewport, IME, transactions, undo/redo are CM/Editor Adapter owned. `cm.config` is non-operational configuration only. External styles MUST NOT contain `.cm-*` selectors.

**UI tokens / 界面视觉变量**: `css/workbench_finish.css` refines only menu/tab/sidebar/panel controls; it does not change document typography, editor geometry or official document paper styles. References to Idea Note (MIT) and Markra (AGPL) are design study only; no third-party source code is copied.

**Plan / 后续**: Validate the provider interface against a second independent read-only view before adding any dynamic editor registration to the existing PluginRuntime. Do not migrate CM by rewriting its internals.
