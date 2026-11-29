"""Source-owned atomic checkpoints, separate from application settings."""
import json
import logging
from pathlib import Path
from threading import Event, Thread

from .workspace import DocumentWorkspace


def restore_workspace(path: Path) -> DocumentWorkspace:
    try:
        return DocumentWorkspace.from_recovery(json.loads(path.read_text(encoding='utf-8')))
    except FileNotFoundError:
        return DocumentWorkspace()
    except (OSError, ValueError, KeyError, TypeError):
        logging.getLogger(__name__).warning('Workspace recovery unavailable; retained original checkpoint', exc_info=True)
        # Preserve the bad checkpoint for inspection before a later write.
        if path.exists():
            backup = path.with_suffix('.invalid.json')
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
        return DocumentWorkspace()


class WorkspaceRecovery:
    def __init__(self, workspace: DocumentWorkspace, path: Path):
        self.workspace, self.path = workspace, path
        self._stop = Event()
        self._last = None
        self._thread = Thread(target=self._loop, daemon=True, name='workspace-recovery')

    def checkpoint(self):
        state = self.workspace.recovery_state()
        # Avoid serializing/copying long Sources to disk when nothing changed.
        signature = (state['activeDocumentId'], tuple(state.get('recentDocuments', [])), repr(state['documentMetadata']), tuple((d['documentId'], d['revision'], d.get('metadataRevision', 0), d['savedRevision'], d['path'], repr(d['metadata'])) for d in state['documents']))
        if signature == self._last:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
        temporary.replace(self.path)
        self._last = signature

    def _loop(self):
        while not self._stop.wait(2):
            try:
                self.checkpoint()
            except Exception:  # noqa: BLE001 - a checkpoint failure must not stop recovery
                logging.getLogger(__name__).exception('Workspace checkpoint failed')

    def start(self):
        self._thread.start()

    def close(self):
        self._stop.set()
        self._thread.join(timeout=5)
        try:
            self.checkpoint()
        except Exception:  # noqa: BLE001 - closing must never raise out of app shutdown
            logging.getLogger(__name__).exception('Final workspace checkpoint failed')
