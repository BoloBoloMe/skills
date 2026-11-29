# 航行 Roadmap

navigate 的航行分支, 由 [SKILL.md 的调用模式](../SKILL.md#调用模式) 抵达; 共用定义见 [SKILL.md](../SKILL.md), 验收依据见 [ACCEPTANCE-GUIDE.md](../ACCEPTANCE-GUIDE.md). 始终用里程碑 id (如 `milestone-01`) 指代, 每完成一轮 (单个或一批并行) 即停下等我指示.

## 航行步骤

1. **加载索引.** 经 `query` 读 `destination`, `notes`, `milestones`, 核对完成边界, 当前前沿 (未关闭且 `blocked_by` 全关闭) 与终点前 `acceptance` 节点.
2. **选前沿认领.** 领取前沿首个 Milestone; 若前沿另有无阻塞且不触碰同一文件的独立 AFK Milestone (仅共用产物根目录不算重叠), 一并领取并行推进. `acceptance` 仅在其他必要工作全完成, `unknown_seas` 已厘清且验收标准已确认时方可领取. 领取前核实 `inputs` 真实有效且 `output_dir` 明确 (缺口未补齐不认领), 再经脚本置 `status` 为 `进行中`.
3. **放大解决.** 按节点类型将 `inputs` 与 `output_dir` 传给下游 skill (`verification` 走 [VERIFICATION.md](VERIFICATION.md); 多个 AFK 节点各派 1 名子代理并行; HITL 逐个与我推进; `acceptance` 走 [验收终点](../SKILL.md#验收终点)).
4. **收口产物.** 将实际产出路径或提交链接写入 `milestones.<id>.artifacts`; 提交信息按要求或用 `doc: <milestone-id> <产物简述>`.
5. **记录关闭.** 经脚本写 `close_summary`, 再置 `status` 为 `已关闭`.
6. **探明海域.** 探明某片 `unknown_seas` 则移除并建新 Milestone (填 `inputs`/`output_dir`, 加入 `acceptance` 的 `blocked_by`); 确认越界则划入 `off_course`; 独立验证有发现时补修复/补缺口与复验节点并阻塞 `acceptance` (保持无环).
7. **提交路线图.** 提交 `ROADMAP.json` (`doc: 更新路线图 <milestone-id>`), 若 `acceptance` 已关闭则正式交付, 否则停下待我下轮指示.
