# RC Clean 迁移

首次启动空白文档，欢迎信息属于 Shell。docs/WELCOME.md 保留为历史参考，不再自动打开。帮助 → 示例文档提供 Markdown、公文、Math、Mermaid，始终创建新文档。

后续启动从用户数据目录 workspace-recovery.json 恢复内容、id、path、metadata、revision、savedRevision、Tab 顺序和活动文档。每两秒检查点保存已确认 Source，正常退出再次保存。不覆盖 Markdown 文件；异常中断可能丢失最后两秒及尚未确认的 WorkingJournal 编辑。损坏检查点保存为 .invalid.json，并记录日志。

用户标题保存于工作区 Metadata。跨设备标题需要作者自行编写 YAML title，界面不会自动插入 YAML。首次保存建议标题或首行候选名称，保存后 filename 与 title 独立。

模板兼容旧 scope / result_mode，同时公开 Action、ContextPolicy、OutputPolicy。自动续写有选区用选区，无选区读取光标前最多 2400 UTF-16 单元，显式全文才能读取全文。

AI 历史、草稿、模板、结果和审稿在本次进程中随文档恢复。切换取消旧生成，旧 Proposal 保持失效，以遵守既有安全基线；历史可查看复制。AI 历史跨重启持久化与光标恢复未启用。
