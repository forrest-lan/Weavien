# Fix5 · 独立模板页 403 / cross_site_request

已定位两个遗漏：

1. RuntimeServer 的静态文件清单没有 template-editor.html，即使通过请求检查也会返回 404。
2. 独立 WebView 初始导航可能发送 Sec-Fetch-Site: cross-site，原先统一的同源检查会先返回 403。

本轮将模板页加入静态清单，并由 RuntimeServer 为独立窗口生成专用的随机页面导航凭证。主程序将包含该凭证的 URL 交给窗口宿主。凭证只允许 GET 加载这个模板页，不是 API Bearer Token，不能用于读取 runtime-config、其他资源或调用接口。Host 限制、跨站检查及 API Bearer 鉴权继续生效。刷新保留原 URL 中的凭证。

真实 HTTP 回归检查覆盖：带跨站导航头的合法模板页首次加载和刷新均返回 HTML；普通同源静态页面与脚本可访问；缺失/错误凭证、跨站 API、跨站 runtime-config、非导航请求及非本地主机均被拒绝。

请完整解压本版并重启 Python；EXE 使用者重新构建。Windows 独立 WebView 的实际渲染与跨屏操作仍需实测。本轮不修改 CM6、正文编辑或本地 AI 推理。
