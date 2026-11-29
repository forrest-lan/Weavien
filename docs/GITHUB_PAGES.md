# Weavien GitHub Pages 主页

本项目的静态主页源文件位于 `website/`。GitHub Actions 只发布该目录，并在部署时复制 `docs/sponsor/` 的图片与仓库链接；`docs/` 中的其他内部整理材料不会因此被整目录发布。

## 首次启用

1. 将完整源码推送到 GitHub 仓库的 `main` 分支。
2. 在仓库 **Settings → Pages → Build and deployment → Source** 中选择 **GitHub Actions**。
3. 查看 **Actions** 页面中的 `Publish Weavien homepage` 工作流。成功后，部署任务会显示主页地址。

工作流在 `main` 分支收到 `website/`、`docs/sponsor/` 或工作流文件更新时自动部署，也可在 Actions 页面手动运行。若仓库默认分支不是 `main`，请同步修改 `.github/workflows/pages.yml` 的分支名。

主页目前是中英文双语，GitHub 仓库和发行版链接会在 Actions 部署时从仓库上下文生成。微信和支付宝图片来自 `docs/sponsor/`；当前仍是明确标注不可收款的占位图。替换真实二维码后再公开赞助入口，并先扫码核验。

本源码快照的许可证仍是预览评估许可。发布主页或源码前，请先确认公开范围与许可文本；页面上的状态说明不会覆盖仓库中的 LICENSE。
