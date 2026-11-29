import sys
from pathlib import Path

from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.element import FunctionalElement
from weavien.ofes.process import ProcessElement
from weavien.ofes.registry import CapabilityRegistry, CapabilityRouter


def knowledge_manifest():
    return ElementManifest(
        id="weavien.knowledge", version="1.0.0", name="Knowledge",
        operations=(OperationContract(
            id="knowledge.discover", inputs={"query": "string"},
            outputs={"results": "array"}, side_effects=False,
        ),),
    )


def test_process_provider_crash_fails_over_to_another_matching_provider():
    fixture_dir = Path(__file__).parent / "fixtures"
    primary = ProcessElement(
        knowledge_manifest(),
        [sys.executable, "-u", str(fixture_dir / "process_knowledge_crash.py")],
    )
    backup = FunctionalElement(
        knowledge_manifest(),
        {"knowledge.discover": lambda payload: {"results": [{
            "provider": "backup", "query": payload["query"]
        }]}},
    )
    registry = CapabilityRegistry()
    router = CapabilityRouter(registry)
    router.attach("process-primary", primary, metadata={"priority": "1", "transport": "stdio"})
    router.attach("local-backup", backup, metadata={"priority": "2", "transport": "in-process"})
    try:
        result = router.invoke("knowledge.discover", {"query": "failover"}, retry_safe=True)
        assert result["results"][0] == {"provider": "backup", "query": "failover"}
        assert registry.get("process-primary").state == "offline"
        assert registry.get("local-backup").state == "online"
    finally:
        primary.close()
