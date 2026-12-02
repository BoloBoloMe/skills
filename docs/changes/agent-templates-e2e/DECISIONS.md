# Agent 模板新容器验证 决策账本

## 事实

### 事实1 新容器的目录属主导致显示失败
- 状态: 当前有效
- 来源: 2026-10-13 一次性容器 swt-agent-template-e2e-e9duul, ID 600f427e2f721a98c3ef25f40420b4b917bc52604e30b96e1a21d19282bdbc0c; `workflow/use-sandbox-worktree/scripts/agent_config/runtime.py::checked_path` 及相关回归测试.
- 内容: 使用 localhost/swt-agent-templates-e2e/swt-agent-template-e2e-main:2026.10.13-1, digest sha256:7f45bed10aa6eed7c7cbe6b32b544883b05df4031417f3d1a90e8322d0d091b4. 首次 birth 在显示检查失败: /home/bolo/.config 为 root 所有, Chromium Crashpad 无法创建运行目录. 只修该新容器属主后 CDP 可用. 源码 checked_path 随后覆盖从 home 到文件父目录的所有客户端目录, 回归先红后绿. status 的目标 SandboxKey, resume 的显示复验和实际 Wayland 路径也有先红后绿回归.

### 事实2 真实客户端通过模拟网关工具流程
- 状态: 当前有效
- 来源: 2026-10-13 实测记录; 临时原件 /tmp/swt-agent-template-e2e.E9dUUl/ 的 client-probe-2.json, permission-probe.json, validator-network-probe.json, birth-fixed-reentry-report.json. 这些是当时路径, 不保证今天仍可访问.
- 内容: 固定启动入口下 Pi Chat glm-5.3, Pi Responses gpt-6.1-sol, Codex Responses gpt-6-luna, Kimi Chat glm-5.3 与 Kimi Responses gpt-6-luna 均完成只读工具调用/结果回传/最终回答. 模拟网关只在容器回环监听, 未发真实付费生成请求. Key 缺失/非 0600 时入口 exit 2 不启动不回退, 诊断不泄密. 修复后的 check 只发认证 GET /v1/models, 成功/503 检查均不改配置/Key/ready. ready resume 与 birth 重入通过且不重装模板或改固定快照. 冷 stop/start 恢复未现场执行.

### 事实3 显示/网络与发布边界
- 状态: 当前有效
- 来源: 2026-10-13 birth --display-recheck, display-final.log, status-final.log, unit-tests-real-final.log; 固定客户端 Pi 1.2.0/Codex 0.162.1/Kimi 2.1.1.
- 内容: 经我明确允许重新检查后, birth exit 0, stage=born/template=verified/display=ok. Wayland connect, noVNC HTTP 200, WebSocket 101/RFB banner, 1920x1080 显示与 headed/headless 回切通过; 目标 netns 的 forward/input/output whitelist 规则存在. 44 项安全回归和真实断网解析测试通过, 无跳过. 不证明所有 11 个模型, 高级推理档, 长上下文/图像或真实上游兼容. 原镜像不含目录属主/Codex 入口修复, 容器实例局部更新不能代替发布. 当轮额外创建的断网测试容器已清理并报告偏差, 起始 8 个业务容器 ID/状态未变; 未同步真实 skills/改主机凭据或权限.
