# 制图 Roadmap

navigate 的制图分支, 由 [SKILL.md 的调用模式](../SKILL.md#调用模式) 抵达; 共用规则见 [SKILL.md](../SKILL.md).

1. **确定目的地.** 与我敲定最终要得到什么与完成边界 (不够清晰调用 `grilling` skill 盘问 `目标是什么`, 不深入实现细节, 不做反方攻击), 获我确认. 详细标准在细节明朗后按 [验收标准](../ACCEPTANCE-GUIDE.md#验收标准) 确认.
2. **侦查方向.** 从广度选定若干有价值方向, 并行派子代理调研可行性/成本/收益, 附你的看法交我选定 (全否决则回第 1 步). 结论与排除理由在步骤 4 记入 `notes`.
3. **描绘边界.** 在选定方向上列出待办与第一步. 若无任何未知海域且单会话可走完, 停下询问我如何继续 (仍须先定标准并在交付前验收); 需要地图时至少有 1 个明确工作里程碑, 其余模糊项入 `unknown_seas`.
4. **绘制地图.** 经守门脚本写入 `ROADMAP.json` (`title`, `destination`, `notes`, `milestones`, `unknown_seas`, `off_course`; 见 [TEMPLATES.md](../TEMPLATES.md)). 同一交付单元共用 `output_dir`, 已有合格产物直接复用, 按规模选单切片直通或编排航线, 同时建固定 `acceptance` 节点并用已知工作阻塞它. 写完后运行 `bash <skill 目录>/scripts/display_serve.sh ensure`, 将返回 `url` 拼 `?roadmap=<ROADMAP.json 绝对路径>` 交付我查看 (遵守 [展示服务](../SKILL.md#展示服务)).
5. **确认与修订.** 等我在浏览器查看表态, 有异议经脚本修订并重交 URL 直到我明确确认.
6. **提交.** 我确认且在 git 仓库内时仅提交本次 `ROADMAP.json` (`doc: 绘制地图 docs/changes/<feature-slug>/roadmap`); 非 git 仓库或有归属冲突则跳过并说明.
7. **停止.** 制图独占本会话, 禁止在本会话领取 Milestone.
