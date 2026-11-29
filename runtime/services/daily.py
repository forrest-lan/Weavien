from __future__ import annotations

import re
import uuid
from pathlib import Path


class DailyBridgeMixin:
    @property
    def daily_template_service(self):
        """Existing singleton used by adapters; lifecycle remains with this bridge."""
        return self._daily_templates

    def daily_template_list(self):
        return self._safe(self._daily_templates.list)

    def daily_template_read(self, template_id):
        return self._safe(self._daily_templates.read, template_id)

    def daily_template_save(self, template_id=None, name="", content=""):
        result = self._safe(self._daily_templates.save, template_id, name, content)
        if result.get("ok"):
            self.host.events.emit("daily:templatesChanged", {"id": result.get("id")})
        return result

    def daily_template_delete(self, template_id):
        result = self._safe(self._daily_templates.delete, template_id)
        if result.get("ok"):
            state = self.host.settings.get("dailyWorkbench")
            state = dict(state) if isinstance(state, dict) else {}
            if state.get("defaultTemplateId") == template_id:
                state["defaultTemplateId"] = "daily.default"
                self.host.settings.set("dailyWorkbench", state)
            self.host.events.emit("daily:templatesChanged", {
                "id": template_id,
                "default": state.get("defaultTemplateId") == "daily.default",
                "defaultTemplateId": state.get("defaultTemplateId") or "daily.default",
            })
        return result

    def daily_template_set_default(self, template_id):
        listing = self.daily_template_list()
        if not listing.get("ok") or not any(item.get("id") == template_id for item in listing.get("templates", [])):
            return {"ok": False, "error": "模板不存在，无法设为默认"}
        state = self.host.settings.get("dailyWorkbench")
        state = dict(state) if isinstance(state, dict) else {}
        state["defaultTemplateId"] = str(template_id)
        self.host.settings.set("dailyWorkbench", state)
        self.host.events.emit("daily:templatesChanged", {"id": template_id, "default": True, "defaultTemplateId": str(template_id)})
        return {"ok": True, "defaultTemplateId": str(template_id)}

    def daily_template_open_in_editor(self, template_id):
        result = self._safe(self._daily_templates.read, template_id)
        if not result.get("ok"):
            return result
        if result.get("builtin"):
            copied = self._safe(self._daily_templates.save, None, result.get("name"), result.get("content"))
            if not copied.get("ok"):
                return copied
            result = {**result, **copied, "builtin": False}
        path = result.get("path")
        if not path:
            return {"ok": False, "error": "模板文件路径不可用"}
        request_id = uuid.uuid4().hex
        self._daily_template_edit_pending = {"requestId": request_id, "state": "pending"}
        self.host.events.emit("daily:templateEditRequested", {
            "requestId": request_id,
            "id": result.get("id"), "name": result.get("name"),
            "path": str(path), "builtin": bool(result.get("builtin")),
        })
        return {"ok": True, "requestId": request_id, "id": result.get("id"), "builtin": bool(result.get("builtin")), "path": str(path)}

    def daily_template_editor_status(self, request_id):
        result = getattr(self, "_daily_template_edit_pending", {})
        if result.get("requestId") != request_id:
            return {"state": "failed", "error": "打开请求已失效，请重试"}
        return dict(result)

    def daily_template_editor_complete(self, request_id, ok, error=""):
        result = getattr(self, "_daily_template_edit_pending", {})
        if result.get("requestId") != request_id or result.get("state") != "pending":
            return {"ok": False, "error": "打开请求已失效"}
        self._daily_template_edit_pending = {"requestId": request_id,
            "state": "opened" if ok is True else "failed", "error": str(error or "")}
        return {"ok": True}

    def _daily_seed(self, day_key):
        state = self.host.settings.get("dailyWorkbench") or {}
        template = self.daily_template_read(state.get("defaultTemplateId") or "daily.default")
        text = template.get("content", "") if template.get("ok") else ""
        import re
        text = re.sub(r"\A\s*# [^\n]*(?:\n|$)", "", text, count=1).lstrip()
        return f"# {day_key}\n\n" + text

    def daily_record_snapshot(self, day_key):
        workspace = self.host.workspace_directory()
        saved = self.host.settings.get("dailyRecordLocations") or {}
        return self._safe(self.host.files.daily_record, workspace, day_key,
                          selected_path=saved.get(day_key) if not workspace else None)

    def daily_record_history(self):
        workspace = self.host.workspace_directory()
        if not workspace:
            return {"ok": False, "needsWorkspace": True, "error": "请先选择工作空间"}
        root = Path(workspace) / "daytaily"
        if root.is_symlink():
            return {"ok": False, "error": "每日记录目录不能使用符号链接"}
        entries = self.host.files.list_markdown_files(str(root), recursive=True, limit=2000)
        return {"ok": True, "files": sorted((entry for entry in entries if Path(entry["path"]).suffix.lower() == ".md"), key=lambda entry: entry.get("path", ""), reverse=True)[:100]}

    def daily_plan_write(self, day_key, content):
        # Compatibility endpoint: proposals cannot replace an existing daily file.
        return self.daily_plan_open(day_key, content, False)

    def daily_plan_open(self, day_key, content="", notify=True, location=""):
        if location == "choose":
            chosen = self.choose_working_directory()
            if not chosen.get("ok") or chosen.get("cancelled"):
                return chosen
        workspace = self.host.workspace_directory()
        saved = self.host.settings.get("dailyRecordLocations") or {}
        selected = saved.get(day_key) if not workspace else None
        result = self._safe(self.host.files.daily_record, workspace, day_key, self._daily_seed(day_key),
                            create=True, save_as=location == "save_as", selected_path=selected)
        if not result.get("ok") or result.get("cancelled"):
            return result
        if not workspace or location == "save_as":
            saved = dict(saved); saved[day_key] = result["path"]
            self.host.settings.set("dailyRecordLocations", saved)
        self._remember_recent_result(result)
        if notify:
            self.host.events.emit("daily:planEditRequested", {"path": result["path"], "date": day_key})
        return result

    def daily_template_apply(self, template_id):
        result = self.daily_template_read(template_id)
        if not result.get("ok"):
            return result
        listing = self.daily_template_list()
        item = next((entry for entry in listing.get("templates", []) if entry.get("id") == template_id), {})
        self.host.events.emit("daily:templateApplied", {
            "id": template_id, "name": item.get("name") or template_id,
            "content": result.get("content") or "",
        })
        return {"ok": True, "id": template_id, "name": item.get("name") or template_id}

    def daily_template_manager_state(self):
        state = self.host.settings.get("dailyWorkbench")
        state = state if isinstance(state, dict) else {}
        return {"ok": True, "defaultTemplateId": state.get("defaultTemplateId") or "daily.default"}

    def set_daily_template_window(self, window):
        self._daily_template_window = window

    def open_daily_template_window(self, seed=None):
        window = getattr(self, "_daily_template_window", None)
        if window is None:
            return {"ok": False, "unavailable": True, "error": "独立模板窗口仅在 Weavien 桌面版可用"}
        return self._safe(window.open, seed or {})
