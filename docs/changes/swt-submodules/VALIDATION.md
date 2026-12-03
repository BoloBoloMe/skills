# SWT 显式子模块接入

## 范围与不做事项

依据 `/tmp/skills/handoff/2026-12-03-swt-submodule-decisions.md` 的已确认决策实施. 实施与验证阶段只改源仓, 不提交/推送/同步部署, 不操作业务母体或已有业务容器.

验证与评审完成后, 用户另行明确授权提交源仓并推送 `origin/main`. 本文及审查报告中的未提交/HEAD 固定表述均指当时验证与评审快照; 后续提交不自动授权同步部署.

- 参数: `birth --submodule <主仓内路径> <已准备的宿主母体>` 可重复.
- 只接入主仓 `.gitmodules` 直接登记且有 gitlink 的子模块. 不递归, 不猜 URL/分支/母体, 不接入并排普通仓库.
- 使用各母体当前分支最新提交, 父仓旧 gitlink 不阻止初始化. 不自动提交或修改宿主父仓记录.
- 保留单仓流程与字段, 增可选子模块清单. 不建立通用多仓模型, 不加依赖/配置/镜像.
- 一个容器/daemon/Unix socket Git 桥, 精确开放登记母体, 禁 `--export-all` 与真实远端/宿主 SSH 凭据.
- 状态/恢复/终结逐仓核对. 任一仓未提交/未推回/无法检查即阻止直接终结. 所有登记母体均独占.

## 验证约定

沿用 pytest/unittest 和真实 Git. 用临时主仓/子模块/母体, 专用 records-root 与唯一命名容器, 复用已存在的本地兼容镜像. 不构建/拉取镜像, 不借用业务容器, 不读真实 Maven/模型凭据. 测试数据位于系统临时目录, 清理仅针对本次创建的容器 ID/进程/私有网络空间, 不运行旧全机清理钩子或默认防火墙 clear.

通过标准: 真实 birth 参数进入一个容器, 多个子模块使用不同母体分支且采用最新提交, 各仓提交/push 正确落地; 未登记仓不可访问, 新分支/tag/non-ff/删除拒绝; 重入保留数据且映射不可偷换; status/resume/terminate 逐仓处理并保护未回流数据; 母体占用在主仓/子模块两种角色间均有效; 单仓受影响行为回归.

## 结果

本轮授权修复已完成, 精确冻结版定向验证通过; 独立代码/旧行为影响复核与收尾 N1 复核均完成, 无未闭合的审查项. 正式验收由用户决定, 不自动部署.

- 基线 HEAD: `b3b763a25fd768d5f6eda0d265693c9e6b8c0ed2`, 未提交工作区. Git 2.53.0, uv 管理 Python 3.14.4, 本地 base 镜像 `localhost/sandbox-worktree/base:2026.12.03-1`, digest `sha256:7a12684556d1d3473d3f5604684b54936eab4fa745e55f5958f5f9c54735fe80`.
- 真实 CLI/Git/多子模块容器核心链路曾通过: `/tmp/swt-submodules-fourth.log`, `10 passed in 59.59s`. 原始仓库/16 次以上 CLI 操作日志: `/tmp/swt-submodules-_qk17tuq/`. 检查两个不同母体分支, 母体最新提交, 未指定直接/嵌套子模块不初始化, 每仓 push 落地, 新分支/tag/non-ff/删除拒绝, 未导出/母体内嵌套仓拒绝, 主仓与子模块角色互换占用/停止仍占用, 未回流与不可读子仓阻止终结, resume 修复全部仓桥地址与遗留读面隐藏, 最终正常终结保留母体, 后续单仓 birth/status/terminate 可用. 此记录早于追加 SSH 留证与 network 用例, 不是最终修订版通过证据.
- 定向快层: `/tmp/swt-submodules-regression-final.log`, 128 passed + 11 subtests. 包含 clone_verify/llm_select_mount/network_update/herdr/novnc_access.
- m12 安全定向层: `/tmp/swt-submodules-m12-serial.log`, 26 passed, 55 deselected. 不加载 conftest, 不选用 SwtBirthFixture. 并发试跑曾有 1 条因新增全局 birth 锁非阻塞竞争失败 (`/tmp/swt-submodules-m12-final.log`), 串行重跑通过; 独立审查确认当时的并发失败是新增行为; 后已改短段占用锁, 见下方修复后记录.
- 旧 network_e2e 7 条环境前置错误: `/tmp/swt-submodules-network.log`, 本机没有夹具硬编码镜像 `localhost/swt-m03:latest`; 未构建/拉取/打新 tag, 该套件未验证.
- 网络维护真实红态: `/tmp/swt-submodules-network-red3.log`, 原始夹具 `/tmp/swt-submodules-uop0y8rr/`, `birth` 成功后真实 `network update --confirm` exit 3, 错误为 `记录不是本对固定 Git 桥, 不访问真远端`, 写入 recovery-required. 根因是 NetworkHost.checks 仍按单仓母体目录生成 remote, 而子模块模式使用精确私有 gitdir. 这是修复前红态, 修复后的 update/recover 绿态见下方记录, 不把历史失败掩盖为通过.
- 独立审查: 本目录 `REVIEW.md`/`IMPACT-REVIEW.md` (后者已完成首轮). 首轮发现网络桥地址口径未贯穿维护入口/退役残留兼容/附加母体读面配置保护/残留 daemon 清理/全局锁并发行为与少量读盘保护缺口. 随后用户明确授权按最小范围修复, 已完成第二轮复核, 不把审查意见本身当运行通过证据.
- 两次工具调用因来信注入中断, 测试进程被终止, 不计通过; 残留容器经完整 ID 与本夹具 repo label 核对后单独回收, 原始数据保留在 `/tmp/swt-submodules-mm4pzmde/` 与 `/tmp/swt-submodules-bcqxldwb/`. 没有全机清理.

## 授权修复后的冻结版证据

- 源码 SHA256: `28943a01f6ee073427f7fccbfee0f04bca36775d4a6e3264696eff622f517228`. 测试 SHA256: `e93e35cc516a899bd873aa79201b0dc49e06baf10e14fd8667ab4dddae4f4b84`. HEAD 仍为基线, 未提交/推送/部署.
- `/tmp/swt-submodules-fix2.log`, exit 0, **13 passed in 80.36s**. 9 类非法映射均断言真实原因, 加仓级/worktree级读面配置保护与占用锁前置兼容, 全链路 e2e. 核心原始数据/CLI/SSH 日志: `/tmp/swt-submodules-zdkmg4kg/` (全部 CLI + `ssh.log` + Git 工作树/提交/记录), 多仓网络 update/recover 都从真实 CLI 成功, 原 `network update --confirm` 红态变绿, 不再遗留 network-change. network recover 的未完成事务来自夹具按真实规则/网络空间构造, 不是本次制造进程中断的证明.
- 短段锁由独立子进程在母体 runtime 登记后、birth 初始化结束前成功取得证明; 同时并行跑安全 m12 **26 passed** (`/tmp/swt-submodules-m12-fix.log`), 不再因无关 birth 锁竞争出旧行为失败. 原仓级操作锁仍快速拒绝同仓写操作.
- 读面配置保护: birth 遇仓级/母体级 uploadpack.hideRefs 拒绝且原值/原仓级 config 字节不变; resume 在改资源前拒绝并保留值, 人工清理夹具值后按原流程恢复. 不改真实用户配置.
- 子模块检出缺失导致 resume PARTIAL 时错误带具体 clone_dir, 恢复夹具检出后 resume 重入成功, 原有提交/未提交内容保留.
- 最终快层回归 `/tmp/swt-submodules-regression-fix.log`: **128 passed + 11 subtests**. 与 m12/多仓 e2e 同时运行, 各自资源隔离.
- 第一次修复后试跑 `/tmp/swt-submodules-fix1.log` 是测试预期不符: 原既有 resume 在现场手动修复后已就绪应返回 0, 测试误期望 DECIDE 1; 未改产品迁就断言, 修正为实际既有契约后上述精确冻结版通过.
- 保留取舍: 不扩大 daemon 清理范围 (正常仅一个同时导出全部登记母体的 daemon, 主母体可识别); 无关损坏 runtime 仍拒绝创建; 不增加管理层/新依赖/配置文件/镜像, 不把裸 dict 换成类, 不加纯为测试的注入接口. retired 历史残留不阻新建, 不迁移/删除它.
- 补充手动验证 (不计入功能测试通过数): `/tmp/swt-submodules-same-repo.py`, 日志 `/tmp/swt-submodules-same-repo.log`, exit 0. 同一子仓两个不同母体分支同时接入, 不存在的主母体通过 `--base main` 正常创建, 两个子模块各自 commit/push 落地, 父仓提交 gitlink/push, status 全部已回流, terminate 正常保留母体. 原始夹具/CLI/SSH 日志: `/tmp/swt-submodules-05t4oins/`.
- 未验证: 旧 network_e2e 套件缺硬编码镜像, m12 全重资源套件因危险清理未跑, 真实业务母体/平台依赖/部署不在本次验证.

## 最终收尾版证据

- 第二轮独立复核: `REVIEW.md`/`IMPACT-REVIEW.md` 第二轮章节确认主要修复闭合, 单仓旧行为未发现回归; 低风险观察按已定取舍保留. 审核者使用各自隔离 Git 夹具与保留日志, 没有重跑容器; 不称产品验收通过.
- 第二轮新发现的坏 containers 形状已用真 CLI 复现红态 (`/tmp/swt-submodules-malformed-red.log`, 4 failed), 再只加两行校验: 非列表/含非对象项即明确拒绝占用检查, 不跳过/不当作空闲. 未改母体占用与数据保留语义. `IMPACT-REVIEW.md` 第三轮独立复核用自身夹具与真 CLI 确认该修复生效, 合法记录未误拒, 无需再修.
- 最终源码 SHA256: `6f00306eb033e51f5e7ca5376d12b0996ed666a240298b9559d1124e5393dc9f`. 最终测试 SHA256: `529f0dc8d3da481c4273f003a858b42040a54e8a37ce148ce1cadea25442c2de`.
- `/tmp/swt-submodules-final.log`/`.exit`: **17 passed in 83.10s**, exit 0, 包含全部新增真 CLI/Git/容器链路与坏记录四类从红变绿. 最终 e2e 原始数据/CLI/SSH/记录: `/tmp/swt-submodules-hr23srm1/`.
- `/tmp/swt-submodules-regression-final2.log`: **128 passed + 11 subtests**. `/tmp/swt-submodules-m12-final2.log`: **26 passed**, 55 deselected. 总计 171 项定向功能检查通过, 不是全仓通过结论.
- `git diff --check` 通过. HEAD 与部署副本均未改, 未提交/推送/同步部署. 本轮临时测试容器/daemon 已按自身 ID/进程回收, 原始测试数据留在系统临时目录, 不清业务资源.

## 可复跑入口

```bash
uv run --no-project --with pytest --offline python -m pytest --confcutdir=/tmp tests/test_swt_submodules.py -q -s
uv run --no-project --with pytest --offline python -m pytest --confcutdir=/tmp tests/test_swt_clone_verify.py tests/test_swt_llm_select_mount.py tests/test_swt_network_update.py tests/test_swt_herdr.py tests/test_swt_novnc_access.py -m 'not e2e' -q
uv run --no-project --with pytest --offline python -m pytest --confcutdir=/tmp tests/test_swt_m12.py -k 'TestTS001 or TestTS002 or TestTS003 or TestTS005 or TestTS006 or TestTS007 or TestS5StaleMother or TestS4DaemonProbe or TestS1CliFlags or TestMigrationIdempotent or TestPastaNetworkMismatch or TestLanIp or TestS7HostWaylandSocket' -q
```

不执行默认全仓/m12 重资源入口, 不把已有业务容器当夹具. 当前成品未部署, 原业务镜像审批/平台依赖/业务容器创建与业务功能均未验证.
