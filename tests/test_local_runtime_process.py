import os
import sys
import time
from pathlib import Path

import pytest

from services.ai.providers.local_runtime import LocalRuntimeError, OwnedProcess


def test_missing_runtime_fails_without_spawning(tmp_path):
    runtime = OwnedProcess(tmp_path / "missing.exe")
    with pytest.raises(LocalRuntimeError) as error:
        runtime.start([])
    assert error.value.code == "runtime_missing"
    assert runtime.snapshot().state == "stopped"


@pytest.mark.skipif(os.name == "nt", reason="uses a POSIX executable fixture")
def test_owned_process_start_snapshot_and_stop(tmp_path):
    executable = Path(sys.executable)
    runtime = OwnedProcess(executable, log_path=tmp_path / "runtime.log")
    started = runtime.start(["-c", "import time; time.sleep(30)"])
    assert started.pid is not None
    assert started.state == "starting"
    assert runtime.snapshot().pid == started.pid
    stopped = runtime.stop(timeout=2)
    assert stopped.state == "stopped"
    assert stopped.pid is None


@pytest.mark.skipif(os.name == "nt", reason="uses a POSIX executable fixture")
def test_stop_is_idempotent(tmp_path):
    runtime = OwnedProcess(sys.executable)
    first = runtime.stop()
    second = runtime.stop()
    assert first.state == second.state == "stopped"

