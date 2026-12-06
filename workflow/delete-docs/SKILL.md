---
name: delete-docs
description: 清理过程文档并蒸馏长期资产.
disable-model-invocation: true
---

查看产物根目录中的内容及文档记录的仓库外实跑原始证据. 将其中内容归入一类:
- 事实与决策: 调用 `decision-ledger` skill 蒸馏进 `DECISIONS.md`; 实跑原始证据 (含仓库外路径) 先将其支撑的*事实*完整蒸馏进 `DECISIONS.md` 且不留指向待删原件的引用, 再全部删除 (删除仓库外路径前先列出待删路径请我确认)
- 架构决策与领域语言: 调用 `domain-modeling` skill 补录到 ADR 或 `UBIQUITOUS_LANGUAGE.md`
- 代码或以上两类文件仍需引用的长期材料: 归档到对应的产物根目录下
- 以上都不是 (含演示材料等过程产物): 删掉