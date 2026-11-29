# Weavien 鈥?寮€鍙戣€呬唬鐮佸湴鍥?/ Developer Map

**浠庢湰椤靛紑濮嬭浠ｇ爜銆?* 鏈枃鎻忚堪 Preview 2 / 鍥剧墖鎷栨斁淇鍩虹嚎锛圕leanup 9 瀹¤锛夌殑瀹為檯鏂囦欢鑱岃矗锛屼笉澧炲姞 Runtime銆丮anager 鎴?Registry銆?
**褰撳墠 Cleanup 12 瀹¤銆佽皟鐢ㄩ摼涓庨闄╄竟鐣?*锛歔`CLEANUP12_AUDIT.md`](CLEANUP12_AUDIT.md)銆傚巻鍙插璁¤ [`ARCHITECTURE_AUDIT.md`](ARCHITECTURE_AUDIT.md)锛涘師鏉ョ殑 [`Architecture.md`](Architecture.md) 淇濈暀搴曞眰璁捐鍘熷垯锛屼笉浣滀负褰撳墠浠ｇ爜鍦板浘銆?
## OFES 寮€鏀惧姛鑳藉崟鍏冧綋绯伙紙褰撳墠婕旇繘鏂瑰悜锛?
- **闀挎湡鏋舵瀯瑙勫垯**锛歔`OFES_ARCHITECTURE_RULES.md`](OFES_ARCHITECTURE_RULES.md)
- **褰撳墠瀹炵幇宸窛涓庝笅涓€闃舵**锛歔`OFES_GAP_REVIEW_V0.3.md`](OFES_GAP_REVIEW_V0.3.md)
- **鏃㈡湁鍘熷瀷璁捐**锛歔`OFES_ARCHITECTURE_V0.1.md`](OFES_ARCHITECTURE_V0.1.md)銆乕`OFES_WEAVIEN_ADAPTERS_V0.2.md`](OFES_WEAVIEN_ADAPTERS_V0.2.md)

OFES 褰撳墠鏄疄楠屾€ф灦鏋勮兘鍔涳紝宸叉湁鏈湴鍗忚皟鍣ㄣ€佸叧绯诲厓鏁版嵁銆佺鐐圭洰褰曘€佺粍鍚堝師鍨嬪拰 Weavien 鏈嶅姟閫傞厤鍣紱灏氭湭杈惧埌瀹屾暣鐨勮法杩涚▼/璺ㄨ澶囪繍琛岀幆澧冦€傛柊澧?OFES 鑳藉姏蹇呴』鍏堥伒瀹堟灦鏋勮鍒欙紝骞舵寜宸窛娓呭崟閫愭楠岃瘉銆侽FES 涓嶆浛浠ｇ幇鏈?PluginRuntime銆丷untimeBridge銆乄orkspace 鎴?CM6銆?
## 1. 鍗佸垎閽熺悊瑙ｅ惎鍔ㄩ摼

`app.py`锛堣繘绋嬭閰嶏級 鈫?`runtime/host.py` / `runtime/bridge.py`锛堜富鏈轰笌 JS 鍗忚锛?鈫?`weavien/core/kernel.py`锛堢粍鍚?Document + Extension锛?鈫?`js/main.js`锛圵orkbench 瑁呴厤锛?鈫?`js/editor/index.js`锛堥粯璁?Markdown EditorProvider锛?鈫?`js/editor/cm/editor_client.js`锛圕M6 Adapter锛夈€?
鏁版嵁鏂瑰悜锛歚DocumentStore/Workspace` 鈫?`Structure/Unit` 鈫?`Presentation` 鈫?`Interface/EditorAdapter` 鈫?`CodeMirror`锛涜緭鍏ョ殑鍙嶅悜璺緞閫氳繃 Adapter / WorkingJournal 鎻愪氦鍥?Source銆侫I 鎻愯鍙湁缁忎綔鑰呯‘璁ゆ墠杩涘叆 Source銆?
## 2. 浜斿垎閽熷畾浣嶄慨鏀逛綅缃?
| 鎯充慨鏀逛粈涔?| 棣栭€夊叆鍙?| 璐ｄ换杈圭晫 |
|---|---|---|
| Markdown 璇箟銆丟FM | `weavien/extensions/markdown/` | 瑙ｆ瀽涓?Structure锛屼笉鑳芥敼鐢ㄦ埛 Source |
| 缂栬緫鍣ㄥ憟鐜?Decoration | `js/editor/cm/render_backend.js` + `js/render/` | Presentation锛屼笉鎺ョ CM Selection/Scroll |
| 缂栬緫鎿嶄綔銆佹挙閿€銆両ME | `js/editor/cm/editor_client.js` | CM Adapter / 鍘熺敓浜嬪姟锛涗笉寰楀湪 Shell 琛ヤ竵 |
| 涓枃杈撳叆 Markdown 蹇嵎鏍囪 | `js/editor/cm/chinese_markdown_input.js` | 鐢ㄦ埛鍙叧闂殑鏄惧紡杈撳叆鍛戒护锛屼笉鏄?GFM 璇硶 |
| Editor 瀛椾綋涓庡竷灞€ | `js/editor/cm/cm_config_api.js` | `cm.config`锛屽０鏄庡紡閰嶇疆锛岀粷涓嶆墽琛岀紪杈戣涓?|
| 鏂囨。淇濆瓨銆丼ource 涓?Revision | `weavien/core/store.py`, `workspace.py`, `runtime/files.py` | 鍗曚竴鏉冨▉锛屼笉浣跨敤 Shell 鐨勫奖瀛愮姸鎬?|
| 鏂囨。鍗忚/浜嬪姟 | `weavien/core/transaction.py`, `js/protocol/document_protocol.js` | DocumentId + Revision锛屼弗鏍兼牎楠?|
| 鎻掍欢鐢熷懡鍛ㄦ湡/鏉冮檺/宸ュ叿 | `weavien/core/plugin_runtime.py`; `weavien/product_plugins/{builtins,surfaces,image_assets}.py` | 杩愯鏃剁鐢熷懡鍛ㄦ湡涓庢潈闄愶紱浜у搧宸ュ巶鍙０鏄庝笟鍔¤础鐚紱涓嶆柊澧?Registry |
| 鏂囦欢鑿滃崟鍐呭銆乀ab銆佷富椤甸潰 | `js/main.js` | Workbench 瑁呴厤涓庡懡浠ゅ崗璋冿紝涓嶅仛 Markdown 瑙ｆ瀽 |
| 鑿滃崟寮瑰眰銆佸瓙鑿滃崟涓庡畾浣?| `js/shell/menu_popup.js` | Shell 鍙礋璐?DOM 涓庡叧闂姸鎬侊紱鑿滃崟鍔ㄤ綔鐢?`main.js` 鎻愪緵 |
| 涓婚鍜岃缃?| `css/themes.css`, `js/shell/settings_dialog.js`, `runtime/settings.py` | Shell 涓婚鐙珛锛涙搷浣滄€ц緭鍏ュ懡浠よ蛋 Editor API |
| AI 渚ф爮涓庢祦寮忚緭鍑?| `js/shell/ai_dialog.js`, `services/ai/` | 鎸?Document/Revision 缁戝畾锛涗慨鏀圭粡 Proposal |
| 鍏枃棰勮涓庢牎鏍?| `js/plugins/official_document/`, `services/official/` | 閫氳繃 `weavien.official-document` 璐＄尞璋冪敤锛涚‘瀹氭€у鐞嗭紝涓嶄慨鏀?Source |
| 閫氱敤鏂囨。瀵煎嚭 | `services/export/`, `runtime/office.py` | 杞崲寮曟搸鐢?Document Services/瀹夸富淇濈暀锛屽叕鏂囨彃浠朵粎鎻愪緵绫诲瀷瑙ｉ噴鍜岃祫婧?|
| 鍥剧墖瀵煎叆銆佺礌鏉愬拰鏄剧ず | `js/plugins/image_assets.js` 鈫?`hosts/native_shell_api.py` / `runtime/image_assets.py` 鈫?`weavien/interfaces/resources.py` | ProductPlugin 澹版槑鍦?`weavien/product_plugins/image_assets.py`锛汭/O 褰掑涓伙紝鎻掑叆鏍囧噯 Markdown 璧?Editor Adapter锛屽師鐩稿璺緞璧勬簮缃戝叧璐熻矗灞曠ず锛涗笉璁块棶 CM 鍐呴儴 |

## 3. 璋佽礋璐ｄ粈涔堬紵锛堜粠璋冪敤鏂瑰悜鍙嶆煡锛?
- **Python 缁勫悎鍏ュ彛 `app.py`**锛氬彧瑁呴厤 Document Kernel銆佷骇鍝佹彃浠跺拰瀹夸富閫傞厤鍣ㄣ€俙NativeShellAPI` 宸茶縼鑷?`hosts/native_shell_api.py`锛?9 涓樉寮?pywebview 鎺ュ彛鍙€忎紶缁欐敞鍏ョ殑 `RuntimeBridge`銆傚鍑?鍏枃鏍℃牳/宸ヤ綔鍖虹姸鎬佹彃浠跺伐鍘備綅浜?`weavien/product_plugins/builtins.py`锛宍app.py` 浠呬繚鐣欏繀瑕佺殑鍏煎杞彂锛屼笉瀹炵幇涓氬姟銆?- **`runtime/bridge.py` 涓?`runtime/host.py`**锛氳法 JS/Python 鐨勮皟鐢ㄨ竟鐣屽拰鏈嶅姟鍏ュ彛锛涙枃浠躲€佸鍑恒€丄I 绛夊叿浣撻€昏緫浣嶄簬鍚勮嚜鏈嶅姟妯″潡銆備笉瑕佸湪 `app.py` 鎴?JS Shell 澶嶅埗瀹冧滑銆?- **`js/main.js`**锛氫繚鐣欑獥鍙ｅ惎鍔ㄣ€佹椿鍔ㄦ枃妗ｃ€乀ab銆佽彍鍗曞姩浣滃強鍚勯潰鏉胯閰嶃€傞€氱敤鑿滃崟寮瑰眰鐨?DOM 鐢熸垚銆佸瓙鑿滃崟瀹氫綅涓庡彲瑙佺姸鎬佸凡绉诲埌 `js/shell/menu_popup.js`锛涗笉鍙﹀缓 MenuManager銆?- **`js/shell/plugin_panels.js`**锛氭帴鏀?`PluginRuntime` 鐨?panels **鍜?* commands 褰撳墠蹇収锛屼互璐＄尞鍐呭涓哄噯鍒ゆ柇鍙鎬э紱鏃犻渶鍦?`main.js` 鍙﹀瓨涓€浠藉彧鍐欎笉璇荤殑 `productCommands`銆?- **`weavien/core/plugin_runtime.py`**锛氭彃浠舵潈闄愩€佺敓鍛藉懆鏈熷強璐＄尞鎵€鏈夋潈鍞竴瀹炵幇锛汼hell 鍙秷璐瑰叾鎶曞奖锛屼笉鍙﹁ Registry銆?- **`weavien/product_plugins/builtins.py`銆乣surfaces.py`**锛氬垎鍒０鏄庡唴缃骇鍝佽兘鍔涘拰 UI/render 璐＄尞銆傛彃浠跺疄鐜板彧缁忓彈鎺ц兘鍔涜繍琛岋紝缁勫悎鍏ュ彛涓嶉噸鏂板疄鐜板懡浠ゃ€?- **`js/editor/`**锛歁arkdown EditorProvider / CM Adapter 鍐呴儴琛屼负鐙珛锛涜彍鍗曟垨 Shell 涓嶅緱鎿嶄綔 CM View 鏉ヤ慨澶嶇紪杈戜簨鍔°€?
**杩借釜鏂囦欢鑿滃崟涓句緥锛?* `main.js/installMenus 鈫?main.js` 鐨勬枃浠朵繚瀛?瀵煎嚭鍛戒护 鈫?`DocumentProtocolClient` 鎴?`HostRuntimeClient` 鈫?`runtime/bridge.py` 鈫?瀵瑰簲鏂囦欢/瀵煎嚭鏈嶅姟銆俙menu_popup.js` 涓嶅弬涓?Source 涓庢潈闄愬垽鏂€?
## 4. 涓€娆℃敼鍔ㄧ殑鍑嗗叆瑙勫垯

1. 瀹氫綅鍞竴鏉冨▉灞傚拰鍏叡 API锛岀‘璁よ皟鐢ㄦ柟锛涗笉璺ㄥ眰淇ˉ銆?2. 鍏堝姞鏈€鐭殑澶辫触澶嶇幇娴嬭瘯锛屽啀鏀规渶灏戞枃浠躲€?3. 涓嶆搮鑷慨鏀?`.cm-*`銆丼ource銆乁ndo/IME/Selection/Viewport锛涗笉閫氳繃鏃ф柇瑷€鍑戠豢鑹茬粨鏋溿€?4. 鏂板姛鑳藉厛鑰冭檻鏃㈡湁鎻掍欢璐＄尞鎴栧凡鏈?Adapter 鑳藉姏锛?*涓嶄负涓€涓姛鑳藉姞鏂?Manager**銆?5. 淇敼涓婚鍦?`themes.css`锛涗慨鏀硅緭鍏ヨ涓哄湪鐙珛 Editor 杈撳叆鎵╁睍锛屼笉娣峰叆 `cm.config`銆?6. `README.md` 鏄叆闂紱鏈枃浠舵槸浠ｇ爜瀹氫綅鐨勫敮涓€鏉冨▉鍏ュ彛锛涜缁嗚竟鐣岃 `docs/WORKBENCH_PLUGIN_BOUNDARIES.md` 涓?`docs/PLUGIN_API.md`銆?
## 5. 蹇€熸牳瀵瑰叕寮€鎺ュ彛

- **鏂囨。鎿嶄綔**锛歚weavien/interfaces/document_api.py` 鐨?`DocumentProtocolAPI` 鏄敮涓€ Source 鎻愪氦鍗忚锛孞S 瀵瑰簲 `js/protocol/document_protocol.js`锛涙垚鍔熷簲鎼哄甫鏂囨。 ID / revision銆?- **瀹夸富绯荤粺鏈嶅姟**锛欽S `js/host/runtime_client.js` 鈫?`hosts/native_shell_api.py` 鈫?`runtime/bridge.py` 鈫?`HostRuntime`銆?9 涓浐瀹氭柟娉曟槸璺?pywebview 鐨勫叕寮€绛惧悕锛屼笉鏄笁濂椾笟鍔″疄鐜般€?- **鎻掍欢鍏紑闈?*锛歚ExtensionContext`銆乣DocumentCapability`锛沗product_shell_snapshot` 缁?Shell 褰撳墠 contributions锛坈ommands銆乸anels銆乺enderers銆乻ervices銆乮ntegrations銆乼ools锛夛紝鎾ら攢鍚庝笉鍐嶅睍绀猴紱涓嶈鍒涘缓 JS 闀滃儚 Registry銆?- **鍥剧墖鑳藉姏**锛氬唴缃?`image.assets` 闆嗘垚鍙帶鍒惰彍鍗曞拰鎷栧叆鍙敤鎬э紱鐢ㄦ埛浜や簰鍦?`js/plugins/image_assets.js`锛涚礌鏉愯惤鐩樺湪 `runtime/image_assets.py`锛屾枃妗ｆ敼鍔ㄤ粛缁?Editor Adapter銆?- **缂栫爜缂栬緫**锛欳odeMirror 瀵?Selection銆乁ndo/Redo銆両ME銆丼croll 鏈夋渶缁堝喅瀹氭潈锛沗cm.config` 鍙帴鍙楀０鏄庡紡闈炴搷浣滃弬鏁般€?
## 6. 褰撳墠灏氭湭鏀跺彛鐨勬妧鏈€?
- `js/main.js` 浠嶆壙鎷呰閰嶃€乀ab銆佹枃浠朵笌鑿滃崟鍛戒护鍗忚皟锛堟湰杞粠 848 琛岄檷鑷?727 琛岋級锛涙湭鏉ユ寜鍔熻兘杈圭晫鍒嗘壒鏍告煡锛?*涓嶄负浜嗘媶鏂囦欢鑰屾媶鏂囦欢**銆?- `js/shell/ai_dialog.js` 鍚屾椂娑夊強 UI 涓庝細璇濈姸鎬侊紝鍒囧嬁鐩存帴澶ф媶銆?- 瀹屾暣 GFM 677 涓畼鏂圭敤渚嬨€佺湡瀹?Windows GUI銆佽法鐗堟湰杩佺Щ浠嶆槸鍙戝竷鍓嶆湭瀹屾垚楠岃瘉椤圭洰銆?
**杈圭晫鎻愰啋锛?* 鐜版湁 `markdownEditorProvider` 鏄唴缃粯璁?Markdown 瑙嗗浘宸ュ巶锛屽皻涓嶆槸鍙姩鎬佸畨瑁呯殑閫氱敤 EditorProvider锛汚I/鍏枃宸叉湁鎻掍欢澹版槑锛屼絾鍏蜂綋 UI 浠嶇敱 Shell 缁戝畾銆備笉瑕佸湪鍙戝竷鏂囨。涓О浣滃畬鏁?UI 鎻掍欢鍖栥€?
**鐩爣锛?0 鍒嗛挓鐞嗚В绯荤粺銆? 鍒嗛挓鎵惧埌鍏ュ彛锛屼笉浠ユ枃浠舵垨浠ｇ爜琛屾暟鍑忓皯浣滀负鑰冩牳鎸囨爣銆?*
## 7. Cleanup 13 代码压减入口

本轮重复实现、薄转发和入口细节的归属调整见
[`CLEANUP13_CODE_REDUCTION.md`](CLEANUP13_CODE_REDUCTION.md)。定位优先级：

- Mermaid：`js/render/mermaid.js`
- 编辑器配置、粘贴、搜索本地化：`js/editor/cm/cm_config_api.js`
- 搜索菜单与文件夹搜索：`js/shell/folder_search.js`
- 键盘命令与历史/格式命令：`js/shell/format_commands.js`
- 外部文件轮询：`js/shell/external_file_sync.js`
- 面板尺寸与文档布局：`js/shell/pane_resizer.js`
## 8. Cleanup 14 第二轮压缩

第二轮代码压减记录见
[`CLEANUP14_CODE_COMPACTION.md`](CLEANUP14_CODE_COMPACTION.md)。当前主要归属：

- AI 对话、模板与模型设置：`js/shell/ai_dialog.js`
- 主机连接与轮询：`js/host/direct_bridge_client.js`
- 编辑器 Provider 与 CM6 Adapter：`js/editor/cm/editor_client.js`
- 格式/快捷键/历史/原生菜单命令：`js/shell/format_commands.js`
- 打印与导出动作：`js/shell/markdown_printer.js`
- CodeMirror 配置、主题、粘贴与搜索本地化：`js/editor/cm/cm_config_api.js`
- AI 默认配置唯一来源：`services/ai/model_service.py`；前端只消费 `config_snapshot.defaults`
## 9. Cleanup 15 Python 后台服务化

本轮将 `RuntimeBridge` 拆分为 `runtime/services/` 领域服务，并把外部文件轮询
迁入 `runtime/services/file_sync.py`。详见
[`CLEANUP15_RUNTIME_SERVICEIZATION.md`](CLEANUP15_RUNTIME_SERVICEIZATION.md)。

- 事件队列：`runtime/services/events.py`
- 文件/工作区：`runtime/services/files.py`
- Daily：`runtime/services/daily.py`
- OFES：`runtime/services/ofes.py`
- 设置/导出：`runtime/services/host.py`
- 外部文件同步：`runtime/services/file_sync.py`

模板编辑器空白页修复入口：`js/shell/template_editor_window.js`、
`js/shell/standalone_appearance.js`、`template-editor.html`。



## ????????

?????? Ctrl?macOS ?? Cmd???? Markdown ????????????????????????????????????????? Markdown ????????
