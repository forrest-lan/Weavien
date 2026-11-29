# RC Clean 决策

1. 不同时修改 Editor Core，仅扩展 Metadata / Interface 和 Shell。
2. 恢复保存 Source Store 确认快照，采用临时文件 + 原子替换，不把正文放进 Settings。
3. 标题与文件名分离。候选只用于设置提示和首次保存建议，不改正文。
4. YAML 属性读取支持头部 title、单双引号与常用块标量，限前 16 KiB，不增加必装依赖。复杂 YAML 不隐式转换。
5. 续写前文通过已有 selection 请求契约提供，不修改 Proposal 范围规则；OutputPolicy 限制只插入。
6. 切换保留 AI 历史但使旧 Proposal 失效；作者可复制或重新生成后应用。
7. 审稿绑定 Source revision，修改只标记 outdated，作者主动重审。
8. 表格公式复用 Inline Unit 和 KaTeX MathML 缓存，不加 block math 或复杂单元格编辑。
9. 仅归档确认未使用代码。活动模块和被回归依赖模块保留，不凭名字删除。
