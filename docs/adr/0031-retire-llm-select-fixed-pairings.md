---
Status: accepted
---

# 撤下 llm-select, 子代理选型改为固定搭配

[ADR 0030](0030-llm-selection-data-owned-and-distributed-by-skill.md) 让 `llm-select` 用自有评分卡与价格表算分选型, 代价是持续维护评分与价格来源, 每次派活多跑一次脚本; 而网关对外只有 5 个别名, 非 flash 的仅 `glm` 与 `gpt-sol` 两款, 评分表改变不了结果. 已确认撤下该 skill, 其数据, 测试和为它服务的宿主目录只读挂载一并删除. 选型规则改为固定搭配 (实施用 glm 系, 审核用 gpt 系, 我的显式指定优先), 按环境分开维护: 宿主搭配写进宿主提示词母本 `agent-prompts/PI.md` (两套都落在 `pi`, 宿主没有 codex), 容器搭配写进容器提示词母本 `workflow/use-sandbox-worktree/agent-prompts/ENV.md` (审核走 codex 的 `codex-d` 入口). `use-herdr` 的 `launch.md` 宿主与容器共用, 因此只委派给当前环境提示词, 不自己写搭配. 调用方只写 "调用 `use-herdr` skill" 并说明任务性质, 不点名其内部文件.

备选: 保留 llm-select 只更新数据 (仍付数据来源与脚本调用成本, 结果与固定搭配相同); 保留数据不跑脚本, 由 LLM 临场查表 (仍需维护来源, 且把算分交给临场判断). 固定搭配可预测, 代价是新型号上线要改两份环境提示词而不是改数据.

后果: 本条取代 ADR 0030. [ADR 0018](0018-host-config-dir-runtime-ro-mount.md) 的宿主配置目录运行期挂载规则保留, 但失去 llm-select 这一实例.
