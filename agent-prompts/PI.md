subagent/子代理/开新会话 都是在 herdr 中开启新会话的代称, 调用 `use-herdr` skill 了解如何开启.
派活优选我指定的 agent/model/thinking, 其他任务由你显式选定, 不沿用客户端默认.
写代码/实施 -> agy-d+`Gemini Helium · high`. 审核/评审 -> 优选 pi+`cli/gpt-astra · medium`; 次优 agy-d+`Gemini Neon · high`. 独立验证 ->  pi+`cli/deepseek-flash · max`. 默认/兜底  -> pi+`cli/deepseek-flash · high`. Gemini 模型必须使用 `agy-d`, 使用前先确认本机是否有, 没有就选兜底.
派活里的 agent 是启动入口, 不是 Herdr kind: `pi`->`pi`, `agy-d`->`agy`. `agent start --kind` 填 Herdr kind; 免审批入口 `agy-d` 用窗格命令启动, 再核实 Herdr 已识别为对应 kind.
