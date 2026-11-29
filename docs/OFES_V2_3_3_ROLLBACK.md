# Weavien 2.3.3 回滚说明

## 最可靠回滚

保留的原始归档为 `Weavien-2.3.2-OFES-Native-Observer-Host-Fix.zip`，SHA-256：

`EC41DDFCA7D2E3046849D6BFB66FAD13E1EC1B19C68E3330ABFC538527C4A703`

在新的空目录解压该归档即可回到完整 2.3.2 基线。不要覆盖当前目录，也不要删除
用户 Workspace、`%LOCALAPPDATA%\Weavien` 或模型文件。源代码归档不包含这些数据。

## 定向回滚范围

若只撤回 2.3.3，应从 2.3.2 恢复本报告同版本发布清单中的 changed/deleted 文件，
删除新增的 `css/ofes_workspace.css`、2.3.3 文档、测试与验证工具，并恢复
`hosts/ofes_observer_window.py`。之后必须重新运行 `node tools/build_bridge_assets.cjs`
以避免源码和 Direct Bridge bundle 不一致。

定向回滚会重新启用旧 OFES 独立窗口、旧空知识错误折叠和同步协作路径；因此优先
建议在独立目录完整解压基线，再根据需要迁移非源码用户数据。
