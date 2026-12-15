# 航行 Roadmap

navigate 的多会话航行分支; 共用定义与验收底线见 [SKILL.md](../SKILL.md). 始终用里程碑 id (如 `milestone-01`) 指代节点.

**薄调度与隔离**: 主会话只读 `ROADMAP.json`, 推进状态与做 HITL 交互; 重型 AFK 节点 (`research`, `poc`, `execution-plan`, `implementation`, `verification`) 优先派干净上下文子代理执行, 完成后仅回传产物路径与简短结论, 隔离长日志与代码细节防止主会话爆窗.

## 航行循环

1. **加载索引.** 用 `query` 读 `destination`, `notes`, `milestones`, 核对完成边界, 当前前沿 (未关闭且 `blocked_by` 全关闭) 与 `acceptance`.
2. **认领前沿.** 领前沿就绪节点; 前沿另有无阻塞且不触同文件的独立 AFK 节点 (共用产物根目录不算重叠) 时同批并行领取. 领 `acceptance` 须满足 [验收终点](../SKILL.md#验收终点) 前提. 核实 `inputs` 与 `output_dir` 完整后再置 `status` 为 `进行中`.
3. **分派执行.** 传 `inputs`, `output_dir`, 该节点的边界说明与入口领域权威文件路径及摘要调下游 skill: 重型 AFK 各派一名子代理 (`verification` 走 [VERIFICATION.md](VERIFICATION.md)); HITL 由主会话逐个推进 (`acceptance` 走 [验收终点](../SKILL.md#验收终点)).
4. **收口单次提交.** 达标节点写 `artifacts` 与 `close_summary` 并置 `已关闭` (`poc` 未证实保持未完成); 探明 `unknown_seas` 则移除建新节点阻塞 `acceptance`, 越界节点关闭并记入 `off_course`, 验证返工按 [VERIFICATION.md](VERIFICATION.md) 建节点. 将本节点临时产物与 `ROADMAP.json` 更新合并为一次 `doc: <milestone-id> <简述>` 提交以消除碎片提交 (实施代码提交保持独立).
5. **连跑至边界.** `verification` 全绿且 `acceptance` 余依赖已清空时自动流转至 `acceptance` 呈交态; 前沿仍有就绪 AFK 且无返工阻塞即回到"加载索引"连续推进, 不在每个节点关闭后人为停顿.

**停止边界** (仅以下情况停下等我交互或换会):
- 遇到需我参与的 HITL 节点.
- 出现阻塞, 返工阻塞或产品取舍分歧.
- 重型 HITL 讨论后主会话上下文偏重 (提示我换新会话清零).
- 到达 `acceptance` 交付终点.
