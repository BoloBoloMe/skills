# 沙盒工作树文档审核决策账本

## 决策

### 决策1 只优化仓库文档
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 我要求审核并优化 `workflow/use-sandbox-worktree/`, 不改代码. 本次只调整仓库 skill 文档与容器提示词母本, 不修改真实 agent skills, 不自行部署; 我的提交/推送授权不包含部署授权.
- 实际影响: 文档优化已提交并推送为 `1dabf4fce2f983a7e466bf2ea098681ba5ea5910`, 未改脚本/扩展/镜像清单/模板配置/测试.

### 决策2 审批用大白话, 工具参数由 agent 处理
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 我看不懂工具返回的命令原文, 因此需要我决定时直接解释目标, 变化, 影响与可选结果, 不让我翻译 DECIDE 或 flags. 同次待决事项合并问, 已确认且仍有效的选择沿用; agent 内部处理收据与参数, 不降低原有审批要求, 始终允许暂缓/保留现场.
- 实际影响: 权威执行规则集中在 [SKILL.md 的调用与审批](../../../workflow/use-sandbox-worktree/SKILL.md#调用与审批), 分支文档引用它. 网络的 `--confirm` 接收据 ID, resume/agy 更新的 `--confirm` 是开关; 独立回放曾混淆二者, 已补明确区别并复核.

## 事实

### 事实1 交付与部署边界
- 状态: 当前有效
- 来源: 提交 `1dabf4fce2f983a7e466bf2ea098681ba5ea5910`, 本会话提交后 `git ls-remote origin refs/heads/main` 与本地 HEAD 一致.
- 内容: 本次优化已提交/推送, 不再沿用旧验证文档中的 "未提交" 状态. 运行期源码/镜像依赖种子/固定提示词快照的不同更新方式见 [维护与分发](../../../workflow/use-sandbox-worktree/reference/maintenance.md#分发边界); 仓库文档更新不等于真实 skills 或现有容器已部署.

### 事实2 定向检查通过, 但不证明真实容器可用
- 状态: 当前有效
- 来源: [文档检查](archive/evidence/document-checks.log), [frontmatter](archive/evidence/frontmatter.log), [元数据](archive/evidence/metadata.log), [环境文档](archive/evidence/swt-doc-env-docs.log), [提示词拼装](archive/evidence/stage-env.log), [交付](archive/evidence/swt-doc-delivery.log), [agy](archive/evidence/swt-doc-agy.log).
- 内容: 基线为 `0ab4c7d4fde31ab4fb3005b1612bdaa0e8582fc6`. 文档格式/链接/改动范围检查通过; 四套定向测试分别通过 11/7/20/55 项, 元数据另通过 1 项. 测试用 `uv run --no-project --offline python -m unittest discover -s tests -p <对应测试文件> -v`, 格式入口为 `general/writing-for-llm/check_skill.py`. 未安装依赖, 未操作真实容器/镜像/nft 或真实凭据; 真实生命周期/网络/显示/Google 登录续期未验证, 这些结果不代表全量部署安全.

### 事实3 模板安全套件存在基线同样失败
- 状态: 当前有效
- 来源: [基线原始输出](archive/evidence/swt-doc-baseline-safety.log), [本次原始输出](archive/evidence/swt-doc-current-safety.log).
- 内容: `test_agent_templates_safety.py` 两边均运行 88 项, 3 failures/1 error/2 skipped, 失败实例与报错相同. 涉及未验证容器镜像 pin 测试的缺失模拟响应, 固定快照重入的配置写入断言, 新/旧 ready resume 返回 1 而预期 0. 本次未修这些既有失败, 该套件不能称通过; 结论只适用于记录中的版本与运行条件.

### 事实4 独立场景回放已定点复核
- 状态: 当前有效
- 来源: [独立审核与六个场景回放](archive/INDEPENDENT-REVIEW.md).
- 内容: 独立 pi 会话用 `cli/glm-flash`, thinking `high`, 回放创建/网络重叠/强拆/显示诊断/多对定位/agy 更新. 首轮混淆 agy 确认参数并引用了已改旧句, 定点复核后消除; 拉窗双方模板与网关请求边界经只读核对一致. 最终报告未发现新的文档与代码冲突, 这是单次独立上下文回放及复核, 不是实际容器执行或多次 LLM 运行稳定性证明.
