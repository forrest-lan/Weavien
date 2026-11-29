"""Resource and writable paths for the desktop host, including frozen builds."""
import os
import sys
from pathlib import Path

from weavien import __version__ as VERSION

def application_paths(source_root: Path) -> tuple[Path, Path]:
    if not getattr(sys, "frozen", False):
        root = source_root.resolve()
        return root, root
    resources = Path(sys._MEIPASS).resolve()
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        raise RuntimeError("Windows LOCALAPPDATA is unavailable")
    data = Path(local) / "Weavien"
    return resources, data
