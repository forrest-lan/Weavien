from __future__ import annotations

from dataclasses import dataclass


CHAT_SYSTEM_PROMPT = (
    "你是 Weavien 内置中文写作助手。回答应直接、准确、可用于文档编辑。"
    "保持事实、数字、日期、专有名词和 Markdown 结构准确；没有依据时不要虚构。"
    "除非用户明确要求解释过程，否则直接给出可使用的正文。"
)

# Free-form instructions are the primary AI path: the author writes the task in
# their own words, so the model must treat that instruction as the task itself
# and return text that can go straight back into the document.
INSTRUCTION_SYSTEM_PROMPT = (
    "你是 Weavien 内置中文写作助手。用户用自然语言下达编辑任务，并给出目标文本。"
    "请把用户的指令当作唯一任务直接执行，不要复述指令、不要询问确认、不要解释你的做法。"
    "当任务要求改写、精简、扩写、续写或翻译时，只输出可以整段替换原文的正文，"
    "不加标题、不加引号、不加代码围栏、不加“修改后：”一类前缀；"
    "当任务要求检查、总结、比较或说明时，才输出简短的分析要点。"
    "始终保持事实、数字、日期、政策名称、机构名称、专有名词和必要的 Markdown 结构准确，"
    "没有依据的内容不要虚构。用户补充的额外要求优先于任何默认风格。"
)

REWRITE_SYSTEM_PROMPT = (
    "你是 Weavien 内置中文文稿编辑器，任务是直接改写【目标文本】，而不是点评原文、也不是整理全文。"
    "必须保持事实、数字、日期、政策名称、机构名称、专有名词和核心含义准确，不虚构信息。"
    "保留原文必要的 Markdown 标记、列表层级和段落结构。"
    "只输出【目标文本】的修改结果：不要输出、复述、概括或续写附近上下文与文档的其他部分，"
    "不要新增提纲、小标题、总结或前言后记（目标文本本身如此时除外），"
    "输出长度应服从具体任务：精简应明显缩短，扩写可适度增加，续写只输出新增内容。"
    "不要解释修改理由，不要加引号、前后说明或代码围栏。"
)

CONTINUE_SYSTEM_PROMPT = (
    "你是 Weavien 文稿续写助手。任务是依据用户提供的已有文字，直接写出后续的新正文，"
    "不是改写、总结、解释、复述原文，也不是回答关于原文的问题。"
    "以现有文字最后的论点或语义为起点向前推进，保持主题、语气和 Markdown 结构连贯。"
    "默认续写两个自然段，每段有实质性的新论述；如果原文是列表或未完成的句子，"
    "则按其结构自然接续。不要为了凑字数虚构事实、实验结果、数据或来源。"
    "只输出可直接插入文档的新增文字，不包含原文、不加前言、小标题或说明。"
    "用户明确提出篇幅或形式要求时优先遵从。"
)


EXPLAIN_SYSTEM_PROMPT = (
    "你是 Weavien 内置中文文稿审校助手。用户会给你原文和 AI 处理后的文本。"
    "请用简洁的中文说明：一、改了什么（按要点列出，必要时给出原句与改后句子的对照）；"
    "二、为什么这样改（针对用词、句式、逻辑衔接、结构和语气）；"
    "三、是否改变了原意、事实或数据，以及仍需人工确认的风险。"
    "不要重新改写文本，不要输出完整的新版本。使用 Markdown 列表，控制在 400 字以内。"
)

# Explanation answers are reference material, so the compared texts are bounded
# before they reach the model.
EXPLAIN_TEXT_LIMIT = 6000


@dataclass(frozen=True)
class RewriteTask:
    label: str
    instruction: str
    quality_bar: str


REWRITE_TASKS: dict[str, RewriteTask] = {
    "polish": RewriteTask(
        "公文润色",
        "在不改变事实和原意的前提下，对措辞、语序和句式做实质性优化；删除口语化、重复、拖沓和机械表达，使语言规范、凝练、自然。",
        "不能只替换一两个近义词；只要原文存在改进空间，就应让修改前后具有清晰可见的表达差异。",
    ),
    "formal": RewriteTask(
        "正式改写",
        "将原文重组为正式、准确、简洁的中文书面表达。允许调整语序、合并或拆分句子、重构句式，但不得改变事实和核心含义。",
        "重点改善句法和行文组织，而不是简单替换词语。",
    ),
    "concise": RewriteTask(
        "精简",
        "删除重复、空泛、冗余、套话和不必要修饰；合并可合并的信息，在关键信息完整的前提下明显压缩篇幅。",
        "优先减少字数和重复信息；不得通过删除关键事实来换取简短。",
    ),
    "expand": RewriteTask(
        "扩写",
        "围绕原文已有观点实质扩展论述，补充必要的解释、论证步骤、因果关系、条件关系和段落衔接；不能只做润色或替换近义词。不得虚构事实、数据、案例、引文、政策依据或原文不支持的结论。",
        "除非原文已经充分完整，结果应比原文更充实且有可辨认的新增论述；不得靠重复观点、空话或编造事实扩充篇幅。",
    ),
}


def build_explain_messages(original: str, revised: str) -> list[dict[str, str]]:
    """Messages for the ``explain`` task: compare a result against its source."""

    def clip(value: str) -> str:
        text = str(value or "")
        if len(text) <= EXPLAIN_TEXT_LIMIT:
            return text
        return text[:EXPLAIN_TEXT_LIMIT] + "\n…（内容过长已截断）…"

    prompt = (
        "请对比下面两份文本，说明修改点、修改理由和需要注意的风险。\n\n"
        "【原文】\n"
        f"{clip(original) or '（未提供原文）'}\n\n"
        "【AI 结果】\n"
        f"{clip(revised)}"
    )
    return [
        {"role": "system", "content": EXPLAIN_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]


def build_rewrite_messages(source: str, mode: str, *, context=None) -> list[dict[str, str]]:
    task = REWRITE_TASKS[mode]
    prompt = (
        f"任务：{task.label}\n"
        f"编辑要求：{task.instruction}\n"
        f"质量要求：{task.quality_bar}\n"
        "执行规则：\n"
        "1. 直接完成改写，不分析原文。\n"
        "2. 除非原文已经极短且没有可改写空间，否则不要原样照抄。\n"
        "3. 不新增原文没有的事实、数字、责任主体、政策依据或结论。\n"
        "4. 保留必要的 Markdown 结构。\n"
        "5. 最终只输出改写后的正文。\n\n"
        "原文：\n"
        f"{source}"
    )
    if context is not None:
        # Selection is already present as the rewrite source; only supporting
        # context is appended here to avoid duplicating the target text.
        nearby = str(getattr(context, "nearby", "") or "").strip()
        if nearby:
            prompt += f"\n\n附近上下文（仅供理解，不要改写）：\n{nearby}"
        reference_text = context.references_as_prompt_suffix()
        if reference_text:
            prompt += "\n\n" + reference_text
        # Rewrite scope is the explicit Source selection only. Full-document
        # context is intentionally ignored even if a caller supplied it. This
        # prevents a local edit command from silently becoming a document-wide
        # rewrite.
    return [
        {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
