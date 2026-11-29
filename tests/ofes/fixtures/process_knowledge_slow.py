import json
import sys
import time

print(json.dumps({"type": "ready", "element_id": "weavien.knowledge", "version": "1.0.0"}), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    time.sleep(0.3)
    print(json.dumps({"id": request["id"], "ok": True,
                      "result": {"results": []}}), flush=True)
