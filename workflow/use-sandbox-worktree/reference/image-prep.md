# image-prep 细则

首次写项目需求清单, 构建/匹配镜像, 核对 base 复制内容时读本文件. agent 模板契约见 [agent-templates.md](agent-templates.md).

```text
uv run python <skill目录>/scripts/image-prep.py build-base    [--requirements <file>]
uv run python <skill目录>/scripts/image-prep.py build-display [--requirements <file>]
uv run python <skill目录>/scripts/image-prep.py match --repo <主仓> --requirements <file>
uv run python <skill目录>/scripts/image-prep.py build --repo <主仓> --requirements <file>
```

三层镜像: 共用 base 提供工具与公共资源, display 加显示栈, 项目层加项目依赖; 实际内容以生成的 Containerfile/contents.md 为准, 显示默认清单在 `image/requirements-browser.md`. 运行期源码, `.venv` 种子和固定快照的更新边界见 [维护](maintenance.md#分发边界).

- 需求条目 = 名称 + 版本要求 (`>= <= > < ==` 或裸名称), `install=`/`probe=`. 探测缺省 `<name> --version`, apt 条目必须写 install. 项目信号取仓库 AGENTS.md/README/依赖清单; 安装清单须展示并获我确认后才落盘/构建, 安装会运行第三方脚本. birth 的缺省清单在 `<records-root>/<项目slug>/requirements.md`, 调用 match/build 脚本时 `--requirements` 必填.
- agy 安装: base 固定安装官方版本, wrapper 与支持标记; 版本/下载地址/摘要以 `scripts/image-prep.py` 常量和生成的构建计划为准. 官方 manifest 与产品主页不是同域名, 构建网络需单独批准. 版本或摘要不符, 网络不可达都保持构建失败, 构建期只安装不启动 agy, 运行期禁自更新. 官方安装器没有版本钉扎参数, 因而由生成器检查固定版本漂移 (`AGY-PIN-DRIFT`); 选择依据见仓库 `docs/changes/agy-default-sandbox/` 的记录.
- base/display 只在我明说时重建, display 缺失/过期会报 `NO-DISPLAY`/`DISPLAY-STALE`, 须先按审批构建 display 再建项目层. base 更新使旧 display 失配, display 更新使旧项目层失配. 真正 base Containerfile 由 scripts/image-prep.py 生成, image/Containerfile 只是极简测试镜像.
- 固定客户端版本/初始化契约查 `scripts/image-prep.py` (含 `pi`/`codex`/`kimi-code`/`claude`/`agy`), 兼容性由脚本校验. base 层同时把 `/home/bolo/.claude/skills` 软链到 `/home/bolo/.agents/skills`, 供 Claude Code 直接发现只读挂载的宿主 skill 库. 模型配置只走 birth 模板, 不烘入模型配置/凭据/具体网关模板; 旧静态模型配置条目由脚本拒绝. 审批按 [主文件](../SKILL.md#调用与审批) 解释安装范围/网络/影响, 不让我读工具命令原文.
- Pi staging 只继承公共交互资源, 不继承主机模型/认证/会话/代理/信任状态; 排除项以生成器为准, 宿主 `~/AGENTS.md` 与 `~/docs` 不进镜像. 公共资源含符号链接时停止交我审查, 不放宽隔离规则.
- 匹配: 项目 label 候选按 build-id 从新到旧, contents 实测版本/摘要满足, 直接父 digest 等于当前 display, agent 契约匹配才 REUSE. display 须基于当前 base.
- 子层构建前校验父层契约, 不给旧父镜像新贴标签冒充兼容; 初始化工具契约变化须新镜像.
- tag = 日期-序号, digest = 内容精确版本, contents.md = 构建后的实测清单. 旧镜像/共享缓存 ID 保留, 不 rmi/prune.
- 记录: `<records-root>/<slug>/builds/<build-id>/`, display 在 `display/builds/`, 含 Containerfile/requirements.md/contents.md/build.json/context, 不进项目 Git.
