# 镜像准备

在 skill 目录用 `uv run python scripts/image-prep.py <子命令>`, 参数查相应 `--help`. 三层依次为共用工具 base, 显示栈 display, 项目依赖. 实际构建依据是脚本生成的 Containerfile, `image/Containerfile` 只供极简测试.

1. **确定需求.** 默认清单 `<records-root>/<项目slug>/requirements.md`, 指定清单优先. 缺失时从项目说明和依赖声明推导. 条目写名称, 版本约束和 `install=`/`probe=`. 探测默认 `<name> --version`, apt 项必写安装命令. 安装可能运行第三方脚本, 先向我说明版本, 来源, 安装和网络影响.
   完成标准: 清单已核实, 新写或修改内容已获我确认才落盘. 清单批准不代替构建授权.
2. **匹配已有镜像.** 用 `match --repo <主仓> --requirements <清单>`. 由脚本基于实测版本, 父镜像摘要和客户端契约选择, 不用标签名推断兼容性.
   完成标准: `REUSE` 可继续; `BUILD-NEW` 时列出缺口和拟构建层, 等我批准. `NO-DISPLAY` 或 `DISPLAY-STALE` 先处理父层.
3. **只构建获准的层.** 项目层用 `build --repo <主仓> --requirements <清单>`. `build-base` 和 `build-display` 仅在我明确要求时执行, 可指定 `--requirements`. 父层变化后重新匹配子层, 不给旧镜像改标签冒充兼容.
   完成标准: 构建成功后从 `<records-root>/<项目slug>/builds/<build-id>/` 核对 `build.json` 和 `contents.md` 的镜像摘要与实测清单. 用 `--image <ref>` 重跑 birth. 保留旧镜像和共享缓存, 构建记录不进项目 Git.

## 构建边界

- base 只带公共交互资源, 不带宿主认证, 会话, 代理, 信任状态或宿主说明. 公共资源出现符号链接时停下交我审查. 模型配置走 [创建模板](agent-templates.md), 不写进镜像.
- agy 的版本, 下载地址和摘要取生成计划. 官方 manifest 与产品主页不同域, 构建网络单独审批. 官方安装器不能指定固定版本, 遇 `AGY-PIN-DRIFT`, 摘要不符或网络不可达时保留失败, 不放宽校验. 构建只安装不启动, 运行期禁自更新.
- 修改宿主 skill 后, 先按 [分发边界](maintenance.md#分发边界) 区分挂载源码, 依赖卷与固定提示词, 再决定是否需构建.
