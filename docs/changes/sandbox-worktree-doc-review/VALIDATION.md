# 文档审核与验证

对象: `workflow/use-sandbox-worktree/` 的 SKILL.md, reference 与容器提示词母本. 基线: `0ab4c7d4fde31ab4fb3005b1612bdaa0e8582fc6`. 只改文档, 保留用户调用方式; 没改脚本/扩展/镜像清单/模板配置/测试, 未提交 Git, 未同步真实 agent skills.

## 审核结论与改动

- **审批原文不适合我读**: 原主文件要求逐字转述 DECIDE, birth/network 等重复这一要求. 统一为主文件的审批协议: 用大白话说明目标/变化/影响/选项, 同次待决合并问, 我用自然语言答复, agent 内部保留收据与原 flags. 没有取消构建/网络变更/强拆/凭据更新的确认.
- **状态可能串到另一对**: `swt.py:pick_primary_runtime/build_state` 的顶层字段兼容主对, 全部容器另在 `containers[]`. 改为从 `mothers[]` 定位并按容器名关联实测状态; `network-change` 未完整透出 status, 明确只读核对目标 runtime, 不把缺字段当作无事务.
- **子模块分支掩埋主流程**: 创建, gitlink 与保护条件集中到 `reference/submodules.md`, 主流程保留必达指针. 独占/逐仓检查/未知成果阻止直接终结的要求不变.
- **恢复指令有误伤风险**: 原 ops 同时要求精确识别导出路径, 又给目录子串 `pkill -f`; 去掉批量杀进程示例, 要求核对记录 PID/当前命令行/全部精确导出路径. 异值配置须说明范围并获准, 不先清空未知配置. 子模块已有读隐藏不能套用主仓旧形态自愈.
- **运行期更新边界矛盾**: 原 maintenance 说 present 更新必须重建镜像, 与 `swt.py:create_container` 的宿主源码只读挂载不符. 统一区分实时源码/镜像内 wrapper 与 `.venv` 种子/birth 固定提示词快照, 不把源码同步当成依赖同步.
- **完成结论过强**: 修正 push 即交付, 删除容器后代码仍保留, 副本状态等于登录有效, 新 socket/后台命令等于窗口可见的表述. 显示诊断返回 1 不是待审批; 写入探测先核授权再执行.
- **重复与环境缓存**: 默认 Google 网段, agy 版本/下载常量, Git 配置期望值与镜像继承列表回归代码真相源, 文档只维护访问面/理由/审批边界. 去掉 errors 重复行, 命令显式按 skill 目录解析.

## 已运行检查

运行时使用 `uv run --no-project --offline python`, 不安装依赖. unittest 入口不加载 pytest 的全机清理钩子; 未创建/停止/删除真实容器, 未构建/拉取镜像, 未改 nft 或访问真实凭据. 定向测试使用既有夹具的临时文件/本地模拟服务或外部边界替换, 不代表真实 sandbox 全链路通过.

| 检查 | 结果 | 原始证据 |
| --- | --- | --- |
| 文档相对链接/ASCII标点/改动范围/`git diff --check` | 通过, 只有文档改动; 正文字符数 29924 -> 27842 | [document-checks](evidence/document-checks.log) |
| `general/writing-for-llm/check_skill.py workflow/use-sandbox-worktree/SKILL.md` | 通过, exit 0 | [frontmatter](evidence/frontmatter.log) |
| `unittest discover -s tests -p test_skills_codex_metadata.py -v` | 1 项通过 | [metadata](evidence/metadata.log) |
| `unittest discover -s tests -p test_env_docs.py -v` | 11 项通过 | [env_docs](evidence/swt-doc-env-docs.log) |
| `unittest discover -s tests -p test_swt_stage_env.py -v` | 7 项通过, 实际母本能拼装三份指令 | [stage-env](evidence/stage-env.log) |
| `unittest discover -s tests -p test_swt_m08_delivery.py -v` | 20 项通过 | [delivery](evidence/swt-doc-delivery.log) |
| `unittest discover -s tests -p test_swt_agy.py -v` | 55 项通过 | [agy](evidence/swt-doc-agy.log) |
| `unittest discover -s tests -p test_agent_templates_safety.py -v` | 失败, 基线同样失败, 见下文 | [当前](evidence/swt-doc-current-safety.log), [基线](evidence/swt-doc-baseline-safety.log) |

`test_agent_templates_safety.py` 两边均运行 88 项, 3 failures/1 error/2 skipped. 基线从 `git archive HEAD` 解到系统临时目录, 使用同一入口. 四个失败实例名称与报错相同: 未验证容器镜像 pin 测试缺 Podman fake 响应, 固定快照重入测试遇配置写入断言, 新/旧 ready resume 两个子场景均返回 1 而预期 0. 本次没有代码差异, 不修这些既有失败, 不把该套件说成通过.

## 行为验证与范围

独立 pi 会话使用 `cli/glm-flash`, thinking `high`, 按 [固定场景任务](REVIEW-TASK.md) 阅读文档并回放审批/强拆/网络重叠/诊断/多对/agy 场景, 结果记录于 `INDEPENDENT-REVIEW.md`. 初次回放发现审核者把 agy 的布尔 `--confirm` 误写成网络命令的收据参数, 已补充主文件两者区别并要求复核; 同时明确工具只有强拆选项不意味着我不能暂缓. 初次报告引用了作者已更正的旧网络来源句, 以最终工作区复查为准. 这是独立上下文的一次场景回放及定点复核, 不等于真实容器执行, 不声称多次 LLM 运行稳定性已验证.
定点复核后, 六个场景的审批结果符合文档: 自然语言提问/明确保留选项/未经批准不执行/有效答复映射正确参数; 最终报告未发现新的文档与代码冲突. 此结论来自一份独立回放报告, 不是实际工具执行或重复运行统计.
真实 birth/resume/terminate/network/窗口拉起与 Google 登录续期均未实测. 文档更新尚未部署, 真实 skills 与现有容器提示词不受本次仓库编辑影响.
