# 第四轮增量只读复核 (agy-round4-review)

复核性质: 未提交工作区增量独立审核. 基准 `HEAD=37a6bf8ce851439372b18cff88987fc3394e9725` (实跑 `git rev-parse`, 复核期间未变).
增量界定 (自己核对, 不采信自报):
- `round4/before` 与第三轮终态 (`round3/final-source`) 逐文件 SHA256 **完全一致**;
- `round4/final` 与当前工作区 7 个文件 (tests/test_swt_agy.py, agent_config/runtime.py, agent_config/template.py, VALIDATION.md, ROUND4.md, REQUIREMENTS.md, ROUND3.md) 逐文件 SHA256 **完全一致**;
- 因此本轮增量就是这 7 个文件的 `round4.diff` (192 行), 没有其他改动.
复核者: 独立会话 `01a237c0-aa81-71a5-ba94-bb308735e55e`, 未参与实现. 只读源码/测试/作者与上轮审核原件; 未建容器/netns, 未构建拉镜像, 未联网, 未装依赖, 未提交; `/tmp/agy-evidence-rework/round3`, `/tmp/rework-review-p3`, `/tmp/round3-review-p3`, `/tmp/agy-race-diag` 未改 (无 02:20 之后的新文件).
本轮原件: `/tmp/round4-review-p3/`.

## 阻断项

**无.**

## 六项逐条

### 1 只读探测与写入共用同一目录安全判定 — **通过**

- 代码: 新增 `runtime.py:_agy_directory_safe(info, uid, *, in_home)` = `S_ISDIR and (not in_home or (uid == bolo and not mode & 0o022))`. 探测 `agy_copy_state` 从 `/` 逐段 `O_RDONLY|O_DIRECTORY|O_NOFOLLOW` 打开 (`runtime.py:224-234`), 对每段用该判定, 不合规即回 `illegal/AGY_ERR_DIR_OPEN`; 叶内目标用 `os.stat(..., dir_fd=parent_fd, follow_symlinks=False)` 判 软链/非普通/600/属主 (`:235-249`), 全程不创建, 不改权限, 不 chmod.
- 写入 `agy_token` 的目录检查由原来的两条内联判断 (`S_ISDIR` + in_home 时 `uid==bolo and not mode&0o022`) 改为调用同一判定 (`:306`), 顺序与其余结构未动 (open → fstat → 检查 → 叶 chmod 0700 → 目标 stat → 写入/换名).
- 逐条比对 before/after: `in_home=True` 与 `False` 两种情形的条件与旧内联判断**逐字等价**, 未放宽; 探测额外的好处是也不再走 `checked_path` 的旧字符串结论.
- 实跑 (下面的矩阵) 与代码一致: 探测与写入在 0775/0755/0700/叶目录/ HOME 各场景同判.

### 2 0775 中间目录真文件层复跑 — **通过**

我自己写 `/tmp/round4-review-p3/permission_matrix.py` (真实 `runtime.agy_copy_state`/`runtime.agy_token`; 只设 `runtime.HOME`/`AGY_SUPPORT_FILE` 环境接缝; 不 mock 目录检查/写入/持久层), 真文件层结果 (`permission-matrix.txt`, exit 0, `ALL_ASSERTIONS_PASS: True`):

| 场景 | 探测 | 更新 | 原副本保留 | 探测无副作用 |
| --- | --- | --- | --- | --- |
| `.gemini` 0775 | `illegal/AGY_ERR_DIR_OPEN` | 拒绝同原因 | 是 | 是 |
| `.gemini` 0755 | `legal` | `updated` | - (被覆盖) | 是 |
| `.gemini` 0700 | `legal` | `updated` | - | 是 |
| 叶目录 0775 | `illegal/DIR_OPEN` | 拒绝 | 是 | 是 |
| HOME 0775 | `illegal/DIR_OPEN` | 拒绝 | 是 | 是 |
| 复检 叶 0700 | `legal` | `updated` | - | 是 |
| `.gemini` 缺失 | `missing` | - | - | 探测未创建目录 |

- 结论: 0775 中间目录探测报 illegal 且更新拒绝并保留原副本; 0755/0700 仍合法, 没有被收严成误拒; 探测不改副本内容/mtime/目录权限, 也不创建缺失目录.

### 3 R2 改写与实现一致, 无残留旧说法 — **通过**

- `REQUIREMENTS.md:14-15`: "版本必须等于 1.5.22; 用官方清单自带的 SHA512 校验下载包. 这是依赖官方清单的完整性校验, 不是独立摘要钉扎; 不能据此识别官方清单与同版本下载包一起被替换." + "原记载的 SHA256 `315ce537...` 未经本轮核实, 其钉的对象不明, 因此不作为验收条件." → 与 `image-prep.py` 实现 (版本相等门禁 + manifest `sha512` 原样 `sha512sum -c`) 一致.
- 全仓 `grep SHA256`: 除 `REQUIREMENTS.md:15` 这条"不作验收条件"外, 只有 `IMPACT-REVIEW.md:167` 的镜像 pin `sha256:` (无关) 与审核文档对历史冲突的转述; **没有** 残留 "已校验 SHA256" 的说法. `ROUND3.md:9` / `VALIDATION.md` 的第四轮补记均按新口径.

### 4 上轮四处文档准度 — **通过**

- `ROUND3.md:11` 已改成: 3 个错误中 2 个是夹具缺 HOME (`test_fresh_injection_persists_record_and_uses_full_id` / `test_first_confirm_fills_missing_copy_and_record`), 1 个是旧期望 (`test_support_marker_probe_reads_label_only` 仍期待 inspect 非零返回 False, 实现已改抛 TemplateError). 与我上轮读到的 traceback 逐条吻合.
- `ROUND3.md:12` 补记 `round3/agy.stdout` (Ran46/failures1/skipped0/exit1) 与 `round3/targeted.stdout` (Ran71/failures1/skipped0/exit1), 写明都是 `main exit4` 的中间真红, 已被 `agy-final`/`targeted-final` 取代, "不把真红当作夹具错误作废".
- `template.py:448-450` docstring 已与实现一致: 不能执行/超时/任何非零返回码均抛脱敏 `TemplateError`; 仅返回码 0 时按标记判断.
- `runtime.py:268-269` 写入范围声明 + `VALIDATION.md` 已知限制节都写明了未映射 `OSError` (EFBIG/EACCES 等) 原样抛出, 调用方泛化, `runtime.main` 脱敏 exit 2, 不宣称所有异常都有固定原因.

### 5 三条已知限制如实写入 VALIDATION — **通过**

`VALIDATION.md` 新增 "已知限制与后续 (第四轮按宿主决定补记)" 四条:
- 未映射 OSError: 写出 errno 例子, `runtime.main` 脱敏 exit 2, 宿主按"原因/结果未知"处理, 只有已映射 errno 才有固定原因, RLIMIT_FSIZE 回归覆盖 EFBIG 但未逐一注入其余 errno.
- rename 真目录: 写明 "写入跟着被搬走的目录走, payload 可能不在 canonical 路径, 宿主仍可能记 updated", **触发前提是容器用户本身能在 HOME 内 rename**, 属同权限进程的完整性/记账限制而非软链重定向泄漏, 宿主接受, "不再扩防护"; 并注明 599/598 数据来自独立复核 `ROUND3-IMPACT-REVIEW.md` N3 与 `/tmp/round3-review-p4/leaf_move_race.py`, 不是作者本轮实跑. 我核对该两份原件存在 (N3 原文即 599/598 两轮各 600), 未冒充.
- `agy_running` fail-open: 写明漏检真实进程时可能当成未运行并允许更新, 非 0/1 仍拒绝, 不等于所有探测错误都放行, 本轮不修, 真进程形态未验证.
- R2 摘要: 不构成独立钉扎, 后续镜像批次联网时须记录实际产物固定值与校验对象再升级.
- 与用户裁决记录一致 (`ROUND3-IMPACT-REVIEW.md:154-161`: R2 选 (A), N1 归下一轮小修, N3 接受为已知限制, F5 本轮不做) — 本轮正是按此执行.

### 6 越界检查 — **通过**

- 增量只碰 7 个文件: 1 个既有测试文件 (加 1 条用例), `runtime.py` (新增共用的目录判定 + 探测改为逐段只读 + 写入内联检查改为调用该判定 + 两行 docstring), `template.py` (仅 docstring), 4 份文档. 未动 `install_payload`, `image-prep.py`, `agy_running`, `swt.py`, 未重排写入/换名/清理顺序, 未改 H1/H2 已通过的结构.
- 测试: 新用例只走真实 `runtime.main` + 临时目录真实文件层, 用既有 stdin/HOME/支持文件/`tool_ready` 环境接缝; 无新 mock, 无调用次数断言, 无持久层替身, 无预设返回值自证; 无新 skip; 测试 diff 只有新增行, 无删除断言.
- `/tmp` 既有证据未改 (见文首). 旧 round3 原件保留.

## 判断性

1. 文档检查 `docs-check.py` 是**子串存在性**检查 (8 项, 改前 8 FAIL / 改后 8 PASS), 只能防"文案缺失", 不能证明"文案与实现一致"; 作者已声明不作为功能证据, 我按内容逐条另核 (见第 3/4/5 项).
2. `agy_copy_state` 把中间组件为普通文件 (`ENOTDIR`) 也归为 `AGY_ERR_SYMLINK` (与写入侧同款), 原因文案略偏; 行为 fail-closed, 属既有小瑕疵, 本轮未扩大.
3. 探测对 "HOME 缺失" 回 `missing`, 而写入会在同一场景拒绝 (`DIR_OPEN`); 因真容器 HOME 必然存在, 实际不可达, 仅记录语义差异.
4. `_agy_directory_safe` 用 `in_home` 布尔表达"从 HOME 起", 与写入原来两段判断等价; 抽取属必要小改 (item1 要求共用判定), 不算重排.
5. `AGY_ERR_DIR_OPEN` 常量文案是 "目录不能安全打开", 现在也承载属主/权限不合规; 沿用既有常量未新增错误码, 前后一致.

## 已核实通过 (我的实跑)

- `tests.test_swt_agy`: Ran 49, failures 0, skipped 0, exit 0.
- 新增用例 `ContainerTokenTests.test_check_and_update_agree_on_intermediate_directory_permissions`: Ran 1, OK, exit 0 (另外我用独立矩阵脚本在真实文件层复跑通过, 见第 2 项).
- combined5: Ran 152, failures 3, skipped 1, exit 1 — 失败仍是同 2 个用例 3 条事件 (`LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template`, `ResumeTests.test_new_and_old_ready_resume_are_separate` 的 legacy=False/True), 跳过仍是 `NativeContainerValidationTests.test_native_install_check_and_codex_parser_in_disposable_offline_container`; 未修未绕.
- quick10: Ran 143, OK, exit 0. m04/m07/m09 组: Ran 38, failures 1, exit 1 (仍是 `test_unreachable_netns_reported` 环境性失败; 本轮未改该模块).
- 与作者自报 (agy 49, combined5 152/3/1, permission 1/1→1/0) 一致, 但以上数字均为我自己跑出的.
- 原件: `/tmp/round4-review-p3/runs/*.txt`, `permission-matrix.txt`, `permission_matrix.py`.

## 未验证范围

- 真容器/真 root/真 Podman (`podman exec --user root ... token check/update`) 未跑; 本轮结论建立在隔离真实文件层与真实 `runtime` 代码上.
- 镜像构建/官方二进制/真 sha512sum 对真 payload 未验证; 网络未批准.
- 真实 agy 进程形态 (`agy_running` fail-open 的实际影响) 未验证; 真实 Google 凭据/登录/续期/多容器并发/真实模型任务未验证.

## 汇总

- 阻断项: **0**.
- 六项: **6/6 通过** (探测与写入共用判定; 0775/0755/0700 真文件层矩阵; R2 与实现一致且无残留 SHA256 旧说法; 上轮四处文档准度; 三条已知限制入 VALIDATION 且触发前提/不扩防护写清; 无越界, 无新 mock/调用次数断言/持久层替身/新 skip/删断言, /tmp 证据未动).
- 我的实跑: agy 49/0/0/0, permission 新用例 1/0/0/0, combined5 152/3/1 exit1, quick10 143/0/0/0, m04 组 38/1/0 exit1 (均为既有基线).
- 结论: 第四轮增量为纯收尾 (共用目录判定 + 文档对齐), 无阻断项, 可与既有已通过结论一并进入镜像批次前的冻结; 镜像批次本身仍需网络批准后的真实构建与真容器复验.
- `HEAD` 仍 `37a6bf8ce851439372b18cff88987fc3394e9725`; 本轮只新增本文件, 未改源码/测试/其他文档.