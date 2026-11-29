# Weavien 2.4.0 — 测试报告

测试日期：2026-11-12（Asia/Shanghai）
测试主机：Windows，受限桌面会话（非交互式令牌）
Python：3.14.7（`C:\Python314\python.exe`）
pytest：9.1.1；pytest-subtests：0.15.0（安装到工作区 `.deps`，不进入发布包）
Node：v24.19.0
额外可选依赖：reportlab 5.1.0、Send2Trash 2.2.0（与 requirements.txt 一致，安装到 `.deps`）

## 0. 关于测试环境的一个必要说明

本机的 CPython 3.14 在 Windows 上把 `os.mkdir(mode=0o700)` 解释为“仅 OWNER RIGHTS/
SYSTEM/Administrators”的显式 DACL。受限令牌下进程不是有效 owner，pytest 的
`tmp_path` 因此会在 setup 阶段全部失败（表现为 150 个环境错误，而非代码失败）。

为得到真实基线，新增 `tools/pytest_env_win.py`：仅在 Windows 上把非默认
`os.mkdir` mode 还原为 0o777（继承父目录 ACL）。它**不修改产品代码、不跳过测试、
不修改任何断言**。所有下述 Python 结果均带 `-p pytest_env_win`。

## 1. 基线（2.3.3 原始源码）真实结果

命令：

```
python -m pytest tests -q -p no:cacheprovider -p pytest_env_win --basetemp=_tmp_runspytest
```

- 未安装可选依赖时：`433 passed, 4 failed, 5 skipped, 57 subtests passed`。
  4 个失败均为缺少可选依赖（reportlab 3 个、Send2Trash 1 个）。
- 按 requirements.txt 安装 reportlab / Send2Trash 后：
  **`437 passed, 5 skipped, 57 subtests passed`，退出码 0**。
- Node 基线（`node --test --test-isolation=none "tests/*.test.cjs" "tests/*.test.mjs"`）：
  **75 passed, 0 failed**。

基线日志保留在 `_baseline/logs/`（不进入发布包）。

## 2. 2.4.0 最终全量结果

### 2.1 Python 全量

命令：

```
python -m pytest tests -q -p no:cacheprovider -p pytest_env_win --basetemp=_tmp_runs\pytest_final
```

结果：**`467 passed, 5 skipped, 57 subtests passed in 84.33s`，退出码 0**（Tee 管道下
PowerShell 报告退出码 0；测试进程末尾有一条来自测试内 HTTP server 线程的
`Bad request syntax` stderr，不影响任何用例结果）。

新增 30 个测试：`test_lease_lifecycle_v240.py` 19 个、`test_rag_workspace_scope_v240.py` 7 个、
`test_single_window_startup_v240.py` 4 个。

### 2.2 跳过项（全部为环境/可选能力，未隐瞒）

| 文件 | 原因 |
|------|------|
| test_local_runtime_process.py:19 | 使用 POSIX 可执行 fixture |
| test_local_runtime_process.py:32 | 使用 POSIX 可执行 fixture |
| test_note_capsule.py:33 | 当前账户无 symlink 权限（WinError 1314） |
| test_word_import.py:13 | markitdown 未安装 |
| test_workspace_tree.py:64 | Windows symlink 权限不可用 |

### 2.3 Node 全量

命令：`node --test --test-isolation=none "tests/*.test.cjs" "tests/*.test.mjs"`

结果：**`79 passed, 0 failed, 0 skipped`，退出码 0**（基线 75 + 新增 4 个 Overlay 测试）。

### 2.4 聚焦集成

命令：

```
python -m pytest tests/ofes/test_v233_unified_workbench.py tests/ofes/test_v18_real_capabilities.py ^
  tests/test_rag_workspace_scope_v240.py tests/test_single_window_startup_v240.py ^
  tests/test_direct_bridge.py tests/ofes/test_lease_lifecycle_v240.py ^
  tests/ofes/test_resource_leases.py tests/ofes/test_recovery.py -q ...
```

结果：**66 passed**，退出码 0。

OFES 子系统（`tests/ofes`）：**153 passed**，退出码 0。

### 2.5 静态检查

- `python -m compileall -q app.py weavien services hosts runtime tests`：退出码 0。
- `node --check js/main.js`：退出码 0。
- `python tools/verify_bridge_assets.py`：全部检查项 true，退出码 0。

## 3. 真实端到端（非 mock 部分）

### 3.1 RAG 真实闭环

`python tools/verify_v240_e2e.py --mode rag` 退出码 0：

```json
{
  "ok": true,
  "mode": "rag",
  "workspace": ".../_tmp_runs/e2e-527bab08ef",
  "retrievalCode": "ready",
  "citationValidation": {"sources": 2, "citationIds": ["N1", "N2"],
    "allHaveId": true, "allHaveSnippet": true, "allHavePathOrTitle": true,
    "stableUniqueIds": true},
  "noMatchCode": "knowledge_no_match",
  "realModelOutput": false,
  "modelInvoked": false
}
```

使用真实 `RagService`、真实 SQLite/FTS、真实 Markdown 文件、真实 `RagBridge`；
未使用 mock、fixture 文档或硬编码片段。

### 3.2 测试替身全链路（明确标注，不计为真实模型）

`python tools/verify_v240_e2e.py --mode full-test-double` 退出码 0：2 个真实检索来源、
facts 全部绑定有效 citation、preview 不写文件、经 `FileSystemService` 真实保存、
`realModelOutput=false, mockProvider=true`。

### 3.3 真实模型模式（未执行）

`python tools/verify_v240_e2e.py --mode full` 返回退出码 2：

```json
{"ok": false, "mode": "full", "reason": "ai_provider_unavailable",
 "provider": "llama.cpp", "realModelOutput": false}
```

**未执行真实模型 E2E。** 未伪造 `sources>0` 或 `realModelOutput=true`。

## 4. Windows GUI 验收

`python tools/verify_single_window_gui.py --transport http` 返回**退出码 3**：

```json
{"transport": "http", "windows": [], "verified": false,
 "environment": "gui_backend_unavailable",
 "processOutputTail": "... RuntimeError: Failed to initialize Python.Runtime.dll ..."}
```

原因：受限令牌下 pythonnet `OpenProcess` 被拒绝，pywebview 无法初始化。
**GUI 未实测**；脚本与精确步骤已交付，用户在正常桌面运行即可得到
窗口数量、Overlay 生命周期与 CM6 状态证据。静态 grep 不作为 GUI 证据。

## 5. 未执行 / 未验证清单

- Windows GUI 人工验收：未执行（环境不可用）。
- 真实 llama.cpp / GGUF：未执行（环境无模型与运行时）。
- 真实用户私有 Workspace/知识库：未执行（不使用私有数据）。
- Windows EXE 构建与干净机器启动：未执行（本次为源码交付）。
- Direct Bridge 官方重建（esbuild/npm）：未执行（受限令牌 EPERM）；仅做版本标签同步 +
  `verify_bridge_assets.py` 等价性校验，前端逻辑未改。
- 跨主机分布式一致性：未实现，不声称通过。
