# Image Asset Plugin / 图片资源插件

## 功能

- 格式 → 插入本地图片：宿主原生文件对话框，自动保存后插入标准 `![图片说明](assets/image-<hash>.png)`。
- Ctrl+V 粘贴图片：读取系统粘贴事件给出的 PNG/JPEG/GIF/WebP 图片。正常粘贴文本不受影响。
- 拖入图片：仅拦截图片文件，尽量按投放位置插入；其他类型拖放保留 CM6 原生行为。
- 尚未保存的 Markdown（包括新建空白文档的欢迎浮层）也可以拖图：先弹出“另存为”，保存成功后自动继续插入，取消则不创建素材。每张图片最大 12 MB。相同字节数据只保存一次。

## 责任边界

1. `weavien/product_plugins/image_assets.py`：内置 ProductPlugin 清单与 integration 贡献，沿用唯一 PluginRuntime。
2. `js/plugins/image_assets.js`：插件交互与标准 Markdown 图片引用，遵守文档 ID / Revision / WorkingJournal 防护。
3. `runtime/image_assets.py`：宿主本地磁盘 I/O、格式签名检查、容量限制、内容哈希、素材路径；不改文档 Source。
4. `hosts/native_shell_api.py` / `runtime/bridge.py`：细粒度 I/O 透传。
5. `js/editor/cm/editor_client.js`：只增一个只读坐标接口 `positionFromPoint`，不改变 CM 原生编辑行为。
6. `weavien/interfaces/resources.py`：原有资源展示通道，无变动。

## 当前边界

- 支持本地路径文档；素材放于文件所在目录的 `assets/`。移动或跨目录另存为 Markdown 时，需要连同该素材目录迁移；**本版不自动拷贝**，不能声称支持透明移动。
- 不导入 SVG、BMP、TIFF，不解析 EXIF、不提供图片编辑；保留已有标准手写 Markdown 图片链接。
- 若导入时切换文档或编辑造成 Revision 改变，拒绝插入可能错误的引用；磁盘上可能存在尚未引用的素材，可人工清理。
- 不允许 Host Runtime 自行修改文档源码，所有插入通过 Editor Adapter 和正常 CM6 Undo 历史。
- 此版本在 Linux 测试环境完成服务与状态模拟验证，仍需 Windows 下实测剪贴板、拖入位置、中文输入法、保存对话框。
