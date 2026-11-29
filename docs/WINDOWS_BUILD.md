# Windows 构建与重建

当前源码包只保留一个 Windows 构建入口：项目根目录的 `build_windows.bat`。它不会下载依赖或创建环境；构建成功的前提是所选 Python 环境已安装并可导入打包所需的依赖，包括 `llama-cpp-python`。

## 重建当前版本

如果原构建目录里有 `.venv-build`，将当前完整源码解压/复制到该项目根目录，保留 `.venv-build`，然后运行：

```bat
build_windows.bat
```

构建脚本按以下顺序选择 Python：

1. 已设置的 `WEAVIEN_BUILD_PYTHON`
2. 项目根目录的 `.venv-build\Scripts\python.exe`
3. 项目根目录的 `.venv\Scripts\python.exe`
4. 系统 `PATH` 中的 `python`

如果原来的虚拟环境在别处，明确指定其解释器路径：

```bat
set "WEAVIEN_BUILD_PYTHON=D:\WeavienBuild\.venv-build\Scripts\python.exe"
build_windows.bat
```

将路径换成你机器上的实际位置。源码包不包含虚拟环境；不要把旧 `build` 或 `dist` 目录当成源码覆盖进去。PyInstaller 会清理构建缓存并重新生成 `dist\Weavien`，随后创建 `release` 目录中的 ZIP。

## 首次构建

在最终项目目录用 Windows x64 Python 创建新环境，然后从 requirements 文件安装完整构建依赖：

```bat
python -m venv .venv-build
.venv-build\Scripts\python.exe -m pip install --upgrade pip
.venv-build\Scripts\python.exe -m pip install -r requirements-build.txt
```

`requirements-build.txt` 固定主要构建/运行依赖，并为 `llama-cpp-python` 配置官方 CPU wheel 索引，避免在 Windows 上默认从源码编译。若选用其他 Python 或推理后端，须先确认对应 wheel 可用。随后运行 `build_windows.bat`；脚本会检查依赖、运行 `Weavien.spec`、核对包内资源并生成发行 ZIP。构建产物仍需在 Windows 上启动验证；加载真实 GGUF 模型也需要单独测试。模型权重不包含在发行包内。

## 当前启动方式

源码运行的两个启动 BAT 会使用与构建脚本相同的 Python 选择顺序。`启动-Weavien.bat` 保留默认 HTTP 启动方式；`启动-Weavien-Bridge.bat` 使用无本地 HTTP 服务的宿主桥接方式。默认方式和传输模式尚未合并更改。

---

# Windows build and rebuild

The source package has one Windows build entry point: `build_windows.bat` at the project root. It does not download dependencies or create a virtual environment. The selected Python environment must already contain the build dependencies, including an importable `llama-cpp-python` build.

## Rebuild this source snapshot

Copy or extract the complete current source into the existing project root and keep its `.venv-build` folder. Then run:

```bat
build_windows.bat
```

Python selection order: `WEAVIEN_BUILD_PYTHON`, project `.venv-build`, project `.venv`, then `python` on `PATH`. If the known-good environment lives elsewhere, set `WEAVIEN_BUILD_PYTHON` to its `python.exe` first. The source ZIP excludes virtual environments and generated output. PyInstaller rebuilds `dist\Weavien`; the release script writes ZIPs under `release`.

For a fresh environment, create `.venv-build` with 64-bit Windows Python and run `python -m pip install -r requirements-build.txt`. The file pins the main build/runtime packages and points `llama-cpp-python` at its official CPU wheel index, avoiding an implicit source compile on Windows. If you choose a different Python version or inference backend, first confirm a compatible wheel is available. The BAT checks imports, runs `Weavien.spec`, verifies bundled resources, and packages the result. Windows startup and real GGUF loading still require Windows-side verification; model weights are not included.
