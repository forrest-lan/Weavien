# P4 构建版文档导入修复

## 根因与改动

现有 `build_windows.bat` 使用 PyInstaller。旧产物的 `_internal` 已有 DOCX、PDF 和 ONNX Runtime 组件，但没有 Magika 的模型目录。构建环境已安装 Magika 1.0.3，其运行代码从包内相对路径读取 `models/standard_v3_3` 和 `config/content_types_kb.min.json`。原 spec 收集 MarkItDown 自身的数据时遗漏了这个依赖包的数据。

- [Weavien.spec](Weavien.spec) 使用 `collect_data_files('magika')` 保持模型和配置的原始相对路径，Magika 无需新增 hidden import。同时补齐构建版 WinForms 所需的桥接脚本，并在冻结入口分派既有 JSONL 子进程调用。打包随附模板时排除本地每日记录目录。
- [tools/verify_windows_bundle.py](tools/verify_windows_bundle.py) 将本地每日记录排除在发行资源清单外，若发行包含此目录则报错。整数 `max_tokens` 识别为生成参数，凭据检查仍生效。

文档导入服务和编辑、保存流程未改动。Magika 数据使用 [PyInstaller 的包数据收集机制](https://pyinstaller.org/en/stable/hooks.html#PyInstaller.utils.hooks.collect_data_files)。

## 构建产物

- 运行 [dist/Weavien/Weavien.exe](dist/Weavien/Weavien.exe)，保留同目录的 `_internal`。
- 使用现有 `build_windows.bat` 完成构建。构建环境为 Windows 11、Python 3.14.6 x64、PyInstaller 6.22.3、MarkItDown 0.1.9 和 Magika 1.0.3。通过 `WEAVIEN_BUILD_PYTHON` 复用了已安装构建依赖的环境，构建输入来自当前 P4 目录。
- `_internal/magika/models/standard_v3_3/` 中的 `model.onnx`（3,163,737 字节）、`config.min.json` 和 `metadata.json` 均存在。`_internal/magika/config/content_types_kb.min.json` 也存在。四份文件的 SHA-256 均与构建环境中的安装原件一致。

## 验证结果

在隔离用户数据目录中，从同一构建产物分别启动默认 WinForms 与 `--host legacy`。通过真实菜单和原生文件对话框导入一份 DOCX 和一份含文本的 PDF。

| 项目 | WinForms | Legacy |
| --- | --- | --- |
| DOCX 导入并在 CM6 显示，保存为 Markdown，关标签后从磁盘重开 | 通过 | 通过 |
| PDF 导入并在 CM6 显示，保存为 Markdown，关标签后从磁盘重开 | 通过 | 通过 |
| 源文件 SHA-256 保持一致，应用正常退出 | 通过 | 通过 |

保存文件和重开后的编辑器均包含对应的测试标记。上述导入未出现 `model dir not found`，也未发现这两种格式所需的其他转换资源缺失。包校验通过，构建资源与导入定向测试共 **15 项通过**。

本次覆盖带文本的 PDF，未验证扫描件 OCR、其他格式或干净系统上的 GGUF 加载。
