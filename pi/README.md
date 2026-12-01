# Pi 模型配置与密钥

`models.json` 只保存入口/模型声明和环境变量引用, 不保存密钥明文, 同步时也不展开环境变量.

| provider | `apiKey` | Pi 启动前须设置 |
| --- | --- | --- |
| `cli` (CLIProxyAPI) | `$CLIPROXYAPI_KEY` | `CLIPROXYAPI_KEY` |
| `ai-work-deepseek` | `$CHANG_ZHI_AI_WORK` | `CHANG_ZHI_AI_WORK` |

Pi 支持 `$NAME`/`${NAME}`. 不要只写 `NAME`, 它会被当作密钥字面值. 变量未设置时无法认证, 不应改回明文或通过 `/login` 另存一份密钥. 已有 `auth.json` 中的同 provider 凭据优先于 `models.json`, 须先核对并通过 `/logout` 移除旧凭据, 才能保证使用环境变量; 不要直接清空其他 provider 的认证数据.

## 不写密钥进命令历史的临时设置

在将要启动 Pi 的 Bash 中执行, 从隐藏输入读取 Key, 不把值写在命令行中:

```bash
set +x
IFS= read -r -s -p 'CLIProxyAPI Key: ' CLIPROXYAPI_KEY
printf '\n'
export CLIPROXYAPI_KEY
pi
# Pi 退出后, 不再需要时清除本 shell 的副本.
unset CLIPROXYAPI_KEY
```

环境变量必须存在于启动 Pi 的父进程中. 从 Herdr/桌面启动时, 要由启动 Herdr/桌面的进程或服务注入; 另一个终端的 `export` 不会更新已经运行的进程. 改环境后须重新启动相应进程, 只执行 `/reload` 不会获得父进程的新环境.

需要跨登录持久保存时, 交给系统凭据管理器或受保护的启动服务, 在启动时注入变量. 不把 Key 写进仓库, shell 启动脚本, `/etc/environment`, `env.conf` 或 `models.json`; 不用 `echo`/`printenv`/`env` 检查密钥值. 环境变量不是加密或同账户进程之间的隔离, agent 及其子进程仍能读取, 调试日志/环境转储也可能泄漏.

## CLIProxyAPI 模型

宿主的 `cli` 和沙箱模板都声明网关对外的 7 个模型: `gpt-sol` / `gpt-luna` / `glm` / `glm-flash` / `deepseek-flash` / `gpt-6.2-sol` / `gpt-5.6-sol`. `llm-select` 只从前 5 个网关别名中选, 不影响手动用后两个模型.

宿主同步模型配置后, 若 Pi 还保存旧名, 用 `/model` 选 `cli/gpt-sol` 并按 `Ctrl+S` 保存默认模型; 用 `/scoped-models` 更新轮换范围, 或将 `settings.json` 的 `enabledModels` 设为 `["cli/*"]`. 同步只替换模型配置, 不会更新这两个偏好.

## sandbox 容器

`use-sandbox-worktree` 的 CLIProxyAPI 模板不使用这份宿主模型配置. 容器三个客户端统一读取 `SWT_AGENT_CLIENT_KEY`, 固定启动入口从一份私有共享凭据文件注入进程环境, 不需要手工 `export`/source, 也不把宿主 `CLIPROXYAPI_KEY` 经 `podman create -e` 传入容器. 详见 [模板凭据与验收边界](../workflow/use-sandbox-worktree/reference/agent-templates.md#凭据与验收边界).

## 已提交明文的处理

同步配置前先确认新启动环境已设置变量. 同步工具会将旧 `models.json` 备份为 `models.json.bak`, 其中可能仍含旧明文, 也须按凭据处理.

删除当前文件中的明文不会清除 Git 历史或已有克隆. 旧 Key 若曾提交, 应在中转站轮换客户端 Key, 再更新受保护的凭据来源/启动环境; 不在提交说明或日志里复述旧值. 环境变量配置修改不自动轮换旧 Key, 也不追溯修改已创建容器的固定凭据.

## 行中技能补全

修改 [`skill-anywhere.ts`](extensions/skill-anywhere.ts) 时, 先看 [补全和展开决策](../docs/adr/0029-skill-command-routing-and-expansion.md). 在仓库根目录运行 `node --test tests/pi/skill-anywhere.test.mjs` 验证展开和菜单选择.
