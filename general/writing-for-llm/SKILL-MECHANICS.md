# Skill 机制

[`writing-for-llm`](SKILL.md) 的 skill 专属分支: 文档是 skill 时与通用写法的差异.

## 调用方式

提示词要调用另一个 skill 时, 统一写成调用 `skill-name` skill, 将真实 skill 名称放进反引号; Markdown 链接只表示材料引用, 不表示调用.

两种选择, 各付一种负载:

- **模型调用** skill 的 `description` 常驻上下文, 是 skill 的顶层 *上下文指针*: agent 能据它自动触发, 其他 skill 也能调用它; 我也能随时点名. 用常驻 *上下文负载* 换可发现性. description 写成触发器: 只写 agent 什么时候该调用它, 带上触发 *分支*, `SKILL.md` 的 *指针* 写法规则全部适用; 措辞指到 *分支* 本身, 不写成 `场景 (场景1/场景2)` 式 *冗余枚举*. 机制: 省略 `disable-model-invocation`.
- **用户调用** skill 的 description 不进上下文, agent 不知道它存在, 直到被提名. 零 *上下文负载*, 但消耗 *认知负载*: 得有人记得它存在, 并说得出名字. 机制: 设 `disable-model-invocation: true`; `description` 转为面向人类的一行摘要, 剥掉触发词.

调用方式先和我确认. 默认做成 *用户调用*; 只有当我有一个真会在 prompt 里用的独立触发词, 或 agent 与其他 skill 必须自行抵达它时, 才做成 *模型调用*, 拆出独立 skill 同理: 新的常驻 description 要付 *上下文负载*, 独立可达必须值这个价.

**按名字抵达**: 我在 prompt 里点名, 或另一个 skill 写 "调用 `x` skill" 时, agent 根据名字到 skill 目录下找到它, 无论调用方式. 它依赖环境里的路径 *指针* (本环境是 `AGENTS.md` 中指向 `~/.agents/skills/` 的一行), 且要求 skill 目录名与 frontmatter `name` 一致; 没有指针的环境里, *用户调用* skill 只有我能抵达.

多个 skill 共享的 *参考材料* 只存一份: 住进其中一个 skill, 其他 skill 用 "调用 `x` skill" 提名它; 需要 agent 自行发现时, 用一个内容全是 *参考材料* 的 *模型调用* skill 安置. 没有适合居住的 skill, 再放到 skill 系统外的普通文件.

## 命名

skill 的名字本身就是一个 *引导词*: 它在我的 prompt 和其他 skill 的 "调用 `x` skill" 里反复出现. 命名优先用预训练已有的概念词/术语 (`tdd`, `probe`, `handoff`); 没有贴切的现成词, 就退而动词短语 (`explore-repo`, `write-a-skill`), 让名字读起来像命令, 提名即指令.
名字必须是我真会在 prompt 里说出的词: 我不会说的名字, 触发器永远不会被扣动.

## codex 元数据

frontmatter 的 `disable-model-invocation: true` 对支持该字段的客户端生效; codex 侧不读该字段, 靠每个 skill 目录下的 `agents/openai.yaml` 达成同样的效果. 新增 skill, 或改动既有 skill 的调用方式时, 同步维护它. *用户调用* skill 要建该文件, 只写 `policy.allow_implicit_invocation: false`, 让 codex 只能显式点名; *模型调用* skill 不建文件, 走 codex 默认的允许隐式调用. 漏维护由 `tests/test_skills_codex_metadata.py` 守卫测试抓住.

## 路由 skill

*用户调用* skill 多到我记不住时, 堆积的 *认知负载* 靠 **路由 skill** 化解: 一个 *用户调用* skill, 列出其他 skill 的名字和各自何时取用, 让我只记一个. 它说出名字, agent 就能 *按名字抵达*.

## 脚本

写好或改好 skill 后, 运行与本文件同目录的 `check_skill.py`: `uv run python <该脚本的绝对路径> <目标 SKILL.md 的绝对路径>`. 它校验 frontmatter 中不需要语言判断的格式约束, 不判断调用方式, 触发措辞或内容质量. 退出码为 0 才算通过; 否则按报错修改后重跑, 不用目检替代.
