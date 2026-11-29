# Weavien v0.7.0 Preview 2 — 发布前检查

## 本交付包的性质

这是**修复后的源码与 Windows 构建工具包**，不是已经生成并测试的 `Weavien.exe`。只有在 Windows 完成构建、清洁机器启动及真实 GGUF 推理后，才可以发布二进制便携包。

## 当前阻断事项

1. **决定许可证与分发授权。** 当前 `LICENSE` 仍为 Preview 1、限制再分发，不能直接假定适合公开发布。由权利人确认后更新，未获授权不要对外开放源码或二进制下载。
2. **补齐第三方许可文件。** `THIRD_PARTY_NOTICES.md` 明确提示 Mermaid 依赖及 CodeMirror bundle 的许可审查尚未完成；发布前完成版本清单、许可证及必要的 notice 文件核对，同时检查 PyInstaller 打包后的 Python 依赖许可。
3. **Windows 真实测试。** 在无 Python/Conda 的 Windows x64 环境，验证启动、打开/保存、公式、Mermaid、图片、DOCX 以及 GGUF 模型加载、生成、停止，尤其确认 `llama_cpp` DLL 能被找到。
4. **隐私与资源。** 打包前核对不含 `.gguf` 模型、个人文档、密钥、账号配置、调试日志及临时工作目录。

## 构建与分发

- 在 Windows x64 上选择兼容的 Python 3.11/3.12，联网运行 `build_windows.bat`。
- 构建脚本创建独立环境，并**强制安装/加载 `llama-cpp-python`**。若 PyPI 无兼容二进制 wheel，可提前准备官方/可信 wheel 并设置 `LLAMA_CPP_WHEEL`，或设置可信的 `LLAMA_CPP_INDEX_URL`。必须针对 Windows x64、当前 Python 版本与目标 CPU 架构选择正确轮子。**安装失败应停止，而不是跳过 AI。**
- `tools/verify_windows_bundle.py` 静态检查 Python 包和原生 DLL，但不能代替实际推理测试。
- 许可证清理、Windows 启动及 GGUF 冒烟测试通过之后，运行 `python tools/package_windows_release.py dist\Weavien`。
- 上传 `release/Weavien-v0.7.0-Preview2-Windows-x64.zip` 和同名 `.sha256`，附上 `docs/GITHUB_RELEASE_NOTES.md` 中的发行说明。

## 范围

Windows x64 便携版；内置 CPU 版 `llama-cpp-python` 推理后端；不内置 GGUF 权重。不承诺 GPU 加速。首次发布不要宣称正式稳定版。

- [ ] 公开赞助入口前，将 `docs/sponsor/wechat.png` 和 `docs/sponsor/alipay.png` 替换为真实收款二维码，并扫码验证。
- [ ] 公开前确认 MPL 2.0 授权所需的源码权利与第三方依赖许可；**本工具包的 LICENSE 仍是旧预览许可，并未自动变更为 MPL 2.0**。
