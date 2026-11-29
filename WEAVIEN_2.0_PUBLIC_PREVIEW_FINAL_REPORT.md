# Weavien 2.0 Public Preview 最终发布报告

日期：2026-11-29（Asia/Shanghai）  
发布类型：**Public Preview GitHub Pre-release**，不是稳定版或正式开源发行。Preview License 未修改。

## 发布入口与版本标识

| 项目 | 最终值 |
|---|---|
| 源码仓库 | <https://github.com/forrest-lan/Weavien> |
| README / 发布材料 main 提交 | `276bd6c12a552d9dd8b5fb549f70670d07f80ec8` |
| Pre-release Tag | `v2.0.0-preview.1` |
| Tag 指向提交 | `798ff28be43090810e263fcf73180e78e230d97e`（创建 Release 时确认的 main） |
| Release 页面 | <https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1> |
| Windows ZIP | <https://github.com/forrest-lan/Weavien/releases/download/v2.0.0-preview.1/Weavien-2.0-Windows-x64-Slim-RC.zip> |
| SHA-256 文件 | <https://github.com/forrest-lan/Weavien/releases/download/v2.0.0-preview.1/Weavien-2.0-Windows-x64-Slim-RC.zip.sha256> |
| Windows ZIP 大小 | 94,694,229 字节（90.31 MiB） |
| Windows ZIP SHA-256 | `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96` |
| 官网 | <https://forrest-lan.github.io/Weavien-Public-Homepage-flat/> |
| 官网仓库 | <https://github.com/forrest-lan/Weavien-Public-Homepage-flat> |
| 官网部署提交 | `cac66ae747784a52960e1bdecb262e561b641c05` |
| 官网部署工作流 | <https://github.com/forrest-lan/Weavien-Public-Homepage-flat/actions>（对应提交完成且成功） |

Release 页面是 **Pre-release**。Tag 指向发布前确认的 main 提交，没有覆盖既有 Tag；main 后续 README 和报告更新不会移动该 Tag。235.53 MiB 原版 ZIP 继续保留为本地回退备份，没有上传。

## Windows 发行资产核验

| 检查 | 状态 | 结果 |
|---|---|---|
| 本地冻结候选身份 | **PASS** | 按既有验收报告中的实际文件名、大小和 SHA-256 核对；没有使用其他实验包 |
| 本地 ZIP 大小和 SHA-256 | **PASS** | 94,694,229 字节；哈希与已验收清单相符 |
| Release 附件 | **PASS** | ZIP 与 `.sha256` 两个附件均显示 `uploaded`，未上传回退包或其他实验包 |
| GitHub 资产摘要 | **PASS** | Release API 给出的 ZIP SHA-256 与本地记录一致 |
| 实际下载回读 | **PASS** | 从公开下载 URL 下载完整 94,694,229 字节后计算 SHA-256，结果为 `DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96` |
| SHA sidecar | **PASS** | 在线校验文件内容与 ZIP 文件名及 SHA-256 相符 |
| Tag 目标 | **PASS** | `refs/tags/v2.0.0-preview.1` 指向 commit `798ff28be43090810e263fcf73180e78e230d97e` |

安装说明要求下载完整 ZIP、解压全部文件，并从解压目录运行 `Weavien/Weavien.exe`；不得单独提取 EXE。兼容的本地 GGUF 权重不随包提供。

## 官网与文档

- 首页、下载页、文档导航页均返回 HTTP 200。
- 首页 Windows CTA 已直连本次确认的 Slim-RC ZIP；下载页提供 ZIP 和 Release 说明/校验入口，没有旧包或占位下载地址。
- 三份用户文档导航和阅读入口保留；之前完成的线上逐字节文档检查结果见 [发布检查报告](WEAVIEN_GITHUB_PUBLISH_REPORT.md)。
- 390×844 移动设备视口实测：`innerWidth=390`、`clientWidth=390`、`scrollWidth=390`，无横向溢出。
- 官网只更新下载链接、版本/状态文案和 Release 入口；没有改动页面布局、主题、字体、响应式断点、品牌资源或正式用户文档。
- 官网 Pages 最新提交：`cac66ae747784a52960e1bdecb262e561b641c05`；部署工作流成功。

## 仓库发现信息

GitHub 仓库 About 元数据已设置并通过 API 回读：

- **Description：** `Weavien — A local-first Markdown editor and AI-powered personal knowledge workspace for Windows.`
- **Website：** <https://forrest-lan.github.io/Weavien-Public-Homepage-flat/>
- **Topics：** `markdown-editor`, `markdown`, `knowledge-base`, `local-first`, `ai-assistant`, `desktop-app`, `windows`, `python`, `productivity`, `note-taking`, `rag`, `llm`。

GitHub 仓库搜索 API 当次查询能按仓库名、`markdown-editor` 和 `local-first` 找到 `forrest-lan/Weavien`。这是当次收录状态，不代表搜索排名或流量保证。

## README 与发布材料

中英文 README 已同步首屏定位、主要功能、官网/下载/文档入口、Windows 完整 ZIP 安装步骤和 Preview License 说明。README 明确写出 Public Preview、云 API **BLOCKED**、干净 Windows **NOT TESTED**、OFES 不属于本次发行范围；没有宣称正式开源或自由再分发。

发布记录同步于：`RELEASE_ASSETS.md`、`RELEASE_NOTES.md`、`RELEASE_SHA256.tsv`、`WEAVIEN_2.0_FINAL_HANDOFF.md`、`WEAVIEN_GITHUB_PUBLISH_REPORT.md` 和 `docs/GITHUB_PREPARATION.md`。

## 最终验收状态

| 项目 | 状态 | 记录 |
|---|---|---|
| 源码仓库公开可访问，main 正常推送 | **PASS** | 当前 README/发布材料提交为 `276bd6c12a552d9dd8b5fb549f70670d07f80ec8`；无 force push。 |
| Pre-release 页面公开可访问 | **PASS** | Tag `v2.0.0-preview.1`，标记为 Pre-release。 |
| Windows ZIP 和 SHA sidecar 公开下载 | **PASS** | 两个附件均已上传；ZIP 完整回读并校验哈希一致。 |
| 官网下载入口 | **PASS** | 首页直链和下载详情页均指向本次 Release 资产。 |
| 官网导航及文档 | **PASS** | 首页、下载页、文档导航和正式文档入口可访问。 |
| 390px 手机布局 | **PASS** | 页面无横向溢出。 |
| GitHub Description / Website / Topics | **PASS** | GitHub API 回读值符合发布设定。 |
| README 下载和文档入口 | **PASS** | 中英文 README 均包含 Release、安装和文档入口。 |
| Preview License 与宣传声明 | **PASS** | License 未修改；保持 Public Preview 定位，不称正式开源。 |
| 云端 API 实测 | **BLOCKED** | 缺少真实 API 凭据。 |
| 干净 Windows 机器运行 | **NOT TESTED** | 尚未在独立干净 Windows 机器测试。 |
| 搜索排名与流量 | **NOT TESTED** | 只核实 API 查询当次能找到项目；不保证排名或流量。 |

## 已知限制与保护

- Preview License 仍有效；本次不是正式开源发行，不承诺自由修改、再分发或商业使用权。
- 云端 API 实测为 **BLOCKED**；干净 Windows 机器测试为 **NOT TESTED**。
- OFES 不属于此次 Windows 发行范围，不宣称已完成或通过验收。
- 未创建稳定版 Release；`v2.0.0-preview.1` 是 Pre-release。
- 未修改产品源码、EXE、正式品牌、Preview License 或冻结 Slim-RC/回退 ZIP；未重新构建或压缩发行包。
- 本报告随其后的正常 `main` 提交推送；上表记录的 `276bd6c...` 是本报告之前已推送的 README/发布材料提交。预发布 Tag 固定保持在 `798ff28be43090810e263fcf73180e78e230d97e`。
