---
name: codebase-map
description: 把代码库结构与依赖分层可视化成可交互页面, 手动用 build/serve/stop 三子命令分析并托管, 不被任何 skill 调用.
disable-model-invocation: true
---

# 代码库结构可视化

纯手动工具: 只由我手动调用, 任何 skill 都不调用它. 只产出代码库结构与分层可视化页面, 不做架构评审, 不提重构建议, 不参与验收判断; 仅在宿主机使用, 容器内拒绝且不降级.

## 三子命令

调用式: `uv run python <skill 目录>/scripts/codebase-map.py <build|serve|stop> ...` (三者职责独立, 不合并):

- `build <目标目录> [--exclude <glob>]... [--json]`: 只分析并产出数据 (`<目标库>/.codebase-map/cc.json` 与服务根副本), 不起服务. `--exclude` 可多次追加 glob 排除规则; `stats.notes` 含固定分母口径说明.
- `serve [--port <N>] [--address <IP>] [--json]`: 起或复用单例常驻服务 (默认沿用上次端口, 首次 8090), 交付局域网 URL 与交付说明. `--port` 仅在无存活实例时生效 (有实例先 `stop` 再换端口); `--address` 仅本次有效, 不落盘.
- `stop [--json]`: 停整个常驻服务 (无"只停单个库"语义, 无实例幂等成功), 数据副本保留.

## build 持锁窗口

`build` 全程持有运行时文件锁直至写完副本与 `state.json`; 分析期间并发的 `serve`/`stop` 会等锁, 超过 30 秒报 `internal_error` 退出. 请等正在运行的 `build` 结束后再执行 `serve`/`stop`.

## 交付与地址纪律

- 仅交付 `serve` 返回的局域网基址与每库完整 URL (`http://<已确认地址>:<端口>/?file=<键>`), 绝不给 loopback 地址或文件路径, 不猜地址. 自动地址唯一来源为 `~/.agents/sandbox-worktree/lan-address`; 若返回 `address_missing` (`no_confirmed_address`), 列出候选地址请我确认后用 `serve --address <已确认地址>` 重新交付.
- 原样转述 `serve` 输出的 `delivery_notes` 四类说明, 不改写数字与口径, 不说分层完全可信:
  1. 层号/环/向上依赖在官方依赖视图看; 3D 城市图用官方默认指标.
  2. 依赖抽取完整性未量化.
  3. 分母口径 (依赖树文件数, 零声明不入树, 测试/build 默认不扫, 分析端自带忽略单列).
  4. 未解析扩展名 (`unparsed_note`, 第 4 类): 逐库列出未入树扩展名与数量 (无则标无, 老数据缺统计则提示重新 build 可补).

## 错误处置, 清理与复原

- **错误处置**: 按脚本 JSON 输出的 `error.code` 与 `hint` 处置; 遇 `state_mismatch` 先核实 pid/端口归属并交我裁决, 再按复原步骤处理.
- **副本清理**: 全部副本在 `~/.agents/codebase-map/serve-root/` (`<库名>-<8位哈希>.cc.json`), 三子命令均不自动删除任何副本, 需清理时手动删除对应文件或整目录后重新 `build`.
- **状态复原**: 删掉 `~/.agents/codebase-map/` 即彻底放弃当前实例与全部副本; 复原须重跑 `build` (如需汉化界面, 再按同目录 [README.md](README.md) 跑 `build-zh.sh` 与 `stage.py frontend`).

## 版本口径与安全纪律

- 分析端锁定官方镜像 `codecharta/codecharta-analysis:2.3.0` (以单架构清单 digest 核对, 不信镜像内自报版本); 前端为官方英文 `vis-2.9.1` (首次初始化会覆盖服务根前端; 需汉化界面请在初始化后另行运行 `tools/stage.py frontend`, 详见同目录 [README.md](README.md)).
- 服务绑定 `0.0.0.0`, 无认证无 TLS, 同网段主体可读全部服务根内容; 只分析愿意公开的库, 不把敏感目录作为目标.
