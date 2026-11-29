# Known Issues and Rollback

## 已知问题

1. 当前执行环境无 Git，无法创建或证明独立分支；原始 2.2.1 ZIP 作为不可覆盖回滚基线保留并记录 SHA-256。
2. AI 助手协作目前针对既有 research-to-report topology；任意自然语言自动生成任意 DAG 仍需明确 I/O contract，不能把模型猜测当合法计划。
3. 报告保存仍需在现有工作台/文件入口单独确认；助手不会把 composition 成功等同于已保存。
4. Workspace 根变更后，有根路径约束的文件 Adapter 需随应用组合重新绑定；不会自动扩大旧授权范围。
5. 真实 AI、GUI、冻结包与系统 PDF 打印器未在本环境验证。

## 回滚

1. 停止应用。
2. 保留用户数据目录，不迁移、不删除数据库或知识库。
3. 使用根目录原始 `Weavien-2.2.1-OFES-Existing-Chain-Integration.zip` 重新解压到新目录。
4. 校验 SHA-256 为 `F5887D2EFE6540F1653576278525D446EB3511B2B718BC6286AE9A98CD1BA0A9`。
5. 从该目录启动。2.3 未改变文档、RAG 数据库或用户配置格式，因此无需数据降级。

回滚只移除新增 Gateway、Operation 和助手协作入口；原编辑器、AI、RAG、插件和导出数据均保持原权威格式。

