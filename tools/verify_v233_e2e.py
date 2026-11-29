"""Run the 2.3.3 RAG -> configured AI -> summary -> FileSystemService chain.

The script uses synthetic temporary content only. It does not read workspace
documents and leaves no report behind.
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime.files import FileSystemService
from runtime.host import HostRuntime
from services.knowledge import RagBridge, RagService
from weavien.ofes.real_capabilities import build_real_workbench


def main() -> int:
    host = HostRuntime(Path.cwd())
    with TemporaryDirectory(prefix="weavien-v233-") as temporary:
        root = Path(temporary)
        rag = RagService(root / "knowledge.sqlite3", root / "notes.sqlite3")
        try:
            source = root / "source.md"
            source.write_text(
                "# OFES evidence\n\nOFES connects autonomous units through explicit, authorized relationships.",
                encoding="utf-8",
            )
            rag.import_reference_text(
                "OFES synthetic evidence", source.read_text(encoding="utf-8"),
                source_path=str(source), parser_version="verify-v233",
            )
            bridge = RagBridge()
            bridge.bind(rag)
            workbench = build_real_workbench(
                bridge, host.ai, FileSystemService(), workspace_root=str(root))
            result = workbench.action("execute", {"topic": "OFES authorized relationships"})
            if result.get("error"):
                raise RuntimeError(result["error"])
            preview = workbench.action("preview_save", {"path": "verified-report.md"})
            if preview.get("error") or preview.get("save", {}).get("exists"):
                raise RuntimeError(preview.get("error") or "unexpected_existing_report")
            saved = workbench.action("save_document", {
                "path": "verified-report.md", "confirmed": True, "overwrite": False,
            })
            report = root / "verified-report.md"
            if saved.get("error") or not report.is_file() or not report.read_text(encoding="utf-8"):
                raise RuntimeError(saved.get("error") or "report_not_written")
            provider = result["execution"]["outputs"]["unit.analysis"]["analysis"]["provider"]
            print({
                "ok": True,
                "realModelOutput": provider.get("realModelOutput") is True,
                "structuredValidated": provider.get("structuredValidated") is True,
                "sources": len(result.get("data_sources") or []),
                "saved": saved.get("save", {}).get("saved") is True,
            })
            return 0
        finally:
            rag.close()
            host.ai.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
