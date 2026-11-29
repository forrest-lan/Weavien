# OFES 2.0 测试报告

日期：2026-11-08

## 修改前基线

- Python：352 passed，2 failed，3 skipped，57 subtests passed。
- 基线失败 1：Direct Bridge 资源落后于 `index.html`。
- 基线失败 2：Windows 当前账户无创建 symlink 权限（WinError 1314），测试在创建 fixture 时失败，未进入产品代码。
- Node：69 passed。

## 本轮针对性覆盖

- Element 自治元数据与并发声明。
- Proposed/Validating/Authorized/Active/Paused/Releasing/Decoupled/Failed。
- 权限不足拒绝、授权、失败恢复、暂停、恢复与幂等 release。
- Coupling Context 隔离、artifact 保留、一条关系解除不影响另一条关系。
- 同一元素实例参加两个组合。
- PluginRuntime Adapter 调用与重复贡献名。
- Intent plan、契约验证、授权激活与保存。
- 应用 composition root 的 Platform/Editor/AI/Knowledge/Template/Workspace/Storage/插件注册。
- TXT、Markdown 和批量导入；批量部分失败保留成功项。
- Direct Bridge 重新生成及资源一致性。

## 最终自动化结果

- Python 全量：361 passed，1 failed，3 skipped，57 subtests passed。唯一失败是 WinError 1314，fixture 无法创建 symlink；不是产品断言失败。
- Node 全量：69 passed，0 failed。
- OFES 专项：67 passed。
- Direct Bridge：重新生成后 9 passed。
- 发布/导入/AI provider/local runtime 子集：35 passed，2 skipped。
- DOCX：真实生成并经 MarkItDown 转换的测试通过（环境已安装 markitdown）。
- TXT/Markdown：原文保持测试通过；批量部分失败测试通过。

真实模型、GUI 与完整 Windows onedir 构建状态见“未验证”。

## 未验证/不可宣称通过

- 未配置真实云模型密钥或 GGUF 模型，因此没有把 mock/contract 测试冒充真实 AI 推理；公文起草、纠错、长文总结、连续对话和真实 Knowledge 引用仍需发布前人工验收。
- 当前无 GUI 交互会话，未完成 WebView2 人工操作验收。
- 未生成 `dist/Weavien/Weavien.exe`，因此完整 Windows onedir verifier 未通过/未执行完成；已验证源码中的 Direct Bridge 生成资源。
- symlink 防护测试受 Windows 账户权限限制。
