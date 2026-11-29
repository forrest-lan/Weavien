from hosts.native_shell_api import NativeShellAPI
from runtime.bridge import RuntimeBridge
from weavien.interfaces.http_runtime import RuntimeServer
from weavien.ofes.workbench import build_deterministic_workbench


def test_pywebview_facade_serves_python_presentation_and_actions():
    bridge = object.__new__(RuntimeBridge)
    bridge._ofes = None
    api = NativeShellAPI(bridge)
    assert api.ofes_presentation() == {"ok": False, "error": "ofes_runtime_unavailable"}
    bridge.bind_ofes(build_deterministic_workbench())
    initial = api.ofes_presentation()
    assert initial["ok"] and initial["presentation"]["can_execute"]
    result = api.ofes_action("execute", {"topic": "host bridge"})
    assert result["ok"]
    assert result["presentation"]["execution"]["outputs"]["unit.summary"]["summary"]


def test_lab_route_and_script_use_host_contract_only(tmp_path):
    server = RuntimeServer(tmp_path, lambda _method, _args: None)
    server.port = 9123
    assert server.ofes_lab_url == "http://127.0.0.1:9123/demos/ofes-gui-lab/durable.html"
    source = Path(__file__).parents[1] / "demos" / "ofes-gui-lab" / "lab.js"
    code = source.read_text(encoding="utf-8")
    assert "api.ofes_action" in code
    assert "analysis.summarize" not in code
    assert "summary.format" not in code
    durable = Path(__file__).parents[1] / "demos" / "ofes-gui-lab" / "durable.js"
    assert "api.ofes_durable_lab_run" in durable.read_text(encoding="utf-8")
from pathlib import Path



def test_runtime_server_exposes_separate_durable_lab_and_autonomous_workbench_routes(tmp_path):
    from weavien.interfaces.http_runtime import RuntimeServer
    server = RuntimeServer(tmp_path, lambda *_: None)
    server.port = 9123
    assert server.ofes_lab_url.endswith("/demos/ofes-gui-lab/durable.html")
    assert server.ofes_workbench_url.endswith("/demos/ofes-gui-lab/workbench.html")



def test_native_shell_exposes_existing_ai_configuration_and_connection_methods():
    from hosts.native_shell_api import NativeShellAPI

    class Bridge:
        def ai_config_snapshot(self): return {"ok": True}
        def ai_config_update(self, values): return {"ok": True, "values": values}
        def ai_choose_model(self): return {"ok": True, "path": "model.gguf"}
        def ai_test_connection(self, values=None): return {"ok": True, "reply": "OK"}

    api = NativeShellAPI(Bridge())
    assert api.ai_config_snapshot()["ok"]
    assert api.ai_choose_model()["path"] == "model.gguf"
    assert api.ai_test_connection()["reply"] == "OK"
    assert api.ai_config_update({"provider": "llama.cpp"})["ok"]


def test_ofes_select_workspace_uses_existing_workspace_picker_and_refreshes_presentation(tmp_path):
    from runtime import HostRuntime, RuntimeBridge
    from weavien.ofes.real_capabilities import build_real_workbench
    from tests.ofes.test_v18_real_capabilities import MockAIService
    from services.knowledge import RagBridge, RagService
    from runtime.files import FileSystemService

    folder = tmp_path / "selected"
    folder.mkdir()
    host = HostRuntime(tmp_path / "host")
    bridge = RuntimeBridge(host)
    rag_service = RagService(tmp_path / "knowledge.sqlite3", tmp_path / "notes.sqlite3")
    rag = RagBridge()
    rag.bind(rag_service)
    class Scope:
        def configured_directory(self):
            return host.workspace_directory() or None
    rag.bind_workspace(Scope(), lambda: {"ok": True, "queued": 0})
    workbench = build_real_workbench(rag, MockAIService(), FileSystemService(),
                                     workspace_root=host.workspace_directory)
    bridge.bind_ofes(workbench)
    bridge.choose_working_directory = lambda: bridge._activate_workspace(str(folder))
    try:
        result = bridge.ofes_action("select_workspace")
        assert result["ok"] is True
        assert result["presentation"]["knowledge_scope"]["available"] is True
        assert result["presentation"]["workspace"]["path"] == str(folder)
    finally:
        rag_service.close()
