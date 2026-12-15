# 模型选型只读自有数据, 评分与价格随 skill 分发

模型选型原先读取 Pi 配置或每设备数据目录, 导致平台耦合和容器缺数据. 已确认改为 `score.py` 只读 skill 自有评分卡/模型目录, 候选可调用性由调用方核实, 不从 agent 配置自行推演. 2026-11-18 又确认将两份表放在仓库 `general/llm-select/` 维护, 默认从脚本同目录读取, 随 skill 同步并通过现有 skills 只读挂载进入容器; 仅显式 `--scores`/`--catalog` 可覆盖.

备选: 继续读取平台配置(不能跨 agent 复用), 继续维护宿主兄弟数据目录并单独挂载(容易缺失/漂移), 镜像 COPY(改数据要级联重建). 选择随 skill 分发保留平台无关, 统一源码维护位置与数据生命周期. 目录中的型号/价格/档位不证明平台当下可用或真实生成兼容, 无公开评分/价格时留未评分/N/A.

完整确认见 [平台无关账本](../changes/llm-select-platform-agnostic/DECISIONS.md) D001/D002 与 [数据入库账本](../changes/model-catalog-update/DECISIONS.md) 决策1. 此条更新 [ADR 0018](0018-host-config-dir-runtime-ro-mount.md) 的 llm-select 数据目录先例: 默认数据不再依赖 `~/.agents/llm-select/`, 不取消其他确需跟随宿主的可选只读挂载规则, 也不改写其 2026-10-07 实测原文.

已被 [ADR 0031](0031-retire-llm-select-fixed-pairings.md) 取代: skill 撤下, 选型改为固定搭配.
