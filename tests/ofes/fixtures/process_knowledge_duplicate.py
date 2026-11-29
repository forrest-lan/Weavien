import json
import sys

print(json.dumps({"type": "ready", "element_id": "weavien.knowledge", "version": "1.0.0"}), flush=True)
previous = None
for line in sys.stdin:
    request = json.loads(line)
    if previous is not None:
        print(json.dumps(previous), flush=True)
    response = {"id": request["id"], "ok": True,
                "result": {"results": [{"query": request["payload"]["query"]}]}}
    print(json.dumps(response), flush=True)
    previous = response
