# Architecture 11.1 — 知识库索引状态修正

- 后台知识源索引存在逐文件错误时，状态改为 `completed_with_errors`，不再误报 `completed`。
- 知识库面板展示部分成功与失败清单，已成功索引的来源仍可检索。
- 新增 `tests/test_rag_index_job_status.py`，模拟文件夹中一份资料可读、另一份读取失败，验证任务状态、失败记录、成功来源可检索与原文件保留。
- 不修改知识库数据库架构、插件治理、Tab、编辑器或导入转换流程。

验证：`python -m pytest -q`：83 passed, 1 skipped, 37 subtests passed；JS 语法与 Python compileall 通过。

尚未 Windows GUI 验收：文件夹选择、长任务进度显示、取消任务与知识库面板。后台线程关闭机制仍使用既有取消信号，尚未证明 Windows 实际关闭时长任务全部停止。
