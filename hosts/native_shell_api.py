"""Pywebview JS transport facade; the host owns I/O, not document semantics.

Every method is a fixed pywebview-exposed protocol endpoint. Implementation
lives in RuntimeBridge, never in this class or the composition root.
"""
from __future__ import annotations


class NativeShellAPI:
    """Thin transport facade; all implementation lives in Python Runtime."""

    def __init__(self, bridge):
        self._bridge = bridge

    def window_chrome(self, action):
        chrome = getattr(self, "_window_chrome", None)
        return chrome.action(action) if chrome else {"ok": False, "unavailable": True}

    # Files
    def file_signature(self, path): return self._bridge.file_signature(path)
    def read_markdown_text(self, path): return self._bridge.read_markdown_text(path)
    def open_markdown(self, path=None): return self._bridge.open_markdown(path)
    def save_markdown(self, path, text): return self._bridge.save_markdown(path, text)
    def save_markdown_as(self, current_path, text, suggested_name=None): return self._bridge.save_markdown_as(current_path, text, suggested_name)
    def daily_template_list(self): return self._bridge.daily_template_list()
    def daily_template_read(self, template_id): return self._bridge.daily_template_read(template_id)
    def daily_template_save(self, template_id=None, name="", content=""): return self._bridge.daily_template_save(template_id, name, content)
    def daily_template_delete(self, template_id): return self._bridge.daily_template_delete(template_id)
    def daily_template_set_default(self, template_id): return self._bridge.daily_template_set_default(template_id)
    def daily_template_apply(self, template_id): return self._bridge.daily_template_apply(template_id)
    def daily_plan_open(self, day_key, content="", notify=True, location=""): return self._bridge.daily_plan_open(day_key, content, notify, location)
    def daily_record_snapshot(self, day_key): return self._bridge.daily_record_snapshot(day_key)
    def daily_record_history(self): return self._bridge.daily_record_history()
    def daily_plan_write(self, day_key, content): return self._bridge.daily_plan_write(day_key, content)
    def daily_template_open_in_editor(self, template_id): return self._bridge.daily_template_open_in_editor(template_id)
    def daily_template_editor_complete(self, request_id, ok, error=""): return self._bridge.daily_template_editor_complete(request_id, ok, error)
    def daily_template_manager_state(self): return self._bridge.daily_template_manager_state()
    def open_daily_template_window(self, seed=None): return self._bridge.open_daily_template_window(seed)
    def recent_files(self): return self._bridge.recent_files()
    def clear_recent_files(self): return self._bridge.clear_recent_files()
    def workspace_snapshot(self): return self._bridge.workspace_snapshot()
    def append_note_capsule(self, content): return self._bridge.append_note_capsule(content)
    def folder_search_directory(self, document_path=None): return self._bridge.folder_search_directory(document_path)
    def folder_search_start(self, query, limit=500, document_path=None): return self._bridge.folder_search_start(query, limit, document_path)
    def folder_search_poll(self, job_id): return self._bridge.folder_search_poll(job_id)
    def folder_search_cancel(self, job_id): return self._bridge.folder_search_cancel(job_id)
    def choose_working_directory(self): return self._bridge.choose_working_directory()
    def leave_workspace(self): return self._bridge.leave_workspace()
    def choose_knowledge_directory(self): return self._bridge.choose_knowledge_directory()
    def choose_knowledge_file(self): return self._bridge.choose_knowledge_file()
    def choose_word_document(self, format="word"): return self._bridge.choose_word_document(format)
    def workspace_tree_snapshot(self): return self._bridge.workspace_tree_snapshot()
    def workspace_children(self, path=None): return self._bridge.workspace_children(path)
    def workspace_operation(self, operation, path, value=None): return self._bridge.workspace_operation(operation, path, value)
    def save_content_as(self, default_name, content, file_types=None): return self._bridge.save_content_as(default_name, content, file_types)

    # Images (host file I/O only; insertion belongs to JS product plugin)
    def image_asset_import_file(self, document_path): return self._bridge.image_asset_import_file(document_path)
    def image_asset_import_data(self, document_path, base64_data, name="图片"):
        return self._bridge.image_asset_import_data(document_path, base64_data, name)

    # Settings
    def settings_snapshot(self): return self._bridge.settings_snapshot()
    def settings_get(self, path=""): return self._bridge.settings_get(path)
    def settings_set(self, path, value): return self._bridge.settings_set(path, value)
    def settings_update(self, values): return self._bridge.settings_update(values)
    def settings_reset(self): return self._bridge.settings_reset()

    # Export
    def export_docx(self, text, filename="untitled.docx", style="official", open_with="default", theme="light", source_path=None):
        return self._bridge.export_docx(text, filename, style, open_with, theme, source_path)
    def render_official_preview(self, text):
        return self._bridge.render_official_preview(text)

    def render_print_html(self, text, title="Document", theme="light", source_path=None):
        return self._bridge.render_print_html(text, title, theme, source_path)

    def export_html(self, text, filename="untitled.html", theme="light", source_path=None):
        return self._bridge.export_html(text, filename, theme, source_path)
    def export_pdf(self, text, filename="untitled.pdf", theme="light", source_path=None):
        return self._bridge.export_pdf(text, filename, theme, source_path)
    def export_list(self): return self._bridge.export_list()

    # AI
    def ai_status(self): return self._bridge.ai_status()
    def ai_config_snapshot(self): return self._bridge.ai_config_snapshot()
    def ai_config_update(self, values): return self._bridge.ai_config_update(values)
    def ai_test_connection(self, values=None): return self._bridge.ai_test_connection(values)
    def ai_choose_model(self): return self._bridge.ai_choose_model()
    def ai_stream_task(self, task, context=None): return self._bridge.ai_stream_task(task, context)
    def ai_cancel(self, request_id): return self._bridge.ai_cancel(request_id)
    def open_template_editor(self, seed=None): return self._bridge.open_template_editor(seed)
    def ai_template_list(self): return self._bridge.ai_template_list()
    def ai_template_save(self, data): return self._bridge.ai_template_save(data)
    def ai_template_delete(self, template_id): return self._bridge.ai_template_delete(template_id)

    # Runtime events (pull transport; avoids evaluate_js / GUI coupling)
    def poll_events(self): return self._bridge.poll_events()

    # OFES Presentation Contract (Python owns discovery, relations and execution)
    def ofes_presentation(self): return self._bridge.ofes_presentation()
    def ofes_action(self, action, payload=None): return self._bridge.ofes_action(action, payload)
    def ofes_collaboration_plan(self, goal): return self._bridge.ofes_collaboration_plan(goal)
    def ofes_collaboration_execute(self, goal, relation_ids, confirmed=False): return self._bridge.ofes_collaboration_execute(goal, relation_ids, confirmed)
    def ofes_collaboration_start(self, goal, relation_ids, confirmed=False): return self._bridge.ofes_collaboration_start(goal, relation_ids, confirmed)
    def ofes_collaboration_status(self, task_id): return self._bridge.ofes_collaboration_status(task_id)
    def ofes_durable_lab_run(self): return self._bridge.ofes_durable_lab_run()
    def capability_discover(self): return self._bridge.capability_discover()
    def capability_invoke(self, operation_id, payload, permissions=None): return self._bridge.capability_invoke(operation_id, payload, permissions)


