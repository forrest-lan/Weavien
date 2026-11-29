import json
import sys

ready = {"type": "ready", "element_id": "weavien.knowledge", "version": "1.0.0"}
if "WEAVIEN_OFES_SESSION_NONCE" in __import__("os").environ:
    ready["session_nonce"] = __import__("os").environ["WEAVIEN_OFES_SESSION_NONCE"]
print(json.dumps(ready), flush=True)
for line in sys.stdin:
    try:
        request = json.loads(line)
        if request.get("type") != "invoke":
            raise ValueError("unknown_message")
        payload = request["payload"]
        result = {"results": [{
            "title": "独立进程知识源",
            "path": "memory://process/research-17",
            "snippet": "该知识单元运行在独立 Python 进程中。",
            "sourceKind": "process",
        }]}
        print(json.dumps({"id": request["id"], "ok": True, "result": result}, ensure_ascii=False), flush=True)
    except Exception as exc:
        print(json.dumps({"id": request.get("id"), "ok": False, "error": str(exc)}), flush=True)
