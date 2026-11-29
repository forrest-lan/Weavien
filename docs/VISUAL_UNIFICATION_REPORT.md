# 视觉规范整合候选版（2026-11-14）

基线：用户已验收的 Weavien-2.4.7-Theme-Visual-Layer-Extraction-flat-source.zip。原包保留。本包为候选源码，内部产品版本号沿用基线。

## 本轮变更

- themes.css 改为兼容入口，引用 theme_visuals.css，不再维护第二份调色板。
- Shell、AI、每日页面、笔记胶囊、OFES 公共渲染控件的多组固定颜色、圆角和阴影改为共享变量。组件结构、布局与事件仍由原模块管理。
- 增加警告、危险、强调色上文字、遮罩等语义角色；旧圆角与阴影变量改为动态别名。
- 独立提示词窗口与每日模板窗口使用同一视觉文件；初始加载及重新获得焦点时只读获取外观设置，跟随系统深浅切换。没有增加设置写权限。
- 提示词独立窗口保留原模板保存、脏状态、关闭确认接口；每日模板仍在主编辑器编辑。
- 重新生成 Direct Bridge 的主界面与模板界面 HTML/JS 压缩资源，避免源码与打包入口不一致。

## 验证

- Python：20 passed（外观只读权限、嵌入源一致性、桥接资源、模板窗口、每日模板、外观持久化）。
- JavaScript：8 passed（模板切换、保存、脏状态确认、每日页面及工作台 Tab 生命周期）。测试加载器更新为支持多条模块 import。
- CSS 顶层语法解析通过；verify_bridge_assets.py 全部检查通过。
- Playwright 视觉契约测试已附带，但 Chromium 因环境的 socket 权限限制未启动，未取得真实渲染结果，不计为通过。运行时可通过 CHROMIUM_PATH 指定浏览器。

## 待 Windows 实机验收

1. 精致/极简/经典 × 浅色/深色：主菜单、Tab、侧栏、AI 设置/对话、每日页面、记一笔、文件搜索。
2. 两个独立模板窗口：打开后及主窗口改变设置再切回时，颜色、圆角、字体跟随；系统模式随系统切换。
3. 模板保存/取消/关闭确认；长内容滚动；键盘焦点与禁用态。
4. Markdown 阅读主题、公文预览、导出保持基线表现。

本轮未修改 CM6、正文样式文件、文件操作、导出、公文版式和 AI 执行逻辑。尚未宣称全应用视觉验收完成；历史演示页面、文档内容与第三方渲染资源未做批量换肤，残留组件样式仍需结合实际页面继续审视。

## 修改文件

- template-editor.html
- css/ai.css
- css/daily_workbench.css
- css/ofes_workspace.css
- css/outline.css
- css/shell.css
- css/theme_visuals.css
- css/themes.css
- hosts/daily_template_window.py
- hosts/template_editor_window.py
- js/ofes/dynamic_ui_renderer.css
- js/shell/template_editor_window.js
- public/bridge/main.html
- public/bridge/main.js.gz
- public/bridge/templates.html
- public/bridge/templates.js.gz
- tests/template_window_form.test.cjs
- tests/test_visual_unification.py
- tests/visual_contract.test.cjs
- hosts/window_appearance.py
- js/shell/standalone_appearance.js
