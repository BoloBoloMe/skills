---
name: domain-awareness
description: 只读感知当前工作目录的领域模型.
disable-model-invocation: true
---

# 领域感知

只读探测当前仓库的领域语言, 上下文边界与相关 ADR; 不创建或修改任何文件, 文档不存在如实报告, 不臆造领域事实.

## 阶段判定

- **设计阶段**: 优先按根 `AGENTS.md` 的领域文档约定查找; 无约定时探索 `docs/language/` 与 `docs/adr/`.
- **透传复用与执行阶段**: 上游已透传本交付单元的权威文件路径与结论摘要, 或既有执行产物 (`EXECUTION.md`, `issues/`) 的领域信息与本轮一致, 且无新增领域文档或重大变更时直接复用, 不重复探测; 若现行代码或文档与摘要冲突, 必须回查原件 (独立评审与验证环节遇疑即查原件).

## 单/多上下文布局判定

- **单上下文** (默认): 读 `docs/language/UBIQUITOUS_LANGUAGE.md` 与 `docs/adr/NNNN-*.md`.
- **多上下文** (存在 `docs/language/UBIQUITOUS_LANGUAGE_MAP.md` 或 `docs/language/contexts/`): 先读 `UBIQUITOUS_LANGUAGE_MAP.md` 确定上下文边界, 再读根级 `UBIQUITOUS_LANGUAGE.md` 及与当前任务相关的 `docs/language/contexts/*.md` 与 `docs/adr/contexts/*/`.

向调用方返回已定位的权威文件路径与结论摘要 (已定义术语, 边界, 相关 ADR 路径与发现的术语冲突). 完成标准: 已说明阶段, 遵循的约定或无约定事实, 以及找到的权威文件路径与术语/边界/ADR 摘要.
