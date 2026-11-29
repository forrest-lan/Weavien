from services.knowledge.local_knowledge import LocalKnowledgeService


def test_external_folder_reindex_updates_and_detects_deletion(tmp_path):
    folder = tmp_path / "authorized-source"
    folder.mkdir()
    source = folder / "reference.md"
    source.write_text("# Weavien\n\nfirst evidence token", encoding="utf-8")
    service = LocalKnowledgeService(tmp_path / "knowledge.sqlite3")
    first = service.index_folder(folder)
    assert first["indexed"] == 1
    assert service.search("first evidence token")["results"]

    source.write_text("# Weavien\n\nupdated evidence token", encoding="utf-8")
    second = service.index_folder(folder)
    assert second["indexed"] == 1
    assert service.search("updated evidence token")["results"]

    source.unlink()
    third = service.index_folder(folder)
    assert third["removed"] == 1
    assert service.search("updated evidence token")["results"] == []


def test_failed_folder_scan_does_not_prune_existing_index(tmp_path, monkeypatch):
    folder = tmp_path / "authorized-source"
    folder.mkdir()
    source = folder / "reference.md"
    source.write_text("# Evidence\n\nkeep this indexed", encoding="utf-8")
    service = LocalKnowledgeService(tmp_path / "knowledge.sqlite3")
    assert service.index_folder(folder)["ok"] is True
    monkeypatch.setattr(service, "import_file", lambda _path: (_ for _ in ()).throw(OSError("read failed")))
    result = service.index_folder(folder)
    assert result["ok"] is False
    assert service.search("keep this indexed")["results"]
