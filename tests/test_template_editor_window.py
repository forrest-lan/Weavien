from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path

from hosts.template_editor_window import TemplateEditorWindow, TemplateEditorAPI
from runtime.host import HostRuntime
from runtime.bridge import RuntimeBridge


class Event:
    def __init__(self): self.callbacks = []
    def __iadd__(self, fn): self.callbacks.append(fn); return self


class Window:
    def __init__(self):
        self.events = SimpleNamespace(closing=Event(), closed=Event())
        self.accepted = True
        self.shown = 0
        self.scripts = []
    def evaluate_js(self, js): self.scripts.append(js); return self.accepted
    def show(self): self.shown += 1
    def destroy(self):
        if all(fn() is not False for fn in self.events.closing.callbacks):
            for fn in self.events.closed.callbacks: fn()


def test_native_window_is_independent_resizable_and_singleton():
    window = Window(); create = Mock(return_value=window)
    owner = TemplateEditorWindow(Mock(), 'http://127.0.0.1:9876/', create_window=create)
    assert owner.open({'action': 'new', 'template': {'prompt':'test'}})['native']
    kwargs = create.call_args.kwargs
    assert kwargs['resizable'] and kwargs['min_size'] == (600, 480)
    assert 'parent' not in kwargs and 'modal' not in kwargs
    assert kwargs['url'] == 'http://127.0.0.1:9876/template-editor.html'
    assert isinstance(kwargs['js_api'], TemplateEditorAPI)
    assert owner.initial_state()['template']['prompt'] == 'test'
    assert owner.open({'action':'manage'})['ok']
    assert create.call_count == 1 and window.shown == 1
    assert 'templateEditorOpen' in window.scripts[-1]


def test_unsaved_form_cancels_replacement_and_main_or_child_close():
    window=Window(); owner=TemplateEditorWindow(Mock(), 'http://localhost/', create_window=lambda *a,**k: window)
    owner.open({'action':'new'}); owner.initial_state(); window.accepted=False
    owner.set_dirty_state(True)
    assert not owner.open({'action':'new'})['ok']
    assert not owner.allow_main_close()
    assert owner.request_close()['cancelled']
    assert owner.window is window
    owner.set_dirty_state(False)
    assert owner.request_close()['ok'] and owner.window is None


def test_startup_queued_seed_and_reopen_after_close():
    windows=[]
    def create(*a, **k): w=Window(); windows.append(w); return w
    owner=TemplateEditorWindow(Mock(), 'http://localhost/', create_window=create)
    owner.open({'action':'manage'}); owner.open({'action':'new','template':{'name':'Latest'}})
    assert owner.initial_state()['template']['name']=='Latest'
    owner.request_close();owner.open({'action':'manage'})
    assert len(windows)==2


def test_bridge_routes_only_templates_and_notifies_parent(tmp_path):
    host=HostRuntime(tmp_path);bridge=RuntimeBridge(host)
    assert bridge.open_template_editor()['unavailable']
    owner=Mock();owner.open.return_value={'ok':True}
    bridge.set_template_editor_window(owner)
    assert bridge.open_template_editor({'action':'new'})['ok']
    result=bridge.ai_template_save({'name':'Task','prompt':'Extract {{document}}','scope':'document','result_mode':'reference'})
    assert result['ok']
    assert any(e['name']=='ai:templatesChanged' for e in bridge.poll_events())
    api=TemplateEditorAPI(SimpleNamespace(bridge=bridge))
    assert any(t['name']=='Task' for t in api.template_list())
    assert not hasattr(api,'save_markdown') and not hasattr(api,'open_markdown')
    assert api.template_delete(result['template']['id'])['ok']
    assert any(e['name']=='ai:templatesChanged' for e in bridge.poll_events())


def test_standalone_page_and_shared_form_are_in_source_and_spec():
    root=Path(__file__).parents[1]
    assert "'template-editor.html'" in (root/'Weavien.spec').read_text(encoding='utf-8')
    assert 'template_editor_markup.js' in (root/'js/shell/ai_dialog.js').read_text(encoding='utf-8')
    assert 'TEMPLATE_EDITOR_MARKUP' in (root/'js/shell/template_editor_window.js').read_text(encoding='utf-8')
    assert '[hidden]{display:none!important}' in (root/'template-editor.html').read_text(encoding='utf-8')
