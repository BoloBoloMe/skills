# Skill 栈精简 决策账本

## 决策

### 决策1 验证方案与产品格式收敛
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 已确认的全局精简方案取消独立 VERIFICATION-PLAN.md/verification-plan 里程碑, 归组验证方式, 隔离环境/真实依赖和留证要求在 to-spec 同场盘问收尾确认后写 TECHNICAL.md 的验证方案节, 不抄成第二张产品覆盖大表. verify-change 只组织成品实施后的非作者独立实跑. PRODUCT.md 验收改中文结构化列表, 用纯标准库 check-ac.py 保留节序/连续编号/分类/有效引用/审计隔离/反向全覆盖校验, 移除 Gherkin 依赖和草稿拼装转正机制. 理由: 降低重复盘问和产物维护成本, 不削弱内容忠实性或可复查证据.
- 实际影响: `workflow/to-spec/`, `workflow/verify-change/`, `workflow/navigate/`; 架构权衡及旧 ADR 局部替代关系见 [ADR 0028](../../adr/0028-lean-workflow-and-skill-stack-slimming.md).

### 决策2 按规模执行并合并独立审核
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: to-spec 由主会话直写正式稿/机检, 写后一个独立会话合并忠实对账, 反向查漏与致命前提挑刺. 单会话可干净完成的需求直接实施/留证, 一个非作者会话顺序执行 code-review 与 verify-change, 我最终验收; 多模块或长任务才走 to-execution/drive-execution. to-execution 主会话直写精简 EXECUTION/issues, 不派起草代理. drive-execution 总指挥可直接做确定性工作树命令, 保留切片执行者, 合并/全量检查执行者和独立审核者. code-review 合并 Standards/Spec, 按共享接口/数据格式/跨模块门槛另做旧行为影响核查. 测试代码四条红线交独立审核者硬阻断, 不再强制我每次人工选样. 理由: 保留独立性与真实验证, 去掉重复上下文和机械编排负担.
- 实际影响: `workflow/to-execution/`, `workflow/drive-execution/`, `workflow/code-review/`, `workflow/verification-contract/`, `workflow/navigate/`.

### 决策3 排障与全仓参考文档按需加载
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: fix-bugs 保留五步结果链和人工审批红线, 局部明确问题允许先读代码构造红态并单会话修复, 疑难手法/多角色分工按需加载. 保留当时 38 个 skill 目录和 6 个模型调用/32 个用户调用划分; 写入格式从 domain-awareness 归还 domain-modeling. grilling 保留自然盘问, 跨会话续问要求只维护一处; 工程共识只保留交付/验证/验收底线与适用范围. HTML 展示统一经 present, 其他技能不另设本地/SSH 交付路径. 文档测试只锁元数据, 核心入口与硬安全契约, 不逐句锁散文. 理由: 压缩加载和维护面, 不省略承重规则. 38 个计数仅记录本次方案的对象规模.
- 实际影响: `general/`, `workflow/`, `README.md`, `agent-prompts/`; teach 的公开目录隔离以最终 ADR 0028 和当前 skill 为准, 不沿用计划中较早的整工作区挂载示例.

### 决策4 旧流程封存但不冒充验收通过
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: to-spec-grilling-and-chinese-ids 的未执行 milestone-08/09/13 已由全局精简覆盖, 封存关闭; 其余历史记录保留当时原文. 理由: 旧计划已不对应当前交付路径, 不能继续执行与新裁决冲突的流程. 封存是计划处置, 不是旧计划的独立验证或人工验收通过.
- 实际影响: `docs/changes/to-spec-grilling-and-chinese-ids/roadmap/ROADMAP.json`, ADR 0028, 领域语言与 README.

## 事实

### 事实1 原计划中的数字是目标而非测量结果
- 状态: 当前有效
- 来源: 清理前仓库提交 66c76acebcd03e727d68b266ce65a17fa41b229d 中 skill-stack-slim 计划; ADR 0028 与现行仓库文件.
- 内容: 文档 5839 行压至约 2800-2900 行, 脚本百行内等是计划目标, 不能转写成已实测效果. 当前清理仅迁存既有确认, 没有重跑当轮完整测试或真实模型遵从率实验, 不据历史计划宣称已验收/部署.
