import pytest
from weavien.contracts import PluginManifest, PluginCapability, PluginType, DocumentSnapshot
from weavien.core.kernel import WeavienKernel
from weavien.core.workspace import DocumentWorkspace
from weavien.core.plugin_runtime import Plugin
from weavien.core.format_router import FormatParserRouter

class Parser:
    def __init__(self, name): self.name = name
    def parse(self, snapshot): return (self.name, snapshot.revision)

def plugin(name, parser):
    return Plugin(PluginManifest(id='test.'+name, name=name, version='1.0', type=PluginType.LANGUAGE, capabilities=(PluginCapability.STRUCTURE,)), lambda context: None, format_parsers=((name, parser),))

def test_runtime_lifecycle_and_format_routing():
    runtime = WeavienKernel(DocumentWorkspace('text')).plugins
    md, org = Parser('markdown'), Parser('org')
    runtime.install_many((plugin('markdown', md), plugin('org', org)))
    runtime.activate('test.markdown'); runtime.activate('test.org')
    router = FormatParserRouter(runtime.content)
    def snap(path, metadata=None):
        return DocumentSnapshot('main','text',2,2,path=path,metadata=metadata or {})
    assert router.parse(snap('a.md')) == ('markdown',2)
    assert router.parse(snap('a.org')) == ('org',2)
    assert router.parse(snap('a.md',{'format':'org'})) == ('org',2)
    runtime.deactivate('test.org')
    with pytest.raises(LookupError): router.parse(snap('a.org'))
    assert router.parse(snap('a.md')) == ('markdown',2)
    runtime.activate('test.org')
    assert router.parse(snap('a.org')) == ('org',2)

def test_conflict_rolls_back_activation():
    runtime = WeavienKernel(DocumentWorkspace('text')).plugins
    runtime.install_many((plugin('org', Parser('one')), plugin('other', Parser('two'))))
    runtime.activate('test.org')
    other = runtime._records['test.other'].plugin
    from dataclasses import replace
    runtime._records['test.other'].plugin = replace(other, format_parsers=(('org', Parser('two')),))
    with pytest.raises(ValueError, match='already registered'):
        runtime.activate('test.other')
    assert runtime.state('test.other') == 'installed'
    assert runtime.content.format_ids() == ('org',)
