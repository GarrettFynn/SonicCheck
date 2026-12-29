# 任务书：v3.2.2 收尾小批（Q-02 余量补锁 + undo dedupe 清理还原清单 + PRD #7 正文回写）

> 状态：**Step 0~3 全部完成（本地提交、未推送，2026-12-29）**｜规模：**S**｜版本口径：**不发版**（`APP_VERSION` 保持 `3.2.0`，不写 release notes、不重打包、不推 tag）
> 关联：`docs/tasks/TASK_v3.2.1_BL-027与BL-005.md`（上一批收口）、`docs/design/WRITE_SERVICE.md`（v1.6，§3.3 锁矩阵 / §14.5 未决）、`docs/design/AI_CLI.md`（§GUI 八处写入口 / 已知遗留）、`docs/tasks/BACKLOG.md`、`docs/tasks/PRD_v3.2.0_AI接入CLI.md`（v1.3 偏差 #7）
> 前置基线：`ad7b330`（本地 / origin / github / AtomGit 四端一致；v3.2.1 Step 0~6 全部完成，CI `62692bc` success）；工作树除未跟踪禁区 `docs/skill/`、`ui-design-runs/` 外干净。

---

## 1. 背景与目标

v3.2.1 收尾时留下三项已知边界，都不动判定口径、风险低，适合作为一个 S 规模小批一次清掉：

1. **Q-02 余量（GUI 写锁未覆盖三处）**：`on_restore`（还原清除）、`on_playlist`（歌单复制）、格式解锁产出（`UnlockDialog` 后台线程写输出）仍未接入 `_GuiWriteLock`，与 CLI `apply` / `undo` 或其它 GUI 写入口并发时没有互斥保护，只靠计划指纹 + TTL 兜底。
2. **CLI `undo` dedupe 留下还原清单死条目**：`apply` dedupe 把非保留项移入 `_待清除/` 并写 `_待清除/.restore_map.json`；CLI `undo` 将文件移回原位后，`restore_map` 里对应条目仍在（死条目），要等 GUI「还原清除」打开时由 `build_restore_plan` 顺手清理。
3. **PRD 偏差 #7 正文仍是旧口径**：`PRD_v3.2.0_AI接入CLI.md` v1.3 正文仍写 `plan dedupe` / `plan tag-write` 未实现（`E_NOT_IMPLEMENTED`、BL-005 后置），而 v3.2.1 代码已落地；需要把正文回写为「v3.2.1 源码已落、未发版」。

**目标**：三项全部闭环，代码 / 测试 / 文档 / 门禁全绿，本地提交；推送另行批准。

## 2. 范围

- **A. GUI 三入口补锁**：`app_controllers.py` 的 `on_restore` / `on_playlist` / `on_unlock` 接入同一把 `_GuiWriteLock`（`core.wlock.library_write_lock`，锁文件 `<root>/.soniccheck/write.lock`）；`UnlockDialog` 支持注入锁工厂，在后台上锁执行解锁、在完成 / 取消 / 关闭时释放。
- **B. undo dedupe 清理 restore_map**：`core/write_ops.py::undo_batch` 在 dedupe 批次撤销成功后按成功撤销的 `_待清除/...` 条目调用 `prune_restore_map`；`app_controllers.py::_finish_undo_side_effects` 对 GUI「撤销上一批」的 dedupe 批次同样清理。
- **C. PRD #7 正文回写**：`PRD_v3.2.0_AI接入CLI.md` 升 v1.4，回写 §0 ②、§2.1 B-06、§6 F-2 步骤 1、§8 表第 6 行与变更记录。
- **D. 文档收尾**：`WRITE_SERVICE.md`、`AI_CLI.md`、`BACKLOG.md`、`README.md`、`使用说明.txt`、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`（续二十一）、本任务书 §10。

## 3. 明确不做

- 不动判定口径：`core/analyzer.py` 零改动、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变。
- 不做 BL-008（二态→六态契约迁移）、BL-006（LLM 建议层）、BL-007（MCP）。
- 不改 CLI 命令面 / 错误码 / 输出 schema；不新增 journal 动作或表结构。
- 不改 `APP_VERSION`、不写 release notes、不重打包冻结包、不发版、不推 tag。
- 不碰 `docs/skill/`、`ui-design-runs/`；提交一律显式列文件，禁用 `git add -A`。
- 不把「还原 / 歌单 / 解锁」强行切到 `core.write_ops` 计划体系（保持现有执行路径，只补锁）。

## 4. 现状代码事实（Step 0 只读勘察）

| 项 | 事实 | 位置 |
|---|---|---|
| 写锁包装 | `_GuiWriteLock(owner, root, action)`：空 root / `LockBusy` / `LockUnavailable` / 其它异常一律日志 + `QMessageBox.warning` 并返回 `False`，调用方须 `with self._write_lock(root, action) as locked: if not locked: return`；同进程第二个句柄也是 `EACCES`，禁止嵌套取锁 | `app_controllers.py:133-198` |
| 已有 8 处持锁入口 | Phase 3 五处（改名 / 归整 / 写标签（仅锁）/ 撤销上一批 / 回执撤销）+ v3.2.1 三处（写回标签 / 去重清除 / 隔离区处置） | `app_controllers.py` 各 `with self._write_lock(...)` |
| `on_restore` 现状 | `build_restore_plan(clear_dir)` 先于确认弹窗调用，且**函数会写回 `.restore_map.json`（清理死条目）**；确认后才 `execute_move_plan` + `prune_restore_map` + 记账，全程无锁 | `app_controllers.py:3318-3362`、`core/deduper.py:303-337` |
| `on_playlist` 现状 | 弹窗关闭后直接 `_begin` → `copy_matched` → `record_one(ACTION_COPY)` → `_end`，无锁；`copy_matched` 在目标根下建歌单文件夹并复制音频 + 同 stem `.lrc`、写未匹配清单 | `app_controllers.py:3365-3427`、`core/playlist.py:384+` |
| `on_unlock` 现状 | 真正的写文件发生在 `UnlockDialog.exec()` 期间：`_on_start` 清历史临时文件（`sweep_unlock_temp_dir`）并由 `_UnlockWorker` 后台调 `unlock_file` 产出；弹窗关闭后控制器才 `_begin` / `record_one(ACTION_UNLOCK)` / `_end`，无锁 | `app_controllers.py:2490-2524`、`widgets/unlock_dialog.py:427-530` |
| `undo_batch` 现状 | `detail = _receipt_detail(db, batch_id)` → `receipts_mod.execute_receipt_undo` → 返回统计；不区分批次 kind，也不碰 `restore_map` | `core/write_ops.py:1109-1125` |
| `undo` 数据形状 | dedupe 批次 `kind="dedupe"`，journal 行 `action="move"`、`ok=1`、可逆；撤销后 undo 批次里 `action="undo"`、`ok=1` 的行 `src`=原 `_待清除/...`（restore_map 的 key）、`dst`=还原后的原路径 | `core/journal.py:154-217` |
| `prune_restore_map` | 按传入 `new_path` 列表从 `.restore_map.json` 删除 key；全空则删除 manifest；`OSError` 静默 | `core/deduper.py:340-353` |
| GUI `on_undo_batch` | 直接调 `receipts.execute_undo(db, batch_id, undo_batch_id)`，随后 `_finish_undo_side_effects` 只处理原批次 `kind=="restore"` 的还原清单回补，不处理 dedupe 清理 | `app_controllers.py:3430-3521` |
| PRD #7 位置 | 状态行 v1.3；§0 ②「dedupe /tag-write 写命令后置」；§2.1 B-06「dedupe /tag-write 写命令后置」；§6 F-2 步骤 1 写「`plan dedupe` / `plan tag-write` 未实现，`E_NOT_IMPLEMENTED` 退出码 2，BL-005 后置」；§8 表第 6 行「dedupe /tag-write 后续」；变更记录 v1.3 ⑦ | `docs/tasks/PRD_v3.2.0_AI接入CLI.md` |

## 5. 口径（按推荐执行，无需另问）

| # | 问题 | 采用口径 |
|---|---|---|
| Q1 | `on_restore` 预览阶段 `build_restore_plan` 会写 manifest，如何保证「锁占用零写入」？ | 给 `build_restore_plan(clear_dir, *, prune: bool = True)` 加只读参数：确认前用 `prune=False` 只读预览；确认后持锁，锁内再以默认 `prune=True` 重建计划并清理死条目、执行移动。旧调用方不传参数行为不变 |
| Q2 | `on_playlist` 锁范围与根 | 弹窗取消 / 未匹配直接返回（不取锁）；弹窗接受且有匹配后取 `_write_root()` 的锁，锁内完成 `_begin` → `copy_matched` → 记账 → `_end`；锁占用时 `return`、零复制、不建批次 |
| Q3 | 格式解锁在 `UnlockDialog` 内部写文件，如何加锁？ | `UnlockDialog.__init__(..., lock_factory=None)` 可选注入；`_on_start` 在清临时文件 / 启动 worker 之前 `cm.__enter__()`，返回 `False` 则中止且 `_running` 保持 `False`、不写任何文件；`_on_finished` 与 `reject()`（取消 / 关闭）确保 `__exit__` 释放。`on_unlock` 传入 `lambda: self._write_lock(self._write_root(), "格式解锁")`；其它既有调用方不传则行为不变 |
| Q4 | 还原清单清理放在哪一层 | `core/write_ops.py::undo_batch` 统一做（CLI `undo` 与 GUI 回执撤销都走它）：仅当原批次 `kind in ("dedupe", "quarantine")` 且产生 undo 批次时，从 undo 批次的成功 `undo` 行取 `src` 落在 `_待清除/` 的路径，按 `_待清除` 目录分组调 `prune_restore_map`；部分撤销（`--entry`）只清成功撤销的条目，失败 / 跳过条目对应的 mapping 保留（**as-built**：隔离区处置同样写 `_待清除/.restore_map.json`，故与 `dedupe` 同口径覆盖） |
| Q5 | GUI「撤销上一批」是否同口径 | 是。`_finish_undo_side_effects` 对原批次 `kind in ("dedupe", "quarantine")` 同样按 undo 批次成功行清理 restore_map；原批次 `kind=="restore"` 的回补逻辑保留并**修正方向**：undo 行 `src`=撤销前位置（原位）、`dst`=撤销后落点（`_待清除/`），`record_restore_map` 需 `(dst, src)`（**修前误写 `(src, dst)`，方向相反**，v3.2.2 顺带修复） |
| Q6 | 还原清单清理失败是否影响撤销结果？ | 不影响。`prune_restore_map` 自带 `OSError` 容错；不因清理失败把已成功的撤销改判失败，也不改 CLI 输出 schema |
| Q7 | PRD 版本号与口径 | PRD 升 **v1.4**；正文统一写「`v3.2.0` 正式发布面仅 rename / organize + undo；`dedupe` / `tag-write` 于 **v3.2.1 补丁批次**落地（源码已落、未发版；正式发布版本仍为 v3.2.0）」；变更记录补 v1.4 一行，保留 v1.3 行作为历史 |
| Q8 | 发版 / 推送 | **不发版**；本地提交，推送（origin + github）与 AtomGit 同步等所有者另行批准 |

## 6. 分步实施（每步可独立提交、独立门禁、独立回退）

- **Step 0　只读勘察 + 任务书**：完成 §4 事实表，写本文件，本地提交（纯文档）。
- **Step 1　GUI 三入口补锁**
  - `core/deduper.py`：`build_restore_plan(..., prune=True)` 只读参数。
  - `app_controllers.py`：`on_restore`（确认前只读预览、确认后持锁重建 + 执行 + 清理）；`on_playlist`（接受后持锁复制 + 记账）；`on_unlock`（向 `UnlockDialog` 注入锁工厂）。
  - `widgets/unlock_dialog.py`：`lock_factory` 注入、`_on_start` 取锁、`_on_finished` / `reject` 放锁。
  - `tests/test_gui_write_ops.py`：新增场景验证三入口锁占用零写入 / 不建批次 / 提示含 holder，并验证成功路径建锁、放锁、行为不变。**as-built**：新增 L 节（L1–L9：L1 还原锁占用零写入 / L2 还原成功 / L3 歌单锁占用 / L4 歌单成功 / L5 解锁锁占用 / L6 解锁成功 / L7 真实 `UnlockDialog` 取放锁 / L8 运行中 `reject()` 取消并放锁 / L9 真实 `UnlockDialog` 锁占用拒绝启动）。
- **Step 2　undo dedupe 清理 restore_map**
  - `core/write_ops.py::undo_batch`：dedupe 撤销成功后清理 restore_map。**as-built**：新增公开 `prune_dedupe_restore_map(db, undo_batch_id, selected_journal_ids=None)`；`detail.kind in ("dedupe", "quarantine")` 均触发；异常吞掉不改判撤销结果。
  - `app_controllers.py::_finish_undo_side_effects`：GUI「撤销上一批」dedupe 同口径清理。**as-built**：含 `quarantine`；并修正撤销 `restore` 批次回补清单方向为 `(dst, src)`。
  - `tests/test_write_ops_core.py`：整批撤销 → manifest 删除；条目级撤销 → 只清被撤销条目，其余保留。**as-built**：K11f（隔离区整批撤销清空删除）、K11g（条目级只清本次条目）、K11h（整批撤销删除 manifest）。
  - `tests/test_ai_cli_phase3.py`：`t_bl005_dedupe` 的 CLI `undo` 后断言 `.restore_map.json` 已清理。
  - `tests/test_gui_write_ops.py`：**as-built** 补 L2b（`on_undo_batch` 撤销 restore 批次回补方向）、L2c（夹具）、L2d（`on_undo_batch` 撤销 dedupe 批次清 mapping）。
- **Step 3　PRD #7 正文回写 + 文档收尾 + 门禁**
  - `PRD_v3.2.0_AI接入CLI.md` 升 v1.4，按 Q7 回写正文与变更记录。
  - `WRITE_SERVICE.md`：§3.3 锁矩阵（三入口改 ✅、剩余边界清零；GUI 写入口 11 处）、§4 偏差 #7 状态、§13.7 / §14.5 未决更新、新增 §15 v3.2.2 实施记录。
  - `AI_CLI.md`：GUI 写入口由八处扩到十一处（补 `on_restore` / `on_playlist` / 格式解锁），undo dedupe 清理 restore_map 从「已知遗留」移到 as-built，PRD #7 标已回写。
  - `BACKLOG.md`：顶部追加 v3.2.2 增量块；`docs/guide/ONBOARDING.md`、`README.md`、`使用说明.txt` 中 GUI 八处 / 未加锁边界 / 未决描述更新。
  - `docs/handoff/INDEX.md`：续二十状态更新 + 新增续二十一。
  - 本任务书 §10 实施记录；跑全量门禁 + `dev/audit_slots_dynamic.py`。

## 7. 验收标准（可执行）

```powershell
$root = 'D:\Dev\SoundProject\SonicCheck'
$py = 'C:\Program Files\Python311\python.exe'
$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'
& $py "$root\tests\test_gui_write_ops.py"      # 90/90（A–L 场景）
& $py "$root\tests\test_write_ops_core.py"     # 136/136（含 K11f–K11h）
& $py "$root\tests\test_ai_cli_phase3.py"      # 374/374（t_bl005_dedupe 扩断言）
& $py "$root\tests\test_ai_cli_protocol.py"    # 157/157 不变
& $py "$root\tests\test_ai_cli_frozen.py"      # 49/49 不变（不重打包）
& $py "$root\tests\test_wlock.py"              # 32/32 不变
& $py "$root\tests\test_receipts.py"           # 63/63（夹具按 undo 行真实方向修正）
& $py "$root\tests\run_all.py"                 # 61 套件全绿 exit 0
& $py "$root\dev\audit_slots_dynamic.py"       # 60 入口无异常
```

功能验收：
- 外部持锁时调用 `on_restore` / `on_playlist` / 解锁启动，三者均**零写入**（不移动 / 不复制 / 不解锁、不建批次）并弹窗提示持有者；释放后重试成功且锁已释放。
- `on_restore` 预览阶段不再改写 `.restore_map.json`；确认后持锁重建计划并正常还原、清理 mapping。
- dedupe 批次整批 `undo` 后 `_待清除/.restore_map.json` 被删除（全空）或仅保留未撤销条目；条目级 `undo` 不影响其它未撤销条目。
- PRD v1.4 不再把 `plan dedupe` / `plan tag-write` 写成未实现；四端仍停在 `ad7b330`（本批只本地提交，待批准推送）。

## 8. 风险与回退

- **风险 1：`on_restore` 两段构建计划导致与确认前状态不一致** → 锁内以 `build_restore_plan(clear_dir)` 重建并检查空计划；文件状态变化时按实际跳过 / 返回，不覆盖。
- **风险 2：`UnlockDialog` 异常路径漏放锁** → `_on_finished`、`reject` 双释放（幂等，`_lock_cm` 置 `None`）；`_on_start` 启动 worker 失败时回滚 `_running` 并放锁。
- **风险 3：`undo_batch` 清理误删非 dedupe 条目** → 仅 `detail.kind=="dedupe"` 时触发，且只取 undo 批次中 `ok` 的 `undo` 行、路径父目录名为 `_待清除`。
- **回退**：每个 Step 独立本地提交，可单独 `git revert`；不涉及数据迁移 / schema 变更。

## 9. 不变量

- `core/analyzer.py` 零改动；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.2.0` 不变。
- 锁语义不变：空 root / 锁被占 / 锁不可用一律拒绝、**绝不静默降级为无锁写**；确认对话框保持在锁外。
- 不删任何业务文件；dedupe 仍只移动进 `_待清除/`。
- 提交显式列文件，不碰 `docs/skill/`、`ui-design-runs/`。

## 10. 实施记录

| Step | 结果 | 详情 |
|---|---|---|
| Step 0 只读勘察 + 任务书 | 2026-12-29 完成（提交 `b323a67`） | 新建本文件（§1~§10），只读勘察记录见 §4 |
| Step 1 GUI 三入口补锁 | 2026-12-29 完成（提交 `f036d67`，5 文件） | `core/deduper.py`：`build_restore_plan(clear_dir, *, prune=True)`（`prune=False` 只读预览不改写 manifest）。`app_controllers.py`：`on_restore` 确认前 `prune=False` 只读预览 → 确认后 `with self._write_lock(root, "还原清除")`，锁内 `build_restore_plan(clear_dir)`（默认 `prune=True`）重建、空计划提示返回、`execute_move_plan` → `prune_restore_map` → `_record` → `_end`，锁外刷新/日志；`on_playlist` 弹窗取消/未匹配不取锁，`mr.matched` 非空后 `with self._write_lock(root, "歌单复制")` 包住 `_begin("playlist")` → `copy_matched` → `record_one(ACTION_COPY, reversible=False)` → `_end` → 日志/未匹配清单/剪贴板；`on_unlock` 创建 `UnlockDialog(default_out, mw, lock_factory=lambda: self._write_lock(root, "格式解锁"))`。`widgets/unlock_dialog.py`：`UnlockDialog.__init__(..., lock_factory=None)`，新增 `_acquire_write_lock()` / `_release_write_lock()`（幂等，`_lock_cm` 置 None），`_on_start` 在 `sweep_unlock_temp_dir` 与启动 worker 前取锁，失败则状态栏「曲库写锁被占用或不可用，未开始解锁（未写入任何文件）」、`_running` 保持 False、不启动 worker；启动异常回滚并放锁；`_on_finished` 先放锁；`reject()` 在 `waitForDone(-1)` 后排空并放锁。`tests/test_gui_write_ops.py`：`_Box.addButton` 改返回带 `.text()` 的 `_BoxButton`（对象身份仍兼容 `on_undo_batch` 的 `is not btn_ok`）；新增 `_FakePlaylistDialog` / `_FakeUnlockDialog` / `_FakeUnlockPool`；新增 `section_l(w)`：L1 还原锁占用零写入（预览不改 manifest / 不记账 / 提示含 holder）、L2 还原成功、L3 歌单锁占用零复制不建目录不记账、L4 歌单成功、L5 解锁锁占用零输出不记账、L6 解锁成功、L7 真实 `UnlockDialog` 取放锁、L8 运行中 `reject()` 取消并放锁、L9 真实 `UnlockDialog` 锁占用拒绝启动；实测 78 → **87**（Step 2 再扩至 90） |
| Step 2 undo dedupe 清理 restore_map | 2026-12-29 完成（提交 `de0fc7e`，5 文件） | `core/write_ops.py`：journal 导入补 `ACTION_UNDO`；新增公开 `prune_dedupe_restore_map(db, undo_batch_id: int, selected_journal_ids=None) -> None`：读 undo 批次 `db.journal_of_batch`，只处理 `ok` 且 `action==ACTION_UNDO` 的行（给定 `selected_journal_ids` 时还要求 `undo_of in sel`），仅取 `src` 父目录名 == `_待清除` 的路径，按父目录分组调 `core.deduper.prune_restore_map`；异常全部吞掉（清理失败不改判撤销结果）。`undo_batch`：执行成功且 `undo_batch_id` 且原批次 `detail.kind in ("dedupe","quarantine")` 时调 `prune_dedupe_restore_map(db, int(undo_batch_id))`。`app_controllers.py::_finish_undo_side_effects`：修复撤销 `restore` 批次回补清单方向（改为 `(dst, src)`），新增 `elif kind in ("dedupe","quarantine")` 调 `prune_dedupe_restore_map(db, undo_batch_id, selected_journal_ids)`。`tests/test_write_ops_core.py`：K11f（lib4 quarantine 批次 `undo_batch` → ok=1、文件回原位、manifest 删除）、K11g（lib5 两组各清一项 → apply → 条目级 `undo_batch(entry_ids=...)` 只清本次条目、另一条保留）、K11h（整批 undo → 两文件回原位、manifest 删除）；实测 133 → **136/136**。`tests/test_ai_cli_phase3.py`：`t_bl005_dedupe` 的 `undo dedupe：文件移回原位` 后新增「undo dedupe：还原清单同步清理（全空删除 .restore_map.json）」；实测 373 → **374/374**。`tests/test_gui_write_ops.py`：L2 后新增 L2b（`on_undo_batch` 撤销 restore 批次 → 文件回 `_待清除/` 且 manifest 方向 `{clear/dup1.flac: d/dup1.flac, clear/dup1.lrc: d/dup1.lrc}`）、L2c（夹具）、L2d（`on_undo_batch` 撤销 dedupe → 文件回原位、clear 无 dup1.flac、manifest 删除）；实测 87 → **90/90** |
| Step 3 PRD #7 正文回写 + 文档收尾 + 全量门禁 | 2026-12-29 完成（提交 `2f71e93` 门禁稳健性修复 + `85a0578` 文档收尾 + 本记录提交） | ① `PRD_v3.2.0_AI接入CLI.md` 升 **v1.4**（状态行 / §0 ② / §0 默认口径 / §2.1 B-06 / §6 F-2 步骤 1 / §8 表第 6 行 / 变更记录补 v1.4 行）。② `docs/design/WRITE_SERVICE.md` 升 **v1.7**（状态头 + 落地任务书；§3.3 锁矩阵三行改 ✅、GUI 写入口 11 处全持锁、行号改 `on_undo_batch(:3487)` / `_apply_receipt_undo(:3605)`；§4 偏差 #7 补「PRD 正文已回写 v1.4」；§7 Q-02 补 v3.2.2；§13.7 / §14.2 / §14.3 / §14.5 更新；新增 **§15 v3.2.2 收尾小批实施记录**：15.1 三入口补锁 / 15.2 restore_map 清理 / 15.3 PRD 回写 / 15.4 测试门禁 / 15.5 不变量）。③ `docs/design/AI_CLI.md`：标题 / 摘要 / 状态与验收数值（phase3 374 / write_ops_core 136 / gui 90 / `run_all` 61 套件 / `audit` 60 入口）/ 配套设计书 v1.7 + 任务书 v3.2.2 / GUI 写入口 5→8→11 处三处补记 / `write_ops` 与 `app_controllers` 职责 / `apply` dedupe 与 `undo` 节（清理 restore_map 口径）/ 「GUI 八处写入口」整节改「GUI 十一处写入口」并补三行 / 决策 26 与 35 更新 + 新增决策 36 / 边界表 dedupe 行 / 已知遗留三处标已闭环 / 偏差 #7 表 / 改动指引补 §15 / 验证命令注释与已验证计数。④ `docs/tasks/BACKLOG.md`：顶部追加 v3.2.2 增量块；总览 A 行更新；BL-005 遗留标已闭环 @v3.2.2。⑤ `README.md`：v3.2.1 注补 v3.2.2 段；写锁 bullet 改 GUI 11 处全持锁；M18 补一句 v3.2.2 源码增量（保留 v3.2.0 正式发布口径与下载字样）。⑥ `使用说明.txt`：写操作三步走段补 v3.2.2 未发版说明（undo 清 restore_map / GUI 11 处共用写锁）。⑦ `docs/guide/ONBOARDING.md`：AI CLI 行改十一处写入口 / 全持锁 + WRITE_SERVICE v1.7；`app_controllers` 行补 v3.2.2 三处；在办批次补 v3.2.2 状态。⑧ `docs/handoff/INDEX.md`：续二十标注更新 + 追加续二十一。⑨ **门禁顺手修**：`tests/test_receipts.py` 的 restore 侧效应夹具按 `core/journal.py::execute_undo` 真实方向修正（undo 行 `src`=原位、`dst`=去清除，断言仍 `{"newA":"oldA"}`）；`tests/test_play_local.py` 退出阶段偶发 `0xC0000005`（14/14 后崩在解释器退出，单跑 1/5 复现）按 BL-027 同口径显式释放 `w/rt/sp` + `sendPostedEvents(DeferredDelete)`，修后连续 10/10 exit 0；③ `tests/test_theme_p3.py`「淡入结束清理透明特效」固定 `QTest.qWait(180)` 在满套件负载下偶发超时（第二轮全量 1 次失败，单跑 5/5 过），改为轮询至多 2s 直至 `graphicsEffect()` 清空。⑩ 全量门禁（第三轮）：`test_gui_write_ops.py` 90/90、`test_write_ops_core.py` 136/136、`test_ai_cli_phase3.py` 374/374、`test_ai_cli_protocol.py` 157/157、`test_ai_cli_frozen.py` 49/49、`test_wlock.py` 32/32、`test_plan_store.py` 82/82、`test_settings_reader.py` 46/46、`test_receipts.py` 63/63、`test_theme_p3.py` 46/46、`tests/run_all.py` **61 套件全绿 exit 0**、`dev/audit_slots_dynamic.py` **60 入口无异常**（v3.2.2 未重打包，冻结包仍 v3.2.1 Step 5 的 113 文件 / 51.3MB） |
| 提交链 | `b323a67` → `f036d67` → `de0fc7e` → `2f71e93` → `85a0578` → 本记录提交 | **全部本地提交，未推送**；推送需所有者另行说「批准推送」，推 origin + github 后还须 AtomGit 同步；本批不发版（`APP_VERSION` 仍 `3.2.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`，`core/analyzer.py` 零改动） |
| 未决 | 推送待批准；v3.2.1 / v3.2.2 是否发版另议 | 下一批候选：BL-008（二态→六态契约迁移，单独立批）、BL-006（LLM 建议层）、BL-007（MCP）、BL-022（internal 记忆回写，可插空） |