import json
import sys

print(json.dumps({"type": "ready", "element_id": "weavien.knowledge", "version": "1.0.0"}), flush=True)
# Simulate a provider that disappears after accepting a request but before
# returning a response. This is safe to retry only for read-only operations.
for _line in sys.stdin:
    raise SystemExit(17)
