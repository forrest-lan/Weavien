# OFES 关系、组合与生命周期协议

## 状态

现代协议状态：

`Proposed → Validating → Authorized → Active ↔ Paused → Releasing → Decoupled`

任一运行阶段可进入 `Failed`；经用户授权恢复到 `Paused`，之后显式 resume。为兼容 v1.x，`Suspended` 与 `Dissolved` 仍由旧方法使用。

## 建立

1. `propose_relation` 验证元素、operation、field map 与类型。
2. `validate_relation` 在授权前重新读取公开契约。
3. `authorize_relation` 验证用户身份与关系声明的权限集合。
4. `activate_relation` 建立独立 Coupling Context。
5. Composition/CompositionEngine 仅执行 Active 关系。

## Coupling Context 与隔离

- 每条关系有独立的 `session_state` 与资源 lease 集合。
- 同一元素对象可以参加多条关系；上下文不存放在元素或服务单例中。
- ElementManifest 的 `shared/serialized/exclusive` 规则和 operation `side_effects` 决定调用锁。
- 同一个 Editor Element 只注册一次；多组合共享该 Adapter 及背后的真实编辑器权威。

## 安全解耦

`release_relation`：

1. 原子切换为 Releasing，拒绝新任务。
2. 等待已登记的在途任务完成。
3. 清空临时 session state 和 lease。
4. 保留元素永久状态、合法 artifact 与全部历史。
5. 切换为 Decoupled。

重复 release 返回同一最终记录，具有幂等性。释放一条关系只移除该关系的 Context，不改变元素或其他关系。

## 意图组合

`IntentCompositionService` 接收 goal 与显式输入/输出契约，按已注册 capability 和同名类型兼容字段生成最短可验证方案。AI 可以提供 goal 或建议契约，但无权跳过：

- operation 输入输出匹配；
- required capability；
- permission grants；
- 用户授权；
- OFES 关系激活。

只有全部关系激活成功的 plan 才进入 saved plans。失败时只释放已创建关系，不卸载成员。
