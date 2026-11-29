# OFES v0.2 — Weavien 真实能力适配实验

状态：真实服务适配器已实现并在应用组合根初始化；尚未接入 GUI 命令入口。

## 目标

验证 OFES 元是否能在不重写 Weavien 既有能力的前提下，适配真实的 DocumentWorkspace、AIService 和 FileSystemService。

## 实现

新增 `weavien/ofes/weavien_adapters.py`：

- `document_element(workspace)`：通过现有 `workspace.snapshot(document_id)` 读取文档。
- `ai_element(ai_service)`：通过现有 `AIService.complete()` 执行摘要。
- `storage_element(file_service, workspace_root)`：通过现有 `FileSystemService.save_markdown()` 保存结果，并在宿主提供 Workspace 根目录时限制输出路径。
- `build_weavien_ofes_runtime(...)`：将三个自治元注册到协调层、端点目录和组合注册表。
- `create_summary_composition()`：建立 Document → AI → Storage 的组合，并登记对应关系。
- `DocumentSummaryComposition.dissolve()`：解除组合关系，不销毁成员元。

## 安全边界

- 存储写入声明 `workspace.write` 权限并要求调用上下文显式携带该授权。
- 本适配器只复用 HostRuntime 已有文件服务，不自行实现路径和文件操作。
- 该权限上下文目前是运行时授权原语，不等同于 GUI 用户确认流程；接入真实 UI 前，必须绑定到 Weavien 现有确认机制。
- 当前适配器不自动改写当前文档，只将摘要写入用户明确提供的输出路径。
- AI Provider 仍由现有 AIService 管理，OFES 不关心本地或远程模型实现。

## 验证范围

自动化测试既覆盖契约替身，也覆盖真实 `DocumentWorkspace`、真实 `AIService` 门面（以 Stub Provider 隔离模型网络/推理）和真实 `FileSystemService` 的端到端适配路径。尚未使用用户实际配置的模型完成真实推理，也尚未通过 GUI 触发组合。

## 尚未完成

1. 为 OFES 增加显式配置开关，并设计安全的 GUI/API 入口。
2. 设计安全的 GUI/API 入口，不能允许任意调用带副作用的元。
3. 将 `workspace.write` 授权绑定到现有用户确认流程；当前只是显式运行时权限，不等同于 GUI 确认。
4. 对真实 AI Provider 做一次手动集成测试。
