"""Owned llama-server process lifecycle primitives.

This module deliberately manages only processes created by this Python
runtime. It does not discover, attach to, or terminate arbitrary
llama-server processes found on the machine.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence


class LocalRuntimeError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ProcessSnapshot:
    state: str
    pid: int | None
    returncode: int | None
    executable: str
    started_at: float | None


class _WindowsJob:
    """Kill-on-close Windows Job Object for one owned process tree."""

    def __init__(self, process: subprocess.Popen):
        if os.name != "nt":
            self.handle = None
            return
        import ctypes
        from ctypes import wintypes

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "ReadOperationCount", "WriteOperationCount",
                "OtherOperationCount", "ReadTransferCount",
                "WriteTransferCount", "OtherTransferCount")]

        class BASIC_LIMIT(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class EXT_LIMIT(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BASIC_LIMIT),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
        info = EXT_LIMIT()
        info.BasicLimitInformation.LimitFlags = 0x00002000  # KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            error = ctypes.get_last_error()
            kernel32.CloseHandle(job)
            raise OSError(error, "SetInformationJobObject failed")
        if not kernel32.AssignProcessToJobObject(job, wintypes.HANDLE(int(process._handle))):
            error = ctypes.get_last_error()
            kernel32.CloseHandle(job)
            raise OSError(error, "AssignProcessToJobObject failed")
        self.handle = job
        self._kernel32 = kernel32

    def close(self):
        if self.handle:
            # KILL_ON_JOB_CLOSE terminates only members of this owned job.
            self._kernel32.CloseHandle(self.handle)
            self.handle = None


class OwnedProcess:
    """Single-instance supervisor for a pinned local inference executable."""

    def __init__(self, executable: str | Path, *, log_path: str | Path | None = None,
                 popen_factory: Callable = subprocess.Popen):
        self.executable = Path(executable).expanduser().resolve()
        self.log_path = Path(log_path).expanduser() if log_path else None
        self._popen_factory = popen_factory
        self._process = None
        self._job = None
        self._log = None
        self._started_at = None
        self._lock = threading.RLock()
        self._state = "stopped"

    def start(self, args: Sequence[str], *, cwd: str | Path | None = None) -> ProcessSnapshot:
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return self.snapshot()
            if not self.executable.is_file():
                raise LocalRuntimeError("runtime_missing", "本地推理运行程序不存在")
            command = [str(self.executable), *(str(x) for x in args)]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if os.name == "nt":
                creationflags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            kwargs = {
                "args": command,
                "cwd": str(Path(cwd).resolve()) if cwd else str(self.executable.parent),
                "stdin": subprocess.DEVNULL,
                "stdout": self._open_log(),
                "stderr": subprocess.STDOUT,
                "shell": False,
                "close_fds": True,
            }
            if os.name == "nt":
                kwargs["creationflags"] = creationflags
            else:
                kwargs["start_new_session"] = True
            try:
                self._process = self._popen_factory(**kwargs)
                self._job = _WindowsJob(self._process)
            except Exception:
                if self._process is not None and self._process.poll() is None:
                    self._process.terminate()
                    try:
                        self._process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        self._process.kill()
                self._process = None
                self._close_log()
                self._state = "failed"
                raise
            self._started_at = time.time()
            self._state = "starting"
            return self.snapshot()

    def _open_log(self):
        if self.log_path is None:
            return subprocess.DEVNULL
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = self.log_path.open("ab")
        return self._log

    def mark_ready(self):
        with self._lock:
            if self._process is None or self._process.poll() is not None:
                raise LocalRuntimeError("runtime_exited", "本地推理服务已退出")
            self._state = "ready"

    def snapshot(self) -> ProcessSnapshot:
        with self._lock:
            proc = self._process
            code = proc.poll() if proc is not None else None
            if proc is None:
                state = self._state
            elif code is not None:
                state = "exited"
                self._state = "exited"
            else:
                state = self._state
            return ProcessSnapshot(
                state=state,
                pid=proc.pid if proc is not None else None,
                returncode=code,
                executable=str(self.executable),
                started_at=self._started_at,
            )

    def stop(self, *, timeout: float = 5.0) -> ProcessSnapshot:
        with self._lock:
            proc = self._process
            if proc is None:
                self._state = "stopped"
                self._close_log()
                return self.snapshot()
            self._state = "stopping"
            if proc.poll() is None:
                if self._job is not None and self._job.handle:
                    # Closing the owned job terminates the process tree.
                    self._job.close()
                else:
                    proc.terminate()
                try:
                    proc.wait(timeout=max(0.1, float(timeout)))
                except subprocess.TimeoutExpired:
                    # Popen is the exact process handle created by us; never
                    # use process-name or port-based termination.
                    proc.kill()
                    proc.wait(timeout=max(0.1, float(timeout)))
            if self._job is not None:
                self._job.close()
            self._process = None
            self._job = None
            self._state = "stopped"
            self._close_log()
            return self.snapshot()

    def _close_log(self):
        if self._log is not None:
            try:
                self._log.close()
            finally:
                self._log = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.stop()
