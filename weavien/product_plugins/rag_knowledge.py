"""RAG product plugin: separate note and reference-knowledge indexes.

Notes are indexed from the configured note workspace and DocumentCapability
events. Reference sources are read from explicit folders and never modified.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import shutil

from services.knowledge import RagBridge, RagService
from services.knowledge.source_registry import KnowledgeSourceRegistry
from services.markdown_standardization import MarkdownStandardizationService
from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import AgentTool, Plugin


def sync_notes(service: RagService, note_space, source_registry: KnowledgeSourceRegistry) -> dict:
    """Synchronize the active NoteSpace through the product's note index path."""
    if note_space is None:
        return {"ok": True, "directory": None, "queued": 0}
    files = note_space.list_files()
    queued = 0
    for item in files:
        try:
            service.queue_note_file(item["path"], item.get("title") or "")
            queued += 1
        except Exception:
            continue
    directory = note_space.configured_directory()
    if directory:
        metadata = note_space.workspace_metadata() if hasattr(note_space, "workspace_metadata") else None
        if metadata:
            source_registry.register_workspace(metadata, directory)
    removed = 0
    if directory:
        paths = [item["path"] for item in files]
        removed = service.notes.prune_sources_under(directory, paths)
        # A workspace switch must not leave the previous workspace
        # retrievable: drop note rows outside the active workspace too.
        removed += service.notes.prune_sources_outside(directory, paths)
    else:
        # No workspace configured means no note scope; keep notes empty.
        removed = service.notes.prune_all_note_sources()
    return {"ok": True, "directory": directory, "queued": queued,
            "removed": removed, "scope": directory or ""}


def build_rag_knowledge_plugin(
    db_path: str | Path,
    standardizer: MarkdownStandardizationService | None = None,
    *,
    notes_db_path: str | Path | None = None,
    bridge: RagBridge | None = None,
    note_space=None,
    document_importer=None,
    imported_sources_dir: str | Path | None = None,
    source_registry_path: str | Path | None = None,
) -> Plugin:
    knowledge_db = Path(db_path)
    note_db = Path(notes_db_path) if notes_db_path else knowledge_db.with_name("notes-index.sqlite3")
    rag_bridge = bridge or RagBridge()
    service_ref: dict[str, RagService | None] = {"service": None}
    context_ref: dict[str, object] = {"context": None}
    source_registry = KnowledgeSourceRegistry(
        source_registry_path or knowledge_db.parent / "source-registry.json"
    )
    source_jobs: dict[str, str] = {}

    def current_service() -> RagService:
        service = service_ref["service"]
        if service is None:
            raise RuntimeError("knowledge_index_unavailable")
        return service

    def close_service() -> None:
        service = service_ref.pop("service", None)
        if service is not None:
            rag_bridge.unbind(service)
            rag_bridge.unbind_workspace()
            service.close()

    def queue_document(document_id: str) -> None:
        try:
            document = context_ref["context"].documents.read_document(str(document_id))
            current_service().queue_note(
                document.id, document.revision,
                document.title or document.filename or document.id,
                document.source.text, path=document.path,
            )
        except Exception:
            return

    def sync_notes_command():
        return sync_notes(current_service(), note_space, source_registry)

    def activate(context):
        service = RagService(knowledge_db, note_db, standardizer)
        service_ref["service"] = service
        context_ref["context"] = context
        rag_bridge.bind(service)
        rag_bridge.bind_workspace(note_space, sync_notes_command)
        try:
            context.register_service("knowledge.provider", service)

            def overview(document_id=None):
                sources = service.knowledge.list_sources().get("sources", [])
                return {
                    "ok": True,
                    "sourceCount": len(sources),
                    "chunks": sum(int(item.get("chunks", 0)) for item in sources),
                    "message": "知识源为只读参考资料；笔记索引由工作区独立维护。",
                }

            context.register_command("knowledge.overview", overview)
            context.register_command("knowledge.list_sources", service.knowledge.list_sources)
            def list_registered_sources():
                # Reading the source list reconciles the currently selected
                # Workspace through the existing note-index path.
                sync_notes_command()
                result = source_registry.list_sources()
                note_state = service.note_status()
                for item in result.get("sources", []):
                    if item.get("source_type") == "workspace" and item.get("active"):
                        status = "indexing" if int(note_state.get("pending", 0)) else "ready"
                        source_registry.update_status(item["source_id"], status)
                return source_registry.list_sources()

            context.register_command("knowledge.sources.list", list_registered_sources)

            def add_external_folder(path, recursive=True):
                item = source_registry.register_external_folder(path)
                result = service.start_folder_index(path, recursive=bool(recursive))
                source_registry.update_status(item["source_id"], "indexing")
                if result.get("jobId"):
                    source_jobs[str(result["jobId"])] = item["source_id"]
                return {**result, "source": item}

            def remove_registered_source(source_id):
                listed = source_registry.list_sources().get("sources", [])
                item = next((x for x in listed if x.get("source_id") == str(source_id)), None)
                if not item:
                    return {"ok": False, "error": "source_not_found"}
                if item.get("source_type") == "workspace":
                    return {"ok": False, "error": "workspace_source_cannot_be_removed"}
                root_path = Path(item["source_uri"]).resolve()
                removed = 0
                for row in service.knowledge.list_sources().get("sources", []):
                    candidate = Path(row.get("path") or "").resolve()
                    if candidate == root_path or root_path in candidate.parents:
                        if service.knowledge.remove_source(row["source_id"]).get("ok"):
                            removed += 1
                registry_result = source_registry.remove(source_id)
                return {"ok": True, "removedIndexEntries": removed,
                        "filesDeleted": False, "registry": registry_result}

            def index_external_folder(path, recursive=True):
                item = source_registry.register_external_folder(path)
                result = service.knowledge.index_folder(path, recursive=bool(recursive))
                status = "completed" if result.get("ok") else "completed_with_errors"
                source_registry.update_status(item["source_id"], status, last_indexed=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat())
                return {**result, "source": item}

            context.register_command("knowledge.sources.add_folder", add_external_folder)
            context.register_command("knowledge.sources.index_folder", index_external_folder)
            context.register_command("knowledge.sources.remove", remove_registered_source)
            context.register_command("knowledge.search", service.search_knowledge)

            def discover_related(query: str, limit: int = 5):
                """Evidence only: reuse existing indexes, never synthesize facts."""
                normalized = str(query or "").strip()[:240]
                if not normalized:
                    return {"ok": True, "query": "", "citations": [], "method": "existing-index"}
                citations = service.retrieve("mixed", normalized, limit=max(1, min(int(limit), 8)))
                # A discovery card must have a real, navigable file source.
                supported = [item for item in citations if item.get("path") and item.get("snippet")]
                return {"ok": True, "query": normalized, "citations": supported[:8], "method": "existing-index"}

            context.register_command("knowledge.discover_related", discover_related)
            def import_reference_file(path):
                """Copy an imported reference into a dedicated managed knowledge folder.

                Source files outside the library are never moved or changed. The
                knowledge database records the managed copy as its source path.
                """
                candidate = Path(path).expanduser().resolve(strict=True)
                if not candidate.is_file():
                    raise ValueError("知识源必须是可读取的本地文件")
                if candidate.suffix.lower() not in {".md", ".markdown", ".txt", ".docx", ".docm", ".pdf"}:
                    raise ValueError("仅支持 Markdown、TXT、DOCX、DOCM、PDF")
                if imported_sources_dir is None:
                    raise RuntimeError("未设置知识库导入目录")
                library = Path(imported_sources_dir).expanduser().resolve()
                library.mkdir(parents=True, exist_ok=True)
                # A file already in the library is indexed in place.
                if candidate.parent == library:
                    managed = candidate
                    created = False
                else:
                    # Reimport of the same content is idempotent; different files
                    # bearing the same name get a stable suffix, never overwrite.
                    digest = hashlib.sha256()
                    with candidate.open('rb') as reader:
                        for block in iter(lambda: reader.read(1024 * 1024), b''):
                            digest.update(block)
                    content_id = digest.hexdigest()[:12]
                    managed = library / candidate.name
                    if managed.exists():
                        current = hashlib.sha256(managed.read_bytes()).hexdigest()[:12]
                        if current != content_id:
                            managed = library / f"{candidate.stem}-{content_id}{candidate.suffix}"
                    created = not managed.exists()
                    if created:
                        import tempfile
                        with tempfile.NamedTemporaryFile(mode='wb', dir=library, prefix='.import-', suffix='.tmp', delete=False) as tmp:
                            staged = Path(tmp.name)
                            try:
                                with candidate.open('rb') as src:
                                    shutil.copyfileobj(src, tmp)
                            except Exception:
                                staged.unlink(missing_ok=True)
                                raise
                        try:
                            # Refuse to overwrite a concurrently created destination.
                            if managed.exists():
                                staged.unlink(missing_ok=True)
                                created = False
                            else:
                                staged.rename(managed)
                        finally:
                            staged.unlink(missing_ok=True)
                try:
                    if managed.suffix.lower() in {".md", ".markdown", ".txt"}:
                        result = service.knowledge.import_file(managed)
                    else:
                        if document_importer is None:
                            raise ValueError("文档转换服务不可用")
                        parsed = document_importer.parse(managed)
                        result = service.import_reference_text(
                            parsed.get("title") or managed.stem,
                            parsed.get("markdown") or "",
                            source_path=str(managed),
                            parser_version=parsed.get("parserVersion") or "markitdown:0.1",
                        )
                except Exception:
                    # A failed conversion should not pollute the managed folder.
                    if created:
                        managed.unlink(missing_ok=True)
                    raise
                registered = source_registry.register_external_file(managed, name=managed.name)
                return {**result, "source": registered, "managedPath": str(managed),
                        "sourceCopied": bool(created), "libraryDirectory": str(library)}

            context.register_command("knowledge.import_file", import_reference_file)
            context.register_command("knowledge.index_folder", index_external_folder)
            context.register_command("knowledge.index_folder_start", add_external_folder)
            def source_job_status(job_id):
                result = service.job_status(job_id)
                source_id = source_jobs.get(str(job_id))
                if source_id and result.get("state") in {"completed", "completed_with_errors", "failed", "cancelled"}:
                    status = "completed" if result.get("state") == "completed" else result.get("state")
                    source_registry.update_status(source_id, status)
                return result

            context.register_command("knowledge.index_status", source_job_status)
            context.register_command("knowledge.index_cancel", service.cancel_job)
            context.register_command("knowledge.remove_source", service.knowledge.remove_source)
            context.register_command("knowledge.organize_fragments", service.knowledge.organize_fragments)
            context.register_command("notes.reindex", sync_notes_command)
            context.register_command("notes.status", service.note_status)

            context.register_tool("notes.search", AgentTool(
                id="notes.search",
                name="Search author notes",
                description="Search the indexed note workspace. Results include citation IDs.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "limit": {"type": "integer"},
                        "excludeDocumentId": {"type": "string"},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                permissions=("notes.read",),
                side_effects=False,
                binding="none",
                handler=lambda arguments, _binding: service.search_notes(
                    arguments.get("query", ""),
                    limit=int(arguments.get("limit", 8)),
                    exclude_document_id=arguments.get("excludeDocumentId"),
                ),
            ))
            context.register_tool("knowledge.search", AgentTool(
                id="knowledge.search",
                name="Search reference knowledge",
                description="Search explicitly managed reference sources. Results include citation IDs.",
                parameters={
                    "type": "object",
                    "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
                    "required": ["query"],
                    "additionalProperties": False,
                },
                permissions=("knowledge.read",),
                side_effects=False,
                binding="none",
                handler=lambda arguments, _binding: service.search_knowledge(
                    arguments.get("query", ""), limit=int(arguments.get("limit", 8))
                ),
            ))

            if note_space is not None:
                context.register_tool("notes.read", AgentTool(
                    id="notes.read", name="Read workspace note",
                    description="Read a named Markdown or text note from the explicitly configured workspace; returns source path.",
                    parameters={"type": "object", "properties": {
                        "path": {"type": "string"}, "maxChars": {"type": "integer"}},
                        "required": ["path"], "additionalProperties": False},
                    permissions=("notes.read",), side_effects=False, binding="none",
                    handler=lambda arguments, _binding: note_space.read_note(
                        arguments["path"], arguments.get("maxChars", 5000)),
                ))
                context.register_tool("notes.extract_tasks", AgentTool(
                    id="notes.extract_tasks", name="Extract explicit Markdown tasks",
                    description="Extract checked and unchecked Markdown checkboxes with source line numbers. Never infer undocumented tasks.",
                    parameters={"type": "object", "properties": {
                        "path": {"type": "string"}, "limit": {"type": "integer"}},
                        "required": ["path"], "additionalProperties": False},
                    permissions=("notes.read",), side_effects=False, binding="none",
                    handler=lambda arguments, _binding: note_space.extract_tasks(
                        arguments["path"], arguments.get("limit", 50)),
                ))

            context.register_panel("knowledge.library", {
                "title": "知识库", "surface": "sidebar", "context": "global",
                "command": "knowledge.overview", "kind": "knowledge",
                "actions": [{"title": "重建笔记索引", "command": "notes.reindex"}],
            })
            context.subscribe("document.changed", lambda event: queue_document(event.get("documentId")))
            context.subscribe("document.activated", lambda event: queue_document(event.get("documentId")))

            workspace = context.documents.workspace()
            for document in workspace.documents:
                service.queue_note(
                    document.id, document.revision,
                    document.title or document.filename or document.id,
                    document.source.text, path=document.path,
                )
            try:
                sync_notes_command()
            except Exception:
                pass
        except Exception:
            close_service()
            raise

    def deactivate():
        close_service()
        context_ref["context"] = None

    return Plugin(PluginManifest(
        id="weavien.rag-knowledge", version="0.3.0", name="本地知识库与笔记检索",
        type=PluginType.SERVICE,
        contributes=PluginContributions(
            commands=(
                "knowledge.overview", "knowledge.list_sources", "knowledge.search", "knowledge.discover_related",
                "knowledge.import_file", "knowledge.index_folder", "knowledge.index_folder_start",
                "knowledge.sources.list", "knowledge.sources.add_folder", "knowledge.sources.index_folder",
                "knowledge.sources.remove",
                "knowledge.index_status", "knowledge.index_cancel", "knowledge.remove_source",
                "knowledge.organize_fragments", "notes.reindex", "notes.status",
            ),
            panels=("knowledge.library",),
            services=("knowledge.provider",),
            tools=("notes.search", "knowledge.search", "notes.read", "notes.extract_tasks"),
        ),
        permissions=(
            "document.read", "workspace.read", "document.events",
            "command.register", "service.register", "panel.register", "tool.register",
            "notes.read", "knowledge.read",
        ),
    ), activate, deactivate=deactivate, dispose=deactivate, user_toggleable=True)
