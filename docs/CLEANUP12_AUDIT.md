# Architecture Cleanup 12 — 插件整合与全项目架构审计

## 1. 基线与范围

- 基线：当前工作区的 Official Plugin Phase 3 源码；不依据旧目录推测。
- 首次测试：Windows 默认 GBK 下 `122 passed / 1 failed`，唯一失败是测试用
  `Path.read_text()` 未指定 UTF-8；产品代码没有失败。
- UTF-8 基线：`123 passed, 57 subtests passed`；49 个 JavaScript/CJS 文件
  通过 `node --check`，Node 测试通过。
- 当前环境找不到 `git` 可执行文件，因此未创建
  `cleanup-12-plugin-consolidation` 分支，也无法可靠报告工作树状态。本轮没有执行
  reset、checkout、删除目录或其他破坏性 Git 操作。

## 2. 当前模块和权威边界

| 模块 | 权威职责 | 主要依赖 / 调用方向 | 审计结论 |
|---|---|---|---|
| `app.py` | 进程启动、宿主和内核组装、内置插件安装 | `WeavienKernel`、`HostRuntime`、插件工厂 | 保留为 composition root；未加入公文业务算法 |
| `PluginRuntime` | 唯一产品插件身份、依赖、权限、生命周期、贡献及撤销 | `Plugin` manifest；激活时附加内容贡献 | 唯一插件治理入口，不新增第二套系统 |
| `ContentRegistry` | Structure / Presentation / Interaction 的类型化贡献存储 | 仅由 `PluginRuntime._activate()` 附加/撤销 | 不是第二套插件生命周期；不与 Runtime 强行合并 |
| `DocumentProtocolAPI` | 文档事务与产品插件命令协议 | JS `DocumentProtocolClient` → Core/ProductKernel | 公文校核统一走该协议和 `PluginRuntime` |
| `RuntimeBridge` / `NativeShellAPI` | 系统 I/O、文件、导出、AI 和桌面传输 | JS Host client → pywebview → Host services | 两层职责不同；固定传输转发不视作重复业务实现 |
| `FileSystemService` / `HostRuntime` | 文件操作、工作区、Recent Files、只读同步读取 | Shell 协调器调用 | 保留；没有创建第二套文件系统 API |
| `services/export` / `runtime/office.py` | 通用块模型和 DOCX/PDF/HTML 转换引擎 | 由插件注入文档类型解释 | 保留引擎，不复制、不重写 |
| `weavien.official-document` | 公文类型描述、标题解释、版式/模板/CSS 资源、校核命令 | PluginRuntime service + command contributions | 公文后端唯一产品入口 |
| `js/plugins/official_document/` | 公文预览与校核 UI 适配 | Protocol、Editor 公共 API、通用 renderer | 已从 Shell 目录收归插件前端目录 |
| `services/ai` | 模板、上下文、本地 llama.cpp 单实例生命周期 | RuntimeBridge 是唯一 UI 请求协调入口 | 路径单一；本轮不改模型、提示词或生命周期 |

## 3. 调用关系

```text
app.py
  ├─ WeavienKernel
  │    ├─ ProductKernel / DocumentWorkspace
  │    └─ PluginRuntime
  │         ├─ ContentRegistry (typed contribution store only)
  │         └─ weavien.official-document
  │              ├─ document-type.official service
  │              └─ official.check command
  └─ HostRuntime
       ├─ FileSystemService
       ├─ OfficeExportService ← injected official source_to_blocks
       └─ AIService

Official checker UI
  → DocumentProtocolClient.product_command_run
  → PluginRuntime.run_command("official.check", documentId, revision, headings)
  → OfficialDocumentService (stateless)

Official preview/export
  → Host OfficeExportService
  → plugin-injected official title/block interpretation
  → existing Word/PDF/HTML engines
```

## 4. 已实施的问题清单

### A 类：安全清理

1. 删除无仓库调用方且已明确标记 deprecated 的
   `build_official_review_plugin`。它会生成与 `weavien.official-document`
   相同的 `official.check`，并存安装会重复注册。
2. 删除宿主侧 `official_check` 传输端点和 `HostRuntime.official` 重复实例。
   当前应用早已注入 `DocumentProtocolClient`，旧端点只服务于无调用方回退。
3. 为 UTF-8 JavaScript/CSS 合同测试显式指定编码，消除 Windows locale 假失败。
4. 清除本轮触及测试中的无效导入。

### B 类：有测试保护的迁移

1. 校核 UI 只调用 `runProductCommand("official.check", documentId, revision, headings)`；
   后端继续校验活动文档修订号，并返回 UTF-16 定位坐标。
2. 将公文预览和校核实现移动到 `js/plugins/official_document/`；入口引用改变，
   DOM、事件、预览分页和作者确认修复逻辑不变。
3. 将公文标题解释的权威实现移动到
   `weavien/product_plugins/official_resources/title.py`。旧
   `services.export.official_title` 是薄兼容导入，通用导出引擎不再拥有公文语义。
4. 保留 `css/official.css`、`css/official_preview_page.css` 和生成版式 CSS 的现有
   静态路径。样式已限定到公文预览窗口；为避免验收视觉和发布资源路径变化，
   本轮不移动 CSS。

## 5. 重复实现审计结果

| 检查项 | 结果 | 处理 |
|---|---|---|
| 插件注册 / 生命周期 | 安装激活由 `PluginRuntime` 单点处理；未发现第二个当前产品插件管理器 | 保留 |
| ContentRegistry / PluginRuntime | 前者无身份、权限、依赖、生命周期 API，仅存类型化内容贡献 | 保留分层，禁止直接从应用绕过 Runtime 附加 |
| 重复公文校核路径 | 曾同时存在插件命令与 HostRuntime 旁路 | 已删除旁路 |
| 重复公文插件工厂 | deprecated alias 可造成相同命令重复注册 | 已删除 |
| Markdown 解析 | 编辑 Structure parser 与导出 block parser 同时存在，但输出契约和使用场景不同 | 必要差异，不强并 |
| DOCX 转换 | 当前只有通用 `services/export/docx.py` 引擎；公文通过参数、模板和类型解释适配 | 保留 |
| PDF / HTML | 普通打印、Word 同版预览、portable 公文回退是不同后端 | 必要差异，不强并 |
| 公文标题 / 版式 / 模板 | 标题、layout JSON、DOCX 模板的权威资源已归公文插件；export 中 layout/title 文件仅为兼容投影 | 保留薄兼容层 |
| 文件系统 | Shell 仅协调；I/O 仍集中在 `FileSystemService` / RuntimeBridge / NativeShellAPI | 保留 |
| 当前目录 | 仍被打开/另存/新建/重命名/删除和选择器真实调用 | 不是死代码 |
| Recent Files / 外部同步 | 后台同步使用无副作用 `read_markdown_text`，用户打开才更新 recent | C 类，不改 |
| AI 请求 | UI 经 RuntimeBridge，业务经一个 `AIService`；llama.cpp engine 延迟加载且串行 | 未发现可安全删除的第二套实现 |
| RAG | 仅在 `WEAVIEN_ENABLE_RAG=1` 时组装 `RagBridge`、索引和插件 | 已符合关闭时不初始化要求 |
| Prompt / 快捷命令 | 内置模板集中在 `services/ai/templates.py`；菜单和面板共用任务入口 | 不改提示词 |
| JS 事件 | 多数监听属于不同实例生命周期；不能仅按 `addEventListener` 数量判重复 | 只记录，不做批量合并 |
| `CommandRegistry` | 无当前产品调用方，但由 `runtime.__init__` 公开且已有兼容测试/文档 | 保留兼容面；新命令禁止使用 |
| `app.build_export_plugin` | 当前应用内可直接调用产品工厂，但历史上作为公开兼容入口 | 保留，待明确兼容决策 |
| Release manifest | `docs/RELEASE_MANIFEST.json` 是旧发布快照，已不能代表本工作树 | 发布前必须由干净构建重新生成，不做局部伪更新 |

## 6. C 类：本轮明确不修改

- CM6 的 selection、scroll、viewport、measurement、transaction、IME 和 history。
- 外部文件轮询、dirty 冲突处理、Recent Files 时序。
- llama.cpp 加载、释放、取消和并发控制。
- DOCX/PDF 核心排版与转换算法、Word 优先和 portable fallback。
- AI 提示词内容、RAG 设计和复杂跨文档 UI 状态。
- 已验收的 HTML 公文测量分页和专用 CSS 视觉规则。

这些区域没有因“减少文件数”或名称相似而修改。

## 7. 保持的公文行为

- 第一条非空普通文本或 Markdown 标题作为主标题，原 Markdown 不变。
- 主送单位顶格、正文两字符缩进、主标题居中、一级黑体、二级楷体。
- 公文 HTML 分页预览样式仅在公文预览窗口生效。
- DOCX 模板、Word 同版 PDF、portable PDF fallback 继续使用原引擎。
- 校核仍绑定 documentId + revision，问题使用 UTF-16 编辑器坐标；修复必须由作者确认。
- 页边距、字号、行距、页码、落款、附件和现有块结构处理未改。

## 8. 发布前剩余验证

自动化测试不能替代 Windows GUI 验收。发布前至少手测：公文菜单和审稿视图、
HTML/PDF 预览切换、DOCX 导出并用 Word 打开、问题定位/接受修复、普通 Markdown
样式隔离、外部文件 clean/dirty 两种同步、AI 选区续写以及模型加载/释放。之后从
干净构建重新生成 release manifest 和 ZIP 校验值。
