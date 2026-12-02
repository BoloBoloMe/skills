# 旧信箱配置挡住自动凭据 决策账本

## 事实

### 事实1 旧配置存在但不可用导致信箱断路
- 状态: 当前有效
- 来源: 2026-09-21 两机现场记录; `general/mailbox/scripts/mailbox.py` 的凭据读取/旧配置迁移/自动发放; `tests/test_mailbox_cli_tools.py` 的旧配置回归.
- 内容: 中心信箱时代配置原样搬到新路径后仍用 device 字段和旧 server, 自动发放仅检查文件存在因而跳过, 新读取器只认 server/session/signing_key, 两机制合并使 send/fetch 不可用. 修复按同源可用性判据检查配置, 不可用则原样归档并提示去向, 再正常发放, 不仅改字段继续用旧服务器. 回归检查恰一个本机 session, 归档字节不变, 新配置新 schema/0600/指向本 serve. 夹具同时隔离 neighbors 路径, 防真实邻居泄漏影响无邻居测试. 当轮 57 项全绿; 不是今天重新验证.

### 事实2 客户端提前断开是当时附带观察
- 状态: 当前有效
- 来源: 同一现场以 timeout 8 截断 hold 20s 的取信请求; 后续 mailbox-standalone 的断连修复记录.
- 内容: 早退客户端导致服务写回时 BrokenPipeError 堆栈, 请求线程隔离使服务未退出. 当时未修, 后续 mailbox-standalone ISSUE-14 修了 poll 写回; relay 写回同类问题与守护生命周期限制须另核实际代码, 不据旧挂账判今天仍存在.
