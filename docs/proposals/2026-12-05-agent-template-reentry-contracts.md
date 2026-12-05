# 提案: agent-template 重入的两条行为契约补测 (2026-12-05)

- 性质: 补测提案, 不改产品代码. 触发自 delete-test 测试清理轮.
- 被删用例: `tests/test_agent_templates_safety.py` 的
  `LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template`,
  `LifecycleTests.test_unverified_container_never_persists_image_pin` 与
  `ResumeTests.test_new_and_old_ready_resume_are_separate` (legacy 两个子用例).
- 删因: 失效脆弱 — 三条用例的期望/夹具与当前产品流程相反或过时 (基线红):
  第一条把 `configure_repo` 当"资源变更前必须失败"的桩, 但 born 重入确实会
  调它收敛配置; 第二条的 fake 边界未覆盖 birth 新增的 `assert_mothers_available`
  母体门, 期望的 `PreconditionError` 在该门先抛了 `SwtEnvError`; 第三条期望
  ready resume 返回 0, 当前 resume 先出 DECIDE 返回 1. 且三者都断言内部桩的
  调用次数/参数, 属实现耦合, 重构即碎.

## 被删用例覆盖的业务行为 (命中准入门槛)

1. **固定快照重入不再读最新模板**: 已 verified 的 born 重入必须只认创建记录里
   冻结的 snapshot (不重读模板根, 不重读主机 Key), 重复 birth 不改已安装配置.
   出错后果: 模板根被人改过之后重入会把新模板内容烘进已建容器, 快照不可变承诺
   (审计/复现基础) 被破坏, 状态不可逆.
2. **ready resume 与 legacy resume 分离**: 契约 2 记录的 ready resume 不重装
   (operate install=False), legacy 记录不碰 agent-template 路径; 两条路径各自
   收敛且互不串扰. 出错后果: resume 误装/误读主机凭据, 与安全红线冲突.
3. **未核实同名容器/解析不出 digest 时停在创建记录外**: 同名容器 guard 不通过
   且 digest 本地解析不出时, birth 停止且不把 pin 写进记录 (防把未知镜像钉进
   可变记录). 拆解层已另有用例覆盖 (`ImagePinTests` 的
   `test_same_named_foreign_container_is_rejected_as_candidate` 与
   `test_old_record_with_unresolvable_digest_stops_instead_of_using_tag`),
   缺的是 birth 级接线的落盘断言.

## 建议补测层级与公开接缝入口

层级: `*UnitTest` (进程内, Podman/凭据边界替换), 放 `tests/test_agent_templates_safety.py`
同套件. 断言只经公开入口 `swt.birth(...)` / `swt.resume(...)` 的可观察结果:

- 用例 1: 构造 verified born 状态 + 临时模板根, 改写模板根里的
  `template.json` (版本字段变化) 后重跑 birth, 断言: 返回码与 DECIDE/PARTIAL
  形态符合当时产品裁决, records 里 snapshot-digest 不变, `template.operate`
  (podman 边界 fake) 未收到 install=True, 模板根新内容不出现在任何落盘文件.
- 用例 2: ready 契约 2 状态与 legacy 状态各跑一次 resume, 断言: 退出码符合
  当前 DECIDE 语义 (须先裁决 "resume 返回 1" 是否终态), `inject_auth_json`
  不被调用, legacy 路径完全不触碰 `agent_templates.*`.
- 用例 3: 构造 pending 状态 + 同名异 guard 容器 + 解析不出的 digest, 重跑 birth
  断言: 拒绝路径返回码与文案符合当前母体门语义, 记录里 `image.pin` 未写入.

## 回流

下一轮开发若裁决 "born 重入收敛配置" / "resume 先 DECIDE" / "母体门先于 pin 解析"
为正确产品行为, 按上述接缝重写为长期测试; 若裁决相反, 先修产品再按同接缝
补测. 修复/裁决前这三条行为无自动化防护.
