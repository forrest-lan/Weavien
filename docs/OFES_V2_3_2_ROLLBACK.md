# Weavien 2.3.2 — Rollback

## 保留基线

- 2.3.1：`Weavien-2.3.1-OFES-Composition-Diagnostics.zip`
- SHA-256：`8FC7F4926D7A3384EC6B5CEEB66F71DCE77803F407F65187E2FBB8875BC52E2B`
- 该文件未被覆盖，也不会被扁平源码打包器嵌套进 2.3.2 ZIP。

历史 2.2.1 基线按既有项目文档为：

- 文件名：`Weavien-2.2.1-OFES-Existing-Chain-Integration.zip`
- SHA-256：`F5887D2EFE6540F1653576278525D446EB3511B2B718BC6286AE9A98CD1BA0A9`
- 当前工作目录及父目录没有该文件；本次没有删除或覆盖它，但无法在交付中证明其物理存在。

## 回滚步骤

1. 关闭 Weavien，避免未保存编辑继续写入。
2. 保留用户数据、Markdown 文件、知识索引和 AI 配置；2.3.2 未迁移这些格式。
3. 校验所选原始回滚 ZIP 的 SHA-256。
4. 将回滚 ZIP 解压到新目录，不覆盖当前目录。
5. 从新目录普通启动并确认原文档/工作空间。

回滚只撤销 Native UI/AI 协作入口代码，不需要转换 Markdown、DocumentStore、RAG、插件或配置数据。
