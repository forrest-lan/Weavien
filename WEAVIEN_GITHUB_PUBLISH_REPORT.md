# Weavien 2.0 GitHub Public Preview 发布报告

日期：2026-11-29
发布定位：**Public Preview**。Preview License 原样保留；本报告不宣称 Weavien 已正式开源，也不授予自由修改或再分发权利。

## 状态摘要

| 项目 | 状态 | 证据 / 说明 |
|---|---|---|
| 源码仓库创建与公开推送 | **PASS** | [forrest-lan/Weavien](https://github.com/forrest-lan/Weavien)，公开仓库，默认分支 `main`；无 force push。发布材料提交 `be934a13c50037d089784823459d547509beeb9d`；随后窄屏修正提交 `8ba208d973a4a0eb024ba1c6e73c9f9d645e96e1`。远程 `main` 与后者一致。 |
| 源码 README、目录和许可证线上核对 | **PASS** | GitHub 仓库根目录可访问，README 和 Preview License 已推送。公开仓库状态已核实。 |
| 新版官网部署 | **PASS** | [GitHub Pages 网站](https://forrest-lan.github.io/Weavien-Public-Homepage-flat/)，官网仓库 [Weavien-Public-Homepage-flat](https://github.com/forrest-lan/Weavien-Public-Homepage-flat)。部署提交 `9d1d4cc4cde86ebeb88de9a0aa2b170123bb4c5e`；Pages workflow [运行记录](https://github.com/forrest-lan/Weavien-Public-Homepage-flat/actions/runs/46253579765)为成功。 |
| 页面和文档线上 HTTP 检查 | **PASS** | 首页、下载页、文档导航页及文档阅读页均 HTTP 200。三份 Markdown 文档均可下载，线上字节数和 SHA-256 与本地文件一致。 |
| 手机布局 | **PASS** | 使用真实浏览器移动设备模拟，CSS 视口 390×844；`innerWidth=clientWidth=scrollWidth=390`，没有横向溢出。窄屏 CSS 修正确认已部署。 |
| 品牌资源 | **PASS** | 页面使用正式 `weavien-mark.svg`，favicon 使用正式 ICO。线上 SVG 比本地少一个 CR 字节，CRLF→LF 归一化后内容完全一致；图形没有修改。 |
| Preview License / 开源声明 | **PASS** | 原 Preview License 保留。源码和官网标为 Public Preview；未宣称正式开源或自由再分发。 |
| Windows Pre-release / Tag / ZIP 上传 | **PASS** | `v2.0.0-preview.1` 为 Pre-release，Tag 指向发布前确认提交 `798ff28be43090810e263fcf73180e78e230d97e`；ZIP 和 SHA-256 sidecar 均已上传。 |
| 云端 API 实测 | **BLOCKED** | 当前没有可用于实际云端 API 验收的凭据。 |
| 干净 Windows 机器验收 | **NOT TESTED** | 尚未在独立干净 Windows 机器完成测试。 |

## 仓库与提交

- 桌面源码仓库：<https://github.com/forrest-lan/Weavien>
- 源码分支：`main`；当前报告更新提交：见仓库最新 `main`
- 发布材料提交：`be934a13c50037d089784823459d547509beeb9d`
- 截至报告生成时的源码分支头：`8ba208d973a4a0eb024ba1c6e73c9f9d645e96e1`
- 官网托管仓库：<https://github.com/forrest-lan/Weavien-Public-Homepage-flat>
- 官网部署提交：`9d1d4cc4cde86ebeb88de9a0aa2b170123bb4c5e`
- Pages URL：<https://forrest-lan.github.io/Weavien-Public-Homepage-flat/>
- Pages 构建与部署：<https://github.com/forrest-lan/Weavien-Public-Homepage-flat/actions/runs/46253579765>（成功）
- Windows Pre-release：<https://github.com/forrest-lan/Weavien/releases/tag/v2.0.0-preview.1>
- 官网更新保留了原仓库的既有历史；没有强制推送或删除远程历史。

## 在线入口

- 首页：<https://forrest-lan.github.io/Weavien-Public-Homepage-flat/>
- Windows 下载说明：<https://forrest-lan.github.io/Weavien-Public-Homepage-flat/downloads.html>（指向当前 Pre-release）
- 文档导航：<https://forrest-lan.github.io/Weavien-Public-Homepage-flat/docs/>
- 完整用户手册：<https://forrest-lan.github.io/Weavien-Public-Homepage-flat/docs/read.html?file=USER_GUIDE.zh-CN.md>
- Markdown 语法参考：<https://forrest-lan.github.io/Weavien-Public-Homepage-flat/docs/read.html?file=MARKDOWN_SYNTAX_REFERENCE.zh-CN.md>
- 快速上手：<https://forrest-lan.github.io/Weavien-Public-Homepage-flat/docs/read.html?file=QUICK_START.zh-CN.md>
- 源码反馈入口：<https://github.com/forrest-lan/Weavien/issues>

三份线上 Markdown 文档逐字节核对结果：

| 文件 | 字节数 | SHA-256 | 状态 |
|---|---:|---|---|
| `USER_GUIDE.zh-CN.md` | 24,615 | `21A680CB879475794BA88C32F46CC70EAF7B1247A13DB870699268110C6596F7` | **PASS** |
| `MARKDOWN_SYNTAX_REFERENCE.zh-CN.md` | 10,120 | `BCF81D238F14B9F6804357D207A2C70FE98A62959DB058A70E592E4FCD1748E8` | **PASS** |
| `QUICK_START.zh-CN.md` | 1,292 | `47A377BB5C779C6D6135E3F12E00CD2DF8D1EB051A8026467C1AB0FCDB205AA8` | **PASS** |

## Windows 发行资产

- 首选候选：`C:\Weavien-Package-Slimming-Experiment-20261129\Weavien-2.0-Windows-x64-Slim-RC.zip`
- 大小：94,694,229 字节（90.31 MiB）
- SHA-256：`DCD55A42F7CE5B5DF3E472BE4B7F79A8F28E1370DA13AAA4E5CF4D59757E2B96`
- 状态：用户已验收的冻结候选；作为 `v2.0.0-preview.1` Pre-release 资产上传，原始本地 ZIP 未修改。
- 回退包：`release/Weavien-2.0-Windows-x64.zip`，246,973,897 字节（235.53 MiB），SHA-256 `8CC26AB33C4CF4E38E78442E3B3A09C2CF851ACA76F813E69A626B7CC0BCA4A0`；继续作为本地备份，不作为默认公开下载项。

OFES 不在本次 Windows 发行范围内，不表示其已完成或通过验收。云端 API 实测为 **BLOCKED**；干净 Windows 机器测试为 **NOT TESTED**。

## 变更与保护范围

- 源码仓库已公开推送 Public Preview 发布材料；网站仓库已部署新版验收页面和完整用户文档。
- 官网窄屏布局仅做了修正导航与 Hero 内容超出视口的问题；桌面布局、品牌视觉和正式 logo 图形保持不变。
- Preview License 未修改；创建了 Public Preview Pre-release 和对应 Tag，未创建稳定版 Release。
- Slim-RC、235.53 MiB 回退 ZIP、正式源码 ZIP、EXE 均未被本次远程发布流程修改。
- 本报告随发布状态更新提交到源码仓库；报告中的 `8ba208d...` 指其记载发布时的源码状态。若后续为提交本报告产生新的提交，以上网站和源码发布内容不因此改变。

## 尚待事项

1. Windows 包当前为 Pre-release；尚未转为稳定版。
2. 云端 API 功能需在具备凭据时进行实测。
3. 干净 Windows 机器验收尚未进行。
4. Preview License 仍限制公开使用范围；本次 Public Preview 不构成正式开源发布。
