# 制图 Roadmap

navigate 的起航与制图分支; 共用规则见 [SKILL.md](../SKILL.md). 所有新任务统一走完前段对齐再分流, 不在入口盲猜规模.

1. **确定目的地.** 与我敲定最终要得到什么与完成边界 (不够清晰调用 `grilling` skill 盘问 `目标是什么`, 不深入实现), 获我确认.
2. **侦查方向.** 按需执行: 方案与事实已清晰则跳过以省开销; 存在未明方向时调研可行性/成本/收益 (单文件或局部可直接定位的自行核实; 多文件, 跨模块或需广泛搜索时并行派子代理), 附看法交我选定 (全否决回"确定目的地"). 走多会话领航时, 结论与排除理由在"绘制地图"记入 `notes`.
3. **描绘边界.** 列出明确待办, `unknown_seas` 与 `off_course`, 过分流闸门:
   - **单会话捷径**: 无 `unknown_seas`, 且单会话配合非作者验证子代理即可闭环 -> 直接转入 [单会话捷径](SHORTCUT.md), 无需建 `ROADMAP.json`, 起展示服务或走 `VOYAGE`.
   - **多会话领航**: 存在 `unknown_seas`, 跨模块多切片或单会话装不下 -> 至少明确一个工作里程碑, 其余模糊项入 `unknown_seas`, 进入"绘制地图".
4. **绘制地图.** 经守门脚本写 `ROADMAP.json` ([TEMPLATES.md](../TEMPLATES.md)), 按规模选航线并建固定 `acceptance` 节点. 写完跑 `bash <skill 目录>/scripts/display_serve.sh ensure`, 拼 `?roadmap=<ROADMAP.json 绝对路径>` 交我查看 (收工不 stop 服务).
5. **确认与修订.** 等我查看表态, 有异议经脚本修订并重交 URL, 直到我明确确认.
6. **提交.** 我确认且在 git 仓库内时仅提交本次 `ROADMAP.json` (`doc: 绘制地图 docs/changes/<feature-slug>/roadmap`); 非 git 仓库或有归属冲突则跳过并说明.
7. **顺延航行.** 当前会话上下文仍轻量时直接进入 [航行 Roadmap](VOYAGE.md) 领前沿节点, 避免无谓换会重付冷启动开销; 仅前期侦查或盘问已消耗大量上下文时停下, 提示我换新会话清零后再航行.
