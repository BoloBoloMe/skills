# 报错与下一步

按原始输出定位, 对我说明现象, 影响和下一步. 仅在我要求或定位需要时附脱敏原文. 审批按 [调用与审批](../SKILL.md#调用与审批).

## 绑定与检出

| 现象 | 处置 |
|---|---|
| 创建绑定, 容器 ID 或实际 ImageDigest 与记录不符 | 可能是同名替换. 保留现场核对, 不接管, 启动或写入 |
| `PARTIAL 容器检出不符` | 核实 Git 桥, 分支, 完整提交和待保留改动. 工作区不可读时先修复读取问题. 保留已有检出, 不用删除重克隆代替恢复 |
| `PARTIAL 读取宿主分支` 失败 | 核实分支原文, 引用是否存在及读取权限. 不改引用绕过检查 |
| `access denied or repository not exported` | 对照固定 remote 和 daemon 导出范围, [子模块](submodules.md) 可能导出私有 gitdir. 核对 `git-daemon-export-ok`, 不猜路径 |
| `deny updating a hidden ref` | 目标超出本对可写范围, 只向登记的母体分支快进推送 |
| `denying non-fast-forward` | 容器内 fetch, 解决分叉再推 |
| `Working directory has unstaged changes` | 母体跟踪文件有改动, 先问我保留, 迁移或丢弃, 获准处理后再推 |

## 镜像与模板

| 现象 | 处置 |
|---|---|
| `AGENT-CONTRACT` 或无法确认只读预检能力 | 按不兼容处理, 走 [镜像准备](image-prep.md) 的分层构建审批, 不改旧容器 |
| `MODEL-CONFIG-IN-IMAGE` | 清单混入静态模型配置. 模型配置应由 birth 模板提供 |
| 记录镜像 digest 在本地不可解析 | 恢复可核对的镜像或走终结流程, 不回退到可变 tag |
| 镜像内模板解析器不接受快照 | 按错误中的镜像 ID 和原因核对解析器. 需新镜像时先获批准, 不手改快照或补假价格 |
| 镜像内工具自检失败 | 先核对镜像内 `/etc/swt-agent-template-contract` 与 `run.sandbox-worktree.agent-template-contract` 标签, 不当作模板字段问题 |
| 模板安装或检查失败 | 按 [模板与凭据](agent-templates.md) 重入, 不打印可能含 Key 的诊断 |
| 模型与业务共用变量冲突 | 只报变量名和用途, 等我决定再调整来源, 不通过另一注入渠道绕过过滤 |

## 接入

| 现象 | 处置 |
|---|---|
| `Address already in use` (pasta 125) | 宿主映射端口被占. 核实占用者, 经批准释放后重试或决定是否重建, 不自动换端口 |
| `APPLY-CONFLICT` | 防火墙中有其他容器规则, 交给 [网络维护](network.md) 核对, 不手动覆盖 |
| 项目配置或钩子失败 | 按 [项目接入](project-access.md) 核对主仓绑定, 权限和失败阶段, 不移除钩子绕过检查 |
