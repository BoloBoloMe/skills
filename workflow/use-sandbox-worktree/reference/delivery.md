# 接入信息与交付

birth/resume 成功或交付健康容器入口前必读. 只用目标容器的实际 STATE 与脚本输出, 缺项附原因; 不自动开页, 不整段粘贴 JSON. 审批问题按 [主文件](../SKILL.md#调用与审批) 用大白话问; 以下登录命令是供我实际使用的入口, 不是让我审批工具原文.

1. **核对宿主取信.** 调用 `mailbox` skill, 按其 pi 分支用 `mailbox_listen(action="start")` 开启/复用当前宿主会话取信, 核对 `mailboxSessionId` 等于当前会话且 `running=true`. 与目标创建记录/`identity.md` 的原回信会话对照, 不同则说明仍回原创建者, resume 不改投. 不可用时如实报未监听; 交付后保留本会话守护, 不动其他会话.
   完成标准: 当前监听状态与容器实际回信目标均已核实, 不把当前已监听误报为原会话能收信.
2. **核对任务条件与风险.** 有具体任务时按 [任务条件](task-conditions.md) 检查, 无任务标未检查. 按 [风险](risks.md) 声明目标实际存在的访问面与凭据风险; 可登录/客户端配置可解析不代表依赖, 推理或工具流已通过.
   完成标准: 条件结论对应实测证据, 未检查与降级有原因, 风险没有被入口可用掩盖.
3. **分区交付入口.** 阻塞/降级放最前, 命令独立代码块, URL 独立成行; 同一事实只报告一次. 按下表使用目标实值, 缺项不猜.

   | 分区 | 内容 |
   | --- | --- |
   | 概况 | 容器名, 分支, 全部母体路径, Git 桥/网络/取信状态 |
   | SSH | 本机 `ssh -p <ssh-port> bolo@127.0.0.1`, 局域网 `ssh -p <ssh-port> bolo@<已确认host-LAN-IP>`; 端口取目标 STATE/`podman port`, 地址未确认则不附局域网入口 |
   | Herdr | 核对 `herdr-machine.status/id/label`, 宿主侧栏选容器名; 备选普通终端命令 `herdr --remote ssh://bolo@<地址>:<ssh-port>`, 不在 Herdr 内嵌套启动 |
   | Web | 有 `web-port` 时列本机与已确认局域网 `http://<地址>:<web-port>` |
   | noVNC | 本机 `http://127.0.0.1:<vnc-port>/vnc.html?resize=scale`, 局域网 `http://<已确认host-LAN-IP>:<vnc-lan-port>/vnc.html?resize=scale`; 旧容器缺 `vnc-lan-port` 仅交本机, 说明需确认后重建才能开放局域网 |
   | 显示/窗口直飞 | 汇报 `host-display` 的 `ok/degraded/absent`; 有 headed 脚本时调用 `mailbox` skill, 以其 `reference/pull-window.md` 的模板代入实值, 附设备前提 |
   | 凭据与路径 | 账户 `bolo`, SSH 密码 `sandbox`; 私钥/密码文件只给目标记录的 `ssh_private_key/password_file` 路径, 代码路径取 `clone_dir`, 小抄在 `~/docs/{identity,network,web-ports,agents}.md`, skill 库只读挂载; 报告可选 Maven 快照与 agy 副本状态 |
   | 检查与风险 | 附步骤 2 的分项结论与风险, 提醒母体只读; 网络/显示检查范围不扩充为任务通过 |

   agy 的 `agy.auth` 按 [模板与凭据](agent-templates.md#凭据注入与验收边界) 解释, 无字段标未知, 不推断旧镜像一定未登录, 不报告凭据内容或摘要.
   完成标准: 所有适用分区都有可用实值或缺项原因, 当前入口与目标绑定一致, 没有把占位符当成可直接打开的网址.

pi 的 `/list-sandbox` 可按同分区查阅详情且不注入 LLM 上下文.
