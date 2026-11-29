# Weavien 2.3.2 — Known Issues

1. 自动协作判断是保守、可覆盖的意图路由，不是任意 DAG 规划器；实际协作仍使用已验证的 research-to-report 能力拓扑。
2. CompositionEngine 当前通过同步 host call 返回；详情会显示“执行中”和最终逐步状态，但不承诺每个长步骤的实时流式 token 进度。
3. 未在本环境连接用户的真实 AI provider；provider 可用性和结构化输出质量仍取决于用户配置。
4. 未人工启动 WebView2 点击验收，也未构建冻结版 Windows 可执行包；已重建并自动检查 direct bridge 资源。
5. 全量 Python 回归中的符号链接安全测试受 Windows 账户权限限制（`WinError 1314`），不是产品断言失败。
6. 当前工作副本中存在并保留了原始 2.3.1 ZIP；文档记录的 2.2.1 原始 ZIP 在本工作目录及其父目录均未找到，无法把不存在的二进制包复制进本次交付。其历史文件名和 SHA-256 仍记录于回滚说明。
