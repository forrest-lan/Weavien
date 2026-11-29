# Local Agent / 本地 Agent 后续方向（非 RC2.5 已实现功能）

Weavien 已具备本地 GGUF、AI 侧栏、PluginRuntime、Agent Tool API、DocumentContext + Revision 校验和 Proposal 机制。后续专业公文 Agent **优先复用这些能力**，不在应用内部另建一套 smolagents/Ollama/Agent Manager，也不允许模型运行任意生成的 Python（例如裸用 `CodeAgent`）。

推荐受控多步流程：**需求分析 → 起草提纲 → 检索本地可核验依据/模板 → 草稿生成 → 确定性公文校核 → Proposal → 作者确认**。每个步骤通过已声明、授予权限的 Agent Tool 执行；工具调用必须满足文档 ID / Revision 绑定、取消及日志追溯。法规/规范条文必须有真实来源、版本和引用位置；无法命中时明确“未查到依据”，不得编造条款。

低配置国产电脑：默认保持无向量数据库的离线基础模式，优先本地全文检索/结构化目录；向量检索（如 ChromaDB）按需作为可选插件。插件设置和模型资源都不进入文档 Source。

分期建议：先将 `search_local_documents`、`search_regulations`、`check_official_format` 实现为可单独测试的只读工具；再增加可观察的 Planner/Reviewer 执行步骤及作者可控提案；最后评估可选向量检索。本文件是技术方向而不是已交付 API。
