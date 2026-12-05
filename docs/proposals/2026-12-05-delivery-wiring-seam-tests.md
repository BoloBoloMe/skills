# 提案: birth/resume/status 交付接线的公开接缝补测 (2026-12-05)

- 性质: 补测提案, 不改产品代码. 触发自 delete-test 测试清理轮.
- 被删用例 (全部为源码文本守卫, 读 swt.py/index.ts 源码断言内部语句位置或调用
  点正则, 行为不变的重构即碎, 属实现耦合):
  - `tests/test_swt_web_access.py`: `test_status_hooked_in_status_command`,
    `test_status_web_lines_fed_from_repo_scoped_inventory`, `test_birth_seam_guard`,
    `test_name_writeback_single_source_before_conflict_check`
  - `tests/test_swt_m08_delivery.py`: `test_status_hooked_after_web_lines`,
    `test_all_delivery_call_sites_pass_headed_script`
  - `tests/test_swt_m08_headed.py`: `TestBirthWiringOrder`
  - `tests/test_swt_novnc_access.py`: `test_all_birth_resume_delivery_calls_pass_lan_mapping`
  - `tests/test_swt_birth_env.py`: `TestBirthSeams.test_birth_injects_identity_and_lan_env`
  - `tests/test_mailbox_birth.py` 两用例中的源码守卫尾部 (行为断言已保留)

## 被删用例覆盖的业务行为 (命中准入门槛)

接线层契约: 主流程确实把各交付件接进 birth/resume/status 的输出, 用户拿到的
交付包里必须有 — web 双 URL (本机+局域网, 局域网只用已确认地址), noVNC 局域网
映射端口 (vnc_lan_port), 窗口直飞行 (headed_script), 宿主信息 env 烘入
(bake_host_info_env) 与容器 ssh 面通道重写 (_rewrite_ssh_environment), 容器名
单源 (args.name 写回先于冲突检查). 出错后果: 交付包缺行/带猜测地址, 用户连不上
容器或连错地址; 六个调用点漏传一个参数即静默降级.

## 既有覆盖与缺口

- 各交付件的**内容生成**已有函数级行为契约 (print_status_web_lines /
  print_delivery_lines / bake_host_info_env / write_ssh_environment 等直接断言输出).
- 接线是否真进主流程: 仅 m12 真容器 e2e 的 birth 链隐式覆盖部分 (交付行在输出里),
  status 侧 web/headed 行与 resume 侧 lan 映射无接缝级断言.

## 建议补测层级与公开接缝入口

层级: `*IntegrationTest` (真 CLI 子进程 + fake podman 边界, 不建真容器), 可放
`tests/test_swt_web_access.py` 同目录新文件或并入既有套件:

- status: 经 `swt.py status` 子进程 + 临时 records (含 web-port/vnc-lan-port 记录
  与已确认 lan-address 文件), 断言 stdout 交付区含双 URL 行 (局域网段取已确认值),
  停止容器无 URL 行, headed 行按容器出现.
- birth/resume: m12 式夹具跑到 DECIDE/交付输出点, 断言 delivery 行含
  headed_script 与 vnc_lan_port 映射 (映射 fake 已有先例: test_swt_novnc_access).
- 容器名单源: 现有 `TestBirthSingleActiveContainer` 等函数级用例继续覆盖冲突
  判定本身, 接线位置不再单独守卫 (重构自由度换回).
- mailbox 扩展 shutdown 接线: 已由真实 node 场景测试
  (tests/pi/mailbox/listen-smoke.mjs S2 "shutdown: 本会话标记保留") 覆盖, 无缺口.

## 回流

下一轮开发按上述接缝补 2-3 条接线用例; 在此之前, 接线回归依赖 m12 e2e 与
人工观察交付包.
