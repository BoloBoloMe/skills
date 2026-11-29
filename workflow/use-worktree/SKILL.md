---
name: use-worktree
description: Git worktree 布局识别, 创建, 删除, 迁移, 安全检查流程.
disable-model-invocation: true
---

# Git worktree 管理

## 标准布局

```text
<workspace>/<project>/
├─ <project>-<主分支名>                                    # main worktree
├─ <project>-<source-branch-slug>-<branch-slug>             # linked worktree
```

`<project>` 优先从 `origin` 推断 (无法推断问我); linked worktree 目录名记录创建时来源分支与目标分支 slug, 后续 rebase/merge 不自动改名.

## 硬规则

- Git 操作一律进入目标 worktree 或用 `git -C <worktree>`, 不在父目录假定 Git 上下文 (`scripts/slug.py` 与 `scripts/status.py` 相对本 skill 目录显式调用, 不依赖 cwd).
- 任何修改前必先运行 `uv run python <skill 目录>/scripts/status.py <路径>` 并报告目标 worktree, 分支, HEAD 与状态; 目标 dirty (含 untracked) 一律停下询问.
- 一次任务默认只改一个 worktree, 跨 worktree 对照默认只读; 删除/清理只用 `git worktree remove/prune`, 严禁 `--force` / `-D`.
- `drive-execution` 编排在仓库旁自建的 `<仓库名>.worktrees/` 属临时并发切片目录, 由该流程自管清理, 不适用本 skill 的标准布局迁移.
- 未指定路径时向上识别标准 `<workspace>/<project>/`, 不确定则列信息询问.

## 新建 worktree

1. 运行 `uv run python <skill 目录>/scripts/status.py <路径>` 判 `layout=standard|nonstandard`.
2. **标准布局**: 确认来源分支与目标分支, 询问是否 `git fetch --all --prune`, 用 `uv run python <skill 目录>/scripts/slug.py <project> <source> <target>` 生成目录名 (冲突先问):
   - 分支已存在且未被占用: `git worktree add <dir> <target>` (说明是 checkout 已有分支).
   - 分支不存在: `git worktree add -b <target> <dir> <source>`.
   - 分支已被其他 worktree 占用: 停下告知已有路径.
3. **非标准布局**: 先询问是否迁移到标准布局, 获批后按迁移流程执行.

## 删除 worktree

目标是 main worktree 时停止并确认 (等于删整个仓库). 报告状态并获我确认后执行 `git worktree remove <path>`, 再确认是否 `git worktree prune`.

## 迁移非标准布局

先确认 `<project>` 并校验涉及的全部 worktree 均干净 (任一 dirty 即停); 展示 before/after 路径, 平台无关移动步骤, `git worktree repair <paths...>` 与验证命令, 获我确认后执行并以 `git worktree list` 与 `status.py` 核验一致.

## 汇报

执行后回报变更路径, 验证命令与最终 Git 状态.
