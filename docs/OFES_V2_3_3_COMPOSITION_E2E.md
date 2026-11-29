# Weavien 2.3.3 Composition 与端到端报告

## 组合执行

现有 `CompositionEngine` 执行：

`unit.knowledge` → `unit.analysis` → `unit.summary`

每一步完成后由 Python 保存部分 execution 并发送 progress callback；失败状态包含
失败 element、operation、底层原因、已完成步骤、transfers 与可恢复节点。原 AI
助手通过 `ofes_collaboration_start/status` 启动后台任务并轮询真实 presentation，
前端不再模拟阶段。同步 `ofes_collaboration_execute` 保留为兼容接口。

计划在执行前显示目标、参与能力、读取范围、所需授权和预期文件操作。只有复杂的
多能力意图进入 Composition；普通单能力 AI 请求仍走原路径。

## 真实端到端验证

可重复命令：`python tools/verify_v233_e2e.py`。

该脚本只创建临时合成 Markdown 证据，不读取用户 Workspace：真实 SQLite/FTS RAG
检索 1 个来源，调用当前实际配置的 llama.cpp 模型，完成结构化分析与 summary，
先预览保存目标，再经明确确认调用真实 `FileSystemService` 保存临时报告。最终输出：

`{'ok': True, 'realModelOutput': True, 'structuredValidated': True, 'sources': 1, 'saved': True}`

Mock 测试、真实 RAG、真实 AI 连接、真实保存和完整真实链路均分别执行并记录，
Mock 结果没有被用于替代真实 AI 验收。
