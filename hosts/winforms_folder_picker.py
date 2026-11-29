"""Windows Shell folder selection on the caller's WinForms STA."""
from __future__ import annotations

import ctypes as ct
from contextlib import ExitStack
from ctypes import wintypes as wt
from uuid import UUID


class _GUID(ct.Structure):
    _fields_ = [
        ("data1", ct.c_uint32),
        ("data2", ct.c_uint16),
        ("data3", ct.c_uint16),
        ("data4", ct.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, value):
        return cls.from_buffer_copy(UUID(value).bytes_le)


_CLSID_FILE_OPEN_DIALOG = _GUID.parse("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")
_IID_FILE_OPEN_DIALOG = _GUID.parse("D57C7288-D4AD-4768-BE02-9D969532D960")
_IID_SHELL_ITEM = _GUID.parse("43826D1E-E718-42EE-BC55-A1E261C37BFE")
_COINIT_APARTMENTTHREADED = 2
_CLSCTX_INPROC_SERVER = 1
_FOS_PICKFOLDERS = 0x20
_FOS_FORCEFILESYSTEM = 0x40
_SIGDN_FILESYSPATH = 0x80058000
_CANCELLED = 0x800704C7  # HRESULT_FROM_WIN32(ERROR_CANCELLED)

# Zero-based COM vtable slots, including inherited IUnknown/IModalWindow.
_RELEASE = 2
_SHOW = 3
_SET_OPTIONS = 9
_GET_OPTIONS = 10
_SET_FOLDER = 12
_GET_RESULT = 20
_GET_DISPLAY_NAME = 5  # IShellItem

_Pointer = ct.c_void_p
_OutPointer = ct.POINTER(_Pointer)
_GuidPointer = ct.POINTER(_GUID)
_HRESULT = ct.c_long


def _method(interface, slot, result_type, *arg_types):
    vtable = ct.cast(interface, ct.POINTER(ct.POINTER(_Pointer)))[0]
    return ct.WINFUNCTYPE(result_type, _Pointer, *arg_types)(vtable[slot])


def _release(interface):
    _method(interface, _RELEASE, wt.ULONG)(interface)


def _check(hr, operation):
    if hr < 0:
        code = hr & 0xFFFFFFFF
        message = f"{operation} failed (HRESULT 0x{code:08X}): {ct.FormatError(hr).strip()}"
        winerror = code & 0xFFFF if code >> 16 == 0x8007 else hr
        raise OSError(None, message, None, winerror)


def select_folder(owner_hwnd: int, initial_directory=None) -> str | None:
    """Show a modal Common Item Dialog, returning a Unicode path or None."""
    ole32 = ct.WinDLL("ole32")
    ole32.CoInitializeEx.argtypes = (_Pointer, wt.DWORD)
    ole32.CoInitializeEx.restype = _HRESULT
    ole32.CoUninitialize.argtypes = ()
    ole32.CoUninitialize.restype = None
    ole32.CoCreateInstance.argtypes = (_GuidPointer, _Pointer, wt.DWORD, _GuidPointer, _OutPointer)
    ole32.CoCreateInstance.restype = _HRESULT
    ole32.CoTaskMemFree.argtypes = (_Pointer,)
    ole32.CoTaskMemFree.restype = None

    # S_FALSE also requires CoUninitialize. RPC_E_CHANGED_MODE fails before
    # creating a dialog, so a caller on an MTA cannot accidentally show it.
    _check(ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED), "CoInitializeEx (STA)")
    with ExitStack() as cleanup:
        cleanup.callback(ole32.CoUninitialize)
        dialog = _Pointer()
        _check(ole32.CoCreateInstance(ct.byref(_CLSID_FILE_OPEN_DIALOG), None,
                                      _CLSCTX_INPROC_SERVER, ct.byref(_IID_FILE_OPEN_DIALOG),
                                      ct.byref(dialog)), "CoCreateInstance (FileOpenDialog)")
        cleanup.callback(_release, dialog)

        options = wt.DWORD()
        get_options = _method(dialog, _GET_OPTIONS, _HRESULT, ct.POINTER(wt.DWORD))
        set_options = _method(dialog, _SET_OPTIONS, _HRESULT, wt.DWORD)
        _check(get_options(dialog, ct.byref(options)), "IFileDialog.GetOptions")
        _check(set_options(dialog, options.value | _FOS_PICKFOLDERS | _FOS_FORCEFILESYSTEM),
               "IFileDialog.SetOptions")

        if initial_directory:
            _set_initial_folder(dialog, str(initial_directory))

        hr = _method(dialog, _SHOW, _HRESULT, wt.HWND)(dialog, owner_hwnd)
        if hr & 0xFFFFFFFF == _CANCELLED:
            return None
        _check(hr, "IFileDialog.Show")

        item = _Pointer()
        get_result = _method(dialog, _GET_RESULT, _HRESULT, _OutPointer)
        _check(get_result(dialog, ct.byref(item)), "IFileDialog.GetResult")
        cleanup.callback(_release, item)
        path = _Pointer()
        get_name = _method(item, _GET_DISPLAY_NAME, _HRESULT, ct.c_uint32, _OutPointer)
        _check(get_name(item, _SIGDN_FILESYSPATH, ct.byref(path)), "IShellItem.GetDisplayName")
        cleanup.callback(ole32.CoTaskMemFree, path)
        return ct.wstring_at(path)


def _set_initial_folder(dialog, directory):
    shell32 = ct.WinDLL("shell32")
    parse = shell32.SHCreateItemFromParsingName
    parse.argtypes = (wt.LPCWSTR, _Pointer, _GuidPointer, _OutPointer)
    parse.restype = _HRESULT
    folder = _Pointer()
    hr = parse(directory, None, ct.byref(_IID_SHELL_ITEM), ct.byref(folder))
    # The last workspace may have been deleted. Let Shell use its default
    # starting location so the picker can still be used to choose a new one.
    if hr & 0xFFFFFFFF in (0x80070002, 0x80070003):
        return
    _check(hr, "SHCreateItemFromParsingName (initial directory)")
    try:
        set_folder = _method(dialog, _SET_FOLDER, _HRESULT, _Pointer)
        _check(set_folder(dialog, folder), "IFileDialog.SetFolder")
    finally:
        _release(folder)
