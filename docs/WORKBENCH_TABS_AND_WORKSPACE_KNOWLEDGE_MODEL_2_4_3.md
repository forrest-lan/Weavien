# Weavien 2.4.3 — Workbench Tabs 与 Workspace / Knowledge 边界

## 目标

每日工作台、OFES 自治工作台与 Markdown 文档共享同一条主区域 Tab 栏。两个工作台是可独立打开、切换、关闭的页面，不再以 fixed overlay 覆盖主界面，也不占用或重建 CodeMirror 6。

## 1. 主区域 Tab 模型

- 普通 Markdown 文档：仍由现有 DocumentProtocol / CM6 管理。
- 每日工作台：`daily` 特殊 Tab，保留其原有状态、AI briefing、待办和模板逻辑。
- OFES 自治工作台：`ofes` 特殊 Tab，保留 Python presentation、关系协商、授权和 Composition 执行逻辑。
- `openWorkbenchTabs` 只保存本次会话中已打开的工作台 Tab；`activeWorkbenchTab` 表示当前可见的工作台。
- 切换文档会暂时离开工作台，但不会自动关闭工作台 Tab；点击工作台 Tab 可以返回。
- 点击工作台 Tab 自身的关闭按钮才会移除该 Tab。
- 关闭当前工作台时，如果另一个工作台 Tab 仍打开，则切换到另一个；否则恢复当前文档编辑区。
- 编辑器节点始终保持挂载，切换工作台只改变可见性，不重建 CM6。
- 两个工作台作为 `#sidebar` 之后的 `#app-main` flex 子项，使用内容列布局，不使用 `position:fixed`，因此不会覆盖左侧工作空间/知识库侧栏，也不会盖住 AI Dock。
- OFES 头部的关闭按钮只退出当前视图；Tab 栏的 × 才真正关闭该 Tab。

## 2. Workspace 与 Knowledge 的领域边界（下一阶段实施依据）

这两个概念不能混为一个目录，也不应由一套树形 UI 同时承担两种职责。

### Workspace：工作文件空间

Workspace 是用户正在工作的文件系统上下文：
- 一个当前工作根目录（可切换）。
- 文件树、创建/重命名/移动/删除、打开文档等操作。
- 文件的真实内容和路径归 Workspace / 文件系统管理。
- 原始 Markdown / 文档文件是内容权威。
- Workspace 改名、切换或离开，不应删除磁盘文件。

### Knowledge Base：可检索知识集合

Knowledge Base 是由一个或多个明确授权的来源构成的检索范围：
- 可把当前 Workspace 根目录或其选定子目录添加为知识来源。
- 可添加 Workspace 之外的外部资料目录或单独文件，但必须由用户明确选择。
- 每个知识来源有稳定 source ID、来源路径、类型、包含/排除规则、索引状态、文件数、chunk 数、更新时间和错误信息。
- RAG 的 SQLite / FTS / chunks / embeddings（如有）是源文件的派生索引，不是文件内容的所有者。
- 删除索引或移除知识来源，不等于删除原始文件。
- Knowledge Base 可以包含多个 Workspace/外部来源；一个 Workspace 也可以不进入知识库，或只索引部分目录。
- 当前 Workspace 可作为“建议添加”的默认来源，但不能在没有用户授权时自动扫描全部目录。

### 推荐的默认关系

`Workspace (file authority) → explicitly selected source(s) → Knowledge Base (derived index) → RAG retrieval → citations → AIService`

具体行为：
1. 用户切换 Workspace 时，文件树切换到新根目录。
2. 知识库不应悄悄把旧知识来源改成新 Workspace，也不应清空旧索引。
3. 如果知识库绑定了“跟随当前 Workspace”的动态来源策略，则显示明确的跟随状态，并在切换前后提示来源范围变化。
4. 默认建议策略为“当前 Workspace 可加入知识库”，而不是默认全量索引。
5. 知识库面板负责来源管理、索引/重建/移除、健康状态和检索测试；Workspace 面板负责文件管理。
6. 两个面板可并列作为侧栏 Tab，但不能因打开每日/OFES 工作台而被覆盖。

### 推荐信息架构

- 侧栏「工作空间」：当前目录、文件树、文件操作。
- 侧栏「知识库」：知识来源列表、添加来源、索引状态、移除来源、检索测试。
- 主区域「每日工作台」Tab：日常启动、今日重点、待办和近期工作。
- 主区域「OFES 自治工作台」Tab：自治单元、关系、能力组合、执行状态和授权。
- 主区域 Markdown Tab：唯一文档编辑区域。

## 3. 本次实现边界

本次只完成两个工作台进入主区域 Tab 系统及其关闭/切换行为，并明确 Workspace / Knowledge 的领域模型。尚未重构知识库数据模型、索引存储或侧栏知识库交互，避免把 UI 整理和数据迁移混在一次改动里。

## 4. 本轮验证边界

- Node 全量测试：86 passed（本轮执行）。
- Python 编译检查：通过。
- Windows pywebview GUI：未在本环境实测。
- Direct Bridge 生成资源：未能重新构建。当前环境缺少 esbuild，npm 安装尝试超时；`public/bridge/main.html` 与 `main.js.gz` 仍是 2.4.2 旧生成资源。请用 HTTP 源码启动 `run_weavien.bat` 验收本轮 UI，或在具备 esbuild 的构建环境中运行 `node tools/build_bridge_assets.cjs` 后，再运行 `python tools/verify_bridge_assets.py`。在 Direct Bridge 重建前，不得将本包用于 Direct Bridge / 冻结版发布。
