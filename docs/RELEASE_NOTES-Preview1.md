# Weavien v0.7.0 Preview 1 — 试用候选发布说明

基础：RC2.6 插件生命周期版（RC2.5.2 Tab 关闭行为、RC2.4 Agent 工具调用能力）。未改 Document/Structure/Presentation/Interface/CodeMirror 边界。

本次发布整理：面向用户的启动脚本与说明、Windows 构建脚本、默认 AI 模型路径清空（不再预填开发者本机路径）、发布版本标签、第三方组件说明、默认配置检查与开发文件排除。

发布方式：**运行源码包（需 Python）**，不是 Windows EXE。AI 模型需用户安装和配置。正式 Windows EXE 必须在 Windows 环境构建并实际验收。

验证：应执行 `python -m pytest -q tests/`、`python tools/preflight.py`，并检查 ZIP CRC/内容、敏感路径和依赖声明。结果以实际构建记录为准，不用历史基线的测试数冒充本轮测试。

已知限制：本机 GGUF 工具调用受模型能力和本地推理环境影响；插件运行于可信 Python 进程内而不是沙箱；浏览器回退模式不具备完整原生桌面体验；公文校核仍需人工复核。

许可：保留项目现有的评估许可证 `LICENSE`。第三方资源的完整逐项许可证审查尚需在真正公开二进制分发之前完成；参见 `THIRD_PARTY_NOTICES.md`。
