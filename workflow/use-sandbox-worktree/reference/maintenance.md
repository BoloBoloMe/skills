# 维护容器指令与分发

修改容器内 agent 的全局指令/环境变量继承, 或将本仓库改动送到使用现场时读本文件. birth 使用运行现场的配置, 仓库文件更新不等于现有容器更新.

## 提示词与环境小抄

`agent-prompts/` 的 `PUBLIC.md` 是公共核, `ENV.md` 是容器常驻纪律, `PI.md`/`CODEX.md`/`KIMI.md`/`CLAUDE.md`/`AGY.md` 是各自专属段 (当前 `KIMI.md`/`CLAUDE.md`/`AGY.md` 为空). birth 以 `PUBLIC + ENV + 生成节 + 专属段` 拼成五份提示词 (`pi_AGENTS.md` -> `~/.pi/agent/AGENTS.md`, `codex_AGENTS.md` -> `~/.codex/AGENTS.md`, `kimi-code_AGENTS.md` -> `~/.kimi-code/AGENTS.md`, `claude_CLAUDE.md` -> `~/.claude/CLAUDE.md`, `agy_AGENTS.md` -> `~/.gemini/AGENTS.md`); 生成节由 `scripts/env_docs.py` 按 create 前事实提供 host 回信会话 sessionId 与触发式指针. sessionId 来自创建者真实 `PI_SESSION_ID`, 固定在本次创建记录中; 不在母本里填固定 ID, 不因 birth 重入/resume 换会话而改投, 旧容器缺值仍如实标未登记. 拼装结果连同 `identity.md`/`network.md`/`web-ports.md`/`agents.md` 留在 `<records-root>/runtime/<identity>/agent-prompts/<容器>/`, 然后只读挂进容器 (目标见 [delivery.md](delivery.md)). 更改公共内容只改 PUBLIC, 环境纪律只改 ENV, 特定 agent 的行为只改对应专属段, 不在五份成品中逐字同步. 宿主提示词与容器提示词互不同步; 母本更新只影响新 birth, 不会重写现有容器. 改显示栈/窗口直飞的容器纪律时, 核对 [living.md](living.md) 与 [pull-window.md](pull-window.md) 所述契约.

## 环境变量继承

birth 用 `podman create -e` 把 host 环境变量烘入容器, 改清单须重建容器. 全局清单是 `<records-root>/env.conf`, 项目清单是 `<records-root>/<项目slug>/env.conf`, 后者同名覆盖前者. 每行 `NAME` 表示读取 host 当前环境 (文件不存秘密值), `NAME=value` 只写非秘密常量; `#` 开头为注释. host 未设置的 NAME 会警告并跳过, 不阻断 birth. 新模板 birth 会在改资源前过滤点名的模型凭据/路由/配置路径变量, 只报告名字; 云/Git 等共用业务凭据由我决定, 不自动丢弃. 多行值不写入 SSH environment. 客户端 Key 只走 stdin/600 文件/固定启动入口, 不进 `create -e` 或 SSH environment; 详情见 [agent-templates.md](agent-templates.md).

本机支付平台例外: 仅精确匹配指定主仓和默认记录根. 新 birth 从宿主私有 ~/.config/cz-payment-platform/sandbox.env 经 --env-file 注入七项受限连接, 另经 stdin 写 SSH 环境. 不在 env.conf 重复声明, 不使用 infra.env. birth/resume 交付前按母体记录启用 czit-tunnel@ 实例并核实 Podman/SSH 配置及双服务认证. 旧容器配置不匹配时保留现场, 不自动重建. terminate 在脏检查获准后只释放本对转发. 依赖宿主预装的用户服务和检查脚本, 详见 ~/docs/cz-payment-platform-infra.md.

## 分发边界

- 修改和验收通过不自动授权同步部署, 须另行明确要求. 网络维护须成套分发同版 `swt.py`/`network_update.py`/`net-firewall.py` 及参考, 旧脚本不能安全处理新 network-change.
- Herdr 自动接线需同版 `scripts/swt.py`/`scripts/herdr_machine.py`; 定向收信与 `mailbox_listen` 工具需同步同版 mailbox 脚本/扩展后重载 pi. 容器提示词里的 host sessionId 只在新 birth 生成, 不暗改现有只读快照.
- 修改 `swt.py`/本 skill/`reference/` 等宿主 agent 读的文件: 在仓库根 `uv run python sync-to-pi.py` 同步到 host skill 库后生效. 本仓库提出的 skill 修改只改仓库, 不直接改真实 agent skills.
- 信箱脚本在独立的 `general/mailbox/scripts/mailbox.py`, 同经仓库同步分发到 `~/.agents/skills/mailbox/`; 设备侧有自己的副本, 更新后取信会话重跑脚本才生效. 容器 pi 独立信箱需同版服务与扩展: 按维护授权同步/重启 serve 并重载 pi, 重启会丢内存中的信. 原容器接线凭据可继续注册 pi id, 不需因此重建; 旧服务缺接口时拒绝取信, 不回退共用地址.
- `present` 与其他 skill 源码一样由宿主只读挂载到 `/home/bolo/.agents/skills` (Claude Code 经 base 层软链 `/home/bolo/.claude/skills -> /home/bolo/.agents/skills` 共享同一目录), 同步宿主 skill 库后现有容器也能读到新版; base COPY 是镜像种子, 不决定运行期所读源码版本. 镜像内 agent wrapper (含 `codex-d`/`claude`/`agy`/`agy-d`) 变化才需要审批重建 base/display/项目镜像, 且只对新容器生效.
- 五份全局指令是 birth 固定快照, 母本变化不回写现有容器. 带依赖的 skill 改 `pyproject.toml`/`uv.lock` 时, 只读源码可能已更新但 `.venv` 卷仍是旧种子, 须报告版本不匹配, 经镜像重建审批为新容器准备依赖; 不把源码同步当成依赖同步.
