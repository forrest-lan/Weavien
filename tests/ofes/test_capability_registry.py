from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.registry import CapabilityRegistry


def manifest(version="1.0.0", input_type="string"):
    return ElementManifest(
        id="weavien.knowledge", version=version, name="Knowledge",
        operations=(OperationContract(
            id="knowledge.discover",
            inputs={"query": input_type, "limit": "integer"},
            outputs={"results": "array"},
        ),),
    )


def test_registry_discovers_by_capability_contract_not_provider_name():
    registry = CapabilityRegistry()
    registry.register("local-rag", manifest(), metadata={"transport": "in-process"})
    registry.register("process-provider", manifest("2.0.0"), metadata={"transport": "stdio"})
    found = registry.discover("knowledge.discover",
                              inputs={"query": "string", "limit": "integer"},
                              outputs={"results": "array"})
    assert [record.provider_id for record in found] == ["local-rag", "process-provider"]


def test_registry_tracks_offline_and_heartbeat_without_deleting_identity():
    registry = CapabilityRegistry()
    registry.register("local-rag", manifest())
    offline = registry.mark_offline("local-rag")
    assert offline.state == "offline"
    assert registry.discover("knowledge.discover") == ()
    assert registry.discover("knowledge.discover", include_offline=True)[0].provider_id == "local-rag"
    assert registry.heartbeat("local-rag").state == "online"


def test_registry_rejects_duplicate_online_provider_and_allows_rejoin():
    registry = CapabilityRegistry()
    registry.register("provider", manifest())
    try:
        registry.register("provider", manifest())
        assert False, "duplicate provider should fail"
    except ValueError as exc:
        assert "provider_already_online" in str(exc)
    registry.mark_offline("provider")
    registry.register("provider", manifest("2.0.0"))
    assert registry.get("provider").manifest.version == "2.0.0"
