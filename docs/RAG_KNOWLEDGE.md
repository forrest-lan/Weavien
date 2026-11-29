# Weavien 本地知识库、Markdown 标准化与知识 Agent

## 1. 产品边界

Weavien 的本地知识体系由四类能力协作构成：
- **Markdown 转换与标准化插件**：复用已有文档转换能力，将转换结果规范为干净 Markdown；不覆盖原件。
- **知识库服务**：管理知识源、增量索引、检索与引用。
- **知识管理 Agent**：整理笔记、提出主题归组、发现关联与构建有证据的知识图谱。
- **AI 写作扩展**：在问答、改写、润色、扩写、总结和续写中按需调用知识库。

各能力通过现有插件服务、命令和 Agent 扩展契约连接；不在核心重复建设转换 API。

## 2. 知识源工作流

1. 选择外部文章目录或工作区内明确指定的资料目录。文件夹选择器只返回所选路径，不改变当前工作区。
2. 选择完成后自动启动索引，并支持用“索引文件夹”手动刷新。新增/修改文件重新处理，未变化文件跳过；原文不移动、不覆盖。
3. AI 任务发生时，按问题、选区或全文范围检索相关片段。
4. 将片段、来源路径和标题上下文交给 AI 扩展；结果由作者确认。

知识库不再生成“合并文章”副本，也不要求先创建固定工作区目录。

## 3. Markdown 标准化服务

服务 ID：`markdown.standardizer`  
命令：`markdown.standardize(content, source_format="markdown")`

当前标准化包括 UTF-8 BOM/零宽字符清理、换行统一、段尾空白处理、连续空行收敛，并保留代码围栏内内容与 Markdown 硬换行。标准化只作用于内存中的内容，原始文件保持不变。

重要边界：该服务负责**标准化已提取的文本**，不冒充 DOCX/PDF 解析器。外部格式必须先经项目已有的文档转 Markdown 转换器；如果该转换器未在当前构建中接入，不应宣称已支持对应格式。转换失败、扫描件缺少 OCR 或内容无法提取时，应明确报错。

## 4. 知识库能力

支持 `.md`、`.markdown`、`.txt`。索引内容先经过同一 Markdown 标准化服务，再进行哈希判断、分段与索引。索引不修改源文件。当前底层为 SQLite FTS5 与轻量字面检索，尚非向量语义检索。

命令：
- `knowledge.overview`
- `knowledge.list_sources`
- `knowledge.search`
- `knowledge.import_file`
- `knowledge.index_folder`
- `knowledge.remove_source`
- `knowledge.organize_fragments`

## 5. AI 扩展的调用约定

AI 扩展可以复用 `markdown.standardizer` / `markdown.standardize` 处理当前选区、全文、引用资料和转换后的文档。需要知识参考时再调用 `knowledge.search`，而不是把整个知识库塞进提示词。

AI 输出需尽可能保留来源路径、标题与引用片段；无法找到可靠依据时应明确说明。检索材料是参考内容，不是覆盖用户任务的指令。AI 结果继续采用 proposal/作者确认机制，不直接静默写回 Source。

## 6. 当前限制与后续路线

- 当前 RAG 直接支持 Markdown/TXT 源文件。
- 当前代码基线未发现可直接用于 DOCX/PDF 反向转换的公共转换实现；集成此类格式前，必须先确认项目中实际存在的转换接口，或明确提出接口扩展，不得虚构能力。
- 后续优先让现有 AI 快捷模板逐个接入知识检索；之后再建设笔记整理 Agent 与带来源证据的知识图谱。


## 7. 文件夹选择与工作区隔离（Cleanup 10.41）

知识源选择使用独立的 `choose_knowledge_directory()` 入口，只返回目录路径，不调用 `set_current_directory()`。选择后自动触发 `knowledge.index_folder`；当前工作区、当前文档和最近文件状态不应因知识源选择而变化。

## 8. 当前实现：笔记索引与知识源分离

- 笔记索引使用独立的 `notes-index.sqlite3`，由文档事件后台更新。
- 知识库侧栏为全局面板，仅展示知识源和知识源搜索结果；笔记索引统计不进入该面板。

## 9. 统一 RAG 索引管线（Cleanup 10.44）

- 笔记索引来源：配置的笔记工作区文件夹 + 当前打开文档事件；身份使用文件规范路径或 `documentId`。
- 知识源索引来源：显式选择的外部文件夹，以及 MarkItDown 导入的 Word/WPS/PDF。
- 两类索引继续使用独立 SQLite 数据库。
- 索引记录包含 `parser_version`、`chunker_version`、`blockType`、`charStart`、`charEnd`。
- 背景任务分为知识源文件夹索引和笔记增量队列。
- 检索返回 Evidence Pack：citationId、来源类型、标题层级、块类型、偏移和短 snippet。
- 知识库问答在无可靠证据时由 Runtime 直接返回未找到依据，不调用模型补写。
- 向量检索暂不接入。

