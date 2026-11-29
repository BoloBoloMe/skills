# pi 任务提交与会话通信

提交前先读 [agent.md](agent.md) 的 `提交与等待` 核对目标状态; 本文件补充 pi 差异与推送优先协作协议.

## 提交任务

本仓库配套 pi 配置用 `alt+\` 提交 (Enter 换行; 目标配置不同以实际生效键为准). 因 `agent prompt` 默认 Enter 只留输入框, 文本与提交键分两步发:

```bash
herdr pane send-text <pane-id> '<任务文本>' && herdr agent send-keys <短名> "alt+\\"
```

pi 响应快而状态快照可能滞后, 查验时结合最新 `agent read` 与文件变化.

## pi 会话间通信: 推送优先

双方均为 pi 且 mailbox 可用时, 默认经 `mailbox` skill 推送进度, 阻塞与结果 (不靠定时 `agent read` 轮询); Herdr 负责定位/启动/发首条任务及通信异常兜底. 宿主与容器内所有 pi 会话均按 `mailbox` skill 独立注册自身 `mailboxSessionId`, 互不共用地址.

1. **建立通信**: 发起方调用 `mailbox_listen(action="start")` 确认 `running=true`, 取返回的 `mailboxSessionId` 作为回信地址. 经 Herdr 发首条任务时附任务标识与回信地址:
   ```text
   任务标识=<标识>; 回信地址=<发起方 mailboxSessionId>.
   调用 `mailbox` skill 确认本会话独立收信已启动, 回报已接手及你的 mailboxSessionId; 重要进展, 阻塞或完成时主动发信.
   ```
2. **反馈与等待**: 进度/结果用 `notify`, 需处理/决策用 `request` (正文写任务标识, 事件, 事实与证据路径, 不为碎步发信). 发起方保持监听, 无事则结束回复等待来信唤醒; 收到完成信后仍须按任务标识核查结果 (不把来信当验收, 不自动批准越权决策).
3. **退路与收尾**: 任一方非 pi, mailbox 不可达, 对端离线或超期无信时, 转按 [agent.md](agent.md) 读屏/等待并先核实再重发. 任务结束仍按 [agent.md](agent.md) 的 `结果与收尾` 清理会话.
