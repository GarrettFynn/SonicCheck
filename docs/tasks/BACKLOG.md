# SonicCheck 需求池 / 遗留总账（BACKLOG）

> 一句话：把各版发布说明的「已知问题与边界」、PRD 非目标/后置项、评审与测试未覆盖项汇到一张账上，方便阶段性总结和排期；**只做汇总，不新增需求**。
>
> 基线：v3.1.0（2026-12-24 发布，`APP_VERSION=3.1.0`、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`）；盘点日期 2026-12-27。来源：`docs/release/release_notes_*.md`、`docs/tasks/PRD_v3.2.0_AI接入CLI.md`、`docs/reviews/bench_cross_v3.0-5.md`、`docs/design/VERDICT_STATES.md`、`README.md`，以及当天的代码 / git 核对。
> **v3.2.0 已发布增量（2026-12-27）**：v3.2.0 已发布——GitHub Release id `499497430`（`published_at 2026-12-27T11:57:10Z`，Latest/Immutable，tag `v3.2.0` → `3aebf91`，资产 `SonicCheck_v3.2.0_win64.zip` 209,517,983 bytes / SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`，asset id `951995632`，直链 HTTP 200 / Content-Length 209517983）；AtomGit 国内镜像 Release 与同名附件已上架（attach id `499677`，直链 HTTP 200 / Content-Length 209517983 / `application/zip`）；v3.1.1 并入 v3.2.0 一次发布（不打 `v3.1.1` tag）；**BL-009 / BL-026 状态改 `已闭环 @v3.2.0（已发布）`**。
>
>
> **v3.2.0 P0 发版收尾增量（2026-12-27，Step 1 已落、未发版）**：用户「按推荐」拍板——**v3.1.1 并入 v3.2.0 一次发布**（不打 `v3.1.1` tag、不单独出包；`release_notes_v3.1.1.md` 标「已并入 v3.2.0」），发版 zip 同 v3.1.0 结构只加 `SonicCheckCLI/` 子目录（`使用说明.txt` 不打进包）；`APP_VERSION` / `_FALLBACK_APP_VERSION` 升 `3.2.0`；README 顶部版本块、下载区（`SonicCheck_v3.2.0_win64.zip`）、里程碑 M18 切到 v3.2.0 并新增「AI CLI（SonicCheckCLI）」整节（18 命令表 / 用法示例 / 退出码表）；`使用说明.txt` 标题升 v3.2.0 并补「命令行模式」（旧 `--scan` / `--sentinel` 保留 + AI CLI 用法与退出码表，对齐 PRD AC-P4-2）；新建 `docs/release/release_notes_v3.2.0.md`（草稿）；`tests/test_theme_review_fixes.py` 的 README 版本断言同步到 v3.2.0；BL-009 / BL-026 状态改 `已闭环 @v3.2.0（并入 v3.2.0，代码已落、未发版）`。下一批 = Step 2 门禁复跑、Step 3 重打包 + 冻结冒烟、Step 4-5 推送与发布（待用户再批准）。
>
> **v3.1.1 增量（2026-12-27，代码已落、未发版）**：BL-026 便携入口、BL-009 对比度已实现并过门禁（49/49 套件 + 动态巡检 60 入口），实施记录见 `docs/tasks/ROADMAP_v3.1.1-v3.2.0.md`；发版动作仍需另行批准。
>
> **v3.2.0 Phase 0 增量（2026-12-27，代码已落、未发版）**：协议骨架（`capabilities` / `version` / `doctor`）+ `cli_main.py` + `SonicCheckCLI.spec` + 两个新测试已落地，AC-P0-1~4 全过（协议 128/128、冻结 18/18、全量门禁 51/51）；as-built 见 `docs/design/AI_CLI.md`，实施记录见 `docs/tasks/TASK_AI_CLI_实施.md`。本轮新登记 **BL-027**（`test_theme_p2d.py` 退出阶段偶发崩溃）与 **BL-028**（CLI 冻结产物 364MB 超 PRD B-03 门槛）。本轮另拍板 Q8~Q11（CLI 不带 ffmpeg；退出码 `E_FFMPEG_MISSING`=13、`E_INTERRUPTED`=130、部分失败新增 `E_PARTIAL_FAILED`=6），见 `docs/tasks/ROADMAP_v3.1.1-v3.2.0.md` §4。
>
> **v3.2.0 BL-001 / DEP-01 增量（2026-12-27，代码已落、未发版）**：六态口径已抽到 `core/verdicts.py`（Qt-free 单一实现 + 机器可读键 `verdict_key / verdict_counts`），`widgets/result_model.py`、`widgets/result_style.py` 改为再导出；新套件 `tests/test_verdicts_core.py`（63 项），全量门禁 52/52、动态巡检 60 入口通过。as-built 见 `docs/design/VERDICT_STATES.md`（§2 / §3 / §6）。
>
> **v3.2.0 Phase 1 增量（2026-12-27，代码已落、未发版）**：只读 `scan` / `query` / `report` 三条命令落地（`cli/library.py`、`cli/rows.py`、`cli/commands/scan.py` / `query.py` / `report.py`，`cli/args.py` 与 `cli/app.py` 重写，`scan --format jsonl` 事件流、`report` json/md/html 共用同一份 doc）；Q8~Q11 全部落地（冻结 CLI 去掉 ffmpeg 后 **50.6MB** → **BL-028 关闭**；`E_PARTIAL_FAILED`=6、`E_FFMPEG_MISSING`=13、`E_INTERRUPTED`=130 已实测）。新套件 `tests/test_ai_cli_phase1.py`（174 项），协议套件 132 项、冻结套件 19 项，全量门禁 **53/53**。as-built 见 `docs/design/AI_CLI.md`，实施记录见 `docs/tasks/TASK_AI_CLI_实施.md`（Phase 1 节）。
>
> **v3.2.0 Phase 2 增量（2026-12-27，代码已落、未发版）**：只读 `duplicates` / `receipts` / `advise` 三条命令落地（`cli/dupdetect.py` 复用 `core.deduper.find_duplicate_groups`，`cli/commands/duplicates.py` / `receipts.py` / `advise.py`；`LibraryDB` 只读挂接不 close/checkpoint）+ 全局 `--redact-paths`（曲库根路径替换为 `<ROOT>`，`meta.out` 保留实际路径）+ 新错误码 `E_BATCH_NOT_FOUND`=10（退出码 10 含义扩写）；`capabilities.commands` 9 个、`planned` 9 个。新套件 `tests/test_ai_cli_phase2.py`（87 项），协议套件 135 项、冻结套件 25 项（重新打包 **51.1MB**，不带 ffmpeg），全量门禁 **54/54**、动态巡检 60 入口通过。任务书 `docs/tasks/TASK_AI_CLI_Phase2.md`（含实施记录与验收结果），as-built 见 `docs/design/AI_CLI.md`（Phase 0+1+2 合订）。本轮未新增 BL 条目；待定项：`verify` / `sentinel` / `export` 是否纳入后续批次、Phase 3 前需先定 DEP-02、BL-008 未动。
>
> **v3.2.0 Phase 2B 增量（2026-12-27，代码已落、未发版）**：只读余项 `verify` / `sentinel` / `export` 三条命令落地（`cli/commands/verify.py` 复用 `core.manifest.read_manifest` + `core.verifier.verify`；`sentinel.py` 默认 dry-run、`--write` 才写 `new_song` marks 与哨兵快照；`export.py` 四种格式到 `--out` 原子写；`cli/library.py` 加 `fetch_export_rows`、`cli/commands/report.py` 抽 `collect_report_rows`）；新错误码 `E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13，退出码 5 首次落地（`E_VERIFY_MISMATCH`）；`capabilities.commands` **12 个**、`planned` 只剩 Phase 3 六个写命令，`writes_state_db` = `scan` / `sentinel`。新套件 `tests/test_ai_cli_phase2b.py`（86 项），协议套件 136 项、冻结套件 29 项（重新打包 **51.1MB**，不带 ffmpeg），全量门禁 **55/55**、动态巡检 60 入口通过。任务书 `docs/tasks/TASK_AI_CLI_Phase2B.md`（含实施记录与验收结果），as-built 见 `docs/design/AI_CLI.md`（Phase 0+1+2+2B 合订）。本轮未新增 BL 条目；下一批 = Phase 3 受控写操作（开工前先定 DEP-02 写操作抽取方案与 BL-002/003/004 落法）；BL-008、BL-027、BL-022 未动；推送 / 发版均未获批准。
>
> **v3.2.0 Phase 3 前置增量（2026-12-27，纯文档 + 只读实测，代码未开工）**：DEP-02 / DEP-03 / DEP-04 合并设计书 `docs/design/WRITE_SERVICE.md` **v1.0 定稿**（现状代码事实带行号、12 条决策 D-01~D-12、四个新 `core` 模块边界与签名、命令面与参数表、apply 零写入顺序、指纹冲突分类、与 PRD / 计划书 7 处偏差、补充验收 AC-P3-8~20、拍板记录、风险与回退）+ 任务书 `docs/tasks/TASK_AI_CLI_Phase3.md`（Step 0~6、AC、门禁命令、依赖表）；Q-01~Q-06 按推荐拍板（`cancel-plan` 标 `cancelled` 并保留文件；其余 GUI 写入口同期不加锁、登记为已知边界；`undo` 执行需 `--confirm` 并提供 `--dry-run`；新增 `E_PLAN_INVALID`(13)；GUI 切到服务层作 Step 5 独立提交独立验收；计划 TTL 默认 1440 分钟）；Step 0 设置读取实测完成（便携 INI 与注册表两条布局都已验证；本机 `HKCU\Software\SonicCheck` 存在但为空、实际设置键不存在 → 走默认值而非读取失败）。**本轮零代码改动**：BL-002 / BL-003 / BL-004 状态由「待评审」转「待办」（设计已定稿、待实施），未新增 BL 条目；下一批 = Phase 3 Step 1（`core/settings_reader.py` + `core/wlock.py` + `core/plan_store.py` + 三套单测）；BL-008、BL-027、BL-022 未动；推送 / 发版均未获批准。
>
> **v3.2.0 Phase 3 Step 1 增量（2026-12-27，代码已落、未发版）**：新增三个 Qt-free 模块（零既有文件改动）——`core/settings_reader.py`（无 Qt 读用户设置，四来源 `portable-ini` / `registry` / `default` / `error`，只读不写设置）、`core/wlock.py`（`<root>/.soniccheck/write.lock` + `msvcrt.locking(LK_NBLCK)` 非阻塞，失败 → `LockBusy` / `E_LIB_LOCKED`(14)；**锁区 `LOCK_OFFSET=65536` 落在 EOF 之外**——探针实测 Windows 字节范围锁是强制锁，锁第 0 字节会让别的句柄读该文件直接 `PermissionError`；holder 诊断 JSON 写文件前部、放锁后清空、锁文件保留；`probe_write_lock` 非破坏性）、`core/plan_store.py`（`<root>/.soniccheck/ai/plans/<plan_id>.json`、临时文件 + `os.replace` 原子写、`cli.plan/1.0`、`plan_digest` 不含指纹、TTL 5..10080 默认 1440 懒过期、状态机 `created→applied/cancelled/conflict`、终态保留、plan_id 正则防穿越、损坏文件以 `state="invalid"` 如实列出、类型化异常带 `.code` / `.details`）。三套新单测 `tests/test_settings_reader.py` 46/46、`tests/test_wlock.py` 32/32（含跨进程）、`tests/test_plan_store.py` 81/81；全量门禁 **58/58**（基线 55 + 新增 3）、动态巡检 60 入口通过。设计书升 v1.1 并回写三处实施偏离（probe 不取锁 / 低层类型化异常 / 锁区移出 EOF）。**BL-003 / BL-004 的模块已落地**（待 Step 2 服务层与 Step 3 CLI 接线），BL-002 仍待实施；本轮未新增 BL 条目；下一批 = Phase 3 Step 2（`core/write_ops.py` 服务层）；BL-008、BL-027、BL-022 未动；推送 / 发版均未获批准。

> **v3.2.0 Phase 3 Step 2 增量（2026-12-27，代码已落、未发版）**：新增 `core/write_ops.py`（Qt-free、不 import `cli/`、**只做编排**、异常统一 `WriteOpError`）+ `tests/test_write_ops_core.py` **96/96**；零既有文件改动，代码 + 测试一个本地提交 `9bbb78f`。入口：`plan_rename` / `plan_organize`（草稿零写入，安全模式下 organize 直接拒绝）/ `create_plan`（空计划不落盘）/ `fingerprint_ops` / `verify_plan`（`src_missing` / `src_changed` / `dst_exists` / `parent_conflict`，安全模式按映射后目标判定，缺指纹 fail-closed）/ `apply_plan`（调用方保证已持锁）/ `run_apply`（零写入顺序全流程）/ `preview_undo` / `undo_batch` / `run_undo`（`dry_run` 只读不加锁）/ `readonly_db`（`undo --dry-run` 用，不建库不 checkpoint）/ `safe_output_root` / `safe_map`。记账口径：rename 记 `rename`（可逆）、安全模式记 `copy`（`reversible=False`、原文件零改动）、organize 记 `organize`；单条失败不中断。全量门禁 **59 套件**（基线 58 + 新增 1；唯一失败为已知 BL-027 `test_theme_p2d.py` 退出阶段偶发崩溃，单跑 22/22）、动态巡检 60 入口通过。设计书升 v1.2（新增 §10 实施记录 + §10.4 待拍板 **Q-07 / Q-08**）。**BL-002 服务层已落地**（待 Step 3 CLI 接线、Step 5 GUI 切换后闭环），**BL-003 / BL-004 已在服务层生效**（锁与设置都已接进 `run_apply` / `run_undo`）；本轮未新增 BL 条目；下一批 = Phase 3 Step 3（CLI 六命令接线）；BL-008、BL-027、BL-022 未动；推送 / 发版均未获批准。

> **v3.2.0 Phase 3 Step 3 增量（2026-12-27，代码已落、未发版）**：CLI 六命令接线落地（`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`），**服务层四个模块零改动**；`cli/args.py` 扩到 18 个 `IMPLEMENTED`、`PLANNED={}`、新增 `COMMAND_SUBCOMMANDS` / `PLANNED_SUBCOMMANDS` / `SUBCOMMAND_BRIEFS` / `subcommand_specs()` 与 `string_list` spec、位置参数支持 `type=int` / `metavar`；`cli/errors.py` 注册 `E_PLAN_INVALID`(13)；`cli/app.py` 注册 18 命令；新增 `cli/commands/{_write,plan,plans,show_plan,apply,undo,cancel_plan}.py`；`capabilities` 补写入面四字段（`writes_files` / `writes_state_db` / `writes_plan_file` + `writes`）、`subcommands`、六命令退出码、`write_operations.available=["rename","organize"]`、`conventions`（`write_ops` / `lock` / `safe_mode`）与 `safety`（`write_requires_confirm` / `lock_before_write`）；`doctor` 锁检查改用非破坏性 `probe_write_lock`；六个写命令自己登记脱敏根，失败路径 `--redact-paths` 同样生效。**Q-07 / Q-08 按推荐拍板**（安全模式 `undo` 拒绝执行、整批 `undo` 补齐跳过明细）。协议套件 **156/156**、Phase 2B 套件 **87/87**（已同步）、端到端冒烟 **47/47 + 12/12**（六命令全链路、零写入门禁、安全模式、锁占用、指纹冲突、失败路径脱敏）、全量门禁 **59 套件全绿**（本次已知 BL-027 未复现）、动态巡检 60 入口通过；设计书升 v1.3（§10.4 改拍板记录 + 新增 §11 实施记录与 7 项偏离）。**BL-002 / BL-003 / BL-004 的 CLI 侧已接线**（待 Step 4 验收套件固化、Step 5 GUI 切换后闭环）；本轮未新增 BL 条目；下一批 = Phase 3 Step 4（`tests/test_ai_cli_phase3.py` + 冻结包重打包）；BL-008、BL-027、BL-022 未动；推送 / 发版均未获批准。
>
> **v3.2.0 Phase 3 Step 4 增量（2026-12-27，代码已落、未发版）**：新增 `tests/test_ai_cli_phase3.py`（AC-P3-1~20 命令面侧逐条验收 + 错误码矩阵 + `--redact-paths` 成功/失败路径 + TTL / `--items-limit` / `--limit` 边界 + capabilities 写命令面 + doctor 锁 `absent` / `free` + 执行期单条失败 `E_PARTIAL_FAILED`(6) + 并发）**313/313**；`tests/test_ai_cli_frozen.py` 扩到 18 命令 + 写命令冻结冒烟 **41/41**；重新 PyInstaller 打包 **51.2MB / 113 文件**（不带 ffmpeg）；三处 AC 驱动的代码改动（`settings_source` / `settings_path` / `settings_error` 入 envelope、未扫描库「先运行 scan」warning、`apply` 冲突明细 `path_rel` / `dst_rel` 相对化，与 `show-plan` 同口径）；协议 156/156、Phase 2B 87/87、服务层 96/96 不变；全量门禁 **60 套件**（59 绿 + 已知 BL-027 `test_theme_p2d.py`，单跑 22/22）、动态巡检 60 入口通过；设计书升 v1.4（新增 §12 实施记录 + AC-P3-11 澄清注 + AC-P3-19 补字段）。**BL-002 / BL-003 / BL-004 的验收已固化**（AC-P3-1~20 命令面侧全绿），待 Step 5 GUI 切换后闭环；本轮未新增 BL 条目；下一批 = Phase 3 Step 5（GUI 四类写入口切服务层 + 加锁）；BL-008、BL-027、BL-022 未动；推送 / 发版均未获批准。
>
> **v3.2.0 Phase 3 Step 5 增量（2026-12-27，代码已落、未发版）**：GUI 五处写入口切服务层 + 曲库写锁落地。服务层 `core/write_ops.py` 追加 `ops_to_items()`（进 `__all__`）与 `apply_plan()` 四个**可选**参数 `journal_action` / `begin_note` / `end_summary` / `with_results`（默认值与 CLI 完全一致，CLI 六命令零变化）；`app_controllers.py` 新增模块级 `_GuiWriteLock` + 控制器 `_write_root()` / `_write_lock()`，`_run_rename_plan`（一键重命名 / 标签改名 / AI 命名建议）与 `_organize_move` 的「执行 + 记账」改调 `apply_plan`，`_apply_receipt_undo` 改调 `preview_undo` + `undo_batch`，`_organize_tag_write` 与 `on_undo_batch` 只加锁（服务层无对应入口 / 语义不同）；锁失败（`LockBusy` / `LockUnavailable` / 锁层异常 / 曲库根为空）一律日志 + 弹窗 + **零写入**，绝不静默降级，确认对话框在锁外、写阶段才取锁；无状态库降级路径与 `_begin` / `_record` / `_end` 三个记账 helper 保留。新套件 `tests/test_gui_write_ops.py` **42/42**、`tests/test_write_ops_core.py` J 节 **104/104**、`tests/test_slot_refs.py` 登记新类 `_GuiWriteLock`；全量门禁 **61 套件全绿**（BL-027 本轮未复现，22/22）、动态巡检 60 入口通过，`test_ai_cli_phase3.py` 313/313 与冻结冒烟 41/41 未变；设计书升 **v1.5**（新增 §13 实施记录、§3.3 锁矩阵更新、§11.5 收口）。**BL-002 / BL-003 / BL-004 全部闭环**（代码已落、未发版）；本轮未新增 BL 条目；下一批 = Phase 3 Step 6（文档收尾：`docs/design/AI_CLI.md` as-built、`docs/guide/ONBOARDING.md`、handoff 归档）；BL-008、BL-027、BL-022 未动；推送 / v3.1.1 发版 / v3.2.0 发版均未获批准。

> **v3.2.0 Phase 3 Step 6 增量（2026-12-27，纯文档、未发版；Phase 3 全部完成）**：文档收尾 + 一个本地提交（不推送、不发版），**零代码 / 零测试改动**，门禁数字沿用 Step 5 实测（61 套件全绿、动态巡检 60 入口）。`docs/design/AI_CLI.md` 升为含 Phase 3 的 as-built（18 命令命令面、六写命令 `data`、26 错误码、退出码 10/11/12/14 落地、doctor `lock` 改 `probe_write_lock`、新增「GUI 五处写入口」节与写操作数据流、关键决策 22~33、边界与失败模式追加 Phase 3 行、已知遗留与「PRD 偏差回写」表、验证方式 61 套件 + 六写命令示例）；`docs/guide/ONBOARDING.md` 补 Phase 3（18 命令 / 61 套件 / core 47 模块 / 冻结包 51.2MB / 代码地图 / 在办批次 / handoff 续十四）；`docs/tasks/PRD_v3.2.0_AI接入CLI.md` 升 **v1.3**（回写 7 处偏差：写命令一律带 `<dir>`；安全模式只对 `apply` rename 成立、organize 与 undo 执行被拒 12；`cancel-plan` 写 `cancelled` 保留计划文件；`--confirm` 为 flag + `E_CONFIRM_MISMATCH` 给 `--expect-digest`；`undo` 需 `--confirm` 并提供 `--dry-run` / `--entry`；计划范围参数 `--verdict` / `--rel-path` / `--search` + `--ttl-minutes` 默认 1440、无 `--select` / `--out`；`plan dedupe` / `tag-write` 为 `E_NOT_IMPLEMENTED` 后置 BL-005；EX-06 / EX-09 措辞、门禁 51 → 61、变更记录 v1.3）；`docs/tasks/TASK_AI_CLI接口.md` §5.4 重写 + 状态行回写 + 拍板追加 Q-01~Q08；`docs/tasks/TASK_AI_CLI_Phase3.md` 状态行与分步表标 Step 5 / Step 6 完成 + Step 6 实施记录、DEP-02 指 v1.5；`docs/tasks/ROADMAP_v3.1.1-v3.2.0.md` 升 **v0.15**（状态行 / §0.1 / §2.4 / Step 6 实施记录 / 变更记录）；`docs/handoff/INDEX.md` 续十三标注 + 追加续十四。文档自查 0 断链，`docs/skill/`、`ui-design-runs/` 未入库。本轮未新增 BL 条目，BL 状态无变化；**未做 / 未决**：推送、v3.1.1 / v3.2.0 发版、BL-008 / BL-027 / BL-022、Q-02 已知边界、`plan dedupe` / `tag-write`（BL-005 后置）、LLM / MCP 不做、`docs/skill/` / `ui-design-runs/` 入库未批；下一批待用户定（建议优先：推送或 v3.1.1 / v3.2.0 发版决策；Phase 4 冻结发布与可选 MCP / README 与使用说明补 AI CLI 用法）。

## 怎么用这本账

- 编号 `BL-xxx` 递增、不复用；条目闭环后在「状态」写 `已闭环 @vX.Y.Z`，过一段时间再清进文末归档区，**不删历史**。
- 优先级：**P0** = 阻塞当前主线（v3.2.0 开工 / 数据安全）；**P1** = 下一两个版本该做；**P2** = 候选池，等排期。
- 状态只用：`待评审`（等 PRD 拍板）/ `后置`（明确不进本期）/ `候选` / `待拍板` / `待办` / `已闭环`。
- 规模粗估：**S** = 小改（半天内量级）；**M** = 1–3 天或单模块；**L** = 跨模块，需单独立任务书。未评估写「未估」。
- **发版时**：把新 release notes 的「已知问题与边界」逐条对照本账——已存在则更新来源，新增则开新条目；不要让 release notes 变成唯一的遗留记录。
- **明确不做的边界**（文末 §F）不算待办，不要重新捞回来排期；要翻案必须改 DEC 或立 PRD。

## 总览

| 分区 | 条数 | 说明 |
|---|---:|---|
| A. v3.2.0 前置依赖（BL-001 / BL-002 / BL-003 / BL-004 均已闭环，代码已落、未发版） | 4 | 来自 `PRD_v3.2.0_AI接入CLI.md` §2.2 DEP-01~04；设计书 `docs/design/WRITE_SERVICE.md` v1.5 |
| B. v3.2.0 明确后置 | 3 | PRD §0 ② / B-05~B-07 |
| C. v3.1.0 Modern Dark 遗留 | 11 | 发布说明已知边界 + 代码核对 |
| D. 跨库 / 标注 / 其他模块 | 4 | v2.2~v3.0 发布说明仍开放项 |
| E. 文档 / 工程流程 / 打包 | 6 | 2026-12-27 盘点（含 Phase 0 新增 BL-027 / BL-028） |
| F. 已接受边界 / 明确不做 | — | 不排期，见文末 |

## A. v3.2.0 前置依赖（待评审，非已立项）

> 来源均为 `docs/tasks/PRD_v3.2.0_AI接入CLI.md`（评审稿 v1.0）；是否立项、是否按 PRD 默认建议执行，以评审拍板为准。

| 编号 | 事项 | 优先级 | 规模 | 状态 | 关联 | 来源 / 备注 |
|---|---|---|---|---|---|---|
| BL-001 | 六态口径抽到 `core/` 的 Qt-free 单一实现，GUI `verdict_for / kind_of` 改薄封装 | P0（若 v3.2.0 立项） | M | 已闭环 @v3.2.0（代码已落，未发版） | v3.2.0 Phase 1（DEP-01） | **结论（2026-12-27）**：新增 `core/verdicts.py`（Qt-free，只 import `enum` + `models.result_item` 状态常量）承载 `StatusKind / kind_of / verdict_for / verdict_summary / verdict_note / tone_for_item / score_value` + 机器键 `verdict_key / verdict_counts / VERDICT_KEYS / TRANSITIONAL_KEYS`；`widgets/result_model.py`、`widgets/result_style.py` 改为再导出（GUI 导入路径、文案、二态契约不变）。新套件 `tests/test_verdicts_core.py`（63 项）断言 Qt-free、再导出 `is` 同源与 11 分支矩阵；全量门禁 52/52、动态巡检 60 入口通过。as-built 见 `docs/design/VERDICT_STATES.md` §2 / §3 / §6 |
| BL-002 | Qt-free 写操作服务层（写操作编排 / 安全模式分支 / 预览确认从 `app_controllers.py` 抽出） | P0（同左） | L | 已闭环（服务层 + CLI 六命令 + 验收 + GUI 五入口切换均已落地，未发版） | v3.2.0 Phase 3（DEP-02） | 底层 `core/renamer / tag_writer / organizer / journal / receipts` 已有，编排主要在 `app_controllers.py`（FileOpsController）；GUI 与 CLI 共用同一服务。**设计已定稿（2026-12-27）**：`docs/design/WRITE_SERVICE.md`（现 v1.5）—— 服务层 `core/write_ops.py` 只做编排、文件动作仍调既有 core 原语；GUI 四类写入口改调服务层作为 Phase 3 Step 5 独立提交独立验收。**Step 2 已落地（2026-12-27，未发版）**：`core/write_ops.py`（`plan_rename` / `plan_organize` / `create_plan` / `fingerprint_ops` / `verify_plan` / `apply_plan` / `run_apply` / `preview_undo` / `undo_batch` / `run_undo` / `readonly_db` / `safe_output_root` / `safe_map`，统一 `WriteOpError`）+ `tests/test_write_ops_core.py` 96 项；本地提交 `9bbb78f`。**Step 3 CLI 六命令已接线（2026-12-27，未发版）**：`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan` 只做参数解析与 envelope，服务层零改动；协议 156/156、Phase 2B 87/87、端到端冒烟 47/47 + 12/12、全量门禁 59 套件全绿。**Q-07 / Q-08 已按推荐拍板**（安全模式 `undo` 拒绝执行 / 整批 `undo` 补齐跳过明细）。**Step 4 验收已固化（2026-12-27）**：`tests/test_ai_cli_phase3.py` **313/313**（AC-P3-1~20 命令面侧逐条全绿）、写命令冻结冒烟 **41/41**、冻结包 51.2MB / 113 文件、全量门禁 60 套件；验收暴露的三处代码改动已落地（`settings_source` / `settings_path` / `settings_error` 入 envelope、未扫描库 warning、`apply` 冲突明细相对化）。**Step 5 已闭环（2026-12-27，未发版）**：GUI 改名（一键重命名 / 标签改名 / AI 命名建议）与归整的「执行 + 记账」改调 `write_ops.apply_plan`，回执撤销改调 `preview_undo` + `undo_batch`，写标签与「撤销上一批」只加锁；计划构建、确认对话框、逐条日志与表格同步留在 GUI 侧，行为不变；新增 `tests/test_gui_write_ops.py` **42/42**、`tests/test_write_ops_core.py` J 节 **104/104**，全量门禁 **61 套件全绿**；设计书 v1.5 §13 记录三条有意行为差异（`begin_batch` 失败整体拒绝 / 整批回执撤销跳过明细变多 / GUI 不加指纹校验门） |
| BL-003 | 曲库写锁 / 单实例锁（新增；退出码 14「曲库被占用」的前提） | P0（同左） | M | 已闭环（CLI 侧已验收固化 + GUI 五处写入口已加锁，未发版） | v3.2.0 Phase 3（DEP-03） | 代码核对：`core/library_db.py` 只有 `sqlite3.connect(timeout=30)` + WAL，无库级锁 / 单实例锁。**设计已定稿（2026-12-27）**：`core/wlock.py` 用 `msvcrt.locking(LK_NBLCK)` 锁 `<root>/.soniccheck/write.lock`，非阻塞失败 → `E_LIB_LOCKED`(14)，进程退出自动释放、无陈旧锁；首批只锁 CLI `apply` / `undo` + GUI 五个写入口，其余 GUI 写入口登记为已知边界（Q-02）。**Step 1 已落地（2026-12-27，未发版）**：模块 + `tests/test_wlock.py` 32 项（含跨进程）；锁区 `LOCK_OFFSET=65536` 落在 EOF 之外、`probe_write_lock` 非破坏性。**Step 2 服务层已接**（`run_apply` / `run_undo` 持锁执行、失败 → `E_LIB_LOCKED` 可重试、`--dry-run` 不加锁）。**Step 3 CLI 已接线**：持锁并发 apply 实测 14 / `E_LIB_LOCKED` / `retryable=true` / 零写入；`doctor` 锁检查改用非破坏性 `probe_write_lock`（`absent` / `free` / `held` / `unavailable`，占用时给 `writes_blocked`）。**Step 4 已验收固化（2026-12-27）**：父进程持锁 → 14 + 零写入 + `doctor` 报 `held`；两进程竞争同一计划恰好一个 exit 0、文件各改名一次、只记一批；冲突失败后锁必定已释放（`probe_write_lock` 断言）；`doctor` 锁 `absent` / `free` 两态已覆盖。**Step 5 已闭环（2026-12-27，未发版）**：GUI 五处写入口经模块级 `_GuiWriteLock` 与 CLI 共用同一把 `core.wlock`（`command="GUI <动作>"`）；锁占用 / 不可用 / 锁层异常 / 曲库根为空一律日志 + 弹窗 + **零写入**、绝不静默降级，确认对话框在锁外、写阶段才取锁，五处入口互不嵌套；`tests/test_gui_write_ops.py` F 节（五入口锁互斥零写入）已覆盖，`test_wlock.py` 32/32 不变；其余 GUI 写入口（去重 / 隔离 / 还原 / 歌单 / 格式解锁）仍按 Q-02 登记为已知边界 |
| BL-004 | 无 Qt 读取安全模式 / 便携设置（`settings/safe`；QSettings 在便携 `settings.ini`、非便携注册表） | P0（同左） | M | 已闭环（CLI 侧已验收固化 + GUI 切换时设置口径已复核，未发版） | v3.2.0 Phase 3（DEP-04） | 需给无 Qt 读取方式（INI / winreg）或加 `--safe-mode` 显式覆盖并在输出中声明。**设计已定稿 + 布局已实测（2026-12-27）**：`core/settings_reader.py`（便携读 INI、非便携读注册表，`source = portable-ini | registry | default | error`）；`--safe-mode auto|on|off` 可显式覆盖并在输出声明；读不到 ≠ 未设置 → 写命令拒绝执行（`E_STATE_CONFLICT` + `reason=settings_unreadable`）。**Step 1 已落地（2026-12-27，未发版）**：模块 + `tests/test_settings_reader.py` 46 项；只读不写设置。**Step 2 服务层已接**（`plan_*` / `run_apply` / `run_undo` 都先读设置、读不到即拒绝、`--safe-mode on|off` 可显式覆盖并声明来源、计划构建前注入质量标记）。**Step 3 CLI 已接线**：`--safe-mode auto|on|off` 落在 `apply` / `undo` 参数面；安全模式 rename 实测复制到 `<曲库父>/<曲库名>_安全输出`、源零改动、`reversible=false`、`journal_action="copy"`；安全模式 organize 与 undo 执行拒绝（12，`safe_mode_blocks_undo`）、`--dry-run` 不受限。**Step 4 已验收固化（2026-12-27）**：AC-P3-7/16/17/18/19 命令面侧全绿（安全模式 organize 拒绝、rename 复制到安全输出且源零改动、`undo` 执行被拒而预览与 `--safe-mode off` 放行、显式覆盖来源记 `override`、设置读失败 → 12 + `settings_unreadable` + 零写入、自定义标记后缀 / 前缀生效）；`plan` envelope 补 `settings_source` / `settings_path` / `settings_error` 如实声明。**注意**：本机注册表现状已变（`HKCU\Software\SonicCheck\SonicCheck` 已有设置，读取走 `source="registry"`），验收套件一律用 `SONICCHECK_CONFIG_DIR` + 便携 INI 隔离。**Step 5 已复核（2026-12-27，未发版）**：GUI 侧安全模式仍由 GUI 自身设置决定，显式传 `safe_mode` / `safe_root` 给 `apply_plan`（GUI 有 Qt 设置可读，不经 `settings_reader`）；安全模式仍强制记账 `copy` + `reversible=false`、原文件零改动、复制到 `<曲库名>_安全输出`，与 CLI 口径一致；`tests/test_gui_write_ops.py` A 节安全模式用例已覆盖 |

## B. v3.2.0 明确后置

| 编号 | 事项 | 优先级 | 规模 | 状态 | 关联 | 来源 / 备注 |
|---|---|---|---|---|---|---|
| BL-005 | CLI 写命令扩展：`dedupe` / `tag-write` | P2 | M | 后置 | v3.2.0 后 | PRD §0 ②、B-06、§8 #6：首期只开 rename / organize + undo，复用既有 journal / receipts |
| BL-006 | CLI 建议层接 LLM（默认关闭） | P2 | M | 后置 | v3.2.0 后 | PRD B-05：首期只做规则建议（带 `rule_id / evidence / source`） |
| BL-007 | MCP 适配层 | P2 | M | 后置 | v3.2.0 后 | PRD B-07、§8 #7：CLI 稳定后再评估 |

## C. v3.1.0 Modern Dark / 单壳遗留

| 编号 | 事项 | 优先级 | 规模 | 状态 | 关联 | 来源 / 备注 |
|---|---|---|---|---|---|---|
| BL-008 | 二态 → 六态契约迁移：结果模型 `DisplayRole` / 排序筛选 / 旧控制器筛选 / 导出范围（仅真无损 / 仅假无损）/ CSV / HTML 报告 / 查询过滤 / AI 指标行 | P1 | L | 候选 | `VERDICT_STATES.md` §边界 | v3.1.0 已知边界：目前只有绘制、Inspector、汇总卡、日志、查询明细用六态 `verdict_for`；模型字段迁移「留待后续版本评估」。**建议与 BL-001 合并设计**，避免同一套口径抽两遍。**BL-001 已落地（2026-12-27）**：六态单一实现在 `core/verdicts.py`，本条的模型字段 / 排序筛选 / 导出范围迁移仍未做，按 Q5「实施分开」留 v3.2.x 评估 |
| BL-009 | 主题对比度体系统一：`TEXT_MUTED` 对卡片底约 3.76:1；主按钮 13px 白字对 accent 渐变约 3.17–3.69:1（< 4.5:1） | P1 | S | 已闭环 @v3.2.0（已发布） | `UI_SHELL.md` §边界 | v3.1.0 已知边界：「留待后续主题对比度体系统一打磨」。**结论**：`TEXT_MUTED` → `#8A8FA1`（卡片 5.77:1 / 选中行 4.73:1）；新增主按钮专用渐变 `BTN_PRIMARY_*`（`#6F52E0→#3570E0`，hover `#7858E4→#3871E2`，pressed `#5F4BCE→#2A62D0`，白字 4.54–6.21:1），`#StartButton` / `#btn_adopt` 改用，全局 accent 不动；防回退门禁 `tests/test_theme_p0.py` §2b |
| BL-010 | Inspector 对比表「文件路径」行：同名不同目录时回退显示父目录短路径 | P2 | S | 候选 | `UI_SHELL.md` §边界 | v3.1.0 已知边界：当前路径行只显文件名、全路径在 tooltip |
| BL-011 | 原生 125% / 150% DPI 缩放真机复验（当前只有 offscreen `QT_SCALE_FACTOR` 自动复验） | P1 | S | 候选 | v3.1.0 验收缺口 | v3.1.0 已知边界 |
| BL-012 | 万级以上真实音频 + 慢盘长压测 | P2 | M | 候选 | v3.1.0 验收缺口 | v3.1.0 已知边界；现有 2 万行基准是合成数据 + 本机（`dev/bench_table.py`） |
| BL-013 | 屏幕阅读器 / 无障碍验收 | P2 | M | 候选 | v3.1.0 验收缺口 | v3.1.0 已知边界 |
| BL-014 | 超长路径场景 | P2 | S | 候选 | v3.1.0 验收缺口 | v3.1.0 已知边界 |
| BL-015 | 非管理员权限场景 | P2 | S | 候选 | v3.1.0 验收缺口 | v3.1.0 已知边界 |
| BL-016 | 旧 UI 兼容入口清理：隐藏的 `btn_cockpit`、结果表旧按钮（`btn_export` / `btn_rename` / `btn_compare` / `btn_dedupe` / `btn_restore` / `btn_tag_rename` / `btn_playlist` / `btn_undo_batch` / `btn_change_report` / `btn_receipts`）、旧对话框（DetailDialog / CompareDialog / MarksDialog / ReceiptCenterDialog / SuggestionReviewDialog 等）、不加载的 `resources/style.qss` | P2 | M | 候选（需单独立任务书） | `UI_SHELL.md` §非目标 | v3.1.0：「旧兼容入口仍保留隐藏对象，未删除」。删之前先查测试与 `app_controllers.py` 兼容入口引用 |
| BL-017 | `widgets/result_style.py::verdict_note()` 死代码清理（全仓无调用、无测试） | P2 | S | 候选 | `VERDICT_STATES.md` §边界 | 2026-12-27 代码核对；Inspector 实际用 `verdict_summary` |
| BL-026 | 便携模式开关在 v3.1.0 单壳里没有可见入口：P2d 隐藏顶栏 `btn_cockpit` 后，唯一开关仍在 `CockpitDialog.chk_portable`；`WorkbenchWindow` / `HealthPanel` / `SettingsDialog` 均无此开关（设置页的「便携凭据保险箱」要求已是便携模式才能用） | P1 | S | 已闭环 @v3.2.0（已发布） | 2026-12-27 代码核对；v3.1.0 P2d 入口收口 | **结论**：Q1 判定为漏了入口（非有意暂收），入口放在工作台健康卡（Q2）。`HealthPanel(show_portable=True)` 新增复选框 + `#PortableStatus` 说明，信号 `portable_toggled` → `WorkbenchWindow` → `_workbench_portable_toggled`：要求已选当前曲库、启用 / 关闭都二次确认（默认「否」），仍调 `MainWindow.apply_portable_mode`，取消 / 失败 / 未选曲库由 `_workbench_refresh()` 复位。**放弃**原设想的「绑定在别的曲库时置灰开关」（会挡住「绑定曲库不是当前曲库时关闭便携」这条合法路径），改为提示里追加改绑说明。默认 `show_portable=False`，驾驶舱仍用自带页脚开关。回归 `tests/test_portable_entry_v311.py`（21 项） |

## D. 跨库 / 标注 / 其他模块

| 编号 | 事项 | 优先级 | 规模 | 状态 | 关联 | 来源 / 备注 |
|---|---|---|---|---|---|---|
| BL-018 | 跨库查重 3×10k 性能：本机约 21.9s，高于设计参考目标 10s；优先优化 stale 校验批量方式减少 `stat` 次数 | P2 | M | 候选 | `docs/reviews/bench_cross_v3.0-5.md` | v3.0.0 已知边界：基准已如实记录，不设 CI 硬阈值 |
| BL-019 | 跨库查重「按需核实所选候选」（实现 / 接入 `verify_pair_hashes` 预留接口） | P2 | M | 候选 | v2.5.x / v3.0 跨库查重 | v2.5.0 已知边界：不提供「按需核实所选候选」按钮；v3.0.0 仍为预留接口（D-09 后续小批） |
| BL-020 | 标签写回支持更多格式：当前 `WRITABLE_EXTS = {'.flac', '.mp3', '.m4a', '.ogg', '.opus'}`；WAV / APE / WMA / 裸 AAC 仍只读 | P2 | M | 候选 | `core/tag_writer.py` | v2.2.0 已知问题；2026-12-27 代码核对仍一致 |
| BL-021 | 新歌哨兵：文件被删除后不主动清出哨兵快照（且哨兵是应用内检查 + 5 分钟轮询，非常驻服务） | P2 | S | 待拍板 | `core/sentinel.py` | v2.2.0 已知问题；现状是否要补「清理已删除文件快照」需先定 |

## E. 文档 / 工程流程 / 打包

| 编号 | 事项 | 优先级 | 规模 | 状态 | 关联 | 来源 / 备注 |
|---|---|---|---|---|---|---|
| BL-022 | internal 分支记忆回写 v3.1.0 闭环：`docs/INDEX.md`、`docs/project-memory/` 最后提交停在 2026-12-22（v3.0.0 批次 10），未记录 v3.1.0 发布闭环 | P2 | M | 待办 | git 核对 2026-12-27 | 需单独切 `internal` 分支处理并提交（main 工作区没有这些文件）；不要改 `project-memory/` 契约节名（`DOCS_CONVENTION.md` §五） |
| BL-023 | `docs/reference/` 目录在 `DOCS_CONVENTION.md` 有定义，但 main 与 internal 分支都不存在（「判定口径与评分」专题没有落点） | P2 | S | 待拍板 | `docs/guide/DOCS_CONVENTION.md` §一 | 二选一：新建 `reference/` 并补专题（或把 `VERDICT_STATES.md` 的部分内容迁过去），或从约定里删掉该目录 |
| BL-024 | `docs/reviews/` 缺 v3.1.0 阶段性开发总结（只有 v3.0.0 的 md/html 与三份 ModernDark 审查记录），也缺 reviews 索引 | P2 | M | 候选 | `docs/reviews/` | 2026-12-27 目录盘点 |
| BL-025 | 未入库文档 / 物料待决定是否提交：`docs/tasks/TASK_ModernDark界面改版.md`、`TASK_AI_CLI接口.md`、`PRD_v3.2.0_AI接入CLI.md`、`docs/design/UI_SHELL.md`、`VERDICT_STATES.md`、`docs/tasks/BACKLOG.md`、`docs/reviews/*v3.1*`、`docs/release/livepage-v3.1.0/`、`docs/design/prototypes/` | P2 | S | 待办（已拍板：入库，随 v3.1.1 提交） | `git status` 2026-12-27 | Q6 拍板：项目文档入库；`docs/skill/` 是用户自放，不入库；`dev/_*.txt` 临时日志不入库，加 `.gitignore` |
| BL-027 | `tests/test_theme_p2d.py` 在解释器退出阶段偶发 access violation（0xC0000005）：断言 22/22 全绿后崩溃，`tests/run_all.py` 按退出码判失败，导致门禁偶发不绿 | P1 | S | 已修复（本地提交，待随 v3.2.1 发版） | `tests/test_theme_p2d.py:191–199`（`win.close()` → `QSettings().clear()` → `sys.exit(main())`） | 2026-12-27 复现：单跑 8 次 1 次、3 次 1 次，全量门禁 2 次里 1 次；faulthandler 定位到模块末尾 line 199。**与 v3.2.0 Phase 0 无关**（该套件不 import `cli/`，`git status` 无任何已跟踪文件改动）。候选修法：退出前显式释放 Qt 对象 / `os._exit(code)`；或让 `run_all.py` 区分「断言全绿但退出码异常」。未擅自改 GUI 套件。**2026-12-29 已修（Step 1）**：修前基线 **3/20**（退出码 `-1073741819` = 0xC0000005，末行仍为「结果: 22/22 通过」）；修法 = 收尾按「控件 → 设置」显式释放（`del lp, dlg, dlg2, orig_unlock` → `win.deleteLater()` + `sendPostedEvents(None, DeferredDelete)` → `del win` → 最后才 `QSettings().clear()`），**未用 `os._exit`**；修后 **0/30**，断言仍 22/22，全量门禁 61 套件全绿。详见 `docs/tasks/TASK_v3.2.1_BL-027与BL-005.md` §11 |
| BL-028 | `SonicCheckCLI` 冻结产物 364MB（`_internal/resources/ffmpeg` 313.5MB + numpy 19.5MB + 运行时），超出 PRD B-03「同一 zip 附 `SonicCheckCLI/` 子目录，初始门槛增量 ≤100MB」 | P1 | S | 已闭环 @v3.2.0 Phase 1（代码已落，未发版） | `SonicCheckCLI.spec`（datas 带 `resources/ffmpeg`）；`PRD_v3.2.0_AI接入CLI.md` §2.1 B-03 / B-16 | **2026-12-27 拍板（Q8）：选 ① —— CLI 不带 ffmpeg**。**结论（Phase 1 已落地）**：`SonicCheckCLI.spec` 去掉 ffmpeg datas，`core/ffmpeg_locator.py` 追加 `_sibling_gui_dirs()`（同包 GUI 的 `_internal/resources/ffmpeg/` 与 `resources/ffmpeg/` 候选）与 `candidate_paths()`；重打包后 `dist/SonicCheckCLI/` 合计 **50.6MB**（原 364.0MB），满足 ≤100MB 门槛；冻结套件 19/19（含「冻结 CLI 包不带 ffmpeg / ffprobe」断言）；缺 ffmpeg 时 `scan` 抛 `E_FFMPEG_MISSING`（13，`expected_paths` 16 条候选 + hint）、`doctor` 报 `missing` + hint |

## F. 已接受边界 / 明确不做（不排期，不要当待办）

**判定能力边界（DEC-001 口径冻结，改需另立 `ENGINE_VERSION` 里程碑）**

- 高码率有损（≥256kbps）截止常在 20–20.5kHz、断崖弱，自动判定可能漏检（README 已知局限）。
- 老录音 / 黑胶转制天然高频少，可能被误判为假无损（README 已知局限）。
- 疑似升频提示、`insufficient`（静音/过短）都只是展示字段，不参与判定与评分（`VERDICT_STATES.md`）。
- 二态契约在筛选/导出侧的存在本身是 v3.1.0 的已知取舍（迁移见 BL-008，不是 bug）。

**功能 / 数据边界（已写在发布说明或设计里的行为，不算缺陷）**

- 同名冲突的重复组只提示「需手工处理」，不自动猜保留项；弱同名仅参考、始终不可处置（v2.4.0 / v2.5.x）。
- 跨库查重基于上次扫描缓存：缓存版本/大小/mtime 不符不产生证据，stale 成员禁止处置；只查在线已扫描曲库，离线/未扫描/读取失败不参与并单独计数（v2.5.x）。
- 声纹全量比对受 `CROSS_FP_MAX`（默认 10000 条缓存）限制，超过时跳过并在结果说明；内容签名候选对与弱同名候选对有上限，极端同质曲库可能只返回部分候选并提示（v2.5.x）。
- 重复组快照最多保留 32 级撤销（v2.4.0）。
- 工作台只做只读聚合与入口复用，不在工作台内切库/扫描/移动文件（v3.0.0）。
- 保险箱：忘记口令无法恢复；不防恶意软件、键盘记录、弱口令或内存抓取；口令只本次会话内存持有（v3.0.0 / `PORTABLE_VAULT.md`）。
- 歌单导入对「歌手对不上 / 最高分并列」条目进 unmatched，需人工指定（v2.1.1 / v2.2.0）。
- 自然语言查询只在当前扫描结果上过滤，且只包含 `STATUS_DONE` 曲目（v2.3.0）。
- 多模态灰区裁决需要模型支持图片输入，不支持时记日志降级（v2.3.0 / v2.4.0）。
- 新歌哨兵是应用内检查与 5 分钟轮询（非系统常驻服务）——是否补「删除文件清快照」见 BL-021。

**明确不做（写进过发布说明 / PRD 非目标 / 拍板）**

- 云同步、多用户、账号体系、跨平台、多步整理任务单 / 自动化流水线（v3.0.0 明确不做）。
- 文件删除命令、跳过确认的写操作、遥测、强制依赖 LLM、GUI 点击自动化、把整个 GUI 工作台搬进 CLI（PRD §3.2）。
- 多主题 / 主题切换、换 GUI 框架、引入第三方 UI 库（`UI_SHELL.md` §非目标 / `TASK_ModernDark界面改版.md`）。
- Gitee 继续弃用（DEC-020）：不推送、不发布。
- 不做「便携凭据加密方案」的重做（v3.0.0 已有便携凭据保险箱，见 `PORTABLE_VAULT.md`）。

## 归档（已闭环）

> 暂无。条目闭环时从上方表格移到这里，保留编号、结论与版本，方便回查。
