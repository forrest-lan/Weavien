# Weavien v0.7 · 综合回归样例

> Source owns durable fact；Structure owns semantics；Presentation owns transient representation；Interface owns interaction / I/O。

这份启动文档同时作为日常回归样例。它故意覆盖常见 Markdown 与当前高风险 Unit，便于一打开就发现真实回归，而不是被样例缺失误导。

## 1. Inline

普通文本，**粗体**，*斜体*，~~删除线~~，`inline code`，以及 [Weavien link](https://example.com)。

行内公式：$E=mc^2$；相邻公式：$a$$b$。

脚注引用[^unit] 与自动链接 <https://example.com>。

## 2. Task / List / Quote

- [x] Source：唯一持久事实
- [x] Structure / Unit：拥有语义
- [x] Presentation：只拥有瞬时表现
- [ ] Interface：只处理交互与外部 I/O
  - [x] 嵌套任务也要保持准确 source range

> 普通引用保持源码可见。

> [!NOTE] 架构硬规则
> 视觉修复不得接管 CodeMirror 原生 selection、focus、scroll、measure、viewport 或 DOM lifecycle。

---

## 3. Math

块公式仍然是 semantic block，但通过 UNIT replacement 表现，不等同于 CodeMirror `block:true`：

$$\int_0^1 x^2\,dx = \frac{1}{3}$$

## 4. Image

下面第一张是**文档相对路径本地图片**，必须通过 LocalResourceGateway 转成瞬时 `/resource/...` URI；Markdown source 本身绝不能被改写：

![Local Weavien Image](public/weavien-image-demo.svg "relative local image")

下面第二张是同源 public 路径，用来和本地相对路径做对照：

![Public Weavien Image](/public/weavien-image-demo.svg "public image")

## 5. Table

| 层 | 权限 | 约束 |
|:---|:---:|---:|
| Source | durable fact | authoritative |
| Structure | semantics | no UI authority |
| Presentation | transient view | no editor authority |
| Interface | interaction / I/O | no semantic ownership |

## 6. Code / Mermaid

```python
def source_first(text: str) -> str:
    return text
```

```mermaid
graph LR
    S[Source] --> U[Structure / Unit]
    U --> P[Presentation]
    P --> I[Interface]
```

## 7. Mindmap TempView

```mindmap
# Weavien
## Source First
- 文本承载事实
- Structure 拥有语义
## Hard Boundaries
- Presentation 只做投影
- CodeMirror 原生行为优先
```

## 8. Footnote definitions

[^unit]: Unit 可以有不同表现，但 pipeline 不能分叉成第二套文档模型。

最后一段用于长段落、连续点击、选区、滚动和 viewport 回归。Weavien 的目标不是通过越来越多的特殊修补获得视觉效果，而是在稳定边界下持续增加能力；如果一个表现层修复需要牺牲 CodeMirror 原生选择、焦点、滚动、测量或生命周期行为，那么这个修复在架构上就是失败的。
