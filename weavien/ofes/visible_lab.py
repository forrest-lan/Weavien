"""Safe, visible OFES durability experiments for the desktop lab.

All experiments use isolated temporary directories and synthetic snapshots.
They never touch the user's workspace, documents, model, or production recovery DB.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from .recovery import (
    DurableCheckpointStore,
    HMACSnapshotAuthenticator,
    RecoveryJournal,
    RecoveryManager,
)


def _snapshot(runtime_id: str = "lab-runtime", sequence: int = 1) -> dict[str, Any]:
    return {
        "snapshot_version": 1,
        "runtime_id": runtime_id,
        "checkpoint_sequence": sequence,
        "manifests": [],
        "relations": [],
        "leases": [],
        "faults": [],
    }


def _result(name: str, passed: bool, detail: str, elapsed_ms: float) -> dict[str, Any]:
    return {
        "id": name,
        "name": name,
        "status": "passed" if passed else "failed",
        "detail": detail,
        "elapsed_ms": round(elapsed_ms, 2),
    }


def run_visible_durability_suite() -> dict[str, Any]:
    """Run deterministic, isolated durability checks and return UI-safe evidence."""
    results: list[dict[str, Any]] = []
    started = time.perf_counter()

    def run(name, fn):
        before = time.perf_counter()
        try:
            detail = fn()
            results.append(_result(name, True, str(detail), (time.perf_counter() - before) * 1000))
        except Exception as exc:  # report an experiment failure as data
            results.append(_result(name, False, f"{type(exc).__name__}: {exc}",
                                   (time.perf_counter() - before) * 1000))

    with tempfile.TemporaryDirectory(prefix="weavien-ofes-lab-") as temp:
        base = Path(temp)

        def durable_restart():
            db = base / "restart.sqlite3"
            first = DurableCheckpointStore(db)
            seq = first.reserve_sequence("lab-scope")
            first.check_and_advance("lab-scope", seq, "digest-one")
            second = DurableCheckpointStore(db)
            high = second.high_water("lab-scope")
            assert high == (seq, "digest-one"), f"persisted high-water mismatch: {high!r}"
            return f"RecoveryManager/Store 重建后仍读取到 sequence={high[0]}"

        def old_checkpoint_replay():
            db = base / "replay.sqlite3"
            store = DurableCheckpointStore(db)
            s1 = store.reserve_sequence("lab-scope")
            store.check_and_advance("lab-scope", s1, "digest-1")
            s2 = store.reserve_sequence("lab-scope")
            store.check_and_advance("lab-scope", s2, "digest-2")
            manager = RecoveryManager(checkpoint_store=store, recovery_scope_id="lab-scope")
            try:
                manager._check_replay(_snapshot(sequence=s1))
            except ValueError as exc:
                assert "replay" in str(exc), str(exc)
                return f"旧 sequence={s1} 被拒绝；当前高水位={s2}"
            raise AssertionError("旧检查点未被拒绝")

        def hmac_tamper():
            key = b"visible-ofes-lab-host-key-" + (b"x" * 32)
            auth = HMACSnapshotAuthenticator(key)
            journal = RecoveryJournal(auth)
            path = base / "signed.json"
            original = _snapshot()
            journal.save(path, original)
            envelope = json.loads(path.read_text(encoding="utf-8"))
            envelope["snapshot"]["runtime_id"] = "forged-runtime"
            canonical = json.dumps(envelope["snapshot"], sort_keys=True, ensure_ascii=False,
                                   separators=(",", ":"), allow_nan=False).encode("utf-8")
            envelope["sha256"] = hashlib.sha256(canonical).hexdigest()
            path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
            try:
                journal.load(path)
            except ValueError as exc:
                assert "authentication" in str(exc), str(exc)
                return "内容摘要已同步篡改，但原 HMAC 不匹配，认证拒绝"
            raise AssertionError("篡改快照通过了认证")

        def partial_metadata():
            path = base / "partial.json"
            partial = _snapshot()
            partial.pop("checkpoint_sequence")
            try:
                RecoveryJournal().save(path, partial)
            except ValueError as exc:
                assert "incomplete_recovery_identity_metadata" in str(exc), str(exc)
                return "仅有 runtime_id 的不完整新版快照被拒绝，未降级为旧格式"
            raise AssertionError("不完整身份元数据被接受")

        def concurrent_process_sequences():
            db = base / "concurrent.sqlite3"
            # Each worker is a separate OS process and opens its own SQLite connection.
            worker = base / "worker.py"
            worker.write_text(
                "import sys\n"
                "from weavien.ofes.recovery import DurableCheckpointStore\n"
                "db, scope, count, out = sys.argv[1:]\n"
                "store = DurableCheckpointStore(db)\n"
                "values = [store.reserve_sequence(scope) for _ in range(int(count))]\n"
                "open(out, 'w', encoding='utf-8').write(','.join(map(str, values)))\n",
                encoding="utf-8",
            )
            outputs = [base / f"worker-{i}.txt" for i in range(4)]
            env = dict(os.environ)
            project_root = str(Path(__file__).resolve().parents[2])
            env["PYTHONPATH"] = project_root + os.pathsep + env.get("PYTHONPATH", "")
            processes = [
                subprocess.Popen(
                    [sys.executable, "-S", str(worker), str(db), "shared-scope", "10", str(out)],
                    cwd=project_root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True,
                )
                for out in outputs
            ]
            failures = []
            for proc in processes:
                try:
                    stdout, stderr = proc.communicate(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    stdout, stderr = proc.communicate()
                    failures.append("worker timeout")
                    continue
                if proc.returncode:
                    failures.append((stderr or stdout or f"exit {proc.returncode}")[-1200:])
            assert not failures, "; ".join(failures)
            values = []
            for out in outputs:
                values.extend(int(x) for x in out.read_text(encoding="utf-8").split(",") if x)
            assert len(values) == 40, f"expected 40 sequences, got {len(values)}"
            assert len(set(values)) == 40, "duplicate sequence allocated"
            assert sorted(values) == list(range(1, 41)), f"sequence gap: {sorted(values)}"
            return "4 个独立 OS 进程并发分配 40 个序号：无重复、无遗漏"

        run("持久化检查点", durable_restart)
        run("旧快照防重放", old_checkpoint_replay)
        run("HMAC 篡改检测", hmac_tamper)
        run("新版元数据完整性", partial_metadata)
        run("跨进程并发序号", concurrent_process_sequences)

    passed = sum(x["status"] == "passed" for x in results)
    failed = len(results) - passed
    return {
        "ok": failed == 0,
        "suite": "OFES 2.1.2 Durable Autonomy · Visible Lab",
        "passed": passed,
        "failed": failed,
        "total": len(results),
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        "results": results,
        "safety": "全部实验使用临时目录与合成数据，不访问用户文档、工作区或生产恢复数据库。",
    }
