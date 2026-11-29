# Preview 3 — Writing First（候选源码版）

- 基于 Architecture 11.1 公文模板精修完整源码。
- 合并后续两个最小补丁：主送机关顶格；署名与日期拆成独立段落。
- RAG 默认不安装/激活、不创建索引服务，也不绑定知识检索，用户知识库数据不删除。
- 本地 AI 保留；普通写作默认不检索知识库，AI 检索选项暂时隐藏。
- 为未来开发保留 RAG 源码。开发者可通过 WEAVIEN_ENABLE_RAG=1 试验 Python 插件启用；Preview 3 的前端检索入口仍默认关闭。
- 模板路径：services/export/templates/official_standard.docx。
- 启动：python app.py（遵循已有运行环境依赖），不需要 pip install -e .。
- 测试：PYTHONPATH=. pytest -q -> 110 passed, 1 skipped, 37 subtests passed。应用 build_application() 装配已通过。
- 尚未完成 Windows GUI 本次整合回归；属于发布候选，不应直接声明为正式验收版本。
