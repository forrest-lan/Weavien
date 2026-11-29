"""Product Kernel v1: immutable views of the existing Source authority."""
from dataclasses import dataclass, field
from copy import deepcopy
from typing import Any

from .document import DocumentSnapshot, Mutation, TextRange
from .metadata import document_identity, DocumentMetadata


@dataclass(frozen=True, slots=True)
class SourceState:
    text: str
    revision: int
    saved_revision: int

    @property
    def dirty(self) -> bool:
        return self.revision != self.saved_revision


@dataclass(frozen=True, slots=True)
class Document:
    """A value projection, never a second mutable store or editor buffer."""
    snapshot: DocumentSnapshot = field(repr=False)
    ai_session_id: str | None = None
    review_state: str | None = None

    @property
    def id(self) -> str: return self.snapshot.document_id
    @property
    def path(self) -> str | None: return self.snapshot.path
    @property
    def source(self) -> SourceState:
        return SourceState(self.snapshot.text, self.snapshot.revision, self.snapshot.saved_revision)
    @property
    def revision(self) -> int: return self.snapshot.revision
    @property
    def dirty(self) -> bool: return self.snapshot.dirty
    @property
    def filename(self) -> str: return document_identity(self.snapshot.text, self.path)['filename']
    @property
    def title(self) -> str | None: return self.metadata.get('title') or None
    @property
    def metadata(self) -> dict[str, Any]: return DocumentMetadata.from_source(self.snapshot.text, self.snapshot.metadata).to_dict()
    @property
    def created_at(self) -> str: return self.snapshot.created_at
    @property
    def updated_at(self) -> str: return self.snapshot.updated_at

    def to_dict(self, *, include_source: bool = False) -> dict:
        result = {'id': self.id, 'documentId': self.id, 'path': self.path, 'filename': self.filename,
                  'title': self.title, 'metadata': self.metadata, 'revision': self.revision,
                  'metadataRevision': self.snapshot.metadata_revision, 'dirty': self.dirty,
                  'aiSessionId': self.ai_session_id, 'reviewState': self.review_state,
                  'createdAt': self.created_at, 'updatedAt': self.updated_at}
        if include_source:
            result['source'] = {'text': self.source.text, 'revision': self.revision,
                                'savedRevision': self.snapshot.saved_revision}
        return result


@dataclass(frozen=True, slots=True)
class Workspace:
    documents: tuple[Document, ...]
    active_document_id: str
    recent_documents: tuple[str, ...] = ()
    recovery_version: int = 1

    def to_dict(self) -> dict:
        return {'documents': [doc.to_dict() for doc in self.documents],
                'activeDocumentId': self.active_document_id,
                'recentDocuments': list(self.recent_documents),
                'recoveryState': {'version': self.recovery_version}}


@dataclass(frozen=True, slots=True)
class DocumentContext:
    document_id: str
    revision: int
    metadata_revision: int
    selection: TextRange
    cursor: int
    scope: str
    task: str
    text: str
    metadata: dict[str, Any]
    offset_space: str = 'codepoint'
    id: str = ''

    def to_dict(self) -> dict:
        return {'id': self.id, 'documentId': self.document_id, 'revision': self.revision,
                'metadataRevision': self.metadata_revision, 'selection': self.selection.to_dict(),
                'cursor': self.cursor, 'scope': self.scope, 'task': self.task,
                'text': self.text, 'metadata': deepcopy(self.metadata), 'offsetSpace': self.offset_space}


@dataclass(frozen=True, slots=True)
class Proposal:
    id: str
    document_id: str
    revision: int
    metadata_revision: int
    mutations: tuple[Mutation, ...]
    origin: str
    result_complete: bool = True

    def to_dict(self) -> dict:
        return {'id': self.id, 'documentId': self.document_id, 'revision': self.revision,
                'metadataRevision': self.metadata_revision, 'origin': self.origin,
                'resultComplete': self.result_complete, 'offsetSpace': 'codepoint',
                'mutations': [mutation.to_dict() for mutation in self.mutations]}


@dataclass(frozen=True, slots=True)
class ReviewResult:
    document_id: str
    revision: int
    metadata_revision: int
    issues: tuple[dict[str, Any], ...]

    def status(self, snapshot: DocumentSnapshot) -> str:
        return 'current' if (snapshot.document_id, snapshot.revision, snapshot.metadata_revision) == (
            self.document_id, self.revision, self.metadata_revision) else 'outdated'
