# 回执中心与统一决策账本（v2.6.0）

> 一句话：每一次人工决定与文件操作都写入可回看的批次回执，可按批次/条目撤销并导出。
> 代码位置：`core/receipts.py`（聚合/撤销/导出，Qt-free）、`core/decisions.py`（账本上层封装，Qt-free）、`core/dupkeep_decisions.py`、`widgets/receipt_center_dialog.py`（纯视图）、`app_controllers.py::on_receipts`。
> 相关文档：[DATA_MODEL.md](DATA_MODEL.md)（`decision_log` / schema 6）、[ARCHITECTURE.md](ARCHITECTURE.md)、[MARKS.md](MARKS.md)、[AI_ASSIST.md](AI_ASSIST.md)。

## 1. 统一决策账本 `decision_log`（D-10）

- `SCHEMA_VERSION = 6`，新增 append-only 表 `decision_log`：
  `id, batch_id, ts, kind, subject, rel_path, before_json, after_json, undone, undo_of, note`；
  索引 `idx_decisions_batch(batch_id)`、`idx_decisions_subject(subject)`。
- `kind`：`mark_keep / mark_ignore / mark_pending / ai_dupkeep_adopt / ai_dupkeep_ignore / undo / redo`。
- 人工决定不再存 `ai_cache`：待处理队列标记决定、AI 重复组建议采用/忽略/撤销都写账本；
  `clear_ai_cache()` 清空全部 `ai_cache`（损坏/未知旧决策键仍留在 `ai_cache` 不阻塞）。
- 撤销/重做保持 append-only：撤销写 `undo` 行并把原行 `undone=1`，`undo_of` 指向被反向条目；
  撤销 `undo` 行 = 重做（写 `redo` 行、原决定恢复 `undone=0`）。
- 有效保留项 override 取该组「最新未撤销 `ai_dupkeep_adopt`」的 `after_json.override_keep_rel`；
  `ai_dupkeep_ignore` 不改变 override；adopt A → adopt B → undo B 自动回到 A。

## 2. Schema 5 → 6 迁移（硬门禁）

- `LibraryDB.open()` 先查 `meta.schema_version`；旧库走 `_upgrade_schema(from_version)`。
- `from_version < 6` 先 `backup(strict=True)`：WAL checkpoint 后复制 `.bak` 并校验大小；
  备份失败抛 `MigrationError`，**不**建新表/不改 version/不隔离重建。
- 建表 + 加列 + 旧决策迁移在 `BEGIN IMMEDIATE` 单事务内完成；失败 rollback 并抛
  `MigrationError`（故意不继承 `sqlite3.DatabaseError`，避免流入 `_quarantine_and_rebuild`）。
- 旧 `ai_cache(kind='dupkeep_decision')`：
  - v2 payload（adopted/ignored，含 history/marks_snapshot 校验）迁入账本，`before_json`
    带 `history[-1]` 与顶层 `marks_snapshot`，`after_json` 带当前状态与 `migrated=True`；
  - v1 payload 只迁当前状态，无快照时 `before_json.marks_snapshot=None`（之后撤销采用拒绝）；
  - 损坏/未知 decision 保留旧 key 并记日志，不阻塞打开、不删除；
  - 有效迁移项归入一个 `backup=False` 的 `decide` 批次「迁移 v2.4 重复组建议决策」，迁完删旧键；幂等。
- ⚠️ **旧版程序打开 schema 6 库**：既有高版本库按坏库处理，db/-wal/-shm 改名为
  `.corrupt-<时间戳>` 后重建空库（状态看似消失）。升级后不要用旧版打开同一曲库；
  误开可从 `.bak` 或 `.corrupt-*` 恢复。发布说明必须显著警告。

## 3. 决定自动入账（事务边界）

- `begin_batch(kind, summary="", backup=True)`：文件操作批次保持默认 `backup=True`；
  `decide` / 纯决定 `undo` 批次显式 `backup=False`，不复制整库/不改 `.bak`。
- 标记决定：一个 `decide` 批次 + `LibraryDB.apply_mark_decisions_with_log`（单连接单事务：
  写账本 + 更新 marks；任一失败整批回滚）；`apply_mark_decisions_batch` 支持混合 keep/ignored。
- AI 重复组：`adopt_suggestion / ignore_suggestion / undo_suggestion` 各开 `backup=False` decide 批次；
  采用单事务替换 marks + 写 `ai_dupkeep_adopt`（before 含完整 marks_snapshot，after 含重做所需
  `marks_rows`）；忽略只写决策不改 marks；`dupkeep_decisions.load_decision/active_override/load_overrides`
  改为从账本重建兼容 v2 字段视图。
- 旧的 `apply_dupkeep_adopt/save_dupkeep_decision/...` 方法保留作底层兼容，不再被上层使用。

## 4. 回执聚合与撤销（D-11）

- `core/receipts.py`：
  - `ReceiptEntry(source, entry_id, action, label, target, ok, reversible, undone, reason, details)`；
  - `ReceiptBatch(batch_id, kind, started, finished, summary, entries, undoable_count, undone_count)`；
  - `receipt_detail(db, batch_id)`：合并 `journal` + `decision_log`，自算成功/失败/可撤销/已撤销；
  - `list_receipt_batches(db, limit=100, kind=None, undoable_only=False)`：批次倒序；
  - `build_receipt_undo_plan(db, batch_id, entry_ids=None) -> (journal_plan, decision_plan, skipped)`；
  - `execute_receipt_undo(db, batch_id, entry_ids=None) -> (ok, fail, skipped, undo_batch_id)`；
  - `export_receipt(db, batch_id, out_path)`：按后缀 `.md/.csv/.html` 导出，撞名自动 `(n)` 不覆盖，
    CSV 走 `_esc_formula` 防公式注入，HTML 单文件自包含无外链。
- 条目级撤销：`entry_ids` 为 `(source, entry_id)` 列表；为空/None = 整批。
  `journal.build_undo_plan/execute_undo` 增可选 `entry_ids`（旧调用整批行为不变），
  `LibraryDB.undoable_entries(batch_id, entry_ids=None)` 可选过滤。
- 决定撤销：逐条调用 `LibraryDB.decision_undo_check` 校验当前状态（mark status / 有效 adopt override 等），
  不一致/缺快照/条目不存 → skipped 并给原因；`kind='undo'` 条目撤销 = `redo_decision_entry`，其余 = `undo_decision_entry`。
- 批次备份：`journal_plan` 非空时 `begin_batch("undo")` 触发备份；纯决定撤销 `backup=False`。
- 共享副作用 helper：`FileOpsController._finish_undo_side_effects(db, original_batch, undo_batch_id, selected_journal_ids=None)`：
  原批次 `kind=='restore'` 时只把 `ok=1`、`action='undo'` 且 `undo_of` 命中选中集的条目补回
  `record_restore_map`，随后刷新 `_refresh_restore_enabled()`；`on_undo_batch` 与回执中心共用。
- `change_report.py`：`BATCH_KIND_LABELS['decide']='人工决定'`；`batch_stats` / `_detail_rows`
  计入 `decision_log`；旧「导出变更报告」对 decide 批次不再为空。

## 5. 回执中心 UI

- 入口：结果表工具栏「整理记录…」（`btn_receipts` → `receipts_clicked` → `MainWindow.on_receipts`）。
- `ReceiptCenterDialog`（模态 1100×680，纯视图）：页眉显示当前曲库名与根路径；
  主表列 `时间/批次号/类型/摘要/成功/跳过或失败/可撤销/状态`；筛选类型、近 7 天/30 天/全部、仅看可撤销；
  明细列 `勾选/序号/动作/对象/结果/原因或跳过说明/是否已撤销`；仅 `ok && reversible && !undone`
  可勾选；不勾选 = 整批；完全撤销/无可撤销批次禁用「撤销所选…」。
- 信号：`undo_requested(int, list)`（空列表=整批）、`export_requested(int, str)`、`refresh_requested()`；
  方法：`set_batches(list)`、`set_detail(batch)`。
- 控制器 `on_receipts`：只展示当前库；预览确认（数量、跳过原因、不连锁后续批次/绝不覆盖）；
  执行后走共享 helper、刷新结果表标记（`db.list_marks` 重建，不重算快照）、刷新还原按钮与对话框数据；
  导出日志记录实际落盘路径（撞名 `(n)` 以实际为准）。

## 6. 边界与验证

- 未收尾批次展示「未收尾」；失败/不可逆条目不可勾选、不生成计划；空批次照常展示。
- 旧版降级隔离重建警告见 §2；`decide` 不备份；撤销冲突一律跳过说明（宁漏勿错）。
- 验证：`tests/test_receipts.py`（schema/迁移/事务/账本/聚合/条目级撤销/restore helper/导出）、
  `tests/test_receipts_ui.py`（纯视图+主窗口接线+改名批次/ AI 采用撤销+HTML 导出）、
  `tests/test_dupkeep_decisions.py`、`tests/test_marks.py`、`tests/test_journal_undo.py`；
  全量 `tests/run_all.py`、`dev/audit_slots_dynamic.py`、`tests/test_slot_refs.py`。