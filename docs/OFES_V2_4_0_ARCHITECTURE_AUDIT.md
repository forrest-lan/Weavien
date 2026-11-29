# Weavien 2.4.0 — 架构审计报告

## 1. 基线与版本纪律

- 输入源码包：`Weavien-2.3.3-Unified-Autonomous-Workbench-Source.zip`
- SHA-256：`212B782057C622BA1FB1DFE1AD83508889B426512E2C243EB4DFA2E0A36371A3`（本轮复算一致）
- ZIP 完整性：`zipfile.testzip() == None`，1362 个文件，根目录含 `app.py`，无嵌套项目目录。
- 解压树与 ZIP 逐文件比对：0 缺失、0 大小差异；仅有 5 个历史运行期文件
  （`config/ai.json`、`knowledge/*.sqlite3`、`settings.json`、`workspace-recovery.json`）。
- 原 ZIP 原样保留并设为只读；另有逐字节副本 `_baseline/Weavien-2.3.3-pristine.zip`。
- 2.3.2 原始包未在本机存在，未被读取、覆盖或修改；其 SHA-256 记录见回滚说明。

## 2. 真实调用链（审计结论）

```
app.py main()
  ├─ build_application()
  │    ├─ HostRuntime(USER_DATA) / RuntimeBridge
  │    ├─ WeavienKernel + PluginRuntime + ContentRegistry
  │    ├─ RagBridge + build_rag_knowledge_plugin(RagService)
  │    │     └─ LocalKnowledgeService(reference"knowledge.sqlite3" / note"notes-index.sqlite3")
  │    ├─ DocumentAPI / DocumentProtocolAPI / FormatParserRouter
  │    └─ build_weavien_ofes_runtime() → OFESCoordinator + LocalEndpointDirectory
  │         └─ build_real_workbench(rag_bridge, _RUNTIME.ai, _RUNTIME.files, runtime=...)
  ├─ RuntimeServer(HTTP) 或 DirectDocumentTransport(bridge)
  └─ run_pywebview()
       ├─ webview.create_window(...)   ← 唯一主窗口创建点
       ├─ TemplateEditorWindow         ← 仅用户显式操作时创建
       └─ DailyTemplateWindow          ← 仅用户显式操作时创建
```

UI 侧：`index.html` 中 `#open-ofes-observer` 只调用 `createOFESWorkspace().open()`，
后者仅切换 `#ofes-workspace` 的 `hidden` 与 `body.ofes-workspace-open`；
OFES 数据来自 `runtime.call('ofes_presentation' / 'ofes_action')`，全部经过 Python。

## 3. 审计发现

| # | 发现 | 判定 | 处理 |
|---|------|------|------|
| 1 | 2.3.3 已删除 `hosts/ofes_observer_window.py` 与子窗口 API；全仓库只有 `app.py` 一处 `webview.create_window` | 成立（已复验） | 增加启动级测试与真实 GUI 探针 |
| 2 | 静态 grep 测试无法证明启动期窗口数量 | 成立 | 新增 `tests/test_single_window_startup_v240.py`（真实 `app.main` 路径 + 录制型 pywebview）与 `tools/verify_single_window_gui.py` |
| 3 | Direct Bridge 产物与源码版本一致 | 成立（校验通过） | 新增 `tools/verify_bridge_assets.py`；本轮仅做版本标签同步，未改 JS 逻辑 |
| 4 | 切换 Workspace 后旧笔记索引仍可检索 | **真实缺陷** | 新增 `prune_sources_outside` / `prune_all_note_sources`，`notes.reindex` 在 scope 内删除越界与已移除来源 |
| 5 | RAG 错误分类把“索引中/索引失败/数据库错误”混为未初始化或检索失败 | **真实缺陷** | 新增 `knowledge_index_in_progress`、`knowledge_index_failed`、`knowledge_database_error` 分支，并在 `index_status` 暴露最近任务与笔记错误 |
| 6 | 租约无状态机、无 generation、无回调状态/重试/超时、无持久化 | **真实缺陷** | 重写 `resource_leases.py`，新增 `lease_store.py` |
| 7 | 关系生命周期有 drain 行为，但没有可验证的 Drain 证据、没有显式强制解除 | **真实缺陷** | 新增 `DRAINING` 状态、`drain_relation`、`force_release_relation`、在途调用令牌与 drain 证据 |
| 8 | 模板编辑器与每日模板管理器仍是按需辅助窗口 | 2.3.3 既有约定 | 保留，不纳入 OFES 单窗口范围 |

## 4. 修改文件范围

新增：

- `weavien/ofes/lease_store.py`
- `tests/ofes/test_lease_lifecycle_v240.py`
- `tests/test_rag_workspace_scope_v240.py`
- `tests/test_single_window_startup_v240.py`
- `tests/ofes_overlay_state.test.mjs`
- `tools/pytest_env_win.py`
- `tools/verify_bridge_assets.py`
- `tools/verify_single_window_gui.py`
- `tools/verify_v240_e2e.py`
- `docs/OFES_V2_4_0_*.md`

修改：

- `app.py`：OFES 运行时接入租约日志路径。
- `weavien/ofes/resource_leases.py`：租约状态机。
- `weavien/ofes/lease_store.py`：SQLite 日志与迁移。
- `weavien/ofes/coordinator.py`：DRAINING、drain、强制解除、在途令牌、租约恢复、证据快照。
- `weavien/ofes/weavien_adapters.py`：可选租约日志、启动恢复、失败降级。
- `weavien/ofes/__init__.py`：导出 `CallbackState`、`LeaseJournal`。
- `weavien/product_plugins/rag_knowledge.py`：workspace scope 清理。
- `services/knowledge/local_knowledge.py`：`prune_sources_outside`、`prune_all_note_sources`、`note_scope_paths`。
- `services/knowledge/rag_service.py`：诊断分类、最近任务、笔记错误。
- `hosts/application_paths.py`、`weavien/__init__.py`、`index.html`、`js/main.js`：版本 2.4.0。
- `public/bridge/main.html`、`public/bridge/main.js.gz`：版本标签同步（JS 逻辑未改）。
- `tools/package_source_release.py`：安全遍历与新增排除项。
- `tests/test_release_user_data.py`：版本身份断言更新为 2.4.0。

## 5. 复用而非重建

`DocumentAPI`、`AIService`、`RagService`/`RagBridge`、`FileSystemService`、
`PluginRuntime`、`CompositionEngine`、`OFESCoordinator`、Direct Bridge、
动态 UI renderer 全部沿用。未新增第二套插件系统、文件系统、文档索引、RAG 或 AI 服务。
