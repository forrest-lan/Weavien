# Knowledge Unit P1 干净解压测试报告

日期：2026-11-12

## 环境与隔离

- 候选源码 ZIP 解压到全新临时目录：`weavien-ku-clean-7c76080ceb254dc5818897d20952f6a2`。
- 所有命令的工作目录均为该解压目录。
- 未设置项目 PYTHONPATH。
- 未读取开发工作区的 `knowledge/` 数据库。
- Python：CPython 3.14.6。
- SQLite：3.53.2。
- Node.js：v26.7.0。

临时目录名称仅用于本次测试证据，不是运行时依赖。

## ZIP 内容验证

- 根目录直接包含 `app.py`。
- 包含 `services/knowledge/__init__.py`。
- 包含真实 `rag_service.py`、`local_knowledge.py`、`retrieval_quality.py`、`source_registry.py`。
- 包含独立入口与验收脚本。
- 根 `knowledge/` 数据泄漏：0。
- SQLite 泄漏：0。
- GGUF 模型泄漏：0。
- `__pycache__`/pyc 泄漏：0。

## 干净目录实际执行

| 类别 | 命令 | 结果 |
|---|---|---|
| 十项独立验收 | `python tools/verify_knowledge_unit_standalone.py` | 10 passed，0 failed |
| 相关 RAG 回归 | 指定 Knowledge/RAG 测试文件 | 43 passed |
| Python 全量 | `python -m pytest -q` | 506 passed，4 skipped，57 subtests passed，102.59s |
| JavaScript 全量 | `node --test tests/*.test.cjs tests/*.test.mjs` | 86 passed，0 failed，1716.168ms |
| app 导入 | `python -c "import app; ..."` | app_import=ok，main callable，build_label=2.4.5 |
| app 实际启动 | `python app.py --browser --no-open --no-debug` | HTTP server 就绪：`http://127.0.0.1:50768/`，随后由验收进程主动停止 |
| 独立 CLI | 使用解压目录中新建的真实 SQLite fixture | `completed / matched / healthy`，1 条真实 K1 Citation |

当前环境没有 Windows `py` launcher，因此实际启动命令使用同一 CPython 的 `python app.py`。源码入口和文档仍保持日常命令 `py app.py`。

## CLI 真实 Citation

CLI fixture 在解压目录内新建 `weavien.md`，通过真实 `RagService.import_reference_text()` 写入临时 SQLite。查询 `weavien是什么` 返回：

- citationId：K1
- sourceKind：knowledge
- 非空 sourceId
- 指向 fixture 原文件的绝对 path
- 可在原文件定位的 snippet
- diagnostics.code：ready

该结果不是 Mock，也不依赖开发工作区数据库。

## GUI 人工测试

未执行 GUI 人工交互测试。本轮完成的是 app 导入、HTTP server 实际启动和自动回归；不得将其表述为 GUI 人工验收。

