# Weavien 2.4.1 — 实机反馈缺陷修复报告

## 1. 反馈

1. OFES 组合执行总是报 `knowledge_no_match`（失败单元 `unit.knowledge` / `knowledge.search`）。
2. OFES 视图打开后无法切换到其他文档 Tab，必须先关闭。

两项均为真实产品缺陷，不是显示问题。

## 2. 问题一：复合主题被误判为“无匹配”

### 根因

`LocalKnowledgeService.search` 先用 FTS 取候选，再用 `_relevance` 过滤。旧过滤要求查询中
存在**连续的 3 字片段**出现在资料里；否则即使命中两个以上概念也直接丢弃：

```python
strong_hits = [p for p in _strong_fragments(q) if in_text(p)]
if strong and not strong_hits:
    return False, 0.0     # 知识库检索 -> 要求“知识库/识库检/库检索”整段出现
```

真实资料里“知识库”和“检索”常常分开出现（`知识库负责资料管理。检索返回 citation。`），
因此 `知识库检索`、`资源租约`、`项目风险` 这类自然主题**总会**被判为无匹配。
用本机真实索引复现：修复前这些查询全部 `knowledge_no_match`，而同一语料中确实存在这些概念。

另一个放大因素：FTS 的 unicode61 把整段中文作为一个 token，候选集很窄；一旦候选全部被
误过滤，代码不会回退到 LIKE 扫描，直接返回空。

### 修复（`services/knowledge/local_knowledge.py`）

1. 新增 `_concept_terms`：把主题拆成中文二元组与 ASCII 词，作为“概念覆盖”单位。
2. `_relevance` 改为：
   - 精确短语命中仍最高分；
   - 连续 3 字命中仍高分；
   - 无连续片段时，多概念查询要求至少 **2 个不同二元组**命中（单概念查询要求 1 个）；
   - 纯 ASCII 查询保持原有单词命中语义。
3. 新增 `_concept_scan_rows`：FTS 候选全部被过滤时，按概念覆盖度做一次 LIKE 扫描
   （`coverage` 降序），再做同一套相关性过滤。仍只读现有 SQLite/FTS 与 chunk，不新建索引。
4. `_rank_rows` 抽出为独立方法，两条路径共用同一相关性规则。

### 修复后的真实索引验证

同一份本机真实索引（1436 个来源、7837 个 note chunk）：

| 查询 | 修复前 | 修复后 |
|------|--------|--------|
| 梳理项目进展、主要风险及待决策事项 | no_match | ready (3) |
| 知识库检索 | no_match | ready |
| 资源租约 | no_match | ready |
| 项目风险 | no_match | ready |
| 火星殖民计划 / 股票市场行情 / 烘焙蛋糕配方 | no_match | no_match（无虚假命中） |
| zzzz / 1234567890 | no_match | no_match |

新增回归测试 `tests/test_retrieval_compounds_v241.py`（6 个）：概念分开书写仍命中、
单概念查询、无关查询仍无匹配、单字/空查询忽略、精确短语优先、RagBridge citation 非空。

## 3. 问题二：OFES 视图挡住文档 Tab 切换

### 根因

`.ofes-workspace-view` 是覆盖主区域的全区域 View Host（位于 header 与 Tab 栏之下）。
Tab 栏本身可点击，但点击后文档在 Overlay **背后**切换，界面没有任何可见变化，
用户只能先关闭 OFES。Daily 启动台此前只在 `activateDocumentTab` 中关闭，
OFES 没有参与这套导航语义。

### 修复

1. `js/ofes/ofes_workspace.js`：打开状态下，在 document 捕获阶段监听
   `.document-tab`、`.document-tab-close`、`#new-tab-button` 的点击，关闭 Overlay；
   `destroy()` 移除监听。Overlay 关闭只切换 hidden/body class，不触碰编辑器与 CM6。
2. `js/main.js`：新增 `dismissWorkbenchSurfaces()`（Daily + OFES 一起关闭），
   在 `openDocument`、`newDocument`、`activateDocumentTab`（含点击当前 Tab）统一调用；
   保证从侧栏/菜单打开文档时也不会出现“界面没反应”。

### 验证

`tests/ofes_overlay_state.test.mjs` 新增两个真实 DOM 行为测试：

- 点击文档 Tab：Overlay 关闭、body class 移除、编辑器节点身份与未保存文本不变；
- 非导航点击不会关闭；`destroy()` 移除 document 监听。

原有 `tests/daily_ai_overlay.test.cjs` 更新为断言新的统一 helper，并继续断言
Daily 仍会被关闭（不是删除 Daily 行为）。

## 4. Direct Bridge 重建

本次修改了 `js/main.js` 与 `js/ofes/ofes_workspace.js`，因此必须重建运行资源。
本环境 npm 安装的 esbuild JS API 仍因受限令牌无法 spawn，但独立 esbuild CLI 可运行。
新增 `tools/build_bridge_assets_cli.py`（与官方 `build_bridge_assets.cjs` 等价步骤）：

- 同一个入口、同一个 Mermaid 全局替换、同样的 IIFE/minify/define 参数；
- 内联 CSS、内联 bootstrap、`<name>.js.gz`（level 9）；
- 产物：`main.html` 142,837 bytes，`templates.html` 27,154 bytes。

`tools/verify_bridge_assets.py` 全部检查项通过（2.4.1、元素 ID、菜单、标记、gzip、无外部入口）。
若后续再次改动前端，必须重新执行：

```
python tools/build_bridge_assets_cli.py     # 或在有 npm 的环境用 node tools/build_bridge_assets.cjs
python tools/verify_bridge_assets.py
```

## 5. 2.4.1 测试结果

- Python：**473 passed, 5 skipped, 57 subtests passed**（84.84s，退出码 0）。
- Node：**81 passed, 0 failed**。
- RAG E2E：主查询与复合查询均 `ready`，citation `N1,N2` 全有效，无匹配查询仍正确返回
  `knowledge_no_match`；`realModelOutput=false`。
- 测试替身全链路：真实 RAG + 真实保存通过，明确标注 `mockProvider=true`。
- Direct Bridge：重建并通过一致性校验。
- Windows GUI：仍不可在本受限会话启动（pythonnet `OpenProcess` 被拒）；未声称通过。

## 6. 剩余未验证

- 真实 GUI 点击验收（提供 `tools/verify_single_window_gui.py`）。
- 真实 llama.cpp / GGUF 端到端（环境无模型）。
- 用户私有 Workspace 数据（测试使用合成 Markdown 与临时 SQLite）。
