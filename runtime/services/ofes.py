from __future__ import annotations

import logging
import threading
import uuid

logger = logging.getLogger(__name__)


class OFESMixin:
    def bind_ofes(self, service) -> None:
        self._ofes = service

    def bind_capability_gateway(self, gateway) -> None:
        self._capability_gateway = gateway

    def capability_discover(self):
        if self._capability_gateway is None:
            return {"ok": False, "error": "capability_gateway_unavailable"}
        return {"ok": True, "capabilities": self._capability_gateway.discover()}

    def capability_invoke(self, operation_id, payload, permissions=None):
        if self._capability_gateway is None:
            return {"ok": False, "error": "capability_gateway_unavailable"}
        try:
            result = self._capability_gateway.direct(
                str(operation_id), payload or {}, permissions=tuple(permissions or ()))
            return {"ok": True, "result": result}
        except Exception as exc:  # noqa: BLE001
            logger.exception("Capability invocation failed: %s", operation_id)
            return {"ok": False, "error": str(exc)}

    def ofes_presentation(self):
        if self._ofes is None:
            return {"ok": False, "error": "ofes_runtime_unavailable"}
        return {"ok": True, "presentation": self._ofes.present()}

    def ofes_action(self, action, payload=None):
        if self._ofes is None:
            return {"ok": False, "error": "ofes_runtime_unavailable"}
        if str(action) == "select_workspace":
            selected = self.choose_working_directory()
            if not selected.get("ok", False):
                return {"ok": False, "error": selected.get("error") or "workspace_selection_failed",
                        "presentation": self._ofes.present()}
            if selected.get("cancelled"):
                return {"ok": True, "cancelled": True, "presentation": self._ofes.present()}
            self._ofes.last_error = None
            return {"ok": True, "workspace": selected, "presentation": self._ofes.present()}
        return {"ok": True, "presentation": self._ofes.action(action, payload)}

    def ofes_collaboration_plan(self, goal):
        """Prepare a visible contract plan; this never grants or executes."""
        if self._ofes is None:
            return {"ok": False, "error": "ofes_runtime_unavailable"}
        presentation = self._ofes.action("suggest_relations", {})
        relations = [item for item in presentation.get("relations", [])
                     if item.get("state") in {"proposed", "validating"}]
        participants = [{"elementId": item.get("element_id"), "name": item.get("title"), "operation": item.get("operation_id"),
                         "description": item.get("description")}
                        for item in presentation.get("units", [])
                        if item.get("element_id") in {relation.get("source") for relation in relations}
                        or item.get("element_id") in {relation.get("target") for relation in relations}]
        return {"ok": True, "goal": str(goal), "participants": participants,
                "relations": relations, "requiredPermissions": sorted({permission
                    for relation in relations for permission in relation.get("required_permissions", [])}),
                "readScope": presentation.get("workspace", {}).get("path") or "",
                "fileOperations": ["生成 Markdown 预览（不保存）", "用户另行确认后保存报告"],
                "steps": [{"elementId": item.get("element_id"), "name": item.get("title"),
                           "operationId": item.get("operation_id")}
                          for item in presentation.get("units", [])
                          if item.get("element_id") in {participant["elementId"] for participant in participants}]}

    def ofes_collaboration_execute(self, goal, relation_ids, confirmed=False):
        if self._ofes is None:
            return {"ok": False, "error": "ofes_runtime_unavailable"}
        if confirmed is not True:
            return {"ok": False, "error": "composition_authorization_required"}
        presentation = None
        for relation_id in relation_ids or ():
            presentation = self._ofes.action("authorize_relation", {"relation_id": relation_id})
            if presentation.get("error"):
                return {"ok": False, "error": presentation["error"].get("message", "authorization_failed")}
        presentation = self._ofes.action("execute", {"topic": str(goal)})
        if presentation.get("error"):
            return {"ok": False, "error": presentation["error"].get("message", "composition_failed"),
                    "presentation": presentation}
        return {"ok": True, "presentation": presentation}

    def ofes_collaboration_start(self, goal, relation_ids, confirmed=False):
        """Start the Python composition without blocking the assistant UI."""
        if self._ofes is None:
            return {"ok": False, "error": "ofes_runtime_unavailable"}
        if confirmed is not True:
            return {"ok": False, "error": "composition_authorization_required"}
        for relation_id in relation_ids or ():
            presentation = self._ofes.action("authorize_relation", {"relation_id": relation_id})
            if presentation.get("error"):
                return {"ok": False, "error": presentation["error"].get("message", "authorization_failed")}
        task_id = uuid.uuid4().hex
        with self._ofes_tasks_lock:
            self._ofes_tasks[task_id] = {"state": "running", "error": ""}

        def run():
            try:
                presentation = self._ofes.action("execute", {"topic": str(goal)})
                state = "failed" if presentation.get("error") else "completed"
                error = ((presentation.get("error") or {}).get("message") or "")
            except Exception as exc:  # noqa: BLE001
                logger.exception("OFES collaboration task failed")
                presentation, state, error = self._ofes.present(), "failed", str(exc)
            with self._ofes_tasks_lock:
                self._ofes_tasks[task_id] = {
                    "state": state, "error": error, "presentation": presentation}

        threading.Thread(target=run, name=f"ofes-collaboration-{task_id[:8]}", daemon=True).start()
        return {"ok": True, "taskId": task_id, "state": "running"}

    def ofes_collaboration_status(self, task_id):
        with self._ofes_tasks_lock:
            task = dict(self._ofes_tasks.get(str(task_id)) or {})
        if not task:
            return {"ok": False, "error": "composition_task_not_found"}
        presentation = task.get("presentation") or (self._ofes.present() if self._ofes else None)
        return {"ok": True, **task, "presentation": presentation}

    def ofes_durable_lab_run(self):
        """Run isolated OFES durability experiments; never touches user data."""
        try:
            from weavien.ofes.visible_lab import run_visible_durability_suite
            return run_visible_durability_suite()
        except Exception as exc:  # noqa: BLE001
            logger.exception("OFES visible lab failed")
            return {"ok": False, "error": str(exc), "results": []}
