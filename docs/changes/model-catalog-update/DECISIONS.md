# 模型目录与评分数据入库 决策账本

## 决策

### 决策1 新型号与选型数据在仓库维护
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 我于 2026-11-18 要求在 pi/models.json 与沙箱模型列表加入 gpt-6.2-astra/gpt-6.2-sol, 并把 llm-select 的评分卡和价格表放进仓库维护. score.py 默认读随 skill 的数据, 保留显式路径覆盖, 不依赖本机旧数据目录; 不伪造新型号能力评分, 不升级固定 Codex 0.162.1, 不同步真实 agent 目录. 理由: 数据可随 skill 分发, 跨工作目录和沙箱仍可用, 同时避免凭型号名推测兼容或能力.
- 实际影响: `general/llm-select/score.py`, `general/llm-select/llm-scores.json`, `general/llm-select/model-catalog.json`, `pi/models.json`, 沙箱 cliproxyapi 模板及对应测试; 当轮版本 2026-11-18.1.

## 事实

### 事实1 价格和配置上限的来源
- 状态: 当前有效
- 来源: 2026-11-18 OpenAI 官方模型 Markdown https://developers.openai.com/api/docs/models/gpt-6.2-astra.md 和 https://developers.openai.com/api/docs/models/gpt-6.2-sol.md; 上游 Codex models.json SHA256 d50b6749506d97e5f334dbabcb666eb1689f423cf3e88cfabdcf3c536b873068.
- 内容: 当时官方 Standard 短上下文价格, USD/1M tokens: Astra input/output/cacheRead/cacheWrite(30 分钟)=8/40/0.4/10, Sol=2/10/0.1/2.5. 官方声明 text/image 输入, 总窗口 1050000, 最大输入 922000/输出 128000, none 推理档被拒. 客户端目录沿用 872000 配置上限和 low/medium/high/xhigh/max, 不是实测长度. 上游客户端要求 >=0.166.0 与固定 0.162.1 存在差异; 没有将 ultra 自动委派/实验工具带进旧客户端目录. 价格后续按来源更新, 不把此时点值当永久价格.

### 事实2 数据分发和检查结果
- 状态: 当前有效
- 来源: 基线 194c5754749a53b2e4cd040f2d2cda701ca9b191; [CLI 输出](cli-results.txt), [测试输出](test-results.txt), [安全套件输出](template-safety-results.txt), [目标文件摘要](source-sha256.txt).
- 内容: llm-select 35, pi-models 3, agent_templates 6, swt 数据挂载 16, sync 29 项通过, 共 89. 旧评分表迁移后字节不变, SHA256 7ddb16917ffaeb63bd7a7e2b67414b64986c1a42f292a67a7d0c058e19eebd0a; 旧候选默认输出前后相同, SHA256 46907442eecd294efbc87eef9bfcd2f510ca38221948fa8c585bd45a6f18751b. 新型号 scope 显示未评分与对应价格/档位, 临时 HOME/cwd 和隔离同步后仍读随 skill 数据. 安全套件 37 个方法中 33 通过, 2 失败, 2 跳过; 3 条失败记录含同一方法两个子用例, 改前/改后相同. 未调用真实生成/工具流, 未验证网关已开放新型号, 长上下文, 旧客户端端到端兼容或真实容器挂载/初始化; 没有部署, 不能称正式验收通过.
