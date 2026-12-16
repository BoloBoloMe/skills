# agent 配置模板

## 选择和重试

1. **选择模板.** 在 skill 目录用 `uv run python scripts/agent-template.py --help` 查列举和查看方式. 以本次候选及 `agent-templates/<名>/` 的声明和清单为准, 向我说明客户端, 网关和模型范围. 只有一个候选也由我选. 模板变化使原批准失效.
   完成标准: 我已选定模板, 或同次创建已有固定快照. 已有容器不追补模板.
2. **核对安装结果.** birth 用同一本地不可变镜像 ID 预检和创建. 根据脚本核对目标绑定, 配置权限, 凭据, 客户端本地解析和网关检查. 失败按 [错误译解](errors.md) 定位. `stage=agent-template-failed` 时修复后重跑同一 birth, 复用快照. 已安装而仅网关失败时只重验, 不换 Key.
   完成标准: 固定模板核验通过才继续交付. resume 只核验已成容器, 不补装, 不覆盖手工改动. 推理, 工具调用和别名路由按 [任务条件](task-conditions.md) 另验.

## 凭据与验收边界

- **网关**: 只从当前账号所有, 权限 0600 的普通文件读 `client_api_key`, 拒绝软链接. 仅经 stdin 写入容器 `~/.config/swt-agent/client-key.json`, 目录 0700, 文件 0600. 镜像, 命令参数, 创建环境, SSH 环境和日志均不携带该 Key. 管理 Key, 上游 Key 和宿主 OAuth 凭据留在宿主. 环境冲突按 [项目接入](project-access.md) 处理.
- **启动**: pi, codex, codex-d 和 kimi 的启动脚本向子进程注入 `SWT_AGENT_CLIENT_KEY`. claude 用 `ANTHROPIC_AUTH_TOKEN` 和 `CLAUDE_CONFIG_DIR`, 设置文件不存明文 Key. 缺失或权限异常时修复来源, 不绕开启动脚本.
- **agy**: 全新 birth 要求镜像带 agy 支持标记. 已固定的创建用原快照, 不追补 agy. agy 和 agy-d 不依赖网关 Key, 由我在容器内独立登录. agy-d 跳过权限确认, 不当成普通入口. 登录态随容器终结丢失.
- **结果解释**: 网关仅检查 `GET /v1/models`, 不跟认证重定向或隐式代理, 不切供应商. 客户端仅检查本地配置可解析. 同账号进程仍可读 Key, 交付时按 [风险](risks.md) 说明.
