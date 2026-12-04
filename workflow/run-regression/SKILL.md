---
name: run-regression
description: 按开发阶段与 git diff 影响面分层选跑存量测试回归.
disable-model-invocation: true
---

按 `software-engineering-consensus` skill 的三类测试分层 (`*UnitTest` / `*IntegrationTest` / `*E2ETest` 或项目既有分组/选跑入口) 执行存量回归, 避免迭代中跑慢测拖慢节奏, 也避免交付前漏跑受影响边界. 若项目无法单独切分某层级, 宁可跑最小超集也不跳过.

## 开发迭代中

仅运行受影响模块或包的 `*UnitTest`, 不运行 `*IntegrationTest` 与 `*E2ETest`.

## 交付验收前

先检查当前变更的 `git diff` 影响面, 命中多档时取并集执行:

- **单模块内部逻辑**: 跑该模块及直接调用方的 `*UnitTest`, 以及直接覆盖该模块的 `*IntegrationTest`; 不跑 `*E2ETest`.
- **共享模块 / 公共领域模型 / 公开接口**: 全量跑 `*UnitTest`, 跑所有依赖该模块的 `*IntegrationTest`; 波及核心主链路时补跑对应 `*E2ETest`.
- **持久化 / 缓存 / 外部渠道**: 跑受影响模块 `*UnitTest`, 对应存储边界或渠道适配器及上游服务的全部 `*IntegrationTest`, 以及涉及受影响存储或渠道的 1-2 条核心 `*E2ETest`.
- **全局配置 / 依赖升级 / 鉴权 / 路由 / 事务切面**: 全量跑 `*UnitTest`, `*IntegrationTest` 与核心 `*E2ETest`.
- **仅文档 / 注释 / 纯日志 / 测试代码自身**: 仅改单个测试类时跑被改测试类; 改动或删除共享测试夹具/helper, 或重命名/迁移测试类时, 跑所有受影响测试类 (无精确依赖清单则跑该模块对应层级测试); 文档/注释受仓库守卫测试约束时跑对应守卫测试, 其余不跑.

## 完成标准

实跑所选范围并记录命中的影响面档位, 实际执行的测试命令与通过/失败统计; 若某层级因缺环境或权限无法运行, 明确标为 `未验证` 并列出未覆盖范围, 不得用低层级测试替代高层级结论.
