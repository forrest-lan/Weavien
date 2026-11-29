# OFES v2.1.1 最终测试报告

日期：2026-11-09

| 范围 | 结果 |
| --- | --- |
| 2.1.0 修改前 OFES 基线 | 94 passed |
| 2.1.1 故障注入矩阵 | 6 passed |
| 2.1.1 Composition 韧性 | 3 passed |
| 2.1.1 自治边界与恢复安全 | 7 passed |
| 2.1.1 固定种子压力矩阵 | 3 passed |
| 最终 OFES 全量 | 113 passed |
| Python 全量 | 407 passed, 1 failed, 3 skipped, 57 subtests passed |
| Python compileall | 通过 |

Python 全量唯一失败：`tests/test_note_capsule.py::test_capsule_does_not_follow_existing_symlink`。测试在创建 symlink fixture 时由 Windows 返回 WinError 1314，未进入产品断言；这是 2.0/2.1.0 已记录的当前账户环境限制，不标记为通过。

真实子进程测试覆盖正常退出、异常退出码 17、响应超时、延迟响应、重复响应、未知/乱序响应及重新握手。测试不依赖真实网络、AI 服务或用户数据。

未修改 JS/GUI，因此未执行 Node 测试。未执行真实 AI、GUI 人工验收或 Windows onedir 构建，均未标记为通过。
