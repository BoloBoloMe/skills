# 新容器 agent 配置模板

新 birth 选择/安装模板, 初始化失败重入或核查模板配置时读本文件. 仅作用于本次新建目标, 旧容器不追溯加模板.

## 选择与快照重入

```text
uv run python scripts/agent-template.py list|show <名>|validate <名>|render <名> --output <隔离目录>/snapshot.json
```

- birth 未传 `--agent-template` 必出 DECIDE (即使仅一候选也由我选); 确认前任一模板变化即废票. 模板声明与模型口径以 `agent-templates/<名>/{template,models}.json` 为准, 本地可生成不等于真实请求/工具流已兼容.
- 全部 DECIDE 完成后保存固定快照与随机令牌 (`runtime/<identity>/agent-templates/<容器>/<令牌>/snapshot.json`); installer 核对完整容器 ID/仓库/母体/令牌/摘要后才写配置, 配置/权限/凭据/三客户端本地解析/网关 `GET /v1/models` 全过才标 `born`.
- 失败留 `stage=agent-template-failed` 不交付, 修复后重跑同一 `birth` 复用固定快照 (配置已装仅网关失败时只重验已有 Key, 不拷贝主机最新 Key), `resume` 不补装. `resume` 对已成容器只核对固定配置与目标, 不重装, 不换 Key, 不覆写我手工改动.

## 模型范围

`cliproxyapi` 模板给 Pi 和 Kimi Code 提供网关的完整清单; Codex 固定使用 Responses, 只列 GPT 模型. `llm-select` 的别名限制只用于选型, 不缩减客户端清单. 更新模板只影响用新版模板创建的容器, 不改已固定的快照.

## 凭据注入与验收边界

- 凭据源须为当前账户所有 600 普通文件 (拒软链), 只读 `client_api_key` 经 stdin 注入容器 `.config/swt-agent/client-key.json` (属主 bolo, 文件 600 / 目录 700), 不进镜像/argv/`create -e`/SSH env/普通日志; management_key/上游 Key/OAuth 不进容器. 业务 env 冲突交我裁决, `env.conf` 见 [maintenance.md](maintenance.md).
- **agy 登录凭据副本是上条规则的唯一例外**: birth 从宿主 `~/.gemini/antigravity-cli/antigravity-oauth-token` 注入一个单文件副本 (容器同路径, 属主 bolo, 600; 源须当前用户 600 普通文件, 拒软链); 宿主源缺失/空/不可读/权限或属主不安全/软链等不可用 (Q7=A) 时只拒绝复制该文件, birth 照常继续并交付 agy 未登录 (记 `agy.auth=absent`), Podman/容器写入失败不吞成 absent; 容器已有副本不覆盖, resume 不注入不更新; 指定更新用 `swt.py agy-auth-update` (DECIDE 确认, 要求容器内 agy 已退出, 宿主源/容器目标不合规前置拒绝, 失败保留原副本, 首次补入与覆盖结果分开表述). 除该副本外, 其他 OAuth/凭据边界不放松.
- base 镜像内固定 wrapper (`pi`/`codex`/`codex-d`/`kimi`/`agy`/`agy-d`) 启动时读该文件注入子进程 `SWT_AGENT_CLIENT_KEY` (缺失或权限不符拒跑, 不兜底同名继承变量); `agy`/`agy-d` 是例外 (官方 Antigravity, agy-d 精确等于 agy --dangerously-skip-permissions, 固定参数在用户参数前): 走独立 agy 环境, 不读/不携带网关 Key, 不被网关 Key 缺失阻断, 固定 `AGY_CLI_FORCE_FILE_TOKEN_STORAGE=true` 与 `AGY_CLI_DISABLE_AUTO_UPDATE=true`, 依赖镜像 agy 支持标记 (旧镜像无此入口). 客户端配置只存变量引用 (`$SWT_AGENT_CLIENT_KEY` / `env_key` / `api_key_env`), 不写明文. 宿主 `pi/models.json` 读 `$CLIPROXYAPI_KEY` (见 `pi/README.md`), 与容器快照独立.
- 网关验收仅发 `GET /v1/models` (禁认证重定向/隐式代理/供应商回退), 三客户端自动验收仅做本地解析 (`pi` auth check / `codex` features list / `kimi` doctor config), 不代替真实推理或工具流实测.
- 兼容镜像准备见 [image-prep.md](image-prep.md) (仅更新模板数据无需重建镜像); 源码更新不等于已发布, 见 [maintenance.md](maintenance.md). 凭据安全边界见 [risks.md](risks.md).
