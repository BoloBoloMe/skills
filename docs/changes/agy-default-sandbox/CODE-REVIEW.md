# 独立代码评审 (未提交工作区)

> 第二轮补查见文末 `## 补查与纠正 (第二轮, 追加)`: 该节取代前文 `## 汇总` 的 "无硬阻断" 结论, 撤回 C10, 并新增 X1/X2/X3/T9. 前文各分节正文按"追加后改正"阅读.

评审性质: 用户明确不提交, 因而本次不是 `<基准>...HEAD` 提交差异评审, 而是**清楚标记的未提交工作区独立审核**.
基准: `HEAD=37a6bf8ce851439372b18cff88987fc3394e9725` (`git rev-parse HEAD` 实跑, 评审结束时未变).
差异来源: `git diff HEAD --` (13 个 tracked 文件) + `git status` 未跟踪 `tests/test_swt_agy.py` 与 `docs/changes/agy-default-sandbox/` (后者另读).
审核者: 独立会话 `01a237c0-aa81-71a5-ba94-bb308735e55e`, 未参与实现; 全程只读代码, 未改作者文件/未提交/stash/reset/清理现场.
证据目录 (仓库外): `/tmp/review-agy/evidence/` (原始输出与 exit 码), `/tmp/review-agy/head/` (`git archive HEAD` 的独立基线副本), 一次性探针 `probe_token.py` / `probe_launch.py` 未入库.
授权边界: 未构建/拉取镜像, 未建容器/netns/nft, 未注入真实凭据, 未联网认证, 未装依赖; 实跑只用 `uv run --no-project --offline python -m unittest`, 未触发全仓 conftest 清理钩子.
旧行为影响评审不在本节范围 (由另一独立会话负责), 本报告不重复其结论.

已读文件 (完整读取): `workflow/use-sandbox-worktree/scripts/swt.py` 的 `fixed_stderr_reason`/`run_bytes`/`read_host_agy_token`/`inject_agy_token`/`agy_running`/`inject_agy_for_birth`/`agy_auth_update`/`birth`/`initialize_agent_template`/`template_call`/`matching_receipt`/`expire_receipts`/`decision_pending`/`upsert_container_record`/`locate_pair_runtime`/`main`/`parse_args`; `agent_config/common.py` 的 `filtered_env`/`client_env`/`agy_env`; `agent_config/launch.py` 全文; `agent_config/runtime.py` 的 `checked_path`/`install_payload`/`agy_token`/`tool_ready`/`main`; `agent_config/template.py` 的 `captured`/`capability_probe_source`/`preflight`/`image_compatible`/`image_agy_supported`/`image_agy_required`/`guard`/`operate`; `image-prep.py` 的 base/child 层贴标签与 match 段; `tests/test_swt_agy.py` 全文; `tests/test_agent_templates_safety.py` 的 `PiParserTests`/`LifecycleTests`/`HostBindingTests` 相关段; `docs/changes/agy-default-sandbox/*`; `reference/{agent-templates,delivery,risks,maintenance,image-prep}.md`; `SKILL.md`; `agent-prompts/ENV.md`; `workflow/{code-review,verification-contract}/**`.

## Spec 与验证证据

### S1 [已证实缺陷] VALIDATION 的 skip 归属错误, 与容器实况相反
- 位置: `docs/changes/agy-default-sandbox/VALIDATION.md:14`.
- 原文声称唯一跳过项是 `PiParserTests`, 理由是 `/opt/swt-agent-bin/pi` 不存在.
- 实测: `/opt/swt-agent-bin/pi` 存在且是可解析软链 (`-> .../@earendil-works/pi-coding-agent/dist/bundle/cli.js`), `Path("/opt/swt-agent-bin/pi").is_file()` 为 `True`; `python -m unittest -v tests.test_agent_templates_safety.PiParserTests` → `Ran 2 tests ... OK` (exit 0).
- 真实跳过项 (改动前后与 HEAD 副本一致): `tests.test_agent_templates_codex_validation.NativeContainerValidationTests.test_native_install_check_and_codex_parser_in_disposable_offline_container`, 原因 `真实容器验收须显式指定已批准的本地镜像`.
- 影响: 报告据此暗示 "真实 Pi 解析验收留给新测试容器", 实际本容器已经在用真实 Pi 解析器验收 (`test_agent_templates_safety.py:279-305`). 结论与证据链需重写; 未发现因此被掩盖的失败.

### S2 [已证实缺陷] VALIDATION 计数口径混算 (把失败 subtest 事件与用例通过数相加)
- 位置: `VALIDATION.md:9`, `VALIDATION.md:18`.
- 基线原文 "Ran 97 tests: 96 通过, 3 失败, 1 跳过" 合计 100 ≠ 97; 改动后 "Ran 131 tests, 128 通过, 3 失败, 1 跳过" 合计 132 ≠ 131.
- 实测 (dirty 工作区, 4 模块): `Ran 97`, `FAILED (failures=3, skipped=1)`, 其中 3 条 failure **事件**来自 **2 个用例** (`LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template` 1 条; `ResumeTests.test_new_and_old_ready_resume_are_separate` 的 `legacy=False`/`legacy=True` 两条 subtest 事件), 逐行统计 `... ok` 94 条. 即正确口径: 97 = 94 通过用例 + 2 失败用例 + 1 跳过 (失败事件 3 条).
- 改动后 (加 `tests.test_swt_agy`): `Ran 131`, `failures=3`, `skipped=1` → 128 通过用例 + 2 失败用例 + 1 跳过. 128 这个数字本身对, 但同一文档里基线的 96 与它不同源, 两处相加都多算.
- 影响: 证据表不可直接复核. 建议统一写 "Ran / 通过用例 / 失败用例 (失败事件数) / skipped".

### S3 [已核实通过] VALIDATION 其余计数逐条复现一致
以下均为我实跑 (原始输出与 exit 码在 `/tmp/review-agy/evidence/`):
- `tests.test_swt_agy`: `Ran 34 ... OK`, exit 0; 用例逐条列出 34 条, 与 VALIDATION 表格 6 个类一致.
- 受影响快层 10 模块 (`test_swt_list` 等): `Ran 142 ... OK`, exit 0.
- `tests.test_swt_m04.ArgumentGuardTestCase` + `tests.test_swt_m09.TestWsFrameDecode` + `test_swt_m07` 六个非 E2E 类: `Ran 15/1 失败` + `Ran 23/OK` = `Ran 38`, 1 失败 (`test_unreachable_netns_reported`, `rc 1 != 2`), 与 VALIDATION 一致.
- 该 m04 失败在 `git archive HEAD` 独立副本里同样失败 (`net-firewall.py` 本批未改), 证实属环境性既有失败, 与本改动无关.
- 基线 3 条失败在 HEAD 独立副本里逐条相同 → "3 条基线失败" 属实, 未删断言.

### S4 [已证实交付缺口] agy 支持标记没有任何生产者, 新 birth 门禁在现有工具链下必然拒绝
- 位置: `template.py:21` (定义 `AGY_SUPPORT_LABEL`), `template.py:446-459` (只读探测 + 门禁), `swt.py:3943-3946` (新 birth 硬门禁); 生产侧 `image-prep.py:633-641` (base 层标签字典) 与 `image-prep.py:700-709` (display/项目层标签字典) 均无该键; 全仓 `grep AGY_SUPPORT_LABEL|agy-support` 只有 `template.py` 两处读, 无写.
- 影响: 当前工具链构建的任何镜像都没有该 label → 按 `swt.py:3945` 的条件 (`not fixed_meta or not container_exists`) 所有**新**沙盒 birth 会被硬拒. `README.md:23`/`VALIDATION.md` 已把它声明为本阶段不做的镜像批次工作, 所以不是隐藏缺口; 但它意味着本树合入后会阻断新沙盒创建, 必须与镜像批次同批落地.
- 附带一致性缺口: `image-prep.py:666-671` 的 match/REUSE 只核对契约 label, 不认识 agy 标记 → `match` 可以给出 "REUSE 某镜像" 而 `birth` 又用该镜像被门禁拒, 两个入口结论矛盾. 建议镜像批次同时把标记接入 match.
- 相关文档缺口: `reference/image-prep.md` 未记该 label 的名称/含义, 后续实现者只能从代码猜.

### S5 [已证实缺陷] 交付口径与实现的状态值不闭合
- 位置: `reference/delivery.md:18` 只列 `injected` / `absent` / 无字段三种; 实现还会写 `exists` (`swt.py:1913` 记录, `swt.py:1919-1920` 打印) 与 `updated` (`swt.py:1990`).
- 另有可见性缺口: `agy.auth` 没有任何 CLI 出口. `grep -n agy swt.py` 显示 agy 相关标识只出现在新增函数里, `list_sandbox` (`swt.py:5730-5800` 起) 与 `print_delivery_lines`/`status` 均不含该字段 → 交付者按 delivery.md 分行报告时必须手读 `runtime/<identity>.json`, 文档没写这一步.
- 影响: 交付人照文档报状态会在 birth 重入 (`exists`) 与凭据更新 (`updated`) 两种场景报错/漏报, 也会缺失 "未登录" 之外的补注入指引.

### S6 [待裁决] 宿主源"存在但不可用"时, 硬失败 vs 照常 birth 的规格读法冲突
- 位置: `swt.py:1830-1852` (`read_host_agy_token` 对 空文件/非 600/非当前用户/软链 一律抛 `TemplateError`), `swt.py:1912` (`template_call(..., partial=True)` → `SwtError(3, "PARTIAL")`), 测试固化该行为: `tests/test_swt_agy.py:105-125` (空文件/644/属主不符均断言 `assertRaises`).
- 与 REQUIREMENTS 的关系: R3 要求 "拒软链和不安全路径/竞态" (与实现一致); R4 说 "宿主无可用文件时照常 birth ... 交付明确 agy 未登录" (空文件/644 也算 "无可用" 的一种读法).
- 现状: 空文件或 0644 文件会让**整个 birth 中止** (code 3 PARTIAL), 而不是交付一个 "agy 未登录" 的容器. 两种读法都讲得通, 请明确以哪种为准; 若按 R4, 需要把 "存在但不可用" 归到 `absent` 分支.

### S7 [待核实] `agy-d` 固定参数位置未对真实 CLI 验证
- 位置: `launch.py:29-40` (`agy-d` → `("agy", ("--dangerously-skip-permissions",))`), `launch.py:50-56` (`[binary, *defaults, *user]`).
- 我独立实跑确认参数序与不经 shell (`/tmp/review-agy/evidence/probe-launch.txt`: `argv = ['/opt/swt-agent-bin/agy', '--dangerously-skip-permissions', '-p', '任务']`), 但 agy 1.5.22 是否接受 "子命令之前" 的全局参数无法在本容器查证 (官方安装文档/分发格式未查证, `VALIDATION.md` 同口径). R1 的 "精确等于 `agy --dangerously-skip-permissions [用户参数]`" 满足字符串级要求, 语义是否等价待镜像批次实测.

### S8 [已证实缺口] 禁自动更新只在固定入口内生效
- 位置: `common.py:121-127` (`agy_env` 强制 `AGY_CLI_DISABLE_AUTO_UPDATE=true`).
- 该变量只在经 `/opt/swt-agent-bin/agy`/`agy-d` wrapper 启动时注入; 容器内用户直接运行镜像里的 agy 二进制 (或任何绕过 wrapper 的方式) 时没有该变量 → R2 "禁自动更新" 在源码层不成立, 只能靠镜像层 (ENV/配置/wrapper 全覆盖) 兜底. 当前镜像层未实现, 属待落地缺口, 不是本轮编码缺陷.

### S9 [已核实通过] CONTRACT 保持 2, 旧容器 resume 路径不受影响
- `common.py:12` 仍为 `CONTRACT = 2`; `runtime.py:262-267` 的 `tool_ready()` 只比对 `/etc/swt-agent-template-contract`, 不比对动作列表; `template.py:350-362` 的能力探针只检查 `validate` 是否存在. 因此把 `"token"` 加进 `TOOL_ACTIONS` (`common.py:15`) 不会让旧契约 2 镜像的 install/check/state/validate 失效.
- 新 birth 门禁只在 `not fixed_meta or not container_exists` 时执行 (`swt.py:3945`), 已有容器重入不看 agy 标记; `resume` 全程不调用 `inject_agy_for_birth` (全仓只有 `swt.py:4115` 一处调用) → R5 "resume 不注入不更新" 成立.

### S10 [已核实通过] 脱敏与凭据通道
- 凭据只经 stdin 进容器: `swt.py:1872-1876` (`podman exec -i ... token [update]`), 命令里只有容器名/固定路径, 无内容; 环境未传凭据; 子进程输出 `capture_output` 后只取白名单原因 (`swt.py:1793-1803`, `1805-1820`), 其它一律 "原始输出已隐藏".
- 我的独立探针确认异常文本不含内容 (`probe.txt` 第 5-8 段: 拒绝消息只有固定人话, 目标文件内容保持原样).
- DECIDE 指纹只用元数据 (`swt.py:1978-1981`: repo/identity/container/podman-id/source size+mtime-ns), 不含内容或摘要, 符合 R6 脱敏边界.

计数: 10 项 (已证实缺陷/缺口 6: S1 S2 S4 S5 S8 + S6 待裁决 1 + 待核实 1: S7 + 已核实通过 3: S3 S9 S10).
最严重: S4 (支持标记无生产者 → 新 birth 全拒, R1/R2 未交付且阻断后续验证) 与 S1/S2 (验证证据表两处失真, 需重写后方可作为验收依据).

## 代码规范与设计坏味道

### C1 [已证实, 判断性] 凭据写入按容器名绑定, 而仓库既有约定要求按完整 Podman ID
- 位置: `swt.py:1872-1876` (`podman exec -i --user root <container_name> ... token`), `swt.py:1891-1899` (`agy_running` 同样按名字 exec), 调用方 `swt.py:1912` 传 `container["name"]`, `swt.py:1989` 传 `args.name`.
- 对照既有约定: `reference/agent-templates.md:12` "installer 核对完整容器 ID/仓库/母体/令牌/摘要后才写配置"; `template.operate` 用 `cid` (`template.py:512-514`); 既有安全断言 `tests/test_agent_templates_safety.py:330-338` 明确要求凭据注入命令 `assertIn(CID, command)` 且 `assertNotIn("testbox", command)`.
- 影响: 写 Google 凭据这一步是所有新行为里最敏感的一次写操作, 却比既有客户端 Key 注入的目标绑定更弱; 若同名容器在 name 解析与 exec 之间被重建 (同名不同 ID), 凭据会写进非本次创建记录绑定的容器. birth 场景下 `record["podman-id"]` 当时已存在, 成本极低即可消除.
- 修法: birth 传 `container["record"]["podman-id"]`, update 用 `guard()` 返回的 `cid` (`template.py:461-478`); 顺带把 `agy_running` 也改成按 ID.

### C2 [已证实, 判断性] 双份错误文案耦合 (Shotgun Surgery)
- 位置: `swt.py:1793-1803` 的 `AGY_TOKEN_REFUSALS` 必须与 `runtime.py:203-240` 抛出的错误文案逐字一致 (`容器镜像无 agy 支持, 不接受凭据注入` / `凭据内容为空, 不注入` / `客户端目录/文件不得是符号链接` / `容器已有 agy 凭据{路径,权限,属主}不安全...` / `agy 凭据{输入过大,动作参数非法}`).
- 影响: 任一侧改字, 宿主侧只会降级成 "原始输出已隐藏", 不泄露但丢诊断信息, 且不会有测试红 (新测试里 `fixed_stderr_reason` 没有被单独断言过白名单与 runtime 文案的对应关系; `tests/test_swt_agy.py:659-676` 是手写一条文案字符串).
- 修法: 文案放 `common.py` 常量, 两侧引用同一常量.

### C3 [已证实, 判断性] 非更新模式绕过形状/权限检查并上报成功
- 位置: `runtime.py:233-234`: `if not overwrite: return {"status": "exists"}` 在 `S_ISREG`/600/属主 检查 (`runtime.py:235-240`) **之前**.
- 实测 (探针 `/tmp/review-agy/evidence/probe.txt` 第 4/5 段): 目标路径是**目录**或 **0644 文件**时返回 `{'status': 'exists'}`, 文件原样保留, 宿主据此打印 "容器已有登录凭据副本, 重入未覆盖" (`swt.py:1919-1920`) 并按 `auth=exists` 落记录.
- 影响: 与 R3 "拒...不安全路径" 的口径不一致: 一个权限不安全的容器副本会被当成正常状态交付, 既不自愈也不报异常. 修法: 非更新分支也校验形状/权限, 不合法就报拒因 (仍不覆盖).

### C4 [已证实缺陷] 未捕获的 `TemplateError` 逃出固定退出协议, 且与函数 docstring 矛盾
- 位置: `swt.py:1909` (`inject_agy_for_birth` 直接调 `agent_templates.image_agy_supported`), `swt.py:1951` (`agy_auth_update` 同样直接调); 该函数内部 `captured` 在命令不可执行/超时抛 `TemplateError` (`template.py:273-278`); `swt.py:6328-6341` 的 `main` 只捕获 `SwtError` 与 `OSError`.
- 实测: 探针第 9 段——把 PATH 指向不存在目录后调 `template.image_agy_supported(...)` → 抛 `TemplateError("初始化命令不可执行或超时, 原始输出已隐藏")`, 而不是返回 `False`. 因此 `template.py:445-449` 的 docstring "inspect 失败按不支持" 与 `tests/test_swt_agy.py:376-386` 的用例名 (`test_support_marker_probe_reads_label_only` 覆盖的 "inspect 失败" 只覆盖非零返回码) 都把最坏分支漏掉了.
- 影响: podman 卡住/套接字异常时, 用户看到 Python traceback + exit 1, 而不是本仓库统一的脱敏前置错误 (2) 或 PARTIAL (3); birth 场景还会跳过 PARTIAL 的 "可重入" 语义.
- 修法: 用 `template_call(...)` 包住这两处, 或让 `image_agy_supported` 在 `TemplateError` 时返回 `False` 并顺带修正 docstring 与测试.

### C5 [判断性] 同一次 birth 对同名容器重复外部探测, 门禁结论未绑定不可变 ID
- 位置: `swt.py:3945` `container_exists(args.name)` → `swt.py:4046` 再查一次 → `refresh_container` (`swt.py:2829-2840`) 内 `inspect_container(name)`.
- 影响: 一次 birth 里对同一名字做三次独立探测, 中间没有把 "通过门禁的镜像" 与 "稍后创建的容器" 用 ID 绑定; 与 C1 同源 (名字而非 ID). 属轻微重复查询 + 竞态面.

### C6 [判断性] 状态字符串散落成隐式状态机 (Primitive Obsession)
- 位置: `"injected"/"exists"/"updated"/"absent"` 分别出现在 `swt.py:1885` (报告结构校验), `swt.py:1913-1920` (记录与打印), `swt.py:1990`, 以及文档 `reference/delivery.md:18`.
- 影响: 没有单一枚举/常量, 文档已经漂移 (S5). 修法: 常量或 `enum.StrEnum` 一处定义, 文档与实现同源.

### C7 [判断性] 同类 stdin 边界出现两种实现
- 位置: 既有 `template.operate` 的文本+canonical JSON stdin 通道 (`template.py:495-520`), 新增 `swt.run_bytes` 的字节 stdin 通道 (`swt.py:1822-1828`).
- 判断: 字节通道对整文件凭据是必要的 (不能 JSON 转义), 但两套通道各自维护超时/异常脱敏 (120s vs 60s), 后续改协议要改两处. 属可接受的重复, 建议在 `run_bytes` 注释里写明与 `captured` 的分工.

### C8 [判断性] 新增第 6 个子命令与镜像标签没有决策记录
- 位置: `swt.py:4207-4216` (`agy-auth-update` 子命令), `swt.py:6319-6323` (dispatch); `docs/adr/0009-swt-five-subcommands-decision-receipt.md` 明确 "对外五个子命令 birth/resume/status/terminate/switch".
- 判断: 用户已在 REQUIREMENTS R6 授权该命令, 属记录缺口而非越权; 但仓库有 decision-ledger/ADR 习惯, 新命令 + 新镜像能力标记 + 新容器内动作都没有对应条目.

### C9 [判断性] "agy 已退出" 只做检查时点, 更新成功后不复查
- 位置: `swt.py:1956` (`agy_running` 检查) 到 `swt.py:1987` (`inject_agy_token(overwrite=True)`) 之间无锁也无复查.
- 影响: R6 的 "防并发改写" 只做到尽力: 检查后用户立刻启动 agy, 仍在运行中的 agy 可能用内存里的旧 token 覆盖回去. 建议更新后复检一次并给出告警行 (不阻断).

### C10 [判断性] 收据以 pair identity 为键, 同对多容器会互相作废待确认收据
- 位置: `swt.py:1963-1968` (`stale` → `expire_receipts(records_root, identity, kind, fingerprint)`), `expire_receipts` 会删掉同 kind 下指纹不同的**所有**收据 (`swt.py:2461-2477`).
- 影响: 同一绑定对里两个容器先后执行 `agy-auth-update` 时, 后者的运行会把前者未消费的收据清掉, 用户需重新确认; fail-closed, 不产生误写, 属体验问题. 与既有 `handle_dirty_decision` 同模式, 故只作提示.

计数: 10 项 (已证实缺陷/安全加固 3: C1 C3 C4 + 判断性 7: C2 C5 C6 C7 C8 C9 C10).
最严重: C1 (凭据写入未绑定完整容器 ID, 与既有约定和既有安全断言相反) 与 C4 (异常逃出固定退出协议 + docstring 与行为矛盾).

## 测试代码红线核查

### T1 [判断性, 红线 4 边界, 需裁决] `BirthWiringTests` mock 掉同文件内部协作者
- 位置: `tests/test_swt_agy.py:421-435` (`mock.patch.object(self.swt, "inject_agy_token", side_effect=fake_inject)`), `437-448` (`return_value="absent"`), `450-457` (`side_effect=AssertionError`), `459-467`.
- 问题: `inject_agy_token` 是同一个模块 `swt.py` 内的函数 (内部协作者). 于是 `test_missing_host_source_records_absent_and_birth_still_delivers` 里的 "absent" 完全来自桩返回值, 真实的宿主源校验与 Podman 边界在这条用例里一次都没跑; 用例名宣称的行为其实只由 `HostSourceTests` 覆盖 (`tests/test_swt_agy.py:62-160`). 两条用例拼起来才完整, 单看这条是同义反复风险.
- 未触及持久层红线: 记录文件是真实临时目录文件, 断言 `stored["containers"][0]["agy"]` 是真实 JSON 读回.
- 建议: 只替换 `self.swt.run_bytes` (真正外部边界), 让真实 `inject_agy_token` 走一遍源校验.

### T2 [已证实, 可失败断言缺口] 新门禁接入 `birth` 完全没有行为级回归
- 位置: `tests/test_agent_templates_safety.py:782` 新增 `self.agy_gate = mock.patch.object(template, "image_agy_required")`; 全文件里 `agy_gate` 只出现在 782 行, **从未断言** (`image_gate` 有 `assert_not_called`/`assert_called_once_with`, 见 799/812/866).
- 后果: 把 `swt.py:3943-3946` 的门禁调用整段删掉, 现有全部套件仍然全绿; 新套件 `BirthGateTests` (`tests/test_swt_agy.py:369-398`) 只测 `image_agy_required` 函数本身, 不测它在 birth 里的位置与分支条件 (`not fixed_meta or not container_exists`).
- 另外 `BirthWiringTests` 全部直接调 `swt.inject_agy_for_birth(...)` 这个内部函数, 真实 `birth()` 里的顺序 (注入在 `initialize_agent_template` 之前, `swt.py:4114-4117`) 与 stage 流转无测试覆盖.
- 建议: 在 safety 套件里对 `agy_gate` 加 `assert_called_once_with(pinned)` (新 birth) 与 `assert_not_called` (旧记录重入) 两条断言.

### T3 [已核实通过] 持久层没有替身
- 真实文件层: `tests/test_swt_agy.py:172-200` (容器内 token 动作, 临时 HOME + 真实支持标记文件), `500-560` (runtime 记录与 DECIDE 收据真实 JSON), `62-90` (宿主源真实文件).
- 只替换外部边界: `swt.run`/`swt.run_bytes`/`template.captured` (Podman), `launch.os.execve`, `swt.Path.home`, `runtime.HOME`/`AGY_SUPPORT_FILE`/`tool_ready` (容器 root 与契约文件). 这些都能归为被测系统之外, 未用内存假实现顶替记录/收据.
- 与红线文本对比: 未发现 "FakeRepository 式" 替身.

### T4 [已核实通过] 预期值来自字面量真相源, 无按实现重算
- 例: `tests/test_swt_agy.py:301-305` 断言 600/属主/内容/父目录 700; `269-271` 断言 `argv[1:] == ["--dangerously-skip-permissions", "-p", "x"]`; `566-570` 断言命令末两参 `["token", "update"]` 且 `payload == TOKEN`; `158-160` 断言 `{"status": "updated"}`. 均为独立字面量, 没有用被测函数重算期望.

### T5 [已核实通过] 接入既有入口, 未混入手动取证, 未删断言
- `tests/test_swt_agy.py` 沿用仓库 unittest 风格, 文件名符合 `test_*.py`, `pytest.ini` 的 `testpaths` 含 `tests`, 会被默认发现并运行; `tests/README.md:46` 已登记必跑映射.
- 改动只在 safety 套件加了 2 处 mock (`tests/test_agent_templates_safety.py:775` 追加 `inject_agy_for_birth`, `782` 新增 `agy_gate`), 未删断言, 未加 skip, 未吞异常; 我复核全仓 diff 后未发现新 skip 标记.
- 我的手动探针放在 `/tmp/review-agy/`, 未进仓库, 也不计入通过数.

### T6 [判断性] 标签探测的真实输出形态未验证
- 位置: `tests/test_swt_agy.py:376-386` + `513-536` 用假 `captured` 直接返回 `"1\n"`/`""`.
- 缺口: `podman image inspect --format '{{index .Labels "run.sandbox-worktree.agy-support"}}'` 在**无该标签**时的真实行为 (空行 + exit 0, 还是模板报错 + exit 1) 没有真实样本, 而这决定 `template.py:448-449` 的 `stdout.strip() == "1"` 判据是否稳. 建议镜像批次补一条真实 podman 输出夹具.

### T7 [判断性] 全局 `Path.home` 替换掩盖了真实路径拼接
- 位置: `tests/test_swt_agy.py:533` (`mock.patch.object(self.swt.Path, "home", return_value=self.host_home)`): 替换的是 `pathlib.Path.home` 全局方法, 影响面大.
- 缺口: 因此 "宿主源 = `Path.home() / .gemini/antigravity-cli/antigravity-oauth-token`" (`swt.py:1855`, `swt.py:1977`) 的真实路径拼接只验证了后缀常量, 没验证 `Path.home()` 的取值路径; 二者是一体行为, 建议用 `mock.patch.dict(os.environ, {"HOME": ...})` 走真实 `Path.home()`.

### T8 [判断性] 新子命令的 CLI 装配 (锁/require_command/分发) 无测试
- 位置: `tests/test_swt_agy.py:670-673` 只测 `parse_args` 的 `--name` 必填; 其余用例直接调 `swt.agy_auth_update(args, repo)` 绕过 `swt.py:6319-6323` 的 `require_command("podman"/"uv")` 与 `acquire_lock`.
- 判断: 与既有 `birth`/`resume` 测试口径不完全一致 (那些也多是直接调函数), 但新命令第一次接入 dispatch, 建议补一条 `main(["agy-auth-update", ...])` 的路径检查 (含无 podman 时 exit 2).

计数: 8 项 (判断性边界/覆盖 5: T1 T6 T7 T8 + 已证实覆盖缺口 1: T2 + 已核实通过 3: T3 T4 T5 — 其中 T1 需裁决).
最严重: T2 (新门禁接入无任何可失败断言, 删掉也不会红) 与 T1 (mock 同文件内部协作者, 用例名宣称的行为未在该用例内验证).

## 汇总

- `## Spec 与验证证据`: 10 项 (已证实缺陷 4: S1 S2 S4 S5; 已证实缺口 1: S8; 待裁决 1: S6; 待核实 1: S7; 已核实通过 3: S3 S9 S10). 最严重: S4, 其次 S1/S2.
- `## 代码规范与设计坏味道`: 10 项 (已证实 3: C1 C3 C4; 判断性 7: C2 C5 C6 C7 C8 C9 C10). 最严重: C1, 其次 C4.
- `## 测试代码红线核查`: 8 项 (已证实覆盖缺口 1: T2; 判断性 5: T1 T6 T7 T8; 已核实通过 3: T3 T4 T5). 最严重: T2, 其次 T1.
- 硬阻断项: 无 "持久层替身 / 同义反复恒真断言 / 手动验证混入默认测试集 / 违背既有测试栈 / 删断言换绿灯". 需裁决 1 项 (T1 是否按红线 4 判阻断), 需确认 1 项 (S6 的规格读法).
- 建议返工顺序: S4+S6 定调 (规格与镜像批次边界) → S1/S2 重写验证证据 → C1/C4 (安全绑定 + 退出协议) → C3/S5 (状态口径与文档) → T2/T1 (补断言) → 其余判断性项.
`HEAD` 保持 `37a6bf8ce851439372b18cff88987fc3394e9725`, 评审期间未提交, 未改动作者文件.
## 补查与纠正 (第二轮, 追加)

本节按补充要求追加补查与纠正, 不修改前文分节正文 (前文结论按本节改正). 只读代码, 未修产品代码; `HEAD` 仍 `37a6bf8ce851439372b18cff88987fc3394e9725`.
新增证据 (仓库外, 可复核): `/tmp/review-agy/probe_update_absent.py` → `evidence/probe-update-absent.txt`; `probe_timeout.py` → `evidence/probe-timeout.txt`; `probe_dir_swap.py` → `evidence/probe-dir-swap.txt`; 第一轮原件仍在 `evidence/{base4,base4-v,head-base,head-m04,post5,agy,agy-v,quick142,m04m09,m07,probe,probe-launch}.txt`.

### 一 分类纠正 (取代前文判断)

1. **硬阻断 (修正, 前文 "硬阻断项: 无" 作废)**:
   - `C1`: R6 "目标须完整 ID ... 吻合" 的写入侧实现错误 (检查用完整 ID, 写入用容器名), 已证实.
   - `C4`: 固定退出协议/脱敏边界实现错误 (`TemplateError` 逃出 `main` 的 `SwtError`/`OSError` 捕获), 已证实.
   - `X1` (新增, 见第二节): R4/R6 的"缺凭据后补注入"主路径实际写入却报 PARTIAL, 功能不可用, 已实跑复现.
   - `T1`: 直接 mock 同一文件内部协作者 `inject_agy_token`, 违反测试规范第 4 条, 不再作"是否适用"的裁决项, 按硬阻断记.
   - `T9` (新增, 见第五节): 容器内真实 token 文件层被预设返回值替代, 正是 X1 能全绿的原因; 我按"持久层不得用替身"口径判硬阻断 (判断依据写在第五节, 你可否决定级).
2. `C3`/`C4` 不再是"纯坏味道": 二者均为已证实实现缺陷 (C3 与 R3 "拒...不安全路径" 口径不一致; C4 属退出协议错误).
3. `T2` 的建议作废并按测试规范第 4 条改写: **不得**用 `assert_called_once_with` 之类的内部调用次数断言. 改为只替换真正外部边界 (`template.captured` 返回镜像 label), 让真实 `image_agy_required` 跑, 然后经**真实公开入口** `swt.birth(...)` 断言可观察行为: 旧镜像时 `PreconditionError` 文案含 "agy 支持标记", 且母体/daemon/容器记录等资源一个都没写 (沿用该套件既有的 `side_effect=AssertionError("resource mutation before gate")` 手法即可, 那是断言"资源未被创建", 不是断言调用次数); 旧记录重入 (容器已存在) 分支断言不抛该拒绝.
4. `C10` **撤回**: 一母体至多一个未终结容器是当前规则, 前文按"同对多容器"假设推出的收据互相作废问题不成立, 不构成发现 (不据此扩需求).
5. `S4` 定性调整: 镜像支持标记生产者/agy 安装层缺失是**已声明且未部署的整项交付缺口** (`README.md:23`), 非本次源码阶段违规, 不要求猜 URL 或越权构建; 保留其中的 `match`/REUSE 一致性建议 (镜像批次同批完成, 否则 `match` 结论与 birth 门禁矛盾).
6. `S1` 定性调整并区分证据来源: 作者**未保留历史日志** (自认), 原 skip 归属是未实测推断, 与容器实况相反; 我给出的 `PiParserTests` 实跑原件 (`evidence/head-base.txt`, `evidence/base4-v.txt`) 是**独立复跑证据**, 与"历史日志缺失"这一事实分开记录, 不用我的原件替作者补历史. `S2` 同此处理.
7. `S6` 保持"待用户澄清", 本报告不自行定调.

### 二 X1 [已证实, 硬阻断] 缺凭据目标首次 `agy-auth-update` 实际写入成功却报失败, 记录仍为 absent

- 触发条件即 R4/R6 与 `reference/delivery.md:18` 写明的主场景: 容器 `agy.auth=absent` (birth 时宿主无凭据), 之后用专门命令补注入.
- 关键代码 (已确认的错位): 容器侧 `runtime.py:215-232` 在**路径不存在**时无论 `overwrite` 取值都走"全新注入"分支并返回 `{"status": "injected"}` (`runtime.py:232`); 宿主侧 `swt.py:1884` 接受状态集合含 `injected`, 但 `swt.py:1886-1887` (`if overwrite and report["status"] != "updated"`) 又把它判成失败.
- 实跑 (`probe-update-absent.txt`, 容器侧用**真实** `agent_config.runtime.agy_token` 执行, 只替换 podman inspect/exec 与镜像 label 探测):
  - 直调容器侧: `runtime.agy_token(overwrite=True)` 在路径不存在时 → `{'status': 'injected'}`, 文件确实创建.
  - 第 1 轮不带 `--confirm`: exit 1 (DECIDE), 容器无文件, 记录 `{'supported': True, 'auth': 'absent'}`.
  - 第 2 轮带 `--confirm`: **exit 3 `PARTIAL agy 凭据更新未生效 (容器报告副本未变), 不交付`**, 但容器文件**已存在且内容等于宿主源**, 记录仍 `auth: absent`.
  - 第 3 轮重跑: 无 confirm exit 1, 再 confirm exit 0, 记录变 `auth: updated`.
- 后果: (a) 首次补注入对用户报"失败/未生效", 实际已写入; (b) 错误文案 "容器报告副本未变" 与事实相反; (c) 记录与容器实况分叉 (记录 absent, 容器已有凭据), 交付信息错; (d) 用户必须再走一轮 `--confirm` 才能成功 (额外确认, 且期间被误报为失败).
- 修法: 覆盖模式的成功集合应为 `injected`/`updated` (并按真实状态落记录), 或在容器侧让"路径不存在 + update"返回 `updated`; 同时把 X1 场景做成真实回归 (见 T9).

### 三 X2 [已证实] `run_bytes` 超时后"未改动容器凭据"的断言没有根据

- 位置: `swt.py:1822-1828` — `except (OSError, subprocess.TimeoutExpired): raise TemplateError("agy 凭据注入不能执行或超时, 未改动容器凭据")`.
- "不能执行" (OSError, 子进程未起) 时该文案成立; "超时" 时不成立: `subprocess.run(timeout=)` 只 kill 直接子进程 (podman 客户端), 容器内进程未必随之终止, 且写入可能发生在超时之前.
- 实跑 (`probe-timeout.txt`, 真实 subprocess): 命令"先落盘再 sleep 30", `timeout=0.3` → 抛 `TemplateError agy 凭据注入不能执行或超时, 未改动容器凭据`, 而目标文件**已写入** `WRITTEN-BY-CONTAINER`.
- 影响: 报告给用户的"未改动"是假保证, 会导致"失败了所以凭据一定没变"的后续判断 (含本工具自己的 PARTIAL 提示) 出错; 建议改为"结果未知, 请复核容器副本", 或在超时后补一次只读探测.
- 同源好消息: 超时分支不泄露内容 (仍是固定人话), 脱敏边界本身成立.

### 四 X3 检查时点与写时点之间的防护缺口 (代码风险与待修疑点; 合规并发复现未做)

- **X3a [已识别代码风险; 后果演示不计验证] 目录路径在 `checked_path` 之后被重复解析**:
  - 代码事实: `runtime.py:210` 用 `checked_path(..., create=True)` 做一次软链检查, 之后 `runtime.py:226-241` 的 `os.open(..., O_CREAT|O_EXCL|O_NOFOLLOW)` 与 `runtime.py:242-251` 的 `tempfile.mkstemp(dir=path.parent)` + `os.replace` 都按**字符串路径**重新解析父目录, 中间没有任何 dirfd/`openat`/`O_NOFOLLOW` 目录句柄或事后复检; 写入以 root 身份执行 (`swt.py:1872` `--user root`).
  - 证据强度 (已收窄): 现有 `probe_dir_swap.py` 的做法是把 `runtime.checked_path` 换成 `swapping_checked_path` 来**安排插入时机**, 属替换内部协作者, 违反本任务手动验证纪律; 它只展示"假定该时序发生"之后的后果 (`probe-dir-swap.txt` 里: 全新注入返回 `injected` 且文件落在容器内用户指定目录 (600, uid=bolo), HOME 内真实路径没有文件; 更新路径同报成功而 HOME 内真实副本仍是 `OLD`), **不计功能验证通过/失败**, 也不作为合规的并发复现证据.
  - 合规并发复现: **未做**. 后续若修此处, 须先用真实临时文件 + 外部并发文件操作取得可重复红态 (不内部 mock), 且不扩大到修旧 `install_payload`.
  - 风险结论: 仅按**代码阅读**成立 — `checked_path` 只查一次 (`runtime.py:210`), 之后 `os.open(O_CREAT|O_EXCL|O_NOFOLLOW)` (`runtime.py:217-218`) 与 `mkstemp` + `os.replace` (`runtime.py:242-251`) 都按字符串路径重新解析父目录, 期间没有 dirfd/`openat` 句柄或事后复检, 而写入以 root 执行 (`swt.py:1872`). 该形状在既有 `install_payload` (`runtime.py:89-97`) 同样存在, 非本改动独有; `agy_token` 的区别只是 update 分支可由容器内用户反复触发.
  - 建议 (等获批返工时做): 凭据写入改 dirfd 相对打开 (`openat`/`renameat`, 父目录 `O_DIRECTORY|O_NOFOLLOW`) 并在 `mkstemp` 后 `fstat` 父目录复核.
- **X3b [代码疑点, 未复现] 目标容器 ID 在检查与写入之间被替换**:
  - 代码事实: `swt.py:1949-1950` 用 `guard()` 核对完整 ID 与标签, 但随后所有容器操作都用**名字**: `swt.py:1956` (`agy_running` 的 `podman exec <name>`), `swt.py:1989`→`swt.py:1872` (`podman exec ... <name>`). 两次 exec 之间还夹着镜像 label 探测, 源文件 lstat 与收据读写, 窗口不小, 且写入前不再校验 ID.
  - 未能实跑: 权威授权不含建容器, 无法构造同名重建; 故仅列疑点, 不作"已发生"结论. 证据是代码顺序 + 既有约定 (`reference/agent-templates.md:12`, `tests/test_agent_templates_safety.py:330-338` 要求凭据命令只用完整 ID). 与 C1 同一修法.

### 五 T9 [已证实, 建议硬阻断] 集成测试用预设返回值替代真实容器内文件层, 掩盖 X1

- 位置: `tests/test_swt_agy.py:523-525` 的 `fake_run_bytes` (由 `patch_boundaries` 装) 对任何 update 调用都返回 `json.dumps({"status": "updated"})`; `566-590` 的 `test_confirm_consumes_receipt_updates_copy_and_record` 就建立在这个预设上. 真正写文件的容器侧代码 (`runtime.agy_token`) 在这条集成路径上从未执行 (它只在 `ContainerTokenTests` 里单独被调用).
- 后果: 34 条新用例全绿, 而"缺凭据容器首次补注入"这一主场景是错的 (X1). 即预期值由替身自证, 与被测实现同源.
- 修法 (与我这轮补查同法, 可行且轻): `swt.run_bytes` 的假实现不伪造状态, 而是把 stdin 交给真实 `runtime.agy_token` 执行 (真实临时 HOME + 真实 `/etc/swt-agy-support` 替身文件), 只替换 podman 进程边界; 断言"容器文件出现且内容等于宿主源 + 记录 auth 更新 + exit 0". 这样 X1 会立刻红.
- 判断范围限定: 本条只指出"真实容器内 token 文件层被预设状态顶替"这一处集成覆盖缺口; **不外推**成"所有用例里对真正外部 Podman 边界返回值的替换都违规" (那属正常外部边界替换), 也不据此要求改其它既有用例.

### 六 第二轮汇总 (取代前文 `## 汇总`)

- `## Spec 与验证证据`: 10 项 (已证实缺陷 3: S1 S2 S5; 已证实交付缺口 2: S4 S8; 待裁决 1: S6; 待核实 1: S7; 已核实通过 3: S3 S9 S10). 定性调整: S1/S2 区分"作者历史无日志"与"我的独立复跑原件"; S4 归已声明且未部署的整项交付缺口, 非本轮源码违规 (不计硬阻断). 最严重: S1/S2, 其次 S4 (阻断后续验证).
- `## 代码规范与设计坏味道`: **9 项** (撤回 C10): 已证实缺陷 3 (C1 C3 C4) + 判断性 6 (C2 C5 C6 C7 C8 C9). 本轮新增 X1/X2/X3a/X3b 另记在补查第二/三/四节, 不计入本节 9 项. 最严重: C1 (硬阻断), 其次 X1/C4.
- `## 测试代码红线核查`: **9 项** (T1..T9): 硬阻断 2 (T1 红线 4; T9 持久层替身, 定级我判, 你可否决) + 已证实覆盖缺口 1 (T2) + 判断性 3 (T6 T7 T8) + 已核实通过 3 (T3 T4 T5). X2 属补查第三节, 不计入本节. 最严重: T9/T1, 其次 T2.
- 硬阻断合计 (修正): C1, C4, X1, T1, T9. 需用户澄清 1 项 (S6); 无需裁决的边界项已全部并入硬阻断或已撤回.
- 次要缺陷仍成立且未被上文覆盖: C2, C3, C5, C6, C7, C8, C9, S5, S8, T2, T6, T7, T8, X2, X3b; 另 X3a 按已识别代码风险记录, 合规并发复现未做 (现有脚本仅为后果演示, 不计验证).
- 建议返工顺序: X1 (主路径不可用) → C1/X3b (写入绑定完整 ID) → C4/X2 (异常与超时语义) → C3/S5 (状态口径与交付文档) → T9/T1/T2 (真实容器侧与公开入口回归) → X3a (dirfd 写入) → C2/C5..C9/S8/T6..T8 顺次.
- 当前状态 (第三轮指示后): X3a 已按"已识别代码风险"记录, 现有脚本只作假定插入时序的后果演示, 不计验证通过/失败, 合规并发复现未做; 未再跑探针, 未改产品代码. 报告至此冻结, 等 Q7/Q8 与用户批准后的返工; 返工时复用本报告逐项核对 (修此处须先以真实临时文件 + 外部并发文件操作取得红态, 不内部 mock, 不扩大修旧 `install_payload`).
