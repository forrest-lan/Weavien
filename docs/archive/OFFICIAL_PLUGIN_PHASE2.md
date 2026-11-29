# 公文插件整合（第二阶段）

- `weavien.official-document` 同时注册 `document-type.official` 和 `official.check`，沿用原校核实现与 UTF-16 偏移转换。
- `weavien.official-ui` 的依赖由 `weavien.official-review` 改为 `weavien.official-document`。
- `app.py` 不再安装独立公文校核插件，统一通过现有 PluginRuntime 注册。
- 保留旧 `build_official_review_plugin` 函数作为兼容别名，禁止与新插件同时安装；没有新建插件系统。
- 公文标题、DOCX/PDF 渲染、模板和前端菜单的原有代码不变。模板与排版的物理文件尚未搬迁，本阶段主要完成插件归属与运行时整合。
- 自动测试：117 passed, 1 skipped, 57 subtests passed。
