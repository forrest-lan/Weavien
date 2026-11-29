# 标签与图标统一（2026-11-14）

基线：Template-Editor-Open-Fix；保留此前设置布局、每日安排打开和模板主编辑器打开修复。

## 改动
- 修复每日工作台显示时文档标签仍选中的问题：可见页面只有一个 aria-selected=true。后台文档的脏状态继续保留，不影响未保存编辑。
- 顶部文档标签和每日工作台标签统一高度、图标、间距、关闭按钮及选中下划线；清理空白脏状态占位和选中标签的重复底边装饰。
- 侧栏视图与 AI 对话/审稿切换改为较轻的文字加下划线样式，避免与顶部页面标签争夺层级。
- 新增 ui_icons.js，集中维护 24×24 网格、1.7 线宽、currentColor 的线性 SVG。替换顶栏、工作空间操作、AI 模型设置/收起、设置关闭、文档/工作台关闭、知识库面板关闭等图标。原按钮 ID、监听器、title/aria-label 保留。
- 移除知识库维护按钮通过位置添加的字符装饰；保留明确的文字操作名。
- 主编辑器、文件读写、CM6、导出、模板存储及插件执行接口未变。未引入图标字体或网络依赖。

## 文件
index.html、js/main.js、js/shell/ui_icons.js、js/shell/ai_dialog.js、js/shell/settings_dialog.js、js/shell/ai_dialog.js、js/plugins/knowledge_library_panel.js、css/shell.css、css/theme_visuals.css、tests/tab_selection_icons.test.cjs，及重新生成的 public/bridge 两套 HTML/JS 压缩资源。

## 验证
55 项 JS 测试通过，包括文档/每日工作台互斥选中、后台文档脏状态、图标一致性、每日打开与模板跨窗口请求回归；21 项 Python 测试通过；桥接资源检查、ZIP 校验通过。

尚未完成 Windows 实际渲染验收。请重点检查三种风格和深浅模式中的标签选中/关闭、Tab 横向溢出、窄窗口、空间工具按钮与 AI 设置的尺寸及对齐；确认每日工作台和文档切换只有一页被选中，未保存文档标记仍在。
