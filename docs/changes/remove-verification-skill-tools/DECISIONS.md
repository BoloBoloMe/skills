# 验证配方工具退役 决策账本

## 决策

### 决策1 删除两项配方工具且不搬规则
- 状态: 当前有效
- 约束性: 必须遵守
- 内容: 我先要求删除 create-verification-skill, 随后确认 maintain-verification-skill 一起删除. 删除两目录正文/元数据/漂移参考和 README 两行, 不迁移其规则, 其他技能不动; 既有项目配方可选支持保留. 理由和局部架构替代关系见 [ADR 0027](../../adr/0027-remove-project-verification-skill-tools.md). 历史设计与验证只作证据, 不当现行入口.
- 实际影响: 两项源目录与 README, 不删除真实安装副本或执行部署同步.

## 事实

### 事实1 删除范围与隔离检查
- 状态: 当前有效
- 来源: 基线 829a1ad 的删除/非作者复核记录; `tests/test_sync_to_pi.py`, `tests/test_skills_codex_metadata.py`, `sync-to-pi.py::_query_top_dir`.
- 内容: 源差异是 1 个 README 修改/5 个文件删除, 不是 6 个文件删除. 当时 38 项技能表与实际目录一致, 其余技能未变. 构建真实同步计划返回 24 个 workflow 项, 不含两项退役工具, 未执行同步; unittest 28+1 通过. 非作者复核撤回新项目配方永远为空的推断: 项目可自带/自行编写. 单文件 pytest 实际被缺 podman 的 conftest 阻断 exit 3, 无用例运行, 不算通过. 未跑真实部署/完整开发验收链, 不虚构人工接受.
