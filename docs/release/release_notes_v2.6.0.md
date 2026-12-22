# SonicCheck v2.6.0 发布说明（回执版）

> 状态：**已发布（2026-12-22，GitHub Release 主发布；AtomGit 国内镜像代码/标签已同步，Release 与附件已上架）**。
> 本版主题：**「回执版」**——每一次决定都有回执、可回看、可撤销。
> **不变量**：判定口径未变（`core/analyzer.py` 零改动，`ENGINE_VERSION` 仍为 1）；`tracks` / `journal` 表结构未变；
> 一个曲库一个 `library.db`，绝不合并。**状态库 schema 升级为 6**（新增 `decision_log` 表），旧库首次打开自动迁移。

---

## ⚠️ 升级前必读：schema 6 与降级警告

- v2.6.0 首次打开旧库（schema 5 及以下）会**自动迁移到 schema 6**：迁移前先 `WAL checkpoint` 并复制一份
  `library.db.bak`（`backup(strict=True)`，校验大小），再在**单事务**内建 `decision_log` 表/索引、迁移旧决策、更新版本号；
  备份或迁移失败抛 `MigrationError`，回滚并保留原库与 `.bak`，**不会**把半迁移库当坏库隔离重建。
- **升级后不要再用旧版（≤ v2.5.1）程序打开同一个曲库**：旧版不认识 schema 6，会按既有「高版本库」规则把
  `library.db` / `-wal` / `-shm` 改名成 `.corrupt-<时间戳>` 后建一个空库，界面状态看起来像「全部消失」。
  如误开：关闭程序，把 `.corrupt-<ts>` 文件改回 `library.db`（或从同目录 `library.db.bak` 恢复）再用 v2.6.0 打开。
- 建议升级前自行保留一份 `<曲库根>/.soniccheck/library.db` 备份。
- 旧 `ai_cache(kind='dupkeep_decision')` 中有效的 v2/v1 重复组决策会在迁移时归入一个「迁移 v2.4 重复组建议决策」
  的人工决定批次并删除旧缓存键；损坏或未知 payload 保留旧键并记日志，不阻塞升级；重复打开幂等。

## 🧾 统一决策账本 `decision_log`（v2.6-1 / v2.6-2）

- `SCHEMA_VERSION = 6`：新增 append-only 表 `decision_log`（`id, batch_id, ts, kind, subject, rel_path,
  before_json, after_json, undone, undo_of, note`）及 `idx_decisions_batch` / `idx_decisions_subject` 索引。
- **人工决定全部入账**：待处理队列「保留 / 忽略」走一个 `decide` 批次（`backup=False`）+ 单事务
  `apply_mark_decisions_batch`（写账本并更新 marks，失败整批回滚）；AI 重复组建议「采用 / 忽略 / 撤销」
  通过 `core/dupkeep_decisions.py` 改读账本并在 `backup=False` 的 `decide` 批次内单事务落账。
- 撤销 = 写反向决定行（`before_json`/`after_json` 互换、原行 `undone=1, undo_of=撤销行 id`）；
  撤销撤销行 = 重做。`effective_dupkeep_override` 支持 adopt A → adopt B → 撤销 B 回到 A，忽略不覆盖保留项。
- 撤销采用 AI 建议按 `before_json.marks_snapshot` 恢复原 `keep/ignored/pending` 与 `decided_at`；
  账本决策缺少快照时拒绝撤销并提示「缺少标记快照，拒绝撤销；请重新运行建议」。
- `clear_ai_cache()` 在 v2.6.0 恢复为清空全部 AI 缓存（人工决策已不在缓存表中，不再需要特殊保留）。
- `begin_batch(kind, summary="", backup=True)`：文件操作批次仍默认备份；`decide` 与纯决定 `undo` 显式
  `backup=False`，不产生 `.bak`。

## 🗂️ 回执中心「整理记录…」（v2.6-3 / v2.6-4）

- 结果表第二排新增「**整理记录…**」按钮 → `ReceiptCenterDialog`（模态，标题「整理记录（回执中心）」，仅当前曲库）。
- 批次主表 8 列：时间 / 批次号 / 类型 / 摘要 / 成功 / 跳过或失败 / 可撤销 / 状态；聚合 `batches` + `journal` +
  `decision_log`，新增批次类型标签「人工决定」（`decide`）。
- 筛选：类型（全部 + 实际出现的批次类型）、时间（全部 / 近 7 天 / 近 30 天）、仅看可撤销；批次列表倒序。
- 状态：未收尾批次显示「未收尾」；无剩余可撤销且已有撤销记录显示「已撤销」；其余「已收尾」。
- 明细表 7 列：勾选 / 序号 / 动作 / 对象 / 结果 / 原因或跳过说明 / 是否已撤销；
  仅 `ok` 且可逆且未撤销的条目可勾选，其余展示为不可勾选；**不勾选任何条目 = 整批撤销**。
- 撤销前中文预览确认（默认「否」）：列出撤销范围、文件 X 条、决定 Y 条、跳过原因摘要；明示
  「不覆盖」「不自动连锁后续批次」；执行后刷新明细/主表/主窗口标记与还原按钮状态，并写日志。

## ↩️ 批次级 + 条目级撤销（v2.6-3）

- `core/journal.py`：`build_undo_plan(db, batch_id, entry_ids=None)` 与
  `execute_undo(db, batch_id, undo_batch_id, entry_ids=None)` 增加可选条目过滤；空/None 保持整批行为。
- 新增 `core/receipts.py`（Qt-free、不手写 SQL）：
  - `list_receipt_batches(db, limit=100, kind=None, undoable_only=False)` / `receipt_detail(db, batch_id)`；
  - `build_receipt_undo_plan(db, batch_id, entry_ids=None)`：文件条目按倒序生成计划，决定条目用
    `decision_undo_check` 校验当前状态；冲突/缺快照/状态已变统一进入 skipped 并带原因；
  - `execute_receipt_undo`：有文件计划时 `begin_batch("undo")` 备份后执行；纯决定撤销不备份；
    撤销「撤销决定」行等价重做；无可撤销项不建批次；
  - 原批次为「还原清除（restore）」时，通过控制器共享 helper `_finish_undo_side_effects` 仅把本次成功且
    命中选中集的条目补回还原清单并刷新「还原清除」按钮（整批与条目级均正确）。
- `core/change_report.py`：批次类型加「人工决定」，`batch_stats` 计入 `decision_log`，明细表追加决定行。

## 📤 回执导出（v2.6-3）

- 回执中心「导出…」支持 Markdown / CSV / HTML，默认文件名
  `SonicCheck回执_批次{批次号}_{YYYYmmdd_HHMM}.md`（位于当前曲库根）。
- 撞名自动追加 ` (n)` 不覆盖，返回实际保存路径；CSV 单元格防公式注入（`= + - @` 前缀转义）；
  HTML 单文件自包含样式、无外链；批次不存在抛 `ValueError`。

## 🧹 其他

- 版本号：`APP_VERSION = "2.6.0"`。
- 设计文档：新增 [docs/design/RECEIPTS.md](../design/RECEIPTS.md)；更新 `DATA_MODEL.md`（schema 6、`decision_log`、迁移与备份规则）、
  `ARCHITECTURE.md`、`STATE_LIBRARY.md`、`MARKS.md`、`AI_ASSIST.md`、`docs/tasks/ROADMAP_v2.4-v3.0.md`、
  `DECISIONS_v2.4-v3.0.md`、`TASK_批9_v2.6回执版.md`、`README.md`、`docs/handoff/INDEX.md`。
- 新增测试：`tests/test_receipts.py`（63 项：schema 6 迁移/强制备份/单事务/账本/回执聚合/条目级撤销/导出）、
  `tests/test_receipts_ui.py`（32 项：回执中心视图/接线/经回执中心撤销文件与 AI 决定/导出）；
  更新 `tests/test_dupkeep_decisions.py`（74 项）、`tests/test_marks.py`（34 项）、`tests/test_manifest.py`；
  登记 `tests/test_slot_refs.py`（`ReceiptCenterDialog`，29 类 309 方法）与 `dev/audit_slots_dynamic.py`（57 入口）。
- 门禁（收尾时执行）：`tests/run_all.py` 33 套件、`dev/audit_slots_dynamic.py` 57 入口、`tests/test_slot_refs.py` 全部通过。

## 📦 升级说明

- 首次用 v2.6.0 打开旧曲库会自动迁移到 schema 6 并生成 `library.db.bak`；多曲库需各自首次打开迁移。
- 判定口径未变（`ENGINE_VERSION=1`），无需重新分析；分析缓存继续命中。
- 文件操作仍默认备份 `.bak`；人工决定（`decide`）与纯决定撤销不额外备份。
- 本版不新增第三方运行依赖；不包含多步整理任务单 / 流水线（另立后续版本）。

## ⚠️ 已知问题与边界（如实列出）

- **旧版降级**：旧版程序打开 schema 6 库会隔离重建（见上方升级前必读），只能从 `.bak` / `.corrupt-*` 恢复；
- 回执中心仅管理**当前曲库**；跨库操作按所属曲库分别记账，不会合并显示；
- 撤销不自动连锁后续批次：若某条目已被后续批次改变，校验不一致会跳过并说明；
- 未收尾批次（异常中断遗留）在回执中心显示「未收尾」，仅对 `ok` 且可逆的条目生效；
- 状态库只读时仅支持只读查看，迁移/撤销/导出写入会失败并提示；
- 回执导出为当前库往返读写，撞名自动 `(n)` 不覆盖；
- 本地打包与冒烟（2026-12-22）已完成：PyInstaller 构建成功，FFmpeg 合成 12 秒 FLAC 冒烟退出码 0、CSV 一行正确；7z 压缩包 `7z t` 通过。
- GitHub Release 与 AtomGit 国内镜像 Release 均已上架同名同 SHA256 附件：GitHub asset id `921147524`（state=uploaded，size/digest 一致）；AtomGit attach id `472883`（type=attach，size/digest 一致，直链 HTTP 200、Content-Length 170615223）；AtomGit 镜像 main `0353919`、tag `v2.6.0` → `0353919` 已核对。

## 📥 下载

| 文件 | 说明 |
|---|---|
| **SonicCheck_v2.6.0_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置（170,615,223 bytes；SHA256 `d855a0338e1049751ac67a48d14e4d0d8a6b3f62b3f08b225ac0c24b68f3de05`） |

> 完整更新历史见各版 `docs/release/release_notes_*.md`；上一已发布版本 [v2.5.1 补档版](release_notes_v2.5.1.md)。