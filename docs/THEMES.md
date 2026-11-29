# Weavien 界面主题 / Shell Themes

主题属于 Shell 非操作性配置，不写入文档 Source，不改变 Markdown 字体、字号、行距，也不影响 CM6 原生几何/选区/滚动。

- **浅色（light）**：延续 Preview 2 的默认外观。
- **色彩化（color）**：保持浅色 Shell，扩展 Markdown Presentation 的内容配色。
- **深色（dark）**：深色菜单、Tab、侧栏、设置与 AI 外壳，中央 Markdown 纸张仍为浅色以保持写作体验。
- **跟随系统（system）**：监听操作系统色彩偏好并自动切换 Shell 浅色/深色。

在 **文件 → 设置 → 主题** 选择，并可设置强调色。配置通过现有 Python `SettingsStore` 持久化到 `appearance.theme` 和 `appearance.accent`。

## 文件职责

- `css/themes.css`：统一颜色令牌和主题特定的 Shell / Presentation 配色，禁止 `.cm-*` 选择器。
- `js/shell/settings_dialog.js`：主题选择、系统变更监听与强调色验证（已与设置面板合并）。
- `js/shell/settings_dialog.js`：界面控件及现有配置读写，不承载配色实现。
- `js/editor/cm/cm_config_*`：CodeMirror 内部样式归其专有 `cm.config` 接口；主题绝不经外部 CSS 改写 CM 内部 DOM。

主题切换不修改 Source；PDF/Word、公文独立导出样式不受 Shell 主题影响。用户自定义主题文件及插件主题贡献点暂未开放。

## Shell 外观分隔（Material-inspired）

菜单、Tab、侧栏、插件与 AI 面板的浅层分隔统一使用 `--wv-shell-divider`、`--wv-shell-surface-tonal` 和 `--wv-shell-menu-elevation`；不得在 `shell.css` 另设深色调色板。详见 [Shell 视觉规范](SHELL_VISUAL_LANGUAGE.md)。
