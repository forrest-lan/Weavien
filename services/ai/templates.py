from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import json
import re
import uuid
from typing import Any

from .context import AIContext
from .prompts import CHAT_SYSTEM_PROMPT, REWRITE_SYSTEM_PROMPT, CONTINUE_SYSTEM_PROMPT
from .tasks import normalize_scope, scoped_context

_VAR = re.compile(r"{{\s*(selection|nearby|document|instruction)\s*}}")


@dataclass(frozen=True)
class TemplateAction:
    name: str


@dataclass(frozen=True)
class ContextPolicy:
    with_selection: str
    without_selection: str
    include_nearby: bool


@dataclass(frozen=True)
class OutputPolicy:
    mode: str
    author_confirmation: bool = True
    proposal: bool = True


@dataclass(frozen=True)
class PromptTemplate:
    id: str
    name: str
    prompt: str
    description: str = ""
    system: str = CHAT_SYSTEM_PROMPT
    scope: str = "auto"
    use_nearby: bool = True
    result_mode: str = "reference"
    without_selection: str = ""  # Optional auto-scope override for custom continuation.
    builtin: bool = False

    @property
    def action(self) -> TemplateAction:
        return TemplateAction(self.id)

    @property
    def context_policy(self) -> ContextPolicy:
        return ContextPolicy('whole_document' if self.scope == 'document' else 'selection',
                             self.without_selection or ('preceding' if self.id == 'continue' else 'whole_document' if self.scope in {'document', 'auto'} else 'require_selection'),
                             self.use_nearby)

    @property
    def output_policy(self) -> OutputPolicy:
        return OutputPolicy(self.result_mode)

    @property
    def use_selection(self) -> bool:
        return self.scope in {"selection", "auto"}

    @property
    def use_document(self) -> bool:
        return self.scope in {"document", "auto"}

    def public_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("system", None)
        data['action'] = asdict(self.action)
        data['contextPolicy'] = asdict(self.context_policy)
        data['outputPolicy'] = asdict(self.output_policy)
        # Keep legacy flags in the public payload so older shells can still
        # understand saved templates while scope becomes the authoritative rule.
        data["use_selection"] = self.scope in {"selection", "auto"}
        data["use_document"] = self.scope in {"document", "auto"}
        return data


BUILTIN_TEMPLATES: dict[str, PromptTemplate] = {
    "official_draft": PromptTemplate(
        id="official_draft", name="公文起草", description="根据作者提供的材料形成公文草稿，不编造事实",
        builtin=True, scope="auto", use_nearby=False, result_mode="reference",
        prompt=("根据【材料】起草中文公文。文种和用途以作者要求为准，语言准确、庄重、简洁。"
                "不得杜撰机关、政策、数据、时间、责任主体或已完成的工作；缺少必要信息以[待补充]标示。"
                "保持材料中事实与工作要求，避免空话套话和自行拔高；只输出草稿，不附说明。"
                "\n作者要求：{{instruction}}\n\n【材料】\n{{selection}}{{document}}")),
    "official_expand": PromptTemplate(
        id="official_expand", name="公文扩写", description="将工作要点扩充为规范表述，不扩大事实范围",
        system=REWRITE_SYSTEM_PROMPT, builtin=True, scope="selection", use_nearby=False, result_mode="replace",
        prompt=("仅扩写【目标文本】中的工作要求或已有论述，补充合理的执行逻辑和表达衔接。"
                "不杜撰措施已落实、政策依据、责任单位、数据、时限或决定；不改变原文承诺与责任。"
                "保持原有段落与编号，不添加新章节、列表或前文内容。篇幅参考原文1.5至3倍；只输出扩写后的目标正文。"
                "{{instruction}}\n\n【目标文本】\n{{selection}}")),
    "official_continue": PromptTemplate(
        id="official_continue", name="公文续写", description="接续既有公文写出新的后文，不复述前文",
        system=CONTINUE_SYSTEM_PROMPT, builtin=True, scope="auto", use_nearby=False, result_mode="insert",
        prompt=("从【已有正文】末尾接续新的公文正文，不复述前文，不增加未经材料支持的政策、数字、职责或时限。"
                "承接原有文种、层次、语气和工作逻辑；只输出新增正文，不生成提示语。"
                "{{instruction}}\n\n【已有正文】\n{{selection}}{{document}}")),
    "official_concise": PromptTemplate(
        id="official_concise", name="公文精简", description="压缩冗余套话，保留任务、主体和关键要求",
        system=REWRITE_SYSTEM_PROMPT, builtin=True, scope="selection", use_nearby=False, result_mode="replace",
        prompt=("仅精简【目标文本】，压缩空泛套话与重复内容，保留全部政策含义、关键事项、数据、责任主体和时间节点。"
                "保持原来的结构及编号，不输出任何上下文或说明。{{instruction}}\n\n【目标文本】\n{{selection}}")),
    "official_outline": PromptTemplate(
        id="official_outline", name="公文提纲", description="按给定事项和文种组织提纲，缺失内容明确标示",
        builtin=True, scope="auto", use_nearby=False, result_mode="reference",
        prompt=("根据【材料】及作者要求拟定公文提纲。只使用明确提供的事实、事项和责任要求；"
                "不预设不存在的政策依据与工作成果。缺失的必要要素标记[待补充]；输出简洁、层次清晰的提纲。"
                "{{instruction}}\n\n【材料】\n{{selection}}{{document}}")),
    "official_polish": PromptTemplate(
        id="official_polish", name="公文润色", description="优化公文语言、句式和逻辑衔接",
        system=REWRITE_SYSTEM_PROMPT, builtin=True, scope="selection", use_nearby=False, result_mode="replace",
        prompt=("请对以下内容进行公文式润色。\n要求：\n"
                "1. 保持原意、事实、数字、政策名称和责任主体不变；\n"
                "2. 表述准确、规范、凝练，删除口语化、重复和拖沓表达；\n"
                "3. 优化句式和逻辑衔接，保留必要的 Markdown 结构；\n"
                "4. 只输出【目标文本】修改后的正文，长度相当，不新增小标题或总结。{{instruction}}\n\n目标文本：\n{{selection}}\n\n"
                "附近上下文（仅供理解，不要改写，也不要出现在输出中）：\n{{nearby}}")),
    "formal_rewrite": PromptTemplate(
        id="formal_rewrite", name="正式改写", description="改写为正式、准确的书面表达",
        system=REWRITE_SYSTEM_PROMPT, builtin=True, scope="selection", use_nearby=False, result_mode="replace",
        prompt=("将目标文本改写为正式、准确、简洁的中文书面表达。允许调整语序、合并或拆分句子，"
                "但不得改变事实和核心含义。只输出【目标文本】改写后的正文，长度相当。{{instruction}}\n\n目标文本：\n{{selection}}\n\n"
                "附近上下文（仅供理解，不要改写，也不要出现在输出中）：\n{{nearby}}")),
    "concise": PromptTemplate(
        id="concise", name="精简", description="压缩冗余表达并保留关键信息",
        system=REWRITE_SYSTEM_PROMPT, builtin=True, scope="selection", result_mode="replace", use_nearby=False,
        prompt=("精简目标文本，删除重复、空泛、套话和不必要修饰；保留关键事实、数字、主体和结论。"
                "仅针对下面【选区原文】进行精简，结果应明显短于原文。{{instruction}}\n\n【选区原文开始】\n{{selection}}\n【选区原文结束】\n\n"
                "只输出精简后的选区内容，不得包含其他段落。")),
    "expand": PromptTemplate(
        id="expand", name="扩写", description="忠实原文，适度扩展叙事或论述",
        system=REWRITE_SYSTEM_PROMPT, builtin=True, scope="selection", result_mode="replace", use_nearby=False,
        prompt=("对【目标文本】进行实质性扩写，而不是仅做润色。依据原文文体扩展：叙事补充已有场景的动作和衔接；论述补充已有观点的解释与逻辑。"
                "不得虚构事实、人物经历、引语、数据或新事件，不做额外文学评论和价值升华。"
                "仅处理目标文本，不能复述文档其他段落；保持原有段落类型，不新增章节、标题、诗歌或列表。"
                "短选区默认扩至约原长的1.5至3倍，避免无意义重复；只输出可替换目标文本的正文。{{instruction}}\n\n"
                "【目标文本开始】\n{{selection}}\n【目标文本结束】")),
    "continue": PromptTemplate(
        id="continue", name="续写", description="从选区末尾继续论述；无选区则接续光标前文",
        builtin=True, scope="auto", system=CONTINUE_SYSTEM_PROMPT,
        use_nearby=False, result_mode="insert",
        prompt=("任务：只续写下列已有正文之后的新内容，禁止复述、换句话重写、总结已有正文。\n"
                "续写要求：\n"
                "1. 从已有正文的最后一句继续展开，不要重复已有的开头或结论。\n"
                "2. 沿原文的主题、逻辑与行文风格推进，提出有内容的下一步论述。\n"
                "3. 默认写两个自然段，每段内容完整；用户另外指定长度时按用户要求。\n"
                "4. 不虚构具体实验、数据、引文及无法由原文推出的事实。\n"
                "5. 只输出新增内容（新增正文），不输出原文、点评、提示语或代码围栏。\n"
                "用户补充要求：{{instruction}}\n\n"
                "【已有正文，仅用于确定续写起点】\n{{selection}}{{document}}\n【已有正文结束，以下开始生成新内容】")),
    "summary": PromptTemplate(
        id="summary", name="总结", description="有选区总结选区，无选区总结全文",
        builtin=True, scope="auto", use_nearby=False, result_mode="reference",
        prompt=("请准确、简洁地总结以下材料，不增加材料中没有的事实。{{instruction}}\n\n"
                "选中文本：\n{{selection}}\n\n当前文档：\n{{document}}")),
    "key_points": PromptTemplate(
        id="key_points", name="提取要点", description="有选区提取选区，无选区提取全文",
        builtin=True, scope="auto", use_nearby=False, result_mode="reference",
        prompt=("从材料中提取关键要点，优先保留事实、数据、责任主体、任务、时限和结论。{{instruction}}\n\n"
                "选中文本：\n{{selection}}\n\n当前文档：\n{{document}}")),
    "document_review": PromptTemplate(
        id="document_review", name="全文校核", description="检查全文的一致性、规范性和明显风险",
        builtin=True, scope="document", use_nearby=False, result_mode="reference",
        prompt=("请对当前公文全文进行校核。重点检查：标题与正文是否一致、结构层次是否清楚、前后表述是否一致、"
                "主体/时间/数字/政策名称是否前后一致、是否存在错别字病句和标点问题、附件和落款等要素是否有明显遗漏。"
                "不要重写全文，按‘问题—位置/原句—修改建议’列出确有必要处理的问题；没有依据的问题不要臆测。"
                "{{instruction}}\n\n当前文稿：\n{{document}}")),
    "structure_review": PromptTemplate(
        id="structure_review", name="结构检查", description="检查全文层次、逻辑顺序和重复遗漏",
        builtin=True, scope="document", use_nearby=False, result_mode="reference",
        prompt=("检查当前公文的结构和逻辑。重点关注标题层级、段落顺序、论述衔接、重复内容、明显遗漏和前后照应。"
                "不要代写全文，输出简洁的结构问题清单和可执行调整建议。{{instruction}}\n\n当前文稿：\n{{document}}")),
    "proofread": PromptTemplate(
        id="proofread", name="审校纠错", description="检查并修正错别字、语病、标点和前后不一致",
        system=REWRITE_SYSTEM_PROMPT, builtin=True, scope="selection", use_nearby=False, result_mode="replace",
        prompt=("你正在执行严格的中文文稿校对，不是一般润色，也不是重新写作。\n"
                "请逐句检查【目标文本】，只在确有必要时修改，遵守以下顺序：\n"
                "1. 纠正错别字、漏字/衍字、明显的词语误用和重复字词；\n"
                "2. 修正明确的语法错误、成分残缺、搭配不当、指代不明和不通顺句子；\n"
                "3. 修正标点、数字/日期格式及标题编号等明显格式错误；\n"
                "4. 检查目标文本内部及其与附近上下文之间可确认的前后矛盾。没有充分依据时，不要擅自改动事实。\n"
                "最小修改原则：正确的句子尽量原样保留；不得为了显得修改很多而改写语气、重排段落、添加小标题、扩写内容或替换本来正确的公文套语。"
                "必须保留原有事实、数字、政策名称、机构名称、责任主体、段落顺序、列表层级和必要的 Markdown 标记。"
                "附近上下文仅用于核对指代与前后矛盾，绝不能并入输出。\n"
                "输出规则：只输出完整的【目标文本】校订稿，不要输出问题清单、修改说明、前言、结语或代码围栏；"
                "如果未发现需要修改的问题，就原样输出目标文本，不要凭空制造错误。{{instruction}}\n\n"
                "【目标文本开始】\n{{selection}}\n【目标文本结束】\n\n"
                "【附近上下文，仅供核对，不得输出】\n{{nearby}}")),
}


class PromptTemplateManager:
    """Python-owned templates; JSON stores user templates and built-in overrides."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else None
        self._custom: dict[str, PromptTemplate] = {}
        self._unparsed: list[Any] = []
        self._save_blocked = False
        self.load_issues: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not self.path or not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            self._save_blocked = True
            self.load_issues.append({
                "code": "templates_invalid_json", "severity": "error",
                "message": f"提示词模板 JSON 格式错误（第 {exc.lineno} 行），原文件已保留",
                "fallback": True,
            })
            return
        except (OSError, UnicodeError):
            self._save_blocked = True
            self.load_issues.append({
                "code": "templates_unreadable", "severity": "error",
                "message": "提示词模板文件无法读取，原文件已保留", "fallback": True,
            })
            return
        if not isinstance(raw, list):
            self._save_blocked = True
            self.load_issues.append({
                "code": "templates_invalid_type", "severity": "error",
                "message": "提示词模板配置必须是 JSON 数组，原文件已保留", "fallback": True,
            })
            return
        for index, item in enumerate(raw):
            try:
                if not isinstance(item, dict):
                    raise TypeError("template must be an object")
                template = self._from_dict(item)
                self._custom[template.id] = template
            except (TypeError, ValueError) as exc:
                self._unparsed.append(item)
                self.load_issues.append({
                    "code": "template_invalid", "severity": "error", "index": index,
                    "message": f"第 {index + 1} 个提示词模板非法：{exc}；原始条目已保留",
                    "fallback": True,
                })

    @staticmethod
    def _legacy_scope(data: dict[str, Any]) -> str:
        if str(data.get("scope") or "").strip():
            return normalize_scope(data.get("scope"))
        use_selection = bool(data.get("use_selection", True))
        use_document = bool(data.get("use_document", False))
        if use_selection and use_document:
            return "auto"
        if use_document:
            return "document"
        if use_selection:
            return "selection"
        return "auto"

    @staticmethod
    def _result_mode(value: Any) -> str:
        mode = str(value or "reference").strip().lower()
        if mode not in {"replace", "insert", "reference"}:
            raise ValueError(f"unsupported template result mode: {mode}")
        return mode

    @classmethod
    def _from_dict(cls, data: dict[str, Any]) -> PromptTemplate:
        template_id = str(data.get("id", "")).strip()
        name = str(data.get("name", "")).strip()
        prompt = str(data.get("prompt", "")).strip()
        if not name or not prompt:
            raise ValueError("template name/prompt must not be empty")
        if not template_id:
            template_id = f"custom_{uuid.uuid4().hex[:12]}"
        context_policy = data.get("contextPolicy") if isinstance(data.get("contextPolicy"), dict) else {}
        output_policy = data.get("outputPolicy") if isinstance(data.get("outputPolicy"), dict) else {}
        without_selection = str(data.get("without_selection", context_policy.get("without_selection", "")) or "").strip()
        if without_selection not in {"", "preceding"}:
            raise ValueError("unsupported no-selection context policy")
        scope = cls._legacy_scope(data)
        result_mode = cls._result_mode(data.get("result_mode") or output_policy.get("mode"))
        if without_selection == "preceding" and (scope != "auto" or result_mode != "insert"):
            raise ValueError("光标前文续写需要自动范围与插入模式")
        return PromptTemplate(
            id=template_id,
            name=name,
            prompt=prompt,
            description=str(data.get("description", "")),
            system=str(data.get("system") or (BUILTIN_TEMPLATES[template_id].system if template_id in BUILTIN_TEMPLATES else CHAT_SYSTEM_PROMPT)),
            scope=scope,
            use_nearby=bool(data.get("use_nearby", context_policy.get("include_nearby", True))),
            result_mode=result_mode,
            without_selection=without_selection,
            builtin=False,
        )

    def _save(self) -> None:
        if not self.path:
            return
        if self._save_blocked:
            raise ValueError("提示词模板配置已损坏；为保留原文件，本次拒绝覆盖")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = [asdict(t) for t in self._custom.values()] + list(self._unparsed)
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(self.path)

    def list(self) -> list[dict[str, Any]]:
        values = [self._custom.get(key, builtin) for key, builtin in BUILTIN_TEMPLATES.items()]
        values.extend(t for key, t in self._custom.items() if key not in BUILTIN_TEMPLATES)
        result = []
        for t in values:
            data = t.public_dict()
            data["builtin"] = t.id in BUILTIN_TEMPLATES
            data["customized"] = t.id in self._custom and t.id in BUILTIN_TEMPLATES
            result.append(data)
        return result

    def get(self, template_id: str) -> PromptTemplate:
        key = str(template_id or "").strip()
        template = self._custom.get(key) or BUILTIN_TEMPLATES.get(key)
        if not template:
            raise ValueError(f"Unknown prompt template: {key}")
        return template

    def save(self, data: dict[str, Any]) -> dict[str, Any]:
        template = self._from_dict(data)
        previous = self._custom.get(template.id)
        self._custom[template.id] = template
        try:
            self._save()
        except Exception:
            if previous is None:
                self._custom.pop(template.id, None)
            else:
                self._custom[template.id] = previous
            raise
        result = template.public_dict()
        result["builtin"] = template.id in BUILTIN_TEMPLATES
        result["customized"] = template.id in BUILTIN_TEMPLATES
        return result

    def delete(self, template_id: str) -> bool:
        key = str(template_id or "").strip()
        # Deleting a built-in override restores its shipped example.
        # An uncustomized built-in is never deleted.
        removed = self._custom.pop(key, None) is not None
        if removed:
            try:
                self._save()
            except Exception:
                # Reload the unchanged source so an unsuccessful persistence
                # attempt cannot diverge in-memory state from disk.
                self._custom = {}
                self._unparsed = []
                self.load_issues = []
                self._save_blocked = False
                self._load()
                raise
        return removed

    def render(
        self,
        template_id: str,
        context: AIContext | None = None,
        instruction: str = "",
        scope: str | None = None,
    ) -> list[dict[str, str]]:
        template = self.get(template_id)
        # The guard tests the scope the caller requested, not a value that may
        # already have been resolved from auto (auto -> document) upstream.
        requested = normalize_scope(scope or template.scope)
        if (template.context_policy.without_selection == 'preceding'
                and requested == 'auto'
                and not (context and context.selection.strip())):
            raise ValueError('续写需要光标前文或选区；读取全文须明确选择全文')
        resolved = scoped_context(
            context,
            scope or template.scope,
            include_nearby=template.use_nearby,
        )
        values = {
            "selection": resolved.context.selection,
            "nearby": resolved.context.nearby,
            "document": resolved.context.document,
            "instruction": str(instruction or "").strip(),
        }
        # The resolved scope is authoritative. A template written for a selection
        # must still receive the whole document when the author chose 全文 (and
        # the other way round), otherwise the scope selector would silently do
        # nothing for every built-in template.
        if resolved.resolved == "document" and values["document"]:
            if "document" not in _VAR.findall(template.prompt) and "selection" in _VAR.findall(template.prompt):
                values["selection"] = values["document"]
        elif resolved.resolved == "selection" and values["selection"]:
            if "selection" not in _VAR.findall(template.prompt) and "document" in _VAR.findall(template.prompt):
                values["document"] = values["selection"]

        prompt = _VAR.sub(lambda m: values[m.group(1)], template.prompt).strip()
        target = values["selection"] if resolved.resolved == "selection" else values["document"]
        # Last-resort guarantee: whatever the template references, the scoped
        # target text always reaches the model.
        if target and target not in prompt:
            label = "目标文本" if resolved.resolved == "selection" else "当前文稿"
            prompt += f"\n\n{label}：\n{target}"
        # Editing requests cannot silently acquire retrieval snippets.
        if template.result_mode == "reference" and resolved.context.retrieval_requested:
            reference_text = resolved.context.references_as_prompt_suffix()
            if reference_text:
                prompt += "\n\n" + reference_text
        return [{"role": "system", "content": template.system}, {"role": "user", "content": prompt}]
