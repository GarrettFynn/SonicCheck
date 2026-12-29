# 任务书：v3.2.1 门禁稳定与 CLI 写面补全（BL-027 + BL-005）

> 状态：**Step 0~6 全部完成（2026-12-29）；`e32085c..62692bc` 已推送 origin + github 并完成 AtomGit 同步（四端一致 `62692bc`，CI `tests` run 52416454646 success）；文档回填提交 `bd5cc4c` 已推 origin + github，AtomGit 二次同步被平台限流（提示约 115 分钟后重试），冷却后需补一次「立即同步」**；Q1~Q8 已于 2026-12-29 拍板全部按推荐执行；拍板「先不发版」（不写 `docs/release/release_notes_v3.2.1.md`）｜预计规模：**M**（BL-027 = S，BL-005 = M）
> 关联：`docs/tasks/BACKLOG.md`（BL-005 L72 / BL-027 L109）、`docs/design/WRITE_SERVICE.md`（写操作服务层 v1.5）、`docs/design/AI_CLI.md`（CLI as-built）、`docs/tasks/TASK_AI_CLI_Phase3.md`（Phase 3 任务书）、`docs/tasks/TASK_v3.2.0_发布.md`（发版链路样例）
> 版本口径：本批完成后**是否发 v3.2.1 另行批准**；本任务书只到「代码 + 测试 + 文档 + 门禁全绿」，不含打包与发版。
> 前置事实：v3.2.0 已发布（GitHub Release `499497430` / AtomGit attach `499677`）；`a97a48e`（两个打包 spec 入库）已推送 origin / github，CI 复验中；main 工作区干净（仅 `docs/skill/`、`ui-design-runs/` 未跟踪，禁入库）。

---

## 1. 背景与目标

- **BL-027（门禁判读被污染）**：`tests/test_theme_p2d.py` 断言 22/22 全绿后，在解释器退出阶段偶发 access violation（`0xC0000005`），`tests/run_all.py` 按子进程退出码判失败 → 全量门禁偶发不绿，每次都要人工分辨「真失败 / 已知 BL-027」。2026-12-27 复现率：单跑 8 次 1 次、3 次 1 次，全量 2 次里 1 次。
- **BL-005（写面留白）**：v3.2.0 对外只开放 `plan rename|organize`；`plan dedupe` / `plan tag-write` 在 `cli/args.py` 层直接报 `E_NOT_IMPLEMENTED`（退出码 2）。AI 端遇到去重 / 写标签需求只能退回 GUI。
- **目标**：
  1. 门禁稳定可判读：BL-027 根因定位 + 修复 + 复现率量化到 0（20 次连跑）。
  2. CLI 写面补全：`plan dedupe` / `plan tag-write` 走与 rename / organize **同一套**「plan → show-plan → apply --confirm → undo」闭环、同一把曲库写锁、同一套指纹校验与 journal 记账。
  3. 收口 Q-01 遗留边界（Q7 已拍板同批做，见 Step 5）：GUI 的去重 / 隔离 / 写标签入口切服务层并加锁。

## 2. 范围

- **BL-027**：`tests/test_theme_p2d.py` 退出阶段崩溃的根因定位与最小修复；必要时给 `tests/run_all.py` 增加「断言全绿但退出码异常」的**显式分类**（只标注、不静默通过）。
- **BL-005**：服务层 `plan_dedupe` / `plan_tag_write`；`core/plan_store.py::ALLOWED_KINDS` 扩展；`verify_plan` / `apply_plan` / undo 路径按新 kind 适配；CLI 接线（`cli/args.py` 子命令迁移、`cli/commands/plan.py` 分支、`capabilities` 输出）；协议 / Phase 3 / 冻结三套验收扩项。
- **文档**：设计书 as-built（`WRITE_SERVICE.md` / `AI_CLI.md`）、`BACKLOG.md` 状态、handoff 续十七、README / `使用说明.txt`（仅当命令面变化）。

## 3. 明确不做

- 不动判定口径：`core/analyzer.py` 零改动、`ENGINE_VERSION=1` 不变；**不做 BL-008**（二态→六态契约迁移，留 v3.3.0）。
- 不接 LLM（BL-006）、不做 MCP（BL-007）。
- **不改 `SCHEMA_VERSION`**（保持 6）；journal 动作优先复用既有 `ACTION_MOVE` / `ACTION_TAG_WRITE`，不新增表结构。
- dedupe **不做真删除**：只做「移入 `_待清除/`」（可还原 / 可撤销），与 GUI 现行口径一致。
- 不重打包、不发版、不推 tag、不动既有 Release。
- 不碰 `docs/skill/`、`ui-design-runs/`；提交一律显式列文件，禁用 `git add -A`。

## 4. 现状代码事实（开工前只读复核，勿凭记忆改）

**计划与执行骨架（`core/write_ops.py`）**
- 计划条目结构：`_op_to_item`(:154) → `{src, dst, kind, reason, src_size, src_mtime}`；草稿 `_draft`(:182)；`plan_rename`(:205) / `plan_organize`(:235)；落盘 `create_plan`(:267)（空计划不落盘）。
- 指纹与校验：`fingerprint_ops`(:302) 用 **size + mtime**；`verify_plan`(:346) 冲突四类 `src_missing` / `src_changed` / `dst_exists` / `parent_conflict`；安全模式按 `safe_map`(:318) 映射目标；`dst` 为空时**跳过**目标冲突检查（`if eff_dst and ...`）。
- 执行与记账：`apply_plan`(:413) 要求 `kind in plan_store.ALLOWED_KINDS`（现为 `("rename", "organize")`，`core/plan_store.py:52`），**安全模式下仅允许 rename**；`_journal_action`(:404) 按 kind / policy 推导 journal 动作；`run_apply`(:592) / `preview_undo`(:751) / `undo_batch`(:788) / `run_undo`(:844)。
- journal 侧动作**已存在**：`core/journal.py:23-31` 有 `ACTION_MOVE`（去重清除：移入 `_待清除/`）、`ACTION_TAG_WRITE`（写回标签，**从备份恢复**）、`ACTION_RESTORE`；`REVERSIBLE_ACTIONS`(:35) 已含 move / tag_write；`build_undo_plan`(:121) / `execute_undo`(:171) 负责反向移动与备份恢复 → **undo 侧大概率不用新造轮子，但必须实测确认**（Step 0）。

**去重原语（`core/deduper.py`）**
- `MoveOp`(:46)：`old_path` / `new_path` / `kind`（`audio` / `lrc`）/ `group_label`（**无 `reason` 字段** → `_op_to_item` 会把 reason 置空，需决定是否把 `group_label` 映射进 `reason`）。
- `DupGroup`(:54)：`keep` = `items[0]`（评分最高）或 `keep_override`；`clear` = 其余。
- `find_duplicate_groups`(:115) / `build_clear_plan`(:237) / `build_quarantine_plan`(:251) / `execute_move_plan`(:262) / `record_restore_map`(:277) / `load_restore_map`(:292) / `build_restore_plan`(:303) / `prune_restore_map`(:340)。
- GUI 现行口径：`app_controllers.py::_run_dedupe`(:3160)——安全模式**不碰文件**（只从结果列表移除）；否则 `build_clear_plan` → `execute_move_plan` → `record_restore_map` + journal `ACTION_MOVE`。
- CLI 只读侧已有封装：`cli/dupdetect.py::discover_duplicates(root, conn, *, marks_map=None, …)`(:172)，复用同一 `find_duplicate_groups`，只读状态库缓存、不现场采集、不写库 → **`plan dedupe` 应复用它，不另写分组口径**；需核对它重建的 `ResultItem` 与 GUI 喂给 `build_clear_plan` 的字段是否一致。

**标签写回原语（`core/tag_writer.py`）**
- `TagEdit`(:51) / `TagSkip`(:62) / `TagWriteOp`(:68)；`read_tags`(:135)；`build_write_plan(edits, root)`(:341)；`execute_write_plan(plan, backup_root)`(:428)；`record_tag_writes(db, batch_id, results)`(:458)；`default_backup_root(root, batch_id)`(:481)；`refresh_track_cache`(:486)；`parse_post_hash`(:508)；`restore_backup`(:513)；内容哈希 `_sha256_file`(:327)。
- GUI 现行口径：`app_controllers.py::_organize_tag_write`(:2742)——**编辑内容来自 `TagWriteDialog` 人工输入**；安全模式直接取消；v3.2.0 Step 5 **只加锁、未切服务层**。

**CLI 接线**
- `cli/args.py`：`COMMAND_SUBCOMMANDS`(:312) / `PLANNED_SUBCOMMANDS`(:317) / `SUBCOMMAND_BRIEFS`(:321) / `subcommand_specs`(:671)；`capabilities` 里 `planned_subcommands`(:708)。
- `cli/commands/plan.py:48-56`：只接线 `rename` / `organize`，其它子命令在 args 层就报 `E_NOT_IMPLEMENTED`；`plan` 的范围过滤走 `load_items`（状态库 `tracks` 行 + `--verdict` / `--rel-path` / `--search`）。

**BL-027 现场**
- `tests/test_theme_p2d.py:191-199`：`win.close()` → `app.processEvents()` → `QSettings().clear()` → `return` → `sys.exit(main())`；崩溃在解释器退出阶段（faulthandler 定位到文件末尾 line 199）。
- 多个 GUI 套件都有 `QSettings().clear()`（`test_theme_p1/p2a/p2b/p2b2/p2c/p3/review_fixes`），但只有 p2d 复现 → **按 p2d 自身收尾顺序修，不要全局改**。

## 5. 拍板（Q1~Q8；2026-12-29 所有者确认「按推荐」，结论见 §5.1）

| # | 问题 | 推荐（**已全部采纳**） |
|---|---|---|
| Q1 | **`plan tag-write` 的编辑来源**（CLI 没有对话框）：(a) `--edits-json <文件>` 逐文件字段映射；(b) 从既有重命名 / 标签改名计划派生；(c) 全局 `--set field=value` 套用 | **(a)**：机器可复核、可参与 `plan_digest`、可 `--expect-digest` 锁定；(c) 误写面太大，不做 |
| Q2 | **`plan dedupe` 保留策略与范围**：默认沿用 `DupGroup.keep = items[0]`（评分最高）；是否加 `--keep-strategy {score,shortest-path,oldest}`、是否支持 `--group` / `--rel-path` 限定 | 默认只给 `score`；范围参数沿用 `plan` 现有三件套（`--verdict` / `--rel-path` / `--search`），不新增策略开关 |
| Q3 | **安全模式口径**：dedupe（移动原文件）与 tag-write（原地改文件）在安全模式下是否统一**拒绝生成计划** | **拒绝**（`E_STATE_CONFLICT` + `safe_mode_blocks_dedupe` / `safe_mode_blocks_tag_write`），与 organize 一致；不做「安全输出副本」 |
| Q4 | **指纹口径**：dedupe 用 size + mtime 是否够？tag-write 是否加内容指纹 | dedupe 沿用 size + mtime；**tag-write 增 `src_sha256`**（复用 `core.tag_writer._sha256_file` / `parse_post_hash`），否则计划生成到 apply 之间文件被改写检测不到 |
| Q5 | **`dst` 语义**：tag-write 为原地改写（`dst` 留空或等于 `src`），确认 `verify_plan` 跳过目标冲突检查 | `dst` 留空；`verify_plan` 现状已跳过（`if eff_dst and …`），Step 0 实测确认即可 |
| Q6 | **journal / undo 与还原清单**：是否直接复用 `ACTION_MOVE` / `ACTION_TAG_WRITE`（不新增动作、不升 schema）；CLI `apply` dedupe 后是否也写 `record_restore_map`（供 GUI「还原清除」） | 复用既有动作；**写** `record_restore_map`（保持 GUI 还原可用），undo 走 journal 既有反向 / 备份恢复；备份缺失时 fail-closed 拒绝撤销 |
| Q7 | **GUI 是否同批切服务层 + 加锁**（`on_dedupe` / `_run_quarantine` / `_organize_tag_write`，补 Q-01 遗留边界） | **同批做**，但作为独立 Step 独立提交独立门禁；若想先收 CLI，可拍板「本版只做 CLI，GUI 边界保留」 |
| Q8 | **错误码**：是否新增专用码（`E_TAG_WRITE_FAILED` / `E_DEDUPE_NO_GROUPS`） | **不扩码面**：复用现有 26 码（`E_BAD_ARGS` / `E_STATE_CONFLICT` / `E_PARTIAL_FAILED` / `E_INTERNAL`），26 码已对外承诺 |

### 5.1 拍板结论（2026-12-29，所有者确认「按推荐」）

- **Q1** 采用 (a)：`plan tag-write --edits-json <文件>` 逐文件字段映射；编辑内容参与 `plan_digest`、可 `--expect-digest` 锁定；不做 (b) 派生、不做 (c) 全局 `--set`。
- **Q2** 保留策略固定 `score`（`DupGroup.keep = items[0]`）；范围沿用 `plan` 现有 `--verdict` / `--rel-path` / `--search`；不加 `--keep-strategy` / `--group`。
- **Q3** 安全模式下 dedupe / tag-write **一律拒绝生成计划**（`E_STATE_CONFLICT` + `safe_mode_blocks_dedupe` / `safe_mode_blocks_tag_write`），与 organize 一致；不做安全输出副本。
- **Q4** dedupe 沿用 size + mtime；tag-write 计划条目增 `src_sha256`（复用 `core.tag_writer._sha256_file` / `parse_post_hash`）。
- **Q5** tag-write 条目 `dst` 留空，`verify_plan` 跳过目标冲突检查（Step 0 实测确认）。
- **Q6** 复用既有 `ACTION_MOVE` / `ACTION_TAG_WRITE`，不新增 journal 动作、不升 `SCHEMA_VERSION`；apply dedupe 后写 `record_restore_map`（保持 GUI「还原清除」可用）；tag-write 撤销走备份恢复，备份缺失 fail-closed 拒绝撤销。
- **Q7** **同批做**：GUI `on_dedupe` / `_run_quarantine` / `_organize_tag_write` 切服务层 + 加锁，作为 Step 5 独立提交、独立门禁。
- **Q8** **不扩码面**：复用现有 26 码（`E_BAD_ARGS` / `E_STATE_CONFLICT` / `E_PARTIAL_FAILED` / `E_INTERNAL`）。
- **发版**：本批**不发版**（2026-12-29 所有者批注「先不发版」）；v3.2.1 若要发版，另写发版任务书（参考 `TASK_v3.2.0_发布.md`）并另行批准。

## 6. 分步实施（每步可独立提交、独立门禁、独立回退）

- **Step 0　只读勘察（不改代码）**
  - 读 `core/journal.py::build_undo_plan` / `execute_undo` + `tests/test_journal_undo.py`，实测确认 `ACTION_MOVE` / `ACTION_TAG_WRITE` 的撤销行为（反向移动 / 从备份恢复）与失败模式。
  - 核对 `cli/dupdetect.discover_duplicates` 重建的 `ResultItem` 能否直接喂 `build_clear_plan`（字段 / 排序 / `keep` 口径）。
  - 核对 `MoveOp` → 计划条目（`reason` 取 `group_label`？）、`TagWriteOp` → 计划条目（`src` / `src_sha256` / 变更字段 / 备份路径）需要哪些字段扩展。
  - 产出：把结论与 Q1~Q8 拍板回写本任务书「实施记录」，零代码。
- **Step 1　BL-027**
  - 复现量化：循环 20 次记录复现率（`$env:QT_QPA_PLATFORM='offscreen'`）。
  - 最小修法：调整收尾顺序（先 `win.close()` → `win.deleteLater()` → `app.processEvents()` → 释放引用 → 最后 `QSettings().clear()`），**不用 `os._exit`**（会跳过 atexit / 临时目录清理，需先证明无泄漏才可考虑）。
  - 复跑 20 次 + 全量门禁；若仍偶发，再给 `tests/run_all.py` 加「断言全绿但退出码异常」显式分类（标 flaky，要求人工确认，**不静默通过**）。
- **Step 2　服务层**：`plan_dedupe` / `plan_tag_write` + `ALLOWED_KINDS` 扩展 + `verify_plan` / `apply_plan` / undo 适配 + `tests/test_write_ops_core.py` 扩节。
- **Step 3　CLI 接线**：`cli/args.py` 把两个子命令从 `PLANNED_SUBCOMMANDS` 移到 `COMMAND_SUBCOMMANDS`（含 briefs / specs）+ `cli/commands/plan.py` 分支 + `capabilities.planned_subcommands` 清空 + `tests/test_ai_cli_protocol.py` 扩项。
- **Step 4　验收**：`tests/test_ai_cli_phase3.py` 补 dedupe / tag-write 的 AC；`tests/test_ai_cli_frozen.py` 冻结冒烟补两条链路；全量门禁 + `dev/audit_slots_dynamic.py`。
- **Step 5（仅当 Q7 拍板同批）　GUI**：`on_dedupe` / `_run_quarantine` / `_organize_tag_write` 切服务层 + 加锁；`tests/test_gui_write_ops.py` 扩项；独立提交。
- **Step 6　文档收尾**：`WRITE_SERVICE.md`（as-built + 锁矩阵 + 新 kind）、`AI_CLI.md`（子命令表 / 错误码 / `planned_subcommands` 清空）、`BACKLOG.md`（BL-005 / BL-027 状态）、handoff 续十七、README / `使用说明.txt`（命令面变化时）、`docs/release/release_notes_v3.2.1.md`（仅当拍板发版）。

## 7. 验收标准（可执行）

```powershell
$root = 'D:\Dev\SoundProject\SonicCheck'
$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'
# BL-027：20 次连跑全 exit 0
1..20 | ForEach-Object { & 'C:\Program Files\Python311\python.exe' "$root\tests\test_theme_p2d.py" | Select-Object -Last 1; "exit=$LASTEXITCODE" }
# 写面：不再 E_NOT_IMPLEMENTED，planned 清空
& 'C:\Program Files\Python311\python.exe' -m cli plan dedupe <dir>        # 期望 exit 0 + 计划文件（或空计划 exit 0）
& 'C:\Program Files\Python311\python.exe' -m cli plan tag-write <dir>     # 同上
& 'C:\Program Files\Python311\python.exe' -m cli capabilities             # planned_subcommands 为空
# 套件
& 'C:\Program Files\Python311\python.exe' "$root\tests\test_write_ops_core.py"
& 'C:\Program Files\Python311\python.exe' "$root\tests\test_ai_cli_protocol.py"
& 'C:\Program Files\Python311\python.exe' "$root\tests\test_ai_cli_phase3.py"
& 'C:\Program Files\Python311\python.exe' "$root\tests\test_ai_cli_frozen.py"
& 'C:\Program Files\Python311\python.exe' "$root\tests\run_all.py"        # 全绿（套件数按实际）
& 'C:\Program Files\Python311\python.exe' "$root\dev\audit_slots_dynamic.py"   # 60 入口无异常
```

- 不变量复核：`git -C $root diff --stat core/analyzer.py` 为空；`APP_VERSION` 仍 `3.2.0`（发版前不改版本号）；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`。
- 写安全复核：锁占用时 `E_LIB_LOCKED`(14) 且零写入；指纹冲突计划置 `conflict` 并返回 `E_STATE_CONFLICT`(12)；单条失败不中断、整批 `E_PARTIAL_FAILED`(6)；tag-write 撤销在备份缺失时 fail-closed。

## 8. 风险与回退

- **误写面扩大**：dedupe 是「移动原文件到 `_待清除/`」、tag-write 是「原地改文件内容」，风险高于 rename / organize → 必须 plan → show-plan → apply --confirm，apply 前整库 `.bak`，全程持曲库写锁；每步独立提交，异常可 `git revert <sha>` 单独回退。
- **tag-write 撤销依赖备份**（`default_backup_root` + `restore_backup`）：备份缺失 / 校验不符必须拒绝撤销并如实报错，**不得静默跳过**。
- **BL-027 修法风险**：`os._exit` 会跳过 atexit 与临时目录清理 → 默认不用；显式释放顺序若仍偶发，先加「断言全绿但退出码异常」分类再评估。
- **GUI 同批（Q7）会扩大回归面**：若同批，Step 5 独立提交独立门禁，失败只回退该步，不影响 CLI 侧成果。
- **发版不在本任务范围**：如需 v3.2.1 发版，另写发版任务书（草稿先行、资产核对、Publish、AtomGit 同步、回填），并单独取得批准。

## 9. 依赖

- v3.2.0 已发布；main 干净；`a97a48e` 已推送（CI 复验中）。
- Q1~Q8 已于 2026-12-29 拍板（见 §5.1），Step 0~6 可依次开工；每步**本地提交**，**推送与发版另行批准**。
- 外部条件：Windows 本机 + `C:\Program Files\Python311\python.exe`；冻结冒烟需要 PyInstaller 6.21.0。

## 10. 实施记录（执行者填）

| 项 | 实际值 |
|---|---|
| 拍板时间 / Q1~Q8 结论 | 2026-12-29 所有者确认「按推荐」：Q1~Q8 全部按推荐执行（详见 §5.1）；本批不发版 |
| Step 0 勘察结论（journal undo / dupdetect 字段 / 条目字段扩展） | 已完成（2026-12-29，只读零改动），结论见 **§11**；含对 §5.1 的 4 处**实现方式**修正（口径不变） |
| Step 1 复现率（修前 → 修后） | 修前 **3/20**（退出码 `-1073741819` = 0xC0000005，末行仍为「结果: 22/22 通过」）；修后 **0/30**，断言仍 22/22。修法：收尾按「控件 → 设置」显式释放（`del lp, dlg, dlg2, orig_unlock` → `win.deleteLater()` + `sendPostedEvents(None, DeferredDelete)` → `del win` → 最后 `QSettings().clear()`），未用 `os._exit`；`run_all.py` 未改（不需要「断言全绿但退出码异常」分类） |
| Step 2 实施要点（服务层 dedupe / tag-write） | 2026-12-29 完成。`plan_store.ALLOWED_KINDS` 扩 `dedupe` / `tag-write`；`write_ops` 新增 `plan_dedupe`（`params={"keep_strategy":"score"}`，调 `build_clear_plan`）/ `plan_tag_write`（`params.edits` 参与摘要、顶层 `fingerprints` 不进摘要）；安全模式**生成计划与执行双拒**（`_safe_blocked`，organize 消息逐字不变）；`verify_plan` 对 tag-write 按 sha256 校验、**缺指纹 fail-closed**、不判目标冲突；dedupe 走 `execute_move_plan` + 记账后写 `record_restore_map`；tag-write 走 `record_tag_writes`（保 `post_sha256`，撤销侧 `parse_post_hash` 可校验）。`cli/dupdetect` 新增 Qt-free 入口 `discover_dup_groups`（`discover_duplicates` 消费它，输出逐字节不变）。新增测试 `test_write_ops_core.section_k`（K1–K23）+ `test_plan_store` B10b |
| Step 3 实施要点（CLI 接线 dedupe / tag-write） | 2026-12-29 完成。`cli/args.py`：`dedupe` / `tag-write` 进 `COMMAND_SUBCOMMANDS`（`plan` 四子命令全为 `implemented=true`），`PLANNED_SUBCOMMANDS` 清空为 `{}`；新增 `plan.dedupe`（`dir` + `--verdict` / `--rel-path` / `--search` / `--ttl-minutes`）与 `plan.tag-write`（`dir` + `--edits-json` + `--ttl-minutes`）参数表与 briefs。`cli/commands/plan.py`：dedupe 走 `discover_dup_groups`（与 `duplicates` 同源）→ 已人工决定 keep/ignored/mixed 的组不纳入 → 范围三件套只筛**被清除的候选文件**（保留项永不动）→ 保留项缺失整组跳过 → `plan_dedupe`；tag-write 读 `--edits-json` → `plan_tag_write`（不依赖状态库）。`cli/tag_edits.py`（新）：逐文件字段映射，**省略字段 = 保持原值**、显式空串 = 清空；未知字段 / 非对象 / 空对象 / 值非字符串 → `E_BAD_ARGS`；`..` 逃逸 / 越出曲库根 → `E_PATH_FORBIDDEN`；文件不存在 / 格式不支持 / 标签无变化交给 `build_write_plan` 进 `skipped`。`cli/commands/_write.py`：新增 `item_matches_filters`（范围三件套统一谓词，`load_items` 改消费它）。`capabilities`：`write_operations.available` 四子命令、`not_implemented=[]`、`planned_subcommands={}`、`safe_mode` / `write_ops` 文案同步 |
| Step 4 实施要点（验收：AC + 冻结重打包 + 冒烟） | 2026-12-29 完成。`tests/test_ai_cli_phase3.py`：新增 `t_bl005_dedupe` / `t_bl005_tag_write`（在 `main()` 里插在 `t_filters_and_extras` 之前，让「观测退出码 ⊆ capabilities」覆盖 12/13）。dedupe：plan→show-plan→apply（`journal_action=move`、文件落 `_待清除/`、写 `.restore_map.json`）→ undo 文件回原位；已人工决定（marks `kind=duplicate` + `status=keep`）的组不纳入（`skipped_decided=1`）；范围三件套只筛候选（`--search` 只命中保留项 → 空计划 exit 0 + warning、`groups_planned` 不加；`--rel-path sub` 目录前缀；`--verdict true_lossless` / `fake_lossless`）；安全模式 12 + `safe_mode_blocks_dedupe` + 零写入。tag-write（ffmpeg lavfi 合成带 `旧歌名/旧歌手/旧专辑` 标签的 flac，缺 ffmpeg 打印跳过）：`--edits-json` 只给 `title` → `params.edits` 里 artist/album 从现有标签补齐（省略=保持原值）；`""` 清空 album 且 title 保持；标签无变化 → 空计划 exit 0 + `skipped` 记文件 + warning；未扫描库 `has_db=false` 照常出计划；show-plan 摘要一致；apply（`journal_action=tag_write`、备份批次目录 `tag_backups/batch_<id>`）→ 标签写入 → undo 从备份复原；错误面：未知字段 2（details `unknown_fields`/`allowed`）、`..` 逃逸 13、库外绝对路径 13、值非对象 / 空对象 / 布尔值 / `./song.flac` 与 `song.flac` 同文件重复 → 2、清单不存在 13 `E_PATH_NOT_FOUND`、缺 `--edits-json` 2（details `param`/`usage`）；安全模式 12 + `safe_mode_blocks_tag_write` + 音频零改动。`tests/test_ai_cli_frozen.py`：旧断言「plan dedupe → exit 2 / E_NOT_IMPLEMENTED」改为已接线断言（`wlib` 无重复组 → exit 0 / `saved=false` / `plan_id=null` / `groups_total=0` / 业务文件不变）；新增 `build_dup_lib` 夹具 + 冻结 dedupe 链路（plan→apply `--expect-digest`→undo 回原位）与冻结 tag-write 链路（ffmpeg 合成 flac 与 edits.json，plan→apply→undo 标签复原）；capabilities 增 BL-005 断言（`planned_subcommands=={}`、四子命令 `implemented=true`、`write_operations.not_implemented==[]`、`available` 含 dedupe/tag-write）。**口径提醒**：CLI `undo` dedupe 只走 journal 反向移动，**不回删** `_待清除/.restore_map.json`（死条目由 GUI「还原清除」打开时 `build_restore_plan` 自动清理），冻结断言按此把该清单排除在业务文件对比外。冻结包重打包：`python -m PyInstaller --noconfirm SonicCheckCLI.spec`（PyInstaller 6.21.0）→ `dist/SonicCheckCLI` **113 文件 / 51.3MB / 不带 ffmpeg**，`version` 仍报 `3.2.0`（本批不发版） |
| Step 5 实施要点（GUI Q7：去重 / 写标签 / 隔离切服务层 + 加锁） | 2026-12-29 完成（提交 `98b3add`）。**core/write_ops.py**：新增公开 `move_ops_to_items(ops)`（`plan_dedupe` 内部改调它）；`apply_plan(..., batch_kind="")` / `_apply_tag_write(..., batch_kind="")` 让**批次表 `batches.kind` 与 journal 条目 `action` 解耦**——`batch_kind` 留空时 dedupe（非安全模式）记 `"dedupe"`、其余同 `journal_action`（修复 CLI dedupe 批次 kind 误记 `"move"`：`receipts.py::BATCH_KIND_LABELS` 无 `"move"`，回执只能显示原始动作名；CLI 断言 `journal_action=="move"` 不受影响）；tag-write `with_results` 行增加 `backup`（备份文件实路径）。`__all__` 补 `plan_dedupe` / `plan_tag_write` / `move_ops_to_items`。**app_controllers.py**：`_organize_tag_write` / `_run_dedupe` / `_run_quarantine` 三入口改调 `write_ops.plan_tag_write` / `plan_dedupe` / `move_ops_to_items` + `apply_plan` 并全部套 `_write_lock`（对话框 / 预览留在锁外；新增 `_write_settings()` 返回 `source="gui"` 设置，不读注册表；`db is None` 保留旧降级路径仍持锁；`_run_quarantine` 返回成功移入数，`_apply_cross_dup_quarantine` 按返回值累计不再虚报）。**关键坑（已修）**：`plan_*` 草稿**不含 `root`**（CLI 由 `plan_store.create_plan` 注入），GUI 直接 `apply_plan` 前必须 `draft["root"] = root`——否则去重 `record_restore_map` 写到相对 `""` 路径抛 `OSError` 被 `notes` 吞掉（**静默丢还原清单**），tag-write 备份 rel 退化；`tests/test_write_ops_core.py` K11c–K11e 守此不变量。`on_restore` 仍**未改**（Q7 只点名三入口；Q-02 已知边界留 `WRITE_SERVICE.md` 锁矩阵，Step 6 写明）。**测试**：`tests/test_gui_write_ops.py` 42 → **78** 项（C1–C8 重写为服务层口径；F3 服务层零调用；G3 去重草稿同源 / G4 写标签草稿同源；H5–H10 无状态库降级三入口仍持锁；I1–I9 去重：plan_dedupe→apply_plan `kind=dedupe` / `batch_kind="dedupe"` / `journal_action="move"`、`_待清除/`、batch `dedupe` + summary、还原清单、结果表/内存同步、日志口径、安全模式、锁占用零写入；J1–J9 隔离：同构 + `batch_kind="quarantine"` + batch `quarantine` + 标记清除 + 返回 2；K1–K6 真实写标签端到端：ffmpeg 合成 flac → `apply_plan` tag-write → 标签写入 / 备份在 `batch_<id>` / `post_sha256` / 内存 meta / 日志带备份路径 → 「撤销上一批」恢复原标签）。`tests/test_write_ops_core.py` 127 → **133**（K6b/K11b dedupe 批次 kind、K11c–K11e、K18b backup 行）。**门禁附带修复**：`tests/test_theme_p2b.py` 复现与 BL-027 同类退出阶段偶发 `0xC0000005`（全量门禁 1 次 + 单跑 5 次复现 1 次，断言均 54/54），按同一「控件 → 设置」显式释放顺序收尾 → 修后 10/10 exit 0；`tests/test_ai_cli_frozen.py` 增冻结 receipts dedupe 批次 kind/标签断言（48 → **49**），并按最新源码重打冻结包 `dist/SonicCheckCLI`（**113 文件 / 51.3MB / 不带 ffmpeg**，`version` 仍 `3.2.0`） |
| Step 6 实施要点（文档收尾） | 2026-12-29 完成（纯文档，不写 release notes、不发版、不改代码 / 测试）。`docs/design/WRITE_SERVICE.md` 升 **v1.6**（状态头 / §2 / §3.1 / §3.3 锁矩阵 / §3.5 / §4 偏差 #7 / §5 / §13.7 + 新增 §14 v3.2.1 实施记录：服务层、CLI、GUI 三入口、测试门禁、不变量与未决）；`docs/design/AI_CLI.md` 全面回写（四子命令 → `plan dedupe` / `plan tag-write` 整节、`capabilities`、错误码与边界表、GUI 八处写入口、数据流、关键决策 10/12/26/28/33 + 新增 34/35、已知遗留、PRD 偏差 #7、验证数值 157 / 174 / 87 / 87 / 373 / 49 / 133 / 46 / 32 / 82 / 78 / 61 套件 / 60 入口、冻结包 51.3MB / 113 文件、`APP_VERSION=3.2.0`）；`docs/tasks/BACKLOG.md` 顶部追加 v3.2.1 增量块、总览行、BL-005 改「已闭环 @v3.2.1（未发版）」、BL-027 改「已修复（`c983a9d`，本批先不发版）」+ `test_theme_p2b.py` 同类修复；`README.md` 命令表扩四子命令 + v3.2.1 未发版说明 + GUI 八处 + 安全模式 / 退出码注 + M18 补注（保留 v3.2.0 正式发布口径）；`使用说明.txt` 命令列表 / 示例 / 退出码；`docs/guide/ONBOARDING.md` AI CLI 行（四子命令 / GUI 八处 / spec 已入库）+ `app_controllers` 行 + 在办批次补 v3.2.1；`docs/handoff/INDEX.md` 续十九标注 + 追加续二十；本表补 Step 6 行。文档自查无断链、LF 无 BOM；`tests/test_theme_review_fixes.py`（含 `test_release_notes`）通过；无代码 / 测试改动，门禁沿用 Step 5 实测 |
| 各 Step 提交 SHA | Step 0（文档 §11 + BL-027 状态）`3d734c4`、Step 1（BL-027 修复）`c983a9d`——**已推送** origin + github；Step 2（服务层 5 文件，+564/−53）`38f3458` + 任务书记录 `3aad81f`；Step 3（CLI 接线 8 文件，+433/−100）`c61fea0` + 任务书/handoff 记录 `fda6a98`——**已推送**（2026-12-29，`c983a9d..fda6a98`，origin + github 三方一致 `fda6a98`），随后推送记录 `2593d3f`、handoff CI 补记 `a8cbff8`（同步已推送，三方一致 `a8cbff8`）；Step 4（验收套件 + 冻结冒烟，2 文件 +566/−7）`e32085c`——已推送；Step 4 记录 + handoff 续十八 `085bf80`——已推送；Step 5（GUI 去重/写标签/隔离切服务层 + 加锁 6 文件 +951/−153）`98b3add` + 记录 `a17453d`——已推送；Step 6（文档收尾：WRITE_SERVICE / AI_CLI / BACKLOG / README / 使用说明 / ONBOARDING / handoff / 任务书）`f488393` + 记录 `62692bc`——已推送 origin + github，并已 AtomGit 同步（四端一致 `62692bc`，CI success）；随后回填本次推送/同步记录并再次推送+同步（`git log -1`） |
| 门禁结果（套件数 / 唯一失败） | 2026-12-29（Step 1 修后）：`tests/run_all.py` **全部 61 个测试套件通过**，exit 0，无失败项；2026-12-29（Step 2 后）：受影响 8 套件单跑全绿（write_ops_core 127/127、plan_store 82/82、ai_cli_protocol 156、ai_cli_phase3 313、file_ops 51、gui_write_ops 42、journal_undo 20、receipts 63），全量 `run_all.py` **61 套件全绿**，exit 0；2026-12-29（Step 3 后）：`ai_cli_protocol` **157/157**、`ai_cli_phase2b` **86/86**、`ai_cli_phase3` **313/313**，全量 `run_all.py` **61 套件全绿**，exit 0；另跑 Step 3 端到端冒烟（dedupe plan→apply→undo 文件回原位；tag-write plan→show-plan→apply→undo 标签复原；安全模式 12 + `safe_mode_blocks_*`；未知字段 2 / `..` 逃逸 13 / 非对象 2）全部符合预期；2026-12-29（Step 4 后）：`test_ai_cli_phase3.py` **373/373**（313 → +60）、`test_ai_cli_frozen.py` **48/48**（41 → +7，重打冻结包后跑）、`tests/run_all.py` **61 套件全绿** exit 0、`dev/audit_slots_dynamic.py` **60 入口**无异常 exit 0；2026-12-29（Step 5 后）：`test_gui_write_ops.py` **78/78**、`test_write_ops_core.py` **133/133**、`test_receipts.py` 63/63、`test_cross_ui.py` 43/43、`test_file_ops.py` 32/32、`test_journal_undo.py` 全绿、`test_ai_cli_phase3.py` **373/373**、`test_ai_cli_frozen.py` **49/49**（重打冻结包后）、`test_theme_p2b.py` 修后 **10/10 exit 0**；`tests/run_all.py` **61 套件全绿** exit 0（首跑唯一失败为 `test_theme_p2b.py` 退出阶段偶发 0xC0000005，修后复跑全绿）；`dev/audit_slots_dynamic.py` **60 入口**无异常 exit 0 |
| 发版拍板 | 2026-12-29 所有者批注「**先不发版**」：v3.2.1 本批不发版；要发另写发版任务书（参考 `TASK_v3.2.0_发布.md`）并另行批准 |
| 卡点 | 代码侧无卡点。**已推送** origin + github（2026-12-29 批准，`c983a9d..fda6a98`，三方一致 `fda6a98`）；AtomGit 镜像需所有者在网页手动「立即同步」（main 停在 `73f6941`，落后 9 个提交：`a97a48e` / `8f3b083` / `adb6e37` / `3d734c4` / `c983a9d` / `38f3458` / `3aad81f` / `c61fea0` / `fda6a98`，本机连不上 atomgit.com 无法核验）。**Step 4（2026-12-29）**：提交 `e32085c`；**Step 5/6（2026-12-29）**：`98b3add`、`a17453d`、`f488393`、`62692bc`。上述 `e32085c..62692bc` 已于 2026-12-29 获所有者「批准推送」后推送 origin + github；同日由 AI 代操作 AtomGit「项目设置 → 仓库镜像 → Pull → 立即同步」成功，`git ls-remote` 核验四端（本地 / origin / github / AtomGit）一致 `62692bc`；GitHub Actions `tests` run 52416454646 success。回填文档提交 `bd5cc4c` 已推 origin + github；AtomGit 第二次「立即同步」点击确认后被平台限流（提示「请勿频繁操作，请115分钟后再试」），AtomGit 暂停 `62692bc`、落后 1 个文档提交，冷却后补一次同步即可。当前无代码侧卡点。 |

---

## 11. Step 0 勘察结论（2026-12-29，只读，零改动）

### 11.1 undo 侧零改动（好消息）

- `core/library_db.py:1078 undoable_entries` 只按 `ok=1 AND reversible=1 AND undone=0` 过滤，**无 action 白名单** → `ACTION_MOVE` / `ACTION_TAG_WRITE` 天然可撤销，不需要改 journal / DB。
- `core/journal.py:121 build_undo_plan`：`ACTION_TAG_WRITE` 走专用分支（要求 `src`=原文件、`dst`=备份文件均存在，且 `parse_post_hash(reason)` 与当前文件 `_sha256_file` 一致，否则跳过 → **fail-closed** ✓）；`execute_undo:171` 走 `restore_backup` + `refresh_track_cache`。`ACTION_MOVE` 走通用反向 rename（原位置被占用 / 文件不在记录位置则跳过）。
- **硬约束**：tag-write 记账**必须**用 `core/tag_writer.py:458 record_tag_writes`（它写 `src=filepath` / `dst=backup_path` / `reason="写回标签 […] | post_sha256=…"`）。若走通用 `record_ops`，`post_sha256` 会丢 → 撤销侧 `parse_post_hash` 拿不到校验值，撤销链路失效。

### 11.2 plan_store 的三条隐藏约束（决定 Step 2 写法）

- `core/plan_store.py:165 _normalize_items` 是**白名单**：只保留 `src / dst / kind / reason / src_size / src_mtime`，**额外键被静默丢弃** → tag-write 的编辑字段与指纹**不能放 item**。
- 同处 `src / dst / kind` **必须非空**（否则 `PlanInvalidError("缺少 dst")`）→ **§5.1 Q5 的「`dst` 留空」不可行**。
- `core/plan_store.py:149 compute_digest` 只覆盖 `{kind, params, items(src/dst/kind), safe_mode, marks_config}`，且 `_validate_record:260` 在**读回时重新比对摘要** → **摘要口径不能改**，否则历史 rename / organize 计划会变 `E_PLAN_INVALID`。
- **最小改动方案**（不改摘要口径、不改白名单）：
  - 编辑字段 → `params.edits`（`{src: {title, artist, album, track, year, cover}}`）：`params` 已在摘要内 ✓、落盘原样保留 ✓、`_validate_record` 不校验 params 结构 ✓。
  - 指纹 → **顶层 `fingerprints`**（`build_record` 的 `versions` 形参可注入任意顶层键，`create_plan(..., versions=...)` 已有通路）：**不进摘要**，保持「摘要 = 操作身份、指纹 = 现场状态」的既有口径。
  - `ALLOWED_KINDS`（:52）扩 `dedupe` / `tag-write`（`build_record:191` 与 `_validate_record:276` 双重校验，两处都要过）。

### 11.3 dedupe 分组必须与 `duplicates` 命令同源

- `cli/dupdetect.py:172 discover_duplicates` 返回 **dict**（`group_key / label / keep_rel_path / members[role]`）并**丢弃无证据的组**（`if not evidence: continue`）；`core/deduper.py:237 build_clear_plan` 要的是 **`DupGroup` 对象**（`.keep.filename` / `.clear[].filepath` / `.label`）。
- → Step 2/3 在 `cli/dupdetect.py` 抽一个 **Qt-free 入口返回 `DupGroup` 列表**，与 `discover_duplicates` 共用 items / fingerprints / evidence 过滤；**`duplicates` 命令输出必须逐字节不变**（协议套件守护）。core 不 import cli。
- `MoveOp`（`core/deduper.py:46`）第 4 字段名是 **`group_label`**，而 `_plan_moves` 传进去的是 reason 文案（`"{label}（保留: {keep_name}）"`）；`core/write_ops.py:154 _op_to_item` 取 `reason` 会拿到空串 → dedupe 需**显式转换**（`group_label` → `reason`），**不要改 `MoveOp` 字段名**（GUI / 还原清单都在用）。

### 11.4 tag-write 编辑来源（Q1）落地细节

- `core/tag_writer.py:341 build_write_plan(edits, root)` 接受 `TagEdit` 或**同名字段 dict**（`TagEdit(**raw)`），字段 = `filepath / title / artist / album / track / year / cover`；`filepath` 直接 `Path().is_file()`（相对路径按**进程 CWD** 解析）→ CLI 必须自己把 `rel_path` 解析为**库内绝对路径**，并**拒绝 `..` 越界 / 库外路径**（`cover` 同理）。
- 已有跳过口径：文件不存在 / 格式不支持（仅 FLAC / MP3 / M4A / OGG / OPUS）/ `track` 非「数字或数字/总数」/ 封面不可用 / 读标签失败 / **标签无变化**。
- 执行侧 `execute_write_plan:428`：备份到 `backup_root/<rel_path>`（唯一化）→ 临时副本 → 写 → **读回校验** → 时长 / 采样率 / 声道校验 → `os.replace` 原子替换 → 记 `post_sha256`；失败项原文件不动。备份根 `default_backup_root:481` = `<root>/.soniccheck/tag_backups/batch_<id>`。

### 11.5 apply 侧分流（Q3 / Q6）

- `core/write_ops.py:413 apply_plan` 现要求 `kind in ALLOWED_KINDS`、安全模式仅 rename、单条失败不中断 → 需按 kind 分流：
  - `dedupe`：`execute_move_plan` + journal `ACTION_MOVE` + `record_restore_map(<root>/_待清除/, moved)`；
  - `tag-write`：**不能走**通用 `execute_ops` + `record_ops` → 专用分支：按 `params.edits` 重跑 `build_write_plan`（重新读标签 / 重算 changed / 跳过无变化）→ `execute_write_plan` → `record_tag_writes` → 逐条 `refresh_track_cache`；`_journal_action:404` 需避免重复记账。
- 安全模式（Q3）：与 `plan_organize:243` 同款——`E_STATE_CONFLICT` + `reason`（`safe_mode_blocks_dedupe` / `safe_mode_blocks_tag_write`），**不生成计划**。

### 11.6 对 §5.1 拍板的必要修正（口径不变，只改实现方式）

| 拍板项 | 原表述 | 修正后 | 原因 |
|---|---|---|---|
| Q5 | `dst` 留空 | **`dst = src`**，`verify_plan` 对 `kind=="tag-write"` 跳过 `dst_exists` | `plan_store._normalize_items` 要求 `dst` 非空 |
| Q1 | 编辑内容参与 `plan_digest` | 放 **`params.edits`**（已在摘要内），**不放 item** | items 白名单会静默丢键 |
| Q4 | tag-write 增 `src_sha256` | 放**顶层 `fingerprints`**（`versions` 注入），**不进摘要** | 保持「摘要=操作身份、指纹=现场状态」；改 `compute_digest` 会让历史计划失效 |
| Q6 | 复用 `ACTION_MOVE` / `ACTION_TAG_WRITE` | 追加硬约束：tag-write **必须**用 `record_tag_writes` 记账 | 否则丢 `post_sha256`，撤销侧无法校验 |
