# Weavien 2.4.2 — OFES Knowledge Scope Preflight 修复报告

## 用户反馈

用户在 OFES 主窗口中看到“组合执行失败：knowledge_scope_unavailable”，但页面标题仍显示“当前组合已就绪，可以执行”。错误来自真实 `RagBridge`：知识插件已运行，但当前没有配置可读取 Workspace，且没有已导入知识来源。

## 根因

1. `NoteSpaceProvider` 只读取明确配置的 `files.workspaceDirectory` / `files.currentDirectory`，没有隐式扫描应用目录。这一安全边界正确。
2. `RagBridge.retrieve_diagnostic()` 因 scope 为空返回 `knowledge_scope_unavailable`，这是合理的拒绝行为。
3. OFES `AutonomousWorkbenchService.present()` 原先只根据关系图和元素 availability 计算 `can_execute`，没有检查共享 RAG 的实际 scope，因此 UI 错误地显示可执行。
4. Overlay 没有直接选择 Workspace 的操作入口，用户只能在执行失败后看到错误。

## 修复

- 将共享 `RagBridge.diagnostics()` 纳入 Python Workbench 的执行前置检查。
- `can_execute` 同时要求关系图可执行且知识范围可用（已配置 Workspace 或已有导入知识来源）。
- 执行入口再次在 Python 端检查 scope，不能只依赖前端按钮状态。
- Presentation 新增 `knowledge_scope` 状态，含 available/code/path/sourceCount/pending/message。
- Overlay 显示明确的知识范围状态；缺少范围时显示说明和“选择工作空间”按钮，不再显示“当前组合已就绪”。
- `RuntimeBridge.ofes_action('select_workspace')` 复用原有 `choose_working_directory()`、`_activate_workspace()`、`RagBridge.refresh_workspace()` 和笔记索引机制。用户取消选择不产生副作用。
- 不回退到应用根目录，不扩大目录读取权限，不建立第二套 RAG 或文件系统服务。
- Direct Bridge 运行资源同步了 UI 改动，并增加版本/Scope preflight marker 检查。

## 本轮测试

- Python 全量：`483 passed, 1 skipped, 57 subtests passed`。
- Node 全量：`82 passed, 0 failed, 0 skipped`。
- RAG 真实 SQLite/FTS E2E：通过，2 citations；复合查询 ready；无匹配返回 `knowledge_no_match`。
- 完整测试替身链路：通过；2 citations；Preview 不写文件；保存成功；明确 `mockProvider=true`。
- Direct Bridge 资产检查：13 项全部通过。
- Python compileall：通过。
- 编译后的 Direct Bridge JS `node --check`：通过。

## 限制

- 本环境无 Windows pywebview，未完成 GUI 手工验收。
- 未访问用户私有 Workspace，需用户选择真实工作空间后验收。
- 本环境没有可用真实 AI Provider/GGUF；本轮不声称真实模型 E2E 通过。
- 本轮容器没有安装 esbuild 且网络不可用，因此无法执行官方 `build_bridge_assets.cjs`。Direct Bridge gzip bundle 根据源码做了精确的局部同步修改，并通过 gzip、JS 语法和 `verify_bridge_assets.py` 检查；建议后续在有 esbuild 的 Windows 开发环境重新运行官方构建脚本复核。

## 用户验收步骤

1. 启动 Weavien，打开 OFES。
2. 未选择 Workspace 时，应看到“需要先选择可读取的 Workspace”和“选择工作空间”按钮；不得显示“当前组合已就绪”。
3. 点击按钮，选择实际 Workspace。
4. 等待现有 RAG 笔记索引队列完成，再运行组合。
5. 确认来源列表出现真实文件路径/标题与 citation。
6. 取消文件夹选择时应留在原状态，不应扫描应用根目录。
