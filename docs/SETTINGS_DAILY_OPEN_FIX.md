# 设置布局与每日安排打开修复（2026-11-14）

基线：Unified Visual System 候选源码；用户先前验收的 Theme Visual Layer Extraction 原包未改动。

## 修复
- 每日安排按钮等待 daily_plan_open 返回路径，再调用已有 openDocument → openAndLocate 流程，加载 CM6 文档成功后关闭每日页面并激活编辑文档。
- daily_plan_open 新增可选 notify 参数，默认保留旧事件行为；当前按钮传 false，避免返回路径直接打开和事件打开并行执行两次。
- RuntimeBridge 与 NativeShellAPI 同步兼容此可选参数；文件仍复用原 DailyTemplateService，不另建文件写入或编辑接口。
- 打开被阻止、读取失败时保留每日页面，不提前提示成功。
- 设置采用宽度受限的两列布局，正文单独滚动，头尾固定；CSS 加载区域分行；数字框、下拉框、按钮统一样式；窄窗折为单列；移除模糊遮罩。

## 本轮修改
js/daily/daily_workbench.js、runtime/bridge.py、hosts/native_shell_api.py、css/shell.css、css/theme_visuals.css、tests/daily_workbench.test.cjs；重新生成 public/bridge 中两套 HTML/JS 压缩资源。

## 验证
- JavaScript 40 passed，包括没有事件投递时每日安排仍打开、加载成功后关闭 Daily，以及失败/取消不关闭 Daily。
- Python 20 passed（每日模板、独立窗口、共享外观、设置）。
- verify_bridge_assets.py 全部检查通过；ZIP 完整性校验通过。
- 当前环境无法启动 Chromium；Windows 原生窗口和实际视觉尚未验收。

请重点验证：每日页点击“在主编辑器中打开”后真正出现 Markdown 文档标签并进入编辑；未保存文档不受影响；设置窗口在浅/深色和三种风格下可滚动、无控件溢出。
