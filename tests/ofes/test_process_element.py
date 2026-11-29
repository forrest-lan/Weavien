import sys
from pathlib import Path

import pytest

from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.process import ProcessElement


def knowledge_manifest():
    return ElementManifest(
        id="weavien.knowledge", version="1.0.0", name="Process Knowledge",
        operations=(OperationContract(
            id="knowledge.discover",
            inputs={"query": "string", "limit": "integer"},
            outputs={"results": "array"},
        ),),
    )


def test_process_element_handshake_invocation_and_contract_validation():
    worker = Path(__file__).parent / "fixtures" / "process_knowledge_provider.py"
    element = ProcessElement(knowledge_manifest(), [sys.executable, "-u", str(worker)])
    try:
        assert element.is_alive
        result = element.invoke("knowledge.discover", {"query": "OFES", "limit": 3})
        assert result["results"][0]["path"] == "memory://process/research-17"
        assert result["results"][0]["sourceKind"] == "process"
    finally:
        element.close()
    assert not element.is_alive


def test_process_element_rejects_contract_mismatch():
    worker = Path(__file__).parent / "fixtures" / "process_knowledge_provider.py"
    wrong = ElementManifest(
        id="wrong.id", version="1.0.0", name="Wrong",
        operations=(OperationContract(id="knowledge.discover",
            inputs={"query": "string", "limit": "integer"}, outputs={"results": "array"}),),
    )
    with pytest.raises(RuntimeError, match="handshake_mismatch"):
        ProcessElement(wrong, [sys.executable, "-u", str(worker)])


def test_process_element_rejects_invalid_payload_before_transport():
    worker = Path(__file__).parent / "fixtures" / "process_knowledge_provider.py"
    element = ProcessElement(knowledge_manifest(), [sys.executable, "-u", str(worker)])
    try:
        with pytest.raises(TypeError, match="input_invalid_type"):
            element.invoke("knowledge.discover", {"query": "OFES", "limit": "three"})
    finally:
        element.close()
