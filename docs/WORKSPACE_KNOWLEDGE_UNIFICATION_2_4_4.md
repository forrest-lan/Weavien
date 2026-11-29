# Weavien 2.4.4 — Workspace / Knowledge Source Unification

## 产品决定

- Weavien 的日常桌面启动入口为 `py app.py`（Windows Python Launcher）。`app.py` 是唯一应用组合根与启动入口。
- Workspace 是文件工作上下文与文件操作边界。
- 当前 Workspace 自动成为 Knowledge Base 的默认来源。
- Knowledge Base 还可以登记用户明确添加的外部文件夹、外部文件。
- 所有来源统一进入现有 RagService / RagBridge 检索链路；不新建平行索引、AI 服务或文件系统。
- Workspace 配置文件只记录身份和策略，不保存文档正文；原始文件仍是内容权威。

## Workspace 配置

路径：`<workspace>/.weavien/workspace.json`

字段：
- `schema_version`
- `workspace_id`：UUID，目录重命名/移动后保持不变
- `name`
- `created_at`
- `last_opened`
- `knowledge_policy.include_as_source`
- `knowledge_policy.include_patterns`
- `knowledge_policy.exclude_patterns`
- `extensions`：供经授权的插件保存命名空间扩展元数据

配置首次创建发生在用户明确选择/设置 Workspace 时。已有损坏配置不会被静默覆盖，会返回 `workspace_config_invalid`。

## Knowledge Source Registry

位置：用户数据目录下 `knowledge/source-registry.json`。

统一来源类型：
- `workspace`
- `external_folder`
- `external_file`

每条来源记录：
- `source_id`
- `source_type`
- `workspace_id`（仅 Workspace 来源）
- `name`
- `source_uri`
- `enabled`
- `active`
- `index_status`
- `created_at`
- `updated_at`
- `last_indexed`

Workspace source ID 使用 `workspace:<workspace_id>`，因此移动或重命名目录后可保持身份，并在下次选中时更新位置。当前激活的 Workspace 标记为 active；切换不会删除其配置文件。

外部文件夹使用现有知识库后台索引任务；外部文件继续复用现有 managed import 机制。移除外部来源只移除索引条目和 registry 记录，不删除原始文件（managed import 文件的清理策略仍需后续单独设计，当前不自动删除）。

## 现有能力复用

- `HostRuntime`：Workspace 选择、当前目录、设置持久化。
- `NoteSpaceProvider`：Workspace 文件读取范围与排除策略。
- `RagService` / `RagBridge`：现有 note / reference 索引、统一检索和 citation。
- `LocalKnowledgeService`：SQLite / FTS / chunking。
- `FileSystemService`：现有文件操作。
- PluginRuntime：来源管理命令通过既有插件契约暴露。

新增命令：
- `knowledge.sources.list`
- `knowledge.sources.add_folder`
- `knowledge.sources.index_folder`
- `knowledge.sources.remove`

已有知识库侧栏改为展示统一来源注册表；Workspace 来源不可移除（可在 Workspace 配置中关闭其知识来源策略，后续 UI 将提供此控制），外部来源可移除索引与注册记录。

## 已执行验证

- Python 全量：489 passed, 1 skipped, 57 subtests passed。
- Node 全量：86 passed, 0 failed。
- Python compileall：通过。
- 本轮新增 Workspace identity / Source Registry 专项测试：8 项包含在 Python 全量中。
- GUI / Windows pywebview：未在此环境实测。
- 真实私有 Workspace 和真实 GGUF：未在此环境实测。

## 当前边界 / 下一阶段

1. 多个 Workspace 可在 registry 中保留身份，但当前笔记索引仍按活动 Workspace 同步；不声称多个 Workspace 的笔记已同时进入检索。
2. 外部来源支持现有已实现格式和解析器；外部目录索引仍遵循现有 `.md` / `.markdown` / `.txt` 规则，单文件导入沿用现有 DOCX/PDF 转换路径。
3. 外部来源移动后需要用户重新定位；当前 source ID 以路径计算，重新定位会创建新来源记录。
4. 后续应为 Knowledge 侧栏增加来源管理 UI：显示来源类型、状态、索引数量、刷新、重新定位、排除规则。
5. 后续可把多个 Workspace 的笔记来源纳入统一多来源索引，但需先设计不因 Workspace 切换而 prune 其他 Workspace 来源的增量生命周期。

## 启动与验收

在源码根目录运行：

```powershell
py app.py
```

验收：
1. 设置 Workspace 后检查 `<workspace>/.weavien/workspace.json`。
2. 关闭并重新启动，Workspace ID 保持不变。
3. 将 Workspace 目录改名，再重新选择，ID 不变。
4. 知识库侧栏显示当前 Workspace 来源。
5. 选择一个外部资料文件夹，确认注册为 external_folder 并可检索引用。
6. 移除外部来源后，原始外部文件仍然存在。
