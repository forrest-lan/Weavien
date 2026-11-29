# Weavien 2.3.3 回归测试报告

测试日期：2026-11-12（Asia/Shanghai）。

## 最终结果

- Python 全量：`438 passed, 4 skipped, 57 subtests passed`，38.68 秒。
- Node 全量：`75 passed, 0 failed`，约 1.87 秒。
- 聚焦集成：`37 passed, 1 skipped`。
- Python `compileall`：通过。
- 关键 JS `node --check`：全部通过。
- Direct Bridge：构建成功，`main.html` 142970 bytes，`templates.html` 27154 bytes。
- 真实 AI 合成连接：通过。
- 完整真实 E2E：通过。

4 个 Python skip 中包含环境/可选能力测试；Windows 当前账户没有创建 symlink 的
权限时，胶囊 symlink 安全测试明确 skip，而不是失败或伪造通过。其余 skip 沿用
现有测试的可选环境条件。

## 覆盖重点

单窗口 OFES、RAG 同实例与错误分类、AI 同实例与有限恢复、三单元 transfers、
Python 真实进度、授权拒绝、关系生命周期、预览不写入、覆盖二次确认、真实
FileSystemService、Direct Bridge 资源一致性以及原 Markdown/AI/Daily/导入导出等
既有套件均在全量测试内。

未进行人工 GUI 像素级检查、打包后的 Windows EXE 启动检查或真实用户 Workspace
数据验证；这些项目列入已知问题，不计作自动化通过。
