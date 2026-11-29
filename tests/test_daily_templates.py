from pathlib import Path

from runtime.daily_templates import DailyTemplateService


def test_builtins_are_standalone_markdown_files(tmp_path):
    source = Path(__file__).resolve().parents[1] / "templates" / "daily"
    service = DailyTemplateService(Path(__file__).resolve().parents[1], tmp_path)
    listed = service.list()
    assert listed["ok"]
    assert {item["id"] for item in listed["templates"] if item["builtin"]} == {
        "daily.default", "daily.research", "daily.writing"
    }
    for template_id in ("daily.default", "daily.research", "daily.writing"):
        result = service.read(template_id)
        assert result["ok"] and result["content"].startswith("# ")
    assert all(path.suffix == ".md" for path in source.glob("*.md"))


def test_custom_templates_are_independent_md_files_in_user_data(tmp_path):
    resource_root = Path(__file__).resolve().parents[1]
    service = DailyTemplateService(resource_root, tmp_path / "user-data")
    saved = service.save(None, "我的研究流程", "## 问题\n\n## 结论")
    assert saved["ok"]
    file_path = Path(saved["path"])
    assert file_path.is_file() and file_path.suffix == ".md"
    assert file_path.parent == tmp_path / "user-data" / "templates" / "daily" / "custom"
    assert file_path.read_text(encoding="utf-8").startswith("# 我的研究流程")
    listed = service.list()["templates"]
    custom = next(item for item in listed if item["id"] == saved["id"])
    assert custom["name"] == "我的研究流程" and not custom["builtin"]
    loaded = service.read(saved["id"])
    assert loaded["content"].endswith("## 结论")
    assert service.delete(saved["id"])["ok"]
    assert not file_path.exists()


def test_custom_template_ids_cannot_escape_template_directory(tmp_path):
    service = DailyTemplateService(Path(__file__).resolve().parents[1], tmp_path)
    assert not service.read("custom...\\outside")["ok"]
    assert not service.delete("custom...\\outside")["ok"]


def test_runtime_bridge_and_native_api_expose_markdown_template_operations(tmp_path):
    from hosts.native_shell_api import NativeShellAPI
    from runtime.bridge import RuntimeBridge
    from runtime.host import HostRuntime

    host = HostRuntime(tmp_path / "user-data")
    api = NativeShellAPI(RuntimeBridge(host))
    listing = api.daily_template_list()
    assert listing["ok"]
    assert {item["id"] for item in listing["templates"] if item["builtin"]} == {
        "daily.default", "daily.research", "daily.writing"
    }
    loaded = api.daily_template_read("daily.research")
    assert loaded["ok"] and "研究问题" in loaded["content"]
    saved = api.daily_template_save(None, "测试模板", "## 测试章节")
    assert saved["ok"]
    assert api.daily_template_read(saved["id"])["ok"]
    assert api.daily_template_delete(saved["id"])["ok"]


def test_builtin_template_display_name_comes_from_markdown_heading(tmp_path):
    resource = tmp_path / "resources"
    daily = resource / "templates" / "daily"
    daily.mkdir(parents=True)
    (daily / "default.md").write_text("# 用户修改的默认模板名\n\n## 内容", encoding="utf-8")
    (daily / "research.md").write_text("# 研究模板\n\n## 问题", encoding="utf-8")
    (daily / "writing.md").write_text("# 写作模板\n\n## 目标", encoding="utf-8")

    service = DailyTemplateService(resource, tmp_path / "user-data")
    listed = service.list()
    names = {item["id"]: item["name"] for item in listed["templates"]}
    assert names["daily.default"] == "用户修改的默认模板名"
    assert service.read("daily.default")["content"].startswith("# 用户修改的默认模板名")


def test_daily_template_apply_and_default_are_runtime_events(tmp_path):
    from runtime.bridge import RuntimeBridge
    from runtime.host import HostRuntime

    host = HostRuntime(tmp_path / "user-data")
    bridge = RuntimeBridge(host)
    saved = bridge.daily_template_save(None, "事件模板", "# 事件模板\n\n## 内容")
    assert saved["ok"]

    default = bridge.daily_template_set_default(saved["id"])
    assert default["ok"]
    assert bridge.daily_template_manager_state()["defaultTemplateId"] == saved["id"]
    events = bridge.poll_events()
    assert any(item["name"] == "daily:templatesChanged" and item["payload"].get("default") for item in events)

    applied = bridge.daily_template_apply(saved["id"])
    assert applied["ok"]
    events = bridge.poll_events()
    event = next(item for item in events if item["name"] == "daily:templateApplied")
    assert event["payload"]["content"] == "# 事件模板\n\n## 内容"


def test_daily_template_window_is_independent_and_reuses_bridge(tmp_path):
    from hosts.daily_template_window import DailyTemplateWindow, DAILY_TEMPLATE_HTML
    from runtime.bridge import RuntimeBridge
    from runtime.host import HostRuntime

    class EventHook:
        def __iadd__(self, fn): return self
    class Events:
        def __init__(self):
            self.closing = EventHook()
            self.closed = EventHook()

    class Window:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.events = Events()
            self.shown = 0
            self.destroyed = False
        def show(self): self.shown += 1
        def destroy(self): self.destroyed = True
        def run_js(self, script): self.script = script

    windows = []
    def create(title, **kwargs):
        window = Window(**kwargs)
        windows.append(window)
        return window

    bridge = RuntimeBridge(HostRuntime(tmp_path / "user-data"))
    manager = DailyTemplateWindow(bridge, create_window=create)
    bridge.set_daily_template_window(manager)
    opened = bridge.open_daily_template_window({"currentPlan": "今日安排", "currentTemplateId": "daily.research"})
    assert opened["ok"] and opened["native"]
    assert len(windows) == 1
    assert windows[0].kwargs["html"] == DAILY_TEMPLATE_HTML
    assert windows[0].kwargs["js_api"].initial_state()["currentPlan"] == "今日安排"
    bridge.open_daily_template_window({"currentPlan": "更新后的安排"})
    assert windows[0].shown == 1


def test_open_builtin_template_in_main_editor_creates_custom_copy(tmp_path):
    from runtime.bridge import RuntimeBridge
    from runtime.host import HostRuntime

    bridge = RuntimeBridge(HostRuntime(tmp_path / "user-data"))
    result = bridge.daily_template_open_in_editor("daily.default")
    assert result["ok"]
    assert result["builtin"] is False
    assert result["id"].startswith("custom.")
    events = bridge.poll_events()
    event = next(item for item in events if item["name"] == "daily:templateEditRequested")
    assert event["payload"]["path"].endswith(".md")
    assert "新建" not in event["payload"]["name"]


def test_open_custom_template_in_main_editor_uses_same_markdown_file(tmp_path):
    from runtime.bridge import RuntimeBridge
    from runtime.host import HostRuntime

    bridge = RuntimeBridge(HostRuntime(tmp_path / "user-data"))
    created = bridge.daily_template_save(None, "我的模板", "# 我的模板\n\n## 计划")
    opened = bridge.daily_template_open_in_editor(created["id"])
    assert opened["ok"]
    assert opened["id"] == created["id"]
    event = next(item for item in bridge.poll_events() if item["name"] == "daily:templateEditRequested")
    assert event["payload"]["id"] == created["id"]
    assert event["payload"]["path"] == created["path"]


def test_daily_plan_file_is_created_once_and_not_overwritten_on_reopen(tmp_path):
    from runtime.daily_templates import DailyTemplateService
    service = DailyTemplateService(tmp_path / "resources", tmp_path / "user")
    first = service.write_daily_plan("2026-11-07", "# First\\n")
    assert first["ok"]
    path = Path(first["path"])
    path.write_text("# Edited in CM6\\n", encoding="utf-8")
    second = service.write_daily_plan("2026-11-07", "# Stale settings copy\\n")
    assert second["path"] == first["path"]
    assert path.read_text(encoding="utf-8") == "# Edited in CM6\\n"


def test_template_open_acknowledges_only_matching_pending_request(tmp_path):
    from runtime.bridge import RuntimeBridge
    from runtime.host import HostRuntime
    bridge = RuntimeBridge(HostRuntime(tmp_path/'user'))
    result = bridge.daily_template_open_in_editor('daily.default')
    request = result['requestId']
    assert bridge.daily_template_editor_status(request)['state'] == 'pending'
    assert not bridge.daily_template_editor_complete('wrong', True)['ok']
    assert bridge.daily_template_editor_complete(request, False, '打开被阻止')['ok']
    assert bridge.daily_template_editor_status(request)['state'] == 'failed'
    assert not bridge.daily_template_editor_complete(request, True)['ok']
    retry = bridge.daily_template_open_in_editor(result['id'])
    assert retry['path'] == result['path']
    assert bridge.daily_template_editor_complete(retry['requestId'], True)['ok']
    assert bridge.daily_template_editor_status(retry['requestId'])['state'] == 'opened'
