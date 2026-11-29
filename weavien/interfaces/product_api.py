"""Trusted Document lifecycle Interface; plugins receive a smaller capability."""
from typing import Protocol
from weavien.contracts import TextRange
from .offset_space import SourceOffsetSpace, convert_offsets


class DocumentFilesPort(Protocol):
    def open_markdown(self, path: str | None = None) -> dict: ...
    def save_markdown(self, path: str | None, text: str) -> dict: ...


class DocumentAPI:
    def __init__(self, workspace, kernel, files: DocumentFilesPort):
        self._workspace, self._kernel, self._files = workspace, kernel, files

    def new(self):
        return self._kernel.document(self._workspace.new_document().document_id)

    def open(self, path: str):
        result = self._files.open_markdown(path)
        if not result.get('ok') or result.get('cancelled'): return result
        snapshot, reused = self._workspace.open_document(result['text'], path=result['path'])
        return {'ok': True, 'document': self._kernel.document(snapshot.document_id).to_dict(), 'reused': reused}

    def save(self, document_id: str, path: str | None = None):
        snapshot = self._workspace.snapshot(document_id)
        target = path or snapshot.path
        if not target: raise ValueError('save_path_required')
        result = self._files.save_markdown(target, snapshot.text)
        if not result.get('ok') or result.get('cancelled'): return result
        self._workspace.mark_saved(document_id, path=result['path'], saved_revision=snapshot.revision)
        return {'ok': True, 'document': self._kernel.document(document_id).to_dict()}

    def close(self, document_id: str, *, discard: bool = False):
        if self._workspace.snapshot(document_id).dirty and not discard:
            raise ValueError('unsaved_document')
        snapshot, closed = self._workspace.close(document_id)
        self._kernel.forget(closed)
        return self._kernel.document(snapshot.document_id)

    def activate(self, document_id: str):
        self._workspace.activate(document_id)
        return self._kernel.document(document_id)

    def get_source(self, document_id: str): return self._kernel.document(document_id).source
    def get_metadata(self, document_id: str): return self._kernel.document(document_id).metadata
    def get_revision(self, document_id: str): return self._kernel.document(document_id).revision
    def workspace(self): return self._kernel.workspace().to_dict()
    def propose(self, context_id, text, mode='replace', result_complete=True):
        return self._kernel.create_proposal(context_id, text, mode=mode, result_complete=result_complete).to_dict()
    def set_review(self, context_id, issues):
        result = self._kernel.set_review(context_id, issues)
        return {'documentId': result.document_id, 'revision': result.revision,
                'metadataRevision': result.metadata_revision, 'issues': list(result.issues)}
    def update_metadata(self, document_id: str, values: dict, *, expected_revision: int | None = None):
        self._workspace.update_metadata(document_id, values, expected_revision=expected_revision)
        return self._kernel.document(document_id)

    def context(self, document_id: str, revision: int, selection: dict, cursor: int, scope: str, task: str):
        # JS input / output coordinates are UTF-16; Core uses code points.
        snapshot = self._workspace.snapshot(document_id)
        space = SourceOffsetSpace(snapshot.text)
        context = self._kernel.create_context(document_id, revision=revision,
            selection=TextRange(space.to_codepoint(selection['from']), space.to_codepoint(selection['to'])),
            cursor=space.to_codepoint(cursor), scope=scope, task=task)
        payload = context.to_dict()
        payload['selection'] = dict(selection)
        payload['cursor'] = cursor
        payload['offsetSpace'] = 'utf16'
        return payload

    def confirm(self, proposal_id: str): return self._kernel.confirm(proposal_id)

    def apply(self, proposal_id: str, author_confirmation: str):
        request = self._kernel.prepare_apply(proposal_id, author_confirmation)
        snapshot = self._workspace.snapshot(request.document_id)
        return {'documentId': request.document_id, 'baseRevision': request.base_revision,
                'origin': request.origin, 'proposalId': request.transaction_id, 'offsetSpace': 'utf16',
                'mutations': convert_offsets([item.to_dict() for item in request.mutations], snapshot.text, direction='out')}
