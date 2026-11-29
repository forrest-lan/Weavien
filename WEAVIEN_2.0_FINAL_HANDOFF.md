# Weavien 2.0 — Final local handoff

日期：2026-11-29（Asia/Shanghai）
状态：源码仓库、新版官网和 Windows Slim-RC 均已按 Public Preview 定位发布。Preview License 保持不变，不宣称正式开源或稳定版。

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

### 已完成

- 源码仓库：[forrest-lan/Weavien](https://github.com/forrest-lan/Weavien)，Public，发布材料和手机窄屏修正已推送；无 force push。`v2.0.0-preview.1` 指向发布前确认提交 `798ff28be43090810e263fcf73180e78e230d97e`；后续 README 和报告更新进入 `main`。
- 官网仓库：[forrest-lan/Weavien-Public-Homepage-flat](https://github.com/forrest-lan/Weavien-Public-Homepage-flat)，最新 Pages 内容提交 `cac66ae747784a52960e1bdecb262e561b641c05`，保留远程旧历史；仅将下载入口和状态文案连接至本次 Pre-release。
- GitHub Pages：[https://forrest-lan.github.io/Weavien-Public-Homepage-flat/](https://forrest-lan.github.io/Weavien-Public-Homepage-flat/)。最新 Pages workflow 成功；首页、下载页、文档页及三份用户文档在线返回正常。
- GitHub Pre-release：[v2.0.0-preview.1](https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1)，预发布 Tag 指向 `798ff28be43090810e263fcf73180e78e230d97e`。Slim-RC ZIP 和 SHA-256 文件已上传，实际下载回读哈希匹配。
- Preview License 原样保留。公开仓库和预发布仅表示 Public Preview 可见，不授予自由修改或再分发权利。

### 尚未完成或不在本次范围

- 已创建 GitHub Pre-release：<https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1>。90.31 MiB Slim-RC 和 `.sha256` 校验文件已上传；下载 ZIP 的线上回读 SHA-256 与本地一致。该版本是 Public Preview 预发布版，不是稳定版。
- 235.53 MiB 包仍为本地回退备份，没有上传。
- 云端 API 实测：BLOCKED；干净 Windows 机器测试：NOT TESTED。
- 本次公开定位为 **Public Preview**，不是正式开源发布。

完整在线检查和状态见 [WEAVIEN_GITHUB_PUBLISH_REPORT.md](WEAVIEN_GITHUB_PUBLISH_REPORT.md)。
