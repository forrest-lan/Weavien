# Weavien 2.4.5 Knowledge Unit P1 交付说明

## 独立运行

日常桌面应用入口保持不变：

```text
py app.py
```

Knowledge Unit 专项独立入口：

```text
python -m tools.run_knowledge_unit "weavien是什么" --mode mixed --limit 8
```

十项真实验收入口：

```text
python tools/verify_knowledge_unit_standalone.py
```

CLI 默认从应用的 `settings.json` 读取已保存 Workspace，并使用应用数据目录下的真实
`knowledge/knowledge.sqlite3`、`knowledge/notes-index.sqlite3` 和
`knowledge/source-registry.json`。启动输出中的 `bootstrap` 会明确列出 Workspace、知识来源数、
笔记索引数、待处理数和数据库绝对路径。CLI 会等待笔记同步完成后再查询。

显式指定已有 Workspace：

```powershell
python -m tools.run_knowledge_unit "weavien是什么" --workspace "D:\Notes" --mode mixed --limit 8
```

`--workspace` 不写回应用设置，只通过现有 `NoteSpaceProvider` 临时收窄到该目录；目录不存在时
返回 `workspace_not_found`。未传参数且应用没有已保存 Workspace 时返回
`workspace_not_configured`，不会回退扫描应用安装目录，也不会创建空索引环境。

可选 mode：`notes`、`knowledge`、`mixed`。`--knowledge-db`、`--notes-db` 仅用于显式覆盖应用
数据库路径；`--index-timeout` 控制等待 Workspace 笔记索引的秒数（默认 60）。该 CLI 不使用
OFES Coordinator、CompositionEngine、AI Analysis 或 Knowledge Summary。

## 结构化输出

独立入口输出 JSON，稳定顶层字段为：

- `execution_status`
- `result_status`
- `health_status`
- `query`
- `results`
- `citations`
- `source_summary`
- `diagnostics`
- `bootstrap`

## 修改文件

- `weavien/ofes/knowledge_unit.py`：自治单元、生命周期、状态/权限/Citation 边界、独立 CLI main。
- `weavien/ofes/real_capabilities.py`：原 Knowledge OFES adapter 复用自治单元；no_match 不再污染 Knowledge health。
- `weavien/ofes/__init__.py`：公开 KnowledgeUnit API。
- `tools/run_knowledge_unit.py`：无 runpy 警告的专项入口。
- `tools/verify_knowledge_unit_standalone.py`：真实 SQLite/FTS 十项独立验收。
- `tools/package_source_release.py`：根相对排除并强制校验完整 Knowledge runtime。
- `tests/ofes/test_knowledge_unit_independent.py`：独立测试套件。
- `docs/OFES_KNOWLEDGE_UNIT_P1_*.md`：审计、依赖图、测试、回归、已知问题和交付说明。

## 源码制品边界

完整扁平源码 ZIP 保留目录内源码结构，不额外套一层发布目录。为保护本机数据并保持源码包可移植，以下非源码内容不进入 ZIP：

- `.git`、`.pytest_cache`、`__pycache__`、`*.pyc`
- `settings.json`、`workspace-recovery.json`
- `config/ai.json`（本机私有 AI 配置）
- `knowledge/` 下运行时知识库/索引数据
- `ofes/*.sqlite3` 运行时租约数据
- 历史 ZIP/SHA-256 制品

公开示例配置 `config/ai.example.json` 保留。

必须使用以下正式打包入口，不使用通配符 `knowledge` 排除：

```text
python tools/package_source_release.py OUTPUT.zip
```

