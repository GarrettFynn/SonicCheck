# 任务书：批 9（v2.6.0）—— 回执版：统一决策账本与回执中心

> 状态：**已发布（2026-12-22，v2.6-0～v2.6-5 本地提交完成并推送，tag `v2.6.0` → `0353919`；GitHub Release id `492579653` 已发布；AtomGit 国内镜像 Release/附件已上架）**｜规模：**L（v2.6-0 ～ v2.6-5）**
> 基线：main @ `8524177`（v2.5.1 已发布；`APP_VERSION=2.5.1`、`SCHEMA_VERSION=5`、`ENGINE_VERSION=1`）
> 收尾目标：`APP_VERSION=2.6.0`、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`
> 依赖文档：[ROADMAP_v2.4-v3.0.md](ROADMAP_v2.4-v3.0.md) §3、[DECISIONS_v2.4-v3.0.md](DECISIONS_v2.4-v3.0.md) D-10～D-12、[设计审查报告](../reviews/v2.4-v3.0-design-review.md)
> 开工依据：用户 2026-12-22「**按推荐 A 拍板，开始 v2.6.0**」，即 D-10～D-12 全部按推荐项 A 执行（项目记忆 DEC-023）。

## 一、决策登记与开工门禁

| 编号 | 决策问题 | 拍板结果（2026-12-22） |
|---|---|---|
| D-10 | v2.6 是否升 schema 6，建 `decision_log` 表？ | **按 A 执行**：`SCHEMA_VERSION = 6`，新增 append-only `decision_log`；5→6 迁移前强制 `backup()`，成功后再迁移，失败中止不改 version；v2.4 `ai_cache(kind='dupkeep_decision')` 有效决策迁入账本并删旧键，损坏/未知保留并记录日志；`clear_ai_cache()` 清空全部 `ai_cache`；发布说明显著警告旧版打开 schema 6 会被隔离重建 |
| D-11 | 回执撤销的粒度到哪一层？ | **按 A 执行**：批次级 + 批次内条目级；`journal.build_undo_plan/execute_undo` 增加可选 `entry_ids`；回执中心明细可勾选可撤销条目；只撤销仍有可撤销条目的条目、按当前状态校验，不一致跳过；不自动连锁后续批次；保留「撤销 restore 批次按本次成功撤销条目补回还原清单」并抽为控制器共享 helper；纯决定 `decide`/`undo` 批次 `backup=False` |
| D-12 | v2.6 是否包含「多步整理任务单/流水线」？ | **按 A 执行**：不包含；v2.6 只做回执与撤销，多步任务单另立后续版本 |

**开工门禁**：D-10～D-12 已回填 DECISIONS 与 `docs/project-memory/product/decisions.md`（DEC-023）；开工。

## 二、目标与范围

v2.6.0 让「每一次决定都有回执、可回看、可撤销」：

1. **统一决策账本**：`decision_log`（schema 6）记录所有人工决定（待处理队列保留/忽略/恢复、AI 重复组建议采用/忽略、撤销/重做）；append-only，撤销写反向行并标记原行 `undone`。
2. **决定自动入账**：待处理队列决定与 AI 保留建议采用/忽略/撤销均走 `backup=False` 的 `decide` 批次 + 单连接单事务组合方法，不再把决策存进 `ai_cache`。
3. **回执中心**：主窗口「整理记录…」打开 `ReceiptCenterDialog`；按批次聚合展示 `batches/journal/decision_log`，支持按类型/时间/是否可撤销筛选；下方明细列出文件条目与决定条目；显示当前曲库名与根路径。
4. **批次/条目级撤销与预览**：任意仍有可撤销条目的批次/条目可撤销；预览列出将撤销数量、跳过项及原因；支持撤销的撤销=重做；`restore` 批次按实际成功撤销条目补回还原清单并刷新按钮。
5. **回执导出**：`.md/.csv/.html` 单文件导出，不覆盖已有文件（撞名 `(n)`），CSV 防公式注入；旧「变更报告」也计入 `decision_log`。

**明确不做**：多步整理任务单/流水线；跨库统一任务队列/自动执行；AI 自动批复或自动撤销；改变文件操作计划/预览/确认/隔离区语义；不真删除、不覆盖；不触碰 `core/analyzer.py` / `ENGINE_VERSION`；不改 `tracks` 表结构；`journal` 表结构不变（仅 API 增可选参数）。

## 三、硬红线

1. `core/analyzer.py` 零改动；`ENGINE_VERSION=1`；`tracks`、`journal` 表结构不变；`SCHEMA_VERSION=6`。
2. `core/` 保持 Qt-free；所有 SQL 只写在 `core/library_db.py`；`core/decisions.py` / `core/receipts.py` 不手写 SQL。
3. 迁移：v5→v6 前强制 `backup()`（WAL checkpoint 后复制 `.bak`），备份失败或迁移失败中止并报错、不建新表/不改 version，不流入 `_quarantine_and_rebuild()`；迁移单事务且幂等；损坏旧 payload 不迁不阻塞。
4. 事务：`apply_mark_decisions_with_log`、`apply_dupkeep_adopt/ignore/undo` 等组合操作必须单连接单事务，失败整批回滚；不得在控制器循环调用各自提交的方法拼事务。
5. `decide` 批次 `backup=False` 不产生/不修改 `.bak`；文件操作批次默认 `backup=True` 行为不变。
6. 撤销安全：宁漏勿错；文件缺失/原位置占用/状态已被后续操作改变一律跳过并说明，不覆盖不删除；采用撤销需 `before_json.marks_snapshot`，缺失（如 v1 迁移/无快照）拒绝自动撤销并说明。
7. 每批独立 commit、独立可回退；批末相关测试绿；**不推送 / 不打 tag / 不发版**（发版须用户另行批准）。

## 四、分步实施

| 批次 | 内容 | 交付物 |
|---|---|---|
| v2.6-0 | 任务书与 D-10～D-12 拍板登记（本文件 + DEC-023） | 文档 commit |
| v2.6-1 | `decision_log` schema 6 + 迁移前强制备份/5→6 迁移/旧决策迁入 + `LibraryDB` 组合事务方法 + `core/decisions.py` + 迁移/备份/事务测试 | 独立 commit |
| v2.6-2 | `begin_batch(backup=False)`；`marks` 决定与 `dupkeep` 采用/忽略/撤销迁到账本（单事务）；`dupkeep_decisions` 改为读账本；`clear_ai_cache` 清空全部；测试 | 独立 commit |
| v2.6-3 | `journal` 条目级 API + `core/receipts.py` 聚合/撤销/导出 + `change_report` 扩展 + 撤销副作用共享 helper + 测试 | 独立 commit |
| v2.6-4 | `ReceiptCenterDialog` + 控制器/菜单接线 + 巡检登记 + UI 测试 | 独立 commit |
| v2.6-5 | 收尾：版本号、设计文档（`DATA_MODEL.md`/`ARCHITECTURE.md` 回执说明）、发布说明草稿、ROADMAP/handoff/INDEX/README、全量门禁、记忆回写 | 收尾 commit |

## 五、关键设计约束

### 5.1 Schema 6 与迁移（D-10）
- `decision_log(id, batch_id, ts, kind, subject, rel_path, before_json, after_json, undone, undo_of, note)` + `idx_decisions_batch` / `idx_decisions_subject`；`kind`：`mark_keep / mark_ignore / mark_pending / ai_dupkeep_adopt / ai_dupkeep_ignore / undo / redo`。
- 5→6：`_ensure_schema` 先查 `meta.schema_version`；需要升级时先 `backup(strict=True)`，再 `BEGIN IMMEDIATE` 单事务完成建表/加列/迁移旧决策/更新 version；失败 rollback 并抛 `MigrationError`（非 `sqlite3.DatabaseError`，不进隔离重建）。
- 旧 `ai_cache(kind='dupkeep_decision')`：
  - v2 payload：当前 `adopted/ignored` 迁一条 `ai_dupkeep_adopt/ignore`；`before_json` 取 `history[-1]`（无则 `{}`）且 `marks_snapshot` 用顶层/历史中的完整标记快照；`after_json` 存 `decision/override_keep_rel/keep_filename/...`；迁完删除旧 key。
  - v1 payload（或 `previous`）：只迁当前状态，无快照则 `before_json.marks_snapshot=None`（之后撤销采用拒绝自动撤销）；迁完删除旧 key。
  - payload 损坏/未知 decision：不迁、保留原 key、记录日志、不阻塞打开。
  - 有效迁移项归入一个新建 `backup=False` 的 `decide` 批次（summary「迁移 v2.4 重复组建议决策」）。
- `clear_ai_cache()` 清空全部 `ai_cache`；`DECISION_KIND` 仅作迁移识别，不再写新决策。

### 5.2 决策账本 API（`core/decisions.py` + `LibraryDB`）
- `record_decision / decision_entries / effective_dupkeep_override / list_active_decisions / list_effective_dupkeep_overrides / apply_mark_decisions_with_log / undo_decision_entry / redo_decision_entry`；SQL 全在 `LibraryDB`。
- 标记决定：`apply_mark_decisions_with_log(batch_id, mark_ids, status)` 单事务读取旧 status/decided_at → 写 `decision_log`（before/after 含 status、decided_at、mark_id、rel_path）→ 更新 `marks`；任一失败整批回滚。控制器一个 `decide` 批次汇总「待处理队列：保留 N 条 / 忽略 M 条」。
- AI 采用/忽略/撤销：各开 `backup=False` 的 `decide` 批次；采用 `before_json` 含旧 `decision/override_keep_rel/keep_filename` 与完整 `marks_snapshot`；`after_json` 含新状态、摘要与重做所需 `marks_rows`；忽略不改 marks；`undo_suggestion` 从账本读当前状态并单事务恢复 marks/状态；幂等重复采用/忽略不写新批次。
- `load_decision` 从账本重建当前视图（decision / override / keep_filename / history / marks_snapshot），`load_overrides` 用 `effective_dupkeep_override`：adopt A → adopt B → undo B 后回到 A；ignore 不改 override；回退后暴露上一条 adopt。
- 撤销校验：对应对象当前状态必须匹配 `after_json`；否则跳过说明；撤销/重做链 append-only（原行 `undone=1`，写 `undo`/`redo` 行，`undo_of` 指向被反向条目）。

### 5.3 回执聚合、撤销与导出（D-11）
- `core/receipts.py`：`ReceiptEntry(source, entry_id, action, label, target, ok, reversible, undone, reason, details)`、`ReceiptBatch(batch_id, kind, started, finished, summary, entries, undoable_count, undone_count)`。
- `list_receipt_batches(db, limit=100, kind=None, undoable_only=False)`：读 `batches`，分别取 `journal` + `decision_log`，**自行聚合**成功/失败/可撤销/已撤销；空批次照常展示；`receipt_detail(db,batch_id)`。
- `build_receipt_undo_plan(db,batch_id,entry_ids=None) -> (journal_plan, decision_plan, skipped)`：`entry_ids` 为空表示整批；支持 `(source, entry_id)` 元组；journal 部分走扩展后的 `journal.build_undo_plan(db,batch_id,entry_ids=...)`；decision 部分逐条校验（当前 status / 最新有效 adopt override / 忽略记录是否最新）并生成计划；合并 skipped 与原因。
- `execute_receipt_undo(db,batch_id,entry_ids=None) -> (ok, fail, skipped, undo_batch_id)`：有 journal 计划 `begin_batch("undo")` 备份；纯决定 `begin_batch("undo", backup=False)`；journal 走 `execute_undo(..., entry_ids=...)`；decision 逐条 `undo_decision_entry`/`redo_decision_entry`（kind='undo' 条目撤销=重做）；写 undo 批次总结。
- `export_receipt(db,batch_id,out_path)`：`.md/.csv/.html`，含批次摘要/文件条目/决定条目/失败/跳过/已撤销状态；自动 `(n)` 防覆盖；CSV `_esc_formula`。
- `journal.build_undo_plan/execute_undo` 增加可选 `entry_ids=None`（空/None 整批行为不变，既有 `test_journal_undo.py` 锁定）；`LibraryDB.undoable_entries(batch_id, entry_ids=None)`。
- `change_report.py`：`BATCH_KIND_LABELS["decide"]="人工决定"`；`batch_stats` 与 `_detail_rows` 计入 `decision_log`（不能只读 journal）；`export_batch_report` 仍返回 `(rows, 实际路径)` 且防覆盖。
- 撤销副作用共享 helper：控制器 `_finish_undo_side_effects(db, original_batch, undo_batch_id, selected_journal_ids=None)`——原批次 `kind=='restore'` 时，仅将本次成功撤销的条目（`ok=1` 且 `undo_of` 命中选中集）补回 restore_map，刷新 `_refresh_restore_enabled`；`on_undo_batch` 与回执中心共用。

### 5.4 回执中心 UI
- `widgets/receipt_center_dialog.py` 纯视图：标题/页眉含当前库名与根路径；主表列 `时间/批次号/类型/摘要/成功/跳过或失败/可撤销/状态`；筛选类型、时间范围（近 7 天/30 天/全部）、仅看可撤销；不设按曲库筛选。
- 明细列 `勾选/序号/动作/对象/结果/原因或跳过说明/是否已撤销`；仅可撤销条目可勾选；不勾选=整批。
- 信号：`undo_requested(int, list)`（元素 `(source, entry_id)`，空列表=整批）、`export_requested(int, str)`、`refresh_requested()`；方法 `set_batches(list)`、`set_detail(batch)`；底部按钮 `撤销所选…/导出回执…/刷新/关闭`；完全撤销的批次禁用撤销。
- 控制器 `on_receipts`：打开/刷新/撤销预览确认/执行 + 共享 helper + 刷新表格标记与还原按钮/导出；只展示当前库。
- 入口：`result_table.btn_receipts`（「整理记录…」）+ `receipts_clicked` 信号 + `MainWindow.on_receipts`；登记 `dev/audit_slots_dynamic.py` 与 `tests/test_slot_refs.py`（含 `ReceiptCenterDialog` 类）。

### 5.5 边界与失败模式
- 旧版程序打开 schema 6：既有高版本库隔离重建规则会改名 db/-wal/-shm `.corrupt-<ts>` 后建空库（状态看似消失）；发布说明与升级提示显著警告，升级后不要用旧版打开，误开可用 `.bak`/`.corrupt-*` 恢复。
- `decide` 批次不备份；文件操作批次仍备份。
- 撤销决定时状态已变/组已变/缺快照 → 跳过并说明，不覆盖新状态。
- 文件被移动/占用 → 复用既有跳过规则。
- 未收尾批次展示「未收尾」；只对 `ok` 且可逆条目生成计划，不自动清理。
- 导出撞名自动 `(n)`；状态库只读时只读展示可用。

## 六、验收标准

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常；`python tests/test_slot_refs.py` 通过。
2. `tests/test_receipts.py`：
   - v5→v6 迁移：迁移前 `.bak` 存在且可恢复；v2/v1 决策迁移、损坏 payload 保留、幂等；`SCHEMA_VERSION==6`；备份失败不迁移/不改 version；迁移事务失败回滚。
   - `decide` 批次 `backup=False` 不改变 `.bak`；文件批次仍备份。
   - `decision_log` append-only；撤销/重做链正确；状态被后续改变时跳过；`effective_dupkeep_override` adopt A→adopt B→undo B 回到 A、ignore 不改 override；撤销采用按快照恢复 marks。
   - 条目级撤销：仅选中条目执行/标记 undone，未选中不动；`restore` 批次条目级撤销只补本次成功条目回 restore_map（整批旧测试保持）。
   - `list_receipt_batches` 合并 journal+decision、筛选与计数；`change_report` 含 `decide` 标签且 `batch_stats` 计入 decision。
   - 导出 `.md/.csv/.html` 不覆盖/返回实际路径/CSV 防公式注入。
3. 修改 `tests/test_marks.py` / `test_dupkeep_decisions.py`：标记决定生成回执且 marks/账本同事务（注入失败整批回滚）；撤销恢复旧 status/decided_at；AI 采用/忽略走账本；`clear_ai_cache` 不误删账本决策。
4. UI 冒烟：回执中心打开/筛选/明细；撤销最近改名批次→文件回原位；撤销单条→只影响该条；撤销 AI 采用→保留项恢复旧值、标记恢复；导出 HTML 自包含可浏览器查看。
5. 不变量：`core/analyzer.py` 零改动；`tracks`/`journal` 表结构未变；`ENGINE_VERSION=1`；`SCHEMA_VERSION=6`；旧库迁移有备份；新增入口已登记巡检与 slot 审计。

## 七、风险与回退

- schema 6 迁移：强制 `.bak`、单事务、失败 `MigrationError` 不隔离重建；旧版降级隔离重建须在发布说明显著警告。
- 账本与现有状态漂移：撤销按 `after_json` 校验，不一致跳过；采用撤销必须 `before_json.marks_snapshot`。
- `decide` 批次误备份：显式 `backup=False`，测试锁 `.bak` 不变。
- 条目级撤销面扩大：共享 helper + restore 映射按选中集过滤，测试锁整批与条目级。
- 回退：开发上按 commit 回退；已升级的 schema 6 库需从 `.bak` 恢复才能给旧版使用。

## 八、落地记录

| 批次 | 提交 | 落地与验证 |
|---|---|---|
| v2.6-0 | `c38742b` | 新建本任务书；DECISIONS D-10～D-12 拍板 A（DEC-023）；ROADMAP / project-memory 登记 |
| v2.6-1 | `fa21dd4` | `core/library_db.py`：`SCHEMA_VERSION=6`、`MigrationError`、`decision_log` + 索引、`open()` 仅 `DatabaseError` 走隔离重建、`backup(strict=True)`、`_upgrade_schema` 单事务 5→6 迁移（旧 `dupkeep_decision` 有效项入 `decide` 批次并删旧键、损坏保留、幂等）、`begin_batch(..., backup=True)`、`undoable_entries(entry_ids)`、`clear_ai_cache()` 清空全部、账本/单事务组合/撤销重做方法；新建 `core/decisions.py`、`tests/test_receipts.py`；`test_manifest` v4→当前迁移 |
| v2.6-2 | `0262655` | `core/dupkeep_decisions.py` 改读账本（`load_decision` 重建 v2 视图、`active_override`/`load_overrides`、adopt/ignore/undo 走 `backup=False` decide 批次、无快照拒绝）；`on_marks` 一个 `decide` 批次 `apply_mark_decisions_batch`；`test_dupkeep_decisions.py` 74/74、`test_marks.py` 34/34 |
| v2.6-3 | `9bb7646` | `core/journal.py` 可选 `entry_ids`；`core/change_report.py` `decide` 标签与 decision 统计/明细；新建 `core/receipts.py`（聚合/筛选/撤销计划与执行/导出）；`app_controllers.py` 修复 `ACTION_UNDO` 导入并抽 `_finish_undo_side_effects`；`tests/test_receipts.py` 63/63 |
| v2.6-4 | `0188f49` | 新建 `widgets/receipt_center_dialog.py`（纯视图：筛选/勾选/撤销/导出信号）；`result_table.py` 加「整理记录…」；`main_window.py` 接线；`app_controllers.on_receipts`（预览确认、执行、共享 helper、刷新）；巡检/slot 登记；`tests/test_receipts_ui.py` 32/32 |
| v2.6-5 | `b9e2dbd` | `APP_VERSION=2.6.0`；新建 `docs/design/RECEIPTS.md`；更新 `DATA_MODEL.md`/`ARCHITECTURE.md`/`STATE_LIBRARY.md`/`MARKS.md`/`AI_ASSIST.md`/ROADMAP/DECISIONS/README/handoff/发布说明草稿；全量门禁 `tests/run_all.py` 33 套件、`dev/audit_slots_dynamic.py` 57 入口、`tests/test_slot_refs.py` 29 类 309 方法；internal 回写 project-memory/INDEX |
| 发版 | `0353919` | 发版物料提交（发布说明填包大小/SHA256、README 切 v2.6.0）；附注 tag `v2.6.0`；PyInstaller 打包 `dist/SonicCheck_v2.6.0_win64.zip`（170,615,223 bytes，SHA256 `d855a033…68f3de05`）并完成 ffmpeg 合成 FLAC 冒烟与 `7z t`；GitHub Release id `492579653`（2026-12-22T11:08:49Z，Latest，Immutable；asset id `921147524`）；AtomGit Pull 镜像 main `0353919`/tag `v2.6.0` 已同步，OpenAPI Release（`release_status=latest`，target `0353919`）与附件（attach id `472883`，直链 HTTP 200、Content-Length 170615223）已上架，临时经典令牌已删除并验证 401 |

**关键不变量复核**：`core/analyzer.py` 零改动；`tracks`/`journal` 表结构未变；`ENGINE_VERSION=1`；`SCHEMA_VERSION=6`；`APP_VERSION=2.6.0`；`decide`/纯决定 `undo` 不备份；`MigrationError` 不继承 `DatabaseError`；已 push / 已打 tag `v2.6.0` / 已发布（GitHub + AtomGit 国内镜像）。