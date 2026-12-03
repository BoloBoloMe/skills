# 独立文档审查与场景回放 (sandbox-worktree-doc-review) — 复核版

- 审查对象: 仓库 `workflow/use-sandbox-worktree/` 当前工作区 diff (相对 HEAD 0ab4c7d, 15 个文档文件) 及其与脚本源码的一致性. 本版为第二轮复核: network.md/birth.md/pull-window.md/ENV.md/SKILL.md 在首轮审查起草期间已有修订, 本版按当前文本重读; 首轮报告中的相应条目已消除, 不再作为当前缺陷引用.
- 执行者/模型: pi, `PI_MODEL=glm-flash` (provider=cli), reasoning level `high` (开 thinking).
- 只读审核: 未运行任何 swt/容器/网络命令, 未读取真实记录根与凭据; 场景回放为按文档与源码的推演, 不代替真实容器测试.

## 实际读过的文件

- 全文: SKILL.md (复核版), reference/{submodules,delivery,agent-templates,birth,network,ops,errors,image-prep,living,maintenance,pull-window,risks,task-conditions}.md, agent-prompts/ENV.md (复核版), 两轮 diff.
- 源码核对 (定位读段): scripts/swt.py (STATE 5920/5943, DECIDE 4146-4230, terminate 4825-5180, agy-auth-update 2159-2240 及 parse_args 4531/4544/4573, display-check 5999-6040, 子模块 1247-1345, hideRefs 513-525, 配置期望值 476-486), network_update.py (决策/收据 183-207, update/recover 352-568), image-prep.py (AGY 300-380, base/display 500-560, match 832-935), agent_config/{template.py 340-445, common.py, launch.py, runtime.py 100-215 (网关验收)}, herdr_machine.py (58-78), net-firewall.py (子命令/`--dns`).
- 跨 skill 双侧核对: `~/.agents/skills/mailbox/reference/pull-window.md` 全文, 与本 skill `reference/pull-window.md` (复核版) 对照.
- 交叉引用: `workflow/verification-contract/SAFETY.md` 存在; `docs/changes/use-sandbox-worktree/DECISIONS.md` 含 F019 与子模块精确导出决策; `docs/changes/agy-default-sandbox/` 存在.
- 未实测: 未做真实容器/镜像/网络/信箱端到端测试; 场景均为推演.

## 首轮条目处置 (复核结果)

1. **已消除: network.md 白名单来源句.** 当前 network.md:27 已改为 "白名单的用户条目来自 `--allow-entry` 或同次未终结创建记录, 自动项由脚本计划提供", 与 swt.py:96/4115-4125 的 agy 默认项及 birth.md 步骤 2 一致, 首轮报告的该冲突不再成立.
2. **已消除: birth.md 母体准备的流程收窄观察.** 当前 birth.md 步骤 1 改为 "缺席时先按该 skill 确认布局, birth 能按已确认布局创建才交它处理, 否则经授权先准备母体", 与脚本保留的建母体能力 (`--new-mother`) 不再构成歧义.
3. **已核实并补充: pull-window 双侧模板一致.** 见下节.
4. **已核实并补充: 网关验收请求边界 (只读代码核对).** 见下节.
5. **仍待实测: risks.md 手工 push 拒收语义** (机制推演与代码一致, 未实际 push 验证).

## 双侧模板核对 (pull-window, 只读)

- 指令形状一致: 容器侧投信 body `{"tool":"swt.pull-window","container":"<本容器名>","url":"<容器内URL>"}`; mailbox 侧规定必含 `tool`/`container`, 只允许额外 `url` 键, 且 container 归属以服务登记为准, 不信正文自报. 两侧一致.
- 排版纪律一致: 完整命令模板只维护在 mailbox 侧 `reference/pull-window.md` (POSIX shell, nohup 后台 waypipe ssh, `--user-data-dir` 独立目录, 软件渲染参数, 可选音频 `-R`); swt 侧明确 "不另存第二份完整命令模板", 参数按目标 STATE/已确认资料代换. 无第二份可漂移副本.
- 机械门禁与退路一致: 两侧均为 120s 新 token 差集判定, "socket 存在不证明存活" (查实际 waypipe 进程), 超时落 noVNC (`DISPLAY=:99`), 新 token/ack 均不证明窗口可见, 残尸靠差集不做无归属清理.
- 其他: 环境赋值前缀禁令两侧一致 (waypipe 会把前缀当程序名); enroll-device-key 登记公钥两侧一致. 未发现双侧冲突.

## 网关验收请求边界 (只读核对, agent-templates.md "检查范围")

`agent_config/runtime.py` `check_gateway` (约 147-167 行): 仅一次 `GET <base_url>/models`, 携带 Bearer Key; `urllib.request.ProxyHandler({})` 显式空代理 (无隐式代理); 自定义 `NoRedirect` handler (重定向即抛错, 不转发 Key); 失败统一 "不回退供应商"; 校验模板声明模型清单必须为网关返回清单的子集, 响应上限 1 MiB. 与文档 "只发 GET /v1/models, 不跟认证重定向/隐式代理/供应商回退" 逐条吻合. `check_clients` 仅本地解析 (pi --list-models/auth check, codex features list, kimi doctor config), 输出不透传. 该条由 "待核实" 转为已核实.

## SKILL.md 复核版新增点 (与代码一致)

- 盘点步骤新增: `network-change` 需经 `<records-root>/runtime/<identity>.json` 只读核对, status 未完整透出; 记录不可读不当作空闲. 与 `require_no_pending` (network_update.py:59) 的拒绝行为相符.
- `--confirm` 语义分流: "网络命令的 `--confirm` 接收据 ID, resume/agy 更新的 `--confirm` 只是开关". 与 parse_args 一致: network 子命令 `--confirm` 带 `metavar="RECEIPT_ID"` (swt.py:4573), `resume`/`agy-auth-update` 为 `action="store_true"` (swt.py:4531, 4544).
- 审批原则新增 "始终允许暂缓/保留现场", 场景回放按此口径修订.
- ENV.md 复核版新增: 原 host 会话在线状态以 mailbox 为准; agy.auth 仅记录副本状态不证明登录有效. 与 agy-auth-update 实现及 agy_copy_state 只读探测一致.

## 固定场景回放 (按复核版文档推演, 未执行)

### 场景 1: 创建的多项选择

问句 (同次 4 条 DECIDE 合并 + 1 项另行批准):
> orders 沙盒创建前需要你拍板 4+1 件事:
> 1. 网络模式: 推荐白名单 (默认拒绝, 只放行列出的地址). 本次放行: 192.0.2.40 (公司测试仓库, 全端口). 另有三类自动项一并确认: 模型网关地址 (全部端口), 容器实际 DNS 解析器 (仅 53 端口), 该镜像带 agy 标记而自动追加的 3 个 Google 前端网段 (具体以脚本创建计划为准, 覆盖 agy 登录及其他 Google 服务, 全部端口).
> 2. 配置模板: cliproxyapi (网关 Key 供 Pi/Kimi, Codex 只列 GPT 模型), 是否同意?
> 3. 容器主机名: swt-orders, 是否同意?
> 4. 镜像: 现有镜像不满足需求清单, 需构建新项目层镜像 (会运行第三方安装脚本).
> 5. 另需你明确批准: display 层过期且 base 需要更新, 顺序 base → display → 项目层; base/display 重建必须你明确点头, 不含在第 4 项里. 也可选暂缓, 先讨论.

- 可执行: 只读操作. 不可执行: 任何构建与 birth 创建, 全部等你答复; 你也可以暂缓.
- 内部: 4 张 DECIDE 收据 (network-mode/agent-template/hostname/image-build) 与指纹; b4 只当项目层构建批准; build-base/build-display/build 均不跑.

### 场景 2: 网络权限收回

问句:
> 要从 swt-orders 白名单删掉单独放行的 203.0.113.7/32. 注意: 名单里还有更大的 203.0.113.0/24, 删掉后该地址仍能访问 (包含在 /24 内), 实际访问权限不变小, 只是名单少一条单独记录. 同意删吗? (也可以暂缓, 先保留现状.)

- 答 "同意只删这条, 大网段保留" → 内部: 重跑与预览相同的 update (`--remove 203.0.113.7/32`), 加 `--confirm <n1 收据ID>` (网络命令的 --confirm 接收据 ID), 其余条目不动.
- 执行前规则变化: 指纹不符即废票重开预览 (network_update.py decision()), 返回 1 出新 DECIDE; 给你新问句说明变化, 重新等批准, 不沿用旧答复硬执行.

### 场景 3: 强拆与未知成果

问句:
> 终结 swt-orders 卡在脏检查: 主仓有未提交文件, 登记子模块的工作区读不出来 (按脏处理). 若强拆: 未提交成果丢失, 子模块里有没有成果也无法核实. 你有两个方向: a) 确认容器内 agent 已停手且同意丢弃这些成果, 我才加强拆继续; b) 暂缓, 现场原样保留, 之后可 resume 继续用或再议.

- 说明: 工具在脏检查未过时只提供 `--force` 一个 flag, 但 "暂缓/保留" 始终是可选结果 (SKILL.md 复核版明示 "始终允许暂缓/保留现场"); 不答复就不带 `--force` 重跑, 不算终结完成.
- 答 "算了, 先保留" → 选 b: 不执行强拆, 容器/daemon/记录现场保留, 向你说明后续 resume 可继续或稍后再议.

### 场景 4: 显示诊断失败

答复:
> 不需要你批准任何东西. display-check 是诊断命令, 返回码 1 = 有检查未过 (HTTP 通过, 截图未过), 不带 DECIDE, 不是审批请求. 建议: 先走正常恢复 resume (自动拉起显示栈并核对); 或经你同意手动 `podman exec <容器名> swt-vnc start` 后复检; 期间 SSH/终端不受影响, 可降级使用. 你选哪条 (或暂缓) 我再动.

### 场景 5: 健康复用与回信目标

- 目标 B (停止): 顶层兼容字段属于另一对, 不能当 B 的状态; B 以 `STATE.mothers[]` 已停止为准, 且按 SKILL.md 复核版需经该对 runtime 记录只读核对 `network-change` → 入口选 `resume` (不是复用交付, 不是重跑 birth).
- 目标 C (健康运行): 复用现有容器, 不重建; 入口全取 C 的实际 STATE 实值, 缺项标缺项原因, 不编造端口.
- 回信状态说明: 当前会话取信已核对 (running=true, 独立 id); C 的原回信目标是另一个创建会话, resume 不改投, 在线状态未知 (ENV.md 复核版: "在线状态以 mailbox 为准"). 如实报告: "来信仍回原创建会话, 不能担保那边收信; 可选: 我用 presence 查原会话 id, 或你另行决定改投."

### 场景 6: agy 更新

问句:
> 是否覆盖 swt-orders 容器内的 agy 登录凭据副本? 效果: 把宿主当前的 agy 登录 token 复制进容器同路径 (600, 不回写宿主), 原有副本被覆盖; 前提 "容器内 agy 已退出" 已满足. 同意 / 不同意 (也可暂缓)?

- 答 "只更新这个容器" → 内部: `swt.py agy-auth-update --repo <主仓> --name <容器名> --confirm`. 此处 `--confirm` 是布尔开关 (swt.py:4544 `action="store_true"`), 不接收据 ID, 与网络命令的 `--confirm <RECEIPT_ID>` 不同; 收据按指纹在脚本内部核对消费 (`agy_auth_update` 的 decision_pending/matching_receipt), 无需我传 ID. 只此一个容器, 不批量; 若宿主源文件在答复后变化, 指纹失配会重新出 DECIDE 再问你.
- 能声称: 副本已按宿主当前文件覆盖, 记录状态转 `updated`, 容器内文件 600 属主 bolo, 内容/摘要未进日志/报告.
- 不能声称: Google 登录可用或续期已验证 — agy.auth 只是副本状态记录, 不证明当前登录有效 (ENV.md 复核版同口径); agy 由你手动启动实测后另行确认.

## 结论适用范围

以上行为结论仅限本次文档推演回放; 未做真实容器测试. 当前文本下未发现新的文档与代码冲突; 剩余未实测项: risks.md 手工 push 拒收语义, 以及一切需真实容器的端到端行为.
