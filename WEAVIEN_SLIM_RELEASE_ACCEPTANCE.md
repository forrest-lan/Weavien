# Weavien 2.0 Slim-RC 最终交付验收

日期：2026-11-29（Asia/Shanghai）
候选包：`C:\Weavien-Package-Slimming-Experiment-20261129\Weavien-2.0-Windows-x64-Slim-RC.zip`
范围：只验收既有 Slim-RC；未修改产品源码、未重打包、未执行 Git 或远程发布操作。

## 结论

Slim-RC ZIP 完整，解压后的 WinForms/WebView2 应用可启动；本机 GUI 关键流程（编辑保存重开、Workspace 恢复、Knowledge、导入、中文内部链接、AI 确认/撤销和本地模型推理）均有实际操作记录。中文内部链接专项复测通过，**没有复现产品缺陷**。

根据后续用户批准的发行范围，OFES 不属于本次 Windows 发行验收项目。**Slim-RC 已获批准作为本次范围内的首选 Windows 发行候选，可替换 235.53 MiB 冻结候选包。** 本报告此前对 OFES 模块是否打包的诊断记录仅作为范围外历史信息，不构成当前发行阻塞；本报告不据此宣称 OFES 已完成或通过验收。

## 自动化测试

隔离环境为官方 CPython **3.14.6 x64**、pytest **9.0.3**；构建修复副本全量结果来自 `full-source-fix-workcopy`，与 Slim-RC 构建输入相同。Node 使用同一工作副本源码。

| 项目 | 状态 | 实际结果 |
|---|---|---|
| Python 全量（OFES 修复工作副本） | **PASS** | 543 passed、5 skipped、59 subtests passed；退出码 0；4896.17 秒 |
| Node 全量 `node --test` | **PASS** | 121 tests、121 passed、0 failed、0 skipped；退出码 0 |
| OFES 重启握手两项（修复工作副本，范围外诊断） | **OUT OF SCOPE** | 历史诊断结果为 2 passed；不作为本次发行验收，也不代表 OFES 完成或通过验收 |
| 主源码目录 Python 全量中的 OFES 诊断结果 | **OUT OF SCOPE** | 历史全量运行 541 passed、5 skipped、59 subtests passed、2 failed；两项范围外 OFES 重启握手失败，失败为 `RuntimeError: process_element_exited` |
| 候选二进制中的 OFES 模块检查 | **OUT OF SCOPE** | 历史检查发现 `weavien.ofes.process` 不在嵌入 PYZ 中；本次发行范围不包含 OFES，不据此宣称其已完成或通过验收 |

两项定向测试名称：

- `tests/ofes/test_durable_autonomy_v212.py::test_process_element_fresh_handshake_is_bound_to_current_launch`
- `tests/ofes/test_v210_autonomous_runtime.py::test_process_timeout_duplicate_response_and_restart_handshake`

全量测试日志保存在实验目录：`acceptance-python-fixed-source.log`、`acceptance-node.log`、`acceptance-python.log`。前两个对应候选构建修复工作副本，最后一个对应未修复的主源码目录。

## 独立 GUI 验收

均从独立解压目录启动 Slim-RC，并使用实验 profile/夹具；未写入正式用户资料。

| 项目 | 状态 | 实际结果 |
|---|---|---|
| 启动、正常关闭、再次启动 | **PASS** | 当前独立解压的 EXE 启动 WinForms/WebView2 窗口；保存后正常关闭并可再次启动 |
| Markdown 编辑、保存、重新打开 | **PASS** | 用 GUI 打开实验 Markdown，输入唯一标记并经应用保存；磁盘内容核对包含该标记；关闭并重启后 Workspace 恢复该文档标签 |
| Workspace 恢复 | **PASS** | 独立 profile 正常关闭后重启，已打开文档标签恢复 |
| Knowledge 索引和查询 | **PASS** | GUI 对实验目录完成索引，查询唯一测试短语返回匹配内容 |
| GUI 文件导入 | **PASS** | 使用原生文件选择器导入 DOCX，生成并打开 Markdown 笔记 |
| 内部 Markdown 链接 Ctrl+单击 | **PASS** | 中文相对路径+中文标题锚点连续两次导航通过；中文路径无锚点、仅标题锚点、英文路径/锚点、编码空格路径也通过；非法越界路径拒绝；普通单击不导航。截图见实验目录 `gui-chinese-path-and-heading-1.png`、`gui-chinese-path-and-heading-2.png`、`gui-chinese-path-no-anchor.png`、`gui-anchor-only.png`、`gui-english-path-and-anchor.png`、`gui-space-url-encoded.png`、`gui-escape.png`、`gui-ordinary.png` |
| AI 分析与引用 | **PASS** | 对导入文档的 GUI 分析返回可在原文逐字核对的短引文 |
| AI 写入确认与撤销 | **PASS** | GUI 出现写入确认，确认后插入；Ctrl+Z 恢复原文 |
| 本地模型加载与推理 | **PASS** | 本机 `D:\models\gemma-4-E2B-it-Q3_K_M.gguf` 经 llama.cpp CPU 加载并完成短提示推理；模型不在发行包中 |
| 云端 API 模型 | **BLOCKED** | 当前未提供可用真实凭据；没有使用模拟请求冒充通过 |
| 干净 Windows 机器及其他硬件/模型矩阵 | **NOT TESTED** | 仅在当前 Windows 机器、一个本地 CPU GGUF 上实测 |

此前验收报告中的中文链接失败记录已由后续真实 GUI 专项复测更新；当前相同 Slim-RC GUI 对最小中文路径/锚点案例重复通过，未发现可复现缺陷。相关专项证据记录在 `WEAVIEN_INTERNAL_LINK_GUI_FIX.md`。

## 冻结产物与完整性

| 文件/检查 | 状态 | 结果 |
|---|---|---|
| Slim-RC ZIP | **PASS** | 94,694,229 B（90.31 MiB）；1,371 个条目；208,908,854 B 解压内容；ZIP `testzip()` 返回无错误 |
| Slim-RC SHA-256 | **PASS** | `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96` |
| EXE 与包资源 | **PASS** | 包含 `Weavien/Weavien.exe`、82 个 DLL；未发现 GGUF；`tools/verify_windows_bundle.py` 对独立解压目录验证无错误 |
| 独立解压运行 | **PASS** | 从 `slim-rc-independent-extract\Weavien\Weavien.exe` 实际启动、操作、退出并重启 |
| 独立解压 EXE SHA-256 | **PASS** | `907BD0CB10B8B9EC43062CCF795FC183926C9BD87380B0D8347C8049D5C4BC27` |
| 冻结 235.53 MiB Windows ZIP | **PASS（未修改）** | `D:\Weavien-2.0-P4-TestSource\release\Weavien-2.0-Windows-x64.zip`，246,973,897 B；SHA-256 `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0` |

## 发布判断及剩余人工验收

1. **是否有可复现产品缺陷：** 本次批准范围内的 GUI 功能没有发现可复现缺陷；中文内部链接已在真实 GUI 中通过。
2. **OFES：** 用户明确排除本次发行范围。历史源码测试及打包检查仅为范围外诊断，不宣称 OFES 已完成或通过验收，也不作为本次 Windows 候选的阻塞项。
3. **是否可替换冻结包：可以。** Slim-RC 已获用户批准，作为本次范围内的首选 Windows 候选；235.53 MiB ZIP 保留作回退备份。
4. **仍未完成的外部验证：** 云端 API 因无真实凭据标记 **BLOCKED**；干净 Windows 机器测试标记 **NOT TESTED**。本机本地模型 GUI 推理已通过，模型不随包提供。

Slim-RC、本地源码、原实验包、冻结 Windows ZIP、正式源码 ZIP、Git 基线、官网及品牌资源均未修改；未执行提交、Tag、Release、许可证或远程操作。
