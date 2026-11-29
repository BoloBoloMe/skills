# ADR 格式

存放在 `docs/adr/`, 按现有最大编号加一连续命名: `0001-slug.md`, `0002-slug.md` (需要第一篇时再建目录).

## 骨架

```md
# {决策简短标题}

{1-3 句话: 背景, 决策内容及原因.}
```

一篇 ADR 可以只是一段话, 价值在于记录做出了什么决策及为什么. 仅在真正增加价值时添加可选内容:
- frontmatter `Status` (`proposed | accepted | deprecated | superseded by ADR-NNNN`; key 与值保持英文, 中文说明放正文).
- **备选方案** (仅被拒方案值得记住时) 与 **后果** (仅存在不明显的下游影响时).
