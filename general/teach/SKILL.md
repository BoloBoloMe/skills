---
name: teach
description: 在当前目录建立长期学习工作区, 教我一个新技能或概念.
disable-model-invocation: true
---

# 长期教学工作区

将当前目录作为跨会话持续学习工作区, 严格区分私有学习状态与公开网页产物 (状态文件格式见 [FORMATS.md](FORMATS.md)):
- **私有状态 (留在工作区根, 绝不挂载到 Web 服务)**: `MISSION.md` (学习使命, 修改前先确认), `RESOURCES.md` (可信来源与社群), `GLOSSARY.md` (规范术语表), `NOTES.md` (偏好与上下文), `./learning-records/NNNN-<slug>.md` (仅在有理解证据, 已有基础, 纠正误解或使命变化时写入).
- **公开网页目录 (`./public/<topic-slug>/`)**: 按主题子目录隔离以防多课程在常驻服务扁平并集下互相遮蔽:
  - `./public/<topic-slug>/lessons/NNNN-<slug>.html`: 单一目标短课程.
  - `./public/<topic-slug>/reference/*.html`: 长期速查页.
  - `./public/<topic-slug>/assets/*`: 本主题跨课程复用的共享样式与组件 (优先复用, 新建后由页面相对链接 `../assets/...`).

## 启动与单轮流程

1. 读取 `MISSION.md`, `RESOURCES.md`, `GLOSSARY.md`, `NOTES.md`, 最近 `learning-records/` 及相关课程/速查页.
2. 若 `MISSION.md` 缺失或空泛, 先追问真实目标并获我确认后再建课程; 资源不足时先补可信来源.
3. 结合使命与学习记录判断最近发展区 (即使我点名主题, 过宽或偏离使命也要提醒收束).
4. 复用或扩充 `./public/<topic-slug>/assets/` 共享组件, 产出或更新本轮 lesson / reference / 状态文件.
5. 调用 `present` skill **仅挂载 `./public/` 目录** (严禁挂工作区根, 防止局域网暴露 `MISSION.md`/`NOTES.md`/`learning-records/`/`.git/`), 向我交付新 lesson 的已确认局域网 URL (`http://<已确认地址>:<端口>/<topic-slug>/lessons/NNNN-<slug>.html`). 页面文件名 (`NNNN-<slug>.html`) 与外链本地 `../assets/` 样式以本 skill 为准, 豁免 `present` 的单文件内联与 `YYYY-MM-DD-` 前缀约定.

完成标准: 已汇报新建/更新路径, 本课单一学习目标, 主要可信来源, 已确认局域网 URL 与下次学习建议.

## 教学与练习准则

- **追求长期保持而非当下流畅**: 知识只讲完成本课练习所需的最小量 (不写百科); 技能训练善用**合意困难** (提取练习, 跨会话间隔, 相近题型交错).
- **紧反馈练习**: 每节 lesson 必含即时可反馈的互动练习 (quiz, 轻量浏览器任务或真实步骤引导); quiz 各选项须保持字数, 长度, 语气与结构相近, 严禁用格式泄露答案.
- **真实实践智慧**: 遇到需实战检验的问题时先答再引向高声誉社群 (若我在 `RESOURCES.md`/`NOTES.md` 表明不加社群则尊重).

## 课程页面规范

- 中文正文与 UI (`<html lang="zh-CN">`, UTF-8), 优先系统可读中文字体栈, 干净排版, 可打印; 引用外文资源保留原题链接并用中文注明可信度与使用时机; 练习例子贴近中文母语者场景.
- 课程与速查页外链本主题 `../assets/` 共享样式与组件, 彼此用相对 HTML 锚点互联; **禁止引用外部 CDN**, 保证离线与局域网稳定打开.
- 每节 lesson 推荐 1 个核心 primary source, 并提醒我可随时向你追问.
