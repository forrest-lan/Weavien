# Weavien 2.4.1 — 测试报告

测试环境与工具链同 2.4.0 报告：Windows、Python 3.14.7、pytest 9.1.1 + pytest-subtests 0.15.0、
Node v24.19.0；pytest 使用 `tools/pytest_env_win.py` 仅修正受限令牌下临时目录的 0o700 DACL。

## 1. 全量结果

命令：

```
python -m pytest tests -q -p no:cacheprovider -p pytest_env_win --basetemp=_tmp_runs\pytest_241
node --test --test-isolation=none "tests/*.test.cjs" "tests/*.test.mjs"
python -m compileall -q app.py weavien services hosts runtime tests
```

| 项 | 结果 |
|----|------|
| Python | **473 passed, 5 skipped, 57 subtests passed**，84.84s，退出码 0 |
| Node | **81 passed, 0 failed, 0 skipped**，退出码 0 |
| compileall | 退出码 0 |

相对 2.4.0：Python +6（复合主题检索回归）、Node +2（Tab 点击关闭 Overlay、destroy 清理监听）；
原有 Daily 测试改为断言更强的统一 helper，Daily 关闭行为未削弱。

## 2. 跳过项

与 2.4.0 相同 5 项，均为 POSIX fixture、Windows symlink 权限、markitdown 未安装等环境原因。

## 3. 针对本次缺陷的验证

### 3.1 复合主题检索

`tests/test_retrieval_compounds_v241.py`：

- 资料中“知识库”“检索”分开出现，查询“知识库检索”必须命中；
- “资源租约”精确短语排第一；
- 无关查询（火星殖民计划/股票市场行情/烘焙蛋糕配方/zzzz/数字）仍无匹配；
- 单字与空查询不返回结果；
- RagBridge 混合检索对复合主题返回非空 citation。

用本机真实索引（1436 来源 / 7837 note chunk）复测：`知识库检索`、`资源租约`、`项目风险`、
默认主题句全部 `ready`；无关主题仍 `knowledge_no_match`。

### 3.2 Tab 切换

`tests/ofes_overlay_state.test.mjs`（6 个测试全部通过）：

- 点击文档 Tab 关闭 Overlay，编辑器节点与未保存文本不变；
- 非导航点击不关闭；
- destroy 移除 document 监听；
- 原有打开/关闭/Esc/重复打开/Runtime 不可用行为保持。

### 3.3 Direct Bridge

`python tools/verify_bridge_assets.py`：13 项检查全部 true，退出码 0。
产物 `main.html` 142,837 bytes、`main.js.gz` 1,172,413 bytes（esbuild 0.28.2 CLI 重建）。

### 3.4 端到端

`python tools/verify_v240_e2e.py --mode rag` 退出码 0：

```json
{"ok": true, "retrievalCode": "ready", "compoundQueryCode": "ready",
 "compoundSources": 1, "noMatchCode": "knowledge_no_match",
 "citationValidation": {"sources": 2, "citationIds": ["N1","N2"],
   "allHaveId": true, "allHaveSnippet": true, "stableUniqueIds": true},
 "realModelOutput": false}
```

`--mode full-test-double`：`ok=true, sources=2, factsWithValidCitations=true, saved=true,
realModelOutput=false, mockProvider=true`。

`--mode full`：本环境仍返回 `ai_provider_unavailable`（退出码 2），未执行真实模型验证。

## 4. 未执行

- Windows GUI 人工验收（受限令牌无法启动 pywebview；脚本退出码 3）。
- 真实 llama.cpp / GGUF。
- 用户私有 Workspace / 知识库。
- Windows EXE 构建。
