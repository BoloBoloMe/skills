# 第四轮收尾交付

2026-12-03, HEAD 37a6bf8c, 未提交. 本轮仅改 runtime.py/template.py/一个既有测试文件, R2/第三轮记录/验证文档, 另新增本交付记录. 不重排已通过的写入流程, 不动 install_payload/image-prep/agy_running. 既有工作区改动保留, 不 commit/stash/reset/清场, 不改真实 skills, 不建容器/netns, 不构建拉镜像, 不联网下载, 不装依赖, 不读真实凭据. 宿主通知只用规定信箱.

## 每项红绿与原件

原件根: `/tmp/agy-evidence-rework/round4/`. 改前六文件保存在 `before/`, 相对第四轮开始时的差异为 `round4.diff`. stdout 含测试命令/UTC/exit, exit 另存同名文件. 文档检查只验证文案, 不作为功能证据, 不混入 unittest 计数.

| 项 | 改了什么 | 红态 | 绿态与原件 |
| --- | --- | --- | --- |
| 1 探测/更新一致 | 只读 token check 从根逐段 O_DIRECTORY/O_NOFOLLOW/dir_fd 打开, 不创建/改权限; HOME 起与写入共用同一目录类型/属主/权限判定. 写入原来的两条目录检查合成对该判定的调用, 其他写入/换名/清理结构不变. | 新回归构造中间 `.gemini` 0775, 真 token check 返回 legal/exit0, 真 update 返回 DIR_OPEN/exit2, 断言失败. `permission-red.stdout`: 1/1/0/1. | 相同回归 `permission-green.stdout`: 1/0/0/0. 同一方法还验证中间目录0755/0700合法, 叶目录0700, check不改副本/权限, 非法更新保留副本. |
| 2 R2 | 明确版本等于1.5.22 + 官方清单SHA512, 这是依赖官方清单的完整性校验, 不是独立摘要钉扎. 原SHA256未经本轮核实/对象不明/不作验收条件. VALIDATION登记镜像批次联网后记录实际产物固定摘要及校验对象, 再升级真钉扎. 不改安装实现. | 文档改前检查 `R2完整性而非独立钉扎`/`镜像批次真钉扎后续` 均FAIL. | 同检查PASS, `docs-green.stdout`. |
| 3.1 initial-tests记账 | ROUND3更正: 2个缺HOME夹具错误, 1个旧期望错误, 各写测试方法名/真实原因, 不把三者全归为夹具缺HOME. | 改前文档检查 `initial-tests三错误归因` FAIL. 原始三错误仍在 round3/initial-tests.stdout, 未改旧证据. | 同检查PASS, `docs-green.stdout`. |
| 3.2 中间运行留账 | ROUND3补 round3/agy.stdout (46/1/0/1) 与 targeted.stdout (71/1/0/1), 均main exit4中间真红, final已取代, 不代表最终结论. | 改前 `中间运行留账` FAIL. | 同检查PASS, `docs-green.stdout`. |
| 3.3 镜像探测docstring | 只改文档: 不能执行/超时/任何非零返回码均抛脱敏TemplateError, rc0才按label判断. | 改前 `image探测文档覆盖非零` FAIL. | 同检查PASS; 原BirthGateTests/UpdateCommandTests行为回归在最终agy组中通过, 未改实现. |
| 3.4 未映射异常 | runtime范围声明/VALIDATION写明EFBIG/EACCES等未映射OSError仍抛出, 调用方泛化处理/runtime.main脱敏exit2, 不许声称所有异常都有固定原因. | 改前 `未映射OSError范围` FAIL. | 同检查PASS; 既有真实RLIMIT_FSIZE回归仍在agy最终组通过. 未假装逐个注入所有errno. |
| 4.1 真目录搬走 | 仅补VALIDATION: rename真目录后写入随已钉目录走, 原固定路径可能没有副本; 须容器用户本身能在HOME内rename. 宿主接受, 不再扩防护. | 改前 `真目录rename已知限制` FAIL. | 同检查PASS. 没有重跑/扩修竞态, 599/598来自独立复核两轮overwrite各600, 见ROUND3-IMPACT-REVIEW N3和其原件, 不冒充作者本轮实跑. |
| 4.2 运行探测 | 仅补VALIDATION: agy_running的名称/路径匹配可漏掉真实进程, fail-open即漏检后仍可能允许更新; 非0/1仍拒绝, 不是所有错误都放行. 本轮不修. | 改前 `运行探测已知限制` FAIL. | 同检查PASS, 代码未改, 真agy进程形态仍未验证. |

表中测试计数顺序均为 Ran/failures/skipped/exit. 文档红绿命令统一如下, 改前8项失败/exit1, 改后8项通过/exit0, 非unittest所以Ran不适用:

```sh
uv run --no-project --offline python /tmp/agy-evidence-rework/round4/docs-check.py /tmp/agy-evidence-rework/round4/before
uv run --no-project --offline python /tmp/agy-evidence-rework/round4/docs-check.py /home/bolo/Workspace/feat/agy-default-sandbox
```

## 最终原始计数

| 原件stem | Ran | failures | skipped | exit |
| --- | --- | --- | --- | --- |
| permission-red | 1 | 1 | 0 | 1 |
| permission-green | 1 | 0 | 0 | 0 |
| agy-final | 49 | 0 | 0 | 0 |
| combined5-final | 152 | 3 | 1 | 1 |

errors均为0. combined5的3条失败事件仍是原有基线:
- LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template (1).
- ResumeTests.test_new_and_old_ready_resume_are_separate, legacy=False/True (2).

唯一跳过仍是NativeContainerValidationTests.test_native_install_check_and_codex_parser_in_disposable_offline_container, 原因是未指定已批准本地镜像. 不删断言/不绕过. m04 netns本轮未跑, 未修改其失败.

仓库根精确复跑:

```sh
uv run --no-project --offline python -m unittest -v tests.test_swt_agy.ContainerTokenTests.test_check_and_update_agree_on_intermediate_directory_permissions
uv run --no-project --offline python -m unittest -v tests.test_swt_agy
uv run --no-project --offline python -m unittest -v tests.test_swt_agy tests.test_agent_templates tests.test_agent_templates_fixture tests.test_agent_templates_codex_validation tests.test_agent_templates_safety
```

## 影响范围与未验证

- 新测试只走真实runtime.main与临时目录文件层, 使用既有stdin/HOME/支持文件/执行资格环境接缝, 未替换目录检查/写入/持久层, 不断言内部调用次数. 0775红态亲眼运行后才改产品.
- 新增共用目录判定保持原写入规则不变, 只让探测采用该规则. 目录缺失仍报missing, 没有创建/提权/修权限行为. 非法目录现在可能使birth记录收敛拒绝, 而不再误记exists, 属本轮明确要求.
- H1/H2独立复核已通过的部分不重做. 本轮作者只自查增量与最终套件, 不冒充新的独立复核/用户验收; 可由宿主安排仅看本轮增量.
- 未验证真容器/root/真实agys进程形态/镜像构建/真实凭据. 目录搬走与运行中漏检按宿主决定只记限制, 不再扩修.
- summary.json记录原始计数, SHA256SUMS覆盖改前/改后文件, 可在round4目录执行sha256sum -c. 旧round3与两路审核原件均只读.
