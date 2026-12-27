# AI CLI 实施（v3.2.0 Phase 3：受控写操作 `plan` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`）

状态：**Step 0 ~ Step 6 全部完成（2026-12-27），文档收尾已回写**｜前置设计书 [WRITE_SERVICE.md](../design/WRITE_SERVICE.md) **v1.5（Step 1 ~ Step 5 已实施）**，Q-01~Q06 与 Q-07 / Q-08 均已按推荐拍板｜对应计划书 [TASK_AI_CLI接口.md](TASK_AI_CLI接口.md) §5.4（已回写）、§七、§9.2｜PRD [PRD_v3.2.0_AI接入CLI.md](PRD_v3.2.0_AI接入CLI.md) **v1.3**（7 处偏差已回写）US-09~US-11、F-2~F-4、EX-05~EX-09、EX-16、EX-17、AC-P3-1~7｜需求池 [BACKLOG.md](BACKLOG.md) BL-002 / BL-003 / BL-004（已闭环）｜排期 [ROADMAP_v3.1.1-v3.2.0.md](ROADMAP_v3.1.1-v3.2.0.md) v0.15

## 背景与目标

Phase 0 → BL-001/DEP-01 → Phase 1（`scan` / `query` / `report`）→ Phase 2（`duplicates` / `receipts` / `advise` + `--redact-paths`）→ Phase 2B（`verify` / `sentinel` / `export`）已全部本地提交（`main` = `3df852a`，领先 `origin/main` 13 个提交，**未推送、未发版**）。`capabilities.commands` 12 个，`planned` 只剩 Phase 3 的六个写命令。

Phase 3 是 v3.2.0 风险最高的一批：它第一次让 CLI 真正改用户的音频文件。本批目标是把「计划 → 确认 → 执行 → 记账 → 撤销」做扎实，并且**只在既有安全体系上加一层薄壳**：

- 计划与执行分离：`plan` 只写 `.soniccheck/ai/plans/<plan_id>.json`（TTL + 指纹 + 状态机 + `plan_digest`），不碰业务文件；
- `apply` 必须 `--confirm`，前置校验（计划状态 / 确认 / 指纹 / 锁 / 设置）任一不满足即**零写入**；
- 写操作全部走既有 journal / receipts，返回 `batch_id` 与撤销提示；`undo` 提供 `--dry-run` 预览，执行需 `--confirm`；
- 同一曲库同一时刻只有一个写者（曲库写锁，退出码 14）；
- 安全模式与质量标记从用户设置无 Qt 读取，来源如实声明，读不到就拒绝写。

设计细节（服务层边界、计划文件 schema、锁实现、设置读取、命令面、apply 零写入顺序、冲突分类、与 PRD 的 7 处偏差）**以 [WRITE_SERVICE.md](../design/WRITE_SERVICE.md) 为准**，本文只拆步骤、验收与门禁。

## 范围

1. `core/settings_reader.py`（新）：无 Qt 读 `settings/safe` 与 `settings/marks/*`（便携 INI / 注册表），并注入 `core.quality_marks.set_config`。
2. `core/wlock.py`（新）：`<root>/.soniccheck/write.lock` + `msvcrt.locking(LK_NBLCK)` 曲库写锁；`probe_write_lock` 供 `doctor` 用。
3. `core/plan_store.py`（新）：计划文件读写、原子写、`plan_id`、`plan_digest`、TTL 懒过期、状态机（`created` / `applied` / `cancelled` / `conflict` / `expired`）。
4. `core/write_ops.py`（新）：`plan_rename` / `plan_organize` / `fingerprint_ops` / `verify_plan` / `apply_plan` / `preview_undo` / `undo_batch`；全部复用既有 `core` 原语，Qt-free。
5. `cli/args.py`：`COMMAND_SUBCOMMANDS`（仅 `plan`：`rename` / `organize`）；六命令参数表；`IMPLEMENTED` 18 个；`PLANNED` 清空；`COMMAND_PHASES` 六命令 = 3；`COMMAND_OUTPUT_SCHEMAS`（`cli.plan/1.0` / `cli.plans/1.0` / `cli.show-plan/1.0` / `cli.apply/1.0` / `cli.undo/1.0` / `cli.cancel-plan/1.0`）；`COMMAND_BRIEFS`。
6. `cli/errors.py`：新增 `E_PLAN_INVALID`（13，计划文件损坏 / 版本不符）；`EXIT_CODE_MEANINGS[10]` / `[11]` / `[12]` / `[13]` / `[14]` 文案按本批实际口径复核。
7. `cli/library.py`：写路径辅助（可写 `LibraryDB` 打开、锁入口、计划目录路径、`source="error"` 设置拒绝），与既有只读辅助并存。
8. `cli/commands/plan.py`、`plans.py`、`show_plan.py`、`apply.py`、`undo.py`、`cancel_plan.py`（新）；`cli/app.py` 注册六命令；`cli/commands/capabilities.py`（写命令 `read_only:false` / `writes:true` / `writes_state_db` / `writes_plan_file`、`subcommands`、`write_operations.available = ["rename","organize"]`、`conventions` 补写操作与锁、`COMMAND_EXIT_CODES` 六条）；`cli/commands/doctor.py` 加 `write_lock` 检查项。
9. 测试：`tests/test_settings_reader.py`、`tests/test_write_ops_core.py`、`tests/test_plan_store.py`、`tests/test_wlock.py`、`tests/test_ai_cli_phase3.py`（新）；更新 `tests/test_ai_cli_protocol.py`、`tests/test_ai_cli_frozen.py`。
10. Step 5（独立提交）：`app_controllers.py` 的 `_run_rename_plan` / `_organize_move` / `_organize_tag_write` / `on_undo_batch` / `_apply_receipt_undo` 改调 `core.write_ops` 并加锁；对话框、日志、表格同步行为不变。
11. 门禁：四套新测试 + 协议 / Phase 1 / Phase 2 / Phase 2B 回归 + 重新 PyInstaller 打包 + 冻结套件 + `tests/run_all.py` + `dev/audit_slots_dynamic.py`（`QT_QPA_PLATFORM=offscreen`）。
12. 文档回写：`docs/design/AI_CLI.md`（Phase 0+1+2+2B+3 as-built）、本任务书（实施记录 + 验收结果）、`ROADMAP_v3.1.1-v3.2.0.md`（v0.9）、`BACKLOG.md`（BL-002 / BL-003 / BL-004 状态）、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`（续八）；本地提交（代码 + 测试一个提交、文档一个提交），**不推送、不发版**。

## 明确不做

- 不做 `plan dedupe` / `plan tag-write`（BL-005 后置）；调用它们返回 `E_NOT_IMPLEMENTED` 并在 `details` 指到 BL-005。
- 不做删除 / 隔离 / 解锁 / 歌单命令；不提供跳过确认的写操作；不提供写用户设置的参数。
- 不改 `SCHEMA_VERSION=6`（计划文件式存储，不入库）；不改 `ENGINE_VERSION=1`、`core/analyzer.py`。
- 不改旧 CLI（`main.py --scan / --export-manifest / --verify / --sentinel` 行为与退出码原样）。
- 不改 `core` 既有原语的行为（`build_*_plan` / `execute_*` / `record_ops` / `execute_receipt_undo` 口径不动）；不清理终态计划文件。
- 不接网络 / LLM；不引入第三方依赖（`msvcrt` / `winreg` / `configparser` 均为标准库）。
- Step 5 之外不碰 GUI：去重 / 隔离 / 还原 / 歌单 / 解锁等写入口**不加锁、不改编排**（登记为已知边界，见设计书 §3.3）。

## 命令面与参数（落地口径）

| 命令 | 位置参数 | 选项 | 写什么 |
|---|---|---|---|
| `plan rename` | `<dir>` | `--policy quality\|title-artist\|artist-title`（默认 `quality`）、`--verdict <key>`（可重复/逗号）、`--rel-path <p>`（可重复）、`--search <substr>`、`--ttl-minutes 5..10080`（默认 1440） | 只写计划文件 |
| `plan organize` | `<dir>` | `--template <t>`（默认 `DEFAULT_TEMPLATE`）、范围参数同上、`--ttl-minutes` | 只写计划文件 |
| `plans` | `<dir>` | `--limit 1..500`（默认 50）、`--all`（含终态） | 无 |
| `show-plan` | `<dir> <plan_id>` | `--items-limit 1..10000`（默认 500） | 无 |
| `apply` | `<dir> <plan_id>` | `--confirm`（必填 flag）、`--expect-digest <sha256>`、`--safe-mode auto\|on\|off`（默认 `auto`） | 业务文件 + `.soniccheck`（journal / `.bak` / 计划状态） |
| `undo` | `<dir> <batch_id>` | `--confirm`（执行必填）、`--dry-run`、`--entry <source:id>`（可重复，条目级）、`--safe-mode` | 业务文件 + `.soniccheck` |
| `cancel-plan` | `<dir> <plan_id>` | 无 | 只改计划文件状态 |

## 错误码与退出码矩阵

| 命令 | 可能退出码 | 关键错误码 |
|---|---|---|
| `plan` | 0 / 2 / 12 / 13 / 20 | `E_BAD_ARGS`、`E_STATE_CONFLICT`（安全模式拒绝 organize / 设置读不到）、`E_PATH_*` |
| `plans` / `show-plan` | 0 / 2 / 10 / 13 / 20 | `E_PLAN_NOT_FOUND`、`E_PLAN_INVALID` |
| `apply` | 0 / 2 / 6 / 10 / 11 / 12 / 13 / 14 / 20 / 130 | `E_PLAN_NOT_FOUND/EXPIRED/CANCELLED`、`E_CONFIRM_REQUIRED/MISMATCH`、`E_STATE_CONFLICT`、`E_PLAN_INVALID`、`E_LIB_LOCKED`、`E_PARTIAL_FAILED`、`E_INTERRUPTED` |
| `undo` | 0 / 2 / 6 / 10 / 11 / 13 / 14 / 20 / 130 | `E_BATCH_NOT_FOUND`、`E_CONFIRM_REQUIRED`、`E_LIB_LOCKED`、`E_PARTIAL_FAILED` |
| `cancel-plan` | 0 / 2 / 10 / 13 / 20 | `E_PLAN_NOT_FOUND`、`E_PLAN_EXPIRED`、`E_PLAN_CANCELLED`（已取消）、`E_PLAN_INVALID` |

零写入硬规则（任一前置失败）：不 `begin_batch`、不整库 `.bak`、不碰音频 / 标签 / 目录、不改计划状态（除「冲突作废」这一处元数据写入）。

## 分步实施（每步可独立提交、可回退）

| 步 | 内容 | 主要改动文件 | 验证 | 回退 |
|---:|---|---|---|---|
| 0 | ✅ **已完成（2026-12-27）** 只读实测：注册表布局（`HKCU\Software\SonicCheck\SonicCheck\settings` 与 `...\settings\marks`）与便携 INI 复验；结论已回写设计书 §1.3 / §3.4 | 无代码改动（探针脚本放 `%TEMP%`） | 探针输出 + 设计书回写（见「实施记录」） | 无（只读；一次性测试键测完已删） |
| 1 | ✅ **已完成（2026-12-27）** 设置读取 + 写锁 + 计划存储三个 `core` 模块 | `core/settings_reader.py`、`core/wlock.py`、`core/plan_store.py`（新，零既有文件改动） | `tests/test_settings_reader.py` 46/46、`tests/test_wlock.py` 32/32、`tests/test_plan_store.py` 81/81；`run_all.py` 58/58；`audit_slots_dynamic.py` 60 入口 | 删三个新文件（无既有文件改动） |
| 2 | ✅ **已完成（2026-12-27）** 写操作服务层 | `core/write_ops.py`（新，零既有文件改动） | `tests/test_write_ops_core.py` **96/96**；`run_all.py` 59 套件（唯一失败为已知 BL-027）；`audit_slots_dynamic.py` 60 入口 | 删新文件 |
| 3 | ✅ **已完成（2026-12-27）** CLI 接线（六命令 + 子命令 + 错误码 + capabilities + doctor 锁检查） | `cli/args.py`、`cli/errors.py`、`cli/app.py`、`cli/commands/{_write,plan,plans,show_plan,apply,undo,cancel_plan}.py`（新）、`cli/commands/capabilities.py`、`cli/commands/doctor.py`（服务层零改动） | `python -m cli capabilities`（18 命令、`planned` 为空、`subcommands`）；六命令 `--help` envelope；`tests/test_ai_cli_protocol.py` 156/156、`tests/test_ai_cli_phase2b.py` 87/87；端到端冒烟 47/47 + 12/12；`run_all.py` 59 套件全绿 | `git revert`（Phase 1/2/2B 行为不受影响） |
| 4 | ✅ **已完成（2026-12-27）** Phase 3 验收套件 + 冻结包重打包 + 全量门禁 + 三处 AC 驱动代码改动 + 文档回写 | `tests/test_ai_cli_phase3.py`（新）、`tests/test_ai_cli_frozen.py`（改）、`cli/commands/plan.py` / `cli/commands/apply.py` / `core/write_ops.py`（改） | `tests/test_ai_cli_phase3.py` **313/313**、`tests/test_ai_cli_frozen.py` **41/41**（新包）、`run_all.py` **60 套件**（59 绿 + 已知 BL-027）、`audit_slots_dynamic.py` 60 入口；冻结包 51.2 MB / 113 文件 / 无 ffmpeg | `git revert` |
| 5 | ✅ **已完成（2026-12-27）** GUI 切到服务层（独立提交 `286b293` 代码 + `c79dc87` 文档）：五处写入口改调 `core.write_ops` 并加 `_GuiWriteLock`；对话框 / 日志 / 表格同步不变 | `app_controllers.py`（+ 必要的 `widgets/*` 适配） | `tests/test_gui_write_ops.py` 42/42、`test_write_ops_core.py` 104/104、`tests/run_all.py` **61 套件全绿**、`dev/audit_slots_dynamic.py` 60 入口 | 单独 `git revert`（不影响 CLI） |
| 6 | ✅ **已完成（2026-12-27）** 文档回写 + 本地提交（不推送、不发版） | `docs/design/AI_CLI.md`、本任务书、`ROADMAP_v3.1.1-v3.2.0.md`（v0.15）、`BACKLOG.md`、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`、`PRD_v3.2.0_AI接入CLI.md`（v1.3）、`TASK_AI_CLI接口.md`（§5.4） | 文档自查 + 断链检查；`git status --short` 确认未把 `docs/skill/`、`ui-design-runs/` 加进暂存 | 文档提交单独 revert |

**工期估算**：Step 0–2 约 1 天，Step 3–4 约 1.5–2.5 天，Step 5 约 0.5–1 天，Step 6 约 0.5 天（拍板已完成，Step 0 已实测）。

## 验收标准

PRD §9.2 的 **AC-P3-1 ~ AC-P3-7** 原样保留（调用形态按设计书 §4 偏差 #1 补 `<dir>`）：

| 编号 | 给定 | 当 | 则 |
|---|---|---|---|
| AC-P3-1 | 有可改名文件的库 | `plan rename <lib> --policy quality` | 返回 `plan_id`；计划文件在 `<lib>/.soniccheck/ai/plans/<plan_id>.json`；业务文件零改动 |
| AC-P3-2 | 已生成计划 | `apply <lib> <plan_id>`（不带 `--confirm`） | exit 11 / `E_CONFIRM_REQUIRED`；零写入 |
| AC-P3-3 | 已生成计划后改了一个目标文件 | `apply <lib> <plan_id> --confirm` | exit 12 / `E_STATE_CONFLICT`；零写入；计划置 `conflict`（需重新 `plan`） |
| AC-P3-4 | 已生成计划且文件未变 | `apply <lib> <plan_id> --confirm` | exit 0；返回 `batch_id`、变更数、回执位置、undo 命令；journal 有对应批次；文件已改名 |
| AC-P3-5 | 上一步成功 | `undo <lib> <batch_id> --confirm` | 文件恢复原名；返回 ok / failed / skipped 统计与原因 |
| AC-P3-6 | 两个进程同时对同一库 `apply` | —— | 一个成功，另一个 exit 14 / `E_LIB_LOCKED`；无数据损坏 |
| AC-P3-7 | 安全模式开启的库 | 重复 AC-P3-1 ~ P3-4（rename） | 计划显示 `safe_mode:true`；apply 产物写到安全输出目录；源文件零改动；返回中标注不可撤销条目（`reversible:false`） |

补充验收 **AC-P3-8 ~ AC-P3-20** 见 [WRITE_SERVICE.md](../design/WRITE_SERVICE.md) §6（空计划、未扫描库、已 applied / cancelled / 过期、计划文件损坏、`--expect-digest`、`undo --dry-run`、缺 `--confirm` 的 undo、安全模式 organize 拒绝、设置读不到拒绝、质量标记一致性、目标被改名）。

## 门禁（Step 4 / Step 5 收尾必跑）

```powershell
$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'
$py = 'C:\Program Files\Python311\python.exe'
& $py tests/test_settings_reader.py; & $py tests/test_write_ops_core.py; & $py tests/test_plan_store.py; & $py tests/test_wlock.py
& $py tests/test_ai_cli_phase3.py; & $py tests/test_ai_cli_protocol.py
& $py tests/test_ai_cli_phase1.py; & $py tests/test_ai_cli_phase2.py; & $py tests/test_ai_cli_phase2b.py
& $py -m PyInstaller --noconfirm SonicCheckCLI.spec     # 冻结包重打包（不带 ffmpeg）
& $py tests/test_ai_cli_frozen.py
& $py tests/run_all.py                                   # 全量门禁（Phase 2B 后 55 套件；Step 1 后 58；Step 2 / Step 3 后 59；Step 4 后 60）
& $py dev/audit_slots_dynamic.py                         # Step 5 改 GUI 接线后必跑
```

不变量：`APP_VERSION` 仍 `3.1.0`（发版另批）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 无 Qt import、旧 CLI 四参数行为与退出码不变。

## 风险与回退

见 [WRITE_SERVICE.md](../design/WRITE_SERVICE.md) §8。要点：Step 5 的 GUI 回归面最大（逐入口切换 + 每步全量门禁）；设置读取方向错误会直接改原文件（`source="error"` 一律拒绝写）；锁只覆盖首批入口（其余靠指纹 + TTL 兜底）。

## 依赖

| 依赖 | 状态 | 说明 |
|---|---|---|
| DEP-01 六态 Qt-free | ✅ 已完成（`core/verdicts.py`） | 计划构建吃 `core.incremental.item_from_cache` 的 ResultItem |
| DEP-02 写操作服务层 | ✅ **Step 2 已落地（2026-12-27，`core/write_ops.py`），Step 3 CLI 接线、Step 5 GUI 接入后已闭环** | [WRITE_SERVICE.md](../design/WRITE_SERVICE.md) v1.5；服务层只做编排、统一 `WriteOpError`；六命令只做参数解析与 envelope |
| DEP-03 曲库写锁 | ✅ Step 1 已落地（`core/wlock.py`），Step 3 已在 `apply` / `undo` / `doctor` 接线，Step 4 验收含「失败后锁必释放」与并发实测 | 退出码 14 首次落地；锁区在 EOF 之外（`LOCK_OFFSET=65536`），`probe` 非破坏性 |
| DEP-04 无 Qt 读设置 | ✅ Step 0 布局实测 + Step 1 已落地（`core/settings_reader.py`） | 便携 INI 与注册表两条路径都已验证；本机注册表现状已变（`HKCU\Software\SonicCheck\SonicCheck` 已有设置，读取走 `source="registry"`），故 Step 4 套件一律用 `SONICCHECK_CONFIG_DIR` + 便携 INI 隔离 |
| DEP-05 冻结 console stdout | ✅ 已验证（AC-P0-4） | Step 4 已完成写命令冻结冒烟（`tests/test_ai_cli_frozen.py` 41/41，`dist/` 已是 Step 4 重打包产物） |
| DEP-06 门禁基线 | ✅ 55/55 → Step 1 后 58/58 → Step 2 / Step 3 后 59 → **Step 4 后 60 套件（59 绿 + 已知 BL-027）** | 每步收尾复跑；Step 4 本次全量仅 `test_theme_p2d.py` 失败（已知 BL-027，单跑 22/22 全绿） |
| DEP-07 scanner 排除 `.soniccheck` | ✅ 满足 | 验收时顺带断言计划文件不被当音频枚举 |
| 拍板 Q-01~Q-06 | ✅ 已拍板（2026-12-27，按推荐） | 见设计书 §7：cancel 标 `cancelled` 保留 / 其余 GUI 写入口同期不加锁 / `undo` 需 `--confirm` + `--dry-run` / 新增 `E_PLAN_INVALID`(13) / GUI 切换作 Step 5 独立提交 / TTL 默认 1440 分钟 |
| 拍板 Q-07 / Q-08 | ✅ 已拍板（2026-12-27，按推荐） | 见设计书 §10.4：安全模式 `undo` 拒绝执行（12 + `safe_mode_blocks_undo`，`--safe-mode off` 放行、`--dry-run` 不受限）/ 整批 `undo` 补齐跳过明细 |

## 实施记录

### Step 0：设置读取实测（2026-12-27，已完成）

**做了什么**：验证「无 Qt 读用户设置」的两条路径布局，结论回写设计书 §1.3 / §3.4。**无代码改动**；探针脚本 `sc_step0_reg_probe.py` 放 `%TEMP%`，可弃。

**便携 INI（临时文件，测完即删）**

| 写入键 | INI 落点 | 实测值 |
|---|---|---|
| `settings/safe` = `True` | `[settings]` / `safe` | `true` |
| `settings/marks/true` | `[settings]` / `marks\true` | `_真无损` |
| `settings/marks/fake` | `[settings]` / `marks\fake` | `_假无损` |
| `settings/marks/position` | `[settings]` / `marks\position` | `suffix` |
| `settings/threads` = 8 | `[settings]` / `threads` | `8` |

`configparser` 可直接读（需 `optionxform=str` 保留键大小写）；bool 存 `true` / `false`。

**注册表（一次性测试组织名 `SonicCheckProbeTmp`，测完即删）**

- `QSettings(ORG, APP)` → `\HKEY_CURRENT_USER\Software\<ORG>\<APP>`（与 `main.py` 的 `setOrganizationName(ORG_NAME)` / `setApplicationName(APP_NAME)` 一致，真实路径即 `HKCU\Software\SonicCheck\SonicCheck`）。
- `settings/safe` → 子键 `settings` 的值 `safe`，**REG_SZ 字符串 `'true'`**（type=1）；`settings/threads` → REG_DWORD（type=4）值 `8`。
- `settings/marks/true|fake|position` → 子键 `settings\marks` 下的值 `true` / `fake` / `position`（REG_SZ）。
- `winreg` 无 Qt 回读与 QSettings 回读一致：`safe: True`、`position: 'suffix'`、`threads: 8`。
- 清理确认：测试键 `Software\SonicCheckProbeTmp` 已删除；真实键 `HKCU\Software\SonicCheck` 未被触碰。

**本机真实状态**：`HKCU\Software\SonicCheck` 存在但**为空**（无子键、无值）；`HKCU\Software\SonicCheck\SonicCheck`（实际设置键）**不存在** → 这台机没有 GUI 写过的用户设置，读取走「键不存在 → `source="default"`（`safe=False`、默认标记）」，不是 `source="error"`。

**对 Step 1 的口径固化**

1. bool 在注册表是 REG_SZ 字符串，判定统一 `str(raw).strip().lower() in {"true","1","yes","on"}`；
2. `winreg` 走默认 64 位视图，**不要**加 `KEY_WOW64_32KEY`；
3. `FileNotFoundError`（键 / 值不存在）→ 默认值；其他 `OSError` → `source="error"`（写命令拒绝执行）；
4. 本批只读 `safe` 与 `marks/*`，`settings/threads` / `seconds` / `recent_folders` / `window_geometry` 等不读。

### Step 1：三个 core 模块 + 三套单测（2026-12-27，已完成）

**做了什么**：新增 3 个 Qt-free 模块 + 3 套单测，**零既有文件改动**；代码 + 测试一个本地提交 `216cca6`（未推送、未发版）。

| 文件 | 交付内容 |
|---|---|
| `core/settings_reader.py` | `read_ini_settings` / `read_registry_settings` / `read_user_settings` / `apply_marks_config` / `resolve_safe_mode` / `describe` / `settings_source_is_usable`；四种来源 `portable-ini` / `registry` / `default` / `error`（`error` 时写命令必须拒绝执行） |
| `core/wlock.py` | `library_write_lock`（`msvcrt.locking(LK_NBLCK)`，锁区 `LOCK_OFFSET=65536` 落在 EOF 之外）、`probe_write_lock`（非破坏性）、`lock_path` / `read_holder`；`LockBusy`（`E_LIB_LOCKED`）/ `LockUnavailable` |
| `core/plan_store.py` | `build_record` / `save_plan`（临时文件 + `os.replace` 原子写）/ `load_plan` / `list_plans` / `mark_applied` / `mark_cancelled`（= `cancel_plan`）/ `mark_conflict` / `compute_digest` / `summarize`；`PLAN_SCHEMA="cli.plan/1.0"`、TTL 5..10080（默认 1440）、懒过期、终态保留、plan_id 正则防路径穿越、损坏文件以 `state="invalid"` 如实列出 |
| 测试 | `tests/test_settings_reader.py` **46/46**、`tests/test_wlock.py` **32/32**（含跨进程 `subprocess`）、`tests/test_plan_store.py` **81/81** |

**门禁**：`tests/run_all.py` **58/58 套件**（基线 55 + 新增 3）；`dev/audit_slots_dynamic.py` 60 入口无异常。
不变量保持：`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 无 Qt import；
三个新模块导入后 `sys.modules` 无 `PyQt6` / `widgets`；`settings_reader` 只读（不写注册表、不写设置文件）。

**实施中的三处主动偏离**（已同步设计书 §3.2 / §3.3 / §9）：

1. `probe_write_lock` 改为**非破坏性**（不取锁、不建目录 / 文件、不写盘），用「锁文件 holder + pid 存活性」判定 —— 否则 `doctor` 探测会把并发的 `apply` 挤成 14；
2. 低层抛**类型化异常**（`LockBusy` / `LockUnavailable` / `Plan*Error`，都带 `.code` + `.details`），`WriteOpError` 统一包装留到 **Step 2** 服务层；
3. **锁区落在 EOF 之外**（`LOCK_OFFSET=65536`、holder 写入上限 4096 字节）+ 放锁后清空 holder、锁文件保留 —— 探针实测 Windows 字节范围锁是强制锁：锁第 0 字节后别的句柄**读**该文件直接 `PermissionError`，`doctor` 与 `LockBusy.details.holder` 会全部拿不到信息。

**给 Step 2 的接口前提**（Step 1 已固化，勿绕过）：

- 取锁：`with library_write_lock(root, command="apply")`，捕获 `LockBusy` → `WriteOpError("E_LIB_LOCKED", details={lock_path, holder})`；`--dry-run` / 只读命令不加锁。
- 计划读写只走 `plan_store`（不要自己拼 JSON / 自己算摘要）；`load_plan` 已给 `expired` / `effective_state`，落盘记录不带这两个派生字段。
- 设置：先 `read_user_settings()`，`settings_source_is_usable(settings)` 为 False → 拒绝写（`E_STATE_CONFLICT` + `reason="settings_unreadable"`）；构建计划前 `apply_marks_config(settings)` 注入标记，`resolve_safe_mode` / `describe` 给出 `safe_mode` + 来源。

### Step 2：写操作服务层 + 单测（2026-12-27，已完成）

**做了什么**：新增 `core/write_ops.py` + `tests/test_write_ops_core.py`，**零既有文件改动**；代码 + 测试一个本地提交 `9bbb78f`（未推送、未发版）。

| 入口 | 说明 |
|---|---|
| `plan_rename` / `plan_organize` | 草稿（不落盘、零写入）；`quality` / `title-artist` / `artist-title` 与 core 原语等价；`plan_organize` 安全模式直接拒绝 |
| `create_plan` | 草稿 → 计划文件（空计划不落盘）；TTL 越界 → `E_BAD_ARGS` |
| `fingerprint_ops` / `verify_plan` | 指纹采集 + 全量前置校验（`src_missing` / `src_changed` / `dst_exists` / `parent_conflict`；安全模式按映射后目标判定；缺指纹按冲突 fail-closed） |
| `apply_plan` | 执行 + 记账（调用方保证已持锁、已过校验）：rename 记 `rename`（可逆）、安全模式记 `copy`（不可逆）、organize 记 `organize`；单条失败不中断 |
| `run_apply` | 零写入顺序全流程：设置 → 读计划 → `--confirm` / `--expect-digest` → 取锁 → 指纹校验 → 开状态库 → `begin_batch` → 执行 → 记账 → `end_batch` → 放锁 → 计划置 `applied` |
| `preview_undo` / `undo_batch` / `run_undo` | 走 `core.receipts` 同一条撤销路径；`dry_run` 只读、不加锁（`readonly_db` 不建库、不 checkpoint） |
| `safe_output_root` / `safe_map` | 与 GUI `_safe_root` / `_safe_map` 同口径 |

**门禁**：`tests/test_write_ops_core.py` **96/96**；`tests/run_all.py` **59 套件**（基线 58 + 新增 1；唯一失败为已知 **BL-027** `test_theme_p2d.py` 解释器退出阶段偶发 access violation，单跑 22/22 全绿、断言无失败）；`dev/audit_slots_dynamic.py` 60 入口无异常。
不变量保持：`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 仍 12 命令且无 Qt import；`core/write_ops.py` 经 AST 审计无 `cli` / `PySide*` / `PyQt*` 导入、无 Qt 符号。

**实施中的扩展与偏离**（已同步设计书 §10.2）：① 服务层补了全流程入口 `run_apply` / `run_undo` / `create_plan` / `readonly_db`（CLI 只做参数解析与 envelope）；② `plan_*` 增加 `settings` / `safe_mode_override` 关键字（测试与 CLI 可显式注入设置）；③ 设置读不到时显式 `--safe-mode on|off` 可放行（`safe_mode_source="override"`）；④ **安全模式拒绝执行 `undo`**（`safe_mode_blocks_undo`，`--safe-mode off` 放行，`--dry-run` 不受限）；⑤ 整批 `undo` 补齐「已撤销 / 原条目失败 / 不可逆」跳过明细；⑥ 记账 / 收尾 `sqlite3.Error` 记 `notes` + `journal_error` 不抛（文件已动，不能让命令看起来像没执行）；⑦ 缺指纹按 `src_changed` 冲突处理。

**给 Step 3 的接口前提**（Step 2 已固化，勿绕过）：

- CLI 六命令只做参数解析 + envelope：计划构建走 `plan_rename` / `plan_organize` + `create_plan`，列表 / 详情 / 取消直接用 `plan_store`（`list_plans` / `load_plan` / `mark_cancelled`），执行走 `run_apply`，撤销走 `run_undo`。
- 错误映射：`WriteOpError.code` 与 `cli/errors.py` 同名；**Step 3 需在 `cli/errors.py` 注册 `E_PLAN_INVALID`(13)**（Q-04），其余码已注册。
- `apply` 失败语义：`result["failed"] > 0` → `E_PARTIAL_FAILED`(6)，`data` 为 null，失败清单与 `batch_id` 放 `error.details`（`failed_items` + `failed_truncated` + `undo_hint`）。
- `run_apply` / `run_undo` 的 `settings` 参数留给 CLI 注入（默认不传即读真实设置）；`--safe-mode` 对应 `safe_mode_override`。
- **已拍板（2026-12-27，按推荐）**：Q-07 安全模式下 `undo` 拒绝执行、Q-08 整批 `undo` 补齐跳过明细 —— 服务层实现保留不变，设计书 §10.4 已改为拍板记录。

### Step 3：CLI 六命令接线（2026-12-27，已完成）

**做了什么**：`cli/args.py`（18 命令 + `plan` 二级子命令 + 六命令参数面）、`cli/errors.py`（注册 `E_PLAN_INVALID`=13）、`cli/app.py`（注册 18 命令）、新增 `cli/commands/{_write,plan,plans,show_plan,apply,undo,cancel_plan}.py`、`cli/commands/capabilities.py`（写入面 + `subcommands` + 退出码 + `write_operations` / `conventions` / `safety`）、`cli/commands/doctor.py`（锁检查改用 `probe_write_lock`）；**服务层四个模块零改动**。代码 + 测试一个本地提交、文档一个本地提交（未推送、未发版）。

**落地要点**：

- `plan rename|organize`：只写计划文件；空计划 → `plan_id:null` / `saved:false` + 「空计划」warning（exit 0，不落盘）；未扫描曲库沿用 `connect_readonly` 的 warning；状态库里磁盘已不存在的行被剔除并给 `missing_on_disk` warning。
- `plans` / `show-plan`：只读（`--all` 含终态；`--items-limit` 截断 + `items_truncated`；过期 / 已取消 / 已执行 / 已作废照常展示 + warning）。
- `apply`：缺 `--confirm` → 11、`--expect-digest` 不符 → 11、锁占用 → 14、指纹冲突 → 12（计划置 `conflict`），四类前置失败均**零写入**；成功返回 `batch_id` / `applied` / `journal_action` / `reversible` / `undo_hint`；`failed>0` → `E_PARTIAL_FAILED`(6) 且 `data=null`。
- `undo`：`--dry-run` 走服务层只读预览（零写入、不加锁）；执行需 `--confirm`；`--entry <source>:<id>`（source ∈ journal/decision，格式非法 → 2）；安全模式拒绝（12 + `safe_mode_blocks_undo`）。
- `cancel-plan`：`mark_cancelled`，`state=cancelled`；重复取消 / 已取消计划 apply → 10。
- 六个写命令自己登记脱敏根（`ctx.add_redact_root`），因此**失败路径**的 `--redact-paths` 也生效。
- envelope 条目 / 跳过 / 冲突一律给相对路径（`src_rel` / `dst_rel` / `path_rel`），计划文件内仍存绝对路径。

**门禁**：`tests/test_ai_cli_protocol.py` **156/156**、`tests/test_ai_cli_phase2b.py` **87/87**（已按 18 命令 / `planned` 清空 / 写命令标记 / `plan` 二级子命令 / doctor 锁接线同步）；`tests/run_all.py` **59 套件全绿**（本次已知 BL-027 未复现）；`dev/audit_slots_dynamic.py` **60 入口**无异常；端到端冒烟 47/47 + 12/12（临时脚本，Step 4 固化为仓库内套件）。

**实施偏离**（7 项，已同步设计书 §11.2）：相对路径 envelope、剔除磁盘不存在的状态库行、`undo` / `cancel-plan` 退出码含 12、计划文件 `params` 不存范围过滤、`--rel-path` = 精确路径或目录前缀、`--dry-run` 与 `--confirm` 同给以预览为准、`doctor` 锁被占用时 `ok` 仍为 true 并给 `writes_blocked`。

### Step 4：验收套件 + 冻结包重打包 + 全量门禁（2026-12-27，已完成）

- **新增 `tests/test_ai_cli_phase3.py`**（约 1300 行、12 个分节 + main）：AC-P3-1~20 命令面侧逐条验收，附错误码矩阵、`--redact-paths` 成功与失败路径、TTL / `--items-limit` / `--limit` 边界、capabilities 写命令面、doctor 锁 absent / free、执行期单条失败 `E_PARTIAL_FAILED`(6)。夹具在临时目录直接写状态库行（不依赖 ffmpeg），配置用 `SONICCHECK_CONFIG_DIR` + 便携指针 / INI 隔离（**本机注册表现已存在真实设置**，`source` 会变成 `registry`，不隔离会污染断言）。
- **首跑 299 通过 / 8 失败 → 全部为测试设计问题，非产品缺陷**：① 冲突场景的 `.soniccheck/write.lock` 被算作写入（取锁必然创建，属协调产物）→ 快照一律排除锁文件与 sqlite 边车，并新增「失败后锁已释放」断言（`probe_write_lock`）；② 安全模式 apply 会正常记账 `copy` 批次并留整库 `.bak` → 快照改用 `include_state=False`，AC-P3-17 与显式 `--safe-mode on` 只断言**业务文件**零改动；③ `apply` 冲突明细原本给绝对路径 `path` / `dst`（与 `show-plan` 的 `path_rel` / `dst_rel` 不一致）→ 落到下方代码改动 ③。**复跑 313/313，exit 0**。
- **三处 AC 驱动的代码改动**（详见设计书 §12.2）：① `core/write_ops.py::_draft()` + `cli/commands/plan.py` 的 `data` 补 `settings_source` / `settings_path` / `settings_error`（AC-P3-19）；② `cli/commands/plan.py` 未扫描库追加「先运行 scan」warning（AC-P3-9）；③ `cli/commands/apply.py` 新增 `_relativize_details()`，`E_STATE_CONFLICT` 的 `details.conflicts[]` 统一给 `path_rel` / `dst_rel`，与 `show-plan` 同口径（AC-P3-20 + 偏离 ①）。
- **`tests/test_ai_cli_frozen.py` 扩写**：capabilities 断言十二命令 → 十八命令 + `planned == []` + 写命令面（`writes_plan_file` / `writes_files` / `writes_state_db` / `read_only`）；新增模块级 `parse()` / `biz_names()` / `enable_portable()` / `build_scanned_lib()` 与**写命令冻结冒烟**：源解释器造已扫描曲库（不需 ffmpeg），冻结 exe 走 `plan rename --redact-paths` → `plans` → `show-plan` → `apply`（缺 `--confirm` → 11 零写入）→ `apply --confirm --expect-digest`（0，文件名与计划 dst 一致）→ `undo --dry-run`（0，只读）→ `undo --confirm`（0，文件复原）→ `plan organize`（0）→ `cancel-plan`（0，`state=cancelled`）→ `plan dedupe`（2 `E_NOT_IMPLEMENTED`）。
- **冻结包重打包**：`& $py -m PyInstaller --noconfirm SonicCheckCLI.spec` → `PYI_EXIT=0`；产物 `dist/SonicCheckCLI/` **51.2 MB / 113 文件 / ffmpeg_bundled=0**；冻结套件 **41/41，exit 0**。
- **门禁**：`tests/test_ai_cli_phase3.py` 313/313；`tests/test_ai_cli_frozen.py` 41/41；`tests/test_ai_cli_protocol.py` 156/156；`tests/test_ai_cli_phase2b.py` 87/87；`tests/test_write_ops_core.py` 96/96；`tests/test_settings_reader.py` / `test_wlock.py` / `test_plan_store.py` 全绿；`dev/audit_slots_dynamic.py` **60 入口**无异常；`tests/run_all.py` **60 套件**（59 绿，唯一失败 `test_theme_p2d.py` 为已知 **BL-027** 解释器退出阶段偶发崩溃，单跑 22/22 全绿、断言无失败，非本步引入）。
- **AC-P3-11 口径澄清（文档定稿，不改代码）**：设计书 §6 原文把 `show-plan` 与 `apply` 并列写成 exit 10，与任务书错误码矩阵（`show-plan` 只有 `E_PLAN_NOT_FOUND` / `E_PLAN_INVALID` 走 10 / 13）及 Q-01 冲突。定稿：`apply` / `cancel-plan` 严格 10；`show-plan` 是只读审计命令，已取消 / 已过期 / 已执行 / 已作废**照常 exit 0** + warning + `state` / `effective_state` / `expired`（套件与冻结冒烟均按此断言）。
- （Step 4 当时）**Step 5 / Step 6 未开工**；推送、v3.1.1 / v3.2.0 发版未获批准；`docs/skill/`、`ui-design-runs/` 未入库。

### Step 5：GUI 五处写入口切服务层 + 加锁（2026-12-27，已完成）

- **服务层增量扩展**（`core/write_ops.py`）：新增 `ops_to_items()`（已进 `__all__`）与 `apply_plan()` 四个**可选**参数 `journal_action` / `begin_note` / `end_summary` / `with_results`；默认值与 CLI 完全一致，CLI 六命令行为零变化（`test_ai_cli_phase3.py` 313/313、冻结冒烟 41/41 未变）。
- **GUI 侧**（`app_controllers.py`）：新增模块级 `_GuiWriteLock` + 控制器 `_write_root()` / `_write_lock()`，五处入口逐条切换——
  - `_run_rename_plan` / `_organize_move`：执行 + 记账改调 `write_ops.apply_plan`（`kind=rename` / `organize`，`journal_action` 显式给，`begin_note=""`，`end_summary` 复现旧中文摘要，`with_results=True` 供逐条日志与表格同步）；
  - `_apply_receipt_undo`：预览 / 执行改调 `write_ops.preview_undo` / `undo_batch`；
  - `_organize_tag_write` / `on_undo_batch`：**只加锁**（服务层无对应入口 / 语义不同）。
- **锁语义**：与 CLI 共用 `core.wlock`；`LockBusy` / `LockUnavailable` / 锁层异常 / 曲库根为空 → 日志 + 弹窗 + **零写入**，绝不静默降级；确认对话框在锁外，写阶段才取锁；五处入口互不嵌套。
- **保留的旧路径**：无状态库（`db is None`）仍走「不记账直接执行」降级路径（仍持锁）；`_begin` / `_record` / `_end` 三个记账 helper 保留（去重 / 隔离 / 还原 / 歌单 / 解锁仍在用）。
- **新增 `tests/test_gui_write_ops.py`（42/42）** + `tests/test_write_ops_core.py` J 节（104/104）+ `tests/test_slot_refs.py` 登记新类 `_GuiWriteLock`。
- **门禁**：`tests/run_all.py` **61 套件全绿**（BL-027 本轮未复现，`test_theme_p2d.py` 22/22）；`dev/audit_slots_dynamic.py` **60 入口**；`test_rename_flow.py` 6/6、`test_receipts.py` 63/63、`test_receipts_ui.py` 32/32、`test_workbench_ui.py` 33/33、`test_wlock.py` 32/32。
- **行为差异**（详见设计书 §13.4）：状态库可用但 `begin_batch` 失败 → 整体拒绝（旧为不记账继续）；整批回执撤销的跳过明细变多；GUI 不加指纹校验门。
- （Step 5 当时）**Step 6（文档收尾）未开工**；推送、v3.1.1 / v3.2.0 发版未获批准；`docs/skill/`、`ui-design-runs/` 未入库。

### Step 6：文档收尾（2026-12-27，已完成）

**做了什么**：纯文档回写 + 一个本地提交（不推送、不发版）；**零代码 / 零测试改动**，门禁数字沿用 Step 5 实测（61 套件全绿）。

| 文档 | 回写内容 |
|---|---|
| `docs/design/AI_CLI.md` | 升为含 Phase 3 的 as-built：头部状态 / 验收数字（协议 156、phase1 174、phase2 87、phase2b 87、phase3 313、frozen 41；write_ops 104、settings_reader 46、wlock 32、plan_store 81、gui_write_ops 42、全量 61）；目录与职责表补 `write_ops.py` / `plan_store.py` / `wlock.py` / `settings_reader.py` / `app_controllers.py` 与 `cli/commands/plan|plans|show_plan|apply|undo|cancel_plan|_write`（`COMMANDS` 18、`errors.py` 26、`PLANNED={}`）；命令面 18 行；六写命令 `data` 字段；退出码表 10 / 11 / 12 / 14 落地；doctor `lock` 改为 `probe_write_lock`；新增「GUI 五处写入口」节；写操作数据流；关键决策 22~33（计划存储 / 写锁 / apply 零写入顺序 / 指纹四类 / 安全模式 / Q-01~Q08 / Step 5）；边界与失败模式追加 Phase 3 行；已知遗留与「PRD 偏差回写」表；验证方式 61 套件 + 六写命令示例 |
| `docs/guide/ONBOARDING.md` | AI CLI 行 → 18 命令含 Phase 3；跑起来示例补 `plan → show-plan → apply → undo → cancel-plan`；冻结包 51.1 → 51.2MB；门禁 55 → 61 套件并补列 6 个新套件；代码地图 `cli/` 补写命令与 `_write`、`app_controllers.py` 补 Step 5 说明、`core/` 43 → 47 模块并补四新模块；tests 55 → 61；在办批次补 Phase 3 全部完成、ROADMAP v0.15、handoff 续十四 |
| `docs/tasks/PRD_v3.2.0_AI接入CLI.md` | **v1.2 → v1.3**：回写 7 处偏差（① 写命令一律带 `<dir>`：US-09/10/11、§5 流程图、F-2、F-4、AC-P3-2~5；② EX-17 安全模式只对 rename 成立、organize 与 undo 执行被拒；③ `cancel-plan` 保留计划文件；④ `--confirm` flag + `E_CONFIRM_MISMATCH` 给 `--expect-digest`；⑤ `undo` 需 `--confirm` + `--dry-run` 预览 + `--entry`；⑥ 计划范围参数与 `--ttl-minutes`，无 `--select` / `--out`；⑦ `plan dedupe` / `tag-write` 为 `E_NOT_IMPLEMENTED`）；顺手：EX-06 / EX-09 措辞、门禁 51 → 61、变更记录 v1.3 行 |
| `docs/tasks/TASK_AI_CLI接口.md` | 状态行注明已按 Phase 3 as-built 回写；§5.4 整表重写（命令面、参数、未实现子命令、`cancel-plan` 保留文件）；拍板状态追加 Q-01~Q-08 |
| `docs/tasks/TASK_AI_CLI_Phase3.md` | 本文件：状态行 / 分步表 Step 5、Step 6 标 ✅ / DEP-02 v1.5 / 本节实施记录 |
| `docs/tasks/ROADMAP_v3.1.1-v3.2.0.md` | **v0.15**：状态行、§0.1 排序表、§2.4 Phase 3 行、Step 6 实施记录、变更记录 v0.15 行 |
| `docs/tasks/BACKLOG.md` | 追加「v3.2.0 Phase 3 Step 6 增量（2026-12-27，纯文档、未发版）」段 |
| `docs/handoff/INDEX.md` | 续十三标题标「已被续十四更新」+ 末尾追加续十四（Phase 3 完成状态 / 提交 / 未做与未决） |

**自查**：相对链接目标全部存在（断链脚本检查 0 断链）；`git status --short` 确认 `docs/skill/`、`ui-design-runs/` 未进暂存；改动范围仅上述 8 份文档。

## 验收结果（Step 4 已填，AC-P3-1~20 全绿）

| AC | 结果 | 实测证据（`tests/test_ai_cli_phase3.py`，313/313） |
|---|---|---|
| AC-P3-1 | ✅ | 计划落盘 + 业务文件与状态库零改动；`plans` / `show-plan` 复核摘要与条目一致 |
| AC-P3-2 | ✅ | 缺 `--confirm` → 11 + 零写入（details 给 `plan_id` / `plan_digest` / `total`） |
| AC-P3-3 | ✅ | 改目标后 apply → 12 + 零写入 + 计划置 `conflict` |
| AC-P3-4 | ✅ | 正常 apply → 0 + `batch_id` + 落盘文件名与计划 `dst` 一致 + `receipts` 记 1 批 3 条 |
| AC-P3-5 | ✅ | `undo --confirm` → 文件复原 + ok / failed / skipped；条目级 `--entry`；重复撤销全跳过（Q-08） |
| AC-P3-6 | ✅ | 父进程持锁 → 14 + 零写入 + `doctor` 报 `held`；两进程竞争恰好一个 exit 0、文件各改名一次、只记一批 |
| AC-P3-7 | ✅ | 安全模式 rename → 安全输出目录 + 源零改动 + `reversible:false` |
| AC-P3-8 | ✅ | 已扫描无可改名 → 0 + `plan_id:null` + 不落盘 + skipped「已是目标名」 |
| AC-P3-9 | ✅ | 未扫描库 → 0 + warning「先运行 scan」+ 不建 `.soniccheck` |
| AC-P3-10 | ✅ | 已 applied 再 apply → 12 + `plan_state="applied"` + 零写入 |
| AC-P3-11 | ✅ | `apply` / `cancel-plan` → 10；`show-plan` 0 + warning（口径见上） |
| AC-P3-12 | ✅ | 损坏四形态（非法 JSON / 摘要不符 / schema 不符 / 缺字段）→ 13 + 零写入 + `plans --all` 如实列 `invalid` |
| AC-P3-13 | ✅ | `--expect-digest` 错值 → 11 `E_CONFIRM_MISMATCH` + 零写入 |
| AC-P3-14 | ✅ | `undo --dry-run` → 0 + 只读预览 + 字节不变 |
| AC-P3-15 | ✅ | `undo` 缺 `--confirm` → 11 + 零写入 |
| AC-P3-16 | ✅ | 安全模式 `plan organize` / `apply organize` → 12 + `safe_mode_blocks_organize` + 不建计划 + 源零改动 |
| AC-P3-17 | ✅ | 安全模式 rename apply → `<曲库名>_安全输出` + 源零改动 + `copy` + `reversible:false`；`undo` 执行被拒（Q-07），预览与 `--safe-mode off` 放行 |
| AC-P3-18 | ✅ | 设置读失败 → plan / apply 12 + `settings_unreadable` + 零写入 + hint；`--safe-mode off` 显式放行（来源记 `override`） |
| AC-P3-19 | ✅ | 自定义标记（后缀 / 前缀）生效 + `marks_config` / `settings_source` / `settings_path` / `settings_error` 如实声明 |
| AC-P3-20 | ✅ | `src_changed` / `src_missing` / `dst_exists` / `parent_conflict` → 12 + 零写入 + 计划置 `conflict` + 失败后锁已释放 |

**附加验收（超出 AC 清单）**：范围过滤（`--rel-path` / `--limit` / `--items-limit` 边界）、`--redact-paths` 在成功与失败路径均不泄漏曲库根、capabilities 写命令面声明与**观测退出码 ⊆ 声明**、doctor 锁 `absent` / `free`、执行期单条失败 `E_PARTIAL_FAILED`(6)（Windows 下父进程持源文件读句柄 → 子进程 `os.rename` 抛 `PermissionError [WinError 32]`，已成功条目不回滚）。

**门禁数字与产物**（2026-12-27 实测）：`test_ai_cli_phase3.py` **313/313**；`test_ai_cli_frozen.py` **41/41**；`test_ai_cli_protocol.py` 156/156；`test_ai_cli_phase2b.py` 87/87；`test_write_ops_core.py` 96/96；`test_settings_reader.py` / `test_wlock.py` / `test_plan_store.py` 全绿（46 / 32 / 81 基线未变）；`run_all.py` **60 套件**（59 绿 + 已知 BL-027）；`audit_slots_dynamic.py` **60 入口**；冻结包 **51.2 MB / 113 文件 / 无 ffmpeg**。

**历史局部结果（保留）**

Step 1 局部结果：三套新单测全绿（46/46、32/32、81/81），`run_all.py` 58/58，`audit_slots_dynamic.py` 60 入口；AC-P3-1~20 属 Step 3 / Step 4 验收范围，尚未开始。

Step 2 局部结果：`tests/test_write_ops_core.py` 96/96，`run_all.py` 59 套件（唯一失败为已知 BL-027 偶发退出崩溃，非本步引入），`audit_slots_dynamic.py` 60 入口；服务层已覆盖 AC-P3-8~20 的**服务层侧**行为（空计划不落盘、已 applied / cancelled / 过期 / 损坏、digest 不符、undo 预览零写入、安全模式 organize 拒绝与 rename 复制、设置读不到拒绝、标记一致性、冲突整批拒绝 + 计划置 `conflict`），但**命令面与 envelope 仍属 Step 3 / Step 4**。

Step 3 局部结果（命令面侧，临时冒烟证据，**正式逐条验收在 Step 4**）：AC-P3-1 计划落盘 + 业务零改动 ✅、AC-P3-2 缺 `--confirm` → 11 零写入 ✅、AC-P3-3 改目标后 apply → 12 零写入 + 计划置 `conflict` ✅、AC-P3-4 正常 apply → 0 + `batch_id` + 文件已改名 ✅、AC-P3-5 undo `--confirm` → 文件复原 + ok/failed/skipped ✅、AC-P3-6 持锁并发 → 14 `E_LIB_LOCKED` + 零写入 ✅、AC-P3-7 安全模式 rename → 安全输出目录 + 源零改动 + `reversible:false` ✅；AC-P3-8~20 的命令面表现（空计划、未扫描库、已 applied / cancelled / 过期、计划损坏、`--expect-digest`、`undo --dry-run`、缺 `--confirm` 的 undo、安全模式 organize / undo 拒绝、锁占用）均已在冒烟中实测通过，待 Step 4 套件固化。

