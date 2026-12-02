# swt 真容器测试入口修复 决策账本

## 决策

### 决策1 测试依赖隔离在本机临时资源
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 我于 2026-10-14 选择假模板/临时假 Key/本机假网关路径, 桌面前置模拟无桌面, 容器代码路径口径只改文档. 不创建真实 client_api_key/8317 网关, 不改宿主 Wayland 权限, 不改 swt.py 行为或降低原测试断言. 理由: 模板引入后 m12 旧夹具缺必要条件, 测试应独立于用户真实资源而不是绕过产品闸门.
- 实际影响: `tests/fixtures/`, `tests/conftest.py`, `tests/test_swt_m12.py`, `workflow/use-sandbox-worktree/scripts/agent_config/template.py`, 测试镜像契约与环境文档.

### 决策2 镜像更新测试改走现存只读入口
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 我于同日选择承认旧测试预期过期: 保留只标 newer-available/不升级的原意, 通过只读 mothers[].image 输出核对更新候选, 不篡改固定模板的创建绑定, 不改产品代码让同名 born 重入复算. 理由: 固定模板重入保留快照, 伪造 image-digest 会触发合法的目标绑定守卫, 不应把守卫失败称为产品回归.
- 实际影响: `tests/test_swt_m12.py` 的 TestReviewP3ImageFreshness 及所需夹具.

## 事实

### 事实1 原失败有改前对照
- 状态: 当前有效
- 来源: swt-container-env-docs 当轮 UD-015 的 0e50ddd/30d9dc7 基线比较; 清理前该变更执行记录.
- 内容: m12 夹具未选 agent-template, 测试镜像无 contract=2 标签/文件, 主机假依赖未隔离, Wayland socket 权限不满足, 导致 birth 前置拒绝. 在 0e50ddd 与 30d9dc7 同一用例同类失败, 不由当轮环境小抄改动引入. 本账本记录方案和旧观察, 没有新运行真容器测试, 不据已实现勾选宣称当轮全部验收通过.
