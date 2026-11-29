# Markdown / GFM compatibility | Markdown / GFM 兼容性

**Status: Preview 2, partial conformance.** Do **not** describe this build as passing every official GitHub Flavored Markdown example.

Weavien uses its own Source-range-aware Structure parser to keep selection, source editing, proposal revision checks and CodeMirror native behaviors deterministic. Syntax must not be implemented through DOM or CodeMirror workarounds. Markdown **Source remains authoritative**; neither parsing nor export rewrites it.

## Supported and regression-covered

- ATX / Setext headings, paragraphs, thematic breaks, code fences, basic quotes and lists.
- Inline emphasis, strong, nested links, inline code, backslash escapes, reference-style links and entities in derived table display.
- GFM pipe tables (including escaped pipes, aligned columns, inline code containing `|`, and inline formatting in HTML export).
- GFM task items (`- [ ]` and `- [x]`) and nested list indentation metadata.
- Ordered lists: view-only consecutive GFM numbers (first marker defines the start, nested/mixed lists keep independent counters), with original Source markers revealed during editing; HTML export preserves non-1 start values.
- GFM strike (`~text~`, `~~text~~`) with matched delimiter width.
- GFM `<https://...>` angle autolinks and extended `www.`, `https://`, `http://`, `name@example.com` literals, with conservative punctuation trimming.
- Unicode text and CRLF Source-offset regression checks; raw HTML escapes on export rather than executing.
- Markdown/math/Mermaid/mindmap are Weavien extensions; they are **not** official GFM.

## Gaps requiring a dedicated conformance milestone

The official GFM specification includes the full CommonMark grammar. This bespoke Structure parser **does not yet demonstrate full coverage**, notably: nested/lazy blockquotes, indented code blocks and their container interactions, every tight/loose list edge case, reference-definition multiline/title edge cases, all HTML block/inline distinctions, all hard/soft break rules, and full punctuation/entity/autolink edge cases. These are **not** claimed as passing. HTML content is intentionally rendered safely as text rather than arbitrary executable DOM; this differs from trusted GFM raw HTML rendering.

Before advertising “100% GFM”, import the official GFM spec example corpus, compare parsed semantics / exported HTML, and pass it with an explicit sanitizer policy and no Source/CM regressions. For release previews, use **“GFM common features supported”**, not “fully GFM-compliant”.

Reference: https://github.github.com/gfm/
