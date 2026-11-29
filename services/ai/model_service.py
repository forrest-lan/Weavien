from __future__ import annotations

from pathlib import Path
import json
from typing import Any

from .context import AIContext
from .providers import ProviderRegistry, build_local_provider
from .providers.external import build_openai_compatible_provider
from .cloud_secrets import load_key, save_key
from .prompts import (
    CHAT_SYSTEM_PROMPT,
    INSTRUCTION_SYSTEM_PROMPT,
    REWRITE_SYSTEM_PROMPT,
    build_explain_messages,
    build_rewrite_messages,
)
from .templates import PromptTemplateManager
from .tasks import resolve_scope, scoped_context


class AIService:
    """Provider-neutral AI facade used by the desktop runtime.

    Task semantics, prompts and model parameters belong to Python.  UI plugins
    only supply user intent/text and render the returned stream.
    """

    DEFAULT_CONFIG = {
        "provider": "llama.cpp",
        "model_path": "",
        "api_base_url": "https://api.openai.com/v1",
        "api_model": "",
        "api_timeout": 90,
        "n_ctx": 8192,
        "temperature": 0.3,
        "rewrite_temperature": 0.45,
        "max_tokens": 2048,
        "n_gpu_layers": -1,
        "n_threads": None,
    }

    def __init__(self, config_path: Path | str | None = None, *, provider_registry: ProviderRegistry | None = None):
        self.config_path = Path(config_path) if config_path else None
        self.config_diagnostics: list[dict[str, Any]] = []
        self.providers = provider_registry or ProviderRegistry()
        if provider_registry is None:
            self.providers.register("llama.cpp", build_local_provider)
            self.providers.register("openai-compatible", build_openai_compatible_provider)
        self._key_path = self.config_path.with_name("ai_cloud_key.dpapi") if self.config_path else None
        self._session_key = ""
        self.config = self._load_config()
        self.provider = self._build_provider()
        templates_path = self.config_path.with_name("ai_templates.json") if self.config_path else None
        self.templates = PromptTemplateManager(templates_path)

    def _load_config(self) -> dict[str, Any]:
        defaults = dict(self.DEFAULT_CONFIG)
        if self.config_path is None:
            return defaults
        if not self.config_path.exists():
            self.config_diagnostics.append({
                "code": "config_missing", "severity": "info",
                "message": "AI 配置文件不存在，已使用默认配置", "fallback": True,
            })
            return defaults
        try:
            loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            self.config_diagnostics.append({
                "code": "config_invalid_json", "severity": "error",
                "message": f"AI 配置 JSON 格式错误（第 {exc.lineno} 行），原文件已保留并使用默认配置",
                "fallback": True,
            })
            return defaults
        except (OSError, UnicodeError):
            self.config_diagnostics.append({
                "code": "config_unreadable", "severity": "error",
                "message": "AI 配置文件无法读取，原文件已保留并使用默认配置", "fallback": True,
            })
            return defaults
        if not isinstance(loaded, dict):
            self.config_diagnostics.append({
                "code": "config_invalid_type", "severity": "error",
                "message": "AI 配置必须是 JSON 对象，原文件已保留并使用默认配置", "fallback": True,
            })
            return defaults
        schema_version = loaded.get("schema_version")
        if schema_version not in (None, 1):
            self.config_diagnostics.append({
                "code": "config_version_unsupported", "severity": "error",
                "message": "AI 配置版本不兼容，原文件已保留并使用默认配置", "fallback": True,
            })
            return defaults
        try:
            normalized = self._normalize_config(loaded, defaults)
            if str(normalized.get("provider") or "").lower() not in self.providers.ids():
                raise ValueError("unsupported provider")
            return normalized
        except (TypeError, ValueError, OverflowError) as exc:
            self.config_diagnostics.append({
                "code": "config_invalid_field", "severity": "error",
                "message": f"AI 配置字段非法：{exc}；原文件已保留并使用默认配置",
                "fallback": True,
            })
            return defaults

    def _build_provider(self):
        return self.providers.create(str(self.config.get("provider", "llama.cpp")), self._provider_config(self.config))

    def _provider_config(self, config, *, api_key=None):
        data = dict(config)
        if config.get("provider") == "openai-compatible":
            data["_api_key"] = api_key if api_key is not None else (self._session_key or (load_key(self._key_path) if self._key_path else __import__("os").environ.get("WEAVIEN_CLOUD_API_KEY", "")))
        return data

    @property
    def engine(self):
        """Compatibility view for callers that inspect the legacy local engine."""
        return getattr(self.provider, "engine", None)

    CONFIG_KEYS = (
        "provider",
        "model_path",
        "api_base_url",
        "api_model",
        "api_timeout",
        "n_ctx",
        "temperature",
        "max_tokens",
        "n_gpu_layers",
        "rewrite_temperature",
        "n_threads",
    )

    def config_snapshot(self) -> dict[str, Any]:
        """Return the persisted local-model settings plus runtime status.

        Model configuration is a Runtime concern.  GUI code may edit this
        snapshot through the bridge, but never owns the llama.cpp engine.
        """
        data = {**self.DEFAULT_CONFIG,
                **{key: self.config[key] for key in self.CONFIG_KEYS if key in self.config}}
        return {
            "ok": True, "config": data, "defaults": dict(self.DEFAULT_CONFIG), "status": self.status(),
            "diagnostics": [*self.config_diagnostics, *getattr(self.templates, "load_issues", ())],
            "hasApiKey": bool(self._session_key or (load_key(self._key_path) if self._key_path else __import__("os").environ.get("WEAVIEN_CLOUD_API_KEY", ""))),
        }

    @staticmethod
    def _normalize_config(values: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
        next_config = dict(current)
        if "provider" in values:
            provider = str(values.get("provider") or "llama.cpp").strip().lower()
            if not provider:
                raise ValueError("provider must not be empty")
            next_config["provider"] = provider
        if "model_path" in values:
            next_config["model_path"] = str(values.get("model_path") or "").strip()
        if "api_model" in values:
            next_config["api_model"] = str(values.get("api_model") or "").strip()[:200]
        if "api_base_url" in values:
            next_config["api_base_url"] = str(values.get("api_base_url") or "").strip()
        if "api_timeout" in values:
            timeout = int(values["api_timeout"])
            if not 5 <= timeout <= 600:
                raise ValueError("api_timeout must be 5..600")
            next_config["api_timeout"] = timeout

        def integer(name: str, *, minimum: int | None = None, allow_none: bool = False):
            if name not in values:
                return
            raw = values.get(name)
            if allow_none and (raw is None or str(raw).strip() == ""):
                next_config[name] = None
                return
            value = int(raw)
            if minimum is not None and value < minimum:
                raise ValueError(f"{name} must be >= {minimum}")
            next_config[name] = value

        def number(name: str, *, minimum: float | None = None, maximum: float | None = None):
            if name not in values:
                return
            value = float(values.get(name))
            if minimum is not None and value < minimum:
                raise ValueError(f"{name} must be >= {minimum}")
            if maximum is not None and value > maximum:
                raise ValueError(f"{name} must be <= {maximum}")
            next_config[name] = value

        integer("n_ctx", minimum=512)
        integer("max_tokens", minimum=1)
        integer("n_gpu_layers")
        integer("n_threads", minimum=1, allow_none=True)
        number("temperature", minimum=0.0, maximum=2.0)
        number("rewrite_temperature", minimum=0.0, maximum=2.0)
        return next_config

    def update_config(self, values: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(values, dict):
            raise TypeError("AI config update must be an object")
        next_config = self._normalize_config(values, self.config)
        new_key = values.get("api_key", None)
        if new_key is not None and (not isinstance(new_key, str) or len(new_key) > 4096):
            raise ValueError("invalid api_key")
        current_key = self._session_key or (load_key(self._key_path) if self._key_path else __import__("os").environ.get("WEAVIEN_CLOUD_API_KEY", ""))
        key = (new_key if new_key is not None and new_key != "" else current_key)
        replacement = self.providers.create(str(next_config.get("provider", "llama.cpp")), self._provider_config(next_config, api_key=key))
        try:
            if self.config_path:
                self.config_path.parent.mkdir(parents=True, exist_ok=True)
                temp = self.config_path.with_suffix(self.config_path.suffix + ".tmp")
                temp.write_text(
                    json.dumps(next_config, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                temp.replace(self.config_path)
                if new_key:
                    save_key(self._key_path, new_key)
        except Exception:
            replacement.shutdown()
            raise
        previous = self.provider
        self.config = next_config
        if new_key:
            self._session_key = new_key if not self._key_path else ""
        self.provider = replacement
        self.config_diagnostics = []
        # Rebuild lazily. Loading remains deferred until the next AI request.
        previous.shutdown()
        return self.config_snapshot()

    def test_connection(self, values=None):
        """Test with a minimal synthetic request; never sends workspace material."""
        values = values or {}
        if not isinstance(values, dict):
            raise ValueError('invalid connection settings')
        config = self._normalize_config(values, self.config)
        key = values.get('api_key') or self._session_key or (load_key(self._key_path) if self._key_path else __import__('os').environ.get('WEAVIEN_CLOUD_API_KEY', ''))
        provider = self.providers.create(config['provider'], self._provider_config(config, api_key=key))
        try:
            result = provider.chat([{'role':'user', 'content':'Reply with OK.'}], max_tokens=12)
            return {'ok': True, 'reply': result[:100]}
        finally:
            provider.shutdown()

    def status(self) -> dict[str, Any]:
        raw_model_path = str(self.config.get("model_path") or "").strip()
        model_path = Path(raw_model_path) if raw_model_path else None
        return {
            "provider": self.config.get("provider", "llama.cpp"),
            "modelPath": raw_model_path,
            "modelExists": bool(model_path and model_path.is_file()) if self.config.get("provider") == "llama.cpp" else True,
            "loaded": bool(self.provider.loaded),
            "health": self.provider.health(),
        }


    def resolve_task_scope(self, task: dict[str, Any], context: AIContext | None = None) -> str:
        if not isinstance(task, dict):
            raise TypeError("AI task must be an object")
        kind = str(task.get("kind") or "prompt").strip().lower()
        if kind == "explain":
            # The comparison material is carried by the task itself, so no
            # document/selection scope is resolved for it.
            return "reference"
        if kind == "rewrite":
            default_scope = "selection"
        elif kind == "template":
            template_id = str(task.get("template_id") or "").strip()
            template = self.templates.get(template_id)
            default_scope = template.scope
            # The guard belongs to the template's declared policy, not to one
            # built-in id: any template that reads the caret's preceding text
            # must never receive the whole document implicitly.
            if (template.context_policy.without_selection == 'preceding'
                    and str(task.get('scope') or default_scope) == 'auto'
                    and not (context and context.selection.strip())):
                raise ValueError('续写需要光标前文或选区；读取全文须明确选择全文')
        elif kind == "prompt":
            default_scope = "auto"
        else:
            raise ValueError(f"Unsupported AI task kind: {kind}")
        return resolve_scope(task.get("scope"), context, default=default_scope)

    def resolve_task_result_mode(self, task: dict[str, Any]) -> str:
        if not isinstance(task, dict):
            raise TypeError("AI task must be an object")
        kind = str(task.get("kind") or "prompt").strip().lower()
        if kind == "explain":
            return "reference"
        if kind == "rewrite":
            return "replace"
        if kind == "template":
            template_id = str(task.get("template_id") or "").strip()
            return self.templates.get(template_id).result_mode
        if kind == "prompt":
            return "reference"
        raise ValueError(f"Unsupported AI task kind: {kind}")

    def task_messages(self, task: dict[str, Any], *, context: AIContext | None = None):
        if not isinstance(task, dict):
            raise TypeError("AI task must be an object")
        kind = str(task.get("kind") or "prompt").strip().lower()
        if kind == "explain":
            revised = str(task.get("revised") or "")
            if not revised.strip():
                raise ValueError("说明任务需要先有一段 AI 结果")
            messages = build_explain_messages(str(task.get("original") or ""), revised)
            return messages, "reference", False
        resolved_scope = self.resolve_task_scope(task, context)
        if kind == "rewrite":
            scoped = scoped_context(context, resolved_scope, include_nearby=True).context
            mode = str(task.get("mode") or "polish").strip().lower()
            return build_rewrite_messages(scoped.selection, mode, context=scoped), resolved_scope, True
        if kind == "template":
            template_id = str(task.get("template_id") or "").strip()
            instruction = str(task.get("instruction") or "")
            template = self.templates.get(template_id)
            messages = self.templates.render(
                template_id, context=context, instruction=instruction, scope=resolved_scope
            )
            title = str(task.get('document_title') or '')[:512]
            if title:
                messages[1]['content'] = f'文档标题（仅作属性参考）：{title}\n\n' + messages[1]['content']
            is_rewrite = template.system == REWRITE_SYSTEM_PROMPT and resolved_scope == "selection"
            return messages, resolved_scope, is_rewrite
        prompt = str(task.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("AI prompt must not be empty")
        scoped = scoped_context(context, resolved_scope, include_nearby=True).context
        # A hand-written instruction is a first-class task, not a chat question:
        # it gets the editorial system prompt so the answer is directly usable.
        return (
            self._complete_messages(prompt, system=INSTRUCTION_SYSTEM_PROMPT, context=scoped, scope=resolved_scope),
            resolved_scope,
            False,
        )

    def stream_task(self, task: dict[str, Any], *, context: AIContext | None = None,
                    request_id: str = "legacy", cancelled=lambda: False):
        messages, _scope, is_rewrite = self.task_messages(task, context=context)
        kwargs = {"max_tokens": self.config.get("max_tokens", 2048)}
        if is_rewrite:
            kwargs["temperature"] = self.config.get("rewrite_temperature", 0.45)
        return (yield from self.provider.stream(
            messages, request_id=request_id, cancelled=cancelled, **kwargs,
        ))

    def chat(self, messages) -> dict[str, Any]:
        text = self.provider.chat(messages, max_tokens=self.config.get("max_tokens", 2048))
        return {"ok": True, "text": text, "status": self.status()}

    def _complete_messages(
        self,
        prompt: str,
        *,
        system: str | None = None,
        context: AIContext | None = None,
        scope: str = "",
    ) -> list[dict[str, str]]:
        # Python owns the default prompt. `system` remains supported for API
        # compatibility and explicit callers, but UI code no longer needs one.
        system_prompt = str(system).strip() if system else CHAT_SYSTEM_PROMPT
        user_prompt = str(prompt or "")
        if context is not None:
            user_prompt += context.as_prompt_suffix(scope)
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        context: AIContext | None = None,
    ) -> dict[str, Any]:
        return self.chat(self._complete_messages(prompt, system=system, context=context))

    def template_list(self) -> list[dict[str, Any]]:
        return self.templates.list()

    def template_save(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "template": self.templates.save(data)}

    def template_delete(self, template_id: str) -> dict[str, Any]:
        return {"ok": True, "deleted": self.templates.delete(template_id)}

    def complete_with_tools(self, messages, *, tools, max_tokens=1024,
                            cancelled=lambda: False, request_id: str | None = None):
        capabilities = self.provider.capabilities()
        if not capabilities.get("provider", {}).get("tool_calling"):
            raise ValueError("provider_tool_calling_unsupported")
        return self.provider.complete_with_tools(
            messages, tools=tools, max_tokens=max_tokens, cancelled=cancelled,
            request_id=request_id,
        )

    def cancel(self, request_id: str) -> bool:
        return self.provider.cancel(request_id)

    def capabilities(self) -> dict[str, Any]:
        return self.provider.capabilities()

    def list_models(self) -> list[dict[str, Any]]:
        return self.provider.list_models()

    def shutdown(self) -> None:
        self.provider.shutdown()
