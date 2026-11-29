# Weavien Slim-RC 中文内部链接 GUI 定点验证

日期：2026-11-29（Asia/Shanghai）
范围：仅对独立解压的 90.31 MiB Slim-RC 验证中文内部链接问题。没有修改桌面应用源码、配置、冻结包或源码 ZIP；未执行远程发布、Tag、Release 或许可证操作。

## 结论

按用户指定的复现文件和链接，在独立解压的 Slim-RC WinForms/WebView2 界面中使用真实 Ctrl+单击，中文相对路径加中文标题锚点连续两次均成功打开 `项目计划.md`，并定位到 `工作安排`。同一 GUI 还通过了中文路径无锚点、仅标题锚点、英文路径与锚点、带空格的 URL 编码路径；非法越界路径被拒绝；普通单击没有导航。

**本轮未能复现产品代码缺陷，因此没有产品补丁，也没有生成 Slim-RC2 ZIP。** 之前报告的 GUI 失败缺少可核对的鼠标事件/DOM/桥接跟踪，无法追溯证明其失败阶段。本轮排查时发现，自动化工具 `pywinauto` 的 `click_input(pressed=...)` 需要 `pressed='control'`；用 `pressed='CTRL'` 时 Control 没有作为修饰键发出，实际效果是普通单击，CM6 留在当前文档并显示链接源语法。改用受支持的 Control 注入后，用户给出的失败案例可重复通过。因此当前证据更支持此前失败是 GUI 测试输入未携带 Control，而不是中文路径/锚点处理缺陷；由于旧尝试未留输入事件日志，此归因不能反向视为对旧事件的直接证明。

结论仅限本报告列出的链接验收项，不代表对整个 Windows 包重新做了完整发布认证。

## 指定最小复现

夹具位于实验目录外部：

- 源文件：`C:\Weavien-Package-Slimming-Experiment-20261129\link-gui-fixtures\笔记\首页.md`
- 源文本：`[查看安排](项目计划.md#工作安排)`
- 目标文件：`C:\Weavien-Package-Slimming-Experiment-20261129\link-gui-fixtures\笔记\项目计划.md`
- 目标标题：`## 工作安排`

下表是从独立解压目录 `C:\Weavien-Package-Slimming-Experiment-20261129\slim-rc-independent-extract\Weavien\Weavien.exe` 打开的真实 GUI 结果：

| 案例 | 状态 | GUI 观察 |
|---|---|---|
| 中文相对路径 + 中文标题：`项目计划.md#工作安排` | **PASS，连续两次** | 激活 `项目计划.md` 标签，状态显示“已切换 · 项目计划.md”；大纲中的“工作安排”高亮，编辑区滚动/光标落到目标标题附近 |
| 无锚点中文路径：`项目计划.md` | **PASS** | 激活中文目标文件标签 |
| 仅中文标题锚点：`#目标位置` | **PASS** | 保持在 `仅标题.md`，长文滚动到末尾目标标题；大纲高亮“目标位置” |
| 英文路径 + 英文锚点：`target.md#roadmap` | **PASS** | 激活 `target.md`，状态显示已切换 |
| 空格文件名及 URL 编码：`target%20file.md#space-title` | **PASS** | 激活 `target file.md` 标签 |
| URL 编码中文路径及锚点 | **PASS（自动化解析矩阵）** | `%E9%A1%B9...md#%E5%B7%A5...` 解码为中文相对路径和标题；真实 GUI 本轮覆盖的是原生中文 URL 与空格编码路径 |
| 越界路径：`../../../../outside.md` | **PASS（拒绝）** | 标签未切换；状态显示“内部链接需要已保存的文档和有效的相对路径” |
| 普通单击，无 Ctrl | **PASS（不导航）** | 活动标签保持当前源文档，没有打开目标文档；普通编辑交互仍由 CM6 接管 |

Control 点击由 GUI 自动化明确使用 `pressed='control'`，没有通过 Node 单测替代桌面界面验证。测试中的 Markdown 文件和恢复数据仅在实验目录/profile 中，不涉及正式用户文档。

## 调用链逐层结果

1. **CodeMirror 6 事件**：`createLinkClickExtension` 使用 CM6 `EditorView.domEventHandlers({ click })`；只在 Ctrl/Cmd、左键、空选择条件下处理，普通单击返回 `false`。正确 Control 输入下事件生效，普通单击保持编辑行为。
2. **DOM 链接节点**：Python Markdown Presentation 将目标 Markdown 链接投影为 `link` item；渲染层建立 `.wv-link[data-href]`。截图显示链接文本，Ctrl+单击后触发标签切换和锚点定位。
3. **链接解析/编码**：`internalLinkTarget` 对文件部分和 fragment 各做一次 `decodeURIComponent`。原生中文与百分号编码用定向断言验证；空格路径 `target%20file.md` 解码后打开正确文件。非法百分号编码返回拒绝。
4. **`link.navigate`**：CM6 扩展回调由 Editor Client 的 `_emit("link.navigate", { target })` 分发为前端 `CustomEvent`，`main.js` 在 `editor.addEventListener` 中接收；它本身不是 Python 桥接消息。随后监听器调用现有 `openDocument`，其中 `runtime.call("open_markdown", path)` 才通过宿主运行时桥接到 Python，接着使用 `protocol.openTextNew` 和编辑器 `loadSnapshot`。目标标签成功激活及状态提示证明这段调用链完成。
5. **相对路径基准/边界**：`relativeDocumentPath(currentSnapshot.path, file)` 以当前文档路径为基准；越过盘符根的相对路径返回拒绝并显示状态提示。未更改既有文件权限或路径边界。
6. **目标文档打开**：沿用 `openDocument`：调用宿主 `open_markdown`，再走 `protocol.openTextNew` 和 `editor.loadSnapshot`；GUI 标签名称与激活状态证实目标通过现有打开流程载入。
7. **标题定位**：`anchorPosition` 复用现有 Presentation heading items、`contentRange` 和 `headingSlug`；找到标题后调用编辑器 `navigateTo({ anchor })`。中文标题在大纲高亮，长文仅标题场景滚动到文末目标。
8. **异常处理**：路径拒绝有状态提示；链接处理异步异常由 `catch` 转为状态栏错误。本轮成功路径没有异常；没有发现会静默吞掉这条路径异常的证据。

## 修改与补丁

- **应用源码修改：无。** 现有实现通过本轮真实 GUI 复测，没有足够证据支持改动。
- **正式仓库测试文件修改：无。** 新增覆盖以实验目录中的临时 Node 测试运行；现有仓库测试与源码保持不变。
- **隔离工作副本/EXE 修改：无。** 未重打包。
- **唯一工作区交付文件：** `WEAVIEN_INTERNAL_LINK_GUI_FIX.md`（本报告）。

不生成 Slim-RC2：生成新包的前提是确认产品问题并完成修复。本轮没有可证明必要的产品补丁；重新打包会制造一个内容无差异且未经新增代码更改的包，不能作为修复交付。

## 自动回归

| 命令/测试 | 结果 |
|---|---|
| `node --test tests/link_selection_interactions.test.cjs tests/internal_link_navigation.test.cjs` | **PASS：5/5** |
| 实验目录 `link_regression_matrix.test.cjs` | **PASS：1/1**；覆盖中文原生路径/标题、空格编码、英文路径、百分号编码中文、仅锚点、非法编码、绝对路径拒绝、跨根越界和中文标题定位 |
| 全量 `node --test` | **PASS：121/121，0 fail，0 skip**；Playwright 未安装的提示属于可视化子检查提示，不影响 Node 汇总结果 |
| Python 定向解析断言 | **PASS**：`MarkdownStructureParser` 保留精确 href `项目计划.md#工作安排`，链接标签/目标范围存在；脚本位于实验目录 |
| Python 全量测试 | **NOT RUN**：本轮无 Python 源码变更；此前 Slim-RC 验证报告中的 Python 全量结果不在本轮重跑范围 |

## 真实 GUI 截图

截图保存在实验目录，未复制进正式发行包：

- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-chinese-path-and-heading-1.png`
- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-chinese-path-and-heading-2.png`
- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-chinese-path-no-anchor.png`
- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-anchor-only.png`
- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-english-path-and-anchor.png`
- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-space-url-encoded.png`
- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-escape.png`
- `C:\Weavien-Package-Slimming-Experiment-20261129\gui-ordinary.png`

其中中文路径+标题截图可见目标标签已激活；仅标题截图可见编辑区已滚到长文末尾标题，大纲目标高亮。

## 冻结产物核对

本轮前后哈希一致，均未修改：

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| 原 235.53 MiB Windows ZIP：`D:\Weavien-2.0-P4-TestSource\release\Weavien-2.0-Windows-x64.zip` | 246,973,897 B | `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0` |
| 90.31 MiB Slim-RC：`C:\Weavien-Package-Slimming-Experiment-20261129\Weavien-2.0-Windows-x64-Slim-RC.zip` | 94,694,229 B | `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96` |
| 88.99 MiB 原实验包：`C:\Weavien-Package-Slimming-Experiment-20261129\Weavien-2.0-Windows-x64-Slim-Experiment.zip` | 93,314,684 B | `E394DA4EBB2B45D7312E93E065338F0A6CCED5D976E718926C714EF8F20FD` |
| 正式源码 ZIP：`D:\Weavien-2.0-P4-TestSource\release\Weavien-2.0-Final-Source.zip` | 13,531,440 B | `5FB1EBF3DB1B8E575A8233ED28366349766C596691BBFE11DBB982ECB41AA70E` |

Git HEAD 仍为 `41b7f26ba742bb6f73611f2d1b5a71ff6d9293ba`。仓库仅保留此前已存在的未跟踪审计/瘦身报告，本轮没有暂存或提交源码。

## 发布阻塞判断

- **中文内部链接：本轮没有复现发布阻塞。** 用户给定最小案例在原 Slim-RC GUI 上两次通过，相关路径、编码、标题定位和拒绝边界也有回归证据。
- **Slim-RC2：未生成**，原因是没有确认的产品代码修复。
- **其余发布资格：未在本任务中重新评估。** 不能仅凭本链接专项结论宣称整个 Slim-RC 已具备替换正式候选或公开发布资格。
