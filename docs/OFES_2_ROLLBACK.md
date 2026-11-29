# OFES 2.0 回滚说明

修改前扁平源码基线：

- `release/Weavien-2.0-pre-ofes-full-extraction.zip`
- SHA-256：`E8CE2F74364FB1E9FAE01FF9BCBA038FF44B146A752D09634B583EA0CC3535A4`

## 完整回滚

1. 关闭 Weavien。
2. 保留用户数据目录；不要用源码 ZIP 覆盖用户数据。
3. 将当前源码目录另行归档。
4. 解压上述基线 ZIP 到空目录。ZIP 根目录即源码根目录，没有额外项目文件夹。
5. 使用原 `run_weavien.bat` 启动并运行回归。

## 局部兼容回滚

若只需停止新抽离层，可在 `app.py` 恢复旧的 `build_weavien_ofes_runtime` 参数调用。PluginRuntime、DocumentAPI、FileSystemService、AIService、RAG 与数据格式均未迁移，因此不需要数据回滚。

Direct Bridge 生成资源与源码必须成组回滚：`public/bridge/main.html`、`main.js.gz`、`templates.html`、`templates.js.gz`。
