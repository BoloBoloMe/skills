# 网关模型列表对齐 决策账本

## 决策

### 决策1 三处目录与网关现状对齐
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 我于 2026-11-24 要求同步 pi/models.json, llm-select 模型目录/评分卡与沙箱 cliproxyapi 模板; OpenAI 只用 luna/sol/astra 三系各自最新代, 不用 gpt-6.1-terra/gpt-6-chat-thinking 和旧代 GPT. 新型号没有公开能力基准或价格时留未评分/N/A, 不伪造数据. 理由: 选型与初始化应反映网关当前可用范围, 价格和评分须有来源.
- 实际影响: `pi/models.json`, `general/llm-select/llm-scores.json`, `general/llm-select/model-catalog.json`, `workflow/use-sandbox-worktree/agent-templates/cliproxyapi/`; 模板版本 2026-11-24.1, cost 可省略但出现时必须完整, 非负且有限.

## 事实

### 事实1 数据来源与当时口径
- 状态: 当前有效
- 来源: 2026-11-24 网关 GET /v1/models (20 条); Artificial Analysis Intelligence Index v5.0.1/Max; z.ai 与 DeepSeek 官方定价, 详见 `general/llm-select/model-catalog.json` 的 sources/pricingNote.
- 内容: 三处只列文本/推理模型, 不列图像模型或 codex-auto-review. 新增 glm-5.4, 移除下线的 glm-5.3/glm-5.3-flashx 及口径外旧 GPT. glm-5.3-flash input/output 价格改 0.15/0.50, thinking low/high/max; deepseek-flash peak 价 0.30/1.20, off-peak 半价. gpt-6.2-astra/sol 评分按同一 AA 基准重锚; glm-5.4 尚无公开基准/单价, 保持未评分/N/A. 型号, 价格与网关清单是当日观察, 不是永久保证.

### 事实2 验证结果和未验证边界
- 状态: 当前有效
- 来源: 2026-11-24, 基线 5bdaa8e; `tests/test_llm_select.py`, `tests/test_pi_models_config.py`, `tests/test_sync_to_pi.py`, `tests/test_agent_templates_safety.py`; `workflow/use-sandbox-worktree/scripts/agent-template.py validate cliproxyapi`.
- 内容: llm-select/pi-models/sync 的 unittest 67 通过; swt 数据挂载/env/stage/sync 63 通过. agent_templates* 当时报告 50 个, 3 条失败记录, 3 跳过; 失败为 verified_birth_reentry 和 new_and_old_ready_resume_are_separate 的 legacy=False/True, 与 2026-11-18 改前基线相同, 本次未引入. cost 可选但出现时完整的新增回归通过. 模板 validate=true, 版本 2026-11-24.1; scope 评分入口正确显示未评分/价格 N/A 和各档位. 未实测新型号真实生成, 沙箱三客户端兼容或长上下文/大输出, 不将数据一致性称为这些范围通过.
