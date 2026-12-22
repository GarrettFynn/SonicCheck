# 数据模型（SQLite 状态库）

> 一句话：一张 `library.db` 承载「分析缓存 / 变更历史 / 人工决定 / AI 结论」四类状态，
> 库随曲库走，迁移只增不改。
> 代码位置：`core/library_db.py`（唯一入口，禁止旁路写库）。

## 一、目标与非目标

**目标**

- 二次扫描只分析新文件（缓存）；
- 每次文件操作留痕，可按批次撤销；
- 人工决定与 AI 结论持久化，跨会话不丢；
- 换盘符、换机器后库仍然有效。

**非目标**

- 不存音频内容、不存完整频谱曲线以外的原始数据；
- 不做多库合并 / 冲突解决（一个曲库一个库）。

## 二、库位置与连接

```
<曲库根>/.soniccheck/library.db        # 主库（WAL 模式）
<曲库根>/.soniccheck/library.db-wal    # WAL 日志（close 时 checkpoint(TRUNCATE)）
<曲库根>/.soniccheck/library.db.bak    # 每批开始前留一份备份
<曲库根>/.soniccheck/library.db.corrupt-<时间戳>   # 坏库隔离留存
<曲库根>/.soniccheck/tag_backups/batch_<id>/<相对路径>  # 写标签前的原件备份（v2.2.0 A1）
<曲库根>/.soniccheck/sentinel_snapshot.json           # 新歌哨兵已见快照（v2.2.0 B）
<曲库根>/.soniccheck/config/                          # 便携模式配置（v2.3.0 C）
├── portable.json                                  # 便携 marker（version/root）
├── settings.ini                                   # QSettings（IniFormat）
├── ai_config.json                                 # AI 配置（key 仍走 DPAPI；config_version=2）
├── credential_vault.json                          # v3.0 便携凭据保险箱（可选口令加密 AI Key，JSON v1）
└── libraries.json                                 # 多曲库注册表（独立 JSON，不进 library.db）

~/.soniccheck/ai_config.json                         # 本机 AI 配置（非便携时生效）
~/.soniccheck/libraries.json                         # 本机多曲库注册表（非便携时生效）
~/.soniccheck/portable_root.txt                      # 便携指针（本机唯一残留；拔盘失效自动退回）
~/.soniccheck/settings.ini                           # 便携时的 QSettings 目标（非便携走注册表）
```

> 多曲库注册表与便携配置目录见 [MULTI_LIBRARY.md](MULTI_LIBRARY.md)；保险箱 JSON 见 [PORTABLE_VAULT.md](PORTABLE_VAULT.md)；
> 它们是独立 JSON/INI 文件，不占状态库表。
> 当前 `SCHEMA_VERSION = 6`（v2.6.0 新增 `decision_log` 决策账本；v3.0.0 不升 schema，详见 [RECEIPTS.md](RECEIPTS.md)）。

- **WAL + `synchronous=NORMAL`**：扫描时逐条 upsert 也要够快；崩溃最多丢最后几条
  缓存记录（可重算），不影响判定口径。
- **路径约定**：`tracks.rel_path` 存**相对曲库根**的 POSIX 路径（换盘符仍有效）；
  `journal.src/dst` 存**绝对路径**（撤销是当下操作，且安全模式产出在曲库外）。
- **连接不跨线程**：后台 worker 需要读库时自己开只读连接，**写库只在主线程**。

## 三、表结构

### `meta` —— 库元信息

| 字段 | 类型 | 说明 |
|---|---|---|
| `key` | TEXT PK | 目前只有 `schema_version` |
| `value` | TEXT | 版本号字符串 |

### `tracks` —— 分析结果缓存（每文件一行）

| 字段 | 类型 | 说明 |
|---|---|---|
| `rel_path` | TEXT PK | 相对曲库根的 POSIX 路径 |
| `size` | INTEGER | 缓存键：文件大小 |
| `mtime` | REAL | 缓存键：修改时间（**微秒精度**，round 6 位） |
| `quick_hash` | TEXT | 前 1MB + 大小的 blake2b（mtime 变而大小未变时二次确认） |
| `engine_version` | INTEGER | 缓存键：判定口径版本（`core/analyzer.ENGINE_VERSION`） |
| `analyze_seconds` | INTEGER | 缓存键：分析时长设置 |
| `is_fake` | INTEGER | 是否假无损 |
| `insufficient` | INTEGER | 数据不足（静音/过短），未参与判定 |
| `score` | REAL | 六维评分 |
| `fake_reasons` | TEXT | JSON 数组 |
| `metrics` | TEXT | JSON：`analyze_file()` 的结果（**不含** spectrum） |
| `spectrum` | BLOB | 256 点 float32 频谱概要（详情/报告用） |
| `first_seen` / `last_checked` | TEXT | 时间戳字符串 |
| `fingerprint` | BLOB | 声纹缓存（批 1c） |
| `fp_size` / `fp_mtime` / `fp_version` | INTEGER/REAL/INTEGER | 指纹的**独立**版本判据 |
| `content_hash` | TEXT | **全文件** blake2b（批 3 传输清单用，带 `blake2b:` 前缀） |
| `hash_size` / `hash_mtime` / `hash_algo` | INTEGER/REAL/TEXT | 内容 hash 的**独立**版本判据 |

> **为什么指纹要单独记 size/mtime**：`tracks.mtime` 会被 `touch_track()` 刷新
> （哈希二次确认命中时），不能拿它当「指纹对应哪个文件版本」的判据。
> 内容 hash 同理（批 3）：`hash_size / hash_mtime / hash_algo` 三者都对上
> 才复用缓存里的 hash，否则现算全文件 blake2b。

### `batches` —— 批次（一次整理会话）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK AUTOINCREMENT | 批次号（撤销与报告都以批为单位） |
| `kind` | TEXT | `scan` / `rename` / `tag_rename` / `tag_write` / `organize` / `dedupe` / `quarantine` / `restore` / `playlist` / `unlock` / `decide`（v2.6.0，人工决定）/ `undo` |
| `started` / `finished` | TEXT | `finished` 为空 = 未收尾（异常中断） |
| `summary` | TEXT | 人类可读摘要（报告与批次选择器展示） |

> `begin_batch(kind, summary="", backup=True)`：文件操作批次保持默认备份；`decide` 与纯决定 `undo` 批次显式传 `backup=False`，不复制整库/不改 `.bak`。`decide` 批次回执条目在 `decision_log`，文件批次条目在 `journal`。

### `journal` —— 变更日志（**只追加**）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK AUTOINCREMENT | |
| `batch_id` | INTEGER | 所属批次 |
| `ts` | TEXT | 时间戳 |
| `action` | TEXT | `rename` / `tag_rename` / `tag_write` / `organize` / `move` / `restore` / `copy` / `unlock` / `undo` |
| `src` / `dst` | TEXT | 绝对路径（undo 条目里 src/dst 是反向的；`tag_write` 条目 src=原文件、dst=写前备份路径） |
| `reason` | TEXT | 人类可读原因（如「去重组（保留: x.flac）[audio]」） |
| `ok` | INTEGER | 成功与否 |
| `error` | TEXT | 失败原因 |
| `reversible` | INTEGER | 能否自动撤销（复制/解锁产出为 0） |
| `undone` | INTEGER | 是否已被撤销 |
| `undo_of` | INTEGER | 指向被撤销的原条目 id（undo 条目才有） |

索引：`idx_journal_batch(batch_id)`

**不变式**

- 撤销**不删记录**：写一条 `action='undo'`、`undo_of=<原 id>` 的新条目，并把原条
  `undone=1`；
- 因此「撤销的撤销」自然就是**重做**（撤销 undo 批次 = 把文件再移回去）；
- `reversible=0` 的条目（安全模式复制、歌单复制、解锁产出）如实记账但撤销计划跳过，
  报告里标「需人工处理」；
- `tag_write` 条目的 `reason` 末尾带 `post_sha256=<hex>`，撤销前校验当前文件仍等于该
  hash（用户之后又改动过则跳过，不覆盖新内容）；`tag_write` 写入失败时 `reversible=0`。
- v2.6.0 未改 `journal` 表结构；`journal.build_undo_plan/execute_undo` 新增可选 `entry_ids`
  支持批次内条目级撤销（空/None 保持整批旧行为），`LibraryDB.undoable_entries(batch_id, entry_ids=None)` 同步可选过滤。

### `decision_log` —— 统一决策账本（v2.6.0，**只追加**）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK AUTOINCREMENT | |
| `batch_id` | INTEGER | 所属批次（决定批次 kind=`decide`，撤销批次 kind=`undo`） |
| `ts` | TEXT | 时间戳 |
| `kind` | TEXT | `mark_keep` / `mark_ignore` / `mark_pending` / `ai_dupkeep_adopt` / `ai_dupkeep_ignore` / `undo` / `redo` |
| `subject` | TEXT | 决定对象：mark id 或重复组 `group_key` |
| `rel_path` | TEXT | 关联文件相对路径（可空） |
| `before_json` / `after_json` | TEXT | 决定前后状态 JSON（含校验/恢复快照） |
| `undone` | INTEGER | 原决定是否已被撤销/反向；行永不删除 |
| `undo_of` | INTEGER | 反向行指向被撤销/重做的原条目 id |
| `note` | TEXT | 摘要/说明 |

索引：`idx_decisions_batch(batch_id)`、`idx_decisions_subject(subject)`

**不变式**

- append-only：撤销写 `undo` 行（`before`=原 `after`、`after`=原 `before`），原行 `undone=1`、`undo_of`
  指向新行；撤销 `undo` 行 = 重做（写 `redo` 行、原决定恢复 `undone=0`）；对所有行的 `undone` 更新只改状态位，不删行。
- 有效保留项 override = 该 `subject` 最新未撤销 `ai_dupkeep_adopt` 的 `after_json.override_keep_rel`；
  `ai_dupkeep_ignore` 不改 override；adopt A → adopt B → undo B 自动回到 A。
- 组合写入必须单连接单事务（`apply_mark_decisions_batch` / `apply_dupkeep_adopt_with_log` /
  `apply_dupkeep_ignore_with_log` / `undo_decision_entry` / `redo_decision_entry`）；账本与 `marks` /
  override 状态同事务更新，失败整批回滚。
- 撤销前按 `after_json` 校验当前状态（mark 当前 `status/decided_at`、有效 override 等），不一致/缺快照
  跳过并说明，不覆盖新状态。采用撤销依赖 `before_json.marks_snapshot`（v1 迁移无快照则拒绝自动撤销）。
- 上层接口见 `core/decisions.py` 与 `core/receipts.py`；不手写 SQL。

### `marks` —— 统一标记与决策记忆

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK AUTOINCREMENT | |
| `rel_path` | TEXT | 相对路径 |
| `kind` | TEXT | `fake_lossless` / `upscale` / `low_score` / `duplicate` / `new_song` / `drm_protected` |
| `severity` | TEXT | `high` / `medium` / `low` |
| `reason` | TEXT | 判定理由 |
| `group_key` | TEXT | 重复组标识（成员路径排序后的哈希；非重复类为空串） |
| `suggestion` | TEXT | 建议动作 |
| `status` | TEXT | `pending` / `keep` / `ignored` |
| `created` / `decided_at` | TEXT | 人工决定时刻（`pending` 时为空） |

约束：`UNIQUE(rel_path, kind, group_key)`；索引：`idx_marks_status`、`idx_marks_path`

**决策记忆**：`upsert_mark()` 的 `ON CONFLICT DO UPDATE` **只更新**
`severity / reason / suggestion`，**绝不覆盖** `status` 与 `decided_at`
——用户判过「保留」的文件，重新扫描也不会再被推回队列。

**孤儿清理保护（v2.2.0）**：`prune_marks()` 只删「`tracks` 中不存在**且**磁盘上也不存在」
的 `rel_path` 标记——新歌哨兵与 DRM 标记可能对应尚未入库的文件，只要文件仍在磁盘就不误删。

### `ai_cache` —— AI 结论缓存

| 字段 | 类型 | 说明 |
|---|---|---|
| `key` | TEXT PK | 绑定输入版本（见下） |
| `kind` | TEXT | `verdict` / `naming` / `brief` / `dupkeep` / `query`；v2.4.0 曾用 `dupkeep_decision` 暂存人工决策，**v2.6.0 起迁入 `decision_log`**（损坏/未知旧键保留不迁移） |
| `model` | TEXT | 产出该结论的模型（换模型可据此判断是否重问） |
| `payload` | TEXT | JSON 结论 |
| `created` | TEXT | |

**缓存键**（`core/ai_advisor.py`）

| 能力 | 键 | 输入变了会怎样 |
|---|---|---|
| 灰区裁决 | `verdict:{rel_path}:{size}:{int(mtime)}` | 文件变了 → 键变 → 重新问 |
| 多模态灰区裁决 | 复用 `verdict:...`（payload 标 `multimodal: True`、`grey_reason`） | 文件变了 → 重新问 |
| 命名建议 | `naming:{rel_path}:{stem}` | 文件名变了 → 重新问 |
| 整库顾问 | `brief:{统计摘要 JSON}` | 统计变了 → 重新问 |
| 重复组保留建议（v2.3.0 E） | `dupkeep:{组签名 blake2b-16}` | 组标签或成员技术字段变了 → 重新问 |
| 自然语言查询（v2.3.0 E） | `query:{规范化查询句 blake2b-16}` | 查询句变了 → 重新问 |
| 重复保留决策（v2.4.0 遗留） | `dupkeep_decision:{group_key}` | v2.6.0 起不再写入：有效决策在 5→6 迁移时迁入 `decision_log` 并删除旧键；仅损坏/未知 payload 保留 |

**v2.4.0 `dupkeep_decision` payload（`version=2`，历史格式）**

- `version`: 2；`group_key`；`members`: `[{filename, rel_path}]`（带相对路径的组成员快照）；
  `keep_rel` / `keep_filename`（当前采用保留项；同名冲突或未采用时可为空）；
  `suggestion`: 最近一次 AI 建议规范化结果（含 `keep_rel/keep_filename/confidence/reason/conflict/
  group_key/members/version` 及 `cache_key/model`）；`decision`: `none|adopted|ignored`；
  `override_keep_rel` / `override_keep_filename`；`marks_snapshot`: 采用前该组重复标记快照
  （含 `status/created/decided_at`，最多 32 级 history）；`history`: 撤销栈。
- **v2.6.0 已迁入 `decision_log`**：v2 有效项归入 `backup=False` 的 `decide` 批次「迁移 v2.4 重复组建议决策」，
  `before_json` 取 `history[-1]`（带顶层 `marks_snapshot`）、`after_json` 存当前决策/override 摘要；
  `dupkeep_decisions.load_decision` 改为从账本重建兼容 v2 字段视图，`load_overrides` 取账本有效 override。
- `kind='dupkeep'` 的 AI 建议缓存升级为 v2（`build_suggestion` / `validate_suggestion`）：
  必含 `version=2`、`group_key`、`keep_rel`、`members[].rel_path`；v1 缺字段/损坏/与当前组
  成员不一致均判失效，不可采用，只触发重算覆盖；同名冲突（同组两个 `01.flac`）`conflict=True`、
  `keep_rel=""`，可缓存但 `adoptable=False`，绕过 UI 调 `adopt_suggestion` 也会被拒。
- `clear_ai_cache()` 在 v2.6.0 恢复为清空全部 `ai_cache` 行（人工决策已不在缓存表中）。

## 四、迁移规则

`SCHEMA_VERSION` 当前为 **6**（v2.2.0/v2.3.0/v2.5.x 未改 schema——新增标记 kind、journal action、`ai_cache.kind` 均为既有文本列取值；多曲库注册表/便携配置为独立 JSON/INI；v2.6.0 新增 `decision_log` 表），演进历史：

| 版本 | 变更 |
|---|---|
| 1 | `meta` / `tracks` / `batches` / `journal` |
| 2 | + `marks` 表与索引 |
| 3 | `tracks` 加指纹四列（`ALTER TABLE ADD COLUMN`） |
| 4 | + `ai_cache` 表 |
| 5 | `tracks` 加内容 hash 四列（`ALTER TABLE ADD COLUMN`） |
| 6 | + `decision_log` 表与 `idx_decisions_batch` / `idx_decisions_subject` 索引（v2.6.0） |

**规则**

- `_SCHEMA` 里全是 `CREATE TABLE IF NOT EXISTS` —— 新表/索引对旧库自动补齐；`_exec_schema_conn`
  逐条执行（不用 `executescript`，避免隐式提交破坏迁移事务）；
- **已存在的表要加列**走 `_migrate_columns_conn`，逐列检查 `PRAGMA table_info`
  后 `ALTER TABLE ADD COLUMN`（幂等）；
- **5→6 迁移（v2.6.0 起）**：`_ensure_schema` 先查 `meta.schema_version`；旧库走
  `_upgrade_schema(from_version)`：先 `backup(strict=True)`（WAL checkpoint 后复制 `.bak` 并校验大小），
  再 `BEGIN IMMEDIATE` 单事务建表/加列/迁移旧 `dupkeep_decision`/更新 version；备份或迁移失败
  抛 `MigrationError`（**不继承** `sqlite3.DatabaseError`，绝不流入 `_quarantine_and_rebuild`），
  回滚并保留原库与 `.bak`。有效旧决策迁入一个 `backup=False` 的 `decide` 批次并删旧键，
  损坏/未知保留旧键记日志，重复打开幂等（详见 [RECEIPTS.md](RECEIPTS.md)）；
- 迁移**只增不改**：不改列、不删列、不动老数据（除 5→6 明确迁移并删除有效旧决策键）；
- 库版本 **高于** 程序（用户降级）→ 抛 `DatabaseError`，按坏库处理（隔离重建），
  不猜结构；⚠️ 旧版程序打开 schema 6 库会把 db/-wal/-shm 改名 `.corrupt-<ts>` 后建空库，
  状态看似消失，升级后不要用旧版打开同一曲库，误开可从 `.bak`/`.corrupt-*` 恢复；
- 改表结构时：`SCHEMA_VERSION` + 1、`_SCHEMA` 加新表、迁移加分支、
  **更新本文档**、补测试（`tests/test_library_db.py` / `test_marks.py` / `test_receipts.py` 有迁移用例）。

## 五、损坏自愈

`LibraryDB.open()` 建表失败（`sqlite3.DatabaseError`）时：

1. 关闭连接（**必须先放句柄**，否则 Windows 上坏库改名会 PermissionError，P-017）；
2. 把 `library.db` / `-wal` / `-shm` 改名为 `library.db.corrupt-<时间戳>`（**不删**）；
3. 重建空库。

丢的只是记忆（分析可重算、变更记录不可恢复）——所以每批文件操作开始前 `backup()` 留 `.bak`；
`decide`/纯决定 `undo` 批次 `backup=False`；schema 升级前 `backup(strict=True)` 强制留 `.bak`；
`MigrationError` 不触发隔离重建。

## 六、常用访问方式（都走 `LibraryDB` 方法）

| 需求 | 方法 |
|---|---|
| 查缓存 | `get_track(rel)` / `count_tracks()` / `list_tracks()` / `read_track(root, rel)`（只读单曲，v2.4） |
| 多库只读健康卡（v2.3.0 C） | `LibraryDB.read_health(root)`（只读 URI 连接，不建库、不改文件） |
| 跨库查歌（v2.3.0 C） | `LibraryDB.search_tracks(query, limit)` / `LibraryDB.read_search(root, query, limit)` |
| 写缓存 | `upsert_track(...)`；仅刷新时间 `touch_track(rel, mtime)` |
| 改名后同步缓存键 | `rename_track(old_rel, new_rel)`（由 `journal.sync_track_key` 调用） |
| 指纹 | `get_fingerprint(rel)` / `set_fingerprint(rel, fp, size, mtime, version)` |
| 内容 hash（传输清单） | `get_content_hash(rel)` / `set_content_hash(rel, hash, size, mtime, algo)` / `list_content_hashes()` |
| 清单快照 | `list_tracks_detail()`（判定/评分/格式来源，metrics 已解析） |
| 批次 | `begin_batch(kind, summary="", backup=True)` / `end_batch(id, summary)` / `list_batches(limit)` / `get_batch(id)` / `last_undoable_batch()` |
| 记账 | `append_journal(...)` / `journal_of_batch(id)` |
| 撤销 | `undoable_entries(id, entry_ids=None)` / `mark_undone(jid, undo_jid)` |
| 标记 | `upsert_mark(...)` / `list_marks(status, kind)` / `set_mark_status` / `delete_marks_of` / `prune_marks` / `list_marks_by_group`（v2.4） / `replace_duplicate_marks`（v2.4） / `restore_marks_snapshot`（v2.4） |
| AI 缓存 | `get_ai_cache(key)` / `set_ai_cache(...)` / `clear_ai_cache()`（v2.6.0 清空全部缓存，不再承载决策） |
| 决策账本（v2.6.0） | `append_decision` / `get_decision` / `list_decisions(batch_id, subject, kind, undone, order_desc, limit)` / `mark_decision_undone` / `latest_active_original_decision` / `effective_dupkeep_override` / `decision_undo_check` / `decision_redo_check` / `undo_decision_entry` / `redo_decision_entry` / `apply_mark_decisions_with_log` / `apply_mark_decisions_batch` / `apply_dupkeep_adopt_with_log` / `apply_dupkeep_ignore_with_log`（均单事务组合） |
| 重复保留决策兼容层（v2.4） | `apply_dupkeep_adopt` / `save_dupkeep_decision` / `undo_dupkeep_decision` / `list_dupkeep_decisions`（保留底层兼容，不再被上层使用） |

**不要**在 `core/library_db.py` 之外手写 SQL（`core/decisions.py` / `core/receipts.py` 均不手写 SQL）。

## 七、边界与失败模式

| 情况 | 行为 |
|---|---|
| 曲库根不可写（只读介质） | `open()` 抛错 → 上层退化为「无记忆模式」，功能照常 |
| 库损坏 | 隔离留存 + 重建（见上） |
| 旧库升级 schema 6 | 先强制 `.bak` 再单事务迁移；失败抛 `MigrationError` 保留原库与 `.bak`、不隔离重建 |
| 旧程序打开 schema 6 库 | 既有高版本规则：隔离改名 `.corrupt-<ts>` 后建空库（状态静默消失）；不得用旧版再开，误开从 `.bak`/`.corrupt-*` 恢复 |
| 文件被移入 `_待清除/` | 缓存键**不**跟着改（`_待清除` 不参与扫描），保留原路径记录 → 还原后仍命中缓存 |
| 安全模式产出在曲库外 | `to_rel` 返回空串 → 不写缓存、不做键同步 |
| 两条记录同 rel_path（大小写差异） | `to_rel` 先 `resolve()` 规范化大小写，避免重复入库 |

## 八、验证方式

```bash
python tests/test_library_db.py    # 27 项：建库、读写、批次、journal、损坏自愈、WAL
python tests/test_marks.py         # 34 项：标记、决策记忆、v1→v6 迁移、隔离区计划、标记决定回执
python tests/test_ai_core.py       # 57 项：含 ai_cache 读写与缓存键
python tests/test_manifest.py      # 27 项：全文件 hash、清单结构、撞名不覆盖、v4→当前版本迁移
python tests/test_verifier.py      # 20 项：缺失/多余/大小/hash 不符 + 校验只读
python tests/test_dupkeep_decisions.py  # 74 项：决策 payload v2/采用忽略撤销/账本/回滚/只读/零副作用（v2.4/v2.6）
python tests/test_receipts.py      # 63 项：schema 6/5→6 迁移/事务/账本/回执聚合/条目级撤销/导出（v2.6）
python tests/test_tag_writer.py    # 31 项：标签往返/备份/失败安全/缓存刷新/journal 撤销
python tests/test_sentinel.py      # 20 项：新歌标记入队/快照/prune 保护/dry-run/CLI
python tests/test_drm.py           # 18 项：DRM 标记同步/清理与报告提示
python tests/test_library_cockpit.py # 37 项：便携目录/注册表/只读健康卡/跨库查歌（v2.3.0 C）
python tests/test_ai_extra.py      # 49 项：频谱 PNG/保留建议/查询/多模态消息与预算（v2.3.0 E）
```

改表结构后**必须**补一条「旧版本库 → 新版本」的迁移用例（照 `test_marks.py`
第 6 节手写旧库的方式）。
