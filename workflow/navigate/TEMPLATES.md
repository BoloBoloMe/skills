# 产物结构: ROADMAP.json

位置: `docs/changes/<feature-slug>/roadmap/ROADMAP.json`. 只存逻辑数据, 零展示坐标/颜色; 前沿 (未关闭且 `blocked_by` 全已关闭), 已关闭决策 (`close_summary` + `artifacts`) 与 DAG 边均由数据派生.

## Schema 速查

顶层允许字段: `schema_version` (自动 `"0.0.1"`), `title`, `destination` (1-2 句), `notes` (字符串数组), `milestones` (对象, 键如 `milestone-01`), `unknown_seas` (字符串数组), `off_course` (`{what, reason}` 数组).

`milestones.<id>` 字段:

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `title` | string | 是 | 简述 |
| `type` | string 枚举 | 是 | `research` / `deliberate` / `demo` / `poc` / `spec` / `execution-plan` / `implementation` / `verification` / `task` / `acceptance` |
| `question` | string | 是 | 本里程碑要解决的问题或交付内容 |
| `inputs` | `{content, source?}[]` | 新建必填 | 所需内容与可追溯来源 (`source` 为文件/章节/URL/提交号, 无则省略); 无输入写 `[]` |
| `output_dir` | string / null | 新建必填 | 传给下游 skill 的产物根目录 (同一交付单元共用, 默认 `docs/changes/<feature-slug>/`); 无则 `null` |
| `status` | string 枚举 | 否 | `待处理` (默认) / `进行中` / `已关闭` |
| `blocked_by` | string[] | 否 | 已存在的里程碑 id, 禁止环 |
| `artifacts` | string[] | 否 | 实际产出的文件, 报告或提交链接 |
| `close_summary` | string / null | 否 | 关闭摘要 |

新增里程碑须整体写入 `milestones.<new-id>` (含 5 个必填字段), 脚本自动补默认值并做整文档校验. 项目内路径从目标项目根目录解析; 产物内部相对引用按共识从产物根目录解析.

## path 语法与 CLI

`path` 用点分隔, 数字段为数组下标 (下标 == 长度即追加); `content` 先按 JSON 解析, 失败存裸字符串 (含引号/括号时外层套单引号传 JSON 字符串).

```bash
# 读
uv run python <skill 目录>/scripts/roadmap.py query <file> destination
uv run python <skill 目录>/scripts/roadmap.py query <file> milestones

# 写
uv run python <skill 目录>/scripts/roadmap.py save <file> destination '"到达时: ..."'
uv run python <skill 目录>/scripts/roadmap.py save <file> notes.0 '"方向结论..."'
uv run python <skill 目录>/scripts/roadmap.py save <file> milestones.milestone-01 '{"title": "...", "type": "spec", "question": "...", "inputs": [], "output_dir": "docs/changes/<feature-slug>/"}'
uv run python <skill 目录>/scripts/roadmap.py save <file> milestones.milestone-02.blocked_by '["milestone-01"]'
uv run python <skill 目录>/scripts/roadmap.py save <file> milestones.milestone-01.status '"进行中"'
uv run python <skill 目录>/scripts/roadmap.py save <file> milestones.milestone-01.artifacts '["docs/changes/<feature-slug>/PRODUCT.md"]'
uv run python <skill 目录>/scripts/roadmap.py save <file> milestones.milestone-01.close_summary '"已完成..."'

# 删
uv run python <skill 目录>/scripts/roadmap.py delete <file>
```
