# Weavien 2.4.0 — 回滚说明

## 1. 原始基线未被修改

| 包 | SHA-256 | 状态 |
|----|---------|------|
| Weavien 2.3.3 原始 ZIP | `212B782057C622BA1FB1DFE1AD83508889B426512E2C243EB4DFA2E0A36371A3` | 原文件保留，设为只读；另有逐字节副本 `_baseline/Weavien-2.3.3-pristine.zip` |
| Weavien 2.3.2 原始 ZIP | `EC41DDFCA7D2E3046849D6BFB66FAD13E1EC1B19C68E3330ABFC538527C4A703` | 本机不存在，未创建、未覆盖、未修改 |

## 2. 回到 2.3.3

在空目录解压原始 2.3.3 ZIP 即可完整回到基线：

```
Expand-Archive Weavien-2.3.3-Unified-Autonomous-Workbench-Source.zip -DestinationPath D:\Weavien-233-restore
cd D:\Weavien-233-restore
python app.py
```

不要覆盖当前 2.4.0 目录，也不要删除用户 Workspace、Markdown、知识索引或 AI 配置。

## 3. 只撤回本次升级

1. 删除新增文件：
   `weavien/ofes/lease_store.py`、`tests/ofes/test_lease_lifecycle_v240.py`、
   `tests/test_rag_workspace_scope_v240.py`、`tests/test_single_window_startup_v240.py`、
   `tests/ofes_overlay_state.test.mjs`、`tools/pytest_env_win.py`、
   `tools/verify_bridge_assets.py`、`tools/verify_single_window_gui.py`、
   `tools/verify_v240_e2e.py`、`docs/OFES_V2_4_0_*.md`。
2. 从 2.3.3 原始包恢复被修改文件：`app.py`、`weavien/ofes/resource_leases.py`、
   `weavien/ofes/coordinator.py`、`weavien/ofes/weavien_adapters.py`、
   `weavien/ofes/__init__.py`、`weavien/product_plugins/rag_knowledge.py`、
   `services/knowledge/local_knowledge.py`、`services/knowledge/rag_service.py`、
   `hosts/application_paths.py`、`weavien/__init__.py`、`index.html`、`js/main.js`、
   `public/bridge/main.html`、`public/bridge/main.js.gz`、
   `tools/package_source_release.py`、`tests/test_release_user_data.py`。
3. 运行 `python tools/verify_bridge_assets.py` 与全量测试确认回到 2.3.3 行为。

## 4. 用户数据

- 知识索引库（`USER_DATA/knowledge/*.sqlite3`）与 workspace 恢复文件格式未变，
  2.4.0 只删除越界 note 索引行，不迁移或删除原始文件。
- 新增的 `USER_DATA/ofes/leases.sqlite3` 与 2.3.3 不冲突；回滚后可直接删除。
- `config/ai.json`、`settings.json`、`workspace-recovery.json` 不属于发布包，
  也未在升级中被改写。
