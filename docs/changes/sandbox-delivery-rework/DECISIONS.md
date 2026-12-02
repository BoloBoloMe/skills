# 沙盒交付与会话回信 决策账本

## 事实

### 事实1 隔离验证结果
- 状态: 当前有效
- 来源: 清理前提交 66c76acebcd03e727d68b266ce65a17fa41b229d 的该变更验证记录; `tests/test_mailbox*.py`, `tests/test_swt*.py`, `tests/pi/*.test.mjs` 与 `tests/run`.
- 内容: 沙盒生命周期/交付/提示词/模板/同步 341 passed +31 subtests passed, 103 个容器类 e2e 未跑; mailbox 20 个测试文件 137 passed; pi 测试 79 通过. 真实回环服务验证多会话定向投取/隔离, 幂等注册保留排队信, 凭据权限, 服务换址与监听恢复/取消/切换. Herdr 测试隔离 HOME/XDG_STATE_HOME, OpenSSH 解析和 Herdr list/remove 为真命令; add/远端 SSH 为边界替身. 未验证真实 birth/resume/terminate 全链或远端 server 升级. 3 处基线已有错误测试预期被校正, 未为旧预期改回生产逻辑.

### 事实2 复跑与部署限制
- 状态: 当前有效
- 来源: 同一验证记录; `general/mailbox/`, `workflow/use-sandbox-worktree/` 与其 pi-extension.
- 内容: 当轮设置 PYTEST_XDIST_WORKER=isolated 仅绕过旧 conftest 的全机清扫钩子, 未启用并行; MAILBOX_FLEET_KEY 指向不存在的测试路径, 防引导真实密钥/邻居. 未同步真实 skills, 未重启真实 pi/mailbox, 未改现存容器/Herdr machine. 部署需同版脚本/扩展, 重载 pi 并重启 mailbox serve; 重启丢内存信, 应先处理待取信. 新建容器才生成宿主回信 sessionId, 旧提示词快照不自动更新; Herdr 登记失败保留容器/记录并报 PARTIAL.
