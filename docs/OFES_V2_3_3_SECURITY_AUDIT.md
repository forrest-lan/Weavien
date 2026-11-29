# Weavien 2.3.3 授权与安全审计

## 授权边界

- 关系必须先通过现有 contract validation，再由用户确认激活。
- 异步执行接口要求 `confirmed=True`；未确认不建立执行授权。
- 读取范围来自当前 Workspace，不能由报告路径扩大。
- summary 只生成预览，不触发写入。
- 保存前先调用只读 `preview_save`，展示解析后的目标和是否已存在。
- 新文件需要一般保存确认；已存在文件还需要独立 `overwrite=True` 确认。
- 最终写入复用 `FileSystemService.save_markdown`，Adapter 不直接打开文件。
- 动态 Workspace 根目录和 path containment 检查阻止 `..` 或绝对路径越界。

没有新增删除或移动动作；既有文件操作授权行为未改变。Composition 对外部副作用
不做盲目自动重试。失败或未知结果保留 Python execution 记录供核验。

## 数据与发布安全

发布脚本按根目录排除用户设置、`config/ai.json`、Workspace recovery、knowledge
SQLite、模型、Key、缓存、日志、虚拟环境、`node_modules` 和所有 ZIP。真实 AI 验证
只发送合成证据。原 2.3.2 ZIP 未覆盖。
