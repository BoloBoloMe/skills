# agy 新沙盒默认支持 (源码改造阶段)

状态: 第三轮源码返工与快层复跑已完成, 待独立复核与用户验收, 镜像/部署/真实凭据使用未开始 (后续另批). 本文档不把 PoC 产物改写成正式功能记录.

## 目的地

日常路线: 常规 agent 走 CLIProxyAPI 原有模型; 用户在沙盒内手动启动 `agy`/`agy-d` 使用官方 Antigravity 与 Google 订阅. 所有新沙盒默认提供 agy, agy 只在原开发沙盒内执行, 认证只共享一个最小文件副本.

已确认要求逐条见 [REQUIREMENTS.md](REQUIREMENTS.md). PoC 实验记录在宿主母体 `docs/changes/antigravity-sandbox-auth-poc/` (脱敏, 保持原样).

## 方案概览 (源码)

| 改造点 | 文件 | 说明 |
| --- | --- | --- |
| agy 独立启动环境 | `workflow/use-sandbox-worktree/scripts/agent_config/common.py` | `agy_env()`: 只按 filtered_env 既有名单处理模型凭据/路由与共用凭据冲突, 业务环境 (含代理) 原样继承; 固定 `HOME`/`AGY_CLI_FORCE_FILE_TOKEN_STORAGE=true`/`AGY_CLI_DISABLE_AUTO_UPDATE=true`, 不读网关 Key, 不依赖 ready.json |
| agy/agy-d 入口 | `scripts/agent_config/launch.py` | ENTRIES 新增 `agy` 与 `agy-d` (固定参数 `--dangerously-skip-permissions` 在用户参数前, execve 原样透传, 不经 shell) |
| 容器内凭据动作 | `scripts/agent_config/runtime.py` | 动作 `token` (注入, 无副本两种模式都新建回 injected) / `token update` (覆盖合法副本回 updated) / `token check` (只读探测 missing/legal/illegal): 仅 agy 支持镜像内可用; 目标软链/非常规/权限或属主不安全两种模式都拒绝并保留原副本; 从根逐段以 O_NOFOLLOW 钉住 HOME/.gemini/antigravity-cli 的目录句柄, 对实际句柄和叶内目标复检, 写入/换名/临时清理只用叶句柄; 不保证被搬走目录仍在原路径, 不覆盖 install_payload |
| 镜像能力标记 | `scripts/agent_config/template.py` | label `run.sandbox-worktree.agy-support=1` 的只读探测 `image_agy_supported()` 与全新 birth 硬门禁 `image_agy_required()`; CONTRACT 保持 2 |
| birth 注入与记录 | `scripts/swt.py` | 全新 birth 注入一次凭据副本 (按 record 完整容器 ID exec), 宿主源不可用记 `agy.auth=absent` 继续 (Q7=A); 已有注入决定保留, 原 absent 不静默补注, 记录缺失经容器只读探测从实际副本收敛; 既有旧镜像容器不注入不写记录, resume 流程不变 |
| 专门更新命令 | `scripts/swt.py` | `swt.py agy-auth-update --repo <主仓> --name <容器名> [--confirm]`: 单容器/guard 完整 ID/仓库/母体/记录/能力绑定吻合/容器运行且 agy 已退出/宿主源合规, DECIDE 收据确认后经 stdin 写入; 首次补入与覆盖分开表述 (injected/updated), 拒绝统一 exit 2, 超时/不可解析按结果未知且不自动重试 |
| 状态出口 | `scripts/swt.py` | `podman_container_state` 透出 `agy` 字段, `swt list` 分行报告; 状态全集 absent/injected/exists/updated (仅副本状态, 不代表 Google 登录/续期已验证) |
| 文档与提示词 | `SKILL.md`, `reference/*.md`, `agent-prompts/ENV.md`, `tests/README.md` | "不注入 OAuth"规则改为 agy 单一有限例外, 其他凭据边界不放松; Q7/Q8 裁决落 REQUIREMENTS.md |

镜像内安装 agy (固定 1.5.22 + 摘要校验 + wrapper + 支持标记) 属 image-prep/base 镜像改造: 官方下载 URL 与分发格式查证后按固定常量写入生成器 (不加用户日常手填接口), 不执行构建/下载; match/REUSE 与 birth 门禁的一致性同批落地.

## 边界 (本阶段明确不做/未授权)

- 不构建/拉取镜像, 不动现有容器, 不部署, 不 Git 提交; 源码完成即暂停等独立审核.
- 不注入/读取任何真实 Google 凭据; 本容器无该文件, 相关行为用隔离临时目录 + 假内容回归.
- 不验证: 镜像内 agy 实际安装/运行, 自动续期, 多容器并发, 真实模型任务, Pi 委派小任务.
- 官方安装来源已于 2026-12-03 经批准网络查证 (Quickstart/install.sh/manifest 机制, 原件在 /tmp/agy-evidence-rework/); 清单与二进制域名 (antigravity-cli-auto-updater-...run.app) 与 antigravity.google 不同, 镜像构建需另行批准该域名网络; 本阶段未执行构建/下载/安装脚本.

## 产物索引

- [REQUIREMENTS.md](REQUIREMENTS.md) - 已确认要求与验证标准.
- [VALIDATION.md](VALIDATION.md) - 基线对照, 新增回归, 未覆盖范围.

第三轮逐项红绿证据与现场冲突见 [ROUND3.md](ROUND3.md).
