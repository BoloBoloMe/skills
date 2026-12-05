# 测试分层与改动面映射 (MILESTONE-15/16)

## 默认入口: tests/run

**小改不再付全量** — `tests/run` 按 git 未提交改动面选跑受影响套件:

- `tests/run` — 改动面选跑 (m12 自动并行 -n 12, ~40s; 其他套件串行)
- `tests/run --fast` — 只跑受影响套件的快层 (秒级)
- `tests/run --all` — 全量串行回归 (里程碑关账口径)
- `tests/run <pytest 参数>` — 原样直通

## 两层跑法

- **快层**: 纯逻辑/mock/轻量子进程用例. 命令:
  `uv run --with pytest pytest -m "not e2e" -q`
  swt 核心套件 (m04/m07/m09/m12) 的快层合计秒级; 全仓快层约 110s
  (大头是 mailbox 真回环服务套件 ~52s 与 present 套件).
- **慢层 (e2e)**: 真实重外部资源用例 — 真容器 birth / 真镜像构建 (chromium 下载) /
  真 nft/netns. 按下方映射选跑, 不全量. m12 真容器前置条件见
  「m12 真容器前置条件」节. 命令:
  `uv run --with pytest pytest -m e2e -q tests/test_swt_mXX.py`
- **里程碑关账**: 全量回归 `tests/run --all` (两层都跑, 串行).

## e2e 归层规则 (tests/conftest.py 实施)

满足任一即 e2e, 新用例按此自我归类:

1. 类名以 `E2E` 结尾 (m07/m09 约定);
2. 继承链含 `SwtBirthFixture` (m12 真 birth);
3. 显式表 `_E2E_CLASS_TABLE` (类名不含 E2E 但创建真实重外部资源:
   m04 的 netns/nft/pasta 类, m12 的 TestTS004Containers/TestS2ContainerDirty).

判据一句话: 创建真实容器/镜像/netns/nft 即 e2e; fake 边界 (fake run/fake bin/
mock env) 与纯函数归快层.

## 改动面 → 必跑套件映射

| 改动面 | 必跑 | 层级 |
| --- | --- | --- |
| `scripts/swt.py` (birth/resume/status/terminate/network) | test_swt_m12.py + test_swt_clone_verify.py + test_swt_submodules.py + test_swt_llm_select_mount.py + test_swt_network_update.py + test_swt_network_e2e.py + test_swt_herdr.py + test_swt_novnc_access.py | e2e + 快层 |
| `scripts/herdr_machine.py` (宿主 Herdr 自动接线/回收) | test_swt_herdr.py | 快层, HOME/XDG_STATE_HOME 隔离, 真实 OpenSSH 配置解析与 Herdr list/remove |
| `scripts/env_docs.py` (生成节/host 回信会话) | test_env_docs.py + test_swt_stage_env.py + test_swt_herdr.py | 快层 |
| `scripts/net-firewall.py` (nft 黑/白名单/空间写锁) | test_swt_m04.py + test_swt_network_update.py + test_swt_network_e2e.py | e2e + 快层 |
| `scripts/network_update.py` (白名单维护事务/收据/进程) | test_swt_network_update.py + test_swt_network_e2e.py | e2e + 快层 |
| `scripts/image-prep.py` (镜像制备 build-base/match/build) | test_swt_m07.py | e2e |
| `scripts/agent_config/` (模板/入口/容器内工具, 含 Claude Code) 与 `scripts/swt.py` agy 部分 (agy 镜像门禁/白名单默认项/不复制宿主凭据) | test_swt_agy.py + test_agent_templates.py + test_agent_templates_safety.py | 快层 (unittest 入口, Podman/进程边界替换) |
| `scripts/swt-display.py` (登录墙/swt-vnc/noVNC) | test_swt_m09.py | e2e |
| `general/mailbox/scripts/mailbox.py` (通用信箱 skill) | test_mailbox_*.py | 快层 (真回环) |
| `general/mailbox/pi-extension/` / `tests/pi/mailbox/` (每会话取信/工具/场景夹具) | test_mailbox_listen_mark.py + test_mailbox_pi_identity.py + test_mailbox_audit.py | 快层, 含自动取信/关闭/同 id 多窗口, 同容器两 pi 的真实 HTTP 收信/新建/恢复 |
| 展示链交付/双 URL (birth 输出侧) | test_swt_web_access.py + test_swt_novnc_access.py + test_swt_m08_*.py | 快层 |
| `general/present/scripts/` | general/present/tests/ | 快层 |
| `workflow/codebase-map/scripts/`, `workflow/codebase-map/tests/`, `workflow/codebase-map/SKILL.md` 或 `workflow/codebase-map/README.md` (codebase-map v1 分析/服务脚本, 用例与 SKILL/README 文本契约) | workflow/codebase-map/tests/ | 快层 (该套件含一条 unshare mount ns 环境构造用例, 快层偏移备案) |

红线 (D036): 断言真实外部状态, 不靠 mock 替代系统行为. 分层只动跑法与夹具组织,
不降低证据等级; 快层用例的 fake 边界是被测系统之外的接缝 (如 podman 不存在于
该用例假设的环境), 不是把系统行为 mock 掉.

## 沙盒维护改进的独立验证

`uv run python -m pytest --confcutdir=/tmp tests/test_swt_network_update.py tests/test_swt_network_e2e.py -q`

- 快层覆盖 CLI/收据/持久化故障/中断/恢复/进程组收尾.
- e2e 仅创建独立 pasta 容器/本地 Git 桥/私有 DNS namespace, 逐个按自己的 ID 回收, 不清共享 rootless 桥表. 复用本地镜像, 不自动构建或拉取; birth 用已存在的契约 2 镜像和临时 skills/假模型 Key/本地模拟网关, 不读真实 Maven/模型凭据.
- `--confcutdir=/tmp` 刻意绕过本目录旧 conftest 的全机新增卷/孤儿清理钩子, 不把同时运行的业务资源纳入测试清理. 新文件的 e2e 标记自带, 不依赖该钩子.
- 公共文档的操作级检查/授权/报告另做定向执行/回放: `uv run python tests/fixtures/swt_maintenance_replay.py [证据JSON路径]`. 审批/工具链输入是固定场景, 不替代真实现场授权/构建验证. 证据见 `docs/changes/swt-maintenance-improvements/VALIDATION.md`. 不以关键词扫描冒充 agent 行为验证.

## 子模块独立回归

`uv run --with pytest python -m pytest --confcutdir=/tmp tests/test_swt_submodules.py -q -s`

真实 CLI/Git/单容器多子模块, 使用临时 HOME/records-root/假模型网关, 复用已存在的本地 base 镜像 (默认 `localhost/sandbox-worktree/base:2026.12.03-1`), 不构建/拉取. 只清夹具容器 ID/进程, 不继承 `SwtBirthFixture` 的默认防火墙 clear, 不加载 conftest 全机卷清理. 原始仓库与 CLI 日志保留于输出的 `/tmp/swt-submodules-*`, 作为可复查证据. 默认 `tests/run` 仍加载旧 conftest, 不享有此隔离; 并行业务资源存在时务必使用上述 `--confcutdir=/tmp` 跑法, 不运行默认全机清理入口.

## m12 真容器前置条件 (E2E-ISSUE-02)

- 镜像 `localhost/swt-m03:latest` 须带 agent-template 契约 2
  (label `run.sandbox-worktree.agent-template-contract=2`); 只需镜像, 不需要真
  模板/真 Key/真网关.
- 镜像内解析器还要能接受当前仓库的模板快照: birth 现在会在读主机凭据/建母体/
  建容器前, 按选定镜像跑一次只读预检 (`podman run --rm --pull=never
  --network=none`, 见 `workflow/use-sandbox-worktree/reference/agent-templates.md`).
  镜像 `2026.10.30-1` 这一代解析器要求模型带 `cost`, 会拒收当前模板
  (如 `glm` 省略 `cost`), 真 birth 会在预检处 exit 2 并提示申请兼容镜像. 跑
  m12 真容器层前先按 image-prep 审批重建 base/display/项目镜像, 或用已发布的
  兼容镜像 ref.
- 夹具 `SwtFixture.setUp` 自动拉起 `FakeAgentTemplate`
  (`tests/fixtures/agent_template_harness.py`): 临时模板根 + 假模板 (名
  `fixture-gateway`) + 假 Key (600 临时文件) + 本机模拟网关 (随机空闲端口,
  绑 0.0.0.0). 模板根经 `SWT_AGENT_TEMPLATES_DIR` 交给 swt 子进程; 退出时
  关网关/删临时根. 真容器 `--agent-template fixture-gateway` 由 `run_swt`
  自动补上, 既有 DECIDE 用例不受影响 (hostname/network-mode 照旧会出 DECIDE).
- 与宿主桌面解耦: 夹具默认把 `WAYLAND_DISPLAY=wayland-absent` 写进 swt 子进程
  (以及测试进程) 环境, 使 `swt.py host_wayland_socket()` 返回 None, 不再受宿主
  socket 权限 0775 影响. 确需真桌面直通的用例设 `SWT_TEST_ALLOW_HOST_DISPLAY=1`
  回到真实值 (默认不设).
- SSH: 夹具起 swt 子进程与 ssh_run 一律清掉 `SSH_AUTH_SOCK` 并加
  `IdentitiesOnly=yes`; 宿主 agent 注入过多密钥会触发 ssh
  "Too many authentication failures" 使容器 clone 失败.

## m12 跑法 (E2E-ISSUE-02 改串行, 原 MILESTONE-16 并行)

E2E-ISSUE-02 后 m12 真 birth 要走容器内客户端检查 (pi/codex/kimi, 单个 45s 超时)
与假网关; 并行时多容器抢资源会出现客户端检查超时/网关不可达, 且 6080 竞态下
夹具 birth 重试会撞新模板 guard ("容器 ID 与创建记录不同"). 故 `tests/run`
选中 m12 时改为**串行** (原 -n 12, ~40s; 现 ~9min). 需要并行试跑时手动:
`uv run --with pytest --with pytest-xdist pytest tests/test_swt_m12.py -n 4 -q`
(实测 -n 4 仍有上述两类偶发; 串行是唯一稳定口径)
(里程碑关账全量回归仍走串行: `tests/run --all`)

并行安全前提 (保留, 新用例仍须遵守):

- 容器名必须带夹具后缀 (`-{self.root.name[-6:]}`); birth 缺省 --name 由夹具按
  分支+后缀自动派生, 禁止硬编码固定容器名.
- 6080 是全局唯一偏好端口: 常规用例不得断言必须拿到 6080. 验证偏好用 TS201 的
  采样断言模式, 验证回落用 TS210 的重试构造模式.
- swt 探 6080 与 pasta 绑定间存在产品级 TOCTOU 竞态: birth/resume 的 6080 竞态
  PARTIAL 由夹具 `_invoke_swt` 自动消化 (birth rm 重建 / resume 重开收据重试),
  新用例不要自行断言这两类竞态 PARTIAL 的形态; ts508 类自造端口冲突断言不受
  影响 (端口非 6080).
- 会话级兜底 (conftest sessionfinish) 清理 swt-m12-test-* 孤儿进程 (git daemon/
  socat 桥) 与会话内新建匿名卷; 跨轮泄漏用 `podman volume ls` / `pgrep -af 'git
  daemon.*swt-m12-tes[t]'` 核查.

## m12 已知事项

- 用例类一律继承 `SwtBirthFixture`, 禁止继承 `TestTS201BirthChain`
  (继承会原样重跑其 birth 链大用例; M15 已清除 17 份此类重复).
- M15 基线轮的 TestMultiPairIsolation flake (BadStatusLine 读 ssh banner) 根因
  已修 (M16, swt identity_probe 容忍非 HTTP 应答, U-018).
- E2E-ISSUE-02 遗留 1 项红: `TestReviewP3ImageFreshness.
  test_rebirth_reports_newer_candidate_digest`. 根因在产品面 (不在夹具): 模板
  birth 重入在 stage=born 时提前返回 `已就绪 (固定模板未重装)`, 不再调
  `mark_newer_available`, 故 STATE.image.newer-available 恒 false; 且模板创建
  已把镜像 digest 固定, "重入换镜像" 被拒. 未改产品代码, 留待裁决.

## 已知基线失败 (未修, 保留记录)

`tests/test_agent_templates_safety.py` 有 3 条在本轮镜像预检/检出核对修复之前就红的快层用例, 未修也未绕开:

- `LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template`: 用例把 `configure_repo` 当"资源变更前必须失败"的桩, 但 born 重入确实会调 `configure_repo` 收敛配置.
- `ResumeTests.test_new_and_old_ready_resume_are_separate` (legacy=True/False): 用例期望 resume 返回 0, 当前 resume 先出 DECIDE 返回 1.

两处是产品行为与陈旧用例的冲突, 需单独裁决, 不在缺陷修复范围.
