# 曲库状态库：增量扫描与变更日志（批 0）

> 一句话：给工具装上「记忆」——已分析的文件不再重算，每次文件操作都留痕且可撤销。
> 代码位置：`core/library_db.py`、`core/incremental.py`、`core/journal.py`、
> `core/change_report.py`；接线在 `threads/`、`app_controllers.py`、`main.py`。
> 表结构见 [DATA_MODEL.md](DATA_MODEL.md)。

## 一、目标与非目标

**目标**

- 二次扫描只分析新文件（万首库从小时级降到秒级）；
- 每次文件操作（改名 / 去重 / 还原 / 歌单 / 解锁）都留痕，可按批次撤销；
- 每批可导出变更报告；
- 库随曲库走，换盘符 / 换机器后记忆还在。

**非目标**

- 不做真删除（撤销与还原都只移动文件）；
- 不做跨曲库的状态合并；
- 不改动判定口径（缓存里存的是 `analyze_file()` 的输出快照）。

## 二、增量判定

### 判定顺序（先便宜后昂贵，宁可多算不可错用）

`core/incremental.decide(path, cached, engine_version, analyze_seconds)`
返回 `(decision, why, patch)`：

| 顺序 | 条件 | 结果 |
|---|---|---|
| 1 | 无缓存 | 分析 |
| 2 | `engine_version` 变了 | 分析（口径变了，旧结论不能冒充） |
| 3 | `analyze_seconds` 变了 | 分析（参数变了） |
| 4 | 文件大小变了 | 分析 |
| 5 | 大小与 mtime 都一致（容差 `1e-6`） | **复用**（零 IO） |
| 6 | 大小一致但 mtime 变了 | 算 `quick_hash` 二次确认 |

`quick_hash`（`core/incremental.quick_hash`）：前 **1MB** + 文件大小的 blake2b。
一致 → 复用并回写新 mtime（下载器/同步工具常无谓地改 mtime）；不一致 → 分析。

### 两个精度陷阱（都踩过）

- **mtime 精度**：必须保留微秒（`round(st_mtime, 6)`、容差 `1e-6`）。
  早先 round 到毫秒 + 容差 1ms，会把「同一毫秒内改写且大小不变」的文件
  误判为命中（P-019）。**写入侧**（`scan_worker.py`、`main.py`）必须与判定侧同精度，
  否则每条记录都白走一次哈希。
- **测试**：`tests/test_incremental.py` 里涉及 mtime 的用例**必须显式 `os.utime`**，
  不得依赖「刚写入的文件 mtime 会变」——文件系统时间戳粒度会让用例概率性失败。

### 缓存命中后

`item_from_cache(abs_path, row)` 从 `tracks` 行重建 `ResultItem`，与新分析出的行
**完全同构**（含 `detail` / `spectrum` / `fake_reasons`），下游（表格、详情、报告、
去重、改名）无需知道它来自缓存。

- 缺 `spectrum` 的历史记录 → 补一条零线（256 点 float32），保证下游解码不崩；
- `metrics` JSON 损坏 → 退化为空 `detail`，不抛错。

`cache_kwargs(result)` 反向把 `analyze_file()` 的结果拆成入库字段
（`metrics` 去掉 `spectrum`，BINARY 单独存）。

### 接线

```
_on_files_enumerated → _lookup_cache(files)   # 主线程批量查库（不逐个查）
    → 命中项 touch_track（若 mtime 变了）
    → ScanManager.start(files, threads, seconds, cache={path: row})
        → ScanWorker(cached_row=row) → 命中则零 ffmpeg 直接发结果
on_file_done → 新分析结果 upsert_track（from_cache 的不写，省 IO）
on_scan_finished → end_batch + 日志「缓存命中 N 首」
```

**为什么在主线程批量查而不是让 worker 查**：SQLite 连接不跨线程，
主线程一次查完最简单，也避免 N 个线程各自开连接。

## 三、变更日志与撤销

### 记账

`core/journal.record_ops(db, batch_id, action, results)` 把
`execute_ops()` 的 `[(op, ok, error)]` 逐条落 `journal`：

- `action`：`rename` / `tag_rename` / `move` / `restore` / `copy` / `unlock`；
- `reversible` 默认按动作判断——`copy`（安全模式改名、歌单复制）与 `unlock`
  产出的是副本，标 `reversible=0`，撤销计划跳过、报告标「需人工处理」；
- 成功的可逆动作会 `sync_track_key()` 同步缓存键。

**缓存键同步的边界**（`_in_scan_scope`）：只在两侧都在扫描范围内（曲库内且不在
`_待清除/`）时同步。原因是：`_待清除/` 不参与扫描，保留原路径记录反而让
「还原后仍命中缓存」成立。

### 撤销

```
last_undoable_batch()                    # 最近一个仍有未撤销可逆条目的批次
  → build_undo_plan(db, batch_id)        # 按 id 倒序生成反向操作
      · dst 不存在 → 跳过「文件已不在记录位置」
      · src 已存在 → 跳过「原位置已被占用」
      · 记录缺路径 → 跳过
  → 用户确认（预览条数 + 冲突说明）
  → execute_undo(db, batch_id, undo_batch_id)
      · os.rename(dst → src)，建缺失目录
      · 写 action='undo'、undo_of=<原 id> 的新条目
      · 原条 undone=1
      · sync_track_key 同步缓存键
```

**不变式**

- 只追加，不删记录 —— 审计链完整；
- 「撤销的撤销」= 重做（undo 批次本身也可撤销）；
- **绝不覆盖、绝不删除**任何文件：冲突一律跳过并说明原因；
- 撤销「还原清除」批次后，要把映射补回 `.restore_map.json`
  （`app_controllers.on_undo_batch` 里处理），否则「还原清除」会认为文件不存在。

### 批次类型

`scan` / `rename` / `tag_rename` / `dedupe` / `quarantine` / `restore` /
`playlist` / `unlock` / `undo`（中文名见 `core/change_report.BATCH_KIND_LABELS`）。

## 四、变更报告

`core/change_report.export_batch_report(db, batch_id, out_path) -> (rows, real_path)`

- 扩展名决定格式：`.md` / `.csv` / `.html`（其余按 `.md`）；
- HTML 单文件自包含、无外链；CSV 走 `_esc_formula` 防公式注入；
- 报告如实呈现三类条目：成功、失败、已撤销；不可逆动作标「需人工处理」；
- **撞名不覆盖**：自动加 `(n)` 序号，**返回实际写入路径**（调用方须以返回值为准）。

## 五、边界与失败模式

| 情况 | 行为 |
|---|---|
| 状态库不可用（只读介质 / 建库失败） | 退化为「无记忆模式」：功能照常，不写缓存不记账，日志提示 |
| 库损坏 | 隔离留存 + 重建（丢的只是记忆） |
| 分析期间文件被改 | 缓存键取**分析前**的 stat，不会把新大小配到旧结论上 |
| 单条操作失败 | 不中断整批，失败条目 `ok=0` + `error` 入 journal |
| 撤销时目标已被占用 | 跳过 + 保留条目，不覆盖 |
| CLI 与 GUI 口径 | 共用同一套缓存与判定；`--fresh` 强制全量重算 |

## 六、改动指引

| 我要改… | 注意 |
|---|---|
| 判定口径 / 分析参数语义 | 递增 `core/analyzer.ENGINE_VERSION`（否则旧缓存冒充新口径） |
| 缓存命中规则 | `core/incremental.decide` + 补 `tests/test_incremental.py` 分支用例 |
| 新增文件操作链 | 在 `app_controllers` 里包一层 `self._begin/_record/_end`，走 `record_ops` |
| 新增批次类型 | `core/change_report.BATCH_KIND_LABELS` 加中文名 |
| 撤销语义 | `core/journal.py`；**任何改动都要先问「会不会覆盖/删除文件」** |
| 报告格式 | `core/change_report.py`，保持「撞名不覆盖 + 返回实际路径」 |
| 重复保留决策 / marks 协调（v2.4；v2.6 迁账本） | `core/dupkeep_decisions.py` 从 `decision_log` 重建视图；组合写入只走 `LibraryDB` 单连接单事务方法，改完跑 `tests/test_dupkeep_decisions.py` |
| 决策账本 / 回执中心 / 回执导出（v2.6） | [RECEIPTS.md](RECEIPTS.md)；`core/decisions.py` / `core/receipts.py` 不写 SQL；schema 6 迁移前强制 `.bak` |

## 七、验证方式

```bash
python tests/test_library_db.py     # 27 项：建库、批次、journal、损坏自愈、WAL
python tests/test_incremental.py    # 19 项：decide 五分支、哈希、往返
python tests/test_journal_undo.py   # 20 项：记账、撤销、重做、冲突跳过、报告
python tests/test_dupkeep_decisions.py  # 74 项：决策 v2 / 账本单事务原子性 / 快照恢复 / read_track（v2.4/v2.6）
python tests/test_receipts.py       # 63 项：schema 6 迁移/强制备份/账本/回执聚合/条目级撤销/导出（v2.6）
```

端到端（需 ffmpeg）：对同一目录跑两次 `python main.py --scan <dir>`，
第二次应输出「缓存命中 N 首（未重跑分析）」且 CSV 与首次一致。

## 八、相关决策

- DEC-013（状态库随曲库走、AI 首批能力、实施顺序）
- DEC-001（判定口径冻结 → `ENGINE_VERSION` 的由来）
- DEC-004 / DEC-005（预览确认、隔离区可还原 → 撤销设计的基础）
- DEC-019（v2.4 决策落点：SCHEMA 仍 5，`ai_cache(kind='dupkeep_decision')` 暂存；决策路径不建批次/不备份）

## 九、v2.4.0 决策事务与只读扩展（`SCHEMA_VERSION` 仍 5）

- **只读单曲 `LibraryDB.read_track(root, rel_path)`**：只读 URI 连接；库不存在、记录不存在或
  `rel_path` 为空均返回 `None`，**绝不创建目录/库**；损坏按 `sqlite3.Error` 抛出由调用方提示。
- **`clear_ai_cache(include_decisions=False)`**：默认 `DELETE ... WHERE kind <> 'dupkeep_decision'`
  保留人工决策；只有显式 `include_decisions=True` 才全清。
- **单事务组合方法**：采用 = 替换该组重复标记 + upsert 决策行（`apply_dupkeep_adopt`）；
  忽略 = 只 upsert 决策行（`save_dupkeep_decision`）；撤销 = 可选恢复 marks 快照 + upsert 决策行
  （`undo_dupkeep_decision`）。三者都在 `LibraryDB` 内用**同一连接、单个 `with self.conn:`**
  直接执行 SQL；内部 `_*_conn` helper 不自行提交，便于注入异常测试回滚。
- **标记按组清理/恢复**：`list_marks_by_group(group_key, kind="duplicate", rel_paths)` 同时并入
  成员旧组残留；`replace_duplicate_marks` 先删 `group_key`/scope 行再插新行；
  `restore_marks_snapshot` 恢复 `status/created/decided_at` 原字段。
- **禁止**：决策路径不调用 `begin_batch()` / `backup()` / `upsert_mark()` / `set_mark_status()` /
  `set_ai_cache()` 等会各自提交的方法，不产生批次与 `.bak`。
- 验证：`python tests/test_dupkeep_decisions.py`（74 项，含回滚、只读失败、零副作用）。该节为 v2.4 历史实现；
  v2.6.0 起决策迁入 `decision_log`（schema 6），`clear_ai_cache()` 清空全部缓存，事务与撤销语义见下节。

## 十、v2.6.0 决策账本与回执（`SCHEMA_VERSION = 6`）

- 新增 append-only `decision_log` 表（schema 6）；5→6 升级前 `backup(strict=True)`，失败/迁移失败抛
  `MigrationError`（不继承 `DatabaseError`，不隔离重建）；单事务建表/迁移旧 `dupkeep_decision`/更新 version；
  有效的 v2/v1 旧决策迁入一个 `backup=False` 的 `decide` 批次并删旧键，损坏/未知保留记日志，幂等。
- `begin_batch(kind, summary="", backup=True)`：`decide`/纯决定 `undo` 传 `backup=False`；文件批次仍备份。
- 组合事务：`apply_mark_decisions_with_log` / `apply_mark_decisions_batch` / `apply_dupkeep_adopt_with_log` /
  `apply_dupkeep_ignore_with_log` / `undo_decision_entry` / `redo_decision_entry` 全部单连接单事务；
  `decision_undo_check` / `decision_redo_check` 校验当前状态，冲突跳过说明。
- `clear_ai_cache()` 清空全部 `ai_cache`；`dupkeep_decisions.load_decision/active_override/load_overrides`
  改读账本（adopt A→B→undo 回 A；ignore 不改 override）。
- 撤销副作用共享 helper `_finish_undo_side_effects`：原批 `restore` 只把本次成功且命中选中集的条目补回
  `restore_map`，刷新 `_refresh_restore_enabled`；全量细节见 [RECEIPTS.md](RECEIPTS.md)。
