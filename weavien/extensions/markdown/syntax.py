"""Dependency-free syntax highlighting for fenced code.

Fenced-code syntax is Markdown syntax, so the tokenizer lives in the Markdown
Extension and serves both consumers:

* the **live editor** — Structure attaches compact token spans to the fence
  node, Presentation carries them, and the renderer declares them as decorative
  source ranges the editor backend can colour; and
* the **exporter** — `services/export` renders the same tokens into HTML spans
  and DOCX run colours, so the page and the export cannot drift apart.

The kernel ships with **no mandatory third-party Python dependency**
(`requirements.txt`), and a document must degrade to plain text rather than fail.
This module therefore implements one small, dependency-free tokenizer instead of
importing Pygments or shipping a full grammar set.

Two invariants make it safe for both consumers:

1. **Lossless.** For every line, concatenating the token texts reproduces the
   original line byte for byte. Highlighting can never alter document content.
2. **Total.** An unknown language, an empty block or malformed input produces
   plain tokens, never an exception.

Token kinds are the shared vocabulary between output formats: the editor CSS and
the export writers both map them to colours from the same list.
"""

from __future__ import annotations

from dataclasses import dataclass

TOKEN_KINDS = (
    "plain",
    "comment",
    "string",
    "number",
    "keyword",
    "literal",
    "type",
    "function",
    "operator",
    "punctuation",
    "tag",
    "attribute",
    "selector",
    "property",
    "meta",
    "inserted",
    "deleted",
)


@dataclass(frozen=True, slots=True)
class Token:
    text: str
    kind: str = "plain"


@dataclass(frozen=True, slots=True)
class LanguageProfile:
    """Scanner configuration for one language family."""

    keywords: frozenset[str] = frozenset()
    literals: frozenset[str] = frozenset()
    types: frozenset[str] = frozenset()
    line_comments: tuple[str, ...] = ()
    block_comments: tuple[tuple[str, str], ...] = ()
    quotes: tuple[str, ...] = ('"', "'")
    multiline_quotes: tuple[str, ...] = ()
    scanner: str = "code"
    case_insensitive: bool = False


PYTHON_KEYWORDS = """
and as assert async await break class continue def del elif else except finally for from global
if import in is lambda nonlocal not or pass raise return try while with yield match case
""".split()
PYTHON_LITERALS = "True False None Ellipsis NotImplemented self cls".split()

C_KEYWORDS = """
abstract as assert async await base break by case catch checked class const continue default
delegate do double dynamic else enum event explicit extern false final finally fixed float for
foreach get goto if implicit in int interface internal is lock long namespace new null object
operator out override params private protected public readonly ref return sealed set short sizeof
stackalloc static string struct switch this throw true try typeof uint ulong unchecked unsafe
ushort using var virtual void volatile when where while yield fn let mut impl trait pub crate
use mod match dyn go chan defer func map range package import func type interface struct chan
select package end function local nil then elseif repeat until and or not xor
""".split()
JS_KEYWORDS = """
as async await break case catch class const continue debugger default delete do else export
extends finally for from function get if implements import in instanceof interface let new of
package private protected public return set static super switch this throw try typeof var void
while with yield enum type declare namespace abstract readonly satisfies keyof infer asserts
""".split()
JS_LITERALS = "true false null undefined NaN Infinity this super arguments globalThis".split()
SHELL_KEYWORDS = """
if then else elif fi for while until do done case esac function in select time coproc return
local export declare readonly unset shift exit break continue source alias eval exec trap
""".split()
SQL_KEYWORDS = """
select from where group by having order limit offset insert into values update set delete create
table view index drop alter add column primary key foreign references join inner left right full
outer cross on as and or not null is in between like distinct union all exists case when then
else end asc desc with returning conflict do nothing default constraint unique check cascade
""".split()
YAML_KEYWORDS = "true false null yes no on off".split()


def _frozenset(words: str | list[str], *, lower: bool = False) -> frozenset[str]:
    items = words.split() if isinstance(words, str) else list(words)
    return frozenset(word.lower() if lower else word for word in items)


_CODE = LanguageProfile(
    keywords=_frozenset(C_KEYWORDS),
    literals=_frozenset("true false null nil none nil undefined".split()),
    types=_frozenset(
        "bool boolean byte char decimal double float int long short string void object list dict "
        "set tuple error any unknown never".split()
    ),
    line_comments=("//",),
    block_comments=(("/*", "*/"),),
    quotes=('"', "'", "`"),
)

_PROFILES: dict[str, LanguageProfile] = {
    "python": LanguageProfile(
        keywords=_frozenset(PYTHON_KEYWORDS),
        literals=_frozenset(PYTHON_LITERALS),
        line_comments=("#",),
        quotes=('"', "'"),
        multiline_quotes=('"""', "'''"),
    ),
    "javascript": LanguageProfile(
        keywords=_frozenset(JS_KEYWORDS),
        literals=_frozenset(JS_LITERALS),
        types=_frozenset("Array Object Promise Map Set Symbol BigInt Date RegExp Error Boolean Number String".split()),
        line_comments=("//",),
        block_comments=(("/*", "*/"),),
        quotes=('"', "'", "`"),
        multiline_quotes=("`",),
    ),
    "json": LanguageProfile(
        keywords=frozenset(),
        literals=_frozenset("true false null".split()),
        line_comments=("//",),
        quotes=('"',),
    ),
    "markup": LanguageProfile(scanner="markup"),
    "css": LanguageProfile(
        keywords=frozenset(),
        line_comments=(),
        block_comments=(("/*", "*/"),),
        quotes=('"', "'"),
        scanner="css",
    ),
    "shell": LanguageProfile(
        keywords=_frozenset(SHELL_KEYWORDS),
        line_comments=("#",),
        quotes=('"', "'"),
        multiline_quotes=("'",),
    ),
    "sql": LanguageProfile(
        keywords=_frozenset(word.lower() for word in SQL_KEYWORDS),
        literals=_frozenset("null true false".split()),
        line_comments=("--",),
        block_comments=(("/*", "*/"),),
        quotes=("'", '"'),
        case_insensitive=True,
    ),
    "yaml": LanguageProfile(
        keywords=frozenset(),
        literals=_frozenset(YAML_KEYWORDS),
        line_comments=("#",),
        quotes=('"', "'"),
        scanner="yaml",
    ),
    "diff": LanguageProfile(scanner="diff"),
    "mermaid": LanguageProfile(scanner="mermaid"),
}

_ALIASES = {
    "": "plain",
    "text": "plain",
    "txt": "plain",
    "plain": "plain",
    "plaintext": "plain",
    "py": "python",
    "python3": "python",
    "python": "python",
    "js": "javascript",
    "jsx": "javascript",
    "mjs": "javascript",
    "cjs": "javascript",
    "ts": "javascript",
    "tsx": "javascript",
    "typescript": "javascript",
    "javascript": "javascript",
    "node": "javascript",
    "json": "json",
    "jsonc": "json",
    "json5": "json",
    "html": "markup",
    "htm": "markup",
    "xml": "markup",
    "svg": "markup",
    "vue": "markup",
    "svelte": "markup",
    "markup": "markup",
    "css": "css",
    "scss": "css",
    "sass": "css",
    "less": "css",
    "sh": "shell",
    "bash": "shell",
    "zsh": "shell",
    "shell": "shell",
    "console": "shell",
    "shell-session": "shell",
    "bat": "shell",
    "cmd": "shell",
    "powershell": "shell",
    "ps1": "shell",
    "sql": "sql",
    "mysql": "sql",
    "postgres": "sql",
    "postgresql": "sql",
    "sqlite": "sql",
    "yaml": "yaml",
    "yml": "yaml",
    "toml": "yaml",
    "ini": "yaml",
    "diff": "diff",
    "patch": "diff",
    "c": "c",
    "h": "c",
    "cpp": "c",
    "c++": "c",
    "cc": "c",
    "hpp": "c",
    "csharp": "c",
    "cs": "c",
    "java": "c",
    "kotlin": "c",
    "kt": "c",
    "go": "c",
    "golang": "c",
    "rust": "c",
    "rs": "c",
    "php": "c",
    "swift": "c",
    "dart": "c",
    "scala": "c",
    "groovy": "c",
    "objc": "c",
    "objective-c": "c",
    "protobuf": "c",
    "proto": "c",
    "graphql": "c",
    "gql": "c",
    "mermaid": "mermaid",
    "math": "plain",
    "tex": "plain",
    "latex": "plain",
}
_PROFILES["c"] = _CODE

_OPERATORS = set("+-*/%=<>!&|^~?:")
_PUNCTUATION = set("()[]{}.,;@#\\")
_IDENT_START = set("_$")


def resolve_language(language: str | None) -> LanguageProfile | None:
    """Resolve a fence info string (`python`, `js title=…`) to a profile."""

    key = str(language or "").strip().split()
    head = key[0].lower().lstrip("{.") if key else ""
    if head.startswith("language-"):
        head = head[len("language-"):]
    name = _ALIASES.get(head, "plain")
    if name == "plain":
        return None
    return _PROFILES[name]


def highlight(code: str, language: str = "") -> tuple[tuple[Token, ...], ...]:
    """Tokenize `code` into one tuple of tokens per source line."""

    text = str(code if code is not None else "")
    profile = resolve_language(language)
    if profile is None:
        return tuple((Token(line, "plain"),) if line else () for line in text.split("\n"))
    scanner = profile.scanner
    if scanner == "markup":
        return _scan_markup(text)
    if scanner == "css":
        return _scan_css(text, profile)
    if scanner == "diff":
        return _scan_diff(text)
    if scanner == "yaml":
        return _scan_yaml(text, profile)
    if scanner == "mermaid":
        return _scan_mermaid(text, profile)
    return _scan_code(text, profile)


def plain_text(lines: tuple[tuple[Token, ...], ...]) -> str:
    return "\n".join("".join(token.text for token in line) for line in lines)


# --------------------------------------------------------------------------- code


def _scan_code(code: str, profile: LanguageProfile) -> tuple[tuple[Token, ...], ...]:
    out: list[tuple[Token, ...]] = []
    block_end: str | None = None
    quote_end: str | None = None

    for line in code.split("\n"):
        tokens: list[Token] = []
        index = 0
        size = len(line)

        while index < size:
            if block_end is not None:
                close = line.find(block_end, index)
                if close < 0:
                    tokens.append(Token(line[index:], "comment"))
                    index = size
                else:
                    stop = close + len(block_end)
                    tokens.append(Token(line[index:stop], "comment"))
                    index = stop
                    block_end = None
                continue

            if quote_end is not None:
                close = line.find(quote_end, index)
                if close < 0:
                    tokens.append(Token(line[index:], "string"))
                    index = size
                else:
                    stop = close + len(quote_end)
                    tokens.append(Token(line[index:stop], "string"))
                    index = stop
                    quote_end = None
                continue

            char = line[index]

            if char.isspace():
                stop = index
                while stop < size and line[stop].isspace():
                    stop += 1
                tokens.append(Token(line[index:stop]))
                index = stop
                continue

            matched = False
            for start, end in profile.block_comments:
                if line.startswith(start, index):
                    close = line.find(end, index + len(start))
                    if close < 0:
                        tokens.append(Token(line[index:], "comment"))
                        block_end = end
                        index = size
                    else:
                        stop = close + len(end)
                        tokens.append(Token(line[index:stop], "comment"))
                        index = stop
                    matched = True
                    break
            if matched:
                continue

            for prefix in profile.line_comments:
                if line.startswith(prefix, index):
                    tokens.append(Token(line[index:], "comment"))
                    index = size
                    matched = True
                    break
            if matched:
                continue

            span = _string_span(line, index, profile)
            if span is not None:
                stop, pending = span
                tokens.append(Token(line[index:stop], "string"))
                quote_end = pending
                index = stop
                continue

            if char.isdigit():
                stop = index + 1
                while stop < size and (line[stop].isalnum() or line[stop] in "._"):
                    stop += 1
                tokens.append(Token(line[index:stop], "number"))
                index = stop
                continue

            if char.isalpha() or char in _IDENT_START or ord(char) > 0x7F:
                stop = index + 1
                while stop < size:
                    nxt = line[stop]
                    if nxt.isalnum() or nxt in _IDENT_START or ord(nxt) > 0x7F:
                        stop += 1
                    else:
                        break
                word = line[index:stop]
                tokens.append(Token(word, _word_kind(word, line, stop, profile)))
                index = stop
                continue

            if char in _OPERATORS:
                stop = index + 1
                while stop < size and line[stop] in _OPERATORS:
                    stop += 1
                tokens.append(Token(line[index:stop], "operator"))
                index = stop
                continue

            if char in _PUNCTUATION:
                tokens.append(Token(char, "punctuation"))
                index += 1
                continue

            tokens.append(Token(char))
            index += 1

        out.append(tuple(tokens))
    return tuple(out)


def _word_kind(word: str, line: str, stop: int, profile: LanguageProfile) -> str:
    probe = word.lower() if profile.case_insensitive else word
    if probe in profile.literals or word in profile.literals:
        return "literal"
    if probe in profile.keywords:
        return "keyword"
    if word in profile.types:
        return "type"
    index = stop
    while index < len(line) and line[index] == " ":
        index += 1
    if index < len(line) and line[index] == "(":
        return "function"
    if word.isupper() and len(word) > 1:
        return "type"
    if word[:1].isupper():
        return "type"
    return "plain"


def _string_span(line: str, index: int, profile: LanguageProfile) -> tuple[int, str | None] | None:
    for quote in profile.multiline_quotes:
        if line.startswith(quote, index):
            close = line.find(quote, index + len(quote))
            if close < 0:
                return len(line), quote
            return close + len(quote), None
    for quote in profile.quotes:
        if line.startswith(quote, index):
            cursor = index + len(quote)
            while cursor < len(line):
                char = line[cursor]
                if char == "\\":
                    cursor += 2
                    continue
                if line.startswith(quote, cursor):
                    return cursor + len(quote), None
                cursor += 1
            return len(line), None
    return None


# ------------------------------------------------------------------------- markup


def _scan_markup(code: str) -> tuple[tuple[Token, ...], ...]:
    out: list[tuple[Token, ...]] = []
    in_comment = False
    for line in code.split("\n"):
        tokens: list[Token] = []
        index = 0
        size = len(line)
        while index < size:
            if in_comment:
                close = line.find("-->", index)
                if close < 0:
                    tokens.append(Token(line[index:], "comment"))
                    index = size
                else:
                    stop = close + 3
                    tokens.append(Token(line[index:stop], "comment"))
                    index = stop
                    in_comment = False
                continue
            if line.startswith("<!--", index):
                close = line.find("-->", index + 4)
                if close < 0:
                    tokens.append(Token(line[index:], "comment"))
                    in_comment = True
                    index = size
                else:
                    stop = close + 3
                    tokens.append(Token(line[index:stop], "comment"))
                    index = stop
                continue
            if line.startswith("<!", index) or line.startswith("<?", index):
                close = line.find(">", index)
                stop = size if close < 0 else close + 1
                tokens.append(Token(line[index:stop], "meta"))
                index = stop
                continue
            char = line[index]
            if char == "<":
                close = line.find(">", index)
                if close < 0:
                    tokens.append(Token(line[index:], "punctuation"))
                    index = size
                    continue
                tokens.extend(_markup_tag(line[index:close + 1]))
                index = close + 1
                continue
            if char.isspace():
                stop = index
                while stop < size and line[stop].isspace():
                    stop += 1
                tokens.append(Token(line[index:stop]))
                index = stop
                continue
            stop = index
            while stop < size and line[stop] not in "<":
                stop += 1
            tokens.append(Token(line[index:stop], "plain"))
            index = stop
        out.append(tuple(tokens))
    return tuple(out)


def _markup_tag(fragment: str) -> list[Token]:
    tokens: list[Token] = [Token("<", "punctuation")]
    body = fragment[1:-1] if fragment.endswith(">") else fragment[1:]
    closing = fragment.endswith(">")
    index = 0
    size = len(body)
    while index < size:
        char = body[index]
        if char.isspace():
            stop = index
            while stop < size and body[stop].isspace():
                stop += 1
            tokens.append(Token(body[index:stop]))
            index = stop
            continue
        if char in "\"'":
            stop = body.find(char, index + 1)
            stop = size if stop < 0 else stop + 1
            tokens.append(Token(body[index:stop], "attribute"))
            index = stop
            continue
        if char in "/=":
            tokens.append(Token(char, "operator" if char == "=" else "punctuation"))
            index += 1
            continue
        stop = index
        while stop < size and not body[stop].isspace() and body[stop] not in "/=\"'":
            stop += 1
        word = body[index:stop]
        kind = "tag" if not tokens or tokens[-1].text in ("<", "/") else "attribute"
        if closing and index == 0:
            kind = "tag"
        tokens.append(Token(word, kind))
        index = stop
    if fragment.endswith(">"):
        tokens.append(Token(">", "punctuation"))
    return tokens


# ---------------------------------------------------------------------------- css


def _scan_css(code: str, profile: LanguageProfile) -> tuple[tuple[Token, ...], ...]:
    out: list[tuple[Token, ...]] = []
    in_comment = False
    for line in code.split("\n"):
        tokens: list[Token] = []
        index = 0
        size = len(line)
        while index < size:
            if in_comment:
                close = line.find("*/", index)
                if close < 0:
                    tokens.append(Token(line[index:], "comment"))
                    index = size
                else:
                    stop = close + 2
                    tokens.append(Token(line[index:stop], "comment"))
                    index = stop
                    in_comment = False
                continue
            if line.startswith("/*", index):
                close = line.find("*/", index + 2)
                if close < 0:
                    tokens.append(Token(line[index:], "comment"))
                    in_comment = True
                    index = size
                else:
                    stop = close + 2
                    tokens.append(Token(line[index:stop], "comment"))
                    index = stop
                continue
            char = line[index]
            if char in "\"'":
                stop = index + 1
                while stop < size:
                    if line[stop] == "\\":
                        stop += 2
                        continue
                    if line[stop] == char:
                        stop += 1
                        break
                    stop += 1
                tokens.append(Token(line[index:stop], "string"))
                index = stop
                continue
            if char == "@":
                stop = index + 1
                while stop < size and (line[stop].isalnum() or line[stop] in "-_"):
                    stop += 1
                tokens.append(Token(line[index:stop], "keyword"))
                index = stop
                continue
            if char == "#":
                stop = index + 1
                while stop < size and (line[stop].isalnum() or line[stop] in "-_"):
                    stop += 1
                tokens.append(Token(line[index:stop], "number"))
                index = stop
                continue
            if char.isdigit() or (char == "." and index + 1 < size and line[index + 1].isdigit()):
                stop = index + 1
                while stop < size and (line[stop].isalnum() or line[stop] in ".%"):
                    stop += 1
                tokens.append(Token(line[index:stop], "number"))
                index = stop
                continue
            if char.isalpha() or char in "-_.":
                # ``.`` alone (e.g. ``.cls`` or a stray dot) is part of the word
                # being read, but it is not accepted by the continuation test
                # below, so the scan must start one character in. Starting at
                # ``index`` would append an empty token and never advance.
                stop = index + 1
                while stop < size and (line[stop].isalnum() or line[stop] in "-_"):
                    stop += 1
                word = line[index:stop]
                cursor = stop
                while cursor < size and line[cursor] == " ":
                    cursor += 1
                if cursor < size and line[cursor] == ":":
                    tokens.append(Token(word, "property"))
                elif size and "{" in line and ":" not in line[:index]:
                    tokens.append(Token(word, "selector"))
                else:
                    tokens.append(Token(word, "selector" if line.rstrip().endswith("{") else "plain"))
                index = stop
                continue
            if char.isspace():
                stop = index
                while stop < size and line[stop].isspace():
                    stop += 1
                tokens.append(Token(line[index:stop]))
                index = stop
                continue
            kind = "punctuation" if char in "{}();," else "operator"
            tokens.append(Token(char, kind))
            index += 1
        out.append(tuple(tokens))
    return tuple(out)


# --------------------------------------------------------------------------- yaml


def _scan_yaml(code: str, profile: LanguageProfile) -> tuple[tuple[Token, ...], ...]:
    out: list[tuple[Token, ...]] = []
    for line in code.split("\n"):
        stripped = line.strip()
        if not stripped:
            out.append(())
            continue
        if stripped.startswith("#"):
            out.append((Token(line, "comment"),))
            continue
        indent = line[: len(line) - len(line.lstrip())]
        rest = line[len(indent):]
        tokens: list[Token] = []
        if indent:
            tokens.append(Token(indent))
        if rest.startswith("- "):
            tokens.append(Token("- ", "punctuation"))
            rest = rest[2:]
        separator = rest.find(":")
        if 0 <= separator and (separator + 1 >= len(rest) or rest[separator + 1] in " \t"):
            key = rest[: separator + 1]
            tokens.append(Token(key, "property"))
            tail = rest[separator + 1:]
            if tail:
                comment = tail.find(" #")
                body = tail if comment < 0 else tail[:comment]
                if body.strip():
                    kind = "number" if body.strip().replace(".", "", 1).isdigit() else "string"
                    if body.strip().lower() in profile.literals:
                        kind = "literal"
                    tokens.append(Token(body, kind))
                if comment >= 0:
                    tokens.append(Token(tail[comment:], "comment"))
        else:
            comment = rest.find(" #")
            body = rest if comment < 0 else rest[:comment]
            tokens.append(Token(body, "string" if body.strip() else "plain"))
            if comment >= 0:
                tokens.append(Token(rest[comment:], "comment"))
        out.append(tuple(tokens))
    return tuple(out)


# ------------------------------------------------------------------------ mermaid


# Diagram statements and the sub-keywords that carry structure. Node ids and
# free text deliberately stay uncoloured: a diagram is already busy enough.
_MERMAID_KEYWORDS = frozenset(
    """
    flowchart graph sequenceDiagram classDiagram stateDiagram stateDiagram-v2 erDiagram gantt pie
    journey mindmap timeline quadrantChart gitGraph block-beta architecture-beta requirementDiagram
    C4Context C4Container C4Component C4Dynamic C4Deployment sankey-beta xychart-beta packet-beta
    subgraph end direction classDef class style linkStyle click callback call href
    participant actor note loop alt else opt par and rect box critical break activate deactivate
    title section dateFormat axisFormat excludes today until autonumber accTitle accDescr
    over of as state as_state
    """.split()
)
_MERMAID_DIRECTIONS = frozenset({"TD", "TB", "BT", "RL", "LR", "v", ">"})
# Longest first so `-->` is never split into `--` and `>`.
_MERMAID_ARROWS = (
    "<-->", "x--x", "o--o", "<==>", "-->>", "<<--", "->>", "<<-", "-.->", "-.-", "==>", "===",
    "-->", "---", "--x", "--o", "~~~", "->", "<-", "==", "--", "-.", "..", "|>", "<|",
)


def _scan_mermaid(code: str, profile: LanguageProfile) -> tuple[tuple[Token, ...], ...]:
    out: list[tuple[Token, ...]] = []
    for line in code.split("\n"):
        out.append(_scan_mermaid_line(line, profile))
    return tuple(out)


def _scan_mermaid_line(line: str, profile: LanguageProfile) -> tuple[Token, ...]:
    tokens: list[Token] = []
    index = 0
    size = len(line)

    def flush(text: str, kind: str = "plain") -> None:
        if text:
            tokens.append(Token(text, kind))

    while index < size:
        if line.startswith("%%", index):
            flush(line[index:], "comment")
            break

        arrow = next((item for item in _MERMAID_ARROWS if line.startswith(item, index)), None)
        if arrow is not None:
            flush(arrow, "operator")
            index += len(arrow)
            continue

        char = line[index]
        if char == "|":
            close = line.find("|", index + 1)
            stop = size if close < 0 else close + 1
            flush(line[index:stop], "string")
            index = stop
            continue
        if char in "\"'":
            close = line.find(char, index + 1)
            stop = size if close < 0 else close + 1
            flush(line[index:stop], "string")
            index = stop
            continue
        if char in "[]{}()<>;:,":
            flush(char, "punctuation")
            index += 1
            continue
        if char == "&":
            flush(char, "operator")
            index += 1
            continue
        if char.isspace():
            stop = index
            while stop < size and line[stop].isspace():
                stop += 1
            flush(line[index:stop])
            index = stop
            continue
        if char.isdigit():
            stop = index + 1
            while stop < size and (line[stop].isdigit() or line[stop] in ".-"):
                stop += 1
            flush(line[index:stop], "number")
            index = stop
            continue

        stop = index
        while stop < size:
            candidate = line[stop]
            if candidate.isspace() or candidate in "[]{}()<>;:,|\"'&%":
                break
            if any(line.startswith(item, stop) for item in _MERMAID_ARROWS):
                break
            stop += 1
        if stop == index:  # never stall on an unexpected character
            stop = index + 1
        word = line[index:stop]
        if word in _MERMAID_KEYWORDS:
            flush(word, "keyword")
        elif word in _MERMAID_DIRECTIONS:
            flush(word, "type")
        else:
            flush(word)
        index = stop

    return tuple(tokens)


# --------------------------------------------------------------------------- diff


def _scan_diff(code: str) -> tuple[tuple[Token, ...], ...]:
    out: list[tuple[Token, ...]] = []
    for line in code.split("\n"):
        if line.startswith("+++") or line.startswith("---"):
            out.append((Token(line, "meta"),))
        elif line.startswith("+"):
            out.append((Token(line, "inserted"),))
        elif line.startswith("-"):
            out.append((Token(line, "deleted"),))
        elif line.startswith("@@"):
            out.append((Token(line, "meta"),))
        else:
            out.append((Token(line, "plain"),) if line else ())
    return tuple(out)


# ------------------------------------------------------------------- editor view


# A live editor re-sends the whole structure projection on every commit and needs
# a bounded payload; a huge fence degrades to uncoloured text instead.
MAX_HIGHLIGHT_CHARS = 20000
MAX_HIGHLIGHT_TOKENS = 1500


def code_tokens(code: str, language: str = "") -> tuple[list[str], list[list[int]]]:
    """Compact coloured spans for one fenced block.

    Returns ``(kinds, spans)`` where `kinds` is the small colour vocabulary this
    block actually uses and each span is ``[offset, length, kind_index]`` — an
    index, not a string, because this travels with every live projection. Offsets
    are relative to `code`; plain text stays unencoded and touching spans of the
    same kind are merged.

    The result is ``([], [])`` for an unknown language, an empty block, or a
    block that exceeds the declared budget, which callers treat as "render
    uncoloured".
    """

    text = str(code if code is not None else "")
    if not text or len(text) > MAX_HIGHLIGHT_CHARS:
        return [], []
    kinds: list[str] = []
    indices: dict[str, int] = {}
    spans: list[list[int]] = []
    offset = 0
    for line in highlight(text, language):
        for token in line:
            if token.kind != "plain" and token.text:
                length = len(token.text)
                index = indices.get(token.kind)
                if index is None:
                    index = len(kinds)
                    indices[token.kind] = index
                    kinds.append(token.kind)
                previous = spans[-1] if spans else None
                if previous is not None and previous[2] == index and previous[0] + previous[1] == offset:
                    previous[1] += length
                elif len(spans) >= MAX_HIGHLIGHT_TOKENS:
                    return [], []
                else:
                    spans.append([offset, length, index])
            offset += len(token.text)
        offset += 1  # the line separator consumed by the split
    return kinds, spans


