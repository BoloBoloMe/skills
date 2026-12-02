# 工作流 Skill 写作清理 决策账本

## 决策

### 决策1 保留单入口并按分支披露
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 当轮我选择 navigate 保留一个 skill, 制图/航行步骤分别放附属参考, 通过有无路线图分流, 不让我记两个名字或复制共用规则. verify-change 的实际场景/证据规则与 code-review 的派工简述按读者和分支移出主文. 理由: 分支只读必要材料, 共用定义不复制, 保留角色独立.
- 实际影响: `workflow/navigate/reference/`, `workflow/verify-change/reference/`, `workflow/code-review/reference/`; 后续精简按 ADR 0028 与当前源文件为准.

### 决策2 证据只统一用词不另建模型
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 当轮我裁决不新建证据真相源, 对齐当前观察/引用的旧观察/推断/未运行四类材料与通过/失败/未验证三类结论. blast-radius 的五级证据与 benchmark 的特有判据保留, 不混为同一尺度. 理由: 统一说法避免混淆, 不用公共抽象抹掉特有验证强度.
- 实际影响: verify-change/navigate/explain-diff/blast-radius/benchmark-checklist 文档.

### 决策3 硬护栏保留且重复说明删除
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 当轮我选择保留 SAFETY 的硬删禁令, 不另加等价正面句; navigate 模板删除与主文重复的读写纪律和旧格式说明. 理由: 真安全边界不削弱, 同一规则不多处维护.
- 实际影响: `workflow/verification-contract/SAFETY.md`, `workflow/navigate/TEMPLATES.md`.

## 事实

### 事实1 写作审核结果与静态范围
- 状态: 当前有效
- 来源: 清理前提交 66c76acebcd03e727d68b266ce65a17fa41b229d 的工作流写作审核, 初始对象 436b842; `general/writing-for-llm/check_skill.py` 和对应测试.
- 内容: 25 个 workflow 主文及所需附属文档被审核, codebase-map 排除; sandbox 的 12 参考和许可来源仅机械扫描/抽查. 三批完成重复说明, 标题/首屏, 指针/完成标准与普通 YAML description 冒号检查. 最后 25/25 check_skill OK, 123 个链接/锚点无断链, 活跃 frontmatter 无 YAML 失败, env_docs unittest 11 通过. 未实跑技能/未测触发或模型遵从率; 原建议不等于确认决策.

### 事实2 codebase-map 交付正文移除本仓库过程编号
- 状态: 当前有效
- 来源: 2026-11-01 我指出 codebase-map 主文/README 混入本次账本信息后的清理记录; `workflow/codebase-map/SKILL.md`, `workflow/codebase-map/README.md`, 相关历史提交.
- 内容: 当轮移除里程碑/决策/条文编号和跨出 skill 的 docs/changes 指针, 操作规则保留; 补 H1/构建链正向说明. 理由是安装后相对仓库历史路径断链, 过程编号对使用者无意义. scripts/tools 注释和测试未改; 当轮 codebase-map 85 项通过(21 秒), 不代表今天重跑或真实宿主端到端通过.
