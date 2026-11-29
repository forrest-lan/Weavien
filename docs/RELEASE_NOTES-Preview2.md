# Weavien v0.7.0 Preview 2 — 源码试用候选

Based on the user-tested RC2.6 plugin lifecycle and Windows-build-validated Preview 1 buildfix source tree. Preview 2 is a **candidate**, not an independently Windows-tested EXE.

- **Workbench visuals**: calmer unified outer Shell (menus, document tabs, sidebar, plugin tabs, AI panel and status) inspired conceptually by Idea Note and Markra. Existing Markdown prose fonts, sizes, line spacing, margins and CM6 CSS untouched.
- **Markdown First Provider**: explicitly exported, functional `markdownEditorProvider` wrapping the existing editor client; backward-compatible `createEditorRuntime`. No new plugin registry or dynamic central-view host yet.
- **GFM extensions**: extended bare URL/email autolinks, one-/two-tilde strikethrough, backtick-aware table pipe splitting, Source-position-correct CRLF paragraphs.
- **HTML exports**: inline formatting in table cells and a safe URL-scheme filter. No executable raw HTML.
- **Safety**: Source untouched, Proposal and Revision behaviors unchanged; plugin tab close/deactivate semantics preserved. Existing license unchanged.

See `GFM_COMPATIBILITY.md` and `WORKBENCH_PLUGIN_BOUNDARIES.md` for implemented scope versus future interfaces. **Full official GFM conformance has not been demonstrated.**

## Release gates still open

1. Real Windows GUI & EXE regression for this exact build.
2. Official GFM spec-example suite and edge cases.
3. Final third-party notice/license inventory, especially Mermaid transitive dependencies and bundled CodeMirror submodules.
4. User's decision on public redistribution terms (current `LICENSE` is evaluation-only).

## cleanup1 — 设置持久化安全收口

- `SettingsStore.set/update/reset` 共享提交与通知路径，避免三套保存逻辑漂移。
- 应用配置使用同目录临时文件和原子替换；磁盘写入失败保留上一份完整设置，恢复内存数据，不发布虚假 `settings:changed`。
- 复用 RC2.6 开发版测试工具进行外部回归；它们不会被重新打进 Preview 源码 ZIP。
- 本次不修改 CM6、插件 Kernel、Markdown/GFM、标题/文件名逻辑、Shell/主题 CSS。
- 仍是候选版：Windows GUI、完整 GFM 官方规范套件、第三方许可检查尚未完成。

## Cleanup 2 — Shell 风格与样式归属收口（Material-inspired）

- 统一主菜单、Tab、左右面板及拖拽分隔线的轻量色阶分隔，活动文档 Tab 使用轻量强调线。
- 旧 `shell.css` 深色调色板与 `themes.css` 重复，已删除重复定义并保留唯一主题文件；Shell 界面没有引入 Material UI 运行依赖。
- **未改** Markdown Source、字体/字号/行距、CM6、插件运行时、自动编号行为、公文和 AI 业务逻辑。
- 静态 CSS/JS/Python 检查及定向交互脚本通过；Chromium 轻量主题样式测试通过。Windows 实机视觉和全量历史测试仍需补验。
- 风格契约详见 [`SHELL_VISUAL_LANGUAGE.md`](SHELL_VISUAL_LANGUAGE.md)。

## Cleanup 3 — JS 重复入口收口（等价整理）

- `js/shell/plugin_panels.js`：面板挂载和菜单查询统一使用一处贡献资格校验，减少判断条件漂移。
- `js/shell/outline_panel.js`：复用 Structure/Presentation 的标题投影读取，避免折叠和刷新分别维护相同筛选/排序。
- `js/main.js`：移除无调用方的旧 AI 面板偏好切换函数（保留当前实际设置/可见性流程）。
- 只清理重复/废弃代码，未改变 UI、Markdown Source、CM6、自动编号、Agent、插件启停、设置持久化与公文逻辑。
- 针对性 JS 回归覆盖插件、菜单、大纲、工作区、AI、自动编号及 CM 编辑行为；Windows GUI 仍需验证。

## Cleanup 4 — 文件与帮助菜单收口

- 文件菜单的导出能力归并到一个按插件 `export.*` 贡献过滤的二级菜单；取消冗余的 Markdown 导出入口和 Word/WPS 直接打开命令。保留 DOCX/HTML/PDF 服务。
- 演示文档统计命令和侧栏插件退出默认安装，正式 `weavien.document-tools` 保留 `document.statistics` 只读 Agent 工具。
- 插件示例源文件仍可供开发者显式安装测试；不再默认为普通用户提供演示 UI。
- 未改变文件保存、编辑器、GFM、Document Kernel、Proposal 和插件生命周期。Windows GUI 菜单交互仍待验收。
