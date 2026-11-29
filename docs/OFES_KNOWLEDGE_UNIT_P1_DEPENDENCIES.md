# Knowledge Unit P1 依赖关系图

## 改造后的运行关系

```mermaid
flowchart LR
    CLI[独立 CLI / 直接调用] --> KU[KnowledgeUnit]
    OFES[原 OFES Workbench UI] --> AD[real_knowledge_element Adapter]
    AD --> KU
    KU -->|只读诊断检索| RB[RagBridge]
    RB --> RS[RagService 共享实例]
    RS --> NK[Notes LocalKnowledgeService]
    RS --> KK[Reference LocalKnowledgeService]
    NK --> NS[(notes SQLite)]
    KK --> KS[(knowledge SQLite)]
    WP[已授权 Workspace / note_space] -->|现有同步与裁剪| NK
    SR[KnowledgeSourceRegistry] -->|显式来源管理| KK
    PL[PluginRuntime] -->|拥有 activate/deactivate| RS

    AD -. 原组合协作 .-> CE[CompositionEngine]
    CE -. 契约关系 .-> AI[AI Analysis]
    AI -. 契约关系 .-> SUM[Knowledge Summary]
```

## 分类

| 类型 | 实际依赖 | 是否为独立运行必需 |
|---|---|---|
| 业务依赖 | 自然语言 query、只读检索结果、Citation 验证 | 是 |
| 基础设施依赖 | 借用 RagBridge/RagService、LocalKnowledgeService、SQLite 索引 | 是，但不由单元拥有生命周期 |
| 基础设施依赖 | 已授权 Workspace note scope 或显式 Knowledge Base 来源 | 至少一种可用来源；无来源时结构化反馈 |
| 协作依赖 | Coordinator、CompositionEngine、Knowledge→Analysis→Summary 关系 | 否，仅原三单元组合使用 |
| UI 依赖 | Workbench Presentation、Host bridge、Knowledge panel | 否，独立 CLI/直接 API 不使用 |
| 业务依赖 | AI Analysis、Knowledge Summary、AI provider | 否 |

## 生命周期所有权

```text
PluginRuntime ── owns ──> RagService / SQLite / index workers
KnowledgeUnit ── borrows ─> RagBridge
KnowledgeUnit ── owns ──> lifecycle + health + execution counters
KnowledgeUnit.stop() ── does not call ──> unbind / close / delete / prune
```

## 组合绑定审计

原 `build_real_workbench()` 会固定注册三个单元并创建两条关系，因此“组合执行入口”仍是三单元流程；这是协作层绑定，不是 Knowledge 检索的业务依赖。P1 新增的独立入口绕开该构造器，证明 Knowledge 能力无需这些关系即可完整检索。根据实施边界，本轮未升级或删除原关系机制。

