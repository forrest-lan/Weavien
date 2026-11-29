"""Pytest environment shim for restricted Windows tokens.

Why this exists
---------------
CPython 3.14 on Windows translates os.mkdir(path, mode) into an explicit DACL
that grants only "OWNER RIGHTS", SYSTEM and Administrators. When the test
process runs under a restricted token (for example inside a sandboxed desktop
session), the process is not the effective owner, so every later write inside
that directory fails with WinError 5.

pytest's tmp_path fixture creates its base directory with mode=0o700, which
makes almost every test that uses tmp_path error out before the product code
runs. This shim only drops the non-default mode for os.mkdir/Path.mkdir on
Windows so temporary directories inherit the normal parent ACL. It does not
change product code and it does not relax any test assertion.

Load it explicitly:

    python -m pytest tests -p pytest_env_win --basetemp=_tmp_pytest
"""
from __future__ import annotations

import os
import sys


def _install() -> None:
    if sys.platform != "win32":
        return
    real_mkdir = os.mkdir

    if getattr(real_mkdir, "_weavien_win_mode_shim", False):
        return

    def mkdir(path, mode=0o777, *, dir_fd=None):
        if mode != 0o777:
            mode = 0o777
        if dir_fd is None:
            return real_mkdir(path, mode)
        return real_mkdir(path, mode, dir_fd=dir_fd)

    mkdir._weavien_win_mode_shim = True  # type: ignore[attr-defined]
    os.mkdir = mkdir


_install()
