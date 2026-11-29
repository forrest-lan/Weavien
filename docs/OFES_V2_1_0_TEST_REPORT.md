# OFES v2.1.0 测试报告

日期：2026-11-09

## 真实执行结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| v2.0.3 OFES 修改前基线 | `python -m pytest -q tests/ofes` | 87 passed |
| v2.1.0 OFES 专项 | `python -m pytest -q tests/ofes` | 94 passed |
| Process/Recovery/Lease 针对子集 | pytest 指定 6 个专项文件 | 27 passed |
| Python 全量 | `python -m pytest -q` | 388 passed, 1 failed, 3 skipped, 57 subtests passed |
| Python 编译 | `python -m compileall -q app.py weavien runtime services hosts tools tests/ofes` | exit 0 |

全量唯一失败发生在 `tests/test_note_capsule.py::test_capsule_does_not_follow_existing_symlink` 创建测试 fixture 时，Windows 返回 WinError 1314（当前账户无 symlink 权限），未进入产品断言。这与 v2.0 既有测试报告记录的环境限制相同。

## v2.1.0 专项覆盖

- 健康状态与运行状态分离，busy/draining/recovering/rejoin。
- 一个共享 Element 崩溃时，两个依赖 Composition 被隔离，无关 Composition 仍 Active。
- 两个 Composition 并发执行，一个失败、一个完成，执行记录互不污染。
- read-only 有限重试及 attempt 记录；副作用操作默认非幂等。
- 取消在当前节点完成后的安全边界生效，下游不再调用。
- 真实子进程 handshake/invoke/close、异常退出码 17、响应超时、重复响应、restart 后重新握手。
- Recovery 身份/版本检查，Element 恢复后关系仍 Failed，必须重新授权/激活。
- 既有 Resource Lease、Recovery Journal、权限与关系状态机全部回归通过。

## 未执行

未修改前端，因此未执行 Node 测试。未执行 GUI 人工测试、真实 AI 模型测试或完整 Windows onedir 打包；这些项目不标记为通过。
