"""Document workflows and plugin-facing read/propose capabilities, no GUI."""
from copy import deepcopy
from threading import RLock
from uuid import uuid4

from weavien.contracts import (Document, DocumentContext, Proposal, ReviewResult,
                               CommitRequest, Mutation, TextRange, Workspace)
from weavien.contracts.document import validate_mutation_batch
from weavien.contracts.metadata import DocumentMetadata


class ProductKernel:
    def __init__(self, workspace):
        self._workspace = workspace
        self._lock = RLock()
        self._contexts = {}
        self._proposals = {}
        self._confirmations = {}
        self._sessions = {}
        self._reviews = {}

    def document(self, document_id: str) -> Document:
        with self._lock:
            snapshot = self._workspace.snapshot(document_id)
            review = self._reviews.get(document_id)
            return Document(snapshot, self._sessions.get(document_id), review.status(snapshot) if review else None)

    def workspace(self) -> Workspace:
        model = self._workspace.model()
        return Workspace(tuple(self.document(doc.id) for doc in model.documents),
                         model.active_document_id, model.recent_documents)

    def create_context(self, document_id: str, *, revision: int, selection: TextRange,
                       cursor: int, scope: str, task: str) -> DocumentContext:
        with self._lock:
            snapshot = self._workspace.snapshot(document_id)
            if revision != snapshot.revision:
                raise ValueError('revision_mismatch')
            length = len(snapshot.text)
            if selection.end > length or isinstance(cursor, bool) or not isinstance(cursor, int) or not 0 <= cursor <= length:
                raise ValueError('invalid_context_range')
            if scope == 'selection':
                if not selection.length: raise ValueError('selection_required')
                text = snapshot.text[selection.start:selection.end]
            elif scope == 'preceding':
                text = snapshot.text[max(0, cursor - 2400):cursor]
            elif scope == 'document':
                text = snapshot.text
            else:
                raise ValueError('explicit_scope_required')
            if not isinstance(task, str) or not task.strip():
                raise ValueError('task_required')
            metadata = DocumentMetadata.from_source(snapshot.text, snapshot.metadata).to_dict()
            context = DocumentContext(document_id, revision, snapshot.metadata_revision,
                selection, cursor, scope, task, text, metadata, id=uuid4().hex)
            self._contexts[context.id] = context
            self._sessions.setdefault(document_id, f'ai-{uuid4().hex}')
            return deepcopy(context)

    def _current(self, document_id: str, revision: int, metadata_revision: int):
        snapshot = self._workspace.snapshot(document_id)
        if snapshot.revision != revision: raise ValueError('revision_mismatch')
        if snapshot.metadata_revision != metadata_revision: raise ValueError('metadata_revision_mismatch')
        return snapshot

    def create_proposal(self, context_id: str, text: str, *, mode: str = 'replace',
                        origin: str = 'extension', result_complete: bool = True) -> Proposal:
        with self._lock:
            context = self._contexts[context_id]
            snapshot = self._current(context.document_id, context.revision, context.metadata_revision)
            if not isinstance(text, str): raise ValueError('proposal_text_required')
            if mode == 'insert':
                mutation = Mutation.insert(context.cursor, text)
            elif mode == 'replace' and context.scope == 'selection':
                mutation = Mutation.replace(context.selection.start, context.selection.end, text)
            elif mode == 'replace' and context.scope == 'document':
                mutation = Mutation.replace(0, len(snapshot.text), text)
            else:
                raise ValueError('invalid_output_policy')
            proposal = Proposal(uuid4().hex, context.document_id, context.revision,
                context.metadata_revision, (mutation,), origin, result_complete is True)
            self._proposals[proposal.id] = proposal
            return proposal

    def confirm(self, proposal_id: str) -> str:
        """Trusted author Interface only. Never included in plugin capabilities."""
        with self._lock:
            proposal = self._proposals[proposal_id]
            self._current(proposal.document_id, proposal.revision, proposal.metadata_revision)
            if not proposal.result_complete: raise ValueError('result_incomplete')
            token = uuid4().hex
            self._confirmations[token] = proposal_id
            return token

    def prepare_apply(self, proposal_id: str, confirmation: str) -> CommitRequest:
        """Consume author grant and prepare edits for the native editor workflow.

        Does not commit or change Source: the Editor Adapter applies the returned
        edits with native history, then reconciles through its WorkingJournal.
        """
        with self._lock:
            if self._confirmations.get(confirmation) != proposal_id:
                raise ValueError('author_confirmation_required')
            proposal = self._proposals[proposal_id]
            snapshot = self._current(proposal.document_id, proposal.revision, proposal.metadata_revision)
            if self._workspace.active_document_id != proposal.document_id:
                raise ValueError('document_mismatch')
            if not proposal.result_complete: raise ValueError('result_incomplete')
            mutations = validate_mutation_batch(proposal.mutations, len(snapshot.text))
            del self._confirmations[confirmation]
            del self._proposals[proposal_id]
            return CommitRequest(proposal.document_id, proposal.revision, mutations,
                                 origin=proposal.origin, transaction_id=proposal.id)

    def set_review(self, context_id: str, issues: list[dict]) -> ReviewResult:
        with self._lock:
            context = self._contexts[context_id]
            self._current(context.document_id, context.revision, context.metadata_revision)
            if not isinstance(issues, list) or any(not isinstance(issue, dict) for issue in issues):
                raise ValueError('invalid_review_issues')
            result = ReviewResult(context.document_id, context.revision, context.metadata_revision, tuple(deepcopy(issues)))
            self._reviews[context.document_id] = result
            return deepcopy(result)

    def review(self, document_id: str) -> tuple[ReviewResult | None, str | None]:
        document = self.document(document_id)
        return deepcopy(self._reviews.get(document_id)), document.review_state

    def forget(self, document_id: str) -> None:
        """Called by the Document lifecycle Interface when a document closes."""
        with self._lock:
            self._sessions.pop(document_id, None)
            self._reviews.pop(document_id, None)
            self._contexts = {key: value for key, value in self._contexts.items() if value.document_id != document_id}
            removed = {key for key, value in self._proposals.items() if value.document_id == document_id}
            for key in removed: del self._proposals[key]
            self._confirmations = {key: value for key, value in self._confirmations.items() if value not in removed}


class DocumentCapability:
    """Detached reads and Proposal creation; no store, editor or apply method."""
    __slots__ = ('__kernel', '__origin', '__permissions', '__active', '__contexts', '__proposals')

    def __init__(self, kernel: ProductKernel, origin: str, permissions):
        self.__kernel, self.__origin, self.__permissions = kernel, origin, frozenset(permissions)
        self.__active = True
        self.__contexts, self.__proposals = set(), set()

    def _require(self, permission):
        if not self.__active: raise RuntimeError('extension capability revoked')
        if permission not in self.__permissions: raise PermissionError(permission)

    def _revoke(self):
        self.__active = False
        with self.__kernel._lock:
            for key in self.__contexts: self.__kernel._contexts.pop(key, None)
            for key in self.__proposals: self.__kernel._proposals.pop(key, None)
            self.__kernel._confirmations = {key: value for key, value in self.__kernel._confirmations.items()
                                           if value not in self.__proposals}

    def workspace(self) -> Workspace:
        """Detached workspace snapshot; never exposes the mutable DocumentStore."""
        self._require('workspace.read')
        return deepcopy(self.__kernel.workspace())

    def active_document_id(self) -> str:
        self._require('workspace.read')
        return self.__kernel.workspace().active_document_id

    def read_document(self, document_id: str) -> Document:
        self._require('document.read')
        return self.__kernel.document(document_id)

    def create_context(self, document_id: str, **request) -> DocumentContext:
        self._require('document.read')
        context = self.__kernel.create_context(document_id, **request)
        self.__contexts.add(context.id)
        return context

    def create_proposal(self, context_id: str, text: str, **policy) -> Proposal:
        self._require('proposal.create')
        if context_id not in self.__contexts: raise PermissionError('context owner mismatch')
        proposal = self.__kernel.create_proposal(context_id, text, origin=f'extension:{self.__origin}', **policy)
        self.__proposals.add(proposal.id)
        return proposal
