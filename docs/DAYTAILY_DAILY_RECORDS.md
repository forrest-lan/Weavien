# Daytaily 每日工作记录

基线：Weavien-2.4.7-Daily-Title-Workspace-Actions-flat-source；保留 Material 3、空间工具栏及主编辑器/模板编辑打开修复。内部产品版本沿用基线。

## 规则与实现
- 今日工作是一份普通 Markdown，路径：当前工作空间/daytaily/YYYY-MM/YYYY-MM-DD.md，首次创建时首行 # YYYY-MM-DD。Tab 复用既有文档身份投影显示日期标题。
- 首次打开才创建月份目录及文档；日期和路径边界校验后使用独占创建，已有文件不会被覆盖。跨月自动切换目录，无独立数据库。
- 复用 FileSystemService、FileDialogPort、RuntimeBridge、现有 openDocument/DocumentProtocol/CM6。没有第二套编辑器或文件管理器。
- 无工作空间时，主页明确提供“选择工作空间”“另存为”。选择后按月归档；另存使用系统对话框，默认日期文件名，记住用户选中的当天路径。取消不会生成记录；另存选到已有文件时打开原文，不覆盖。
- 首页预览来自已保存文件，设置中的旧 plan 不再作为今日记录来源。进入首页、保存记录或切换工作空间时重新读取；编辑中的未保存内容仍以主编辑器为准。
- 首页主入口为“打开今日工作”；提供当前空间的“查看历史记录”，倒序展示最多100项 Markdown（通过现有文件枚举能力扫描最多2000个条目）。模板管理移到独立次要入口，只影响新建默认结构；模板窗口的“应用到今天”不再显示。
- 新建时复用默认模板的结构，将模板首个一级标题替换为当天日期。模板文件自身不变。旧模板应用事件仅产生草稿，不自动替换每日记录。
- AI 整理收进折叠区域，结果明确标为建议草稿，可参考后在主编辑器整理；不自动写入记录。页面偏好保存与文档保存分开提示。
- 原程序数据目录中的旧记录及 settings 中的旧草稿保留，不自动迁移；原文件仍可通过最近文件/打开文件访问。本次没有移动、删除或重写这些记录。

## 修改文件
runtime/files.py、runtime/bridge.py、hosts/native_shell_api.py、hosts/daily_template_window.py、js/daily/daily_workbench.js、js/main.js、index.html、css/daily_workbench.css、tests/test_daily_records.py、tests/daily_workbench.test.cjs、tests/daily_tab_title.test.cjs，以及 public/bridge 两套生成资源。

## 验证
- Python：27项回归通过，其中6项直接验证真实临时目录中的按月归档、不覆盖、无空间、选择/另存取消、选择成功、另存路径记忆、切换空间、历史范围、日期与符号链接边界。
- JS：56项通过，包括首页磁盘来源与建议隔离、无空间入口、日期标题、文件打开失败保留页面、Tab、空间树和插件生命周期。
- 桥接资源检查全部通过，Daily CSS 解析无警告，ZIP完整性通过。
- Windows WebView2实际界面、系统对话框及真实本地AI尚未实机验收。

## 建议实机验收
1. 选择工作空间，点击打开今日工作：检查 daytaily/年-月/日期.md，首行与Tab日期标题。
2. 编辑并保存，再回首页/再次打开：确认内容保留且预览更新。
3. 切换另一空间：同一天对应各自独立文件，历史列表不串空间。
4. 退出空间：选择空间/另存可用，取消无文件；另存后当天重复打开复用所选位置。
5. 修改默认模板仅影响以后新建记录；AI建议不直接改动已保存的工作文档。
