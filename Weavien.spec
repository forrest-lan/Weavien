from pathlib import Path
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_all

root = Path(SPECPATH)
bundle_name = os.environ.get('WEAVIEN_BUNDLE_NAME', 'Weavien')
datas = [(str(root / name), name) for name in ('js', 'css', 'public')]
datas += [(str(path), str(path.parent.relative_to(root)))
          for path in (root / 'templates').rglob('*')
          if path.is_file() and not path.is_symlink()
          and not path.is_relative_to(root / 'templates/daily/records')]
datas += [(str(root / name), '.') for name in ('index.html', 'template-editor.html', 'favicon.ico')]
datas += [(str(root / 'assets' / 'brand' / 'weavien-app.ico'), 'assets/brand')]
datas += [(str(root / 'assets' / 'brand' / 'weavien-mark.svg'), 'assets/brand')]
datas += [(str(root / 'assets' / 'brand' / 'weavien-mark.png'), 'assets/brand')]
datas += [(str(root / 'docs' / name), 'docs')
          for name in ('MARKDOWN_USER_GUIDE.md', 'AI_PROMPT_GUIDE.md')]
datas += [(str(root / 'weavien/product_plugins/official_resources' / n),
           'weavien/product_plugins/official_resources')
          for n in ('layout.json', 'official_standard.docx')]
datas += [(str(root / 'config/ai.example.json'), 'config')]
datas += [(str(root / 'hosts/native_shell_compat_bootstrap.js'), 'hosts')]
datas += collect_data_files('webview')
# Local GGUF inference is part of the Windows distribution, not merely a build-time option.
# collect_all covers package data, compiled bindings and transitive Python modules.
# SVG -> PNG for Word exports needs CairoSVG's Python modules and package data.
# Build in the minimal release environment with cairosvg installed.
svg_datas, svg_binaries, svg_hiddenimports = collect_all('cairosvg')
datas += svg_datas
llama_datas, llama_binaries, llama_hiddenimports = collect_all('llama_cpp')
datas += llama_datas
markitdown_datas, markitdown_binaries, markitdown_hiddenimports = collect_all('markitdown')
datas += markitdown_datas
# Magika opens both models/ and config/ relative to its installed package.
datas += collect_data_files('magika')
binaries = llama_binaries + svg_binaries + markitdown_binaries + collect_dynamic_libs('llama_cpp')

# The WinForms runtime launches its existing JSONL peer as
# [sys.executable, service_path]. A frozen EXE must dispatch that invocation
# itself because it is no longer a general-purpose Python interpreter.
service_hook = Path(workpath) / 'pyi_rth_weavien_service.py'
service_hook.write_text("""\
def _dispatch_weavien_service():
    import sys
    from pathlib import Path

    service_path = Path(sys._MEIPASS) / 'p2_2_python_service.py'
    if len(sys.argv) != 2 or Path(sys.argv[1]) != service_path:
        return

    import ctypes
    import msvcrt
    import os
    from ctypes import wintypes
    from p2_2_python_service import main

    get_handle = ctypes.WinDLL('kernel32', use_last_error=True).GetStdHandle
    get_handle.argtypes = (wintypes.DWORD,)
    get_handle.restype = wintypes.HANDLE
    for name, number, mode, flag in (
        ('stdin', -10, 'r', os.O_RDONLY),
        ('stdout', -11, 'w', os.O_WRONLY),
        ('stderr', -12, 'w', os.O_WRONLY),
    ):
        if getattr(sys, name) is None:
            handle = get_handle(number & 0xFFFFFFFF)
            if handle not in (None, ctypes.c_void_p(-1).value):
                fd = msvcrt.open_osfhandle(handle, flag | os.O_BINARY)
                setattr(sys, name, open(fd, mode, encoding='utf-8'))
    main()
    raise SystemExit(0)

_dispatch_weavien_service()
""", encoding='utf-8')
a = Analysis([str(root / 'app.py')], pathex=[str(root)],
    datas=datas, binaries=binaries,
    runtime_hooks=[str(service_hook)],
    hiddenimports=['webview.platforms.winforms', 'webview.platforms.edgechromium',
                   'send2trash', 'clr', 'pythonnet', 'docx', 'llama_cpp', 'reportlab',
                   'markitdown'] + llama_hiddenimports + svg_hiddenimports + markitdown_hiddenimports,
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'gtk', 'gi', 'cefpython3',
              'torch', 'tensorflow', 'scipy', 'matplotlib', 'pandas', 'IPython'],
    noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Weavien',
          console=False, icon=str(root / 'assets' / 'brand' / 'weavien-app.ico'))
coll = COLLECT(exe, a.binaries, a.datas, name=bundle_name, strip=False, upx=False)
