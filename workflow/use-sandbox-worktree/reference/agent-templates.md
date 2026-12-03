# 新容器 agent 配置模板

新 birth 选择/安装模板, 初始化失败重入, 核查配置或更新 agy 凭据时读本文件. 模板只作用于本次新建目标, 旧容器不追溯加模板. 审批按 [主文件](../SKILL.md#调用与审批) 用大白话问, 我选结果, 你处理收据与参数.

## 选择与固定快照

模板声明与模型清单以 `agent-templates/<名>/{template,models}.json` 为准, 用 `scripts/agent-template.py --help` 查 `list/show/validate/render` 参数. birth 未传 `--agent-template` 会要求选择, 即使仅一候选也由我选; 确认前模板变化会使原批准失效.
全部待决事项完成后保存固定快照. installer 核对容器完整 ID/仓库/母体/令牌/摘要, 配置/权限/凭据/三客户端本地解析/网关 `GET /v1/models` 全过才标 `born`; 本地可生成配置不代表真实请求/工具流兼容.
失败留 `stage=agent-template-failed`, 不交付, 修复后重跑同一 `birth` 复用快照. 已装配置仅网关失败时只重验已有 Key; `resume` 不补装, 只核对已成容器的固定配置与目标, 不换 Key 或覆写我的手工改动.
`cliproxyapi` 给 Pi/Kimi Code 提供网关完整清单, Codex 固定使用 Responses 且只列 GPT 模型. `llm-select` 的别名限制不缩减客户端清单. 模板数据更新只影响新创建, 已固定快照保持不变; 镜像契约与分发见 [镜像准备](image-prep.md) 和 [维护](maintenance.md).

## 凭据注入与验收边界

- **网关客户端 Key**: 源须当前账户所有, 权限 600 的普通文件, 拒软链. 只读 `client_api_key`, 经 stdin 写入容器 `.config/swt-agent/client-key.json` (属主 bolo, 文件 600/目录 700), 不进镜像/argv/`create -e`/SSH env/普通日志. management_key/上游 Key/其他 OAuth 不进容器, 业务 env 冲突交我裁决, 继承规则见 [维护](maintenance.md).
- **agy 副本是 OAuth 的唯一例外**: birth 从宿主 `~/.gemini/antigravity-cli/antigravity-oauth-token` 注入单文件副本到容器同路径 (属主 bolo, 600). 源须当前账户所有的 600 普通文件, 拒软链; 源不可用时跳过该副本并记录 `absent`, birth 可继续, 容器写入失败仍报失败. 已有合法副本不覆盖, resume 不注入/更新.
- **指定更新 agy**: 用 `swt.py agy-auth-update --repo <主仓> --name <容器名>`, 我批准后加 `--confirm`. 目标必须运行, 支持 agy 且完整 ID/仓库/母体/记录/能力绑定吻合, 容器内 agy 已退出; 源或目标不合规则拒绝, 失败保留原副本. 不批量更新, 不给旧容器补装 agy, 不自动启动停止的容器. 首次补入与覆盖已有副本分开报告.
- **副本状态**: `agy.auth` 的 `absent` = 出生检查时源不可用/未注入, `injected` = 首次注入, `exists` = 已有合法副本未覆盖, `updated` = 指定更新已覆盖. 无字段标未知. `status/list` 透出的是记录的副本状态, 不是当前 Google 登录/续期实测; 内容/摘要不进报告.
- **启动入口**: `pi/codex/codex-d/kimi` wrapper 读取客户端 Key 并只注入子进程 `SWT_AGENT_CLIENT_KEY`, 缺失或权限不符拒跑, 配置只存变量引用. `agy/agy-d` 走独立官方环境, 不读/携带网关 Key, 不被其缺失阻断; agy-d 等于 `agy --dangerously-skip-permissions`, 固定参数在我的参数前, 禁自更新且强制文件 token 存储, 仅支持标记镜像提供这些入口.
- **检查范围**: 网关只发 `GET /v1/models`, 不跟认证重定向/隐式代理/供应商回退; 客户端只做本地解析 (`pi` auth check / `codex` features list / `kimi` doctor config). 推理/工具流须另按实际任务检查. 凭据被同用户进程读取与外传的风险见 [风险](risks.md).
