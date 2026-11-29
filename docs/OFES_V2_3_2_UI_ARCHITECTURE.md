# Weavien 2.3.2 — Native UI Integration

## 结果

普通 `app.py` 启动只进入原 Weavien shell：文档 Tab、CM6 编辑器、左侧工作空间和右侧 AI 助手保持原布局。主页面不再创建或挂载 OFES section，也没有 OFES 文档 Tab。完整观察界面只由 `--ofes-workbench` 和 `--ofes-lab` 打开独立开发页面。

## UI 边界

- 删除主标题栏的 OFES 工作空间按钮、`#ofes-workspace` section 和 `main.js` 中的 `createOFESWorkspace` 初始化。
- 删除 `daily_workbench.css` 中会覆盖编辑区的 OFES 全局布局规则；没有修改 `#app-main` grid。
- 保留原 Daily Workbench、文件侧栏、AI dock、文档 Tab 和 CM6 初始化顺序。
- HTTP shell 直接使用源码；pywebview direct bridge 已用同一源码重新生成 `public/bridge/main.html` 与压缩 JS bundle。

## 原 AI 助手中的协作流程

```text
用户输入 → 自动/手动执行模式判断
  ├─ 单一任务 → 原 ai_stream_task / AIService
  └─ 多能力任务 → ofes_collaboration_plan
       → 展示单元、职责、关系、权限、步骤
       → 用户在对话内授权或取消
       → ofes_collaboration_execute
       → 现有 CompositionEngine 执行
       → 展示步骤、状态、底层错误、真实来源和成果
```

“自动判断”仅做保守的界面路由：润色、改写等单一任务继续直通；同时包含检索/证据、分析/比较、报告/摘要等多个能力意图时才进入协作。用户可明确选择“单能力直通”或“OFES 协作”覆盖判断。

协作详情属于 AI 消息的可展开区域，不读写 CM6、不调用 DocumentProtocol、不创建/激活 Tab。关系授权、暂停和解除仍调用现有 RuntimeBridge/OFES action；文件写入规则未改变，任何保存仍需原有确认。

## 复用的现有接口

- `createAIDialog`、原 AI stream/AIService
- `RuntimeBridge.ofes_collaboration_plan` / `ofes_collaboration_execute`
- `NativeShellAPI` 与 direct bridge 同一受控 facade
- `CompositionEngine`、现有 OFES Coordinator/relations
- `CapabilityGateway` 与同一 Weavien OFES runtime（未复制 Registry 或能力服务）
- 原 `renderReferences` 引用展示

## 修改文件

- UI：`index.html`、`js/main.js`、`js/shell/ai_dialog.js`、`js/ofes/ai_collaboration.js`、`css/ai.css`、`css/daily_workbench.css`
- Bridge 契约：`runtime/bridge.py`
- direct bridge 生成物：`public/bridge/main.html`、`main.js.gz`、`templates.html`、`templates.js.gz`
- 测试：`tests/ofes_main_workspace.test.mjs`、`tests/ofes_ai_collaboration.test.mjs`、`tests/test_direct_bridge.py`、`tests/ofes/test_v23_capability_gateway.py`

没有修改 CM6、DocumentAPI、PluginRuntime、ContentRegistry、导入、导出或公文实现。
