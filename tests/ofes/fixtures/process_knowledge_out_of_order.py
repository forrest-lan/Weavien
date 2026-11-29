import json
import sys

print(json.dumps({"type": "ready", "element_id": "weavien.knowledge", "version": "1.0.0"}), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    print(json.dumps({"id": "unknown-future-request", "ok": True,
                      "result": {"results": []}}), flush=True)
    print(json.dumps({"id": request["id"], "ok": True,
                      "result": {"results": []}}), flush=True)
