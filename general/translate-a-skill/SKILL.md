---
name: translate-a-skill
description: 汉化英文 skill, 保持行为语义和低上下文负载.
disable-model-invocation: true
---

# 汉化与适配 Skill

将已有英文 skill 汉化或适配到目标运行时 (从零设计新 skill 请调用 `writing-for-llm` skill). 开始前调用 `writing-for-llm` skill 遵循其信息层级, 剪枝与第一视角规范.

全程完成标准: 所有操作步骤的中文译文只看中文即可准确执行, 无需回看英文原文.

## 1. 破译与分离三层内容

先读完源版 `SKILL.md` (含被引用的 sibling 参考文件) 与目标版及适用 `AGENTS.md`, **对照完成前不修改任何文件**. 阅读时分离三层并标出全部核心动词与约束强度词:
- **运行时字段**: 目标运行时真正消费的 frontmatter 字段 (如 pi 的 `name`, `description`, `disable-model-invocation` 等), 删未知噪音字段; 用户调用设 `disable-model-invocation: true` 并写一行人类摘要, 模型调用每分支只留一个触发器.
- **触发语义**: name, description, slash command 及开关短语.
- **执行语义**: 步骤, 规则, 例外, 边界条件与完成标准.

## 2. 先列行为差异表

动手翻译前先显式列出源版与目标版的行为差异 (缺失规则, 范围误缩/误扩, 示例技术栈偏向, 状态/关闭条件及例外边界), 每条记来源位置, 影响与处理决定, 不把行为变动藏在普通润色里.

## 3. 忠实翻译与强度守恒

- **强度与数量词守恒**: `must` / `must not` / `never` / `only` / `at most` 必须在中文中保持同等刚性 (`严禁`, `绝不`, `仅有一次`, `最多三个`), 绝不弱化为"建议/尽量"; 绝不因行文通顺删掉 `除非...否则...` 等窄例外与边界条件.
- **清晰工程中文**: 优先具体动作动词与直白规则句, 消除直译腔与生僻修辞; 保持原信息层级与就近放置, 不把分支参考材料硬塞回主文件.
- **允许保留英文的五类白名单**: (1) frontmatter key 与 metadata value; (2) 命令, slash command, 参数与开关短语; (3) 代码, API, 库名, 路径, 协议与硬件型号; (4) 强引导词 (如 `YAGNI`) 或共享术语; (5) skill 名称.

## 4. 机检与交付

汉化后执行校验并通读核对直译腔与操作顺序:

```bash
rg -n "[\x{ff0c}\x{3002}\x{ff1b}\x{ff1a}\x{ff01}\x{ff1f}\x{3001}\x{ff08}\x{ff09}\x{3010}\x{3011}\x{2014}]" <SKILL.md>
rg -n "[A-Za-z][A-Za-z0-9_./:@|*\-]*" <SKILL.md>
uv run python general/writing-for-llm/check_skill.py <SKILL.md>
```

首条扫描须 0 命中 (半角 ASCII 标点); 第二条人工审视残留英文均属白名单; 第三条退出 0.

交付时只报紧凑摘要 (不贴全文): 修改文件, 删留的运行时字段, 保留英文理由, 恢复或收紧的关键规则, 以及校验结果.
