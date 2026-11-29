# Weavien 2.0 — Final local handoff

日期：2026-11-29（Asia/Shanghai）
状态：本地发行材料整理完成；等待后续授权及远程发布决定。

## 首选 Windows 候选

- **候选：** Weavien 2.0 Slim-RC，90.31 MiB（94,694,229 bytes）。
- **路径：** `C:\Weavien-Package-Slimming-Experiment-20261129\Weavien-2.0-Windows-x64-Slim-RC.zip`
- **SHA-256：** `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96`
- **状态：** 用户已批准作为当前首选 Windows 发行候选。原 ZIP 与其 SHA-256 均保留，未覆盖或修改。
- **分发形式：** PyInstaller one-folder ZIP。必须保留完整 `Weavien` 运行目录，不能只发 `Weavien.exe`。

## 回退与源码归档

| 用途 | 路径 | 大小 | SHA-256 |
|---|---|---:|---|
| 回退 Windows 包 | `release/Weavien-2.0-Windows-x64.zip` | 246,973,897 B（235.53 MiB） | `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0` |
| 同内容旧文件名包 | `release/Weavien-v1.0.0-Windows-x64.zip` | 246,973,897 B | `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0` |
| 已验收扁平源码 ZIP | `release/Weavien-2.0-Final-Source.zip` | 13,531,440 B | `5FB1EBF3DB1B8E575A8233ED28366349766C596691BBFE11DBB982ECB41AA70E` |

回退包与源码 ZIP 均未修改。所有发行资产校验和列于 `RELEASE_SHA256.tsv`。

## 本次发行范围和验收

用户批准的 Windows 发行范围：

- Markdown 编辑器
- Workspace
- Knowledge
- 文档导入
- AI 协作与撤销
- 本地 GGUF 推理
- Markdown 内部链接

上述功能的真实 GUI 验收及自动化结果见 `WEAVIEN_SLIM_RELEASE_ACCEPTANCE.md`。Python 修复工作副本全量为 543 passed、5 skipped、59 subtests passed；Node 全量为 121 passed。ZIP、独立解压、资源检查和本机 GUI 启动/关闭通过。

状态与范围限制：

- **OFES：OUT OF SCOPE。** 不列为本次 Windows 发行功能，不宣称其已完成或通过验收。
- **云端 API 实测：BLOCKED。** 没有提供真实凭据。
- **干净 Windows 机器测试：NOT TESTED。**
- 本地 GGUF 在当前 Windows 机器使用本地模型实测；模型不包含在发行 ZIP 中。

## 本地材料变更

本轮更新了：

- `RELEASE_ASSETS.md`：标记 Slim-RC 为首选、235.53 MiB 包为回退。
- `RELEASE_NOTES.md`：同步版本、验收范围和限制。
- `RELEASE_SHA256.tsv`：记录候选 ZIP、提取 EXE、回退 ZIP 与源码归档校验和。
- `WEAVIEN_2.0_RELEASE_REPORT.md`：更新本地发行准备结论。
- `WEAVIEN_RELEASE_PREPARATION_REPORT.md`：追加最终候选说明，并标记覆盖旧候选/测试状态的内容。
- `WEAVIEN_SLIM_RELEASE_ACCEPTANCE.md`：同步人工批准的发行范围；保留 OFES 历史诊断但标明范围外。
- `WEAVIEN_2.0_FINAL_HANDOFF.md`：本交接清单。

未修改桌面应用源码、EXE、Slim-RC ZIP、回退 ZIP、源码 ZIP、官网设计、用户文档或 Preview License；未重新构建程序。

## 远程发布状态

**未执行** GitHub 公开发布、推送、Tag、Release、附件上传或 Pages 更新。Preview License 保持不变，未作出自由修改或再分发承诺。以上材料代表本地准备及用户批准的候选状态，不代表 GitHub 远程发布完成。
