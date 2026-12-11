---
name: cleanup
description: 清理代码注释, 低价值测试或过程文档并蒸馏长期资产.
disable-model-invocation: true
---

# 清理

按我指定的清理对象与范围选择分支; 未指定对象或范围时先问我, 不自行扩大清理范围. 命中多个对象时依次执行并各自满足对应完成标准.

## 选择分支

- **代码注释**: 清理无价值注释, 转化借口或决策注释 -> [COMMENTS.md](COMMENTS.md)
- **测试代码**: 清理低价值, 耦合或错位测试并产出补测提案 -> [TESTS.md](TESTS.md)
- **过程文档与实跑原件**: 清理产物根目录, demo 与仓库外实跑原件并蒸馏长期资产 -> [DOCS.md](DOCS.md)
