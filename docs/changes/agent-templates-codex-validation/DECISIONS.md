# Codex 模板本地检查 决策账本

## 事实

### 事实1 doctor 不是只解析配置的入口
- 状态: 当前有效
- 来源: Codex rust-v0.162.1 官方源码 https://github.com/openai/codex/blob/rust-v0.162.1/codex-rs/cli/src/doctor.rs; 仓库提交 ae37426 后的本地检查修复记录, 日期 2026-10-13.
- 内容: 固定版本 0.162.1 的 `codex doctor --json` 还检查更新, 网络和沙盒, 可能发出 HEAD /v1/responses, 不符合模板检查只向网关 GET /v1/models 的边界. 修复改用 `codex features list`, 它加载配置并解析 model_catalog_json, 不启动模型会话. 此结论限于该固定版本, 不是生成或工具流兼容性证明.

### 事实2 断网容器验证与回归结果
- 状态: 当前有效
- 来源: `tests/test_agent_templates_codex_validation.py`, `tests/test_agent_templates_safety.py`; 2026-10-13 命令 `SWT_AGENT_PARSER_IMAGE=localhost/swt-agent-templates-e2e/base:2026.10.13-1 uv run --no-project python -m unittest discover -s tests -p 'test_agent_templates*.py' -v`.
- 内容: 修复前专项测试实际失败, expected 为 features list, actual 为 doctor --json; 修复后通过. 一次性 --network none 容器只挂只读源码, 使用假 Key 和容器内回环模拟网关. Pi 1.2.0/Codex 0.162.1/Kimi Code 2.1.1 的 install/check 与本地解析通过; 错误 Codex 配置及缺字段的原生目录被拒; 检查前后配置/凭据/ready 内容和修改时间不变, 网关仅收到两次认证 GET /v1/models. 41 项通过, 无跳过, 容器已清理.

### 事实3 仓库修复不等于镜像发布
- 状态: 当前有效
- 来源: 2026-10-13 实施记录; `workflow/use-sandbox-worktree/scripts/agent_config/runtime.py`.
- 内容: 当轮仅交付源码, 未同步真实配置/skills, 未重建或发布镜像, 未修改业务容器. 只读覆盖源码的通过结果不证明旧镜像含修复, 也不覆盖完整 birth/resume/显示栈, 主机目标绑定或真实上游生成.
