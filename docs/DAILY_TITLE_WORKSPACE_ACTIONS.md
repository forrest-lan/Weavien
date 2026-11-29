# 每日文档标题与空间操作可辨识性

基线：Material3-Workspace-Toolbar-Fix；保留此前主编辑器打开、模板跨窗口确认与 Material 3 风格。

## 改动
- 每日工作记录（templates/daily/records/YYYY-MM-DD.md）的显示名，使用原 DocumentSnapshot 的 filenameCandidate/titleCandidate 投影，跟随正文首行标题；不另建标题解析器、不改文档内容、不改变日期文件路径。不改变普通已保存 Markdown 的标题规则。
- 无可用首行标题时回退日期文件名；悬停路径仍保留。标题修改通过现有 CM6/协议快照更新后反映在 Tab。
- 默认模板的首行来自原模板；已有每日记录仍保持其原文。如截图中的首行为“默认每日工作模板”，Tab 会显示相同标题。没有为了配合 Tab 而自动重写任何已有记录。
- 空间操作改为更醒目的 Material Symbols Rounded 填充图标，并标注“新建文档”“新建文件夹”“导入文件”“移出空间”。选择工作空间为整行主入口，次要操作为两列排列。
- 未选空间时保持操作禁用逻辑，略提高可见度；移出按钮继续正确隐藏。保留原 ID、事件及文件接口。

## 修改文件
js/main.js、js/shell/ui_icons.js、index.html、css/theme_visuals.css；新增 tests/daily_tab_title.test.cjs；重新生成 public/bridge 两套 HTML/JS 压缩资源。

## 验证
52 项 JS 测试通过，包含 Windows/Unix 路径下每日标题、标题更新、空标题回退、普通文件不变和快照无修改；21 项 Python 测试通过；桥接资源与 ZIP 检查通过。
Windows 实际渲染尚未验收。请检查：截图中每日文档 Tab 是否与首行一致；修改首行并提交后更新、切换标签再回来仍一致；空间操作文字清楚，选空间后可以正常新建/导入。
