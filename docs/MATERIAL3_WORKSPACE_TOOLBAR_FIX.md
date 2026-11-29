# Material 3 工作空间工具栏修订

基线：Material3-Desktop-Study。保留前轮设置分组、Tab 选中修复及模板跨窗口打开修复。

问题：上一版已经替换 SVG 路径，但仍沿用裸图标布局，缺少按钮分组和主要入口。原有 inline-flex 显示规则覆盖了 hidden，使无工作空间时的“移出”操作仍可能显示。

修订：
- 共享图标改为同字重的 Google Material Symbols Rounded，本地内嵌路径；同步更新许可证来源说明。
- “选择工作空间”改为整行、带文字的 tonal 主入口；三个次要文件操作和移出操作统一为 32px 圆角图标按钮，20px 图标。
- 保留原按钮 ID、title/aria-label 和操作接口。图标初始化保留明确文字标签，重复初始化不会重复追加。
- 无工作空间时禁用新建文档、新建文件夹、导入操作；明确隐藏移出按钮。选中或退出工作空间后同步更新状态。
- 重新生成主窗口与模板窗口桥接资源。

修改：index.html、js/shell/ui_icons.js、js/shell/workspace_files_panel.js、css/theme_visuals.css、THIRD_PARTY_NOTICES.md、public/vendor/material-symbols/README.md、tests/tab_selection_icons.test.cjs、tests/workspace_tree_panel.test.cjs 及 public/bridge 中两套生成资源。

验证：47 项 JS 测试通过，含空/打开/退出工作空间的工具状态和重复图标初始化；21 项 Python 回归通过；verify_bridge_assets.py 与 ZIP 完整性通过。未在 Windows 实际渲染验收。

请验证：未选工作空间时只有选择入口可操作，无移出按钮；选择后次要操作可用；退出后恢复空状态。图标按钮应有统一容器，不再是散落的裸图形。
