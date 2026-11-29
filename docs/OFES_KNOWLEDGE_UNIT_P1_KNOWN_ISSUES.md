# Knowledge Unit P1 未完成事项与已知问题

日期：2026-11-12

## 已知限制

1. Citation 验证确认索引返回的身份、片段、唯一性和授权范围，但尚未重新读取原文件并按 charStart/charEnd 做内容哈希复核。这样可避免绕过现有 RAG/文件边界；更强的防陈旧校验应在共享 Citation 基础设施中统一实现。
2. 独立 CLI 是一次查询入口。生命周期和多次查询已由直接 API/测试验证；本轮未增加常驻交互式 shell 或新 UI，以避免建立第二套管理界面。
3. 原三单元 Workbench 默认仍可由构造参数决定是否立即以 local-user 建立建议关系。这是既有协作授权策略，按照 P1 边界未升级。
4. 通用 `FunctionalElement` 停止后仍不可 restart；KnowledgeUnit 自己支持 restart。本轮没有为其他业务单元扩展通用生命周期。
5. CLI 直接打开现有 SQLite provider，适合应用未运行时的专项执行；未对“桌面应用与 CLI 同时长期运行”做压力测试。
6. 当前执行环境没有可用 `git` 命令，因此无法提供 `git diff/status` 证据；修改范围通过文件清单、测试和最终 ZIP 校验记录。
7. 当前环境没有 Windows `py` launcher；干净目录使用 CPython 3.14.6 的 `python app.py` 完成等价启动验证。
8. GUI 人工交互未执行；仅完成 app 导入、HTTP server 实际启动以及自动化 UI/JavaScript 回归。

## 明确未做

- 未修改 AI Analysis。
- 未修改 Knowledge Summary。
- 未调整三单元关系协议或耦合机制。
- 未新建中心化管理器。
- 未修改 CodeMirror 6。
- 未新增 RAG、SQLite、文件系统或 AI 服务。

