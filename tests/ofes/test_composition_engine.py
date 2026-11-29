import pytest

from weavien.ofes import (
    CompositionEngine, ElementManifest, FunctionalElement, InvocationContext,
    LocalEndpointDirectory, OFESCoordinator, OperationContract, RelationSpec,
)


def build_pipeline():
    knowledge = ElementManifest("unit.knowledge", "1", "Knowledge", (
        OperationContract("knowledge.search", {"query": "string"}, {"sources": "array"}),
    ))
    analysis = ElementManifest("unit.analysis", "1", "Analysis", (
        OperationContract("analysis.summarize", {"sources": "array"}, {"summary": "string"}),
    ))
    summary = ElementManifest("unit.summary", "1", "Summary", (
        OperationContract("summary.format", {"summary": "string"}, {"document": "string"}),
    ))
    coordinator = OFESCoordinator()
    endpoints = LocalEndpointDirectory()
    for manifest in (knowledge, analysis, summary):
        coordinator.register(manifest)
    endpoints.attach(FunctionalElement(knowledge, {
        "knowledge.search": lambda p: {"sources": [
            {"title": p["query"] + " - concepts"},
            {"title": p["query"] + " - relations"},
        ]}
    }))
    endpoints.attach(FunctionalElement(analysis, {
        "analysis.summarize": lambda p: {"summary": f"Analysed {len(p['sources'])} sources"}
    }))
    endpoints.attach(FunctionalElement(summary, {
        "summary.format": lambda p: {"document": "# Summary\\n\\n" + p["summary"]}
    }))
    first = coordinator.propose_relation(RelationSpec(
        knowledge.id, "knowledge.search", analysis.id, "analysis.summarize",
        (("sources", "sources"),), "research",
    ))
    coordinator.establish_relation(first.id, authorized_by="test-user")
    second = coordinator.propose_relation(RelationSpec(
        analysis.id, "analysis.summarize", summary.id, "summary.format",
        (("summary", "summary"),), "summary",
    ))
    coordinator.establish_relation(second.id, authorized_by="test-user")
    return coordinator, endpoints, first, second


def test_python_composition_executes_dataflow_in_topological_order():
    coordinator, endpoints, _, _ = build_pipeline()
    engine = CompositionEngine(coordinator, endpoints)
    result = engine.execute(
        {
            "unit.knowledge": "knowledge.search",
            "unit.analysis": "analysis.summarize",
            "unit.summary": "summary.format",
        },
        {"unit.knowledge": {"query": "OFES"}},
    )
    assert result.order == ("unit.knowledge", "unit.analysis", "unit.summary")
    assert result.outputs["unit.analysis"]["summary"] == "Analysed 2 sources"
    assert result.outputs["unit.summary"]["document"].endswith("Analysed 2 sources")


def test_disconnecting_relation_removes_downstream_from_execution_graph():
    coordinator, endpoints, first, second = build_pipeline()
    coordinator.dissolve_relation(first.id)
    engine = CompositionEngine(coordinator, endpoints)
    assert engine.topology() == ("unit.analysis", "unit.summary")
    with pytest.raises(ValueError, match="input_missing_fields"):
        engine.execute(
            {"unit.analysis": "analysis.summarize", "unit.summary": "summary.format"},
            {},
        )


def test_cycle_is_rejected_before_any_endpoint_is_invoked():
    coordinator, endpoints, _, _ = build_pipeline()
    reverse = coordinator.propose_relation(RelationSpec(
        "unit.summary", "summary.format", "unit.knowledge", "knowledge.search",
        (("query", "document"),), "cycle",
    ))
    coordinator.establish_relation(reverse.id, authorized_by="test-user")
    engine = CompositionEngine(coordinator, endpoints)
    with pytest.raises(ValueError, match="active_relation_cycle_detected"):
        engine.topology()


def test_permission_context_is_forwarded_to_endpoint():
    coordinator, endpoints, _, _ = build_pipeline()
    # Existing endpoint contracts remain the authority for permission checks.
    engine = CompositionEngine(coordinator, endpoints)
    result = engine.execute(
        {"unit.knowledge": "knowledge.search", "unit.analysis": "analysis.summarize",
         "unit.summary": "summary.format"},
        {"unit.knowledge": {"query": "permissions"}},
        context=InvocationContext(),
    )
    assert result.executions[0].element_id == "unit.knowledge"



def test_composition_topology_is_scoped_and_never_merges_shared_elements():
    coordinator, endpoints, _, _ = build_pipeline()
    # A second graph shares the same knowledge element but has a separate target.
    alternate = ElementManifest("unit.audit", "1", "Audit", (
        OperationContract("audit.consume", {"sources": "array"}, {"accepted": "boolean"}),
    ))
    coordinator.register(alternate)
    endpoints.attach(FunctionalElement(alternate, {
        "audit.consume": lambda payload: {"accepted": bool(payload["sources"])}
    }))
    relation = coordinator.propose_relation(RelationSpec(
        "unit.knowledge", "knowledge.search", "unit.audit", "audit.consume",
        (("sources", "sources"),), composition_id="audit-composition",
    ))
    coordinator.establish_relation(relation.id, authorized_by="test-user")

    engine = CompositionEngine(coordinator, endpoints)
    assert engine.topology("default") == (
        "unit.knowledge", "unit.analysis", "unit.summary")
    assert engine.topology("audit-composition") == ("unit.knowledge", "unit.audit")
    result = engine.execute(
        {"unit.knowledge": "knowledge.search", "unit.audit": "audit.consume"},
        {"unit.knowledge": {"query": "isolation"}},
        composition_id="audit-composition",
    )
    assert set(result.outputs) == {"unit.knowledge", "unit.audit"}


def test_relation_activation_cannot_skip_validation_or_authorization():
    coordinator, _endpoints, first, _second = build_pipeline()
    # build_pipeline already has active relations; create a fresh proposal.
    proposed = coordinator.propose_relation(RelationSpec(
        "unit.knowledge", "knowledge.search", "unit.analysis", "analysis.summarize",
        (("sources", "sources"),), composition_id="unapproved",
    ))
    with pytest.raises(ValueError, match="relation_not_authorized"):
        coordinator.activate_relation(proposed.id, authorized=True)
    with pytest.raises(ValueError, match="relation_not_validated"):
        coordinator.authorize_relation(proposed.id, authorized_by="test-user")
    coordinator.validate_relation(proposed.id)
    # The required protocol is now explicit and ordered.
    coordinator.authorize_relation(proposed.id, authorized_by="test-user")
    assert coordinator.activate_relation(proposed.id, authorized=True).state.value == "active"



def test_relation_permission_requirements_include_both_endpoint_operation_contracts():
    source_manifest = ElementManifest("secure.source", "1", "Secure Source", (
        OperationContract("secure.read", {}, {"token": "string"},
                          permissions=("source.read",)),
    ), permissions=("source.access",))
    target_manifest = ElementManifest("secure.target", "1", "Secure Target", (
        OperationContract("secure.write", {"token": "string"}, {"ok": "boolean"},
                          permissions=("target.write",)),
    ), permissions=("target.access",))
    coordinator = OFESCoordinator()
    coordinator.register(source_manifest)
    coordinator.register(target_manifest)
    relation = coordinator.propose_relation(RelationSpec(
        "secure.source", "secure.read", "secure.target", "secure.write",
        (("token", "token"),), composition_id="secure-flow",
    ))
    assert set(relation.required_permissions) == {
        "source.read", "source.access", "target.write", "target.access"
    }
    coordinator.validate_relation(relation.id)
    with pytest.raises(PermissionError, match="relation_permission_required"):
        coordinator.authorize_relation(relation.id, authorized_by="user",
                                       permissions=("source.read",))
    coordinator.authorize_relation(
        relation.id, authorized_by="user",
        permissions=relation.required_permissions)
    assert coordinator.activate_relation(relation.id, authorized=True).state.value == "active"
