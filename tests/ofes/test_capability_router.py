import pytest

from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.element import FunctionalElement
from weavien.ofes.registry import CapabilityRegistry, CapabilityRouter


def provider(name, *, fail=False, side_effects=False, value='ok'):
    manifest = ElementManifest(
        id='weavien.knowledge', version='1.0.0', name=name,
        operations=(OperationContract(
            id='knowledge.discover',
            inputs={'query': 'string'}, outputs={'results': 'array'},
            side_effects=side_effects,
        ),),
    )
    def discover(payload):
        if fail:
            raise RuntimeError(f'{name}_offline')
        return {'results': [{'provider': name, 'query': payload['query'], 'value': value}]}
    return FunctionalElement(manifest, {'knowledge.discover': discover})


def test_router_selects_provider_by_priority_and_contract():
    router = CapabilityRouter(CapabilityRegistry())
    router.attach('cloud', provider('cloud'), metadata={'priority': '20', 'transport': 'process'})
    router.attach('local', provider('local'), metadata={'priority': '5', 'transport': 'in-process'})
    found = router.discover('knowledge.discover', inputs={'query': 'string'}, outputs={'results': 'array'})
    assert [r.provider_id for r in found] == ['local', 'cloud']
    result = router.invoke('knowledge.discover', {'query': 'test'})
    assert result['results'][0]['provider'] == 'local'


def test_router_fails_over_only_when_explicitly_allowed_for_read_only_operation():
    registry = CapabilityRegistry()
    router = CapabilityRouter(registry)
    router.attach('primary', provider('primary', fail=True), metadata={'priority': '1'})
    router.attach('backup', provider('backup', value='backup-result'), metadata={'priority': '2'})

    with pytest.raises(RuntimeError, match='primary_offline'):
        router.invoke('knowledge.discover', {'query': 'test'})
    assert registry.get('primary').state == 'offline'

    # Bring primary back only to show explicit retry behavior is deterministic.
    registry.heartbeat('primary')
    result = router.invoke('knowledge.discover', {'query': 'test'}, retry_safe=True)
    assert result['results'][0]['provider'] == 'backup'
    assert registry.get('primary').state == 'offline'


def test_router_never_retries_side_effecting_operation():
    router = CapabilityRouter(CapabilityRegistry())
    router.attach('writer-a', provider('writer-a', fail=True, side_effects=True), metadata={'priority': '1'})
    router.attach('writer-b', provider('writer-b', side_effects=True), metadata={'priority': '2'})
    with pytest.raises(ValueError, match='side_effecting_operation_forbidden'):
        router.invoke('knowledge.discover', {'query': 'write'}, retry_safe=True)
    with pytest.raises(RuntimeError, match='writer-a_offline'):
        router.invoke('knowledge.discover', {'query': 'write'})


def test_router_reports_unavailable_when_no_provider_matches():
    router = CapabilityRouter(CapabilityRegistry())
    with pytest.raises(RuntimeError, match='capability_unavailable'):
        router.invoke('knowledge.discover', {'query': 'none'})
