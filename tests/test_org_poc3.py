from weavien.contracts import DocumentSnapshot, PluginCapability, PluginManifest, PluginType, TextRange
from weavien.core.kernel import WeavienKernel
from weavien.core.workspace import DocumentWorkspace
from weavien.core.plugin_runtime import Plugin
from weavien.core.format_router import FormatParserRouter
from weavien.extensions.org import OrgStructureParser, build_org_plugin


def snap(text, path='notes.org', revision=3):
    return DocumentSnapshot('doc', text, revision, revision, path=path)


def test_org_structure_preserves_source_and_revision():
    source = '* TODO 第一章\n正文\n** DONE 子任务\n* 普通标题\n'
    result = OrgStructureParser().parse(snap(source))
    assert (result.document_id, result.revision, result.source_length) == ('doc', 3, len(source))
    assert [(n.attrs['level'], n.attrs.get('todo'), n.attrs['text']) for n in result.nodes] == [
        (1, 'TODO', '第一章'), (2, 'DONE', '子任务'), (1, None, '普通标题')]
    assert [source[n.source.start:n.source.end] for n in result.nodes] == [
        '* TODO 第一章', '** DONE 子任务', '* 普通标题']
    assert source == '* TODO 第一章\n正文\n** DONE 子任务\n* 普通标题\n'


def test_nonheading_text_and_empty_source():
    assert OrgStructureParser().parse(snap('')).nodes == ()
    assert OrgStructureParser().parse(snap('plain\n * not heading\n')).nodes == ()


def test_heading_levels_and_ranges_keep_todo_visible_content():
    source = '* Alpha\n** TODO Beta\n*** DONE 中文🚀\n'
    nodes = OrgStructureParser().parse(snap(source)).nodes
    assert [node.attrs['level'] for node in nodes] == [1, 2, 3]

    assert nodes[0].source == TextRange(0, 7)
    assert nodes[0].attrs == {
        'level': 1,
        'text': 'Alpha',
        'markerRange': {'from': 0, 'to': 1},
        'contentRange': {'from': 2, 'to': 7},
        'titleRange': {'from': 2, 'to': 7},
    }
    assert nodes[1].source == TextRange(8, 20)
    assert nodes[1].attrs == {
        'level': 2,
        'text': 'Beta',
        'markerRange': {'from': 8, 'to': 10},
        'contentRange': {'from': 11, 'to': 20},
        'titleRange': {'from': 16, 'to': 20},
        'todo': 'TODO',
        'todoRange': {'from': 11, 'to': 15},
    }
    assert nodes[2].source == TextRange(21, 33)
    assert nodes[2].attrs == {
        'level': 3,
        'text': '中文🚀',
        'markerRange': {'from': 21, 'to': 24},
        'contentRange': {'from': 25, 'to': 33},
        'titleRange': {'from': 30, 'to': 33},
        'todo': 'DONE',
        'todoRange': {'from': 25, 'to': 29},
    }


def test_org_lifecycle_and_markdown_routing_unchanged():
    runtime = WeavienKernel(DocumentWorkspace('')).plugins
    class MarkdownStub:
        def parse(self, snapshot):
            return ('markdown', snapshot.text)
    md = Plugin(PluginManifest(id='test.md', version='1', name='MD', type=PluginType.LANGUAGE,
        capabilities=(PluginCapability.STRUCTURE,)), lambda _: None,
        format_parsers=(('markdown', MarkdownStub()),))
    runtime.install_many((md, build_org_plugin()))
    runtime.activate('test.md')
    runtime.activate('weavien.org')
    router = FormatParserRouter(runtime.content)
    assert router.parse(snap('# MD', 'a.md')) == ('markdown', '# MD')
    assert router.parse(snap('* Heading', 'a.org')).nodes[0].attrs['text'] == 'Heading'
    runtime.deactivate('weavien.org')
    assert router.parse(snap('# MD', 'a.md')) == ('markdown', '# MD')
    try:
        router.parse(snap('* Heading', 'a.org'))
    except LookupError:
        pass
    else:
        raise AssertionError('Org parser must be detached')
