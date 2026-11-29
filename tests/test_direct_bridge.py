import base64
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from hosts.direct_bridge import DirectDocumentTransport, DirectShellAPI, InlineResourceGateway
from weavien.core.workspace import DocumentWorkspace


def test_protocol_preserves_payload_and_serializes_dispatch():
    invoke=Mock(return_value={'ok':True,'snapshot':{'text':'中文'}})
    transport=DirectDocumentTransport(invoke)
    assert transport.invoke('document_snapshot',[])['snapshot']['text']=='中文'
    invoke.assert_called_once_with('document_snapshot',[])
    assert not transport.invoke('document_snapshot',{})['ok']


def test_inline_images_keep_source_and_directory_bounds(tmp_path):
    docs=tmp_path/'notes';docs.mkdir();(docs/'asset.png').write_bytes(b'png bytes')
    outside=tmp_path/'outside.png';outside.write_bytes(b'private')
    public=tmp_path/'public';public.mkdir();(public/'sample.svg').write_text('<svg/>')
    gateway=InlineResourceGateway(tmp_path)
    result=gateway.resolve('asset.png',document_path=str(docs/'note.md'))
    assert result.reference=='asset.png'
    assert base64.b64decode(result.uri.split(',',1)[1])==b'png bytes'
    assert not gateway.resolve('../outside.png',document_path=str(docs/'note.md')).resolved
    assert not gateway.resolve('/public/../outside.png').resolved
    assert gateway.resolve('/public/sample.svg').uri.startswith('data:image/svg+xml;base64,')
    assert gateway.resolve('https://example.com/a.png').uri=='https://example.com/a.png'


def test_help_bridge_has_narrow_allowlist(tmp_path):
    (tmp_path/'docs').mkdir();(tmp_path/'docs'/'AI_PROMPT_GUIDE.md').write_text('# Help')
    bridge=DirectShellAPI(None,DirectDocumentTransport(lambda m,a:{}),tmp_path)
    assert bridge.read_app_text('docs/AI_PROMPT_GUIDE.md')['text']=='# Help'
    assert not bridge.read_app_text('../secret.txt')['ok']
    assert not bridge.read_app_text('config/ai.json')['ok']


def test_bridge_main_never_constructs_http_server(monkeypatch,tmp_path):
    import app
    from runtime import HostRuntime,RuntimeBridge
    host=HostRuntime(tmp_path/'data');monkeypatch.setattr(app,'USER_DATA',tmp_path/'data')
    monkeypatch.setattr(app,'_RUNTIME',host);monkeypatch.setattr(app,'_RUNTIME_BRIDGE',RuntimeBridge(host))
    def forbidden(*a,**k): raise AssertionError('HTTP server must not be constructed')
    monkeypatch.setattr(app,'RuntimeServer',forbidden)
    monkeypatch.setattr(app,'parse_args',lambda:SimpleNamespace(transport='bridge',browser=False,no_debug=True,no_open=True))
    calls=[]
    def launch(url,**kwargs):
        calls.append((url,kwargs))
        assert url is None and '<!doctype html>' in kwargs['html'].lower()
        assert 'template_editor_html' in kwargs
        result=kwargs['direct_transport'].invoke('document_snapshot',[])
        assert result['ok']
    monkeypatch.setattr(app,'run_pywebview',launch)
    app.main();assert len(calls)==1


def test_both_desktop_windows_use_html_without_implicit_local_file_server():
    import inspect
    import app
    source=inspect.getsource(app.run_pywebview)
    assert 'html=html' in source and 'http_server=False' in source
    from hosts.template_editor_window import TemplateEditorWindow
    owner=TemplateEditorWindow(None,None,editor_html='<html>inline</html>')
    assert owner.url is None and owner.html=='<html>inline</html>'


def test_generated_pages_have_no_external_entry_scripts_or_styles():
    from html.parser import HTMLParser
    class Entries(HTMLParser):
        def __init__(self): super().__init__(); self.external=[]
        def handle_starttag(self, tag, attrs):
            attrs=dict(attrs)
            if tag=='script' and 'src' in attrs: self.external.append(attrs['src'])
            if tag=='link' and attrs.get('rel')=='stylesheet': self.external.append(attrs.get('href'))
    root=Path(__file__).parents[1]
    for name in ('main.html','templates.html'):
        html=(root/'public'/'bridge'/name).read_text(encoding='utf-8')
        assert '__WEAVIEN_DIRECT_BRIDGE__=true' in html
        parser=Entries();parser.feed(html);assert not parser.external


def test_ui_bundles_are_allowlisted_compressed_and_small_bootstrap():
    import gzip
    from hosts.direct_bridge import DirectAssetReader
    from hosts.template_editor_window import TemplateEditorAPI
    root=Path(__file__).parents[1];reader=DirectAssetReader(root)
    assert not reader.read('../config/ai.json')['ok']
    for name in ('main','templates'):
        result=reader.read(name);assert result['ok']
        code=gzip.decompress(base64.b64decode(result['data'])).decode()
        assert '__WEAVIEN_DIRECT_BRIDGE__=true' in code
        assert (root/'public'/'bridge'/(name+'.html')).stat().st_size < 1_000_000
    child=TemplateEditorAPI(SimpleNamespace(asset_reader=reader))
    assert child.read_ui_bundle('templates')['ok']
    assert not child.read_ui_bundle('main')['ok']


def test_oversized_local_image_is_rejected_without_reading_bytes(tmp_path,monkeypatch):
    docs=tmp_path/'notes';docs.mkdir();image=docs/'big.png';image.write_bytes(b'12345')
    gateway=InlineResourceGateway(tmp_path);gateway._MAX_IMAGE_BYTES=2
    assert not gateway.resolve('big.png',document_path=str(docs/'note.md')).resolved


def test_generated_bridge_contains_current_workbench_and_knowledge_shell():
    import gzip
    from html.parser import HTMLParser
    from hosts.direct_bridge import DirectAssetReader

    class Ids(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []
            self.menus = []
        def handle_starttag(self, tag, attrs):
            data = dict(attrs)
            if data.get('id'):
                self.ids.append(data['id'])
            if data.get('data-menu'):
                self.menus.append(data['data-menu'])

    root = Path(__file__).parents[1]
    html = (root / 'public' / 'bridge' / 'main.html').read_text(encoding='utf-8')
    for marker in ('id="daily-workbench"', 'id="open-daily-workbench"', 'data-menu="file"'):
        assert marker in html
    source = Ids(); source.feed((root / 'index.html').read_text(encoding='utf-8'))
    bridge = Ids(); bridge.feed(html)
    assert source.ids
    assert set(source.ids) <= set(bridge.ids)
    assert source.menus == bridge.menus == ['file', 'edit', 'format', 'official', 'help']
    assert 'id="open-ofes-workspace"' not in html
    assert 'id="open-ofes-observer"' not in html
    assert 'id="ofes-workspace"' not in html
    code = gzip.decompress((root / 'public' / 'bridge' / 'main.js.gz').read_bytes()).decode('utf-8')
    for marker in ('dailyWorkbench', 'weavien.daily-workbench', 'daily.workbench',
                   'knowledge.remove_source', 'plugin-knowledge-card-actions', 'notes.reindex'):
        assert marker in code
    for marker in ('composition_authorization_required', 'knowledge_index_empty',
                   'knowledge_no_match', 'ofes_collaboration_start',
                   'ofes_collaboration_status'):
        assert marker not in code
    assert DirectAssetReader(root).read('main')['ok']
