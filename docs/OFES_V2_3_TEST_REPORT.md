# Weavien 2.3 Test Report

## 升级前基线实测

- 收集：426 tests。
- 结果：422 passed, 1 failed, 3 skipped, 57 subtests passed，耗时 460.92s。
- 唯一失败：`test_capsule_does_not_follow_existing_symlink` 在测试准备阶段调用 Windows `os.symlink` 返回 WinError 1314（账户无创建符号链接权限）；被测业务代码尚未执行。

## 2.3 定向真实集成

`tests/ofes/test_v23_capability_gateway.py` 区分如下：

- 真实本地 RAG SQLite + RagBridge → Mock AI contract → CompositionEngine → Markdown：真实 I/O/索引/组合，AI 输出为明确 Mock。
- 真实 FileSystemService create/write：真实临时目录 I/O；验证未确认拒绝和确认后写入。
- Gateway shared AI instance：AI 为显式 contract fake；验证没有重复实例和事件关联。
- RAG citation preservation：RAG 为显式 fake；验证引用 ID 不被 Adapter 改写。

最近一次定向结果：4 passed。兼容回归批次：24 passed；AI/OFES/UI 批次：18 Python passed + 7 Node passed。

最终全量：`426 passed, 3 skipped, 1 deselected, 57 subtests passed`（仅 deselect 上述 Windows symlink 权限用例）；未经排除的全量为 `426 passed, 1 failed, 3 skipped`，失败原因与基线相同。Node 全量 `69 passed, 0 failed`。

## 尚需人工/私有环境验证

- 用户真实本地或远程模型推理质量与长任务进度。
- 用户真实私有知识库上的最终演示内容质量。
- Windows pywebview 中确认框、插入/替换和系统文件对话框完整点击验收。
- PDF 系统打印器路径与冻结版打包。

