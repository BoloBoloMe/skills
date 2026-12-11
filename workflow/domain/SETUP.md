# 设置领域文档

在根 `AGENTS.md` 建立唯一的 `## 领域文档` 区块, 让后续会话明确领域文档布局.

1. **探索**: 检查根 `AGENTS.md` 及是否已有 `## 领域文档` 区块, 以及是否存在 `docs/language/UBIQUITOUS_LANGUAGE_MAP.md` (多上下文信号).
2. **确认布局**: 简短说明发现, 问我选择单上下文还是多上下文并附推荐:
   - **单上下文 (多数仓库)**: `docs/language/UBIQUITOUS_LANGUAGE.md` + `docs/adr/`.
   - **多上下文**: 根级 `UBIQUITOUS_LANGUAGE.md` + `UBIQUITOUS_LANGUAGE_MAP.md` + `docs/language/contexts/` + `docs/adr/contexts/`.
3. **写入**: 若 `AGENTS.md` 不存在先询问是否创建; 仅添加或更新唯一 `## 领域文档` 区块 (填已确认布局路径摘要), 不触碰其他内容.
4. **交付**: 直接汇报采用的布局与创建/更新的路径, 不展示全文.
