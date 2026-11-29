from __future__ import annotations

import re
from bisect import bisect_right
from typing import Any


def _cn_number_value(raw: str) -> int | None:
    digits = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if raw in digits:
        return digits[raw]
    if raw == "十":
        return 10
    if raw.startswith("十") and len(raw) == 2 and raw[1] in digits:
        return 10 + digits[raw[1]]
    if raw.endswith("十") and len(raw) == 2 and raw[0] in digits:
        return digits[raw[0]] * 10
    if len(raw) == 3 and raw[0] in digits and raw[1] == "十" and raw[2] in digits:
        return digits[raw[0]] * 10 + digits[raw[2]]
    return None


def check_document(source: str, headings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Deterministic public-document checks.

    This service never owns document state. ``source`` and Structure-derived
    ``headings`` are request data only. Fixes are conservative proposals; the
    author must explicitly apply them through the editor Interface.
    """
    text = str(source or "")
    # Match the old prefix-normalization count, including a position between
    # CR and LF. Request-local only; Source and its coordinates are untouched.
    line_starts = [match.start() + 1 for match in re.finditer(r"\r\n|\r|\n", text)]
    issues: list[dict[str, Any]] = []

    def add(
        code: str,
        level: str,
        message: str,
        start: int,
        end: int,
        suggestion: str = "",
        *,
        category: str = "text",
        replacement: str | None = None,
        locate_from: int | None = None,
        locate_to: int | None = None,
    ) -> None:
        start = max(0, min(len(text), int(start)))
        end = max(start, min(len(text), int(end)))
        lf = start if locate_from is None else max(0, min(len(text), int(locate_from)))
        lt = end if locate_to is None else max(lf, min(len(text), int(locate_to)))
        item: dict[str, Any] = {
            "code": code,
            "level": level,
            "category": category,
            "message": message,
            "from": start,
            "to": end,
            "line": bisect_right(line_starts, start) + 1,
            "suggestion": suggestion,
            "fixable": replacement is not None,
            "locateFrom": lf,
            "locateTo": lt,
        }
        if replacement is not None:
            item["fix"] = {"from": start, "to": end, "replacement": replacement}
        issues.append(item)

    # High-confidence punctuation / whitespace checks.
    for m in re.finditer(r"[，。；：！？、]{2,}", text):
        raw = m.group(0)
        replacement = raw[0] if len(set(raw)) == 1 else None
        add("duplicate-punctuation", "warning", "连续使用了多个中文标点", m.start(), m.end(), "请确认是否多输入了标点。", replacement=replacement)
    for m in re.finditer(r"[ \t]+(?=[，。；：！？、])", text):
        add("space-before-punctuation", "warning", "中文标点前存在多余空格", m.start(), m.end(), "删除标点前空格。", replacement="")
    for m in re.finditer(r"(?m)[ \t]+(?=\r?$)", text):
        add("trailing-space", "info", "行尾存在多余空格", m.start(), m.end(), "删除行尾空格。", replacement="")

    # Three or more consecutive line breaks represent redundant empty lines.
    # Keep one blank line (two breaks), and never rewrite fenced code samples.
    fenced_spans: list[tuple[int, int]] = []
    fence_start = None
    fence_mark = None
    pos = 0
    for line in text.splitlines(keepends=True):
        marker = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
        if marker:
            mark = marker.group(1)
            if fence_start is None:
                fence_start, fence_mark = pos, mark
            elif mark[0] == fence_mark[0] and len(mark) >= len(fence_mark):
                fenced_spans.append((fence_start, pos + len(line)))
                fence_start, fence_mark = None, None
        pos += len(line)
    if fence_start is not None:
        fenced_spans.append((fence_start, len(text)))
    for match in re.finditer(r"(?:\r\n|\r|\n){3,}", text):
        if any(a < match.end() and match.start() < b for a, b in fenced_spans):
            continue
        breaks = list(re.finditer(r"\r\n|\r|\n", match.group()))
        # Remove breaks after the second; source-coordinates stay exact.
        start = match.start() + breaks[2].start()
        add("redundant-blank-lines", "info", "存在多余空行", start, match.end(),
            "保留一个空行，删除其余空行。", replacement="")

    # Heading hierarchy comes from Structure/Presentation, never reparsed here.
    ordered_headings = sorted((headings or []), key=lambda item: int(item.get("from", 0)))
    previous_level: int | None = None
    for heading in ordered_headings:
        level = max(1, min(6, int(heading.get("level", 1))))
        start = int(heading.get("from", 0))
        end = int(heading.get("to", start))
        if previous_level is not None and level > previous_level + 1:
            add(
                "heading-level-jump", "error",
                f"标题层级从 {previous_level} 级直接跳到 {level} 级",
                start, end, "请检查标题层级是否缺失。",
                category="structure", locate_from=start, locate_to=end,
            )
        previous_level = level

    # Common four-level official-document numbering:
    # 一、 -> （一） -> 1. -> （1）
    outline_patterns = (
        (1, re.compile(r"^(?P<mark>(?P<num>[一二三四五六七八九十]{1,3})[、．])"), _cn_number_value),
        (2, re.compile(r"^(?P<mark>（(?P<num>[一二三四五六七八九十]{1,3})）)"), _cn_number_value),
        (3, re.compile(r"^(?P<mark>(?P<num>[1-9]\d*)[.．])"), lambda raw: int(raw)),
        (4, re.compile(r"^(?P<mark>（(?P<num>[1-9]\d*)）)"), lambda raw: int(raw)),
    )
    outline_items: list[dict[str, int]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        stripped = body.lstrip(" \t")
        indent = len(body) - len(stripped)
        for level, pattern, value_of in outline_patterns:
            match = pattern.match(stripped)
            if not match:
                continue
            value = value_of(match.group("num"))
            if value is None:
                break
            mark_from = offset + indent + match.start("mark")
            mark_to = offset + indent + match.end("mark")
            outline_items.append({"level": level, "value": int(value), "from": mark_from, "to": mark_to, "line_to": offset + len(body)})
            break
        offset += len(line)

    last_by_scope: dict[tuple[int, tuple[int, ...]], int] = {}
    path: list[int] = []
    previous_level = None
    for item in outline_items:
        level, value = item["level"], item["value"]
        start, end = item["from"], item["to"]
        locate_to = item["line_to"]
        if previous_level is not None and level > previous_level + 1:
            add("outline-level-jump", "error", f"公文序号层级从 {previous_level} 级直接跳到 {level} 级", start, end, "请检查是否缺少中间层级。", category="structure", locate_from=start, locate_to=locate_to)
        if level > 1 and len(path) < level - 1:
            add("outline-parent-missing", "error", f"{level} 级公文序号缺少上级结构", start, end, "请检查该条目所属的上级序号。", category="structure", locate_from=start, locate_to=locate_to)
        parent_path = tuple(path[: level - 1])
        scope = (level, parent_path)
        previous = last_by_scope.get(scope)
        if previous is not None and value != previous + 1:
            add("outline-number", "error", f"{level} 级序号可能不连续：上一项为 {previous}，当前为 {value}", start, end, "请检查是否漏项、重复或顺序错误。", category="structure", locate_from=start, locate_to=locate_to)
        last_by_scope[scope] = value
        if len(path) >= level:
            path = path[: level - 1]
        while len(path) < level - 1:
            path.append(0)
        path.append(value)
        previous_level = level

    for left, right, label in (("（", "）", "中文圆括号"), ("《", "》", "书名号")):
        lc, rc = text.count(left), text.count(right)
        if lc != rc:
            pos = text.find(left if lc > rc else right)
            add("unbalanced-bracket", "warning", f"{label}数量不匹配（{lc}/{rc}）", max(pos, 0), max(pos, 0) + 1, "请检查是否缺少对应符号。")

    issues.sort(key=lambda item: (int(item["from"]), 0 if item["level"] == "error" else 1))
    counts = {"error": 0, "warning": 0, "info": 0, "fixable": 0}
    for issue in issues:
        counts[issue["level"]] += 1
        if issue.get("fixable"):
            counts["fixable"] += 1
    return {"ok": True, "issues": issues, "counts": counts, "total": len(issues)}
