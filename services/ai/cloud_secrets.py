"""Windows DPAPI per-user encrypted cloud credentials. No plaintext persistence."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_ulong), ('pbData', ctypes.POINTER(ctypes.c_byte))]


def _protect(data: bytes, *, decrypt=False) -> bytes:
    if os.name != 'nt':
        raise RuntimeError('此平台不支持保存云端密钥；可通过 WEAVIEN_CLOUD_API_KEY 环境变量提供')
    from ctypes import wintypes
    crypt = ctypes.windll.crypt32
    kernel = ctypes.windll.kernel32
    crypt.CryptProtectData.argtypes = [ctypes.POINTER(_Blob), wintypes.LPCWSTR,
                                       ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                       wintypes.DWORD, ctypes.POINTER(_Blob)]
    crypt.CryptProtectData.restype = wintypes.BOOL
    crypt.CryptUnprotectData.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p,
                                         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                         wintypes.DWORD, ctypes.POINTER(_Blob)]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    source = ctypes.create_string_buffer(data)
    incoming = _Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_byte)))
    outgoing = _Blob()
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if decrypt:
        success = fn(ctypes.byref(incoming), None, None, None, None, 0, ctypes.byref(outgoing))
    else:
        success = fn(ctypes.byref(incoming), 'Weavien cloud API key', None, None, None, 0, ctypes.byref(outgoing))
    if not success:
        raise RuntimeError('Windows 凭据加密/解密失败')
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        kernel.LocalFree(outgoing.pbData)


def load_key(path: Path) -> str:
    override = os.environ.get('WEAVIEN_CLOUD_API_KEY', '')
    if override:
        return override
    return _protect(path.read_bytes(), decrypt=True).decode('utf-8') if path.exists() else ''


def save_key(path: Path, key: str) -> None:
    if not key:
        path.unlink(missing_ok=True)
        return
    encoded = _protect(key.encode('utf-8'))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_bytes(encoded)
    temp.replace(path)
