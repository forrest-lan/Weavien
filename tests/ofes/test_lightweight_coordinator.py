from weavien.ofes import (
    ElementManifest, FunctionalElement, LocalEndpointDirectory, OFESCoordinator,
    OperationContract, RelationSpec, RelationState,
)


def _element(element_id, operation_id, inputs, outputs, handler):
    return FunctionalElement(
        ElementManifest(element_id, "1.0", element_id, (
            OperationContract(operation_id, inputs, outputs),
        )),
        {operation_id: handler},
    )


def test_coordinator_only_knows_manifests_and_endpoint_runs_outside_it():
    source = _element("source", "read", {"key": "string"}, {"text": "string"},
                      lambda args: {"text": args["key"]})
    target = _element("target", "consume", {"content": "string"}, {"ok": "boolean"},
                      lambda args: {"ok": args["content"] == "hello"})
    coordinator = OFESCoordinator()
    endpoints = LocalEndpointDirectory()
    for element in (source, target):
        coordinator.register(element.manifest)
        endpoints.attach(element)

    assert [x["element_id"] for x in coordinator.discover("read")] == ["source"]
    # Invocation is resolved by the data-plane directory, not the coordinator.
    payload = endpoints.invoke("source", "read", {"key": "hello"})
    assert endpoints.invoke("target", "consume", {"content": payload["text"]}) == {"ok": True}


def test_relation_lifecycle_requires_authorization_and_preserves_endpoints():
    source = _element("source", "read", {}, {"text": "string"}, lambda _: {"text": "x"})
    target = _element("target", "consume", {"content": "string"}, {"ok": "boolean"},
                      lambda args: {"ok": bool(args["content"])})
    coordinator = OFESCoordinator()
    endpoints = LocalEndpointDirectory()
    for element in (source, target):
        coordinator.register(element.manifest)
        endpoints.attach(element)

    proposed = coordinator.propose_relation(RelationSpec(
        "source", "read", "target", "consume", (("content", "text"),)
    ))
    assert proposed.state == RelationState.PROPOSED
    try:
        coordinator.activate_relation(proposed.id, authorized=False)
    except PermissionError:
        pass
    else:
        raise AssertionError("authorization must be required")

    active = coordinator.establish_relation(proposed.id, authorized_by="test-user")
    assert active.state == RelationState.ACTIVE
    dissolved = coordinator.dissolve_relation(proposed.id)
    assert dissolved.state == RelationState.DISSOLVED
    assert endpoints.invoke("source", "read", {}) == {"text": "x"}
    assert endpoints.invoke("target", "consume", {"content": "still alive"}) == {"ok": True}


def test_unregister_suspends_relationship_without_destroying_remote_endpoint():
    source = _element("source", "read", {}, {"text": "string"}, lambda _: {"text": "x"})
    target = _element("target", "consume", {"content": "string"}, {"ok": "boolean"},
                      lambda args: {"ok": bool(args["content"])})
    coordinator = OFESCoordinator()
    endpoints = LocalEndpointDirectory()
    for element in (source, target):
        coordinator.register(element.manifest)
        endpoints.attach(element)
    relation = coordinator.propose_relation(RelationSpec(
        "source", "read", "target", "consume", (("content", "text"),)
    ))
    coordinator.establish_relation(relation.id, authorized_by="test-user")
    coordinator.unregister("source")
    assert coordinator.relations()[0].state == RelationState.SUSPENDED
    # Registry presence and endpoint lifecycle are separate decisions.
    assert endpoints.invoke("source", "read", {}) == {"text": "x"}
