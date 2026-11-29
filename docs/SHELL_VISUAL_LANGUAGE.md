# Weavien Shell 视觉语言 / Shell Visual Language

本轮外观采用 **Material 3-inspired tonal separation / 借鉴 Material 3 的色阶分区**，并非导入 Material UI 框架或复制组件。

## 已实现（仅外壳）

- `themes.css`：唯一 Shell 调色板。`--wv-shell-divider` 统一面板分界，`--wv-shell-surface-tonal` 负责浅色外壳层次，`--wv-shell-menu-elevation` 仅供菜单/浮层使用。深色、跟随系统沿用既有设置逻辑。
- `workbench_finish.css`：主菜单、文档 Tab、侧栏、AI 外壳、拖拽分隔器仅使用这些主题 Token；活动文档 Tab 增加 2px 强调色识别线（不改变尺寸或点击区）。
- `shell.css`：删除重复的旧深色调色板；保留现有布局、尺寸、响应式规则。

## 不可突破边界 / Hard Boundaries

- Markdown First / Markdown 优先。正文纸张颜色、字号、行距和 Markdown 语义原样保留。
- Source First / 源码唯一真源。Shell 样式不得修改任何文档内容。
- CM6 Native First / CodeMirror 原生行为优先。Shell CSS 不得选择或覆盖 `.cm-*`。
- Layout belongs to Workbench / 布局属于 Workbench。主题仅控制颜色和层次，不改变 Pane 尺寸、滚动、选区和光标。
- UI slots belong to Shell; slot content belongs to Plugin / 容器属于 Shell、内容属于插件。新增插件面板应使用已有 CSS Token，不内置主题配色。

Windows GUI 的四种主题视觉验收仍需人工确认。本轮不引入新主题选择项及外部运行时依赖。
