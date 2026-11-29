"""Command-line entry for the standalone Knowledge Unit.

Normal Weavien application startup remains ``py app.py``.
"""
from weavien.ofes.knowledge_unit import main


if __name__ == "__main__":
    raise SystemExit(main())
