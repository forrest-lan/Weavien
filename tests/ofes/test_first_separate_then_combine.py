from weavien.ofes import (
    Composition, CompositionStep, ElementManifest, ElementRegistry,
    FunctionalElement, InvocationContext, OperationContract,
)


def make_elements():
    # These adapters deliberately know nothing about one another.
    documents = {"draft.md": "Weavien explores autonomous functional elements."}
    saved = {}

    document = FunctionalElement(
        ElementManifest("document.local", "1", "Local document source", (
            OperationContract("document.read", {"document_id": "string"}, {"text": "string"}),
        )),
        {"document.read": lambda args: {"text": documents[args["document_id"]]}},
    )
    ai = FunctionalElement(
        ElementManifest("ai.summarizer", "1", "Summarizer", (
            OperationContract("text.summarize", {"text": "string"}, {"summary": "string"}),
        )),
        {"text.summarize": lambda args: {"summary": "SUMMARY: " + args["text"]}},
    )
    storage = FunctionalElement(
        ElementManifest("storage.local", "1", "Local result storage", (
            OperationContract("data.write", {"path": "string", "content": "string"},
                              {"saved": "boolean"}, permissions=("file.write",), side_effects=True),
        )),
        {"data.write": lambda args: (saved.__setitem__(args["path"], args["content"]) or {"saved": True})},
    )
    return document, ai, storage, documents, saved


def test_elements_are_independent_before_composition():
    document, ai, storage, _, saved = make_elements()
    assert document.invoke("document.read", {"document_id": "draft.md"})["text"].startswith("Weavien")
    assert ai.invoke("text.summarize", {"text": "independent input"})["summary"] == "SUMMARY: independent input"
    try:
        storage.invoke("data.write", {"path": "x.md", "content": "x"})
    except PermissionError as exc:
        assert "file.write" in str(exc)
    else:
        raise AssertionError("storage write must require permission")
    assert saved == {}


def test_discover_and_compose_without_merging_element_implementations():
    document, ai, storage, _, saved = make_elements()
    registry = ElementRegistry()
    for element in (document, ai, storage):
        registry.register(element)

    assert [item["element_id"] for item in registry.discover("text.summarize")] == ["ai.summarizer"]

    composition = Composition(
        "workflow.document-summary", "Document summary workflow", registry,
        input_schema={"document_id": "string", "output_path": "string"},
        steps=(
            CompositionStep("document.local", "document.read", (
                ("document_id", "input", "document_id"),
            )),
            CompositionStep("ai.summarizer", "text.summarize", (
                ("text", "previous", "text"),
            )),
            CompositionStep("storage.local", "data.write", (
                ("path", "input", "output_path"),
                ("content", "previous", "summary"),
            )),
        ),
        output_schema={"saved": "boolean"},
    )
    result = composition.invoke(
        {"document_id": "draft.md", "output_path": "draft.summary.md"},
        InvocationContext(permissions=frozenset({"file.write"}), invocation_id="test-1"),
    )
    assert result == {"saved": True}
    assert saved["draft.summary.md"].startswith("SUMMARY: Weavien")
    assert composition.describe()["members"] == ["document.local", "ai.summarizer", "storage.local"]
    assert len(registry.relations) == 2
    composition.dissolve()
    assert registry.relations == ()
    assert registry.element_ids == ("ai.summarizer", "document.local", "storage.local")


def test_dissolving_composition_does_not_destroy_independent_elements():
    document, ai, storage, _, _ = make_elements()
    registry = ElementRegistry()
    for element in (document, ai, storage):
        registry.register(element)
    composition = Composition(
        "workflow.temp", "Temporary workflow", registry,
        input_schema={"text": "string"},
        steps=(CompositionStep("ai.summarizer", "text.summarize", (("text", "input", "text"),)),),
        output_schema={"summary": "string"},
    )
    assert composition.invoke({"text": "still here"}) == {"summary": "SUMMARY: still here"}

    # Removing the composite relationship leaves all member elements intact.
    assert registry.element_ids == ("ai.summarizer", "document.local", "storage.local")
    assert registry.get("ai.summarizer").invoke("text.summarize", {"text": "independent"}) == {
        "summary": "SUMMARY: independent"
    }
    registry.unregister("ai.summarizer")
    assert registry.element_ids == ("document.local", "storage.local")
    assert registry.get("document.local").invoke("document.read", {"document_id": "draft.md"})["text"].startswith("Weavien")


def test_relation_contract_rejects_incompatible_types():
    from weavien.ofes import Relation
    document, ai, storage, _, _ = make_elements()
    registry = ElementRegistry()
    for element in (document, ai, storage):
        registry.register(element)
    try:
        registry.relate(Relation("storage.local", "data.write", "ai.summarizer", "text.summarize",
                                 (("text", "saved"),)))
    except (TypeError, ValueError):
        pass
    else:
        raise AssertionError("incompatible relation must be rejected")
