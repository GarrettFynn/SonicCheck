# SonicCheck 写操作服务层设计书（DEP-02 / DEP-03 / DEP-04）

> 状态：设计稿 **v1.7（2026-12-29，v3.2.2 收尾小批已实施；2026-12-30 随 v3.2.2 合并补丁版发布，`APP_VERSION` 升 `3.2.2`）**：在 v1.6 基础上，**v3.2.2 完成 Q-02 余量——`on_restore` / `on_playlist` / 格式解锁产出三入口接入曲库写锁（GUI 写入口共 11 处）；undo dedupe / 隔离区批次同步清理 `_待清除/.restore_map.json`；PRD 偏差 #7 正文已回写 PRD v1.4**（见 **§15**）。v1.6 原文如下：设计稿 **v1.6（2026-12-29，v3.2.1 补丁批次 BL-005 / Q7 已实施）**：在 v1.5（Step 1 ~ Step 5 已实施）基础上，**v3.2.1 落地 `plan dedupe` / `plan tag-write` 服务层 + CLI 接线 + GUI 写回标签 / 去重清除 / 隔离区处置三入口切服务层并加锁**（`apply_plan` 新增 `batch_kind` 批次 kind 与 journal 动作解耦；新增批次 kind `dedupe` / `quarantine`；实施记录、锁矩阵与新 kind 口径见 **§14**）。v1.5 原文如下：设计稿 **v1.5（2026-12-27，Step 1 ~ Step 5 已实施）**：Q-01~Q-06 已按推荐拍板（§7），**Q-07 / Q-08 已按推荐拍板**（§10.4），Step 0「设置读取实测」已完成（§1.3 / §3.4），**Step 1 三个模块 + 三套单测已落地并本地提交 `216cca6`**（实施偏离与门禁见 §9），**Step 2 服务层 `core/write_ops.py` + `tests/test_write_ops_core.py` 已落地并本地提交 `9bbb78f`**（实施记录见 §10），**Step 3 CLI 六命令接线已落地**（`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`，实施记录与 7 项偏离见 §11），**Step 4 验收套件 `tests/test_ai_cli_phase3.py`（313 项）+ 冻结包重打包 + 全量门禁已落地**（实施记录、三处 AC 驱动的代码改动与 AC-P3-11 口径澄清见 §12）；**Step 5 GUI 五处写入口切服务层 + 加锁已落地**（`tests/test_gui_write_ops.py` 42 项、实施口径与行为差异见 §13）；Step 6 文档收尾**已完成（2026-12-27，见 §11.5）**
> 对应：PRD [PRD_v3.2.0_AI接入CLI.md](../tasks/PRD_v3.2.0_AI接入CLI.md) §2.2 DEP-02 / DEP-03 / DEP-04、§5 F-2 / F-3 / F-4、§6 EX-05~EX-09 / EX-16 / EX-17；计划书 [TASK_AI_CLI接口.md](../tasks/TASK_AI_CLI接口.md) §5.4、§七、§9.2；需求池 [BACKLOG.md](../tasks/BACKLOG.md) BL-002 / BL-003 / BL-004；排期 [ROADMAP_v3.1.1-v3.2.0.md](../tasks/ROADMAP_v3.1.1-v3.2.0.md) §2.4 Phase 3
> 落地任务书：[TASK_AI_CLI_Phase3.md](../tasks/TASK_AI_CLI_Phase3.md)（按本文拆步）；v3.2.1 增量任务书：[TASK_v3.2.1_BL-027与BL-005.md](../tasks/TASK_v3.2.1_BL-027与BL-005.md)（Step 2 / Step 3 / Step 5 落地，见 §14）；v3.2.2 收尾小批任务书：[TASK_v3.2.2_收尾小批.md](../tasks/TASK_v3.2.2_收尾小批.md)（见 §15）
> 一句话：把「计划 → 确认 → 执行 → 记账 → 撤销」这套写操作编排从 `app_controllers.py` 抽成 **Qt-free 的 `core/` 服务层**，CLI 只做参数解析与 envelope 封装；配套补三件 CLI 现在没有的东西——**计划文件存储（TTL + 指纹 + 状态机）**、**曲库写锁（退出码 14）**、**无 Qt 读取用户设置（安全模式 + 质量标记）**。

---

## 0. 结论先行（推荐方案）

| 编号 | 决策 | 推荐 | 一句话理由 |
|---|---|---|---|
| D-01 | 服务层边界 | 新增 `core/write_ops.py`：只做编排，文件动作仍调既有 `core` 原语；Qt-free、无 envelope、无 argparse | 「不复制写逻辑」+「不把 GUI 状态机搬进 CLI」两条原则的交集 |
| D-02 | 计划存储 | 新增 `core/plan_store.py`：`<root>/.soniccheck/ai/plans/<plan_id>.json`（文件式、原子写、`cli.plan/1.0`、TTL + `plan_digest` + 状态机），不动 `SCHEMA_VERSION=6` | PRD B-04 已拍板文件式；状态机让「作废 / 已执行」可审计 |
| D-03 | 命令面 | `plan rename <dir>` / `plan organize <dir>`（嵌套子命令）；`plans <dir>` / `show-plan <dir> <plan_id>` / `apply <dir> <plan_id> --confirm` / `undo <dir> <batch_id> --confirm` / `cancel-plan <dir> <plan_id>` | 计划与 journal 都落在具体曲库里，没有全局注册表 → 必须带 `<dir>`（与只读命令惯例一致） |
| D-04 | 指纹口径 | 每条 op 记 `src_size` + `src_mtime`；apply 前全量校验（源存在 / 大小时间未变 / 目标不存在 / 目标父路径无同名文件），任一不满足 → **整批拒绝**、零写入 | rename / organize 不改内容，hash 成本高收益低；整批拒绝避免「半执行」 |
| D-05 | 零写入顺序 | 读计划 → `--confirm` → 取锁 → 指纹校验 → 才 `begin_batch`（含整库 `.bak`）→ 执行 → 记账 → `end_batch` → 放锁 → 计划置 `applied` | 前置任一失败都不开批次、不备份、不碰文件 |
| D-06 | 安全模式 | rename → 复制到 `<曲库父>/<曲库名>_安全输出/`（记账 `copy` / `reversible=0`）；**organize 直接拒绝**（exit 12），与 GUI 同口径；`--safe-mode auto\|on\|off` 可显式覆盖并在输出声明来源 | GUI 现在就是「改名复制、归整/写标签拒绝」，CLI 不能比 GUI 更敢动原文件 |
| D-07 | 撤销路径 | 走 `core.receipts.execute_receipt_undo`（journal + decision 双覆盖，与 `receipts` 命令同源）；`undo` 先支持 `--dry-run` 预览，执行需 `--confirm` | 与回执中心同一条撤销路径，避免第三套撤销口径 |
| D-08 | 写锁 | 新增 `core/wlock.py`：`<root>/.soniccheck/write.lock` + `msvcrt.locking(LK_NBLCK)`（Windows-only，进程退出自动释放、无陈旧锁），非阻塞失败 → `E_LIB_LOCKED`(14) | 无需 stale-lock 清理逻辑；与 B-13「仅 Windows」一致 |
| D-09 | 设置读取 | 新增 `core/settings_reader.py`：便携读 `<portable_root>/.soniccheck/config/settings.ini`、非便携读注册表 `HKCU\Software\SonicCheck\SonicCheck`（**两条布局均已实测**，§3.4）；读失败 ≠ 未设置 → 写命令拒绝执行 | 安全模式读错方向 = CLI 直接改原文件，必须保守 |
| D-10 | GUI 是否切到服务层 | Phase 3 内作为**独立一步（Step 5）**把 `FileOpsController` 的改名 / 归整 / 写标签 / 撤销四类入口改调服务层；时间盒不够则留 v3.2.x 并在 handoff 写明「两套编排、同一批原语」 | BL-002 要求共用同一服务；但 GUI 回归面大，必须独立提交独立验收 |
| D-11 | 错误码 | 复用已注册的 9 个（`E_PLAN_NOT_FOUND/EXPIRED/CANCELLED`、`E_BATCH_NOT_FOUND`、`E_CONFIRM_REQUIRED/MISMATCH`、`E_STATE_CONFLICT`、`E_LIB_LOCKED`、`E_PARTIAL_FAILED`）；**只新增 1 个** `E_PLAN_INVALID`(13) | AI 需要区分「计划文件坏了」与「状态冲突」；其余语义都已注册 |
| D-12 | 嵌套子命令 | `cli/args.py` 增 `COMMAND_SUBCOMMANDS`（仅 `plan`）；`capabilities` 输出 `commands[].subcommands`；`plan dedupe` / `plan tag-write` 明确报 `E_NOT_IMPLEMENTED`（BL-005 后置） | 现有解析器不支持二级子命令，必须扩；后置子命令要说清是「没做」不是「拼错」 |

---

## 1. 现状（代码事实，2026-12-27 只读核对）

### 1.1 写操作原语已在 `core/`，编排全在 `app_controllers.py`

| 层 | 位置 | 内容 | Qt-free |
|---|---|---|---|
| 原语 | `core/renamer.py` | `RenameOp`(:29) / `RenameSkip`(:37) / `build_rename_plan`(:47) / `execute_ops`(:101) / `execute_plan`(:117，不覆盖、自动建父目录) / `execute_copy_plan`(:131，安全模式复制) | 是 |
| 原语 | `core/tag_renamer.py` | `sanitize_filename`(:35) / `build_tag_rename_plan`(:54，`title-artist` / `artist-title`) | 是 |
| 原语 | `core/organizer.py` | `OrganizeItem`(:40) / `validate_template`(:56) / `build_organize_plan`(:159) / `execute_organize_plan`(:253) / `export_m3u8`(:308) | 是 |
| 原语 | `core/tag_writer.py` | `build_write_plan`(:341) / `execute_write_plan`(:428，逐条备份→临时副本→校验→原子替换) / `record_tag_writes`(:458) / `default_backup_root`(:481) / `refresh_track_cache`(:486) | 是 |
| 记账 | `core/journal.py` | 动作常量(:23–31)、`REVERSIBLE_ACTIONS`(:35–37)、`sync_track_key`(:68)、`record_ops`(:81)、`record_one`(:113)、`build_undo_plan`(:121)、`execute_undo`(:171) | 是 |
| 回执 | `core/receipts.py` | `receipt_detail`(:149)、`list_receipt_batches`(:175)、`build_receipt_undo_plan`(:278)、`execute_receipt_undo`(:364)、`export_receipt`(:459) | 是 |
| 状态库 | `core/library_db.py` | `LibraryDB`(:193) / `open`(:203，坏库隔离重建) / `_connect`(:223，`timeout=30` + WAL + `synchronous=NORMAL`) / `rename_track`(:603) / `begin_batch`(:1022，**默认 `backup=True` → 整库 `.bak`**) / `end_batch`(:1034) / `append_journal`(:1052) / `undoable_entries`(:1078) / `last_undoable_batch`(:1097) | 是 |
| 编排 | `app_controllers.py`（`FileOpsController`:810） | `_begin/_record/_end`(:842–866) / `_pick_scope`(:869) / `on_rename`(:2431) / `on_tag_rename`(:2452) / `_run_rename_plan`(:2481) / `_organize_tag_write`(:2615) / `_organize_move`(:2670) / `on_restore`(:3069) / `on_playlist`(:3116) / `_finish_undo_side_effects`(:3181) / `on_undo_batch`(:3211) / `_apply_receipt_undo`(:3322) | **否**（PyQt6 + `mw.*`） |

**编排里真正与 GUI 绑死的部分**（也就是要抽走的东西）：`mw._open_library()`、`mw.safe_mode_on`、`mw._safe_root()` / `mw._safe_map()`、`mw._results`（内存 ResultItem）、`mw.result_table` 行同步、`mw.log_panel` 日志、`QMessageBox` / `RenameDialog` / `OrganizePreviewDialog` / `TagWriteDialog` 确认弹窗、`_pick_scope` 的交互式范围选择。

**与 GUI 无关、可直接复用的部分**：计划构建（`build_*_plan`）、执行（`execute_*`）、记账（`begin_batch` / `record_ops` / `record_one` / `end_batch`）、撤销（`build_receipt_undo_plan` / `execute_receipt_undo`）、安全模式的**语义**（改名→复制到安全输出；归整 / 写标签→拒绝）。

### 1.2 CLI 侧现状

- 只读命令统一走 `cli/library.py`：`validate_root`(:23) / `connect_readonly`(:73，`immutable=1` 或 `mode=ro`) / `receipt_db`(:276，只读挂接)；写路径只有 `sentinel --write`（`core.sentinel.run_sentinel(dry_run=False)` 自行 `LibraryDB(root).open()`）。
- 行/对象重建：`cli/rows.py::row_from_db_row` → `core.incremental.item_from_cache`（返回 Qt-free `ResultItem`，带 `detail["meta"]`）→ **计划构建器可以直接吃**，不必新建对象。
- `cli/args.py` 没有二级子命令（`split_argv`(:411) + `parse_command`(:440) 只认「全局选项 + 一个命令 + 命令参数」）；`PLANNED`(:252) 里六个写命令仍在。
- `cli/errors.py` 已注册：`E_PLAN_NOT_FOUND` / `E_PLAN_EXPIRED` / `E_PLAN_CANCELLED`(10)、`E_BATCH_NOT_FOUND`(10)、`E_CONFIRM_REQUIRED` / `E_CONFIRM_MISMATCH`(11)、`E_STATE_CONFLICT`(12)、`E_LIB_LOCKED`(14, retryable)、`E_PARTIAL_FAILED`(6)、`E_INTERRUPTED`(130)——Phase 3 需要的码基本都在。
- `cli/commands/capabilities.py`：`_command_entry`(:30) 目前把每个命令都标成 `read_only: True` / `writes: False`；`write_operations`(:102) 是 `available: []` + `planned: ["rename","organize"]`。

### 1.3 三个缺口的实测结论

| 缺口 | 实测（2026-12-27，只读） | 结论 |
|---|---|---|
| 曲库写锁（DEP-03） | `core/library_db.py` 只有 `sqlite3.connect(timeout=30)` + WAL；全仓无库级锁 / 单实例锁 | 必须新实现；`begin_batch` 的 `backup()` 会 `wal_checkpoint(TRUNCATE)` + 复制 `.bak`，并发写时更该先持锁 |
| 设置读取（DEP-04） | **Step 0 实测（2026-12-27）**：① 便携 INI：用 PyQt6 往**临时 INI** 写 `settings/safe`、`settings/marks/true\|fake\|position`、`settings/threads` 后回读 → `[settings]` 段 + 键 `safe=true`、`marks\true=_真无损`、`marks\fake=_假无损`、`marks\position=suffix`、`threads=8`，bool 存 `true`/`false`，`configparser` 可直接读（需 `optionxform=str`）。② 注册表：用**一次性测试组织名** `SonicCheckProbeTmp` 写同样五个键再回读（测完即删）→ `QSettings(ORG, APP)` 落在 `\HKEY_CURRENT_USER\Software\<ORG>\<APP>`；`settings/safe` → 子键 `settings` 的值 `safe`，**REG_SZ 字符串 `'true'`**（int 存 REG_DWORD=4，如 `threads=8`）；`settings/marks/true` → 子键 `settings\marks` 的值 `true`（REG_SZ）；`winreg` 无 Qt 回读与 QSettings 回读一致（`safe: True` / `position: 'suffix'` / `threads: 8`）。③ 本机真实键：`HKCU\Software\SonicCheck` **存在但为空**，`HKCU\Software\SonicCheck\SonicCheck`（实际设置键）**不存在** → 这台机没有 GUI 写过的用户设置 | 便携 INI 与注册表两条读取路径都可定稿；真实机读到的是「键不存在 → 默认值」，不是「读失败」 |
| 质量标记注入 | `main_window._load_marks_config`(:150) 从 QSettings 读 `settings/marks/*` 注入 `core.quality_marks.set_config`；CLI 不注入 → 只会用默认 `_真无损` / `_假无损` 后缀 | CLI 必须读同一份设置再注入，否则「GUI 改过标记文本 → CLI 计划与 GUI 不一致」；`plan` 输出要声明 `marks_config` 与来源 |

---

## 2. 目标与非目标

**目标**

1. 一个 Qt-free 的写操作服务层，CLI 与 GUI 调用同一套编排（文件动作、记账、撤销全部复用既有 `core` 原语）。
2. 计划文件式存储：TTL、指纹、状态机、`plan_digest`，apply 前置校验失败一律零写入。
3. 曲库写锁：同一曲库同一时刻只有一个写者，CLI 拿不到锁返回 14。
4. 无 Qt 读取用户设置：安全模式 + 质量标记；来源可声明、可显式覆盖、读不到就拒绝写。
5. 可撤销：`apply` / `undo` 都走既有 journal / receipts，返回 `batch_id` 与撤销提示。

**非目标**

- 不做真删除 / 隔离区处置命令 / 歌单 / 锁解锁 / 格式解锁命令（**v3.2.1 BL-005 已补齐 `plan dedupe` 与 `plan tag-write`**，见 §14；CLI 仍不提供 delete / quarantine / playlist / unlock，dedupe 只把非保留项移入 `_待清除/`）。
- 不改 `core/analyzer.py`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`；不升 schema（计划不入库）。
- 不改旧 CLI（`main.py --scan / --export-manifest / --verify / --sentinel`）。
- 不引入网络 / LLM / 第三方依赖（`msvcrt`、`winreg`、`configparser` 均为标准库）。
- 不做计划文件的自动清理策略（终态计划文件保留，清理另议）。

---

## 3. 分层设计

```
cli/commands/{plan,plans,show_plan,apply,undo,cancel_plan}.py   ← 只做参数校验 + envelope（薄）
        │
        ▼
core/write_ops.py        ← 编排：计划构建 → 指纹 → 执行 → 记账 → 撤销（Qt-free）
   ├── core/plan_store.py   计划文件：读写 / TTL / 状态机 / digest / 原子写
   ├── core/wlock.py        曲库写锁（msvcrt，Windows-only）
   ├── core/settings_reader.py  无 Qt 读设置（winreg / configparser）+ 注入 quality_marks
   └── 既有原语：renamer / tag_renamer / organizer / journal / receipts / library_db
        ▲
        │（Phase 3 Step 5 五处 + v3.2.1 Step 5 三处）GUI FileOpsController 写入口改调 core/write_ops.py
```

### 3.1 `core/write_ops.py`（D-01）

原则：**不新增任何文件动作语义**。服务层只负责「按什么顺序、调哪个原语、失败怎么归类」。

```python
# 计划构建（纯只读，不写任何文件）
def plan_rename(root: str, items: list, policy: str = "quality") -> PlanDraft
def plan_organize(root: str, items: list, template: str) -> PlanDraft
# v3.2.1 BL-005：
def plan_dedupe(root, groups, *, settings=None, safe_mode_override="auto") -> PlanDraft
def plan_tag_write(root, edits, *, settings=None, safe_mode_override="auto") -> PlanDraft
def move_ops_to_items(ops) -> list          # MoveOp → 计划条目（group_label → reason）

# 执行（写文件 + 写 journal；调用方保证已持锁）
def apply_plan(db, plan: PlanRecord, *, safe_mode: bool, safe_root: str = "",
               journal_action="", begin_note=None, end_summary=None,
               with_results=False, batch_kind="") -> ApplyResult
def undo_batch(db, batch_id: int, entry_ids: list | None = None) -> UndoResult
def preview_undo(db, batch_id: int, entry_ids: list | None = None) -> UndoPreview

# 指纹与前置校验（纯只读）
def fingerprint_ops(ops: list) -> list[OpFingerprint]
def verify_plan(plan: PlanRecord) -> list[Conflict]
```

- `PlanDraft`：`{kind, params, items[], skipped[], stats, safe_mode, safe_mode_source, marks_config, settings_source, ...}`；`items[]` 元素来自 `build_rename_plan` / `build_tag_rename_plan` / `build_organize_plan` / `build_clear_plan` / `build_write_plan` 的 op（去重条目 `reason` 取组标签；tag-write 条目 `dst = src`、`reason` 记变更字段）。**草稿不含 `root`**（由 `create_plan` 注入；GUI 直接调 `apply_plan` 前必须自己补 `draft["root"] = root`，见 §14.3）。
- `ApplyResult`：`{batch_id, total, applied, failed, failed_items[], reversible, db_backup, journal_action}`；单条失败不中断（沿用 `execute_ops` 口径）。
- v3.2.1 BL-005 追加（详见 §14）：`plan_store.ALLOWED_KINDS` 扩 `dedupe` / `tag-write`；`plan_dedupe` 保留策略固定 `score`（`params={"keep_strategy":"score"}`）；`plan_tag_write` 编辑字段落 `params.edits`（参与 `plan_digest`）、内容指纹落顶层 `fingerprints`（不进摘要）；`verify_plan` 对 tag-write 按 `src_sha256` 校验、缺指纹 fail-closed、不判 `dst_exists` / `parent_conflict`；`apply_plan(batch_kind=...)` 把批次表 `kind` 与 journal 条目 `action` 解耦（dedupe 批次记 `"dedupe"`、隔离区处置记 `"quarantine"`，journal 仍 `ACTION_MOVE`）；`_apply_tag_write` 的 `with_results` 行增 `backup`（备份文件实路径）。
- 异常：统一 `WriteOpError(code, message, details)`，`code` 用 CLI 错误码字符串（`E_STATE_CONFLICT` / `E_LIB_LOCKED` / `E_PLAN_*` …），CLI 直接映射成 `CliError`，GUI 侧转成日志 / 弹窗文案。
- **不做**：`QMessageBox`、日志面板、表格同步、内存 `_results` 更新——这些留在 GUI 控制器（Step 5 时按返回值刷新）。

### 3.2 `core/plan_store.py`（D-02）

| 项 | 口径 |
|---|---|
| 路径 | `<root>/.soniccheck/ai/plans/<plan_id>.json`（DEP-07：scanner 已排除 `.soniccheck`，计划文件不会被当音频枚举） |
| `plan_id` | `pln_<YYYYMMDDHHMMSS>_<8 位随机 hex>`（时间可读 + 不可预测；不含路径信息） |
| 写入 | 临时文件 + `os.replace` 原子写；父目录不存在则创建（这是 `.soniccheck` 内的元数据，不是业务文件） |
| `schema` | `"cli.plan/1.0"`；版本不符 → `E_PLAN_INVALID` |
| `plan_digest` | 对 `{kind, params, items(src/dst/kind), safe_mode, marks_config}` 规范化 JSON 的 sha256；`apply --expect-digest` 用它做二次确认 |
| TTL | `created_at` + `expires_at`；默认 **1440 分钟（24h）**，`--ttl-minutes 5..10080`；读取时懒判定过期（不后台清理） |
| 状态机 | `created` → `applied`（成功）/ `cancelled`（cancel-plan）/ `conflict`（apply 指纹校验失败，作废）/ `expired`（超 TTL，读取时判定）。**冲突后不得复用**（PRD F-3） |
| 终态保留 | `applied` / `cancelled` / `conflict` 文件保留（审计链，与 journal「只追加」一致）；`plans` 默认只列 `created` 且未过期 |
| 字段 | `root` / `kind` / `params` / `safe_mode` + `safe_mode_source` / `marks_config` / `items[{src, dst, kind, reason, src_size, src_mtime}]` / `skipped[{path, why}]` / `stats` / `created_at` / `expires_at` / `state` / `batch_id` / `applied_at` / `cli_schema_version` / `app_version` / `engine_version` |
| 异常 | 类型化异常带 `.code` / `.details`：`PlanNotFoundError`→`E_PLAN_NOT_FOUND`、`PlanInvalidError`→`E_PLAN_INVALID`、`PlanExpiredError`→`E_PLAN_EXPIRED`、`PlanCancelledError`→`E_PLAN_CANCELLED`、`PlanStateError`→`E_STATE_CONFLICT`；服务层 Step 2 统一包成 `WriteOpError`（§9 偏离 ②） |
| 派生字段 | `load_plan` 返回值额外带 `expired` / `effective_state`（**不落盘**，过期的 `state` 仍是 `created`） |
| 列表 | `list_plans(root, include_terminal=False, limit=50, now=None)` 返回摘要（无 `items`）；损坏文件以 `state="invalid"` + `error` 如实列出并占 `limit` 名额；按 `created_at` 倒序，损坏条目排最后 |

> 与 PRD 的一处字面偏差：PRD F-2 写 `cancel-plan` 是「删除计划记录」。推荐改为**写 `state=cancelled` 并保留文件**（可审计、`show-plan` 仍可查、AI 误取消后能复盘）；如需严格按 PRD 删除，代价是丢失审计链。→ 见 §7 Q-01。

### 3.3 `core/wlock.py`（D-08）

```python
@contextmanager
def library_write_lock(root: str, *, command: str = ""): ...   # 拿不到抛 LockBusy
def probe_write_lock(root: str) -> dict                        # doctor 用：只读探测，不抛错
def lock_path(root: str) -> Path
def read_holder(path) -> dict
```

- 锁文件 `<root>/.soniccheck/write.lock`；用 `msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)` **非阻塞**锁；
  进程退出 / 崩溃由 OS 自动释放 → 不存在陈旧锁。
- **锁区在 EOF 之外**：`LOCK_OFFSET = 65536`、`LOCK_BYTES = 1`，文件本体只放持有者诊断 JSON
  （上限 `MAX_HOLDER_BYTES = 4096` < `LOCK_OFFSET`）。原因（2026-12-27 探针实测）：Windows 字节范围锁是
  **强制锁**，锁住第 0 字节后别的句柄连**读**整个文件都 `PermissionError`，`doctor` / `LockBusy`
  会拿不到持有者信息；锁在 EOF 之外则互斥照旧、诊断人人可读（详见 §9 偏离 ③）。
- 持锁后把 `{pid, command, started_at, host}` 写进锁文件前部（仅诊断用）；`LockBusy.details` 给
  `lock_path` + `holder`。**放锁后清空文件**（只清自己的记录），避免 `probe` 把「已放锁但进程还活着」
  误判成占用；锁文件本身保留不删（删除后他人新建同名文件会让互斥失效）。
- `probe_write_lock` **非破坏性**：不取锁、不建目录 / 文件、不写任何内容（详见 §9 偏离 ①）。
  返回 `{lock_path, lock_file, locked, holder, holder_pid_alive, checked, error}`；
  `locked = 锁文件有 holder 且其 pid 存活`（Windows 用 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)`
  + `GetExitCodeProcess == STILL_ACTIVE` 判活，**绝不** `os.kill(pid, 0)`；权限拒绝按存活处理）。
- 异常：`LockBusy`（`code="E_LIB_LOCKED"`、`retryable=True`）、`LockUnavailable`（锁机制不可用，如目录建不了）。
  低层抛类型化异常、**不直接抛 `WriteOpError`**——服务层 Step 2 统一包装（详见 §9 偏离 ②）。
- 锁粒度 = 一次 `apply` / 一次 `undo`（含其 `begin_batch` 的整库 `.bak`）。只读命令不加锁。
- `doctor` 增加 `write_lock` 检查项：探测到被占用 → `checks[].ok=false` + `locked=true`，**不抛错误码**（与 ffmpeg 检查同口径）。

**锁覆盖矩阵（首批 → v3.2.2 更新）**

| 写者 | 入口 | 是否加锁 |
|---|---|---|
| CLI | `apply` / `undo`（`--dry-run` 不加） | ✅ |
| GUI | `_run_rename_plan`(:2481)、`_organize_move`(:2670)、`_organize_tag_write`(:2615)、`on_undo_batch`(:3487)、`_apply_receipt_undo`(:3605) | ✅（Phase 3 Step 5 已落地，见 §13） |
| GUI | `_organize_tag_write`（写回标签）、`_run_dedupe`（去重清除）、`_run_quarantine`（隔离区处置；`_apply_cross_dup_quarantine` 经它落盘） | ✅（v3.2.1 Step 5 已切服务层并加锁，见 §14.3） |
| GUI | `on_restore`（还原清除）、`on_playlist`（歌单复制）、格式解锁产出（`UnlockDialog` 后台 worker） | ✅（v3.2.2 Step 1 已加锁，见 §15.1） |

> v3.2.2 起 GUI 写入口共 **11 处**已全部接入 `_GuiWriteLock`（同一把 `core.wlock.library_write_lock`），**无未加锁的 GUI 写入口**；CLI 不暴露还原 / 歌单 / 解锁动作。锁占用时三入口均零写入并提示持有者（`on_restore` 确认前只读预览不改写 restore_map，确认后锁内重建计划）。见 §7 Q-02（v3.2.1 收编三处，v3.2.2 收编剩余三处）。

### 3.4 `core/settings_reader.py`（D-09）

```python
def read_user_settings() -> dict   # {"safe": bool, "marks": {...}, "source": "portable-ini|registry|default", "path": str, "error": str}
def apply_marks_config(settings: dict) -> None   # 注入 core.quality_marks.set_config
```

| 来源 | 读取方式 | 状态 |
|---|---|---|
| 便携（`core.user_paths.portable_root()` 非空） | `configparser` 读 `<portable_root>/.soniccheck/config/settings.ini`；`[settings]` 段，键 `safe` / `marks\true` / `marks\fake` / `marks\position`；`optionxform=str`；值去首尾引号；bool 认 `true/false/1/0/yes/no` | **布局已实测**（2026-12-27） |
| 非便携 | `winreg` 读 `HKCU\Software\SonicCheck\SonicCheck\settings` 的 `safe`（REG_SZ `"true"`/`"false"`）与 `...\settings\marks` 的 `true` / `fake` / `position`（REG_SZ）；默认 64 位视图（**不要**加 `KEY_WOW64_32KEY`） | **布局已实测**（2026-12-27，一次性测试键，测完即删） |
| 读不到 | 键 / 文件不存在 → `source="default"`（`safe=False`、默认标记）；键 / 文件存在但读取或解析失败 → `source="error"` + `error` | 写命令见下 |

```python
# Step 1 落地骨架（无 Qt；只读，不写设置）
import winreg

KEY = r"Software\SonicCheck\SonicCheck"

def _read(subkey: str, name: str, default=None):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY + "\\" + subkey) as k:
            return winreg.QueryValueEx(k, name)[0]          # ('true', 1) → REG_SZ
    except FileNotFoundError:
        return default                                      # 键/值不存在 → 默认
    except OSError as exc:
        raise SettingsReadError(str(exc))                   # 存在但读不了 → source="error"

safe_raw = _read("settings", "safe")                        # 'true' / 'false' / None
mark_true = _read(r"settings\marks", "true", DEFAULT_MARK_TRUE)
```

> 口径提醒：bool 在注册表里是 **REG_SZ 字符串**（`'true'` / `'false'`），int 是 REG_DWORD；判定统一走 `str(raw).strip().lower() in {"true","1","yes","on"}`。本批只读 `safe` 与 `marks/*`，`settings/threads`、`settings/seconds`、`settings/recent_folders`、`window_geometry` 等不读。

**安全口径（关键）**：`source == "error"`（能确认有设置但读不出来）时，`plan` / `apply` / `undo` **拒绝执行**（`E_STATE_CONFLICT`(12) + `details.reason="settings_unreadable"`，零写入），并提示可用 `--safe-mode on|off` 显式覆盖。理由：把「读不到」当成「安全模式关」会让 CLI 在用户以为开着安全模式时直接改原文件。

`--safe-mode auto|on|off`：`auto`（默认）= 按设置；`on` / `off` = 显式覆盖，`data.safe_mode_source="override"`。CLI **只读**设置，不提供写设置的参数。

### 3.5 命令面（D-03 / D-12）

| 命令 | 参数 | 写什么 | 退出码 |
|---|---|---|---|
| `plan rename <dir>` | `--policy quality\|title-artist\|artist-title`（默认 `quality`）、`--verdict <key>`（可重复/逗号，同 `query`）、`--rel-path <p>`（可重复）、`--search <substr>`、`--ttl-minutes 5..10080`（默认 1440） | 只写计划文件 | 0 / 2 / 12 / 13 / 20 |
| `plan organize <dir>` | `--template <t>`（默认 `DEFAULT_TEMPLATE`，`validate_template` 校验）、范围参数同上、`--ttl-minutes` | 只写计划文件 | 0 / 2 / 12 / 13 / 20 |
| `plan dedupe <dir>` | 范围参数同上（只筛被清除的候选文件）、`--ttl-minutes`（v3.2.1 BL-005） | 只写计划文件 | 0 / 2 / 12 / 13 / 20 |
| `plan tag-write <dir> --edits-json <文件>` | `--edits-json`（必填，逐文件字段映射）、`--ttl-minutes`（v3.2.1 BL-005） | 只写计划文件 | 0 / 2 / 12 / 13 / 20 |
| `plans <dir>` | `--limit 1..500`（默认 50）、`--all`（含终态） | 无（只读） | 0 / 2 / 13 / 20 |
| `show-plan <dir> <plan_id>` | `--items-limit 1..10000`（默认 500） | 无（只读） | 0 / 2 / 10 / 13 / 20 |
| `apply <dir> <plan_id>` | `--confirm`（必填 flag）、`--expect-digest <sha256>`（可选）、`--safe-mode auto\|on\|off` | 业务文件 + `.soniccheck`（journal / `.bak` / 计划状态） | 0 / 2 / 6 / 10 / 11 / 12 / 13 / 14 / 20 / 130 |
| `undo <dir> <batch_id>` | `--confirm`（执行必填）、`--dry-run`（只读预览）、`--entry <source:id>`（可重复，条目级）、`--safe-mode` | 业务文件 + `.soniccheck` | 0 / 2 / 6 / 10 / 11 / 13 / 14 / 20 / 130 |
| `cancel-plan <dir> <plan_id>` | 无 | 只改计划文件状态 | 0 / 2 / 10 / 13 / 20 |

- 范围参数（`--verdict` / `--rel-path` / `--search`）替代 PRD 计划书里语义未定义的 `--select`；默认「状态库 `tracks` 全部行」，未扫描库 → 空计划 + warning + exit 0（EX-14 口径），**不落计划文件**。
- `plan` 的 `data`：`{schema:"cli.plan/1.0", root, plan_id, plan_digest, kind, params, state, created_at, expires_at, safe_mode, safe_mode_source, marks_config, total, items[], skipped[], stats, notes}`；空计划时 `plan_id: null`。
- `apply` 的 `data`：`{schema:"cli.apply/1.0", root, plan_id, batch_id, journal_action, total, applied, failed, failed_items[], reversible, db_backup, safe_mode, safe_root, undo_hint, notes}`；`failed > 0` → `E_PARTIAL_FAILED`(6)，`data` 仍为 null，失败清单与 `batch_id` 放 `error.details`（EX-16 口径）。
- `undo` 的 `data`：`{schema:"cli.undo/1.0", root, batch_id, undo_batch_id, dry_run, total, ok, failed, skipped[{source, entry_id, target, reason}], notes}`；`failed > 0` → 6；只有 skipped → exit 0 + 明细。
- `capabilities`（v3.2.1 口径）：`IMPLEMENTED` 18 个、`PLANNED` 清空、`planned_subcommands={}`；`write_operations.available = ["rename","organize","dedupe","tag-write"]`、`not_implemented=[]`；写命令的 `read_only:false` / `writes:true` / `writes_state_db`（`apply` / `undo` 为 true，`plan` 只写计划文件 → 新增 `writes_plan_file:true`）；`commands[].subcommands`（`plan` 四子命令 `implemented=true`）；`conventions` 补写操作与锁约定。

### 3.6 apply 的零写入顺序（D-05）

```
1. validate_root(<dir>)                      → 13（路径类）
2. 读设置（safe / marks）+ 注入 quality_marks   → source=error → 12（零写入）
3. 读计划文件                                  → 不存在 10 / 损坏 13(E_PLAN_INVALID) / 过期 10 / cancelled 10 / 已 applied 12
4. --confirm 缺失 → 11；--expect-digest 不符 → 11   （零写入）
5. 取写锁                                      → 失败 14（retryable=true，零写入）
6. 指纹全量校验（src 存在 / size+mtime 未变 / dst 不存在 / 父路径无同名文件）→ 任一冲突 12（零写入）+ 计划置 conflict
7. LibraryDB(root).open()                     → 坏库走既有隔离重建 + warning
8. db.begin_batch(kind, summary)              → 触发整库 .bak（data.db_backup=true 披露）
9. 执行：rename → execute_plan / 安全模式 execute_copy_plan；organize → execute_organize_plan
10. record_ops（安全模式记 ACTION_COPY + reversible=0）→ end_batch
11. 放锁 → 计划置 applied + batch_id → 输出
```

- 第 3–6 步任一失败：**不开批次、不备份、不动文件**（AC-P3-2 / AC-P3-3 的零写入断言就挂在这里）。
- 第 9 步单条失败不中断（既有口径），失败清单进 `error.details.failed_items`（前 N 条 + `truncated`）；「全部失败」也用 6（`applied=0`），不复用 4（Q11 拍板）。
- 安全模式下 rename 的 `new_path` 先经安全映射（保留相对子目录，同 `MainWindow._safe_map`），源文件零改动；输出标 `reversible:false` + `undo_hint`「副本不可自动撤销，需人工处理」。安全输出目录 `<曲库父>/<曲库名>_安全输出` 已被 `core/scanner.py` 的 `EXCLUDE_DIR_SUFFIXES = ("_安全输出",)` 排除（`EXCLUDE_DIR_NAMES` 同时排除 `.soniccheck`），后续 `scan` 不会把副本当新音频。
- `organize` 在安全模式下**在第 2 步之后直接拒绝**（12 + `details.reason="safe_mode_blocks_organize"`），不生成计划。

### 3.7 指纹与冲突分类（D-04）

| 冲突类 | 判定 | details 字段 |
|---|---|---|
| `src_missing` | 计划里的 `src` 已不存在 | `path` |
| `src_changed` | `size` 或 `mtime` 与计划不一致（mtime 容差取 `core.incremental.MTIME_TOL` = 1e-6，与缓存口径同源） | `path`, `expected{size,mtime}`, `actual{size,mtime}` |
| `dst_exists` | 目标已存在（`build_*_plan` 当时跳过的撞名，apply 时可能已出现） | `path`, `dst` |
| `parent_conflict` | 目标父路径上有同名文件，建不了目录 | `path`, `dst` |

`error.details`：`{plan_id, conflicts:[...前 N 条], counts:{...}, truncated, hint:"文件已变化，重新运行 plan"}`；计划文件置 `state="conflict"`（作废）。

---

## 4. 与 PRD / 计划书的偏差（需回写）

| # | 位置 | PRD / 计划书原文 | 本设计 | 理由 |
|---|---|---|---|---|
| 1 | PRD US-09 / US-10、AC-P3-2~5、计划书 §5.4 | `apply <plan_id> --confirm`、`undo <batch_id>`、`show-plan <plan_id>` | 全部带 `<dir>`：`apply <dir> <plan_id> --confirm` 等 | 计划文件与 journal 都在具体曲库内，无全局注册表；与只读命令 `<dir>` 惯例一致 |
| 2 | PRD EX-17 | 安全模式开启时 `apply`：产物写安全输出目录、源文件零改动 | 只对 **rename** 成立；**organize 拒绝执行**（12） | 与 GUI 现行口径一致（`_organize_move`:2682 直接取消）；让 CLI 在安全模式下移动原文件会突破用户预期 |
| 3 | PRD F-2 | `cancel-plan` 删除计划记录 | 写 `state=cancelled` 并保留文件 | 审计链完整；AI 误取消可复盘 |
| 4 | PRD §5 F-2 / EX-06 | `--confirm` 与 `E_CONFIRM_MISMATCH` | `--confirm` 为 flag；`E_CONFIRM_MISMATCH` 用于 `--expect-digest` 不符 | flag 形态满足 AC-P3-2/4；给「确认的到底是哪份计划」一个强校验出口 |
| 5 | PRD US-11 / F-4 | `undo` 未提确认 | `undo` 执行需 `--confirm`，另提供 `--dry-run` 预览 | undo 也写文件（把文件移回），与「写操作必须显式确认」红线一致 |
| 6 | 计划书 §5.4 | `plan rename --policy --select --out` | 范围用 `--verdict` / `--rel-path` / `--search`；不提供 `--out`（计划只落 `.soniccheck/ai/plans/`，stdout 给 envelope） | `--select` 语义未定义；`--out` 与「计划文件必须落在曲库内」冲突 |
| 7 | 计划书 §5.4 | 首期列 `plan dedupe` / `plan tag-write` | ~~明确 `E_NOT_IMPLEMENTED`（BL-005 后置）~~ → **v3.2.1 BL-005 已消除**：两子命令已接线，见 §14；**PRD 正文已于 v3.2.2 回写为 v1.4**（§0 ② / B-06 / F-2 步骤 1 / §8 表第 6 行 / 变更记录） | 与 PRD B-06「首期只 rename / organize + undo」一致；后置项已在 v3.2.1 补齐，v3.2.0 正式发布口径仍保留 |

---

## 5. 测试与门禁

| 套件 | 覆盖 |
|---|---|
| `tests/test_write_ops_core.py`（新，Step 2；v3.2.1 扩 **133** 项） | 服务层单测：计划构建与 core 原语等价、指纹与冲突分类、apply 记账口径（`reversible` / `ACTION_COPY`）、undo 预览与执行、Qt-free 导入审计；v3.2.1 增 K 节（K1–K23：`plan_dedupe` / `plan_tag_write`、tag-write sha256 fail-closed、`batch_kind`、`draft["root"]` 不变量） |
| `tests/test_settings_reader.py`（新，Step 1 ✅） | Qt-free 导入审计（不加载 PyQt6 / 不写注册表）、INI 布局与 bool 口径、注册表「键不存在 → default / 读不了 → error」、选路与 `resolve_safe_mode` / `describe` / `apply_marks_config` |
| `tests/test_plan_store.py`（新，Step 1 ✅） | 原子写、TTL 懒过期、状态机、`plan_digest` 稳定性（含指纹不入摘要）、损坏 / 版本不符 / 缺字段 / 摘要不符 / plan_id 不一致 → `E_PLAN_INVALID`、防路径穿越、只写 plans 目录 |
| `tests/test_wlock.py`（新，Step 1 ✅） | 取锁 / 冲突 / 释放、同进程与跨进程（`subprocess`）互斥、`probe` 非破坏性、陈旧 holder 判活、放锁清空 |
| `tests/test_ai_cli_phase3.py`（新，Step 4 ✅；v3.2.1 扩 **373** 项） | AC-P3-1~20 命令面侧逐条验收（**373 项**，含 v3.2.1 `t_bl005_dedupe` / `t_bl005_tag_write`）：零写入断言（缺 `--confirm` / 摘要不符 / 已执行 / 已取消 / 已过期 / 计划损坏四形态 / 指纹冲突四类 / 锁占用 / 设置读不到）、错误码矩阵（观测退出码 ⊆ `capabilities` 声明）、`--redact-paths` 成功与失败路径、`undo --dry-run` 与条目级 `--entry`、安全模式全链路、执行期单条失败 `E_PARTIAL_FAILED`(6)、并发（父进程持锁 + 两进程竞争）、范围过滤与参数边界 |
| `tests/test_ai_cli_protocol.py`（改） | 18 命令、`planned` 为空、`subcommands`、`E_PLAN_INVALID`、写命令 `read_only/writes/writes_state_db/writes_plan_file`、`write_operations.available` |
| `tests/test_ai_cli_frozen.py`（改，Step 4 ✅；v3.2.1 扩 **49** 项） | 冻结包冒烟（**49 项**）：18 命令 + `planned` / `planned_subcommands` 清空 + 写命令面声明；源解释器造已扫描曲库后，冻结 exe 走完 `plan rename → plans → show-plan → apply`（缺 `--confirm` → 11 零写入）`→ apply --confirm → undo --dry-run → undo --confirm → plan organize → cancel-plan`；v3.2.1 起 `plan dedupe` 已接线（无重复组 → exit 0 空计划），另加冻结 dedupe 链路（`plan → apply --expect-digest → undo`）与冻结 tag-write 链路（ffmpeg 合成 flac + `edits.json` → `plan → apply → undo` 标签复原），并断言 `receipts` dedupe 批次 `kind=dedupe` / 标签「去重清除」 |
| `tests/test_gui_write_ops.py`（新，Phase 3 Step 5；v3.2.1 **78** 项） | GUI 写入口回归：Phase 3 五处（42 项）；v3.2.1 重写 C1–C8 并新增 I/J/K 节（去重 / 隔离 / 真实写标签三入口经服务层 + 加锁、批次 kind `dedupe` / `quarantine` / `tag_write`、还原清单、锁占用零写入、无状态库降级仍持锁） |
| `tests/run_all.py` | 全绿；v3.2.1 Step 5 后实测 **61 套件**全绿 exit 0（BL-027 与同类 `test_theme_p2b.py` 均已修） |
| `dev/audit_slots_dynamic.py` | Step 5 改 GUI 接线后必跑（60 入口）；v3.2.1 Step 5 复跑 60 入口无异常 exit 0 |

不变量：`APP_VERSION` 仍 `3.2.0`（v3.2.1 补丁批次拍板「先不发版」，发版另批）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 无 Qt import。

---

## 6. 补充验收（PRD AC-P3-1~7 之外）

| 编号 | 给定 | 当 | 则 |
|---|---|---|---|
| AC-P3-8 | 已扫描库，无可改名文件 | `plan rename <dir>` | exit 0；`plan_id: null`；`items: []`；warning；**不建计划文件** |
| AC-P3-9 | 未扫描库 | `plan rename <dir>` | exit 0 + warning「先运行 scan」；不建计划文件 |
| AC-P3-10 | 计划已 `applied` | 再次 `apply <dir> <plan_id> --confirm` | exit 12 + `details.plan_state="applied"`；零写入 |
| AC-P3-11 | 计划已 `cancelled` / 已过期 | `apply` / `cancel-plan`（`show-plan` 见下注） | exit 10（`E_PLAN_CANCELLED` / `E_PLAN_EXPIRED`）；零写入 |
| AC-P3-12 | 计划文件被改坏 / 版本不符 | `show-plan` / `apply` | exit 13 `E_PLAN_INVALID`；零写入 |
| AC-P3-13 | 计划已生成 | `apply --confirm --expect-digest <错值>` | exit 11 `E_CONFIRM_MISMATCH`；零写入 |
| AC-P3-14 | 有可撤销批次 | `undo <dir> <batch_id> --dry-run` | exit 0；只读预览（将撤销 / 将跳过 + 原因）；状态库与文件字节不变 |
| AC-P3-15 | 有可撤销批次 | `undo <dir> <batch_id>`（缺 `--confirm`） | exit 11；零写入 |
| AC-P3-16 | 安全模式开启 | `plan organize <dir>` | exit 12 + `reason="safe_mode_blocks_organize"`；不建计划；源文件零改动 |
| AC-P3-17 | 安全模式开启 | `plan rename` → `apply --confirm` | 产物在 `<曲库父>/<曲库名>_安全输出/`；源文件零改动；`reversible:false`；journal 记 `copy` |
| AC-P3-18 | 设置存在但读取失败 | `plan` / `apply` | exit 12 + `reason="settings_unreadable"`；零写入；提示 `--safe-mode` |
| AC-P3-19 | 用户改过质量标记文本 | `plan rename --policy quality` | 计划使用与 GUI 相同的标记文本；`data.marks_config` 与 `settings_source` 如实声明（Step 4 追加：`data.settings_path` / `data.settings_error` 一并如实声明；`position=prefix` 亦生效） |
| AC-P3-20 | 计划生成后目标文件被改名 | `apply --confirm` | exit 12（`src_missing` / `src_changed`）；零写入；计划置 `conflict` |

> **AC-P3-11 口径澄清（Step 4 定稿，不改代码）**：本表原文把 `show-plan` 与 `apply` 并列写成 exit 10，与任务书 §错误码矩阵（`show-plan` 只有 `E_PLAN_NOT_FOUND` / `E_PLAN_INVALID` 走 10 / 13）及 Q-01（取消后保留文件供审计）冲突。as-built 与验收口径：**`apply` / `cancel-plan` 严格 10**；`show-plan` 是只读审计命令，已取消 / 已过期 / 已执行 / 已作废的计划**照常 exit 0** + warning + `state` / `effective_state` / `expired`（`tests/test_ai_cli_phase3.py` 与冻结冒烟均按此断言）。

---

## 7. 拍板记录（2026-12-27，按推荐定稿）

六项全部按推荐定稿，本设计书与 [TASK_AI_CLI_Phase3.md](../tasks/TASK_AI_CLI_Phase3.md) 已按此写死；后续若改主意，改这里并同步任务书。

| # | 问题 | **定稿** | 落地位置 |
|---|---|---|---|
| Q-01 | `cancel-plan` 是删文件还是标 `cancelled` | **标 `cancelled` 并保留文件**（可审计、`show-plan` 仍可查） | §3.2 状态机；PRD F-2 字面「删除计划记录」按 §4 偏差 #3 回写 |
| Q-02 | 其余 GUI 写入口（去重 / 隔离 / 还原 / 歌单 / 解锁）是否同期加锁 | **同期不加**：首批只锁 CLI `apply` / `undo` + GUI 五入口，其余登记为已知边界，靠指纹 + TTL 兜底，Phase 3 收尾再评估；**v3.2.1 收编去重 / 隔离区处置 / 写回标签，v3.2.2 收编剩余 `on_restore` / `on_playlist` / 格式解锁产出** | §3.3 锁覆盖矩阵；handoff 续八要写明这条边界 |
| Q-03 | `undo` 是否要求 `--confirm` | **要求**，并提供 `--dry-run` 只读预览 | §3.5 命令面、`tests/test_ai_cli_phase3.py`（AC-P3-14 / AC-P3-15） |
| Q-04 | 是否新增 `E_PLAN_INVALID`(13) | **新增**（计划文件损坏 / schema 版本不符） | §3.2、任务书范围 6；同步 `cli/errors.py` + `capabilities` + 协议套件 + `AI_CLI.md` 错误码表 |
| Q-05 | GUI 切到服务层（Step 5）是否放进 Phase 3 | **放进 Phase 3，但独立提交、独立验收**；时间盒不够就留 v3.2.x 并在 handoff 写明「两套编排、同一批原语」 | 任务书 Step 5；Step 6 文档回写 |
| Q-06 | 计划 TTL 默认值 | **1440 分钟（24h）**，`--ttl-minutes 5..10080` 可调 | §3.2、§3.5 参数表 |

**拍板带来的连带动作**（已并入任务书，不额外开条目）：

1. PRD / 计划书的 7 处偏差（§4）需要在 Phase 3 文档回写时一并修订 PRD 对应条目（US-09~US-11、EX-17、F-2、§5.4）。
2. Q-02 的已知边界要写进 `docs/handoff/INDEX.md` 续八的「未做」栏。
3. Q-04 新增错误码要同步 `cli/errors.py`、`cli/commands/capabilities.py`、`tests/test_ai_cli_protocol.py`、`docs/design/AI_CLI.md`。

---

## 8. 风险与回退

| 风险 | 影响 | 缓解 | 回退 |
|---|---|---|---|
| Step 5 触碰 GUI 写入口 | 回归面大（重命名 / 归整 / 写标签 / 撤销） | 逐入口切换、每步全量门禁 + `audit_slots_dynamic.py`；服务层与旧逻辑产出对比测试 | 每入口独立提交，可只回退单个入口 |
| 设置读错方向（把「读不到」当「安全模式关」） | CLI 直接改原文件 | `source="error"` 一律拒绝写；`--safe-mode` 显式兜底；注册表 / INI 布局已实测（§3.4），「键不存在」按默认、「读取异常」按 error | 只回退 `settings_reader.py`，写命令回到「必须 `--safe-mode` 显式传」 |
| 锁只覆盖部分入口 | GUI 其他写动作与 CLI `apply` 并发 | 指纹 + TTL 整批拒绝；锁覆盖矩阵写进 handoff | `git revert` 锁模块，apply 退回「无锁 + 指纹校验」 |
| `begin_batch` 每次整库 `.bak` | 万首库每次 apply 多几十 MB IO | 输出披露 `db_backup:true`；不改既有行为 | 无（既有行为） |
| 计划文件含绝对路径 | 隐私 | stdout 用 `--redact-paths` 脱敏（`data` 给 `rel_path`）；计划文件必须保留真实路径才能执行 | 无 |
| `msvcrt` 仅 Windows | 跨平台不可用 | 与 B-13「仅 Windows 10/11 x64」一致；非 Windows 直接 `E_INTERNAL` 并说明 | 无 |
| 嵌套子命令改动 `cli/args.py` | 影响既有 12 个命令的解析 | 只在 `COMMAND_SUBCOMMANDS` 命中的命令启用；协议套件回归 136 项 | `git revert` args 改动 |

---

## 9. Step 1 实施记录（2026-12-27）

Step 1 交付三个 Qt-free 模块 + 三套单测，**未改任何既有代码**（`core/analyzer.py`、`cli/`、GUI 全部零改动），
代码与测试一个本地提交 `216cca6`（未推送、未发版）。

| 模块 | 实测结果 |
|---|---|
| `core/settings_reader.py` | `tests/test_settings_reader.py` **46/46** |
| `core/wlock.py` | `tests/test_wlock.py` **32/32**（含跨进程 `subprocess`） |
| `core/plan_store.py` | `tests/test_plan_store.py` **81/81** |
| 门禁 | `tests/run_all.py` **58/58 套件**（基线 55 + 新增 3）；`dev/audit_slots_dynamic.py` 60 入口无异常 |

### 9.1 实施中对本设计书的三处主动偏离（已在上文 §3.2 / §3.3 同步）

| # | 原设计 | 实际落地 | 理由 |
|---|---|---|---|
| ① | `probe_write_lock` 探测「能不能拿到锁」 | **非破坏性探测**：不取锁、不建目录 / 文件、不写盘；改为「锁文件是否有 holder + 其 pid 是否存活」 | 探测若真去取锁，会让并发的 `apply` 误报 `E_LIB_LOCKED`(14)——`doctor` 变成写操作的干扰源 |
| ② | 低层直接抛统一 `WriteOpError(code, message, details)` | 低层抛**类型化异常**（`LockBusy` / `LockUnavailable` / `Plan*Error`），都带 `.code` + `.details`；`WriteOpError` 统一包装留到 **Step 2** 服务层 | core 低层不该依赖 CLI 的错误类型；类型化异常在 GUI 侧也能直接用；服务层仍统一成一个出口，CLI 映射不变 |
| ③ | 锁「第 1 字节」 | **锁区落在 EOF 之外**（`LOCK_OFFSET=65536`），holder 诊断 JSON 写文件前部、上限 4096 字节；放锁后清空 holder、锁文件保留 | Windows 字节范围锁是**强制锁**：锁住第 0 字节后，其他句柄**读**该文件直接 `PermissionError`（探针实测），`doctor` 与 `LockBusy.details.holder` 会全部拿不到信息。锁在 EOF 之外互斥照旧、诊断人人可读 |

### 9.2 落地确认的不变量

- `APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`（计划走文件式存储，不升 schema）；`core/analyzer.py` 零改动。
- 三个新模块 Qt-free（导入后 `sys.modules` 无 `PyQt6` / `widgets`；源码不 import Qt / GUI 模块、不出现 `QSettings`）；`settings_reader` 只读（不写注册表、不写设置文件）。
- 计划文件只落在 `<root>/.soniccheck/ai/plans/`，`core.scanner` 已排除 `.soniccheck`（计划不会被当音频枚举）。
- `wlock` 只在持锁期间写锁文件前部的诊断 JSON；`probe_write_lock` 全程零写入。

---

## 10. Step 2 实施记录（2026-12-27）

Step 2 交付 `core/write_ops.py`（Qt-free、不 import `cli/`）+ `tests/test_write_ops_core.py`，**零既有文件改动**；
代码与测试一个本地提交 `9bbb78f`（未推送、未发版）。

| 交付 | 实测结果 |
|---|---|
| `core/write_ops.py` | 计划构建 / 前置校验 / 执行 / 撤销四组入口 + `WriteOpError` 统一出口 |
| `tests/test_write_ops_core.py` | **96/96**（A~I 九组：常量与 Qt-free 审计、草稿、落盘、指纹与冲突、记账口径、零写入门禁、undo、安全映射） |
| 门禁 | `tests/run_all.py` **59 套件**（基线 58 + 新增 1；唯一失败为已知 **BL-027** `test_theme_p2d.py` 解释器退出阶段偶发 access violation，单跑 22/22）；`dev/audit_slots_dynamic.py` 60 入口无异常 |

### 10.1 实际落地的服务层入口（§3.1 的超集）

| 入口 | 作用 |
|---|---|
| `plan_rename(root, items, policy="quality", *, settings=None, safe_mode_override="auto")` | 重命名草稿（`quality` / `title-artist` / `artist-title`），与 `build_rename_plan` / `build_tag_rename_plan` 等价 |
| `plan_organize(root, items, template, *, settings=None, safe_mode_override="auto")` | 归整草稿；安全模式直接拒绝 |
| `create_plan(root, draft, *, ttl_minutes=1440, versions=None)` | 草稿 → 计划文件（空计划不落盘） |
| `fingerprint_ops(ops)` / `verify_plan(plan, *, safe_mode=False, safe_root="", root="")` | 指纹采集与全量前置校验（纯只读） |
| `apply_plan(db, plan, *, safe_mode=False, safe_root="")` | 执行 + 记账（调用方保证已持锁、已过指纹校验） |
| `run_apply(root, plan_id, *, confirm=False, expect_digest="", safe_mode_override="auto", settings=None, db=None)` | 按 §3.6 零写入顺序跑完整流程 |
| `preview_undo(db, batch_id, entry_ids=None)` / `undo_batch(db, batch_id, entry_ids=None)` | 撤销预览 / 执行（调用方保证已持锁） |
| `run_undo(root, batch_id, *, dry_run=False, entry_ids=None, safe_mode_override="auto", settings=None, db=None)` | 撤销入口；`dry_run` 只读、不加锁 |
| `readonly_db(root)` | 只读状态库句柄（`undo --dry-run` 用，不建库、不 checkpoint） |
| `safe_output_root(root)` / `safe_map(path, root, safe_root="")` | 安全输出目录与映射（与 GUI `_safe_root` / `_safe_map` 同口径） |

### 10.2 实施中对本设计书的扩展与偏离

| # | 原设计 | 实际落地 | 理由 |
|---|---|---|---|
| ① | §3.1 只列最小签名（`apply_plan` / `undo_batch` 等），零写入顺序由 CLI 编排 | 服务层**补了全流程入口** `run_apply` / `run_undo` / `create_plan` / `readonly_db` | 「服务层只负责按什么顺序、调哪个原语」应落在 `core/`；CLI（Step 3）只做参数解析与 envelope，避免零写入顺序在两处各写一遍 |
| ② | `plan_*` 不带设置入参 | 增加关键字 `settings` / `safe_mode_override` | 测试与 CLI 都能显式注入设置，避免读真实注册表；默认仍走 `read_user_settings()` |
| ③ | §3.4 只写 `plan` / `apply` / `undo` 在设置读不到时拒绝 | 落地一致，并补一条：**显式 `--safe-mode on\|off` 可放行**（`safe_mode_source="override"`） | §3.4 原文已写「提示可用 `--safe-mode on\|off` 显式覆盖」，落到代码即此口径 |
| ④ | 未定义安全模式下的 `undo` | **安全模式拒绝执行撤销**（`E_STATE_CONFLICT` + `reason="safe_mode_blocks_undo"`），`--safe-mode off` 显式放行；`--dry-run` 预览不受限 | 撤销会把文件移回原位 = 改曲库原文件，与 D-06「CLI 不能比 GUI 更敢动原文件」同向；**新增待拍板项 Q-07** |
| ⑤ | 未定义整批 `undo` 时「已撤销 / 原条目失败 / 不可逆」条目的呈现 | 服务层补齐跳过明细（预览四类全补；执行只补注定撤不了的三类，避免与 `failed` 重复计数） | `build_receipt_undo_plan` 整批路径会静默丢掉这些条目，命令会输出「0 成功 0 失败 0 跳过」，用户看不出原因；**新增待拍板项 Q-08** |
| ⑥ | 记账失败未定义 | `record_ops` / `end_batch` 抛 `sqlite3.Error` 时**记 `notes` + `journal_error` 并照常返回**，不抛 | 文件此时已移动完成，抛错会让命令看起来像「没执行」；批次已开，必须收口 |
| ⑦ | 指纹缺失未定义 | 计划条目缺 `src_size` / `src_mtime` 时按 `src_changed` 冲突处理（fail-closed） | 指纹缺失就无法证明「文件未变」，宁可整批拒绝 |

### 10.3 落地确认的不变量

- 零既有文件改动（`core/analyzer.py`、`cli/`、GUI 全部未动）；`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`。
- `core/write_ops.py` Qt-free（AST 审计：无 `cli` / `PySide*` / `PyQt*` 导入、无 Qt 符号；导入后 `sys.modules` 无 `PySide*`）。
- 计划草稿阶段零写入（不建 `.soniccheck`、不碰业务文件）；`apply` 前置任一失败都不 `begin_batch`、不建状态库、不碰业务文件（冲突时只允许「计划置 `conflict`」这一处元数据写入）。
- 安全模式：rename 记 `ACTION_COPY` + `reversible=False`，原文件零改动；organize 与 undo 执行拒绝。

### 10.4 新增拍板项（Step 2 引入，2026-12-27 按推荐拍板）

| # | 问题 | 服务层现状 | 拍板 |
|---|---|---|---|
| Q-07 | 安全模式下 `undo` 是否拒绝执行 | 拒绝（`E_STATE_CONFLICT` + `reason="safe_mode_blocks_undo"`），`--safe-mode off` 放行，`--dry-run` 不受限 | **已拍板：保留拒绝**。撤销本质是改原文件，与 organize 拒绝同向；Step 3 已在 `undo` 退出码矩阵登记 12，并在 `capabilities.conventions.safe_mode` 写明「organize 与 undo 执行直接拒绝（12）」 |
| Q-08 | `undo` 是否对整批补齐「已撤销 / 原条目失败 / 不可逆」跳过明细 | 已补（预览四类、执行三类） | **已拍板：保留补齐**。只影响 `skipped` 明细，不改 `ok` / `failed` 计数；Step 3 `undo` envelope 已透出 `skipped[]` |

---

## 11. Step 3 实施记录（2026-12-27）

Step 3 交付 CLI 六命令接线（`plan rename|organize` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`），**服务层四个模块零改动**；
代码与测试一个本地提交、文档一个本地提交（未推送、未发版）。

| 交付 | 实测结果 |
|---|---|
| `cli/args.py` | 18 个 `IMPLEMENTED`；六命令参数面；`COMMAND_SUBCOMMANDS={"plan":("rename","organize")}` / `PLANNED_SUBCOMMANDS` / `SUBCOMMAND_BRIEFS` / `subcommand_specs()`；`PLANNED={}`；位置参数支持 `type=int` 与 `metavar`；新增 spec 类型 `string_list`（`action="append"`，用于 `--rel-path` / `--entry`） |
| `cli/errors.py` | 注册 `E_PLAN_INVALID`(13, retryable=False) |
| `cli/app.py` | 注册 18 个命令；help envelope 增 `planned_subcommands` |
| `cli/commands/{plan,plans,show_plan,apply,undo,cancel_plan}.py` + `cli/commands/_write.py` | 新增 7 个文件（`_write.py` 为 CLI 侧共用适配：`to_cli_error` / `rel_or_abs` / `item_dict` / `skip_dict` / `conflict_dict` / `load_items`） |
| `cli/commands/capabilities.py` | 每个命令统一带 `read_only` / `writes` / `writes_files` / `writes_state_db` / `writes_plan_file` + `subcommands`；六命令退出码；`write_operations.available=["rename","organize"]`；`conventions` 补 `write_ops` / `lock` / `safe_mode`；`safety` 补 `write_requires_confirm` / `lock_before_write` |
| `cli/commands/doctor.py` | `_lock_check` 改用 `core.wlock.probe_write_lock`（非破坏性），状态 `absent` / `free` / `held` / `unavailable` |
| 端到端冒烟（临时脚本，可弃） | **47/47**（六命令全链路、零写入门禁、失败路径脱敏、doctor 锁）+ **12/12**（安全模式 apply / 安全模式 undo 拒绝 / 锁占用 / 指纹冲突） |
| 既有测试同步 | `tests/test_ai_cli_protocol.py` **156/156**、`tests/test_ai_cli_phase2b.py` **87/87**（18 命令、`planned` 清空、写命令标记、`plan` 二级子命令、doctor 锁不再是 `not_implemented`） |
| 门禁 | `tests/run_all.py` **59 套件全绿**（本次已知 BL-027 未复现）；`dev/audit_slots_dynamic.py` **60 入口**无异常 |

### 11.1 命令面 as-built（与 §3.5 一致，补充 envelope 要点）

| 命令 | 位置参数 | 选项 | 写入面 | 退出码 | `data` 关键字段 |
|---|---|---|---|---|---|
| `plan rename` | `<dir>` | `--policy quality\|title-artist\|artist-title`、`--verdict`（可重复）、`--rel-path`（可重复）、`--search`、`--ttl-minutes`（5~10080） | 只写计划文件 | 0 / 2 / 12 / 13 / 20 | `subcommand` / `plan_id` / `saved` / `state` / `plan_path_rel` / `ttl_minutes` / `filters` / `stats{has_db,scanned,matched,missing_on_disk}` / `total` / `items[]` / `skipped[]` / `notes[]` |
| `plan organize` | `<dir>` | `--template`（默认 `DEFAULT_TEMPLATE`）、范围参数同上、`--ttl-minutes` | 只写计划文件 | 0 / 2 / 12 / 13 / 20 | 同上（`params.template`） |
| `plans` | `<dir>` | `--all`（含终态） | 只读 | 0 / 2 / 13 / 20 | `plans[]{plan_id,kind,state,effective_state,expired,total,skipped,batch_id,plan_digest,path_rel}` |
| `show-plan` | `<dir> <plan_id>` | `--items-limit` | 只读 | 0 / 2 / 10 / 13 / 20 | 计划全量 + `items[]`（可截断 `items_truncated`）+ `conflicts[]` |
| `apply` | `<dir> <plan_id>` | `--confirm`（必填）、`--expect-digest`、`--safe-mode auto\|on\|off` | 业务文件 + 状态库 + 计划文件 | 0 / 2 / 6 / 10 / 11 / 12 / 13 / 14 / 20 / 130 | `batch_id` / `total` / `applied` / `failed` / `journal_action` / `reversible` / `db_backup` / `safe_mode` / `safe_root` / `undo_hint` / `notes[]`；`failed>0` → `E_PARTIAL_FAILED`(6) 且 `data=null`，明细在 `error.details` |
| `undo` | `<dir> <batch_id>` | `--confirm`、`--dry-run`、`--entry <source>:<id>`（可重复，source ∈ journal/decision）、`--safe-mode` | 业务文件 + 状态库 | 0 / 2 / 6 / 10 / 11 / 12 / 13 / 14 / 20 / 130 | `undo_batch_id` / `dry_run` / `entry_ids[]` / `total` / `ok` / `failed` / `skipped[]` / `will_undo[]`（预览）/ `safe_mode` / `safe_mode_source` |
| `cancel-plan` | `<dir> <plan_id>` | 无 | 只改计划文件状态 | 0 / 2 / 10 / 12 / 13 / 20 | `state="cancelled"` |

### 11.2 实施中对本设计书的偏离（7 项）

| # | 原设计 | 实际落地 | 理由 |
|---|---|---|---|
| ① | §3.5 未规定 envelope 里的路径形态 | 条目 / 跳过 / 冲突一律给**相对路径**（`src_rel` / `dst_rel` / `path_rel`）；计划文件内仍存绝对路径 | §8 隐私口径要求 stdout 不外泄曲库根；`--redact-paths` 之外再降一档暴露面 |
| ② | §3.5 未规定状态库陈旧行 | `plan` 侧**剔除磁盘上已不存在的状态库行**并给 `missing_on_disk` warning | `core.renamer.build_rename_plan` 不校验源文件是否存在，陈旧行会生成必然冲突的计划 |
| ③ | §3.5 退出码矩阵未含安全模式 undo 拒绝与「已执行 / 已作废计划」 | `undo` 声明含 12（Q-07）、`cancel-plan` 声明含 12 | 实际行为已如此，AI 需按声明判断 |
| ④ | §3.2 计划文件 `params` 未限定内容 | 计划文件 `params` 只存 `policy` / `template`；范围过滤 `filters` 只进 envelope | 过滤条件是「这次查询」的语境，不是计划的执行前提 |
| ⑤ | §3.5 `--rel-path` 未定义匹配语义 | **精确路径或目录前缀**（`sub` 命中 `sub/b.flac`） | 与 `--search`（子串、不区分大小写）分工明确 |
| ⑥ | §3.5 未定义 `--dry-run` 与 `--confirm` 同给 | 以**预览为准**（不执行），`notes` 写明 | 预览是更弱的动作，不应因多给一个旗标而升级为执行 |
| ⑦ | §3.3 未定义 `doctor` 锁被占用时的 `ok` | `held` 时 `ok` 仍为 `true`，另给 `writes_blocked:true` + hint | 锁占用是瞬时状态，不是环境故障 |

### 11.3 读码结论（影响实现，勿在后续步骤里推翻）

1. `build_rename_plan` 不校验源文件是否存在 → 见偏离 ②；`build_organize_plan` 会自行跳过「文件不存在」条目。
2. 伴随 `.lrc` 会进同一份计划：`--search` 命中 1 行可能产出 2 条 item（音频 + 歌词）。
3. `apply` 带正确 `--expect-digest` 即**真的执行**，不是门禁；`--expect-digest` 是「计划未被掉包」的校验。
4. `cli/app.py` 只在成功路径按 `data["root"]` 自动登记脱敏根，**失败路径不会** → 六个写命令自己调 `ctx.add_redact_root(str(root))`。

### 11.4 落地确认的不变量

- `core/write_ops.py` / `core/plan_store.py` / `core/wlock.py` / `core/settings_reader.py` **零改动**；`cli/` 无 Qt import；`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变。
- 零写入实测：缺 `--confirm`（11）、`--expect-digest` 不符（11）、锁占用（14）、指纹冲突（12）四类前置失败，业务文件与状态库快照均未变。
- 计划状态机：`created` 才能 apply；重复 apply → 12 / 已取消 → 10 / 已执行 → 12；冲突时计划置 `conflict`（唯一允许的元数据写入）。
- 安全模式：rename 复制到 `<曲库父>/<曲库名>_安全输出`、源零改动、`reversible=false`、`journal_action="copy"`；organize 与 undo 执行拒绝（12）；`--dry-run` 预览不受限。
- `plans` / `show-plan` 只读打开状态库，不建 `.soniccheck`、不 checkpoint。

### 11.5 Step 5 / Step 6 待办（Step 5 已完成）

- ~~Step 5：GUI 四类写入口切服务层 + 加锁~~ → **已完成**（2026-12-27，见 §13）。实际覆盖**五处**入口：改名 / 归整切 `apply_plan`，回执撤销切 `preview_undo` + `undo_batch`，写标签与「撤销上一批」因服务层无对应入口 / 语义不同**只加锁**；
- ~~Step 6：文档收尾（`docs/design/AI_CLI.md` as-built、`docs/guide/ONBOARDING.md`、handoff 归档）~~ → **已完成（2026-12-27）**：`docs/design/AI_CLI.md` 升为含 Phase 3 的 as-built，`docs/guide/ONBOARDING.md` 补 Phase 3，PRD 升 v1.3 回写 7 处偏差，计划书 §5.4 回写，ROADMAP v0.15，handoff 续十四。

---

## 12. Step 4 实施记录（2026-12-27）

### 12.1 交付物

| 产物 | 说明 |
|---|---|
| `tests/test_ai_cli_phase3.py`（新） | AC-P3-1~20 命令面侧正式验收套件，**313 项全绿**；素材在临时目录合成（直接写状态库行，不依赖 ffmpeg），配置目录用 `SONICCHECK_CONFIG_DIR` + 便携指针（`portable_root.txt` + `portable.json` + `settings.ini`）隔离，不碰真实注册表与真实曲库 |
| `tests/test_ai_cli_frozen.py`（改） | 18 命令 + `planned` 清空 + 写命令面声明；新增写命令冻结冒烟（源解释器造已扫描曲库 → 冻结 exe 走完 plan → apply → undo → organize → cancel-plan → dedupe），**41 项全绿** |
| `dist/SonicCheckCLI/`（重打包） | 51.2 MB / 113 文件，**不带 ffmpeg / ffprobe**（Q8） |
| `core/write_ops.py` / `cli/commands/plan.py` / `cli/commands/apply.py`（改） | 三处 AC 驱动的改动，见 §12.2 |

### 12.2 三处 AC 驱动的代码改动（验收暴露，非设计变更）

| # | 改动 | 触发 AC | 说明 |
|---|---|---|---|
| ① | `core/write_ops.py::_draft()` 追加 `settings_source` / `settings_path` / `settings_error`；`cli/commands/plan.py` 的 `data` 同步输出 | AC-P3-19 | 「`settings_source` 如实声明」原先只在服务层 `describe()` 里有，命令面拿不到；`tests/test_write_ops_core.py` 不断言 draft 精确键集合，96/96 未受影响 |
| ② | `cli/commands/plan.py` 未扫描曲库追加 warning「先运行 scan <dir> 再生成计划」 | AC-P3-9 | 原先只有通用「空计划」warning，AI 读 envelope 判断不出该先 `scan`；仍 exit 0 + 不落盘 + 不建 `.soniccheck` |
| ③ | `cli/commands/apply.py` 新增 `_relativize_details()`：`E_STATE_CONFLICT` 的 `details.conflicts[]` 统一过 `conflict_dict`（`path_rel` / `dst_rel`） | AC-P3-20 + §11.2 偏离 ① | 服务层冲突项带绝对路径（执行要用），但 envelope 口径是相对路径；原先只有 `show-plan` 相对化，`apply` 失败路径把绝对路径直接打到 stdout。改后与 `show-plan` 同口径 |

### 12.3 验收结果（逐条，证据均在 `tests/test_ai_cli_phase3.py`）

| AC | 结果 | 实测证据 |
|---|---|---|
| AC-P3-1 | ✅ | 计划落盘 + 业务文件与状态库零改动；`plans` / `show-plan` 复核摘要与条目一致 |
| AC-P3-2 | ✅ | 缺 `--confirm` → 11 + 零写入（details 给 `plan_id` / `plan_digest` / `total`） |
| AC-P3-3 | ✅ | 改目标后 apply → 12 + 零写入 + 计划置 `conflict` |
| AC-P3-4 | ✅ | 正常 apply → 0 + `batch_id` + 落盘文件名与计划 `dst` 一致 + `receipts` 记 1 批 3 条 |
| AC-P3-5 | ✅ | `undo --confirm` → 文件复原 + `ok` / `failed` / `skipped`；重复撤销全跳过（Q-08） |
| AC-P3-6 | ✅ | 父进程持锁 → 14 + 零写入 + `doctor` 非破坏性报 `held`；两进程竞争恰好一个 exit 0、文件各改名一次、只记一批 |
| AC-P3-7 | ✅ | 安全模式 rename → 安全输出目录 + 源零改动 + `reversible:false` |
| AC-P3-8 | ✅ | 已扫描无可改名 → 0 + `plan_id:null` + 不落盘 + skipped「已是目标名」 |
| AC-P3-9 | ✅ | 未扫描库 → 0 + warning「先运行 scan」+ 不建 `.soniccheck` |
| AC-P3-10 | ✅ | 已 applied 再 apply → 12 + `plan_state="applied"` + 零写入 |
| AC-P3-11 | ✅ | `apply` / `cancel-plan` → 10；`show-plan` 0 + warning（口径见 §6 注） |
| AC-P3-12 | ✅ | 损坏四形态（非法 JSON / 摘要不符 / schema 不符 / 缺字段）→ 13 + 零写入 + `plans --all` 如实列 `invalid` |
| AC-P3-13 | ✅ | `--expect-digest` 错值 → 11 `E_CONFIRM_MISMATCH` + 零写入 |
| AC-P3-14 | ✅ | `undo --dry-run` → 0 + 只读预览 + 字节不变（含不给 `--confirm` 也放行） |
| AC-P3-15 | ✅ | `undo` 缺 `--confirm` → 11 + 零写入 |
| AC-P3-16 | ✅ | 安全模式 `plan organize` 与 `apply organize` → 12 + `safe_mode_blocks_organize` + 不建计划 + 源零改动 |
| AC-P3-17 | ✅ | 安全模式 rename apply → `<曲库名>_安全输出` + 源零改动 + `copy` + `reversible:false`；`undo` 执行被拒（Q-07）、预览与 `--safe-mode off` 放行 |
| AC-P3-18 | ✅ | 设置读失败 → plan / apply 12 + `settings_unreadable` + 零写入 + hint 提示 `--safe-mode`；`--safe-mode off` 显式放行（来源记 `override`） |
| AC-P3-19 | ✅ | 自定义标记（后缀 / 前缀）生效 + `marks_config` / `settings_source` 如实声明 |
| AC-P3-20 | ✅ | `src_changed` / `src_missing` / `dst_exists` / `parent_conflict` → 12 + 零写入 + 计划置 `conflict` + 失败后写锁已释放 |

### 12.4 门禁实测（2026-12-27）

| 门禁 | 结果 |
|---|---|
| `tests/test_ai_cli_phase3.py` | **313/313** |
| `tests/test_ai_cli_frozen.py`（新包） | **41/41** |
| `tests/test_ai_cli_protocol.py` | 156/156 |
| `tests/test_ai_cli_phase2b.py` | 87/87 |
| `tests/test_write_ops_core.py` | 96/96 |
| `tests/test_settings_reader.py` / `test_wlock.py` / `test_plan_store.py` | 全绿（46 / 32 / 81 基线未变） |
| `tests/run_all.py` | **60 套件**：59 绿 + 已知 BL-027 `test_theme_p2d.py` 解释器退出阶段偶发崩溃（单跑 22/22 全绿、断言无失败，非本步引入） |
| `dev/audit_slots_dynamic.py` | 60 入口无异常 |
| 冻结包 | 51.2 MB / 113 文件；`ffmpeg*.exe` 0 个 |

### 12.5 落地确认的不变量（Step 4 追加）

- 零写入实测面：缺 `--confirm`(11) / 摘要不符(11) / 锁占用(14) / 指纹冲突四类(12) / 已执行(12) / 已取消(10) / 已过期(10) / 计划损坏四形态(13) / 设置读不到(12) / 安全模式 organize 与 undo 拒绝(12) —— 业务文件与状态库快照均未变；冲突场景唯一允许的写入是「计划置 `conflict`」，且失败后写锁必定已释放（`probe_write_lock` 断言）。
- `.soniccheck/write.lock` 属协调产物：取锁必然创建，不计入「零写入」；放锁后清空持有者，`doctor` 报 `free`。
- 安全模式 apply 会正常记账 `copy` 批次并留整库 `.bak` → AC-P3-17 的「源零改动」只针对**业务文件**。
- `plan_digest` 不含 `created_at` / `expires_at` / 指纹 → 改写计划文件 `expires_at` 即可制造过期而不触发 `E_PLAN_INVALID`。
- 执行期单条失败 → `E_PARTIAL_FAILED`(6)：`data=null`，明细 / `batch_id` / `undo_hint` 在 `error.details`；已成功条目不回滚；计划仍置 `applied`；`undo` 复原成功条目并把失败条目列入 skipped。
- 并发：两进程同时 `apply` 同一计划 → 恰好一个 exit 0，落败者 `E_LIB_LOCKED`(14) 或 `E_STATE_CONFLICT`(12)；文件各改名一次、只记一个批次。

### 12.6 未决 / 挂账

- （Step 4 当时）Step 5（GUI 四类写入口切服务层 + 加锁）、Step 6（文档收尾）未开工 → Step 5 已于同日完成，见 §13；Step 6 已于同日完成（PRD v1.3 回写 7 处偏差、AI_CLI as-built 含 Phase 3）；
- 推送、v3.1.1 / v3.2.0 发版未获批准；`docs/skill/`、`ui-design-runs/` 未入库；
- BL-027（`test_theme_p2d.py` 偶发退出崩溃）、BL-008（二态→六态）、BL-022 仍挂账；与 PRD / 计划书的 7 处偏差已于 2026-12-27 回写 PRD v1.3 / 计划书 §5.4。

---

## 13. Step 5 实施记录（2026-12-27）

### 13.1 交付物

| 产物 | 说明 |
|---|---|
| `core/write_ops.py`（改） | 追加 `ops_to_items()`（已进 `__all__`）与 `apply_plan()` 四个**可选**参数 `journal_action` / `begin_note` / `end_summary` / `with_results`；**默认值与 CLI 行为完全一致**（`tests/test_write_ops_core.py` 新增 J 节 8 项，96 → **104/104**） |
| `app_controllers.py`（改） | 新增模块级 `_GuiWriteLock` + 控制器 `_write_root()` / `_write_lock()`；五处写入口切换 / 加锁（见 §13.2） |
| `tests/test_gui_write_ops.py`（新） | GUI 写入口回归 **42/42**：A 改名（标签改名 / 一键重命名 / 安全模式）、B 归整、C 写标签、D 撤销上一批、E 回执条目 / 整批撤销、F 五入口锁互斥零写入、G GUI 计划与 CLI 草稿同源、H 无状态库降级 |
| `tests/test_slot_refs.py`（改） | 登记新类 `_GuiWriteLock`（静态槽链审计 51 类 / 561 方法全绿） |

### 13.2 五处入口的切换口径（逐条）

| 入口 | Step 5 做法 | 保持不变 |
|---|---|---|
| `_run_rename_plan`（一键重命名 / 标签改名 / AI 命名建议） | 计划构建与确认对话框仍在 GUI；**执行 + 记账改调 `write_ops.apply_plan`**（`kind="rename"`、`journal_action=_JOURNAL_BY_NAME`、`begin_note=""`、`end_summary=lambda`、`with_results=True`），外层加锁 | 逐条日志、表格 / `_results` 同步、安全模式复制到 `<曲库名>_安全输出`、AI 命名的自定义 `stem_fn` |
| `_organize_move` | 同上，`kind="organize"`、`journal_action=ACTION_ORGANIZE` | 模板校验、预览对话框、相对路径日志、表格同步 |
| `_organize_tag_write` | **只加锁**（服务层无 tag-write 入口，编排仍是 `core.tag_writer` 原语） | 备份目录、`record_tag_writes`、日志与缓存刷新 |
| `on_undo_batch` | **只加锁**（journal 反向操作语义与服务层 receipt 路径不同） | `build_undo_plan` / `execute_undo`、确认弹窗、撤销副作用 |
| `_apply_receipt_undo` | 预览与执行改调 `write_ops.preview_undo` / `undo_batch`（与 CLI `undo` 同一服务层），执行阶段加锁 | 确认弹窗文案结构、`_finish_undo_side_effects`、日志 |

### 13.3 锁包装 `_GuiWriteLock`

- 与 CLI `apply` / `undo` 共用 `core.wlock.library_write_lock`；`command="GUI <动作>"` 写进持有者诊断，CLI / `doctor` 能看到是谁占着。
- 四类拒绝（`LockBusy` / `LockUnavailable` / 锁层其他异常 / 曲库根为空）一律 **日志 + `QMessageBox.warning` + 零写入返回**，**绝不静默降级成无锁写**。
- 确认对话框一律在锁外（不占着锁等用户）；写阶段才取锁，`execute_undo` / `execute_receipt_undo` 逐条校验，绝不覆盖。
- 同进程第二个句柄也会 `EACCES`，因此五处入口**互不嵌套**（`run_all` 61 套件 + `audit_slots_dynamic` 60 入口已验证无死锁 / 无重入）。

### 13.4 有意的行为差异（需知情）

1. **状态库可用但 `begin_batch` 失败**：旧 GUI 降级为「不记账继续改名」，新路径由 `apply_plan` 抛 `E_INTERNAL` → 整体拒绝并提示（避免产生无 journal 的孤儿改名，视为更安全的有意变更）。**无状态库**（`db is None`）仍保留旧降级路径（不记账直接执行，仍持锁）。
2. **整批回执撤销的跳过明细变多**：服务层 `preview_undo` / `undo_batch` 会补齐「已撤销 / 原条目失败 / 不可逆 / 当前无法撤销」四类明细，确认弹窗「另有 N 项将被跳过」与末尾「跳过 N」计数可能比旧 GUI 大。
3. **GUI 不加指纹校验门**：CLI 的 `verify_plan` 是因为由 AI 驱动；GUI 行为不变优先，登记为边界。

### 13.5 门禁实测（2026-12-27）

| 门禁 | 结果 |
|---|---|
| `tests/test_gui_write_ops.py`（新） | **42/42** |
| `tests/test_write_ops_core.py` | **104/104**（96 + J 节 8） |
| `tests/test_rename_flow.py`（端到端改名） | 6/6 |
| `tests/test_receipts.py` / `test_receipts_ui.py` / `test_workbench_ui.py` | 63/63、32/32、33/33 |
| `tests/test_journal_undo.py` / `test_organizer.py` / `test_tag_writer.py` / `test_file_ops.py` | 20 项、33/33、31/31、全绿 |
| `tests/test_wlock.py` / `tests/test_slot_refs.py` | 32/32；静态审计 51 类 561 方法 |
| `tests/test_ai_cli_phase3.py` / `test_ai_cli_frozen.py` / `test_ai_cli_protocol.py` | 313/313、41/41、156/156（服务层扩展对 CLI 零影响） |
| `tests/run_all.py` | **61 套件全绿**（BL-027 `test_theme_p2d.py` 本轮未复现，22/22） |
| `dev/audit_slots_dynamic.py` | **60 入口**无异常 |

### 13.6 落地确认的不变量（Step 5 追加）

- 五类 GUI 写入口与 CLI `apply` / `undo` 互斥：外部持锁时 GUI **零写入**（业务文件与状态库快照不变），且必定给出提示。
- 改名 / 归整的记账口径与 Step 4 之前逐字一致（batch kind = `rename` / `tag_rename` / `organize` / `copy`，摘要文案不变，条目可撤销性不变；安全模式仍强制 `copy` + `reversible=false`）。
- 服务层扩展对 CLI 零影响：默认参数下 `apply_plan` 不返回 `results`、批次文案仍为 `CLI <kind>：成功 N，失败 M`。
- GUI 计划与 CLI 草稿同源：`ops_to_items(build_*(...))` 与 `plan_rename` / `plan_organize` 的 items 逐条一致（`src` / `dst` / `kind` / `reason`）。
- 写锁不泄漏：每次写操作后 `probe_write_lock` 报 `locked=false`（放锁清空持有者）。

### 13.7 未决 / 挂账

- ~~Step 6（文档收尾：`docs/design/AI_CLI.md` as-built、ONBOARDING、handoff 归档）未开工~~ → **已完成（2026-12-27）**，见 `docs/tasks/TASK_AI_CLI_Phase3.md` Step 6 记录；
- Q-02 登记的「其余 GUI 写入口不加锁」：v3.2.1 Step 5 已收编去重 / 隔离区处置 / 写回标签（见 §14.3）；**v3.2.2 Step 1 已收编剩余 `on_restore` / `on_playlist` / 格式解锁产出（见 §15.1），无未加锁 GUI 写入口**；
- 推送、v3.1.1 / v3.2.0 发版未获批准；`docs/skill/`、`ui-design-runs/` 未入库；BL-008 / BL-022 仍挂账；与 PRD / 计划书的 7 处偏差已回写（PRD v1.4 / 计划书 §5.4）。
- ~~BL-027 仍挂账~~ → 已在 v3.2.1 Step 1 修复（`c983a9d`；同类 `test_theme_p2b.py` 在 Step 5 顺手修复 `98b3add`）。

---

## 14. v3.2.1 补丁批次实施记录（2026-12-29，BL-005 + Q7）

> 权威任务书：[TASK_v3.2.1_BL-027与BL-005.md](../tasks/TASK_v3.2.1_BL-027与BL-005.md)；Q1~Q8 全按推荐拍板（§5.1），本批**先不发版**（`APP_VERSION` 仍 `3.2.0`；`docs/release/release_notes_v3.2.1.md` 未写）。
> 实施提交（均在本地 `main`，推送待所有者批准）：Step 2 服务层 `38f3458` + 记录 `3aad81f`；Step 3 CLI `c61fea0` + 记录 `fda6a98`；Step 4 验收 `e32085c` + 记录 `085bf80`；Step 5 GUI `98b3add` + 记录 `a17453d`；Step 6 文档见任务书 §10。

### 14.1 服务层扩展（`core/write_ops.py` / `core/plan_store.py` / `cli/dupdetect.py`）

| 项 | 口径 |
|---|---|
| `ALLOWED_KINDS` | `("rename", "organize", "dedupe", "tag-write")`（`build_record` 与 `_validate_record` 双重校验） |
| `plan_dedupe(root, groups, *, settings=None, safe_mode_override="auto")` | `params={"keep_strategy":"score"}`；入参为 `core.deduper.DupGroup` 列表（不重新判重，调用方须与只读 `duplicates` 同源）；走 `build_clear_plan` → `move_ops_to_items`（`group_label` → 条目 `reason`）；安全模式**直接拒绝**（`E_STATE_CONFLICT` + `reason="safe_mode_blocks_dedupe"`） |
| `plan_tag_write(root, edits, *, settings=None, safe_mode_override="auto")` | 入参为 `TagEdit` 或同名字段 dict（`filepath` 须为库内绝对路径）；走 `build_write_plan`；编辑字段落 **`params.edits`**（参与 `plan_digest`）；内容指纹落**顶层 `fingerprints`**（`create_plan(..., versions=...)` 注入，不进摘要）；安全模式直接拒绝（`safe_mode_blocks_tag_write`） |
| `move_ops_to_items(ops)` | 公开导出（`__all__`）；`plan_dedupe` 内部与 GUI 隔离区处置共用 |
| 计划条目（tag-write） | `dst = src`（`plan_store._normalize_items` 要求 `dst` 非空，Q5 实现方式修正见任务书 §11.6）；`verify_plan` 对 `kind="tag-write"` 按顶层 `fingerprints[src]` 的 sha256 校验当前文件，**缺指纹 fail-closed**，不判 `dst_exists` / `parent_conflict` |
| `apply_plan(..., batch_kind="")` | 批次表 `batches.kind` 与 journal 条目 `action` 解耦：`batch_kind` 留空时 dedupe（非安全模式）记 **`"dedupe"`**，其余同 `journal_action`（tag-write → `tag_write`、rename/organize 不变）；GUI 隔离区处置显式传 `batch_kind="quarantine"`（journal 仍 `move`）；dedupe 的 journal 动作仍是 `ACTION_MOVE`，undo 走通用反向 rename |
| dedupe 执行收货 | `execute_move_plan` → `record_ops(ACTION_MOVE)` → `record_restore_map(<root>/_待清除/, moved)`；还原清单写失败进 `notes` 不影响已移动文件 |
| tag-write 执行收货 | 专用分支 `_apply_tag_write`：按 `params.edits` 重算 `build_write_plan` → `execute_write_plan`（备份到 `<root>/.soniccheck/tag_backups/batch_<id>/`，读回校验再 `os.replace`）→ `record_tag_writes`（保留 `post_sha256`，撤销侧 `parse_post_hash` 可校验）→ `refresh_track_cache`；`with_results=True` 时每行增 **`backup`**（备份文件实路径） |
| `cli/dupdetect.py` | 新增 Qt-free 入口 `discover_dup_groups(root, conn)`（`discover_duplicates` 改消费它，输出逐字节不变）；`plan dedupe` 与 `duplicates` 同源分组 |

### 14.2 CLI 接线（`cli/args.py` / `cli/commands/plan.py` / `cli/tag_edits.py`）

- `COMMAND_SUBCOMMANDS["plan"] = ("rename", "organize", "dedupe", "tag-write")`；`PLANNED_SUBCOMMANDS = {}`；`PLANNED` 仍空；`capabilities.write_operations.available = ["rename","organize","dedupe","tag-write"]`、`not_implemented = []`、`planned_subcommands = {}`；错误码仍 26 个不扩（Q8）。
- `plan dedupe <dir>`：范围参数 `--verdict` / `--rel-path` / `--search` + `--ttl-minutes`；已人工决定（keep / ignored / mixed）的组跳过（`skipped_decided`）；保留项缺失整组跳过（`skipped_missing_keep`）；范围三件套**只筛被清除的候选文件**（保留项永不动；无候选 → `skipped_no_candidate`）；未扫描库 → 空计划（`plan_id:null`、`saved:false`、exit 0）+ warning；安全模式 12 + `safe_mode_blocks_dedupe`。`stats` 键：`has_db/scanned/matched/missing_on_disk/groups_total/groups_planned/skipped_decided/skipped_missing_keep/skipped_no_candidate`。
- `plan tag-write <dir> --edits-json <文件>`：**不依赖状态库**（未扫描曲库照常出计划）；`--edits-json` 为逐文件字段映射 `{文件路径: {字段: 值}}`，合法字段 `title / artist / album / track / year / cover`；省略字段 = 保持原值（读当前标签补齐）、显式 `""` = 清空、`cover` 省略/空 = 不改；未知字段 / 非对象 / 空对象 / 值非字符串或布尔 / 同文件重复 → `E_BAD_ARGS`(2)；`..` 逃逸 / 越出曲库根 → `E_PATH_FORBIDDEN`(13)；清单不存在 → `E_PATH_NOT_FOUND`(13)；缺 `--edits-json` → `E_BAD_ARGS` details `param`/`usage`；文件不存在 / 格式不支持 / 标签无变化 → 进 `skipped`（exit 0）；安全模式 12 + `safe_mode_blocks_tag_write`。`stats` 键：`has_db/scanned/matched/missing_on_disk/edits`。
- 两子命令 `data` 与 `plan rename/organize` 同构（`schema "cli.plan/1.0"`，含 `plan_id / saved / plan_digest / kind / params / stats / skipped / notes` 等）。
- 已知遗留（**已闭环 @v3.2.2**）：~~CLI `undo <batch_id>` 对 dedupe 只走 journal 反向移动，不回删 `_待清除/.restore_map.json`~~ → v3.2.2 Step 2 起 `core/write_ops.py::undo_batch` 对 dedupe / 隔离区（`quarantine`）批次在撤销成功后按成功 `undo` 行清理对应 restore_map 条目；GUI「撤销上一批」同口径，另修正「撤销 restore 批次」回补清单方向（见 §15.2）。

### 14.3 GUI 三入口切服务层 + 加锁（`app_controllers.py`，Q7）

| 入口 | v3.2.1 做法 | 保持不变 |
|---|---|---|
| `_organize_tag_write`（写回标签） | 编辑 / 预览对话框留在锁外；确认后调 `write_ops.plan_tag_write(root, edits, settings=self._write_settings(), safe_mode_override="off")` → `draft["root"] = root` → `apply_plan(..., with_results=True)`；外层 `_write_lock(root, "写回标签")`；日志「标签已写回: 名（标签；备份: …）」 | 安全模式直接取消；`TagWriteDialog` / `TagWritePreviewDialog`；逐条跳过日志；缓存 / 表格同步；无状态库（`db is None`）保留旧降级路径仍持锁 |
| `_run_dedupe`（去重清除） | 确认后调 `write_ops.plan_dedupe(root, groups, settings=self._write_settings(), safe_mode_override="off")` → 补 `draft["root"] = root` → `apply_plan(..., journal_action=ACTION_MOVE, batch_kind="dedupe")`；外层 `_write_lock(root, "去重清除")`；日志「已移入 `_待清除/`: 名（组名）」；结束 `_refresh_restore_enabled` | 安全模式不碰文件、只从结果列表移除；`CompareDialog`；表格 / `_results` 同步；无状态库降级仍持锁 |
| `_run_quarantine`（隔离区处置） | `build_quarantine_plan` 组条目 → `write_ops.move_ops_to_items` 组草稿（`kind="dedupe"`）→ 补 `draft["root"] = root` → `apply_plan(..., batch_kind="quarantine")`；外层 `_write_lock(root, "隔离区处置")`；清除标记（`dismiss_marks_of`）、结果表移除；**返回成功移入数**，`_apply_cross_dup_quarantine` 按返回值累计（不再虚报） | 安全模式不碰文件、只移除结果行；跨库成员校验；无状态库降级仍持锁（还原清单照写） |

- **关键坑（已修，测试守护）**：`plan_*` 草稿**不含 `root`**（CLI 由 `plan_store.create_plan` 注入）。GUI 直接调 `apply_plan` 前必须 `draft["root"] = root`——否则去重 `record_restore_map` 会把相对 `""` 路径算错、抛 `OSError` 被 `notes` 吞掉，**静默丢还原清单**；tag-write 的备份相对路径也会退化。`tests/test_write_ops_core.py` K11c–K11e 守此不变量。
- `_write_settings()`（新）：返回 `source="gui"` 的设置快照（`safe=bool(mw.safe_mode_on)` + `core.quality_marks.get_config()` 的标记），不读注册表，避免 offscreen / 隔离 QSettings 测试环境读到真实注册表。
- ~~`on_restore` **未改**（Q7 只点名三入口），仍在锁覆盖矩阵的「已知边界」里…~~ → **v3.2.2 Step 1 已改并加锁**：`build_restore_plan(clear_dir, prune=False)` 只读预览 → 确认 → `_write_lock(root, "还原清除")` → 锁内 `prune=True` 重建计划并执行；`on_playlist` 在弹窗接受后持 `_write_lock(root, "歌单复制")` 复制 + 记账；`UnlockDialog` 注入 `lock_factory` 在 `_on_start` 取锁、`_on_finished` / `reject` 放锁（见 §15.1）。
- 批次 `kind` 口径（`core/receipts.py::BATCH_KIND_LABELS`）：`dedupe`「去重清除」、`quarantine`「隔离区处置（待处理队列）」、`tag_write`「写回标签」、`rename`「一键重命名」、`tag_rename`「标签改名」、`organize`「目录归整」、`copy`、`restore`、`undo` 等；**没有** `"move"` 标签——Step 5 修复 CLI dedupe 批次 kind 曾误记 `"move"` 的问题（`batch_kind` 默认 `"dedupe"`）。

### 14.4 测试与门禁（2026-12-29 实测）

| 门禁 | 结果 |
|---|---|
| `tests/test_write_ops_core.py`（K 节 K1–K23 + K6b/K11b–K11e/K18b） | **133/133**（127 → 133，较 Phase 3 的 104 增） |
| `tests/test_gui_write_ops.py` | **78/78**（42 → 78；C1–C8 重写 + I/J/K 新节） |
| `tests/test_ai_cli_phase3.py` | **373/373**（313 → 373，新增 `t_bl005_dedupe` / `t_bl005_tag_write`） |
| `tests/test_ai_cli_frozen.py` | **49/49**（41 → 49；冻结 dedupe / tag-write 链路 + receipts dedupe 批次 kind 断言；冻结包重打 `dist/SonicCheckCLI` **113 文件 / 51.3MB / 不带 ffmpeg**，`version` 仍 `3.2.0`） |
| `tests/test_ai_cli_protocol.py` | 157/157（Step 3 扩项） |
| `tests/test_plan_store.py` / `test_settings_reader.py` / `test_wlock.py` | 82/82、46/46、32/32 |
| `tests/test_receipts.py` / `test_cross_ui.py` / `test_file_ops.py` / `test_journal_undo.py` | 63/63、43/43、32/32、全绿 |
| `tests/run_all.py` | **61 套件全绿** exit 0（首跑唯一失败 `test_theme_p2b.py` 退出口偶发 `0xC0000005`，按 BL-027 同法修收尾后复跑全绿） |
| `dev/audit_slots_dynamic.py` | **60 入口**无异常 exit 0 |
| BL-027 复现 | `test_theme_p2d.py` 修后 **0/30**（修前 3/20）；`test_theme_p2b.py` 修后 **10/10 exit 0** |

### 14.5 不变量与未决

- **不变量**：`APP_VERSION=3.2.0`（本批不发版）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 无 Qt import、服务层不 import cli 命令模块；安全模式生成计划与执行**双拒**（dedupe / tag-write / organize）。
- **遗留（v3.2.2 已全部闭环）**：③ ~~CLI undo dedupe 不回删 `.restore_map.json`~~ → §15.2 已闭环（含条目级撤销只清本次成功条目）；④ ~~`on_restore` / `on_playlist` / 格式解锁产出仍不加锁~~ → §15.1 已补齐（GUI 11 处写入口全部持锁）；⑤ ~~PRD v1.3 偏差 #7 的正文未回写~~ → 已回写 PRD v1.4（§15.3）。
- **仍未决**：① 推送已完成（四端一致 `ad7b330`；v3.2.2 本地提交待批准推送）；② v3.2.1 是否发版仍另议（本批不发版）。

---

## 15. v3.2.2 收尾小批实施记录（2026-12-29）

> 权威任务书：[TASK_v3.2.2_收尾小批.md](../tasks/TASK_v3.2.2_收尾小批.md)；规模 S；**不发版**（`APP_VERSION` 仍 `3.2.0`，不写 release notes、不重打包）。范围：Q-02 余量三入口补锁 + undo dedupe 清理 restore_map + PRD 偏差 #7 正文回写。
> 提交（本地 `main`，推送待所有者批准）：Step 0 任务书 `b323a67`；Step 1 GUI 补锁 `f036d67`；Step 2 restore_map 清理 `de0fc7e`；Step 3 文档见任务书 §10。

### 15.1 GUI 三入口补锁（Q-02 余量清零）

| 入口 | 做法 | 锁占用行为 |
|---|---|---|
| `on_restore`（还原清除） | `core.deduper.build_restore_plan(clear_dir, *, prune=True)` 新增只读参数：确认前 `prune=False` 只读预览（不改写 restore_map）；用户点「还原」后 `with self._write_lock(root, "还原清除")`，锁内以默认 `prune=True` 重建计划（清死条目 + 防确认期间状态变化）并 `execute_move_plan` + `prune_restore_map` + 记账 | 锁占用时确认后直接返回，零移动 / 零清单改写 / 不建批次，弹窗含持有者 |
| `on_playlist`（歌单复制） | 弹窗取消 / 未匹配不进锁；`mr.matched` 非空后 `with self._write_lock(root, "歌单复制")`，锁内 `_begin` → `copy_matched`（音频 + 同 stem `.lrc`、未匹配清单）→ `record_one(ACTION_COPY, reversible=False)` → `_end` | 锁占用时零复制、不建歌单目录、不建批次 |
| 格式解锁产出（`UnlockDialog`） | `UnlockDialog.__init__(..., lock_factory=None)` 可注入；`_on_start` 在 `sweep_unlock_temp_dir` 与启动 worker 前 `cm.__enter__()`，`False` 则中止（`_running` 保持 `False`、不启动 worker）；`_on_finished` 与 `reject()`（含运行中关闭：等线程池排空后）幂等释放；启动异常回滚运行态并放锁。`on_unlock` 注入 `lambda: self._write_lock(self._write_root(), "格式解锁")` | 锁占用时零输出、不启动 worker，状态栏「未开始解锁」+ 弹窗含持有者 |

- 对话框仍在锁外：`on_restore` 确认 / `on_playlist` 选歌单 / `UnlockDialog` 选文件阶段均不占锁。
- GUI 写入口合计 **11 处**（Phase 3 五处 + v3.2.1 三处 + v3.2.2 三处），全部共用 `core.wlock.library_write_lock`，无未加锁入口。
- 测试：`tests/test_gui_write_ops.py` 新增 L 节（L1–L9）覆盖三入口锁占用零写入 / 成功路径持锁与放锁 / 还原清单只读预览 / 真实 `UnlockDialog` 开始取锁、完成放锁、运行中关闭放锁、锁占用拒绝启动。

### 15.2 undo dedupe 清理 restore_map

- `core/write_ops.py::prune_dedupe_restore_map(db, undo_batch_id, selected_journal_ids=None)`（新）：读取 undo 批次中 `ok` 且 `action=undo` 的行，仅取 `src` 父目录名为 `_待清除` 的路径（即 restore_map 的 key），按目录分组调用 `core.deduper.prune_restore_map`；条目级撤销只处理 `undo_of` 命中选中条目；清理失败不影响已成功的撤销。
- `undo_batch`：仅当原批次 `kind` 为 `dedupe` 或 `quarantine`（隔离区处置同样把文件移入 `_待清除/` 并写 restore_map）且产生 undo 批次时调用。
- GUI `_finish_undo_side_effects`：原批次 `kind in ("dedupe", "quarantine")` 同步清理；**顺带修正**原 `kind=="restore"` 撤销回补清单的方向：`record_restore_map` 要求 `new(_待清除/)→old(原位)`，撤销 restore 的 undo 行 `src=原位`、`dst=_待清除/`，故写 `(dst, src)`（此前误写 `(src, dst)`）。
- 测试：`tests/test_write_ops_core.py` 新增 K11f（undo 隔离区批次清空删除 manifest）/ K11g（dedupe 条目级只清本次条目）/ K11h（dedupe 整批清空删除）；`tests/test_ai_cli_phase3.py::t_bl005_dedupe` 扩「undo dedupe 后 `.restore_map.json` 已删除」断言；`tests/test_gui_write_ops.py` L2b（撤销 restore 清单方向）/ L2c–L2d（GUI 撤销上一批 dedupe 清理）。

### 15.3 PRD 偏差 #7 正文回写

- `docs/tasks/PRD_v3.2.0_AI接入CLI.md` 升 **v1.4**：状态行、§0 ②、§0 口径段、§2.1 B-06、§6 F-2 步骤 1、§8 表第 6 行、变更记录（保留 v1.3 历史行）；统一口径「v3.2.0 正式发布面 rename / organize + undo；`dedupe` / `tag-write` 于 v3.2.1 补丁批次落地（源码已落、未发版；正式发布版本仍为 v3.2.0）」。
- 文档收尾：`AI_CLI.md`、`BACKLOG.md`、`README.md`、`使用说明.txt`、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`（续二十一）、任务书 §10。

### 15.4 测试与门禁（2026-12-29 实测）

| 门禁 | 结果 |
|---|---|
| `tests/test_gui_write_ops.py` | **90/90**（78 → 90；新增 L 节 L1–L9 + L2b–L2d） |
| `tests/test_write_ops_core.py` | **136/136**（133 → 136；K11f–K11h） |
| `tests/test_ai_cli_phase3.py` | **374/374**（373 → 374；`t_bl005_dedupe` 扩 1 项） |
| `tests/test_ai_cli_protocol.py` / `test_ai_cli_frozen.py` / `test_wlock.py` | 157/157、49/49、32/32（不变；未重打包冻结包） |
| `tests/run_all.py` | **61 套件全绿 exit 0**（第三轮；首轮暴露的 2 处门禁问题 + 第二轮 1 处时序抖动已修：`test_receipts.py` restore 夹具方向改为真实 undo 行口径 63/63、`test_play_local.py` 退出阶段显式释放 10/10 exit 0、`test_theme_p3.py` 淡入等待改轮询 46/46；详见任务书 §10） |
| `dev/audit_slots_dynamic.py` | **60 入口无异常 exit 0** |
| 其它 | `test_plan_store.py` 82/82、`test_settings_reader.py` 46/46、`test_receipts.py` 63/63 不变 |

### 15.5 不变量

- `APP_VERSION=3.2.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动；CLI 命令面 / 错误码 / 输出 schema 不变；未发版、未重打包。（2026-12-30：已随 **v3.2.2 合并补丁版**发布——`APP_VERSION` 升 `3.2.2` 并重打包，见 `docs/release/release_notes_v3.2.2.md`）
- 锁语义：空 root / 被占 / 不可用一律拒绝、绝不静默降级无锁写；确认 / 选择对话框保持在锁外；同进程禁止嵌套取锁（`on_restore` 确认前预览已改为 `prune=False` 只读，不在锁外写 manifest）。
- dedupe 仍只把非保留项移入 `_待清除/`；restore_map 清理只删 key（全空才删 manifest），不删业务文件。


