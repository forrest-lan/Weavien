# Material 3 桌面风格试用版

基线：Weavien-2.4.7-Tabs-Icons-Consistency-flat-source。原包保留；保留每日安排、模板跨窗口编辑、Tab 互斥选中等已有修复。内部版本标识沿用基线。

## 本版外观
- 采用 Material 3 inspired 的紧凑桌面设计。浅灰蓝分区、蓝色强调色，深色模式配套独立语义色；并非引入 Material 组件框架或完整规范认证实现。
- 在 theme_visuals.css 中集中定义 Material 语义色，映射既有 --wv-* 组件接口。三种风格共用组件与颜色角色，保留不同圆角和阴影强度。
- 调整主栏、文档 Tab、侧栏和 AI 面板层级；减少不必要分隔线、卡片描边和重阴影。桌面工具栏为 40px，页面标签为 38px；沿用已有布局及尺寸响应机制。
- 设置分成外观与界面、编辑与布局、文章阅读三个区；CSS 自定义入口默认折叠，仍可加载/清除。所有原有 data-setting 项均保留且仅出现一次。
- 主要图标切换为 Google Material Symbols Outlined、400 字重的 SVG 路径；本地嵌入，无字体下载和联网依赖。Apache-2.0 许可证与来源在 public/vendor/material-symbols/。
- 独立窗口继续共享视觉源，并补齐其字体预设与 regular 字重映射。

## 修改文件
css/theme_visuals.css、js/shell/settings_dialog.js、js/shell/ui_icons.js、js/shell/standalone_appearance.js、THIRD_PARTY_NOTICES.md、tests/tab_selection_icons.test.cjs、新增 public/vendor/material-symbols/ 许可证及来源、重新生成 public/bridge 两套 HTML/JS 压缩资源。

## 验证
- 55 项 JS 测试通过；21 项 Python 测试通过。
- CSS 经 esbuild 解析无警告；verify_bridge_assets.py 全部检查通过；ZIP 完整性校验通过。
- 与上一包逐字节比较：document.css、reading_themes.css、editor.css 以及三份公文排版/预览 CSS 均未修改。
- 所有设置项保留且无重复。CM6、文件 API、模板存储、导出及 AI 执行逻辑未改动。
- Chromium 受当前环境 socket 权限限制无法启动，未取得浏览器渲染结果，Windows 实机视觉与窗口回归尚未验收。

## 使用与验收
解压后按原方式运行。新外观直接生效，无需安装 Node/npm 包。外观设置中的精致/极简/经典仍可切换；浅色/深色/系统模式保留。若使用自定义程序外观 CSS，可能覆盖本版样式，查看样板时可先清除自定义外观 CSS。

重点观察：主窗口比例和层级；设置分组与长内容滚动；三种风格及深浅模式；空间和 AI 工具按钮对齐；每日工作台与文档切换；模板编辑真实打开及保存。请将本版视为风格试用，待确认后再确定是否作为新验收基线。
