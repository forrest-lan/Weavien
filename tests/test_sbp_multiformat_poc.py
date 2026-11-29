import pytest
from weavien.core.content_registry import ContentRegistry

class Parser:
    def parse(self, snapshot):
        return snapshot

def test_two_formats_independent_and_cleanup():
    registry = ContentRegistry()
    md, org = Parser(), Parser()
    drop_md = registry.register_format_parser('markdown', md)
    drop_org = registry.register_format_parser('org', org)
    assert registry.format_ids() == ('markdown', 'org')
    assert registry.require_format_parser('org') is org
    drop_org(); drop_org()
    assert registry.require_format_parser('markdown') is md
    with pytest.raises(LookupError):
        registry.require_format_parser('org')
    drop_md()
    assert registry.format_ids() == ()

def test_duplicate_registration_cannot_replace_live_parser():
    registry = ContentRegistry()
    original = Parser()
    registry.register_format_parser('org', original)
    with pytest.raises(ValueError):
        registry.register_format_parser('ORG', Parser())
    assert registry.require_format_parser('org') is original

def test_invalid_parser_and_format_rejected():
    registry = ContentRegistry()
    for key, parser in [('', Parser()), ('org', object())]:
        with pytest.raises(ValueError):
            registry.register_format_parser(key, parser)
