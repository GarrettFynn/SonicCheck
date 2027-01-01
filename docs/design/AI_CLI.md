# SonicCheck AI CLI（v3.2.0 Phase 0 + Phase 1 + Phase 2 + Phase 2B + Phase 3 as-built；v3.2.1 补丁批次 BL-005 / Q7、v3.2.2 收尾小批、v3.3.0 BL-008 六态契约迁移、v3.4.0 BL-006 可选 LLM 建议层已发布，Step 2 契约与 Step 3 总验收已回写）

> 一句话：给 AI 助手用的机器优先命令行入口——**stdout 只有 JSON（`scan` 可切 JSONL 事件流）、
> 失败必结构化、默认只读、写操作走 `plan → show-plan → apply --confirm → undo`**。
> Phase 0 定死协议骨架与 `capabilities` / `version` / `doctor`；
> Phase 1 落地只读三件套 `scan` / `query` / `report` 与 Q8~Q11 三处拍板改动（CLI 不带 ffmpeg、
> `E_PARTIAL_FAILED`=6、`E_INTERRUPTED`=130）；Phase 2 补齐只读查询面 `duplicates` / `receipts` /
> `advise`（Phase 2 纯规则建议；v3.4.0 BL-006 起可选 LLM 建议层默认关闭、双 flag `--llm --allow-network` 启用）与全局 `--redact-paths`；Phase 2B 补齐只读余项 `verify`（拿传输清单校验目标介质）
> / `sentinel`（新歌哨兵，默认 dry-run） / `export`（csv / html / md / json 统一导出）；
> **Phase 3 落地受控写操作**：`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`
> 六个写命令（`PLANNED` 清空），底层是四个新 Qt-free `core` 模块
> （`write_ops.py` / `plan_store.py` / `wlock.py` / `settings_reader.py`）；**GUI 写入口已切到同一服务层并共用同一把曲库写锁**（Phase 3 五处 + v3.2.1 三处 + v3.2.2 三处，**共十一处且全部持锁**）。
> **v3.2.1 部分（BL-005 + Q7，已并入 v3.2.2 合并补丁版）**：`plan dedupe` / `plan tag-write` 上线（`plan` 四子命令全部实现，`planned_subcommands` 清空）；GUI 写回标签 / 去重清除 / 隔离区处置三入口也切到服务层并加锁（GUI 写入口共八处）。
> **v3.2.2 部分（已并入 v3.2.2 合并补丁版）**：Q-02 余量清零——`on_restore`（还原清除）/ `on_playlist`（歌单复制）/ 格式解锁产出三入口接入曲库写锁（GUI 写入口共 **11 处**，无未加锁入口）；undo dedupe / 隔离区（`quarantine`）批次同步清理 `_待清除/.restore_map.json`（含撤销 restore 回补方向修正）；PRD 偏差 #7 正文已回写 PRD v1.4。
> **v3.3.0 BL-008 部分（已随 v3.3.0 发布；`APP_VERSION` 3.3.0）**：`CLI_SCHEMA_VERSION` 1.0→**1.1**；`query` / `plan rename|organize|dedupe` 新增 `--verdict-group true_side|fake_side` 聚合筛选（与 `--verdict` 互斥 → `E_BAD_ARGS`，details 固定 `param="--verdict-group"`、`conflict_with="--verdict"`）；`report` 文档（及 `export --format json` 复用）新增 `verdict_group_counts`；`capabilities.conventions` 新增 `verdict_groups`；`export --format csv` 新增 `--verdict-csv legacy|six`（默认 legacy；six 追加 `verdict_key` / `verdict_label` / `verdict_group` 3 列；非 CSV 显式传值报 `E_BAD_ARGS`）；`export --format html` / GUI HTML 保留旧 6 卡 / `fake-row` / 证据卡标题，新增六态汇总区与每行 `data-verdict`；GUI 筛选 / 导出范围 / 双卡消歧 / NL `verdict_keys` 同步。详见下文「BL-008 六态契约迁移（v3.3.0）as-built」。
> **v3.4.0 BL-006 部分（2027-01-01 已随 v3.4.0 发布；`APP_VERSION` 3.4.0，`CLI_SCHEMA_VERSION` 1.2）**：Step 1 core 已通过顾问席独立复核；Step 2 CLI 接线、契约先行、mock HTTP 测试已通过顾问席独立复核；Step 3 冻结包重打、冻结验收 `tests/test_bl006_step3.py` 26/26、`tests/test_ai_cli_frozen.py` 51/51、全量 `tests/run_all.py` 67 个测试套件全绿、`dev/audit_slots_dynamic.py` 60 入口无异常均完成；发版重打 `dist/SonicCheckCLI` 113 文件 / 53,799,326 bytes、`version` 报 `app_version=3.4.0`。`CLI_SCHEMA_VERSION` **1.1→1.2**；`advise` 新增 `--llm` 与 `--allow-network` 双 flag（默认关闭，不读配置 / 凭据、不联网；单给任一 → `E_BAD_ARGS` 2；仅两者同给启用可选 LLM 建议层）；`llm_advisory` 成功 / fallback / skipped 隔离结构；新增 3 个错误码 `E_LLM_BUDGET_EXCEEDED` / `E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID`，`E_LLM_UNAVAILABLE` 改为 `retryable=false`（共 29 码，全部退出码 21）；预检 / 预算超限 exit 21，运行期失败规则回退 exit 0；例行日志移除 root 绝对路径；`capabilities.conventions.llm_advise` 与 `safety.llm_*` 声明。发布记录：GitHub Release `506624224`（asset `984506167`，204,904,453 bytes / SHA256 `A021CEDB…B0A6`）、AtomGit Release attach `525323`（`release_status=latest`），发版提交 `fa0e806` + 附注 tag `v3.4.0`。详见下文「BL-006 可选 LLM 建议层（v3.4.0）契约（Step 2 as-built）」及 §6 Step 3 总验收与发布记录。

状态（2026-12-30）：Phase 0 + Phase 1 + Phase 2 + Phase 2B + Phase 3（Step 0 ~ Step 6）**已随 v3.2.0 发布**（2026-12-27 推送 origin / GitHub 并发布；GitHub Release id `499497430`、AtomGit attach id `499677`）；**v3.2.1 补丁批次（Step 0 ~ Step 6）与 v3.2.2 收尾小批（Step 0 ~ Step 3）合并为 v3.2.2 正式补丁版发布**（`APP_VERSION` 升 `3.2.2` 并重打包；见 `docs/release/release_notes_v3.2.2.md` 与 `docs/tasks/TASK_v3.2.2_合并发版.md`）。
验收（v3.2.2 Step 3 实测）：`tests/test_ai_cli_protocol.py` 157 项、`tests/test_ai_cli_phase1.py` 174 项、
`tests/test_ai_cli_phase2.py` 87 项、`tests/test_ai_cli_phase2b.py` 87 项、`tests/test_ai_cli_phase3.py` 374 项、
`tests/test_ai_cli_frozen.py` 49 项全过；服务层单测 `tests/test_write_ops_core.py` 136 项、
`tests/test_settings_reader.py` 46 项、`tests/test_wlock.py` 32 项、`tests/test_plan_store.py` 82 项、
`tests/test_gui_write_ops.py` 90 项；全量门禁 **61 套件全绿**、`dev/audit_slots_dynamic.py` 60 入口无异常。
`APP_VERSION` = `3.2.2`（v3.2.2 合并补丁版），`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变，`core/analyzer.py` 零改动。
**BL-008 v3.3.0 已发布（2027-01-01）**：`tests/test_bl008_step1.py` 61/61、`tests/test_bl008_step2.py` 55/55、`tests/test_bl008_step3.py` 35/35、`tests/test_ai_cli_frozen.py` **51/51**、`tests/test_ai_cli_protocol.py` 157/157、`phase1` 174/174、`phase2` 87/87、`phase2b` 86/86、`phase3` 374/374；全量门禁 **64 套件全绿**、`dev/audit_slots_dynamic.py` 60 入口无异常；`APP_VERSION` 3.3.0（GitHub Release `506494810` / AtomGit attach `524975`）。**BL-006 v3.4.0 已发布（2027-01-01）**：`tests/test_bl006_step1.py` 109/109、`tests/test_bl006_step2.py` 118/118、`tests/test_bl006_step3.py` 26/26（冻结 exe 实测）、`tests/test_ai_cli_frozen.py` 51/51（协议期望 1.2）、`tests/test_ai_cli_protocol.py` 158/158；全量门禁 **67 套件全绿**、`dev/audit_slots_dynamic.py` 60 入口无异常；发版重打 `dist/SonicCheckCLI` **113 文件 / 53,799,326 bytes（51.31 MB）**、`SonicCheckCLI.exe` **5,736,785 bytes**（SHA256 `27342E4D0287A3D9D5A4230B9BA770E2C3D99424EECC015A8F67F1D3972DBF3F`）、不带 ffmpeg / ffprobe，`version` 报 `app_version=3.4.0` / `cli_schema_version=1.2` / `engine_version=1` / `schema_version=6`；`APP_VERSION = "3.4.0"`、`CLI_SCHEMA_VERSION = "1.2"`；发版提交 `fa0e806` + 附注 tag `v3.4.0`，GitHub Release `506624224`（asset `984506167`）、AtomGit Release attach `525323`（release_status=latest）。

配套设计书：[WRITE_SERVICE.md](WRITE_SERVICE.md)（写操作服务层 DEP-02 / DEP-03 / DEP-04，v1.7，v3.2.1 实施记录见 §14、v3.2.2 见 §15）；
实施任务书：[TASK_AI_CLI_Phase3.md](../tasks/TASK_AI_CLI_Phase3.md)（Step 0~6）、[TASK_v3.2.1_BL-027与BL-005.md](../tasks/TASK_v3.2.1_BL-027与BL-005.md)（v3.2.1，Step 0~6）、[TASK_v3.2.2_收尾小批.md](../tasks/TASK_v3.2.2_收尾小批.md)（v3.2.2，Step 0~3）。

## 目标与非目标

**目标（已完成）**

- 让 AI 不依赖 GUI 自动化即可：发现能力（`capabilities`）→ 拿版本（`version`）→ 体检环境（`doctor`）
  → 只读扫描曲库（`scan`，写状态库分析缓存）→ 过滤 / 排序 / 分页查结果（`query`）→ 出报告（`report`，json / md / html）
  → 查重（`duplicates`）→ 查回执（`receipts`）→ 拿带证据的规则建议（`advise`）
  → 传输校验（`verify`）→ 哨兵检查新歌（`sentinel`）→ 导出结果文件（`export`）；需要把输出交给外部模型时加 `--redact-paths`。
- **受控写操作（Phase 3 + v3.2.1 BL-005）**：`plan rename|organize|dedupe|tag-write`（只写计划文件）→ `plans` / `show-plan` 复核 →
  `apply --confirm`（校验计划状态 / 确认 / 写锁 / 指纹后执行 + journal 批次）→ `undo`（`--dry-run` 预览、执行需 `--confirm`；
  `--entry` 条目级）→ `cancel-plan`（标 `cancelled` 并保留文件）。写操作与 GUI 共用同一服务层
  `core/write_ops.py` 与同一把曲库写锁 `core/wlock.py`。
- 输出通道、envelope、错误码、退出码一次定死；后续阶段只增命令、不改协议。
- 契约可回归：协议套件 + Phase 1 / Phase 2 / Phase 2B / Phase 3 验收套件 + 冻结包冒烟套件 + 服务层单测。

**非目标（本期不做）**

- ~~`plan dedupe` / `plan tag-write` 两个子命令不实现（`E_NOT_IMPLEMENTED`，`PLANNED_SUBCOMMANDS`，BL-005 后置）~~ → **v3.2.1 BL-005 已实现**（`E_NOT_IMPLEMENTED` 仅保留注册，当前无命令到达）；
  不提供删除命令（`delete` / `rm`），清理只走既有隔离区路径（dedupe 只把非保留项移入 `_待清除/`，不删除）；`export` 只导扫描结果，不接回执 / 变更报告导出（仍只由 GUI 用）。
- ~~不接 LLM（`llm_advisory` 恒为 `null`，不读凭据、不联网）~~ → **v3.4.0 BL-006**：可选 LLM 建议层默认关闭（默认仍不读配置 / 凭据、不联网，`llm_advisory=null`）；仅在同时给 `--llm` 与 `--allow-network` 时启用，只发聚合白名单载荷、结果隔离在 `llm_advisory`、失败回退规则建议（仅 CLI `advise`；不改 GUI AI 层）。不做 MCP；不做遥测。
- 不改旧 CLI（`main.py --scan / --export-manifest / --verify / --sentinel` 原样保留）；不改判定口径。
- GUI 写入口：Phase 3 Step 5 已切 **五处**（改名 / 归整 / 写标签（当时仅加锁）/ 撤销上一批 / 回执撤销）；**v3.2.1 Step 5（Q7）再收编三处**——写回标签（改调服务层 `plan_tag_write → apply_plan`）、去重清除（`plan_dedupe → apply_plan`）、隔离区处置（`move_ops_to_items → apply_plan`）；**v3.2.2 Step 1 补齐剩余三处**——`on_restore`（还原清除）/ `on_playlist`（歌单复制）/ 格式解锁产出（`UnlockDialog` 后台 worker）接入同一把写锁，共 **十一处且全部持锁**，无未加锁 GUI 写入口；
  GUI 不加指纹校验门（CLI 的 `verify_plan` 是因为由 AI 驱动）。
- 不动 `core/analyzer.py`（判定与评分口径冻结）。

## 数据结构 / 接口

### 目录与职责

| 文件 | 职责 |
|---|---|
| `cli/__init__.py` | 包说明与约束（禁止 import Qt 的清单写在 docstring） |
| `cli/__main__.py` | `python -m cli` 入口（等价 `cli_main.py`） |
| `cli/app.py` | 命令注册表 `COMMANDS`（18 个）、`Context`（含 `event_sink` / `handled_out` / `out_info` / `redact_roots` / `add_redact_root()` / `redact_enabled` / `redact()`）、`main()`、`_run()`、`_emit()`、`_fail()`；help envelope 增 `planned_subcommands` |
| `cli/args.py` | `PROG="soniccheck-cli"`、全局参数（含 `--redact-paths`）、`COMMAND_BRIEFS` / `COMMAND_PARAMS` / `IMPLEMENTED`（18 个）/ `COMMAND_PHASES` / `COMMAND_OUTPUT_SCHEMAS` / `PLANNED={}` / `COMMAND_SUBCOMMANDS={"plan":("rename","organize","dedupe","tag-write")}` / `PLANNED_SUBCOMMANDS={}` / `SUBCOMMAND_BRIEFS` / `subcommand_specs()` / `FORMAT_CHOICES`（含六写命令 `json\|text`）/ `MARK_KINDS`、`split_argv()`（只扫子命令之前的 token）、`parse_command()`（命令解析器同时接受共享全局选项，后写覆盖先写）、`help_text()`；位置参数支持 `type=int` 与 `metavar`；参数类型新增 `string_list`（`action="append"`，用于 `--rel-path` / `--entry`） |
| `cli/protocol.py` | `CLI_SCHEMA_VERSION="1.2"`（v3.4.0 BL-006 Step 2 由 1.1 升版；历史：1.0→1.1 为 BL-008）、`build_envelope()`、`dumps()`、`jsonl_line()`、`write_stdout()`、`write_text_atomic()`（同目录临时文件 + `os.replace` + fsync，失败转 `E_PATH_NOT_WRITABLE`）、`write_out_file()`、`render_text()`（dict 列表显示「N 条」）、**`redact_paths(obj, roots)`（Phase 2：根路径替换为 `<ROOT>`，大小写不敏感 + 正/反斜杠变体 + 最长优先）** |
| `cli/errors.py` | `ERROR_SPECS`（**29 个**错误码 → 退出码 / retryable / 说明；含 `E_PARTIAL_FAILED`=6、`E_BATCH_NOT_FOUND`=10、`E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13，Phase 3 新增 `E_PLAN_NOT_FOUND` / `E_PLAN_EXPIRED` / `E_PLAN_CANCELLED`（10）、`E_CONFIRM_REQUIRED` / `E_CONFIRM_MISMATCH`（11）、`E_STATE_CONFLICT`（12）、`E_PLAN_INVALID`（13）、`E_LIB_LOCKED`（14，retryable）；**v3.4.0 BL-006 新增/改** 4 个 LLM 码：`E_LLM_UNAVAILABLE`(21, false)、`E_LLM_BUDGET_EXCEEDED`(21, false)、`E_LLM_TRANSIENT`(21, true)、`E_LLM_RESPONSE_INVALID`(21, true)）、`EXIT_CODE_MEANINGS`、`CliError`、`error_catalog()`、`exit_code_table()` |
| `cli/runtime.py` | `Runtime`（`meta()` 六项）、`resolve_app_version()`、`configure_logging()` |
| `cli/library.py` | `validate_root()`（与 doctor 同口径的 13 类路径错误）、`connect_readonly()`（只读打开状态库：无库 → warn；`-wal` 有字节 → `mode=ro`；否则 `immutable=1`；坏库 → 调 `LibraryDB.open()` 自愈隔离重建并 warn）、`fetch_track_rows()`、`fetch_marks()`、`db_last_checked()`、`drm_rows_on_disk()`（从磁盘补齐 DRM 行并挂状态库标记）；**Phase 2 追加**：`fetch_dup_rows()`（tracks 全列含声纹 / 哈希缓存，不取 spectrum）、`fetch_duplicate_decisions()` / `is_decided_state()`（duplicate 标记决定状态）、`count_batches()`、`receipt_db()`（只读连接挂接到 `LibraryDB`，不 open / close / checkpoint）；**Phase 2B 追加**：`fetch_export_rows()`（tracks 全列含 `spectrum`，`bytes` 化，供 `export` 的 CSV / HTML 重建用，仍只读） |
| `cli/rows.py` | 行口径转换 `item_from_analysis()` / `item_from_drm()` / `row_from_item()` / `row_from_db_row()`、`count_rows_by_verdict()` |
| `cli/dupdetect.py` | **Phase 2 新增**：库内重复组只读发现 `discover_duplicates(root, conn)`——复用 `core.deduper.find_duplicate_groups`；声纹 / 全文件哈希只读状态库已缓存且当前文件 stat 仍匹配的值（不现场采集、不写库）；每组证据 `evidence[]`（`tag` / `filename_signature` / `content_signature` / `fingerprint` / `content_hash`），无证据的组不输出；`decision_state` / `decided` 来自 duplicate 标记；成员行为标准 23 字段 + `role`（keep / candidate）。**v3.2.1 追加**：Qt-free 入口 `discover_dup_groups(root, conn, *, marks_map=None)` 返回 `{groups:[DupGroup], evidence, rows_by_abs, total_tracks, stats}`（`discover_duplicates` 改消费它、输出逐字节不变），`plan dedupe` 与 `duplicates` 同源分组 |
| `cli/commands/capabilities.py` | `run_capabilities()`（含 `writes` / `writes_files` / `writes_state_db` / `writes_plan_file`、`subcommands`、`phase`、`output_schema`、`exit_codes`、`conventions.write_ops / lock / safe_mode / redact_paths / verdict_groups`、**v3.4.0 BL-006：`conventions.llm_advise` 失败分层声明 + `safety.llm_opt_in_network / llm_never_writes / llm_no_verdict_effect`（并带 `llm_never_writes_note`）**、`safety.write_requires_confirm / lock_before_write`、`write_operations.available=["rename","organize","dedupe","tag-write"]` / `not_implemented=[]` / `planned_subcommands={}`）、`run_version()`、`COMMAND_EXIT_CODES`（18 命令；`advise` `[0,2,13,20,21]`）、`writes_state_db` = `scan` / `sentinel`（只 `--write`）/ `apply` / `undo` |
| `cli/commands/doctor.py` | `run_doctor()` 与九类检查项（路径校验委托 `cli.library.validate_root`）；**Phase 3 起 `lock` 检查改用非破坏性 `core.wlock.probe_write_lock`**（`absent` / `free` / `held` / `unavailable`） |
| `cli/commands/scan.py` | `run_scan()`：前置 ffmpeg 检查、并发分析、缓存复用、批次记录、进度事件、失败分级、Ctrl+C 收尾 |
| `cli/commands/query.py` | `run_query()`：读状态库 + 磁盘 DRM 补齐 → 过滤 / 排序 / 分页 |
| `cli/commands/report.py` | `run_report()`：`collect_report_rows(root, ctx)`（只读读库 + 磁盘 DRM 补齐，与 `export` 同口径）+ `build_report_doc()` 纯函数 + `render_markdown()` / `render_html()` + 原子写 `--out`；`--redact-paths` 时写文件前先脱敏 `doc` |
| `cli/commands/duplicates.py` | **Phase 2 新增**：`run_duplicates()`——只读列重复组，`--min-score` / `--limit` / `--include-ignored`，默认隐藏已决组 |
| `cli/commands/receipts.py` | **Phase 2 新增**：`run_receipts()`——复用 `core.receipts.receipt_detail / list_receipt_batches`，列表 / `--batch-id` 明细，批次不存在 `E_BATCH_NOT_FOUND`（10） |
| `cli/commands/advise.py` | **Phase 2 新增 / v3.4.0 BL-006 扩**：`run_advise()`——纯规则建议（`RULES` 7 条，`--min-severity` / `--limit`，`unverified[]`）默认完全保持旧输出（`llm_advisory` 恒 `null`、不读配置 / 凭据）；新增 `--llm` + `--allow-network` 双 flag（组合校验先于 `connect_readonly` / 配置读取；单给任一 `E_BAD_ARGS`，非法目录 `E_PATH_*` 优先）；启用后 `NO_DATA` / `NO_RULE_FINDINGS` 跳过（不读配置 / 凭据）、预检 / 预算 exit 21、运行期失败规则回退 exit 0；`ctx.add_redact_root(root)` 提前登记；例行日志移除 root 绝对路径 |
| `core/ai_advise.py` | **v3.4.0 BL-006 Step 1 新增**（Qt-free、纯函数、不读文件 / 不写文件 / 不联网）：常量（`LLM_SCHEMA="cli.advise.llm/1.0"`、`PAYLOAD_KIND`、`EVIDENCE_SCOPE="aggregate_only"`、`LLM_REPLY_TOKEN_RESERVE=1200`）、`build_messages(rule_summary, rules, unverified_count, filters)`（聚合白名单载荷）、`parse_reply(content, allowed_rule_ids)`（严格 schema / 类型 / 上限 / `usage` 白名单 / `related_rule_ids` 白名单）、`classify_ai_error`、`preflight_check`、`plan_budget` / `budget_dict`、`run_llm_advisory(cfg, context, chat_fn=None)`（单次调用、skip / preflight_error / fallback / ok） |
| `core/ai_client.py` | **v3.4.0 BL-006 Step 1 扩（向后兼容）**：`AIError(message, *, status_code=None, kind=None, reason_code=None)`；`chat(..., allow_redirects=True)` 默认仍走 GUI 现状；`allow_redirects=False` 通过 `_NoRedirectHandler` 拒绝 3xx 跟随；按类型 / cause 填 `kind=config|timeout|network|http|response` 与 `reason_code`（`TIMEOUT` 等） |
| `cli/commands/verify.py` | **Phase 2B 新增**：`run_verify()`——`read_manifest` + `verifier.verify` 只读比对目标介质；不一致抛 `E_VERIFY_MISMATCH`（5），详情（与成功同结构）放 `error.details`；`--limit` 按类截断 |
| `cli/commands/sentinel.py` | **Phase 2B 新增**：`run_sentinel_cli()`——默认 dry-run（`connect_readonly` + `receipt_db` 只读挂接传给 `core.sentinel.run_sentinel(db=…, dry_run=True)`）；`--write` 才写「新歌」marks 与哨兵快照 |
| `cli/commands/export.py` | **Phase 2B 新增 / v3.3.0 BL-008 扩**：`run_export()`——csv（`build_csv_rows(items, verdict_csv)` → `CSV_COLUMNS` 或 `CSV_SIX_COLUMNS`）/ html（`core.html_report.export_html_report`，含 BL-008 六态汇总区与 `data-verdict` + 同目录临时文件 + `write_text_atomic`）/ md / json（`build_report_doc(..., include_rows=True)`）；`--out` 必填、原子写、`meta.out` 三元组；`--verdict-csv legacy|six` 仅 CSV 可用（默认 legacy，非 CSV 显式传值 → `E_BAD_ARGS`） |
| `cli/commands/_write.py` | **Phase 3 新增**：CLI 侧共用适配——`to_cli_error()`（`WriteOpError` / `PlanError` → `CliError`）、`rel_or_abs()`、`item_dict()`（`src_rel` / `dst_rel`）、`skip_dict()`、`conflict_dict()`（`path_rel` / `dst_rel`）、`load_items()`（读状态库 + 范围过滤 + 剔除磁盘上已不存在的行）；**v3.2.1 追加** `item_matches_filters()`（范围三件套统一谓词，`load_items` 改消费它） |
| `cli/commands/plan.py` | **Phase 3 新增 / v3.2.1 扩**：`run_plan()`——`plan rename` / `plan organize`：范围过滤 → `write_ops.plan_rename` / `plan_organize` → `write_ops.create_plan`（只写 `.soniccheck/ai/plans/`）；空计划不落盘；未扫描库额外 warning「先运行 scan」。**v3.2.1 追加** `_dedupe_draft()` / `_tag_write_draft()` 与 `dedupe` / `tag-write` 分支（详见下文命令面） |
| `cli/tag_edits.py` | **v3.2.1 新增**：`--edits-json` 编辑清单解析校验（`load_tag_edits` / `resolve_in_root` / `ALLOWED_FIELDS`）——逐文件字段映射、省略字段保持原值、显式 `""` 清空、`cover` 省略/空不改；未知字段 / 非对象 / 空对象 / 值非字符串或布尔 / 同文件重复 → `E_BAD_ARGS`(2)，`..` 逃逸 / 库外 → `E_PATH_FORBIDDEN`(13)，清单不存在 → `E_PATH_NOT_FOUND`(13) |
| `cli/commands/plans.py` | **Phase 3 新增**：`run_plans()`——只读列出计划（默认只列未过期且 `created` 的；`--all` 含终态与 `invalid`） |
| `cli/commands/show_plan.py` | **Phase 3 新增**：`run_show_plan()`——只读展示单个计划全量 + `items[]`（`--items-limit` 可截断）+ `conflicts[]`；终态 / 过期计划照常 exit 0 + warning |
| `cli/commands/apply.py` | **Phase 3 新增**：`run_apply()`——`write_ops.run_apply`（设置 → 计划状态 → `--confirm` / `--expect-digest` → 写锁 → 指纹 → 执行 → journal）；`E_STATE_CONFLICT` 明细经 `_relativize_details()` 相对化；`failed>0` → `E_PARTIAL_FAILED`(6) |
| `cli/commands/undo.py` | **Phase 3 新增**：`run_undo()`——`--dry-run` 只读预览（不加锁）；执行需 `--confirm`，走 `write_ops.run_undo`；`--entry <source>:<id>` 条目级；`failed>0` → 6 |
| `cli/commands/cancel_plan.py` | **Phase 3 新增**：`run_cancel_plan()`——计划置 `state="cancelled"` 并保留文件（不删除） |
| `cli_main.py` | 独立 console 入口（冻结打包用） |
| `SonicCheckCLI.spec` | PyInstaller spec：`console=True`、onedir、`excludes=['tests']`、**不带 ffmpeg**（Q8）、`upx=False`；**v3.2.0 发布时已入库**（`a97a48e`，与 GUI spec 一同入库，CI 复验转绿） |
| `core/ffmpeg_locator.py` | 追加 `_sibling_gui_dirs()` 与 `candidate_paths()`（Q8：内置目录 → 同包 GUI 目录 `<包根>/_internal/resources/ffmpeg/` 与 `<包根>/SonicCheck/resources/ffmpeg/` → `_MEIPASS` → PATH） |
| `core/write_ops.py` | **Phase 3 Step 2 新增 / Step 5 扩展 / v3.2.1 扩 / v3.2.2 扩**：写操作服务层（Qt-free、不 import `cli/`、**只做编排**、异常统一 `WriteOpError`）。入口：`plan_rename` / `plan_organize` / **`plan_dedupe`**（v3.2.1，`params={"keep_strategy":"score"}`）/ **`plan_tag_write`**（v3.2.1，编辑字段落 `params.edits`、内容指纹落顶层 `fingerprints`）/ **`move_ops_to_items`**（v3.2.1 公开；MoveOp → 计划条目，`group_label` → `reason`）/ `create_plan`（空计划不落盘；注入 `fingerprints`）/ `fingerprint_ops` / `verify_plan`（`src_missing` / `src_changed` / `dst_exists` / `parent_conflict`，缺指纹 fail-closed；tag-write 按 `src_sha256` 校验且不判目标冲突）/ `apply_plan`（调用方保证已持锁；Step 5 追加 `journal_action` / `begin_note` / `end_summary` / `with_results`；**v3.2.1 追加 `batch_kind`**，批次 kind 与 journal 动作解耦；tag-write 走专用分支 `_apply_tag_write`，`with_results` 行增 `backup`）/ `run_apply`（零写入顺序全流程）/ `preview_undo` / `undo_batch`（**v3.2.2**：dedupe / 隔离区批次撤销成功后清 restore_map 对应死条目）/ `prune_dedupe_restore_map`（**v3.2.2 新增**，按成功 `undo` 行且 `src` 在 `_待清除/` 清理，支持条目级 `selected_journal_ids`）/ `run_undo`（`dry_run` 只读不加锁）/ `readonly_db` / `safe_output_root` / `safe_map` / `ops_to_items` |
| `core/plan_store.py` | **Phase 3 Step 1 新增**：计划存储 `<root>/.soniccheck/ai/plans/<plan_id>.json`；临时文件 + `os.replace` 原子写；`cli.plan/1.0`；`plan_digest` 不含指纹 / 时间；TTL `5..10080` 默认 1440 分钟懒过期；状态机 `created→applied/cancelled/conflict`（终态保留）；plan_id 正则 `pln_<14 位时间>_<8 位 hex>` 防穿越；损坏文件以 `state="invalid"` 列出；类型化异常 `PlanError` 带 `.code` / `.details` |
| `core/wlock.py` | **Phase 3 Step 1 新增**：曲库写锁 `<root>/.soniccheck/write.lock` + `msvcrt.locking(LK_NBLCK)` 非阻塞；被占用 → `LockBusy`（`code="E_LIB_LOCKED"`，带 `.holder` / `.lock_path`）；不可用 → `LockUnavailable`；**锁区 `LOCK_OFFSET=65536` 落在 EOF 之外**（Windows 字节范围锁是强制锁，锁第 0 字节会让别的句柄读文件直接 `PermissionError`）；holder 诊断 JSON 写文件前部、放锁后清空、锁文件保留；`probe_write_lock` 非破坏性（不取锁、不建文件）；**同进程第二个句柄也会 `EACCES` → 禁止嵌套取锁** |
| `core/settings_reader.py` | **Phase 3 Step 1 新增**：无 Qt 读用户设置（只读不写设置）；四来源 `portable-ini` / `registry` / `default` / `error`；`resolve_safe_mode` / `describe` / `apply_marks_config`；读不到 ≠ 未设置 → 写命令拒绝执行（`E_STATE_CONFLICT` + `reason="settings_unreadable"`） |
| `app_controllers.py` | **Phase 3 Step 5 改 / v3.2.1 Step 5 扩 / v3.2.2 Step 1 扩 / v3.3.0 BL-008 Step 2–3 扩**：新增模块级 `_GuiWriteLock` 与控制器 `_write_root()` / `_write_lock()` / `_write_settings()`（`source="gui"` 设置快照，不读注册表）；写入口共十一处切服务层 / 加锁：Phase 3 五处 + v3.2.1 三处（`_organize_tag_write` 由「仅加锁」改为调 `plan_tag_write → apply_plan`；`_run_dedupe` 调 `plan_dedupe → apply_plan(batch_kind="dedupe")`；`_run_quarantine` 调 `move_ops_to_items → apply_plan(batch_kind="quarantine")`）+ v3.2.2 三处（`on_restore`（`build_restore_plan(prune=False)` 只读预览 → 确认后持锁重建 + `prune_restore_map`）/ `on_playlist`（持锁 `copy_matched` + 记账）/ `on_unlock` 向 `widgets/unlock_dialog.py::UnlockDialog` 注入 `lock_factory`），见下文「GUI 十一处写入口」；**v3.3.0 BL-008**：`_pick_scope` 改按 `verdict_matches_filter`（M-1 严格真无损 / 假无损侧 / 4 精确项，旧 `not is_fake` 废弃），`on_export_csv` 在 `QFileDialog` 前用 `QInputDialog.getItem` 选 CSV 导出模式（默认「旧版兼容（旧列＋旧行集合）」），NL 明细展示与 `verdict_keys` 过滤同步 |

### envelope（`schema_version = "1.2"`）

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | CLI 协议版本，与 `APP_VERSION` 解耦；同大版本只增可选字段 |
| `ok` | bool | 失败恒为 `false` 且 `error` 非空 |
| `command` | string | 本次命令名；解析阶段就失败时为 `"cli"` |
| `data` | object / null | 成功时的结果；失败恒为 `null` |
| `warnings` | string[] | 成功也可能非空（如「状态库不存在」「配置目录尚不存在」「已隔离重建为空库」「空计划」） |
| `error` | object / null | `{code, message, details, retryable}`；AI **只依据 `code` 与 `details`** 判断，不解析 `message` |
| `meta` | object | `app_version` / `engine_version` / `schema_version` / `cli_schema_version` / `started_at`（ISO 8601 带时区）/ `duration_ms`；写文件成功时追加 `out = {path, size, sha256}`；**失败时不写 `--out`、无 `out`** |

**`scan --format jsonl` 事件流**（仅 scan 支持）：每条事件一行紧凑 JSON、UTF-8 无 BOM：

| 事件 | 字段 |
|---|---|
| `started` | `event` `command` `root` `total` `files`（待分析数） `drm` |
| `progress` | `event` `command` `done` `total`（待分析数） `current`（当前文件名）；只在实际分析文件时发，缓存命中不占进度 |
| `result`（末行，成功） | `event:"result"` `ok:true` `command` `data`（与 json 模式同构） `warnings` `meta` |
| `error`（末行，失败） | `event:"error"` `ok:false` `command` `error` `warnings` `meta`；进程退出码仍按错误码表（6 / 4 / 3 / 13 / 130 …） |

`--format jsonl` 与 `--out` 互斥（`E_BAD_ARGS`）；jsonl 下不输出 envelope。

### 全局参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--format` | `json` | 按命令白名单（`FORMAT_CHOICES`）：默认命令 / `capabilities` / `query` / `duplicates` / `receipts` / `advise` 为 `json|text`；`scan` 为 `json|text|jsonl`；`report` 为 `json|md|html`（`md`/`html` 必须配 `--out`，否则 `E_BAD_ARGS`）；`export` 为 `csv|html|md|json`（`--out` 必填，否则 `E_BAD_ARGS`；`csv`/`html`/`md`/`json` 都写文件，stdout 仍是 envelope JSON）；**六个写命令（`plan` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`）为 `json|text`**（写结果只落 envelope，计划与回执走文件） |
| `--pretty` | 关 | 只影响缩进（json / jsonl 的 result 行之外） |
| `--out <path>` | 空 | **成功时**写文件：普通命令写完整 envelope JSON（含六个写命令）；`report --format md/html` 写报告正文、`report --format json --out` 写报告文档 JSON（此时 `envelope.data` 仍内联同一份文档）；`export` 的四种格式都由命令自己原子写 `--out` 并回填 `meta.out`（`data` 里不含路径）；均回填 `meta.out`。**失败时一律不写 `--out`**（避免把 error envelope 覆盖进 `report.md`，也避免 `--out` 不可写时二次抛错） |
| `--log-file <path>` | 空 | 诊断日志额外落文件（DEBUG 级） |
| `--quiet` | 关 | 抑制 stderr 的 INFO / 进度，**不抑制 ERROR**；envelope 的 `warnings` 不受影响 |
| `--redact-paths` | 关 | **Phase 2**：输出中的曲库根路径替换为 `<ROOT>`——覆盖 `envelope.data`、`warnings`、`error.details`、`report` 正文（json / md / html 落盘文件同样脱敏）、`export` 落盘正文（csv / html / md / json）、`scan --format jsonl` 事件；`data.root` 变 `<ROOT>`，成员 / 保留项 / 状态库路径前缀一并替换；`meta.out.path` 保留实际路径以便定位文件；默认不脱敏。**Phase 3**：六个写命令自己调 `ctx.add_redact_root(str(root))`，**失败路径同样脱敏**（`cli/app.py` 只在成功路径自动登记脱敏根） |
| `--version` | 关 | 等同 `version` 命令 |
| `-h/--help` | 关 | 输出 `help` envelope（JSON），usage 文本在 `data.usage` |

全局参数可出现在子命令前后；命令之后显式给出的全局选项覆盖命令之前的值（如 `--format text scan X --format json` 最终 json）。
未知选项一律 `E_BAD_ARGS`（不猜、不忽略）。

### 命令面

| 命令 | 阶段 | 只读 | 写业务文件 | 写状态库 | 输出 schema |
|---|---|---|---|---|---|
| `capabilities` | 0 | ✅ | ❌ | ❌ | `cli.capabilities/1.0` |
| `version` | 0 | ✅ | ❌ | ❌ | `cli.version/1.0` |
| `doctor` | 0 | ✅ | ❌ | ❌ | `cli.doctor/1.0` |
| `scan <dir>` | 1 | ✅（不改音频文件） | ❌ | ✅ 分析缓存 + 批次记录 | `cli.scan/1.0` |
| `query <dir>` | 1 | ✅ | ❌ | ❌ | `cli.query/1.0` |
| `report <dir>` | 1 | ✅ | ❌（`--out` 只写用户指定报告文件） | ❌ | `cli.report/1.0`（报告文档另有 `report:"soniccheck.report/1.0"`） |
| `duplicates <dir>` | 2 | ✅ | ❌ | ❌ | `cli.duplicates/1.0` |
| `receipts <dir>` | 2 | ✅ | ❌ | ❌ | `cli.receipts/1.0` |
| `advise <dir>` | 2 | ✅ | ❌ | ❌ | `cli.advise/1.0` |
| `verify <dir> --manifest <p>` | 2 | ✅（目标目录零修改） | ❌ | ❌ | `cli.verify/1.0` |
| `sentinel <dir>` | 2 | ✅（默认 dry-run；`--write` 写状态库） | ❌（音频零改动） | 仅 `--write`：新歌 marks + 哨兵快照 | `cli.sentinel/1.0` |
| `export <dir> --out <p>` | 2 | ✅ | ❌（`--out` 只写用户指定导出文件） | ❌ | `cli.export/1.0` |
| `plan rename <dir>` / `plan organize <dir>` / `plan dedupe <dir>` / `plan tag-write <dir> --edits-json <文件>` | 3 | ❌（只读状态库；tag-write 不读状态库，**只写计划文件**） | ❌ | ❌ | `cli.plan/1.0` |
| `plans <dir>` | 3 | ✅ | ❌ | ❌ | `cli.plans/1.0` |
| `show-plan <dir> <plan_id>` | 3 | ✅ | ❌ | ❌ | `cli.show-plan/1.0` |
| `apply <dir> <plan_id> --confirm` | 3 | ❌ | ✅（rename 移动 / 安全模式复制；organize 移动；dedupe 移入 `_待清除/`；tag-write 原地改写） | ✅ journal 批次 + 整库 `.bak` + 计划状态 | `cli.apply/1.0` |
| `undo <dir> <batch_id>` | 3 | ❌（`--dry-run` 只读） | ✅（还原 / 写回） | ✅ journal + 整库 `.bak` | `cli.undo/1.0` |
| `cancel-plan <dir> <plan_id>` | 3 | ❌（只改计划文件状态） | ❌ | ❌ | `cli.cancel-plan/1.0` |

`plan` 的四个二级子命令 `rename` / `organize` / `dedupe` / `tag-write` **全部已接线**（`implemented=true`）；`PLANNED_SUBCOMMANDS = {}`（v3.2.1 BL-005 起 `E_NOT_IMPLEMENTED` 无命令到达，仅保留注册）。

`capabilities.data` 关键键：`commands`（**18 项**；每项含 `name` / `phase` / `params`（含 `min`/`max`/`choices`/`default`/`positional`）/ `output_schema` / `read_only` / `writes` / `writes_files` / `writes_state_db` / `writes_plan_file` / `subcommands` / `exit_codes`）、`planned`（**空**）、`planned_subcommands`（**`{}`**，v3.2.1 起清空）、`global_params`、`exit_codes`、`error_codes`、`write_operations`（`available:["rename","organize","dedupe","tag-write"]`、`not_implemented:[]`、`policy:"plan → show-plan → apply --confirm；全程可撤销（安全模式副本除外）；不提供删除命令（dedupe 只把非保留项移入 <曲库根>/_待清除/，不删除）"`、每命令调用形态）、`safety`（`write_requires_confirm` / `lock_before_write` / `undoable`；**v3.4.0 BL-006 新增 `llm_opt_in_network` / `llm_never_writes` / `llm_no_verdict_effect` 及 `llm_never_writes_note`**）、`conventions`（含 `state_db` / `exit_codes` / `redact_paths` / `write_ops` / `lock` / `safe_mode` / **`verdict_groups`（v3.3.0 BL-008）** / **`llm_advise`（v3.4.0 BL-006：默认关闭 / 双闸 / 出站白名单 / 失败分层 / 运行期错误码只在 `llm_advisory.error` / 禁重定向 / 凭据边界 / 只读基线）** 说明；`safe_mode`：rename 复制到安全输出，organize / dedupe / tag-write 与 undo 执行直接拒绝（12））、`platform`。
各命令 `exit_codes`：`duplicates` `[0,2,13,20]`；`receipts` `[0,2,10,13,20]`；`advise` `[0,2,13,20,21]`；`verify` `[0,2,5,13,20]`；`sentinel` `[0,2,13,20]`；`export` `[0,2,3,13,20]`；`plan` `[0,2,12,13,20]`；`plans` `[0,2,13,20]`；`show-plan` `[0,2,10,13,20]`；`apply` `[0,2,6,10,11,12,13,14,20,130]`；`undo` `[0,2,6,10,11,12,13,14,20,130]`（含 12：安全模式拒绝执行撤销，Q-07）；`cancel-plan` `[0,2,10,12,13,20]`（含 12：计划已执行 / 已作废时拒绝取消）。
写面字段：`writes_state_db` = `scan` / `sentinel`（只 `--write`）/ `apply` / `undo`；`writes_files` = `apply` / `undo`；`writes_plan_file` = `plan` / `apply` / `cancel-plan`（`apply` 写计划状态为 `applied` / `conflict`）。

### 各命令返回的 `data`

**`scan <dir>`**（只读扫描；参数：位置 `dir`；`--threads 1..16` 默认 8；`--seconds 5..120` 默认 30；`--fresh` 忽略缓存重算）

- 成功 / 部分失败前已落库：`data = {root, params:{threads, seconds, fresh}, total, summary:{total, ok, failed, drm, cached, analyzed}, verdict_counts（六键齐全，只统计已入库结果 + DRM，失败不计入，sum == summary.ok）, rows:[...]}`；
- 部分失败：退出码 6、`ok:false`、`data:null`，`error.code="E_PARTIAL_FAILED"`，`details = {root, summary:{total, ok, failed}, verdict_counts, failed_items（最多 20 条：{name, path, error}）, failed_truncated, hint}`；
- 全部失败：退出码 4、`E_ALL_FAILED`，`details = {root, total, failed, failed_items, failed_truncated, hint}`；
- 目录无音频：退出码 3、`E_NO_AUDIO`；缺 ffmpeg/ffprobe：退出码 13、`E_FFMPEG_MISSING`（`details = {missing, expected_paths, hint}`，`retryable=false`）；
- Ctrl+C：退出码 130、`E_INTERRUPTED`（`details = {command:"scan", completed, total, failed, persisted, hint}`，`retryable=true`），已完成条目已落库，`query` 立即可见；重新 `scan`（非 `--fresh`）复用缓存；
- 缓存键：`(rel_path, size, mtime, quick_hash, engine_version, analyze_seconds)` 走 `core.incremental.decide`，与 GUI 同一套；状态库读不了 / 不存在时仅内存出结果并给 warning。

**行口径（`scan.rows` / `query.rows` / `report.rows` / `highlights` 共用）**

`name` `rel_path` `path` `format` `sample_rate` `bit_depth` `duration_sec` `size` `mtime` `score` `verdict`（六态机器键）`verdict_label` `tone` `is_fake` `insufficient` `fake_reasons` `cutoff_60db` `dr` `upscale_hint` `summary` `error` `marks`（`[{kind, severity, status}]`，按 id 排序）`cached`。

**`query <dir>`**（参数：位置 `dir`；`--verdict` 可重复 / 逗号分隔（六态机器键）；**`--verdict-group true_side|fake_side`（聚合组；与 `--verdict` 互斥，同给 → `E_BAD_ARGS` 退出码 2，details 固定 `param="--verdict-group"`、`conflict_with="--verdict"`）**；`--min-score` / `--max-score`（0..100，无评分行被排除，min>max → `E_BAD_ARGS`）；`--mark <kind>`（`fake_lossless/upscale/low_score/duplicate/new_song/drm_protected`）；`--search <子串>`（rel_path + name，大小写不敏感）；`--sort path|name|score_desc|score_asc`（无评分排最后）；`--limit 1..10000` 默认 100；`--offset 0..1e9`）

- `data = {root, filters:{verdict, verdict_group, min_score, max_score, mark, search}, sort, limit, offset, has_db, total_tracks, matched, returned, next_offset, verdict_counts（过滤后、翻页前的六态计数）, rows}`；
- `--verdict-group`（v3.3.0 BL-008 Step 1）：`true_side` 命中 done 四态中的 `true_lossless` + `suspected_upscale`，`fake_side` 命中 `fake_lossless` + `lossy_transcode`；与 `--verdict` 同给报 `E_BAD_ARGS`；`verdict_counts` 仍按旧键形输出；
- 未扫描目录（无状态库）→ 退出码 0、`has_db:false`、计数全 0、`rows:[]` + warning（提示先 `scan`）；不创建任何文件；
- 状态库存在但 0 条 tracks → warning；损坏库 → 只读自愈（隔离为 `library.db.corrupt-<ts>` + 重建空库 + warning）、退出码 0；
- DRM 文件不入状态库，`query` / `report` 每次从磁盘只读补齐（只查扩展名 / 容器盒子，不解码），并挂上状态库中的标记，保证 `verdict_counts.drm` / `--mark drm_protected` 与 GUI 同口径。

**`report <dir>`**（参数：位置 `dir`；`--format json|md|html` 默认 json；`--out <path>`（md/html 必填）；`--include-rows`；`--top 0..1000` 默认 10）

报告文档 `doc` 字段：`report:"soniccheck.report/1.0"`、`generated_at`（带时区）、`scope:{root, total, include_rows, top}`、`params:{format, include_rows, top, highlight_order}`、`versions:{app_version, engine_version, schema_version, cli_schema_version}`、`evidence:{source, db_path, has_db, db_schema_version, engine_version, verdict_source, coverage, last_checked}`、`verdict_counts`、**`verdict_group_counts`（v3.3.0 BL-008 Step 1 新增）**、`summary:{total, by_verdict, bad_like, tracks_with_marks, marks_pending}`、`highlights`（优先级 `fake_lossless > lossy_transcode > suspected_upscale > error > drm`，同级评分升序、路径升序，前 `top` 条；`top=0` 为空）、`failed`、`drm`、`marks:{by_kind, by_status}`、`rows`（仅 `--include-rows`）、`warnings`、`notes`。

- `verdict_group_counts`：固定两键 `{"true_side": true_lossless + suspected_upscale, "fake_side": fake_lossless + lossy_transcode}`，与 `verdict_counts` 同一行集派生；`error` / `drm` / `unknown` / 过渡态不进两组；旧 `verdict_counts` 键形与 extra / unknown 行为未改。可观察输出：`report` 任意格式的 `envelope.data`、`report --out` JSON、`export --format json --out` 文件；`report --format md` / `html` 正文与 `export` stdout data / csv / html 文件不含；`report` 没有 `--verdict` / `--verdict-group` 参数。

- `--format json`（默认）：`doc` 进 `envelope.data`；配 `--out` 时另把同一份 `doc` JSON 原子写入文件；
- `--format md`：完整报告 Markdown（生成时间 / 范围 / 参数 / 版本与证据来源 / 六态分布表 / 失败·DRM / 重点条目 / 标记统计 / 明细（仅 include-rows）/ 警告 / 说明），**必须 `--out`**；
- `--format html`：自包含单文件（内联 `<style>`、无脚本、无外链、`html.escape` 转义），**必须 `--out`**；
- 未扫描目录 → 退出码 0、`total=0`、`evidence.has_db=false` + warning；不创建状态库。

**`duplicates <dir>`**（Phase 2，只读；参数：位置 `dir`；`--min-score 0..100`（按建议保留项评分过滤，无评分组被排除）；`--limit 1..1000` 默认 50；`--include-ignored` 含已人工处理的组）

- `data = {schema:"cli.duplicates/1.0", root, filters:{min_score, include_ignored}, limit, has_db, total_tracks, total_groups, filtered_groups, fp_groups, returned, truncated, cache:{tracks, with_fingerprint, with_hash}, groups}`；
- `groups[] = {group_key, label, keep_rel_path, keep_path, member_count, fp_note, evidence[], decision_state, decided, members[]}`：
  - `group_key = core.marks.group_key_of(成员相对路径)`（与 GUI 标记同源）；`members[]` 为标准 23 字段行 + `role`（`keep` / `candidate`），`cached=true`；
  - `evidence[]` 只列实际成立的线索：`{kind:"tag", detail, members}`（同 title+artist）、`{kind:"filename_signature", detail, members}`（规范化文件名相同且内容签名一致）、`{kind:"content_signature", detail, pairs(≤20), pair_count}`（时长差≤0.3s、DR 差≤0.2、相关差≤0.01、-60dB 截止差≤50Hz）、`{kind:"fingerprint", detail, pairs(≤20), pair_count}`（声纹相似，`fp_note` 如「声纹相似 100%」）、`{kind:"content_hash", detail, value, members}`（全文件 blake2b 一致，`value` 前 16 位）；**没有任何证据的组不输出**；
  - `decision_state`：按状态库 `marks`（`kind='duplicate'`、同 `group_key`）汇总为 `none / pending / keep / ignored / mixed`；`decided = state ∈ {keep, ignored, mixed}`；默认隐藏 `decided=true` 的组，`--include-ignored` 时返回；
- 声纹 / 哈希只读状态库已缓存且当前文件 `stat`（size / mtime）仍匹配的值，**不现场采集、不写库**；无缓存时只走标签 / 文件名 / 内容签名两路；
- 未扫描目录 → 退出码 0、`has_db:false`、`groups:[]` + warning；损坏库沿用只读自愈 + warning；`duplicates` 前后音频与状态库字节不变（测试断言）。

**`receipts <dir>`**（Phase 2，只读；参数：位置 `dir`；`--limit 1..500` 默认 20；`--batch-id 1..2147483647`）

- 列表模式 `data = {schema:"cli.receipts/1.0", root, has_db, mode:"list", limit, total_batches, returned, truncated, batches[]}`；`total_batches` 为 `batches` 表总数（含 `scan` 批次）；
- `batches[] = {batch_id, kind, kind_label, started, finished, is_finished, summary, entry_count, undoable_count, undone_count, reversible, undo_hint}`；`reversible = undoable_count > 0`，可撤销时 `undo_hint` 给撤销提示（Phase 3 起为 `undo <dir> <batch_id> --confirm` 形态的提示）；
- 明细模式 `data = {..., mode:"detail", batch_id, batch:{…批次摘要同列表项, entries[]}}`；`entries[] = {source("journal"|"decision"), entry_id, action, label, target, ok, reversible, undone, undoable, reason}`，`undoable = ok and reversible and not undone`；安全模式复制类条目 `reversible=false` 如实输出；
- `--batch-id` 不存在（含未扫描库）→ `E_BATCH_NOT_FOUND`（退出码 10，`details = {batch_id, has_db, hint}`）；列表模式未扫描库 → 退出码 0、`has_db:false`、`batches:[]` + warning；
- 实现只读挂接 `LibraryDB`（只设置 `_conn`，不调 `open()/close()`、不 checkpoint、不写库；读完直接关连接）；复用 `core.receipts.receipt_detail / list_receipt_batches`。

**`advise <dir>`**（Phase 2 只读 + v3.4.0 BL-006 可选 LLM 建议层；参数：位置 `dir`；`--min-severity high|medium|low` 默认 low；`--limit 1..1000` 默认 100；**`--llm` flag 默认关**（请求启用可选 LLM 建议层）；**`--allow-network` flag 默认关**（显式授权向已配置 Provider 出站 HTTP））

- **双闸与默认关闭**：默认不带 flag 完全保持旧行为：不读 `ai_config` / 不调 `key_status` / 不调 `dpapi.decrypt()`、不联网、`llm_advisory:null`、`policy.llm_enabled:false`、规则输出与旧版逐字段一致；仅 `--llm` 或仅 `--allow-network`（合法目录）→ exit 2 `E_BAD_ARGS`，`details` 对称固定五键 `{param, requires, missing:true, network_sent:false, credentials_read:false}`（只给 `--llm`：`param="--allow-network"`、`requires="--llm"`；只给 `--allow-network`：`param="--llm"`、`requires="--allow-network"`），且在 `connect_readonly()` / 配置读取前拦截；非法目录 + 单 flag → `E_PATH_*`（13）优先；两 flag 同给才进入 LLM 流程。
- `data` 基础结构与旧版相同：`schema:"cli.advise/1.0"`、`root`、`generated_at`、`filters:{min_severity,limit}`、`has_db`、`summary:{total,returned,by_severity,by_rule}`、`advisory[]`、`unverified[]`、`notes[]`；
  - **默认关闭**：`policy = {low_score_threshold:60.0, rule_ids[7], llm_enabled:false}`（不加新键），`llm_advisory:null`，`notes` 为三条旧文案（含「llm_advisory 恒为 null（网络 / LLM 默认关闭，不读取也不输出凭据）」）。
  - **启用后**：`policy` 增补 `llm_network_authorized:true`、`llm_status:"ok"|"fallback_rule_only"|"skipped"`、`llm_budget_limit:<int|null>`（`skipped` 未读配置时为 `null`；`ok` / `fallback_rule_only` 为实际预算 `limit`）、`llm_max_reply_tokens:1200`；`notes` 改为启用文案（末条「llm_advisory 仅建议、不参与判定评分、不改文件」）。
- `advisory[] = {id:"adv_001", rule_id, severity, subject, title, evidence[], suggested_action, confidence, source:"rule"}`；`id` 在 `--min-severity` 过滤后按排序编号；排序：severity（high>medium>low）→ 规则表顺序 → 评分升序（null 最后）→ 路径；`llm_advisory` 独立隔离，不进入 `advisory[]`、不改变 `summary` / `unverified[]` / 判定 / 评分。
- 规则表（`cli/commands/advise.py::RULES`）：

| rule_id | 触发 | severity | confidence | 证据来源 |
|---|---|---|---|---|
| `RULE_FAKE_LOSSLESS_REVIEW` | `fake_lossless` | high | 0.95 | -60dB 截止、`fake_reasons`、评分、格式 |
| `RULE_SUSPECTED_UPSCALE_REVIEW` | `suspected_upscale` | medium | 0.80 | `upscale_hint`、截止、评分、summary、格式 |
| `RULE_LOSSY_TRANSCODE_REVIEW` | `lossy_transcode` | medium | 0.90 | 截止、评分、格式、summary |
| `RULE_LOW_SCORE_REVIEW` | 非数据不足且 `score<60` 且非假无损 / 升频 / 有损 / 失败 / DRM | score<45 为 medium，否则 low | 0.70 | 综合评分与阈值、格式、截止 |
| `RULE_DUPLICATE_GROUP_REVIEW` | 未决重复组（`dupdetect`，跳过已决） | medium | hash / 声纹 0.95、内容签名 0.85、否则 0.60 | 成员数、保留项、`证据[kind]` |
| `RULE_ANALYSIS_FAILED` | `error` 且 `error` 非空 | medium | 0.90 | `error: …` |
| `RULE_DRM_PROTECTED` | `drm` | low | 1.00 | DRM 原因、扩展名；建议仅合规提示（官方 App，不建议也不提供绕过） |

- **启用后的流程与失败分层**（v3.4.0 BL-006）：
  - **skip（不读配置 / 凭据、0 网络）**：无库或 `rows` 为空（含 tracks + 磁盘 DRM 行）→ `NO_DATA`；有行但 `--min-severity` 过滤后 `summary.total==0` → `NO_RULE_FINDINGS`。`llm_advisory = {schema:"cli.advise.llm/1.0", status:"skipped", source:"llm", evidence_scope:"aggregate_only", provider_type:null, model:null, reason_code, summary:"", suggestions:[], budget:null, usage:null}`（无 `error` 键），`policy.llm_status="skipped"`、`llm_budget_limit:null`。
  - **预检**（只读 `core.ai_config.load()`）：未配置 / `enabled=false` → `LLM_DISABLED`；空 / 非法 `base_url` → `INVALID_BASE_URL`；OpenAI 兼容且无可用 key → `PORTABLE_VAULT_LOCKED`（仅当便携保险箱锁定）或 `MISSING_API_KEY`；**Ollama 不因锁定保险箱阻断**。预检失败 → exit **21** `E_LLM_UNAVAILABLE`（`retryable=false`、`ok:false`、`data:null`、0 网络），`error.details` 至少含 `reason_code`、`provider_type`、`model`、`fallback:{mode:"rule_only", exit_code:0, hint:"同时去掉 --llm 与 --allow-network 重新运行即可获取规则建议（不联网、不读凭据）", network_sent:false}`；锁定保险箱提示明确「本批 CLI 不支持便携保险箱凭据；请改用 CLI 可读取的 DPAPI／兼容配置，或改用 Ollama（无需 key）；同时去掉 --llm 与 --allow-network 可获取规则建议」。
  - **预算**：复用 `core.ai_advise.plan_budget`（`messages` + `cfg.max_tokens` 上限 + 固定回复预留 1200）；超限 → exit **21** `E_LLM_BUDGET_EXCEEDED`（`retryable=false`、0 网络），details 另给 `est_prompt_tokens` / `est_reply_tokens` / `limit` / `within_limit:false`；token 估算与 `max_tokens=1200` 是执行护栏，不承诺硬费用上限。
  - **出站与单次调用**：仅调用 `core.ai_client.chat(cfg, messages, max_tokens=1200, temperature=0.2, allow_redirects=False)` 一次，不自动重试；出站 user JSON 只含 `{kind:"soniccheck.advise_summary", schema:"1.0", scope:{min_severity,limit}, rule_summary:{total,returned,by_severity,by_rule}, rules:[{rule_id,severity,title,count,suggested_action}]（仅 count>0、按 RULE_ORDER 静态目录）, unverified_count}`（`build_messages` 参数名为 `filters`，载荷 key 为 `scope`）；不序列化 `advisory[]` / rows / 路径 / 文件名 / 标签 / 证据。OpenAI 兼容仅按既有协议在 `Authorization: Bearer` 头发往已配置 `base_url`；Ollama 不发 Authorization；CLI 禁重定向（3xx 不跟随、不二次出站）。
  - **成功**：exit 0；`llm_advisory = {schema:"cli.advise.llm/1.0", status:"ok", source:"llm", evidence_scope:"aggregate_only", provider_type, model, summary, suggestions:[{id:"llm_001"…, title, detail, priority, related_rule_ids, confidence}], budget:{calls:1, est_prompt_tokens, est_reply_tokens, limit, within_limit:true}, usage:{prompt_tokens?, completion_tokens?, total_tokens?} | null}`；`suggestions` 1~5 条、`id` 连续、`related_rule_ids` 只来自出站 `rules[]`、`priority` ∈ high/medium/low、`confidence` 缺失默认 0.5 / 非数值·bool·NaN·Infinity 拒绝 / 有限越界值 clamp 到 0~1、`summary/title/detail` 上限 200/60/200、`usage` 仅三键白名单（额外字段丢弃，非法整体 null）；`policy.llm_status="ok"`。
  - **运行期失败**（超时 / 网络 / HTTP 3xx·4xx·5xx / 非法 JSON / schema / >5 条 / 0 条）：规则结果已完整可用 → `ok:true`、exit **0**；`advisory[]` / `summary` / `unverified[]` 原样；`llm_advisory.status="fallback"`、`source:"llm"`、`evidence_scope:"aggregate_only"`、`summary:""`、`suggestions:[]`、`budget` 同成功结构、`usage:null`、`error:{code, reason_code, message, retryable}`（四键固定安全文案，不回显响应体 / key / URL）；`warnings[]` 追加「LLM 调用失败（<code>/<reason_code>，retryable=<true|false>），已回退到规则建议」；`policy.llm_status="fallback_rule_only"`。映射：超时 `E_LLM_TRANSIENT` / `TIMEOUT` / `true`；网络与 408/425/429/5xx `E_LLM_TRANSIENT` / `true`；3xx 与非暂时 4xx（含 401/400）`E_LLM_UNAVAILABLE` / `HTTP_<status>` / `false`；非法 JSON `E_LLM_RESPONSE_INVALID` / `MALFORMED_JSON` / `true`；schema / >5 条 `SCHEMA_INVALID` / `true`；0 条 `EMPTY_SUGGESTIONS` / `true`。**运行期错误码只挂 `data.llm_advisory.error`，绝不触发进程退出 21。**
  - **只读基线**：LLM 层不新增任何写入（不写配置 / 凭据 / 曲库 / 计划 / 音频）；健康库全部文件（含 `.soniccheck`）与配置目录字节 / mtime 不变（`--out` 除外）；损坏库沿用既有 `_heal_corrupt_db` 自愈，相对默认模式不得新增差异。
- **日志、脱敏与边界**：`advise` 例行日志不再输出 root 绝对路径；日志只记阶段 / 状态 / `reason_code` / `budget_limit`，不记请求体、响应体、异常全文、cfg；原始 `AIError` 由 CLI 边界捕获，绝不逃逸到 `cli/app.py` 未预期异常日志；`--redact-paths` 覆盖成功 `data` / `warnings` / 失败 `error.details`（`meta.out` 保留实际路径是唯一例外）；出站隐私不依赖 `--redact-paths`（载荷本身白名单聚合）。
- 没有证据不出建议 → 干净库 `advisory:[]`；数据不足行（`insufficient=true`）进 `unverified[] = {rel_path, reason}`，不为它生成低分建议；未扫描目录 → 退出码 0、`has_db:false`、`advisory:[]` + warning（启用 `--llm` 时 `llm_advisory.status="skipped"` / `reason_code="NO_DATA"`、`policy.llm_status="skipped"`）。

**`verify <dir> --manifest <path>`**（Phase 2B，只读；参数：位置 `dir`（目标介质目录）；`--manifest <path>` 必填；`--limit 1..10000` 默认 200）

- 复用 `core.manifest.read_manifest`（读不了 / 非 JSON / 版本不符 / 缺 `files` → `E_MANIFEST_INVALID` 13，`details={path, param:"--manifest", reason, hint}`）与 `core.verifier.verify`（`ok` 只看缺失 / 大小不符 / hash 不符；`extra` 仅提示、不影响结论）；目标目录零修改、不建 `.soniccheck`；
- 结果结构（**成功与失败共用同一份**）：`schema:"cli.verify/1.0"`、`root`、`manifest:{path, format_version, generated_at, tool_version, root_name, file_count, total_bytes}`、`ok`、`checked`、`total_bytes`、`limit`、`counts:{missing, extra, size_mismatch, hash_mismatch}`、`truncated:{missing, extra, size_mismatch, hash_mismatch}`、`missing[]`、`extra[]`、`size_mismatch[]`、`hash_mismatch[]`（相对 POSIX 路径，每类最多 `--limit` 条）、`notes[]`；
- 一致（`ok=true`）：进 `data`，退出码 0（`extra` 非空时另给一条 warning「多余文件不在清单里（仅提示，不影响结论）」）；
- 不一致（`ok=false`）：抛 `E_VERIFY_MISMATCH`（退出码 **5**，EX-04），`data=null`，上述详情全部在 `error.details`（另加 `hint`「重传不一致的文件，或用源曲库重新导出清单后再校验」）；
- 清单路径：缺失 `--manifest` → `E_BAD_ARGS`（2，`param="--manifest"`）；含 `..` → `E_PATH_FORBIDDEN`（13）；不存在 / 不是普通文件 → `E_PATH_NOT_FOUND`（13，`param="--manifest"`）；目标目录校验走 `validate_root`（不存在 / 是文件 / `..` → 13）。

**`sentinel <dir>`**（Phase 2B，默认只读；参数：位置 `dir`；`--write`（flag，默认关 = dry-run）；`--seconds 5..120` 默认 30）

- 复用 `core.sentinel.run_sentinel`：枚举 `<dir>` 音频与快照（无快照时首次以状态库 `tracks` 为基线）对比，找新增（`change:"new"`）/ 变化（`change:"changed"`）；
- 默认 **dry-run**：状态库用 `connect_readonly` + `receipt_db` 只读挂接传入，不写 marks、不写快照、不建目录（不创建 `.soniccheck/sentinel_snapshot.json`）；状态库不存在 → `has_db:false` + warning（「尚未扫描…先运行 scan」），全部候选按「新增」列出，退出码 0（EX-14 口径）；
- `--write`（显式写）：走 `run_sentinel(dry_run=False)`——`LibraryDB.open()` 写 `kind="new_song"`、`status="pending"` 的 marks（待处理队列）并原子写 `.soniccheck/sentinel_snapshot.json`；`enqueued` = 写入的 marks 数；**音频文件零改动**；不写操作批次记录（与 GUI 哨兵一致）；
- `data = {schema:"cli.sentinel/1.0", root, mode:"dry_run"|"write", dry_run, has_db, scanned, skipped_outside, skipped_dirs, new_count, changed_count, cache_hits, enqueued, snapshot_path, new_songs[], notes[]}`；`new_songs[] = {rel_path, name, size, mtime, cached, change}`；`snapshot_path` 在 dry-run 下是「将会写入」的快照路径；`new_songs` 不裁剪；
- OSError（快照 / marks 写不进去）→ `E_PATH_NOT_WRITABLE`（13）。

**`export <dir> --out <path>`**（Phase 2B，只读；参数：位置 `dir`；`--format csv|html|md|json` 默认 `json`（全局 `--format`，白名单 `FORMAT_CHOICES["export"]`）；`--out <path>` 必填；**`--verdict-csv legacy|six` 默认 `legacy`（v3.3.0 BL-008 Step 3，仅 `--format csv` 可用；非 CSV 显式传 `legacy` 或 `six` 都报 `E_BAD_ARGS`，details 含 `param="--verdict-csv"`）**）

- 数据源与 `report` 同一行口径：状态库 `tracks` 只读（`fetch_export_rows` 全列含 `spectrum`）+ 磁盘 DRM 行（`drm_rows_on_disk`）；行集合 = 6 条 tracks + 1 DRM 等全部已扫描结果；空库 / 未扫描且无 DRM → `E_NOTHING_TO_EXPORT`（退出码 3，`details={root, has_db, format, hint}`），不写 / 不覆盖 `--out`；
- `--out` 必填（缺失→`E_BAD_ARGS` 2，`param="--out"`）；四格式都**原子写**（`write_text_atomic`；HTML 先写 `--out` 同目录临时文件再重写目标、`finally` 清理临时文件）；父目录不存在 / 不可写 → `E_PATH_NOT_WRITABLE`（13）；成功时 `meta.out={path, size, sha256}` 与文件一致，`data` 不含产物路径；stdout 仍是 envelope JSON（`--format text` 不支持，→ `E_BAD_ARGS`）；
- 四种格式：
  - `csv`：默认 `--verdict-csv legacy` = 旧 17 列 `CSV_COLUMNS` + `item_to_row`（与旧 `export_csv` 逐字节一致、公式注入防护、UTF-8 BOM）；行 = 状态库行（`item_from_cache` 重建）+ DRM 行（`item_from_drm`，即 done + DRM）；`rows_exported` = 写入行数（含 DRM）。`six` = `CSV_SIX_COLUMNS` 20 列 = 旧 17 列 + 依次追加 `verdict_key` / `verdict_label` / `verdict_group`：`verdict_key` 为机器键（`verdict_key(item)`，未知 → `unknown`），`verdict_label` 为中文展示标签（未知兜底「未知」），`verdict_group` 仅 `STATUS_DONE` 行取 `verdict_group_of(key)`（`true_side` / `fake_side`），非 done（DRM / error 等）为空串；CLI six 行集 = done + DRM（状态库无历史 error 行）；GUI six = done + DRM + 当前内存 error（见下「参数 / 行为」）；
  - `html`：`core.html_report.export_html_report(items, str(root), tmp)`（旧 6 卡 + 明细表 + 假无损证据卡 + 内联 SVG 频谱 + DRM 提示，无脚本无外链；**v3.3.0 BL-008 Step 3 起**在旧卡之后、`<h2>明细</h2>` 之前新增 `<section id="verdict-six-summary" data-section="verdict-six">` 六态汇总区，明细每行加 `data-verdict`；旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row` 类、证据卡标题不变）；`rows_exported` = 其返回的明细行数；HTML 内「扫描目录」默认为实际根路径（`--redact-paths` 时替换为 `<ROOT>`）；
  - `md`：`build_report_doc(..., fmt="md", include_rows=True)` + `render_markdown()`（全量明细）；
  - `json`（默认）：`build_report_doc(..., fmt="json", include_rows=True)` 的缩进 JSON（`report:"soniccheck.report/1.0"`，`rows` 全量，与 `report --format json --include-rows --out` 同构）；
- `data = {schema:"cli.export/1.0", root, format, rows_exported, has_db, verdict_counts, scope:{include_rows:true, top:10}, notes[]}`（v3.3.0 未新增 data 字段，旧快照不变；`--verdict-csv` 仅影响 CSV 文件内容；非 CSV 格式省略该参数时照常忽略，显式传值报 `E_BAD_ARGS`）；
- `--redact-paths`：落盘正文（CSV 完整路径列 / HTML 扫描目录与正文里的根路径 / MD·JSON 的 root·path）同样脱敏为 `<ROOT>`，`meta.out.path` 保留实际路径；失败时 `details.root` 与 warning 同样脱敏（`run_export` 在 `validate_root` 后立即 `ctx.add_redact_root(root)`）。

**`plan rename <dir>` / `plan organize <dir>`**（Phase 3，只写计划文件；参数：位置 `dir`；`rename` 另有 `--policy quality|title-artist|artist-title` 默认 `quality`；`organize` 另有 `--template <t>`（默认 `DEFAULT_TEMPLATE`）；范围参数两者共用：`--verdict <key>`（可重复 / 逗号）、**`--verdict-group true_side|fake_side`（v3.3.0 BL-008 Step 1；与 `--verdict` 互斥，同给 → `E_BAD_ARGS`，details 固定 `param="--verdict-group"`、`conflict_with="--verdict"`）**、`--rel-path <p>`（可重复；精确路径或目录前缀）、`--search <substr>`、`--ttl-minutes 5..10080`（默认 1440）；`plan dedupe` 范围参数同样支持 `--verdict` / `--verdict-group`；`plan tag-write` 不读状态库、无范围过滤参数）

- 范围默认「状态库 `tracks` 全部行」；与 `query` 同口径过滤（`--verdict-group` 走同一 `verdict_group_of` 谓词，仅 done 四态进两组，DRM / error / unknown / 过渡态不命中）；**磁盘上已不存在的状态库行被剔除** 并给 warning；伴随 `.lrc` 会进同一份计划（`--search` 命中 1 行可能出 2 条 item）；
- `data = {schema:"cli.plan/1.0", root, subcommand, plan_id, saved, plan_path_rel, plan_digest, kind, params:{policy|template}, state, created_at, expires_at, ttl_minutes, safe_mode, safe_mode_source, marks_config, settings_source, settings_path, settings_error, filters:{verdict, verdict_group, rel_path, search}, total, items[], skipped[], stats:{…, has_db, scanned, matched, missing_on_disk}, notes[]}`；条目给相对路径（`src_rel` / `dst_rel`）；
- 空计划（无可执行条目 / 未扫描库 / 过滤后为空）：**`plan_id: null`、`saved: false`、不落计划文件**，warning + 退出码 0（EX-14 口径）；未扫描库额外 warning「先运行 scan <dir> 再生成计划」；
- 安全模式：`safe_mode:true` 且 `kind=rename` 时给 note「apply 会复制到 `<曲库父>/<曲库名>_安全输出`、源文件零改动、副本不可自动撤销」；`plan organize` 在安全模式下直接拒绝（12 + `details.reason="safe_mode_blocks_organize"`，不生成计划）；设置读不到 → 12 + `reason="settings_unreadable"`（hint 提示 `--safe-mode on|off` 覆盖）；
- 计划文件落 `<root>/.soniccheck/ai/plans/<plan_id>.json`（`params` 只存 `policy` / `template`；`filters` 只进 envelope）；`plan_digest` 不含指纹 / 时间。

**`plan dedupe <dir>`**（v3.2.1 BL-005，只写计划文件；参数：位置 `dir`；范围参数 `--verdict` / `--rel-path` / `--search`、`--ttl-minutes 5..10080` 默认 1440）

- 重复组与只读 `duplicates` 命令**同源**（`cli.dupdetect.discover_dup_groups`，同一套库行 → `ResultItem` 重建、指纹判据、evidence 过滤）；保留项固定 `DupGroup.keep = items[0]`（评分最高，`params={"keep_strategy":"score"}`），**保留项永不动**；
- 已人工决定（duplicate 标记 `keep` / `ignored` / `mixed`）的组整组跳过（`stats.skipped_decided`）；保留项文件缺失的组整组跳过（`skipped_missing_keep`，不猜）；范围三件套**只筛被清除的候选文件**（`--search` 只命中保留项 → 无候选，`skipped_no_candidate`，空计划 exit 0 + warning）；
- 动作口径：把非保留项**移入 `<root>/_待清除/`**（只移动、不删除）；`kind="dedupe"`、条目 `reason` 为组标签；
- 未扫描库（无状态库）：空计划（`plan_id:null`、`saved:false`、exit 0）+ warning「该曲库尚未扫描（没有状态库）：先运行 scan <dir> 再生成计划…」；
- `data` 与 `plan rename/organize` 同构；`stats` 额外键：`has_db / scanned / matched / missing_on_disk / groups_total / groups_planned / skipped_decided / skipped_missing_keep / skipped_no_candidate`；`notes` 追加两条：「dedupe 只把非保留项移入 `<root>/_待清除/`（只移动、不删除）；保留项不动；已人工决定 keep / ignored 的重复组不纳入计划」「可 undo 撤销；apply 后另写还原清单（GUI「还原清除」用）」；
- 安全模式直接拒绝（12 + `details.reason="safe_mode_blocks_dedupe"`，不生成计划）；设置读不到 → 12 `settings_unreadable`。

**`plan tag-write <dir> --edits-json <文件>`**（v3.2.1 BL-005，只写计划文件；参数：位置 `dir`；`--edits-json <文件>` 必填；`--ttl-minutes 5..10080` 默认 1440；**不依赖状态库**，未扫描曲库照常出计划）

- `--edits-json` 为 UTF-8 JSON，顶层对象是**逐文件字段映射**：`{"Album A/01.flac": {"title": "新歌名", "artist": "新歌手"}, ...}`；
  - 键 = 文件路径：相对曲库根，或位于曲库根内的绝对路径；含 `..` 逃逸 / 解析后越出曲库根 → `E_PATH_FORBIDDEN`(13)；
  - 值 = 字段映射，合法字段只有 `title / artist / album / track / year / cover`；**省略的字段 = 保持原值**（读当前标签补齐）；显式给空串 `""` = 清空该字段；`cover` 给路径 = 写入新封面（相对曲库根或库内绝对路径），省略或空串 = **不改封面**（CLI 不支持清空封面）；
  - 未知字段 → `E_BAD_ARGS`(2)（`details` 含 `unknown_fields` / `allowed` / `param`）；非对象 / 空对象 / 值不是字符串（布尔 / 对象 / 数组；整数容错转字符串）/ 同一文件重复出现 → `E_BAD_ARGS`(2)；非法 JSON → `E_BAD_ARGS`(2)；清单不存在或不是文件 → `E_PATH_NOT_FOUND`(13)；清单含 `..` 或库外路径 → `E_PATH_FORBIDDEN`(13)；缺 `--edits-json` → `E_BAD_ARGS`(2，`details` 含 `param` / `usage`)；
  - 文件不存在 / 格式不支持 / 读标签失败 / `track` 非法 / 封面不可用 / 标签无变化 → **不报错**，进 `skipped`（可审计、exit 0；全被跳过 → 空计划 `plan_id:null`、`saved:false` + warning）；
- 动作口径：**原地改写标签**；`kind="tag-write"`、条目 `dst = src`、`reason` 记变更字段；编辑字段落计划 `params.edits`（**参与 `plan_digest`**，可 `--expect-digest` 锁定），内容指纹落计划顶层 `fingerprints`（`src → sha256`，不进摘要）；`apply` 时先备份到 `<root>/.soniccheck/tag_backups/batch_<id>/`，写后读回校验再原子替换；`undo` 从备份恢复（备份缺失 / `post_sha256` 不符 fail-closed 拒绝撤销）；
- `data` 与 `plan rename/organize` 同构；`params` 为 `{edits:{...}}`；`stats` 键：`has_db / scanned / matched / missing_on_disk / edits`；`notes` 追加一条：「tag-write 为原地改写标签：apply 时先备份到 `<root>/.soniccheck/tag_backups/batch_<id>/`，写后读回校验再原子替换；可 undo 撤销（备份缺失时拒绝撤销）」；
- 安全模式直接拒绝（12 + `details.reason="safe_mode_blocks_tag_write"`，不生成计划）；设置读不到 → 12 `settings_unreadable`。

**`plans <dir>`**（Phase 3，只读；参数：位置 `dir`；`--limit 1..500` 默认 50；`--all` 含终态与 `invalid`）

- `data = {schema:"cli.plans/1.0", root, limit, include_terminal, count, plans[], notes[]}`；`plans[]` 每项含 `plan_id` / `kind` / `state` / `effective_state` / `expired` / `total` / `skipped` / `batch_id` / `plan_digest` / `path_rel` 等（按 `created_at` 倒序；损坏文件如实列出 `state="invalid"`）；
- 只读计划目录（`plan_store.list_plans`，不读不写状态库、不建 `.soniccheck`）；计划目录不存在（未生成过计划）→ 空列表 + 退出码 0；损坏文件 `state="invalid"` + `error` 如实列出，并占 `--limit` 名额。

**`show-plan <dir> <plan_id>`**（Phase 3，只读；参数：位置 `dir`、`plan_id`；`--items-limit 1..10000` 默认 500）

- `data = {schema:"cli.show-plan/1.0", root, plan_id, plan_path_rel, plan_digest, kind, params, state, effective_state, expired, created_at, expires_at, ttl_minutes, safe_mode, safe_mode_source, marks_config, total, items_limit, items_returned, items_truncated, items[], skipped[], stats, batch_id, applied_at, cancelled_at, conflict_at, conflicts[], notes[]}`；条目 / 冲突给相对路径（`src_rel` / `dst_rel` / `path_rel`）；
- 只读审计命令：已取消 / 已过期 / 已执行 / 已作废（`conflict`）的计划**照常 exit 0** + warning + `state` / `effective_state` / `expired`（AC-P3-11 口径）；计划不存在或 `plan_id` 非法 → `E_PLAN_NOT_FOUND`(10)；文件损坏 / schema 不符 / 摘要对不上 → `E_PLAN_INVALID`(13)；`items_truncated=true` 时 `total` 仍给全量。

**`apply <dir> <plan_id>`**（Phase 3，写；参数：位置 `dir`、`plan_id`；`--confirm`（flag，必填）；`--expect-digest <sha256>`（可选）；`--safe-mode auto|on|off` 默认 `auto`）

- 零写入顺序：`validate_root` → 读设置（safe / marks，`source=error` → 12）→ 读计划文件（不存在 10 / 损坏 13 / 过期 10 / cancelled 10 / 已 applied 12）→ `--confirm` 缺失 → 11；`--expect-digest` 不符 → 11 → 取写锁（失败 14，retryable）→ 指纹全量校验（任一冲突 12，计划置 `conflict`）→ `LibraryDB.open()` → `begin_batch`（整库 `.bak`，`db_backup:true` 披露）→ 执行 → 记账 → 放锁 → 计划置 `applied` + `batch_id`；
- 成功 `data = {schema:"cli.apply/1.0", root, plan_id, plan_state, kind, batch_id, journal_action, total, applied, failed, failed_items[], failed_truncated, reversible, db_backup, safe_mode, safe_mode_source, safe_root, undo_hint, notes[]}`；`journal_action` = `rename` / `organize` / `dedupe`→**`move`** / `tag-write`→**`tag_write`** / `copy`（安全模式强制 `copy` + `reversible:false`）；批次表 `batches.kind`：`dedupe` 批次记 **`dedupe`**（标签「去重清除」）、tag-write 记 `tag_write`（标签「写回标签」）；dedupe 移入 `_待清除/` 并另写 `_待清除/.restore_map.json`（还原清单），undo 走 journal 反向 move 并同步清理对应 restore_map 条目（v3.2.2）；tag-write 从备份恢复（备份缺失 fail-closed）；`undo_hint` 给 `undo <dir> <batch_id> --confirm`；
- `failed > 0`（含全部失败）：**退出码 6、`ok:false`、`data:null`**，`error.code="E_PARTIAL_FAILED"`，`details = {plan_id, plan_state, kind, batch_id, journal_action, total, applied, failed, failed_items[{src_rel, dst_rel, error}], failed_truncated, reversible, db_backup, safe_mode, safe_root, undo_hint, notes, hint}`；已成功条目不回滚，批次已记账；
- 冲突（`E_STATE_CONFLICT`，12）：`details = {plan_id, conflicts[{kind:"src_missing"|"src_changed"|"dst_exists"|"parent_conflict", path_rel, dst_rel, …}], counts:{…}, truncated, hint, plan_state:"conflict"}`；`details` 经 `_relativize_details()` 相对化（与 `show-plan` 同口径）；
- 其他：`E_CONFIRM_REQUIRED`（11，`details` 给 `plan_id` / `plan_digest` / `total`）；`E_CONFIRM_MISMATCH`（11）；`E_PLAN_EXPIRED` / `E_PLAN_CANCELLED` / `E_PLAN_NOT_FOUND`（10）；`E_PLAN_INVALID`（13）；`E_LIB_LOCKED`（14，`retryable=true`，`details` 含 `lock_path` / `holder`）；`E_STATE_CONFLICT` + `plan_state="applied"`（12）；`E_INTERRUPTED`（130）。

**`undo <dir> <batch_id>`**（Phase 3，写 / 预览；参数：位置 `dir`、`batch_id`（int 1..2147483647）；`--confirm`（flag，执行必填）；`--dry-run`（只读预览，不加锁）；`--entry <source>:<id>`（可重复，source ∈ `journal` / `decision`）；`--safe-mode auto|on|off`）

- `--dry-run`（与 `--confirm` 同给时以预览为准）：退出码 0，`data = {schema:"cli.undo/1.0", root, batch_id, undo_batch_id:0, dry_run:true, entry_ids[], kind, kind_label, total, undoable_count, undone_count, will_undo[], skipped[{source, entry_id, target, reason}], safe_mode, safe_mode_source, notes[]}`；只读不加锁、字节不变；
- 执行（需 `--confirm`，缺 → 11 零写入）：`data = {schema:"cli.undo/1.0", root, batch_id, undo_batch_id, dry_run:false, entry_ids[], total, ok, failed, skipped[], safe_mode, safe_mode_source, notes[]}`；`failed > 0` → 退出码 6（`E_PARTIAL_FAILED`，明细在 `error.details`）；
- 跳过原因（Q-08 补齐明细）：整批撤销时「已撤销 / 原条目失败 / 不可逆（如安全模式复制）/ 当前无法撤销（目标已被占用或已变化）」；只有 skipped → 退出码 0 + 明细；
- **dedupe / 隔离区（`quarantine`）批次撤销后的还原清单清理（v3.2.2）**：撤销成功后按 undo 批次中 `ok` 的 `undo` 行取 `src` 落在 `_待清除/` 的路径，调用 `prune_restore_map` 删除对应 key；全空删除 `.restore_map.json`；条目级 `--entry` 只清本次成功撤销的条目，失败 / 跳过条目对应的 mapping 保留；清理失败不改判撤销结果；其它批次不动 restore_map（撤销 restore 批次时 GUI `_finish_undo_side_effects` 按 `(dst, src)` 正确回补清单）；
- 安全模式开启时**执行被拒绝**（12 + `details.reason="safe_mode_blocks_undo"`；`--dry-run` 不受限，`--safe-mode off` 显式放行并记 `safe_mode_source="override"`）；`E_BATCH_NOT_FOUND`（10）；`E_LIB_LOCKED`（14）；`E_STATE_CONFLICT`（12）；`E_INTERRUPTED`（130）。

**`cancel-plan <dir> <plan_id>`**（Phase 3，只改计划文件状态；参数：位置 `dir`、`plan_id`）

- `data = {schema:"cli.cancel-plan/1.0", root, plan_id, kind, state:"cancelled", effective_state, cancelled_at, plan_digest, total, notes[]}`；**计划文件保留（不删除）**，`show-plan` 仍可查；已取消 → 10（`E_PLAN_CANCELLED`）；已过期 → 10（`E_PLAN_EXPIRED`）；已执行 / 已作废 → 12（`E_STATE_CONFLICT`）；不存在 → 10（`E_PLAN_NOT_FOUND`）；损坏 → 13（`E_PLAN_INVALID`）。

### 错误码与退出码

| 退出码 | 含义 | 实际抛出 |
|---:|---|---|
| 0 | 成功 | — |
| 2 | 参数错误 | `E_BAD_ARGS`（含 `plan tag-write` 缺 `--edits-json` / 编辑清单非法）；`E_NOT_IMPLEMENTED` 仅保留注册，**v3.2.1 起无命令到达**（`PLANNED={}`、`PLANNED_SUBCOMMANDS={}`） |
| 3 | 目录中没有音频 / 没有可导出结果 | `E_NO_AUDIO`、`E_NOTHING_TO_EXPORT`（Phase 2B，`export` 空库 / 未扫描） |
| 4 | 全部分析失败 | `E_ALL_FAILED` |
| 5 | 传输校验不一致 | `E_VERIFY_MISMATCH`（Phase 2B 落地：`verify` 不一致，结构化差异在 `error.details`） |
| 6 | 部分失败 | `E_PARTIAL_FAILED`（`scan` 部分文件分析失败；**Phase 3**：`apply` 中途单条失败、`undo` 单条失败）；`ok:false`、`data:null`，明细在 `error.details` |
| 10 | 计划 / 回执批次不存在、已过期或已取消 | `E_BATCH_NOT_FOUND`（`receipts --batch-id`、`undo` 批次不存在）；**Phase 3**：`E_PLAN_NOT_FOUND`、`E_PLAN_EXPIRED`、`E_PLAN_CANCELLED`（`apply` / `undo` 引用批次 / `cancel-plan` / `show-plan` 找不到计划） |
| 11 | 缺 `--confirm` / 确认不匹配 | **Phase 3**：`E_CONFIRM_REQUIRED`（`apply` / `undo` 缺 `--confirm`）、`E_CONFIRM_MISMATCH`（`apply --expect-digest` 与当前计划不符） |
| 12 | 状态冲突 | **Phase 3**：`E_STATE_CONFLICT`（指纹冲突四类 / 计划已执行或已作废 / 安全模式拒绝 organize 或 undo 执行 / 设置读不到 `settings_unreadable` / `cancel-plan` 计划已执行或已作废 / `--expect-digest` 之外的摘要 / plan_id 状态冲突）；**v3.2.1**：安全模式拒绝生成计划 `reason="safe_mode_blocks_dedupe"` / `safe_mode_blocks_tag_write`（organize 仍 `safe_mode_blocks_organize`，apply 侧 `_safe_blocked` 同口径） |
| 13 | 路径 / 权限 / 环境缺失 / 计划损坏 | `E_PATH_NOT_FOUND`、`E_PATH_NOT_DIR`、`E_PATH_FORBIDDEN`、`E_PATH_UNREADABLE`、`E_PATH_NOT_WRITABLE`、`E_FFMPEG_MISSING`、`E_MANIFEST_INVALID`；**Phase 3**：`E_PLAN_INVALID`（计划文件损坏 / schema 不符 / 摘要对不上 / 状态非法）；**v3.2.1**：`plan tag-write` 的 `--edits-json` 清单不存在 → `E_PATH_NOT_FOUND`（`details` 含 `path` / `param`）、清单 / 编辑目标 / 封面路径含 `..` 或越出曲库根 → `E_PATH_FORBIDDEN` |
| 14 | 曲库 / 状态库被占用（`retryable=true`） | **Phase 3**：`E_LIB_LOCKED`（`apply` / `undo` 取写锁失败，`details` 含 `lock_path` / `holder`） |
| 20 | 内部错误 | `E_INTERNAL`（未预期异常，traceback 只落 stderr）；**Phase 3**：`begin_batch` 失败等编排异常也归一为 20 |
| 21 | 可选 LLM 层预检不可用 / 预算超限（`retryable=false`；运行期失败不触发 21，走规则回退 exit 0） | **v3.4.0 BL-006**：`E_LLM_UNAVAILABLE`（预检：未配置 / 禁用 / 缺 key / 非法 URL / OpenAI + 锁定保险箱；运行期非暂时 HTTP 3xx·4xx 只在 `llm_advisory.error`）、`E_LLM_BUDGET_EXCEEDED`（仅预检预算超限）；运行期 `E_LLM_TRANSIENT`（true）/ `E_LLM_RESPONSE_INVALID`（true）也注册在 21 码但**只在 `llm_advisory.error` 子对象出现，不触发进程退出 21** |
| 130 | 被用户中断（`retryable=true`） | `E_INTERRUPTED`（`scan` / `apply` / `undo`） |

退出码口径（2026-12-27 拍板，PRD EX-12 / EX-15 / EX-16 / EX-20）：`E_FFMPEG_MISSING` = 13、`E_INTERRUPTED` = 130、`E_PARTIAL_FAILED` = 6，三者均已在 Phase 1 落地并实测；Phase 2 新增 `E_BATCH_NOT_FOUND` = 10（退出码 10 含义同步扩为「计划 / 回执批次不存在、已过期或已取消」）；Phase 2B 新增 `E_NOTHING_TO_EXPORT` = 3（退出码 3 含义扩为「目录中没有音频文件 / 没有可导出结果」）、`E_MANIFEST_INVALID` = 13，并首次落地退出码 5（`E_VERIFY_MISMATCH`，EX-04）；**Phase 3 新增 7 个错误码**：`E_PLAN_NOT_FOUND` / `E_PLAN_EXPIRED` / `E_PLAN_CANCELLED`（10）、`E_CONFIRM_REQUIRED` / `E_CONFIRM_MISMATCH`（11）、`E_STATE_CONFLICT`（12）、`E_PLAN_INVALID`（13）、`E_LIB_LOCKED`（14，retryable），退出码 10 / 11 / 12 / 14 首次落地；`E_PARTIAL_FAILED` 扩到 `apply` / `undo`。
`capabilities.error_codes` 与 `exit_code_table()` 同源（**29 个错误码**；BL-006 新增 `E_LLM_BUDGET_EXCEEDED` / `E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID` 并把 `E_LLM_UNAVAILABLE` 改为 `retryable=false`）。

### doctor 检查项

| id | ok 语义 | status 取值 | 关键字段 |
|---|---|---|---|
| `ffmpeg` / `ffprobe` | 能定位 **且** `-version` 试跑成功 | `ok` / `missing` / `unusable` | `path`、`version`、`detail`、`hint` |
| `config_dir` | 存在且可写；或不存在但父目录可写（`creatable`） | `ok` / `absent` / `read_only` / `missing` | `path`、`exists`、`writable`、`creatable`、`hint` |
| `portable` | 恒 true（只报告模式） | `portable` / `local` | `root` |
| `library_root` | 恒 true | `ok` | `path`、`soniccheck_dir` |
| `permissions` | 可读且可写 | `ok` / `read_only` | `readable`、`writable`、`disk_free_bytes`、`disk_total_bytes` |
| `state_db` | 状态库可读、integrity 通过、schema 一致；「未扫描」不算失败 | `ok` / `missing` / `uninitialized` / `corrupt` / `unreadable` / `schema_mismatch` | `path`、`size`、`mtime`、`open_mode`、`integrity`、`schema_version`、`tracks`、`wal_present`、`wal_bytes`、`shm_present`、`journal_present`、`stale_risk` |
| `lock` | **Phase 3 起真实探测**：`probe_write_lock` 只读锁文件持有者 JSON + 判 pid 存活（不取锁、不建文件、不写内容）；占用是瞬时状态 → `ok` 仍 `true` | `absent`（无锁文件）/ `free`（锁文件空闲）/ `held`（被占用）/ `unavailable`（探测失败 / 非 Windows） | `path`、`locked`、`writes_blocked`、`lock_file`、`holder`；`held` 时 hint「apply / undo 会报 E_LIB_LOCKED（14，retryable=true）」 |
| `ai_config` | 存在即可；解析失败算失败 | `present` / `absent` / `unreadable` | `path`、`enabled`（**不输出任何凭据**） |

`doctor` 与 `validate_root` 现共用 `cli/library.py::validate_root`，路径错误判定只有一份实现。

### GUI 十一处写入口（Phase 3 Step 5 五处 + v3.2.1 Step 5 三处 + v3.2.2 Step 1 三处）

GUI 把**十一处写入口**的执行 + 记账 + 锁统一到服务层（保留原路径的三入口在锁内完成写与记账），计划构建 / 编辑 / 预览 / 确认对话框、逐条日志、表格 / `_results` 同步全部留在 GUI 侧（行为不变）：

| 入口（`app_controllers.py`） | 服务层调用 | 说明 |
|---|---|---|
| `_run_rename_plan`（一键重命名 / 标签改名 / AI 命名建议） | `write_ops.apply_plan(..., journal_action=<rename\|tag_rename>, begin_note="", end_summary=<callable>, with_results=True)` | 计划仍由 GUI 构建（AI 命名用 `build_rename_plan(items, stem_fn=_stem_fn)`）；安全模式仍先打「安全模式：原件未动，改名件复制到 …」；`WithResults` 的 `results[]` 驱动逐条日志与 `_on_audio_renamed` 表格同步；`WriteOpError` → `log_error` + `QMessageBox.warning` 整体拒绝；**无状态库（`db is None`）→ `_run_rename_plan_untracked()` 旧降级路径**（不记账直接执行，仍持锁） |
| `_organize_move` | `write_ops.apply_plan(kind="organize", journal_action=ACTION_ORGANIZE, …)` | 无状态库走 `execute_organize_plan` 旧路径；保留模板校验 / 预览 / 相对路径日志 / 表格同步 |
| `_organize_tag_write`（写回标签） | **v3.2.1 Step 5 起**：`write_ops.plan_tag_write(root, edits, settings=self._write_settings(), safe_mode_override="off")` → 补 `draft["root"] = root` → `apply_plan(..., journal_action=ACTION_TAG_WRITE, begin_note="", end_summary=「写回标签：成功 N 个，失败 F 个」, with_results=True)`；外层 `_write_lock(root, "写回标签")` | 编辑对话框 / `TagWritePreviewDialog` 在锁外；`with_results` 行内 `backup` 进日志「标签已写回: 名（标签；备份: …）」；缓存 / 表格同步不变；无状态库保留旧降级路径仍持锁；安全模式仍直接取消 |
| `on_undo_batch` | **只加锁**（锁内 `begin_batch("undo")` + `execute_undo` + `end_batch` + `_finish_undo_side_effects`） | 预览与确认弹窗在锁外（journal 反向语义与 receipt 路径不同，服务层无对应入口） |
| `_apply_receipt_undo` | `write_ops.preview_undo` + `write_ops.undo_batch`（锁内） | 确认弹窗在锁外；`will_undo` 按 `source=="journal"` 拆「文件 N 条、决定 M 条」；锁拒绝时也调 `refresh_cb()` |
| `_run_dedupe`（去重清除） | **v3.2.1 Step 5 起**：`write_ops.plan_dedupe(root, groups, settings=self._write_settings(), safe_mode_override="off")` → 补 `draft["root"] = root` → `apply_plan(..., journal_action=ACTION_MOVE, batch_kind="dedupe", begin_note="", end_summary=「移入 _待清除/ N 个，失败 F 个」, with_results=True)`；外层 `_write_lock(root, "去重清除")` | `CompareDialog` 在锁外；结果 `reason` 用草稿 items 回填；日志「已移入 `_待清除/`: 名（组名）」；音频移出结果表 / `_results`、`_refresh_restore_enabled`；安全模式仍只从结果列表移除不碰文件；无状态库旧降级仍持锁（照写还原清单） |
| `_run_quarantine`（隔离区处置） | **v3.2.1 Step 5 起**：`build_quarantine_plan` 组条目 → `write_ops.move_ops_to_items(ops)` 组草稿（`kind="dedupe"`、`params={"keep_strategy":"manual"}`、`root=root`）→ `apply_plan(..., journal_action=ACTION_MOVE, batch_kind="quarantine", begin_note="", with_results=True)`；外层 `_write_lock(root, "隔离区处置")` | 清除结果行 / `_results`、`dismiss_marks_of`；**返回成功移入数**（`_apply_cross_dup_quarantine` 按返回值累计，不再虚报）；安全模式不碰文件只移除结果行；无状态库旧降级仍持锁 |
| `on_restore`（还原清除） | **v3.2.2 Step 1 起**：确认前 `build_restore_plan(clear_dir, prune=False)` 只读预览；确认后 `_write_lock(root, "还原清除")` → 锁内 `build_restore_plan(clear_dir)`（`prune=True` 清死条目）→ `execute_move_plan` → `prune_restore_map` → `_begin/_record/_end` | 锁占用时确认后直接返回（零移动 / 零清单改写 / 不建批次）；空计划同样返回；`_refresh_restore_enabled` |
| `on_playlist`（歌单复制） | **v3.2.2 Step 1 起**：弹窗接受且 `mr.matched` 非空后 `_write_lock(root, "歌单复制")` → 锁内 `_begin` → `copy_matched`（音频 + 同 stem `.lrc` + 未匹配清单）→ `record_one(ACTION_COPY, reversible=False)` → `_end` | 锁占用时零复制、不建歌单目录、不建批次；安全模式仍写到安全输出目录（锁仍取当前曲库根） |
| `on_unlock` + `UnlockDialog`（格式解锁产出） | **v3.2.2 Step 1 起**：`on_unlock` 向 `UnlockDialog` 注入 `lock_factory=lambda: self._write_lock(root, "格式解锁")`；对话框 `_on_start` 在清临时文件 / 启动 `_UnlockWorker` 前 `cm.__enter__()`，`False` 则中止（`_running` 保持 `False`、不启动 worker）；`_on_finished` / `reject()`（含运行中关闭，等线程池排空后）幂等放锁；启动异常回滚并放锁 | 锁占用时零输出、不启动 worker，状态栏「未开始解锁」+ 弹窗含持有者；选文件阶段不占锁；弹窗关闭后控制器按结果 `_begin/_record/_end`（`ACTION_UNLOCK`） |

- 新增 `_GuiWriteLock`（模块级）：`__enter__` 返回 bool；`LockBusy` / `LockUnavailable` / 锁层其他异常 / 曲库根为空 → `log_error` + `QMessageBox.warning` + **零写入**，绝不静默降级；`__exit__` 转发；持有者信息含 `command="GUI <动作>"` / `pid`；控制器 `_write_root()` = `str(mw._current_folder or "")`、`_write_lock(root, action)`、**`_write_settings()`**（`source="gui"` 的设置快照：`safe=bool(mw.safe_mode_on)` + `core.quality_marks.get_config()` 的标记，不读注册表）；
- 锁与 CLI 共用 `core.wlock`；确认 / 选择对话框在锁外、写阶段才取锁；**十一处入口全部持锁且互不嵌套**（同进程第二个句柄 `EACCES`）；
- 记账 helper `_begin` / `_record` / `_end` 保留（还原 / 歌单 / 解锁三处均在锁内使用）；
- **v3.2.1 关键口径**：`plan_*` 草稿不含 `root`，GUI 直调 `apply_plan` 前必须 `draft["root"] = root`（否则去重还原清单会静默丢）；批次 `kind`：去重 `dedupe` / 隔离区处置 `quarantine` / tag-write `tag_write`（journal 动作仍是 `move` / `tag_write`）；
- **v3.2.2 关键口径**：`on_restore` 确认前只读预览不改写 restore_map（`build_restore_plan(..., prune=False)`），锁内以默认 `prune=True` 重建；`UnlockDialog` 的锁只覆盖 `_on_start` → worker 完成 / 取消期间；GUI `_finish_undo_side_effects` 对 dedupe / 隔离区撤销清 restore_map、对 restore 撤销按 `(dst, src)` 回补清单；
- 三条有意的行为差异（详见 [WRITE_SERVICE.md](WRITE_SERVICE.md) §13.4）：① 状态库可用但 `begin_batch` 失败 → `apply_plan` 抛 `E_INTERNAL` 整体拒绝（旧 GUI 为不记账继续）；无状态库仍保留旧降级路径；② 整批回执撤销的跳过明细变多（服务层补齐四类），确认弹窗「另有 N 项将被跳过」与末尾「跳过 N」计数可能变大；③ GUI 不加指纹校验门。
- GUI 写入口锁覆盖：**11/11 全部持锁**（v3.2.2 起无未加锁入口）；锁占用时三处新入口均零写入并弹窗提示持有者。

## 数据流

```
argv
 └─ args.split_argv()      只扫「子命令之前」的全局选项 + 第一个非选项 token + 其余 token
     ├─ -h/--help           → help envelope
     ├─ 无子命令 + --version → version
     ├─ 无子命令             → E_BAD_ARGS（带 usage / available）
     └─ command_token
         ├─ 已知命令：args.parse_command(command, rest, globals) → 校验 --format 白名单 → 校验 jsonl 与 --out 互斥
         │             fmt=jsonl 时设置 ctx.event_sink（逐行写 stdout）→ 执行命令
         │             成功：jsonl → 发 result 行；否则 _emit(envelope)
         │             --redact-paths：收 data.root 进 ctx.redact_roots，脱敏 data / warnings
         │             （六个写命令自己 add_redact_root，失败路径同样脱敏）
         ├─ plan 的二级子命令：rename / organize / dedupe / tag-write → 全部已接线（PLANNED_SUBCOMMANDS 为空）
         ├─ PLANNED（空）→ E_NOT_IMPLEMENTED（仅保留注册）
         └─ 未知             → E_BAD_ARGS（带 unknown / available / planned）
 └─ app._emit()            成功：--out 写文件（report md/html 与 export 四格式由命令自己原子写并置 ctx.handled_out）→ 回填 meta.out；
                          format=text 用 render_text，否则 JSON envelope → write_stdout()
                          （meta.out 保留实际路径，不脱敏）
 └─ app._fail()            失败：jsonl 且 command=scan → 末行 error 事件（已脱敏）；
                          其余一律只写 stdout 的结构化错误（**不写 --out**，error.details 同样脱敏），
                          退出码 = err.exit_code
```

**通道隔离**：`main()` 进入后立刻 `sys.stdout = sys.stderr`；命令执行期间任何 `print` / 库日志都落 stderr，只有结果写回真实 stdout。
`CliError` → 结构化错误 + `err.exit_code`；`KeyboardInterrupt` → `E_INTERRUPTED`（130）；未预期异常 → `E_INTERNAL`（20），traceback 只写 stderr；`BrokenPipeError` → 退出码 0。

**`scan` 并发模型**：自管 `ThreadPoolExecutor`（`--threads`），每文件 `_work_one` 走与 GUI 相同的 `analyze()`；单文件异常不中断整批，记入 `failed_items`；按 `as_completed` 写库 + 发 progress；`KeyboardInterrupt` → `fut.cancel()` + `shutdown(wait=False, cancel_futures=True)`；`_report_progress(ctx, done, total, current)` 是测试注入 Ctrl+C 的 hook。

**写操作数据流（Phase 3 + v3.2.1）**：

```
plan rename|organize <dir>
  → cli.library.load_items（状态库只读 + 范围过滤 + 剔除磁盘缺失行）
  → write_ops.plan_rename / plan_organize（草稿，零写入；安全模式 organize 拒绝）
  → write_ops.create_plan → core.plan_store 原子写 <dir>/.soniccheck/ai/plans/<plan_id>.json
plan dedupe <dir>（v3.2.1）
  → cli.dupdetect.discover_dup_groups（与 duplicates 同源）→ 已决组跳过 → 范围只筛候选 → 保留项缺失跳过
  → write_ops.plan_dedupe（DupGroup 列表；安全模式拒绝）→ create_plan
plan tag-write <dir> --edits-json <f>（v3.2.1）
  → cli.tag_edits.load_tag_edits（逐文件字段映射校验 + 省略字段读当前标签补齐）
  → write_ops.plan_tag_write（params.edits + 顶层 fingerprints；安全模式拒绝）→ create_plan
apply <dir> <plan_id> --confirm
  → write_ops.run_apply：读设置(settings_reader) → 读计划(plan_store) → --confirm / --expect-digest
  → 取锁(wlock: <dir>/.soniccheck/write.lock) → verify_plan 指纹全量校验（冲突→计划置 conflict）
  → LibraryDB.open() → begin_batch（kind：rename/organize/copy 照旧；dedupe 记 "dedupe"；tag-write 记 "tag_write"）
  → execute：
      rename    → renamer / 安全模式 copy
      organize  → organizer
      dedupe    → deduper.execute_move_plan（移入 _待清除/）+ record_ops(ACTION_MOVE) + record_restore_map
      tag-write → _apply_tag_write：build_write_plan 重算 → execute_write_plan（先备份）→ record_tag_writes → refresh_track_cache
  → end_batch → 放锁 → 计划置 applied + batch_id
undo <dir> <batch_id> [--dry-run] [--confirm]
  → 预览：write_ops.preview_undo（只读、不加锁）
  → 执行：取锁 → write_ops.undo_batch（journal / receipts 既有撤销校验；dedupe 走反向 move，tag-write 从备份恢复）→ 放锁
```

## 关键决策与约束

1. **`app_version` 单源仍是 `main_window.py` 的 `APP_VERSION`**：CLI 不 import `main_window`，源码运行时解析字面量，冻结包退回 `cli/runtime.py::_FALLBACK_APP_VERSION`；测试断言三者一致。
2. **Q8：CLI 不带 ffmpeg**。`SonicCheckCLI.spec` 去掉 ffmpeg datas，冻结包从 364.0MB 降到 **50.6MB**；定位顺序改为：内置目录（开发机 `resources/ffmpeg/`，每层向上）→ **同包 GUI 兄弟目录**（`<exe父目录>/_internal/resources/ffmpeg/`、`.../bin/`、`<exe父目录>/SonicCheck/resources/ffmpeg/`）→ `_MEIPASS` → PATH。发布 zip 布局假设：`<包根>/SonicCheck.exe` 与 `<包根>/SonicCheckCLI/SonicCheckCLI.exe` 同目录；开发机 `dist/` 下 `dist/SonicCheck/`（GUI）与 `dist/SonicCheckCLI/` 并放同样命中。缺任一即 `E_FFMPEG_MISSING`（13），`expected_paths` 列全部候选。
3. **Q11：`E_PARTIAL_FAILED` = 6**。`scan` 有成功也有失败 → 退出码 6、`ok:false`、`data:null`；成功条目已落库（`query` 可见），失败清单在 `details.failed_items`（截断上限 20，`failed_truncated` 标示），`details.summary = {total, ok, failed}`、`details.verdict_counts` 与成功条目一致（失败不计入 `error` 键）。Phase 3 起 `apply` / `undo` 的单条失败同用 6（`applied=0` 的「全部失败」也用 6，不复用 4）。
4. **Q9 / Q10：`E_FFMPEG_MISSING` = 13、`E_INTERRUPTED` = 130（`retryable=true`）**。中断时已完成条目已落库，`details.persisted=true` 并提示重跑会复用缓存。
5. **失败不写 `--out`**。`_fail()` 只输出 stdout 结构化错误：既不把 error envelope 覆盖进用户目标文件（如 `report.md`），也避免 `--out` 不可写时二次抛错吞掉原始错误（Phase 1 测试抓到并修复）。成功时 `--out` 一律原子写（临时文件 + `os.replace` + fsync），写失败转 `E_PATH_NOT_WRITABLE`（13）。
6. **`report` 的三种格式共用同一份 `doc`**：`build_report_doc()` 纯函数产出，json 直接进 `envelope.data`，md/html 由 `render_markdown()` / `render_html()` 渲染；三份 `verdict_counts` 与 `query` / `scan` 同源同口径。
7. **query / report 只读打开状态库**：无库 → 不创建任何文件并 warning；有 `-wal` 字节 → `mode=ro`（可能补建 `-shm`，属 SQLite 只读限制，已披露）；否则 `immutable=1`；损坏库 → 只在「确有库但打不开」时调用 `LibraryDB.open()` 隔离重建（原库留存 `library.db.corrupt-<ts>`）并 warning。`query` 多次调用不改 `library.db`（sha256 断言）。
8. **DRM 口径补齐**：DRM 文件不入 `tracks` 表；`scan` 直接来自目录识别，`query` / `report` 用 `drm_rows_on_disk()` 每次只读补齐并挂状态库标记，因此 `verdict_counts.drm`、`--mark drm_protected`、`summary.tracks_with_marks` 三处一致。
9. **`--mark` 的合法取值来自 `core.marks` 常量**（`MARK_KINDS`），非法值 → `E_BAD_ARGS`；`--verdict` 合法取值来自 `core.verdicts.ALL_VERDICT_KEYS`；`--mark` 的默认空串在解析器里按「未指定」（`None`）处理，不参与可选值校验。
10. **已规划命令不装成功**：`E_NOT_IMPLEMENTED`（2）+ `capabilities.planned` / `planned_subcommands` 单列（Phase 3 起 `planned` 为空；**v3.2.1 BL-005 起 `planned_subcommands` 也为空**，`plan` 四子命令全部实现，`E_NOT_IMPLEMENTED` 仅保留注册、当前无命令到达）。
11. **依赖边界**：`cli/` 只 import 标准库、第三方核心依赖、`core/`；`core.*` 均为函数内延迟导入；静态 + 运行时审计断言 `cli/` 不拉进 `PyQt6` / `widgets` / `main_window` / `app_controllers` / `main`。`core/write_ops.py` 同样 Qt-free 且不 import `cli/`（`tests/test_write_ops_core.py` A6 / A8 审计）。
12. **打包**：`SonicCheckCLI.spec` 与 GUI 的 `SonicCheck.spec` 并存且互不改；`upx=False`；**v3.2.0 发布时两个 spec 已入库**（`a97a48e`，CI 转绿；早先「`.gitignore` 含 `*.spec`、属本地脚本不入库」的口径已作废）。
13. **Phase 2 `duplicates` 复用库内查重核心**：`cli/dupdetect.py` 从 `tracks` 行重建 `ResultItem` 调 `core.deduper.find_duplicate_groups`（标签 / 文件名+签名 / 内容签名三路，可选声纹第三路），不复制任何分组口径；声纹 / 哈希只读状态库已缓存且与当前文件 `stat` 一致的值（`fp_version == FINGERPRINT_VERSION`、`fp_size/fp_mtime`、`hash_algo == blake2b`、`hash_size/hash_mtime` 校验），不在 CLI 现场采样、不写缓存。每组的 `evidence[]` 只写实际成立的线索，没证据的组不输出（宁缺勿猜）。
14. **已决重复组默认隐藏**：按 `core.marks.group_key_of()` 与状态库 `marks(kind='duplicate')` 的 `status` 汇总 `decision_state`（`none/pending/keep/ignored/mixed`），`decided=true` 默认不列，`--include-ignored` 返回并在字段里如实标注；`advise` 的 `RULE_DUPLICATE_GROUP_REVIEW` 同步跳过已决组。
15. **`receipts` 只读挂接**：`LibraryDB` 的 `open()/close()` 会建表 / `PRAGMA wal_checkpoint`，因此 `cli.library.receipt_db()` 只把 `connect_readonly()` 的连接挂到实例上，仅调用 `get_batch / list_batches / journal_of_batch / list_decisions` 纯读方法，读完直接关连接；`total_batches` 取 `batches` 表总数（含 `scan` 写入的批次）。
16. **`advise` 默认纯规则 + 可选 LLM 建议层（v3.4.0 BL-006）**：7 条规则全部确定性、证据来自状态库行或 `dupdetect`；**默认关闭**时 `llm_advisory` 恒 `null`、`policy.llm_enabled=false`，不读配置 / API Key / 凭据、不联网；仅同时给 `--llm` 与 `--allow-network` 才启用可选 LLM 层（单给任一 `E_BAD_ARGS`，合法目录下发生在 `connect_readonly` / 配置读取前）；启用后 `llm_advisory` 独立隔离、仅建议，不进入 `advisory[]`、不参与判定 / 评分 / 规则结果；预检 / 预算 exit 21，运行期失败规则回退 exit 0 + warnings；数据不足行进 `unverified[]` 且不生成低分建议；无命中时 `advisory:[]`。规则建议不改变六态判定与评分。
17. **`--redact-paths` 范围**：只做字面量根路径替换（`data.root` 收集进 `ctx.redact_roots`，自动生成正 / 反斜杠变体、大小写不敏感、最长优先），覆盖 `envelope.data`、`warnings`、`error.details`、`report` 正文落盘文件（json / md / html）与 `scan --format jsonl` 事件；`meta.out.path` 保留实际路径（操作指针）。不宣称完整匿名化：配置目录 / 临时目录等非根路径不替换。
18. **`E_BATCH_NOT_FOUND` = 10**：`receipts --batch-id` 指向不存在的批次（含未扫描 / 损坏重建后无批次的库）返回结构化错误，`details = {batch_id, has_db, hint}`；退出码 10 含义同步扩为「计划 / 回执批次不存在、已过期或已取消」。
19. **`verify` 成功与失败共用同一份结果结构**：`ok=true` 进 `data`（退出码 0），`ok=false` 抛 `E_VERIFY_MISMATCH` 把同一份结构（另加 `hint`）放 `error.details`（退出码 5）；比对直接复用 `core.verifier.verify`，不重写口径（`extra` 仅提示、不算失败）；差异列表按类截断到 `--limit`（默认 200，1..10000），`counts` 始终全量、`truncated` 标出被截断的类。
20. **`sentinel` 默认只读、写要 `--write`**：dry-run 必须把只读挂接的 `receipt_db` 传给 `run_sentinel`——否则 `run_sentinel` 在库文件存在时会自己 `LibraryDB.open()` 写库；`--write` 才算「写状态库」（`writes_state_db:true`），只写 `marks(kind=new_song, status=pending)` 与哨兵快照，不写批次、不动音频；首次无快照以 `tracks` 为基线、无库则全部候选按新增（EX-14 口径，exit 0 + warning）。
21. **`export` 与 `report` 同一行口径、只多写一个 `--out` 文件**：行 = 状态库行（`row_from_db_row`，与 `report` 同一 `collect_report_rows` 口径；`export` 自读 `fetch_export_rows` 以同时拿到 `spectrum`）+ `drm_rows_on_disk`；行集合 / `verdict_counts` 与 `report` 一致；`--out` 必填且原子写（HTML 走同目录临时文件中转），失败不写 / 不覆盖原文件；`--redact-paths` 对落盘正文生效而 `meta.out.path` 保留实际路径；`export` 不导回执 / 变更报告（仍只由 GUI 用），且不碰 `.soniccheck`。
22. **Phase 3 写操作只做编排、复用既有核心原语**：`core/write_ops.py` 只编排（计划构建 → 计划存储 → 校验 → 执行 → 记账 → 撤销），文件动作仍走 `core/renamer.py` / `core/organizer.py` / `core.journal.py` / `core.receipts.py`；CLI 六命令与 GUI 五处写入口都调它，**同一曲库同一批原语**。
23. **计划文件式存储、不改 `SCHEMA_VERSION`**：`<root>/.soniccheck/ai/plans/<plan_id>.json`（`plan_store`，`cli.plan/1.0`）；`plan_digest` 不含指纹 / 时间（指纹变化走 `verify_plan` 冲突，不靠摘要）；TTL 默认 1440 分钟懒过期；状态机 `created→applied/cancelled/conflict`，终态保留；`plan_id` 正则防穿越；损坏文件 `state="invalid"` 如实列出。
24. **`apply` 零写入顺序（D-05）**：`validate_root` → 读设置 → 读计划状态 → `--confirm` / `--expect-digest` → **取写锁** → 指纹全量校验 → `LibraryDB.open()` → `begin_batch` → 执行 → 记账 → 放锁 → 计划置 `applied`。第 1–6 步任一失败**不开批次、不备份、不动文件**（唯一允许的元数据写入是「冲突时计划置 `conflict`」）；冲突失败后写锁必定已释放。
25. **指纹与冲突四类（D-04）**：`src_missing` / `src_changed`（size 或 mtime 与计划不一致；mtime 容差 `core.incremental.MTIME_TOL`）/ `dst_exists` / `parent_conflict`；缺指纹 fail-closed；安全模式按映射后的目标判定。
26. **曲库写锁（D-08）**：`core/wlock.py` 锁 `<root>/.soniccheck/write.lock`（`msvcrt.locking(LK_NBLCK)` 非阻塞；锁区 `LOCK_OFFSET=65536` 落在 EOF 之外）；被占用 → `E_LIB_LOCKED`（14，`retryable=true`）；放锁后清空 holder、锁文件保留；`probe_write_lock` 非破坏性；**同进程第二个句柄也会 `EACCES` → 禁止嵌套取锁**。覆盖：CLI `apply` / `undo`（`run_apply` / `run_undo` 持锁；`--dry-run` 不加锁）+ **GUI 十一处写入口全部持锁**（Phase 3 Step 5 五处 + v3.2.1 Step 5 三处：写回标签 / 去重清除 / 隔离区处置 + v3.2.2 Step 1 三处：`on_restore` 还原清除 / `on_playlist` 歌单复制 / 格式解锁产出）；**无未加锁 GUI 写入口**（v3.2.2 起锁覆盖 11/11）。
27. **无 Qt 读设置（D-09）**：`core/settings_reader.py` 四来源 `portable-ini` / `registry` / `default` / `error`，只读不写设置；`--safe-mode auto|on|off` 可显式覆盖并在输出声明（`safe_mode_source`，覆盖记 `override`）；**读不到 ≠ 未设置** → 写命令拒绝执行（12 + `reason="settings_unreadable"`，一视同仁不猜）。
28. **安全模式（Q-07）**：`rename` 在安全模式下复制到 `<曲库父>/<曲库名>_安全输出`（保留相对子目录，同 `MainWindow._safe_map`），源文件零改动、`reversible:false`、`journal_action="copy"`、`undo_hint`「副本不可自动撤销，需人工处理」；安全输出目录已被 `scanner` 的 `EXCLUDE_DIR_SUFFIXES` 排除；**`organize` / `dedupe` / `tag-write` 与 `undo` 执行在安全模式下拒绝**（12 + `safe_mode_blocks_organize` / `safe_mode_blocks_dedupe` / `safe_mode_blocks_tag_write` / `safe_mode_blocks_undo`；生成计划与 `apply` 双侧都拒；`--safe-mode off` 显式放行、`undo --dry-run` 不受限）。
29. **`cancel-plan` 标 `cancelled` 并保留文件（Q-01）**：不删计划文件，`show-plan` 仍可查（只读审计命令照常 exit 0 + warning）；与 PRD F-2 字面「删除计划记录」的偏差已在 PRD v1.3 回写。
30. **`--confirm` 是 flag；`E_CONFIRM_MISMATCH` 给 `--expect-digest`（偏差 #4）**：`apply` / `undo` 执行缺 `--confirm` → `E_CONFIRM_REQUIRED`（11）；`--expect-digest` 与当前计划 `plan_digest` 不符 → `E_CONFIRM_MISMATCH`（11）；`--expect-digest` 正确即真的执行（不是门禁）。
31. **`undo` 执行需 `--confirm`，并提供 `--dry-run`（Q-03）**：`--dry-run` 只读预览（不加锁、不写任何东西；与 `--confirm` 同给以预览为准）；`--entry <source>:<id>` 条目级撤销；整批撤销的跳过明细补齐四类（已撤销 / 原条目失败 / 不可逆 / 当前无法撤销，Q-08）。
32. **envelope 路径一律相对（偏差 ①）**：写命令的条目 / 跳过 / 冲突在 envelope 里给相对路径（`src_rel` / `dst_rel` / `path_rel`），计划文件内仍存绝对路径；`--redact-paths` 之外再降一档暴露面；六个写命令自己登记脱敏根（失败路径同样生效）。
33. **GUI 五处写入口切服务层 + 加锁（Phase 3 Step 5，Q-05）**：`_GuiWriteLock` 失败一律日志 + 弹窗 + 零写入；确认对话框在锁外；`_begin` / `_record` / `_end` 保留；无状态库保留旧降级路径（`_run_rename_plan_untracked` / `execute_organize_plan`）；GUI 不加指纹校验门。
34. **v3.2.1 BL-005 写面补全口径（Q1~Q8）**：`plan dedupe` 保留策略固定 `score`（`DupGroup.keep = items[0]`）、分组与 `duplicates` 同源、已人工决定（keep / ignored / mixed）的组跳过、范围三件套只筛被清除候选、保留项缺失整组跳过；`plan tag-write` 用 `--edits-json` 逐文件字段映射（省略字段保持原值、显式 `""` 清空、`cover` 省略/空不改），编辑字段参与 `plan_digest`（`params.edits`）、内容指纹 `src_sha256` 放顶层 `fingerprints`（不进摘要、缺指纹 fail-closed）；安全模式对 dedupe / tag-write 生成与执行**双拒**（`E_STATE_CONFLICT` 12 + `safe_mode_blocks_*`）；不扩错误码（仍 26 个）；tag-write `dst = src` 且 `verify_plan` 不判 `dst_exists` / `parent_conflict`；dedupe 复用 `ACTION_MOVE` + 写 `record_restore_map`，tag-write 复用 `ACTION_TAG_WRITE` + 必须走 `record_tag_writes`（保 `post_sha256`，撤销侧 `parse_post_hash` 可校验，备份缺失 fail-closed）。
35. **v3.2.1 Step 5：批次 kind 与 journal 动作解耦 + GUI 三入口切服务层（Q7）**：`apply_plan(..., batch_kind="")`——dedupe（非安全模式）批次 `kind` 记 `"dedupe"`（标签「去重清除」）、GUI 隔离区处置记 `"quarantine"`（标签「隔离区处置（待处理队列）」）、tag-write 记 `"tag_write"`，而 journal 条目 `action` 仍 `move` / `tag_write`（`BATCH_KIND_LABELS` 无 `"move"`）；`plan_tag_write` / `plan_dedupe` 的 `with_results` 行（tag-write 增 `backup`）供 GUI 打逐条日志与同步表格；**GUI 直接调 `apply_plan` 前必须 `draft["root"] = root`**（`plan_*` 草稿不含 `root`，缺了会静默丢还原清单 —— `K11c–K11e` 守护）；`_write_settings()` 返回 `source="gui"` 设置快照不读注册表；~~`on_restore` 未改（Q-02 余量）~~、~~CLI `undo` dedupe 不回删 `_待清除/.restore_map.json`~~ 均已于 **v3.2.2 闭环**（见决策 36）。
36. **v3.2.2 收尾小批（Q-02 余量 + restore_map 清理 + PRD #7）**：`core/deduper.build_restore_plan(clear_dir, *, prune=True)` 增只读预览参数（`prune=False` 不改写 manifest），`on_restore` 确认前只读、确认后持 `_write_lock(root, "还原清除")` 锁内 `prune=True` 重建并执行；`on_playlist` 在弹窗接受且匹配非空后持 `_write_lock(root, "歌单复制")` 复制 + 记账；`UnlockDialog` 新增可选 `lock_factory`，`_on_start` 取锁、`_on_finished` / `reject` 幂等放锁，`on_unlock` 注入 `self._write_lock(root, "格式解锁")`；`core/write_ops.prune_dedupe_restore_map` 在 dedupe / 隔离区（`quarantine`）批次 `undo_batch` 成功后按成功 `undo` 行（`src` 在 `_待清除/`）清理 restore_map，条目级只清本次成功条目；GUI `_finish_undo_side_effects` 同口径并修正撤销 restore 批次回补清单方向为 `(dst, src)`；PRD 偏差 #7 正文回写为 v1.4。**随 v3.2.2 合并补丁版发布**（`APP_VERSION` 升 `3.2.2`）。

## 边界与失败模式

| 情况 | 行为 |
|---|---|
| 曲库路径不存在 / 非目录 / 不可读 / 含 `..` | `E_PATH_NOT_FOUND` / `E_PATH_NOT_DIR` / `E_PATH_UNREADABLE` / `E_PATH_FORBIDDEN`，退出码 13，`data=null` |
| 必填位置参数 `<dir>` 缺失 / 数值越界 / 非法 choice / 未知选项 | `E_BAD_ARGS`，退出码 2，`details` 带 usage 或 `param` / `min` / `max` |
| `--out` 父目录不存在 / 指向目录 / 不可写 | `E_PATH_NOT_WRITABLE`，退出码 13；已有目标文件保持原样；不残留临时文件 |
| `--format jsonl` + `--out`；`report --format md/html` 缺 `--out`；`query --format jsonl`；`report --format text` | `E_BAD_ARGS`，退出码 2 |
| `query --min-score` > `--max-score` | `E_BAD_ARGS`，退出码 2 |
| 未扫描目录上 `query` / `report` | 退出码 0、`has_db:false` / `total:0` + warning，不创建 `.soniccheck` |
| 未扫描目录上 `duplicates` / `advise` | 退出码 0、`has_db:false`、空结果（`groups:[]` / `advisory:[]`）+ warning，不创建 `.soniccheck`；`advise --llm --allow-network` 同样 exit 0，`llm_advisory.status="skipped"` / `reason_code="NO_DATA"`，不读配置 / 凭据、0 网络 |
| `advise` 单给 `--llm` 或单给 `--allow-network` | 合法目录 → exit 2 `E_BAD_ARGS`，`details` 对称 `param/requires/missing/network_sent/credentials_read`；非法目录 → `E_PATH_*`（13）优先；均零配置读取 / 零凭据解密 / 零数据库连接 / 0 网络 |
| `advise` 启用 LLM 预检失败（未配置 / 禁用 / 缺 key / 非法 URL / OpenAI + 锁定保险箱）或预算超限 | exit 21（`E_LLM_UNAVAILABLE` / `E_LLM_BUDGET_EXCEEDED`，`retryable=false`），`ok:false`、`data:null`、`details.reason_code` + `fallback.hint`；0 网络；Ollama + 锁定保险箱不阻断 |
| `advise` 启用 LLM 运行期失败（超时 / 网络 / HTTP 3xx·4xx·5xx / 非法 JSON / schema / >5 条 / 0 条） | exit 0、`ok:true`；规则 `advisory[]` / `summary` / `unverified[]` 原样；`llm_advisory.status="fallback"`、`llm_advisory.error` 四键安全结构、`warnings[]` 显式回退；只请求 1 次；302 不跟随、不二次出站 |
| 未扫描目录上 `receipts`（列表）/ 带 `--batch-id` | 列表：退出码 0、空批次 + warning；明细：`E_BATCH_NOT_FOUND`（10，`has_db:false`） |
| `receipts --batch-id` 批次不存在 | `E_BATCH_NOT_FOUND`，退出码 10，`details={batch_id, has_db, hint}` |
| 重复组无任何证据（防守分支） | 不输出该组、不出重复建议（不猜） |
| 已人工处理的重复组（marks keep / ignored） | `duplicates` 默认隐藏，`--include-ignored` 返回并标 `decision_state`；`advise` 跳过 |
| 重复组的成员文件已不在磁盘 / 缓存声纹哈希与当前 stat 不符 | 忽略该缓存值（不现场采集、不写库）；文件不存在的行不参与查重证据 |
| 状态库存在但 0 条 tracks | 退出码 0 + warning |
| 状态库损坏 | `query` / `report` 只读自愈：隔离原库 + 重建空库 + warning，退出码 0；之后可继续 `scan` |
| `scan` 目录为空 / 只有非音频文件 | `E_NO_AUDIO`，退出码 3；jsonl 末行 error 事件 |
| `scan` 全部文件失败 | `E_ALL_FAILED`，退出码 4，`failed_items` 逐条可读（`error` 单行 ≤240 字） |
| `scan` 部分失败 | `E_PARTIAL_FAILED`，退出码 6；成功条目已落库；`failed_items` ≤20 条 |
| `scan` 缺 ffmpeg / ffprobe | `E_FFMPEG_MISSING`，退出码 13，`retryable=false`，`expected_paths` 给全部候选 |
| `scan` 期间 Ctrl+C | `E_INTERRUPTED`，退出码 130，`retryable=true`，已完成条目已落库；jsonl 以 error 事件收尾 |
| 下游关闭管道 | 退出码 0，不抛栈 |
| 冻结包无源码 | `app_version` 走兜底常量（测试保证与单源一致） |
| 未预期异常 | `E_INTERNAL`，退出码 20；stdout 只有结构化错误，traceback 在 stderr / `--log-file` |
| `verify` 目标目录与清单不一致（缺失 / 大小不符 / hash 不符） | `E_VERIFY_MISMATCH`，退出码 5，`details` 给四类差异列表 + `counts` + `truncated` + `hint`；目标目录零修改 |
| `verify` 目标目录只多出清单外文件 | 退出码 0、`ok:true`、`counts.extra>0` + warning（仅提示） |
| `verify` 缺 `--manifest` / 清单不存在 / 是目录 / 含 `..` / 非 JSON / 版本不符 / 缺 `files` | `E_BAD_ARGS`（2，`param="--manifest"`） / `E_PATH_NOT_FOUND`（13） / `E_PATH_NOT_FOUND`（13） / `E_PATH_FORBIDDEN`（13） / `E_MANIFEST_INVALID`（13） / `E_MANIFEST_INVALID`（13） / `E_MANIFEST_INVALID`（13） |
| `sentinel` 未扫描目录（dry-run） | 退出码 0、`has_db:false`、全列候选为新增 + warning，不创建 `.soniccheck` |
| `sentinel --write` 写快照 / marks 失败（如快照路径被目录占用） | `E_PATH_NOT_WRITABLE`（13）；音频零改动 |
| `sentinel --seconds` 越界 | `E_BAD_ARGS`，退出码 2 |
| `export` 空库 / 未扫描且无 DRM | `E_NOTHING_TO_EXPORT`，退出码 3，`details={root, has_db, format, hint}`；不写 / 不覆盖 `--out`，不建 `.soniccheck` |
| `export` 缺 `--out` / `--format text` | `E_BAD_ARGS`，退出码 2 |
| `export` `--out` 父目录不存在 / 不可写 | `E_PATH_NOT_WRITABLE`，退出码 13；无半截目标文件、无 `.sc-export-*` 临时文件残留 |
| `plan` 未扫描库 / 过滤后为空 / 无可改名条目 | 退出码 0、`plan_id:null`、不落计划文件、不建 `.soniccheck`（未扫描时 warning「先运行 scan」；空计划 warning） |
| `plan organize` 在安全模式开启 | `E_STATE_CONFLICT`（12）+ `details.reason="safe_mode_blocks_organize"`；不生成计划、源文件零改动 |
| `plan dedupe`（v3.2.1）未扫描库 / 无可清除候选 / 组全已决 | 退出码 0、空计划（`plan_id:null`、`saved:false`）+ warning；未扫描库提示「先运行 scan」；`stats` 给出 `groups_total` / `groups_planned` / `skipped_decided` / `skipped_missing_keep` / `skipped_no_candidate` |
| `plan dedupe` 在安全模式开启 | `E_STATE_CONFLICT`（12）+ `details.reason="safe_mode_blocks_dedupe"`；不生成计划、源文件零改动 |
| `plan dedupe` 执行（apply） | 非保留项移入 `<root>/_待清除/`（只移动不删除），`journal_action="move"`、批次 kind `dedupe`；另写 `_待清除/.restore_map.json`；undo 走反向 move，并同步清理本次成功撤销条目对应的 restore_map key（全空删除 manifest；v3.2.2；条目级撤销只清本次条目） |
| `plan tag-write` 编辑清单缺失 / 非法 | 缺 `--edits-json` → `E_BAD_ARGS`(2，`details` 含 `param`/`usage`)；清单不存在 → `E_PATH_NOT_FOUND`(13)；非法 JSON / 顶层非对象 / 空对象 / 条目非对象 / 未知字段 / 值非字符串或布尔 / 同文件重复 → `E_BAD_ARGS`(2)（未知字段 `details` 含 `unknown_fields`/`allowed`）；`..` 逃逸 / 库外路径（编辑目标或封面）→ `E_PATH_FORBIDDEN`(13) |
| `plan tag-write` 文件不存在 / 格式不支持 / 标签无变化 | 不报错，进 `skipped`（exit 0）；全被跳过 → 空计划 `plan_id:null`、`saved:false` + warning；未扫描库照常出计划（`has_db:false`） |
| `plan tag-write` 在安全模式开启 | `E_STATE_CONFLICT`（12）+ `details.reason="safe_mode_blocks_tag_write"`；不生成计划、音频零改动 |
| `plan tag-write` 执行（apply） | 先备份到 `<root>/.soniccheck/tag_backups/batch_<id>/` → 写临时副本 → 读回校验 → `os.replace`；`journal_action="tag_write"`、批次 kind `tag_write`、`reason` 含 `post_sha256=`；undo 从备份恢复（备份缺失 / 哈希不符 fail-closed 拒绝撤销） |
| 设置存在但读取失败（`settings_reader` → `error`） | `E_STATE_CONFLICT`（12）+ `details.reason="settings_unreadable"`；零写入；hint 提示 `--safe-mode on\|off` |
| `plan` 状态库行在磁盘上已不存在 | 被剔除出计划 + `missing_on_disk` warning（`plan` 不生成必然冲突的计划） |
| `show-plan <dir> <非法 plan_id>` / 计划不存在 | `E_PLAN_NOT_FOUND`（10）；`show-plan` 对已取消 / 已过期 / 已执行 / 已作废计划照常 exit 0 + warning |
| 计划文件损坏 / schema 不符 / 摘要对不上 / 缺字段 | `E_PLAN_INVALID`（13），零写入；`plans --all` 如实列 `state="invalid"` |
| `apply` 缺 `--confirm` | `E_CONFIRM_REQUIRED`（11），零写入，`details` 给 `plan_id` / `plan_digest` / `total` |
| `apply --confirm --expect-digest <错值>` | `E_CONFIRM_MISMATCH`（11），零写入 |
| `apply` 计划已过期 / 已取消 / 不存在 | `E_PLAN_EXPIRED` / `E_PLAN_CANCELLED` / `E_PLAN_NOT_FOUND`（10），零写入 |
| `apply` 计划已 `applied`（或 `conflict`） | `E_STATE_CONFLICT`（12）+ `details.plan_state`；零写入 |
| `apply` 指纹冲突（`src_missing` / `src_changed` / `dst_exists` / `parent_conflict`） | `E_STATE_CONFLICT`（12），零写入，`details.conflicts[]` 给相对路径，计划置 `conflict`；写锁已释放 |
| `apply` / `undo` 写锁被占用 | `E_LIB_LOCKED`（14，`retryable=true`），零写入；`details` 给 `lock_path` / `holder` |
| `apply` / `undo` 执行期单条失败（`applied=0` 的全部失败同样） | `E_PARTIAL_FAILED`（6）、`data:null`，`details` 给 `batch_id` / `failed_items` / `undo_hint`；已成功条目不回滚，批次已记账 |
| `undo` 缺 `--confirm`（且非 `--dry-run`） | `E_CONFIRM_REQUIRED`（11），零写入 |
| `undo --dry-run` | 退出码 0，只读预览（`will_undo[]` + `skipped[]`），不加锁、状态库与文件字节不变（不给 `--confirm` 也放行） |
| `undo` 安全模式开启（执行） | `E_STATE_CONFLICT`（12）+ `details.reason="safe_mode_blocks_undo"`，零写入；`--dry-run` 不受限、`--safe-mode off` 放行（`safe_mode_source="override"`） |
| `undo` 重复撤销 / 有不可撤销条目 | 跳过并给原因（`skipped[]`），不静默；全部跳过 → 退出码 0 + 明细 |
| `cancel-plan` 已取消 / 已过期 / 已执行 / 已作废 / 不存在 | `E_PLAN_CANCELLED`（10）/ `E_PLAN_EXPIRED`（10）/ `E_STATE_CONFLICT`（12）/ `E_STATE_CONFLICT`（12）/ `E_PLAN_NOT_FOUND`（10） |
| ~~`plan dedupe` / `plan tag-write`~~ | **v3.2.1 BL-005 已实现**（不再是 `E_NOT_IMPLEMENTED`）：未扫描 / 无候选 → 空计划 exit 0 + warning；已决组 / 保留项缺失组跳过；`plan tag-write` 按 `--edits-json` 逐文件字段映射（省略=保持、`""`=清空、`cover` 省略/空不改）；安全模式 dedupe / tag-write 12 + `safe_mode_blocks_*`。详见上文 `plan dedupe` / `plan tag-write` 两条 |
| GUI 写入口取锁失败（`LockBusy` / `LockUnavailable` / 异常 / 曲库根为空） | 日志 + `QMessageBox.warning` + **零写入**（绝不静默降级） |

**已知遗留（不在本期修）**

- `tests/test_theme_p2d.py` 在解释器退出阶段偶发 access violation（断言全绿后崩溃）→ **BL-027 已在 v3.2.1 Step 1 修复**（修后 0/30；同类 `test_theme_p2b.py` 在 Step 5 按同法修复 10/10 exit 0）。
- ~~`plan dedupe` / `plan tag-write` 后置（BL-005）~~ → **v3.2.1 BL-005 已闭环**（代码 / 测试 / 文档已落，源码已含；**本批不发版**）；`E_NOT_IMPLEMENTED` 保留注册、当前无命令到达。
- ~~LLM 建议（`llm_advisory`）不接，`E_LLM_UNAVAILABLE` 仅保留注册。~~ → **v3.4.0 BL-006 已接入可选 LLM 建议层并已发布**（默认关闭 + 双 flag；预检 / 预算 exit 21，运行期回退 exit 0；4 个 LLM 错误码共 29 码）；**发版重打冻结包为协议 1.2、全量 `run_all.py` 67 套件全绿、动态审计 60 入口无异常、冻结验收通过；GitHub Release `506624224`（asset `984506167`）、AtomGit Release attach `525323`（release_status=latest）；发版提交 `fa0e806` + tag `v3.4.0`；`APP_VERSION=3.4.0`**。
- `sentinel` 只看 `<dir>` 一个根，不读不写 GUI 的 QSettings 监视目录列表。
- BL-008（二态→六态契约迁移）本期未动；BL-022（`internal` 分支记忆回写）仍挂。
- ~~Q-02 已知边界：v3.2.1 Step 5 已收编 GUI 去重 / 隔离区处置 / 写回标签；仍不加锁的只剩 `on_restore` / `on_playlist` / 格式解锁产出~~ → **v3.2.2 Step 1 已补齐**（`on_restore` / `on_playlist` / 格式解锁产出接入同一把写锁；GUI 写入口 **11/11 全部持锁**）。
- ~~CLI `undo` 对 dedupe 批次只走 journal 反向移动、不回删 `_待清除/.restore_map.json`~~ → **v3.2.2 Step 2 已闭环**（dedupe / 隔离区批次撤销成功后清理对应 mapping；条目级只清成功条目；另修正 GUI 撤销 restore 批次回补清单方向）。
- BL-028（CLI 产物体积）**已关闭**：Q8 落地后 `dist/SonicCheckCLI/` 合计 50.6MB（原 364.0MB）；**v3.2.1 Step 5 按最新源码重打后 51.3MB / 113 文件（不带 ffmpeg）**，`version` 仍报 `3.2.0`。
- `core.receipts.export_receipt()` 与 `core.change_report.export_batch_report()` 仍只由 GUI 用（`export` 只导扫描结果，不导回执 / 变更报告）。
- 与 PRD / 计划书的 7 处偏差已回写 PRD v1.4 / 计划书 §5.4（见下「PRD 偏差回写」）；其中 #7（dedupe / tag-write 后置）在 v3.2.1 已被代码消除，**v3.2.2 已将 PRD 正文回写为 v1.4**。

**PRD 偏差回写（Phase 3 Step 6，PRD v1.3 / 计划书 §5.4）**

| # | 位置 | 回写口径 |
|---|---|---|
| 1 | PRD US-09 / US-10 / US-11、F-2、AC-P3-2~5、计划书 §5.4 | `show-plan` / `apply` / `undo` / `cancel-plan` 一律带 `<dir>`：`show-plan <dir> <plan_id>`、`apply <dir> <plan_id> --confirm`、`undo <dir> <batch_id>`、`cancel-plan <dir> <plan_id>` |
| 2 | PRD EX-17 | 安全模式开启时 `apply` 只对 **rename** 成立（复制到安全输出目录、源零改动）；**organize 拒绝执行**（12，`safe_mode_blocks_organize`） |
| 3 | PRD F-2 | `cancel-plan` 不删除计划：写 `state=cancelled` 并保留文件 |
| 4 | PRD EX-06 / F-2 | `--confirm` 为 flag；`E_CONFIRM_MISMATCH` 用于 `--expect-digest` 与计划摘要不符 |
| 5 | PRD US-11 / F-4 | `undo` 执行需 `--confirm`，另提供 `--dry-run` 只读预览 |
| 6 | 计划书 §5.4 | `plan` 范围用 `--verdict` / `--rel-path` / `--search`；不提供 `--select` / `--out` |
| 7 | 计划书 §5.4 | ~~`plan dedupe` / `plan tag-write` 不实现：`E_NOT_IMPLEMENTED`（BL-005 后置）~~ → **v3.2.1 BL-005 已实现**；**PRD 正文已于 v3.2.2 回写为 v1.4**（§0 ② / B-06 / F-2 步骤 1 / §8 表第 6 行 / 变更记录） |

## BL-008 六态契约迁移（v3.3.0）as-built

> 状态（2027-01-01）：Step 1（core + CLI）与 Step 2（GUI）已提交并推送（`10cc222` / `371fe16` + `265d8f4`）；Step 3（CSV / HTML 总验收）已完成本地实施与总验收，**未提交、未推送、未发版**；`APP_VERSION` 仍 `3.2.2`。设计契约见 `docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md` v2（M-1~M-7），状态口径见 `docs/design/VERDICT_STATES.md` §7。核心目标是**双轨并存**：保留旧聚合 / 旧 CSV / 旧 HTML 兼容面，同时新增六态精确口径；两侧聚合 `true_side` / `fake_side` **仅对 `STATUS_DONE` 行成立**。

### 1. 协议与 core 共享定义（`core/verdicts.py`，Qt-free）

- `CLI_SCHEMA_VERSION`：`1.0` → **`1.1`**（`cli/protocol.py`）；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 未改。
- Step 1 新增：`VERDICT_GROUPS = ("true_side", "fake_side")`、`VERDICT_GROUP_KEYS`、`verdict_group_of(key)`（仅 `true_lossless` / `suspected_upscale` → `true_side`，仅 `fake_lossless` / `lossy_transcode` → `fake_side`；`error` / `drm` / `unknown` / 过渡态返回 `""`）、`verdict_group_counts(items)`（固定两键、同一行集派生、缺失按 0；旧 `verdict_counts` 键形与 extra / unknown 行为未改）。
- Step 2 新增：`VERDICT_SORT_KEYS` / `VERDICT_SORT_RANK` / `verdict_sort_rank`（共享稳定排序位次）、`verdict_matches_filter`（严格六态谓词：`true_lossless` / `suspected_upscale` / `fake_lossless` / `lossy_transcode` 及两侧聚合）、`VERDICT_GROUP_LABELS`、`VERDICT_KEY_FILTER_LABELS`（表格筛选项文案）。

### 2. CLI（Step 1，`--verdict-group` 与 `verdict_group_counts`）

- `cli/args.py`：`query` 与 `plan rename|organize|dedupe` 新增 `--verdict-group true_side|fake_side`；`report` / `export` / `plan tag-write` **没有**该参数。
- `query` / `plan`：filters 回显 `verdict_group`（未传为空串）；过滤走 `verdict_group_of`；`--verdict` 与 `--verdict-group` 同给 → `E_BAD_ARGS`（退出码 2），`error.details` 固定 `param="--verdict-group"`、`conflict_with="--verdict"`；`_write.item_matches_filters` / `load_items` 透传该形参，`plan dedupe` 与 `load_items` 共用谓词。
- `cli/commands/report.py::build_report_doc()`：新增 `verdict_group_counts`，与 `verdict_counts` 同一行集；可观察输出为 `report` 任意格式的 `envelope.data`、`report --out` JSON、`export --format json --out` 文件；`report --format md` / `html` 正文与 `export` stdout data / csv / html 文件不含。
- `capabilities.conventions` 新增 `verdict_groups`；旧输出快照只允许白名单差异（协议版本 1.1、`verdict_group` 能力与 filters 回显、`verdict_group_counts`、`--verdict-group` 参数声明）。
- 回归：`tests/test_bl008_step1.py` 61 项（含共享 golden fixture、旧输出白名单快照、PRD AC-P1-3 单值 `fake_lossless` 回归）；`test_ai_cli_phase2.py` / `test_ai_cli_phase2b.py` 纳入 Step 1 回归面。

### 3. GUI（Step 2，含 M-1 行为修正与 M-5 双卡消歧）

- 表格筛选（`widgets/result_table.py` / `result_model.py`）：聚合项文案改为「真无损侧（含疑似升频）」「假无损侧（含有损转码）」；新增 4 个精确项「严格真无损」「疑似升频」「假无损（狭义）」「有损转码」；第 4 列排序改用共享 `verdict_sort_rank`；`ResultProxyModel.set_verdict_filter` 精确过滤，与搜索交集；combo 宽度约束 + tooltip 防 1280 工具栏截断。
- 顶栏双卡（`widgets/summary_bar.py`，M-5）：标题「真无损」→「严格真无损」、「疑似假无损」→「假无损侧」；可见口径 label `口径：总曲目 = 严格真无损 + 疑似升频 + 假无损侧`（不藏在 tooltip），另补可访问说明 / tooltip；保留 4 张 StatCard 与旧行为。
- 导出范围（`app_controllers.py::_pick_scope`，M-1 行为修正）：统一按 `verdict_matches_filter` 判定，并补 4 个精确项；旧「仅真无损」的 `not is_fake` 谓词废弃——**旧选择集合并非完全不变**：旧 `not is_fake` 会混入 DRM / error / 未完成行，现严格 `true_lossless` **有意排除**这些行，登记为 GUI 行为修正（CSV / HTML 两类回归见 `test_bl008_step2.py`，发布说明登记）；其它 7 处调用签名与行为兼容。
- 自然语言过滤（`core/query_filters.py` / `core/ai_advisor.py` / `widgets/guide_dialog.py`）：normalize 带 `verdict_key`，`matches` 支持 `verdict_keys` 白名单交集；`_QUERY_SYSTEM` 补 `verdict_keys`，`parse_query_reply` 白名单清洗；旧 `is_fake` / `upscale_only` 兼容。

### 4. CSV 双模式（Step 3，M-6）

- `core/csv_exporter.py`：
  - 常量：`CSV_COLUMNS`（旧 17 列）；`CSV_VERDICT_COLUMNS = ['verdict_key', 'verdict_label', 'verdict_group']`；`CSV_SIX_COLUMNS = CSV_COLUMNS + CSV_VERDICT_COLUMNS`（20 列）；`CSV_VERDICT_MODE_LEGACY = 'legacy'` / `CSV_VERDICT_MODE_SIX = 'six'` / `CSV_VERDICT_MODES`；`CSV_VERDICT_MODE_LABELS = (('legacy', '旧版兼容（旧列＋旧行集合）'), ('six', '六态完整（追加 verdict_key / verdict_label / verdict_group）'))`。
  - `build_csv_rows(items, verdict_csv='legacy')`：`legacy` 逐字节等同旧 `export_csv`（旧 17 列 / 旧行集合 = `STATUS_DONE` + `STATUS_DRM`）；`six` 在旧 17 列后追加 3 列——`verdict_key = verdict_key(item)`（未知兜底 `unknown`）、`verdict_label = VERDICT_LABEL_BY_KEY.get(key, '未知')`、`verdict_group` 仅 `item.status == STATUS_DONE` 时取 `verdict_group_of(key)`（`true_side` / `fake_side`），否则空串；非 done 行（DRM / error）key / label 仍按 `verdict_key(item)` / 标签映射，group 空。
  - 行集合：CLI `six` = done + DRM（状态库无历史 error 行）；GUI `six` = done + DRM + 当前内存 error 行；`item_to_row` 新增 `STATUS_ERROR` 分支：旧 17 列空白模板，仅 `文件名`（`_esc_formula(stem)`，fallback 从 filepath / filename 取 stem）与 `完整路径 = filepath`，其余空串；DRM 分支保持原逻辑。
  - `build_csv_rows` / `export_csv(items, csv_path, verdict_csv='legacy')` 的 `_validate_mode` 拒绝非法模式；公式注入防护与 UTF-8 BOM 沿用。
- CLI（`cli/args.py` / `cli/commands/export.py`）：`--verdict-csv legacy|six` 默认 `legacy`；`parse_command` 跟踪显式传入（含 `--verdict-csv=` 等号形式与显式 `legacy`）；非 CSV 格式（json / md / html）显式传入 `legacy` 或 `six` 一律 `E_BAD_ARGS`（details：`param="--verdict-csv"`、`format`、`value`、`choices=["legacy","six"]`），且不写文件；省略时非 CSV 照常忽略；CSV six 透传 `_csv_text(items, verdict_csv='six')`；`export` stdout data 未加新字段。
- GUI（`app_controllers.py::on_export_csv`）：在「有 done 行」检查之后、`QFileDialog` 之前用 `QInputDialog.getItem(mw, "导出 CSV", "导出模式：", mode_labels, 0, False)`；默认第 0 项「旧版兼容（旧列＋旧行集合）」、不可编辑；取消直接 return 不写文件；按选项映射 `legacy` / `six` 调用 `export_csv(items, path, verdict_csv=...)`；其它导出函数与旧 7 处 `_pick_scope` 调用不受影响。

### 5. HTML 追加式六态区（Step 3，M-7）

- `core/html_report.py`：**旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row` 类、证据卡标题逻辑、`_CSS` 均保持不变**；新增 `_six_summary_section(items)`，在旧 `<div class="cards">...</div>` 之后、`<h2>明细</h2>` 之前插入（全部 inline style，不改 `_CSS`）：
  - `<section id="verdict-six-summary" data-section="verdict-six" style="margin:16px 0">`；
  - `<ul class="verdict-six-list">` 按 `VERDICT_KEYS` 固定序输出 6 个 `<li data-verdict="<key>" data-count="N">`（含 0）；
  - `<p class="muted">六态合计 N（不含过渡态与 unknown）</p>`；
  - 过渡态计数任一 >0 时输出 `<div class="verdict-transitional">` + `<ul class="verdict-transitional-list">`（每个 key 带 `data-transitional="<key>" data-count="N"`）；`other > 0` 时输出 `data-other-count` 段落。
- 明细每行 `<tr class="{旧 class}" data-verdict="<verdict_key>">`（旧 `fake-row` / `err-row` / 空类保留）；该新增同时适用于 GUI HTML 导出与 `export --format html`（`report --format html` 走 `report.render_html`，不在此路径）。
- 验收：`tests/test_bl008_step3.py` 断言旧 6 卡整块字符串不变、11 行 `data-verdict`、六态区计数 / 过渡态 pending=2 / `fake-row`=3 / `err-row`=5、证据卡标题含 `include_true_cards=True`、CLI export html 集成 12 个 `data-verdict`；`tests/bl008_snapshot_util.py::strip_step3_html_additions` 用于旧快照剥离批准新增后逐键比对；`tests/test_bl008_step1.py` export_csv 仍逐字节等于基线。

### 6. 兼容边界与回归面

- 不变：`--verdict` 精确语义、旧 `verdict_counts` 键形与 extra / unknown 行为、旧 CSV 默认输出、旧 `is_fake` / `upscale_only` 兼容、旧 HTML 6 卡 / `fake-row` / 证据卡标题、`render_markdown` / `render_html`（除协议版本行）、`core/analyzer.py`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.2.2`、README 的「当前正式发布版本 v3.2.2」口径。
- 有意变化：协议版本 1.1（`report` md / html 与 `export --format md` 的 `cli_schema_version` 行同步为 1.1）；新 `--verdict-group` / `verdict_group_counts` / `--verdict-csv` / `conventions.verdict_groups`；GUI 导出范围严格真无损排除 DRM / 未完成 / error（M-1）；CSV six 新列与 GUI 导出模式对话框；HTML 六态区与 `data-verdict`。
- 验证（2027-01-01 本地总验收）：`test_bl008_step1.py` 61/61、`test_bl008_step2.py` 55/55、`test_bl008_step3.py` 35/35、`test_ai_cli_frozen.py` 51/51、`test_ai_cli_protocol.py` 157/157、`phase1` 174/174、`phase2` 87/87、`phase2b` 86/86、`phase3` 374/374；`tests/run_all.py` **64 套件全绿**；`dev/audit_slots_dynamic.py` **60 入口无异常**；冻结包 `dist/SonicCheckCLI` 113 文件 / 51.3 MB（不带 ffmpeg / ffprobe，`version` 报 `app_version 3.2.2` / `cli_schema_version 1.1`）。

## BL-006 可选 LLM 建议层（v3.4.0）契约（Step 2 as-built）

> 状态（2027-01-01）：Step 1（core `ai_client` 兼容改造 + 新增 `core/ai_advise.py` + `tests/test_bl006_step1.py`）已通过顾问席只读复核并由所有者确认放行 Step 2；Step 2（CLI 接线 + PRD / 本文契约先行 + `tests/test_bl006_step2.py`）已完成并经顾问席独立复核通过，所有者确认放行 Step 3；Step 3（冻结包重打 + `tests/test_bl006_step3.py` + 全量门禁 + 文档回填）已完成本地总验收；随后所有者「批准执行」并选择**全套发版**，**v3.4.0 已发布（2027-01-01）**：发版提交 `fa0e806` + 附注 tag `v3.4.0`，GitHub Release `506624224`（asset `984506167`，204,904,453 bytes / SHA256 `A021CEDB…B0A6`）、AtomGit Release attach `525323`（`release_status=latest`）；`APP_VERSION = "3.4.0"`，`CLI_SCHEMA_VERSION = "1.2"`，`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变。

### 1. 协议与错误码

- `CLI_SCHEMA_VERSION = "1.2"`（`cli/protocol.py`）；`version` / `capabilities` / 所有 envelope 的 `schema_version` 与 `meta.cli_schema_version` 同步为 `1.2`。`advise` 输出 schema 仍 `cli.advise/1.0`，LLM 子对象 schema 为 `cli.advise.llm/1.0`。
- 错误码 29 个；LLM 相关 4 个（均退出码 21）：
  - `E_LLM_UNAVAILABLE` → `(21, false)`：预检（未配置 / 禁用 / 缺 key / 非法 URL / OpenAI + 锁定保险箱）与运行期 3xx + 非暂时 4xx（含 401/400）。
  - `E_LLM_BUDGET_EXCEEDED` → `(21, false)`：仅预检预算超限。
  - `E_LLM_TRANSIENT` → `(21, true)`：仅运行期超时 / 网络 / 408 / 425 / 429 / 5xx。
  - `E_LLM_RESPONSE_INVALID` → `(21, true)`：仅运行期解析 / schema 校验 / 0 条 / >5 条。
- 退出码 21 含义改为「可选 LLM 层预检不可用 / 预算超限（运行期失败不触发 21，走规则回退）」；`capabilities.commands[advise].exit_codes = [0,2,13,20,21]`。

### 2. CLI 参数与接线

- `cli/args.py`：`advise` 新增两个 command flag：`--llm`（默认 false）与 `--allow-network`（默认 false）；`COMMAND_BRIEFS["advise"]` 更新为默认纯规则 + 双 flag 可选 LLM；`capabilities` 从同一份参数表自动透出。
- `cli/commands/advise.py` 顺序：`validate_root` → `ctx.add_redact_root(root)` → 双 flag 组合校验 → （默认关闭直接走旧路径）→ 规则计算不变 → 启用时 skip 判定 → 只读配置 + 预检 + 预算 → 单次 `core.ai_advise.run_llm_advisory` → 组装。
  - 单 flag 错误 details 固定五键：只给 `--llm` → `{param:"--allow-network", requires:"--llm", missing:true, network_sent:false, credentials_read:false}`；只给 `--allow-network` → 对称 `{param:"--llm", requires:"--allow-network", missing:true, network_sent:false, credentials_read:false}`；均发生在 `connect_readonly()` 与 `core.ai_config.load()` 之前；非法目录 `E_PATH_*`（13）优先。
  - 默认关闭（无 flag）：`policy` 不增新键、`llm_advisory=null`、`notes` 三条旧文案不变、不调用 `core.ai_config.load()` / `key_status()` / `dpapi.decrypt()`、0 网络；规则数据与旧版逐字段一致。
  - 启用后 skip：`NO_DATA`（无库或 rows 为空）/ `NO_RULE_FINDINGS`（有行但过滤后 `summary.total==0`）；不调用 `core.ai_config.load()` / `key_status()` / `dpapi.decrypt()`、0 网络；`llm_advisory` 为 skipped 对象（无 `error` 键），`policy.llm_status="skipped"`、`llm_budget_limit=null`。
  - 预检强制 `chat(..., allow_redirects=False)` 单次调用；`vault_locked` 只在 OpenAI 兼容且 `cfg.api_key` 为空时判定（`key_status()` / 活动配置目录旁 `credential_vault.json`），Ollama 不受锁定保险箱影响。
  - 运行期失败：`ctx.warn` 追加固定安全文案「LLM 调用失败（<code>/<reason_code>，retryable=<true|false>），已回退到规则建议」；`data` / `warnings` 在 `--redact-paths` 下由 `cli.app` 统一脱敏（root 已在 `validate_root` 后登记，失败 `error.details` 同样可脱敏）。
  - 例行日志：`advise` 成功/启用日志只记状态、计数、`reason_code`、`budget_limit`；**不再输出 root 绝对路径**；不记请求体 / 响应体 / 异常全文 / cfg；`--out` / `meta.out` 保留实际路径为既有唯一例外。
  - 边界：CLI 在 `run_llm_advisory` 外再设 `except AIError` 安全网，任何原始 `AIError` 不逃逸到 `cli/app.py` 的未预期异常日志。

### 3. 载荷、响应与隔离

- 出站 user JSON 白名单聚合：`kind/schema/scope/rule_summary/rules/unverified_count`（其中 `scope` 为 `{min_severity,limit}` 过滤回显；上层 `build_messages` 参数名为 `filters`）；`rule_summary` 为 CLI 当前 `summary`（`total/returned/by_severity/by_rule`）；`rules[]` 仅当前 `policy.rule_ids` 中 `count>0` 的静态目录项（`rule_id/severity/title/count/suggested_action`，按 `RULE_ORDER`）；不序列化 `advisory[]` / rows / 路径 / 标签 / 证据，不依赖 `--redact-paths`。
- 响应严格解析复用 `core.ai_advise.parse_reply`：`suggestions` 1~5 条、id 连续 `llm_001…`、`related_rule_ids` 只保留出站 `count>0` 规则、`priority` 三值、`confidence` 缺失默认 0.5 / 非数值·bool·NaN·Infinity 拒绝 / 有限越界值 clamp 到 0~1、`summary/title/detail` 截断上限、`usage` 仅三键白名单或冲突时整体 `null`、`evidence_scope="aggregate_only"`。
- 隔离：`llm_advisory` 独立字段，不进入 `advisory[]`；规则 `advisory[]` / `summary` / `unverified[]` 在成功 / fallback / skipped 下与原规则模式一致；不改判定 / 评分 / 文件 / 配置 / 凭据。

### 4. capabilities 与安全声明

- `conventions.llm_advise`：写明默认关闭、双 flag、出站白名单、禁重定向、预检 / 预算 exit 21 与运行期 fallback exit 0 的失败分层、`E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID` 只在 `llm_advisory.error`、`E_LLM_UNAVAILABLE` 预检顶层 / 运行期子对象两处可用、HTTP 401 属运行期、凭据不入提示词 / 请求 JSON / 输出 / 日志、不承诺硬费用上限。
- `safety` 新增：`llm_opt_in_network: true`、`llm_never_writes: true`（`llm_never_writes_note`：「仅 LLM 层不新增写入；既有损坏库自愈不在本批修改」）、`llm_no_verdict_effect: true`。
- `error_codes` 含 4 个 LLM 码（29 总数）；`exit_codes[21]` 含义更新。

### 5. 只读相对基线与测试面（Step 2）

- 健康库：LLM 前后曲库全部文件（含 `.soniccheck`）与配置目录字节 / mtime 不变（`--out` 除外）；配置只调 `core.ai_config.load()`，不调 save / encrypt / portable；不写凭据 / 曲库 / 计划 / 音频。
- 损坏库：两个相同副本分别默认模式与 LLM 模式运行，比较运行后差异集合；LLM 模式不得产生默认模式之外的新增差异（既有 `_heal_corrupt_db` 自愈允许，本批不改）。
- 新增 `tests/test_bl006_step2.py` 覆盖任务书 §7 Step 2 第 1~13 项：默认零读取与 golden 一致、双闸单给 + 非法目录优先、预检失败（含 OpenAI / Ollama 锁定保险箱对照）、预算超限、OpenAI mock 成功与业务载荷递归白名单 + 唯一 canary + headers / raw body、Ollama 成功无 Authorization、运行期分类（超时 / 429 / 503 / 401 / 400 / **真实双 trap 302** / 非法 JSON / schema / >5 / 0 条）、泄漏（key / 原始响应体 / 根路径 / `--redact-paths` / 例行 stderr 无 root / 原始 AIError 不逃逸）、健康库只读、损坏库相对基线、空库 / 干净库 skip、capabilities 验收、五个旧 CLI 套件回归。
- 旧回归：`tests/test_ai_cli_protocol.py` 158/158、`tests/test_ai_cli_phase1.py` 174/174、`tests/test_ai_cli_phase2.py` 87/87、`tests/test_ai_cli_phase2b.py` 86/86、`tests/test_ai_cli_phase3.py` 374/374、`tests/test_bl008_step1.py` 61/61（仅协议版本期望 1.1→1.2 随 1.2 契约平移，未改逻辑）全绿；Step 1 core 四套件 109/37/57/49 全绿。Step 3 重打冻结包后，`tests/test_ai_cli_frozen.py` 仅将协议期望 1.1→1.2 后 **51/51** 通过，新增 `tests/test_bl006_step3.py` **26/26** 通过。

### 6. Step 3 总验收与 v3.4.0 发布（2027-01-01）

- 冻结包重打：按 `PyInstaller --noconfirm --clean SonicCheckCLI.spec`（Python 3.11.9 / PyInstaller 6.21.0）发版重打 `dist/SonicCheckCLI` 为 **113 文件 / 53,799,326 bytes（51.31 MB）**（覆盖 Step 3 本地包 53,799,325 bytes / 5,736,784 bytes 的旧构建），`SonicCheckCLI.exe` **5,736,785 bytes** / SHA256 `27342E4D0287A3D9D5A4230B9BA770E2C3D99424EECC015A8F67F1D3972DBF3F`，不带 ffmpeg / ffprobe；`SonicCheckCLI.exe version`（隔离配置目录）报 `app_version="3.4.0"` / `engine_version=1` / `schema_version=6` / `cli_schema_version="1.2"`。
- 冻结验收：新增 `tests/test_bl006_step3.py` **26/26**（只测冻结 exe：协议 1.2、版本 3.4.0、capabilities 18 命令 / 29 错误码 / 4 个 LLM 码 exit 21、`advise` 双 flag 默认 false、默认关闭旧契约 0 请求无 key；冻结包单 flag 两次均 exit 2 `E_BAD_ARGS` 0 请求；预检 disabled → exit 21 `E_LLM_UNAVAILABLE` / `LLM_DISABLED` 0 请求；预算超限 → exit 21 `E_LLM_BUDGET_EXCEEDED` / `BUDGET_EXCEEDED` / `within_limit=false` 0 请求；本地回环 mock 成功 + `--log-file` / `--out` / `--redact-paths` → exit 0、`llm_advisory.status="ok"`、2 条 suggestions 采纳、confidence 1.2 clamp 1.0、usage 仅三键、规则 advisory 与基线相等、单次 POST `/v1/chat/completions`、Authorization 带 key、出站原始 body 无 8 类 canary、user JSON 键严格白名单、rules 每项五键、stdout / stderr / `--out` / `--log-file` 无 key / raw / 根路径；HTTP 500 + 响应体含 key / 根路径 / file / tag / evidence / unverified / raw canary → exit 0、规则结果保留、`llm_advisory.status="fallback"`、error 精确 `{code:"E_LLM_TRANSIENT",reason_code:"HTTP_500",message:"LLM 服务暂时不可用（HTTP 500）",retryable:true}`、warnings 含 `retryable=true` 与 `规则`、四通道无 key / raw / 根路径、`llm_advisory.error` 与 warnings 无任何 canary、`--out` 成功 envelope、无 Traceback；无库 skip → exit 0 / `llm_advisory.status="skipped"` / `reason_code="NO_DATA"` / `policy.llm_status="skipped"` / 0 请求）。`tests/test_ai_cli_frozen.py` 协议期望 1.1→1.2 且版本期望升 3.4.0 后 **51/51** 通过（旧冻结冒烟、写命令 / BL-005 链路全过）。
- 全量门禁：`tests/run_all.py` **67 个测试套件全部通过** exit 0；`dev/audit_slots_dynamic.py` **60 用户入口全部无异常** exit 0。
- 一致性与发布：`PRD_v3.2.0_AI接入CLI.md` v1.6 与本文 Step 2 契约正文对照最终实现一致（PRD 零改动，契约正文无需改语义；`AI_CLI.md` 回填 Step 3 状态 / 冻结 / 验证数字与发布状态）。发版准备升 `APP_VERSION` / `_FALLBACK_APP_VERSION` 为 `3.4.0`，重打 GUI（290 文件 / 469,391,060 bytes，含 ffmpeg / ffprobe）与 CLI，组装 `dist/SonicCheck_v3.4.0_win64.zip`（**204,904,453 bytes**，SHA256 `A021CEDB43410177FD4133DE3ED2BA88CCD50FCBF1F0360D6EEAB2D9ED08B0A6`，403 文件 / 0 目录，`testzip()` None）；提交 `fa0e8065672f7213f5f1c653140152f6adf44607` + 附注 tag `v3.4.0`（对象 `f6c457f327c396a67e6f2d0ecea475c752f81416`）推 origin / GitHub；GitHub Actions `tests` run `53160657643` success、`build` run `53160685697` success，`v3.4.0-ci` 草稿 id `506626736` 保留；GitHub Release **`506624224`** 已 Publish（`published_at 2027-01-01T15:49:41Z`，Latest / Immutable；asset id `984506167`，state uploaded，size 204,904,453 bytes，digest 一致；直链 HEAD 200 / Content-Length 204904453 / `application/octet-stream`）；AtomGit / gitcode 镜像 `main` = `fa0e806`、tag `v3.4.0` 已同步；AtomGit Release `release_status=latest`、target `fa0e806`、attach id **`525323`**（type=attach，size 204,904,453 bytes，digest 一致；直链 HEAD 200 / Content-Length 204904453 / `application/zip`）。联网验证仅本地 mock / 回环，不代表真实外部 Provider 可用性。

## 改动指引

**加一个新命令（Phase 3 起）**

1. `cli/args.py`：`COMMAND_BRIEFS` 加摘要、`COMMAND_PARAMS` 加参数表（解析器与 `capabilities` 共用同一份）、`FORMAT_CHOICES` 加格式白名单、`IMPLEMENTED` / `COMMAND_PHASES` / `COMMAND_OUTPUT_SCHEMAS` 登记、从 `PLANNED` 移出；`capabilities.py` 的 `COMMAND_EXIT_CODES` 与 `_COMMAND_WRITES` 补退出码与写入面标记。
2. `cli/commands/<name>.py`：实现 `run_<name>(ctx, ns)` 返回 `data`；告警用 `ctx.warn()`；错误抛 `CliError(code, message, details)`；需要写 `--out` 文件时用 `write_text_atomic()` 并置 `ctx.handled_out` / `ctx.out_info`；命令自己写文件（如 report / 写命令）要在开头 `ctx.add_redact_root(root)` + `ctx.redact(doc)`（失败路径也要能脱敏）。
3. `cli/app.py`：`COMMANDS` 注册；如需事件流复用 `ctx.emit_event()`（自动按 `--redact-paths` 脱敏）；只读命令复用 `cli.library.connect_readonly()`，只读挂接 `LibraryDB` 用 `receipt_db()`（不要调 `open()/close()`）。
4. 写命令：只做参数解析与 envelope，**编排放 `core/write_ops.py`**（Qt-free、不 import `cli/`）；执行前按 `apply` 零写入顺序（设置 → 计划 → 确认 → 写锁 → 指纹）；错误走 `cli/commands/_write.py::to_cli_error()`；新错误码要 `cli/errors.py` 注册并同步 `capabilities`。
5. `tests/test_ai_cli_protocol.py` 补命令清单 / 退出码 / 错误码断言；新命令另立验收套件；写操作另立套件并同步 `capabilities.write_operations`。
6. 禁止 import `PyQt6` / `widgets` / `main_window` / `app_controllers` / `main`。

**改协议字段**：只增可选字段，不改语义；破坏性变更要升 `CLI_SCHEMA_VERSION` 大版本，并同步 `capabilities.conventions`。

**改 GUI 写入口**：先看 `core/write_ops.py` 与 [WRITE_SERVICE.md](WRITE_SERVICE.md) §13（五处入口口径 / `_GuiWriteLock` / 三条有意差异）、§14（v3.2.1 三入口口径 / `batch_kind` / `draft["root"]` 坑）与 §15（v3.2.2 三入口补锁 / restore_map 清理）；改完必跑 `python dev/audit_slots_dynamic.py` 与 `tests/test_gui_write_ops.py`、`tests/test_slot_refs.py`（`_GuiWriteLock` 已登记进 `LOCAL_FILES['app_controllers.py']`）。

## 验证方式

```powershell
$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'
$py = 'C:\Program Files\Python311\python.exe'

# 协议契约（158 项）：import 审计、envelope、十八命令清单、planned 清空、subcommands（plan 四子命令 / planned_subcommands 空）、错误码（29）/退出码、写命令面、通道隔离、doctor 只读、BL-006 协议 1.2 / advise 退出码 21
& $py tests\test_ai_cli_protocol.py

# Phase 1 验收（174 项）：scan、缓存/--fresh、失败分级 3/4/6、query 过滤排序分页、report json/md/html、
# --out 原子写与失败不写盘、jsonl 事件流、Q8 兄弟 ffmpeg 候选、Q10 缺 ffmpeg、Q11 Ctrl+C 落库
& $py tests\test_ai_cli_phase1.py

# Phase 2 验收（87 项）：duplicates 证据与已决过滤、receipts 批次/明细/可撤销状态、advise 规则与排序、
# 干净库 advisory=[] 与 unverified、--redact-paths（data / report 正文 / jsonl）、EX-13/14、只读零修改
& $py tests\test_ai_cli_phase2.py

# Phase 2B 验收（87 项）：verify 一致/不一致/截断/清单错误，sentinel dry-run 零写入/--write/快照，export 四格式/原子写/空库/脱敏
& $py tests\test_ai_cli_phase2b.py

# Phase 3 验收（374 项，含 v3.2.1 t_bl005_dedupe / t_bl005_tag_write 与 v3.2.2 undo dedupe 清 restore_map 断言）：AC-P3-1~20 命令面侧逐条、零写入断言、错误码矩阵、--redact-paths 成功/失败路径、
# undo --dry-run 与 --entry、安全模式全链路、E_PARTIAL_FAILED(6)、并发（持锁 14 / 两进程竞争）；dedupe 空计划/已决跳过/范围只筛候选/安全模式 12；
# tag-write --edits-json 省略保持/"" 清空/无变化 skipped/未知字段 2/.. 逃逸 13/清单不存在 13/安全模式 12
& $py tests\test_ai_cli_phase3.py

# 服务层与配套单测：write_ops 136 项（含 J 节 Step 5 + K 节 v3.2.1 K11f–K11h v3.2.2）/ settings_reader 46 / wlock 32 / plan_store 82 / gui_write_ops 90（v3.2.1 扩 + v3.2.2 L 节）
& $py tests\test_write_ops_core.py
& $py tests\test_settings_reader.py
& $py tests\test_wlock.py
& $py tests\test_plan_store.py
& $py tests\test_gui_write_ops.py

# BL-008 v3.3.0：core + CLI + GUI + CSV / HTML 总验收（Step 1 61 项、Step 2 55 项、Step 3 35 项）
& $py tests\test_bl008_step1.py
& $py tests\test_bl008_step2.py
& $py tests\test_bl008_step3.py

# BL-006 v3.4.0 Step 1 core + Step 2 CLI + Step 3 冻结验收（Step 2 含 mock HTTP / 双 trap / 脱敏 / 只读相对基线；Step 3 只测冻结 exe）
& $py tests\test_bl006_step1.py
& $py tests\test_bl006_step2.py
& $py tests\test_bl006_step3.py

# 冻结包（Step 3 已重打为协议 1.2 + `--verdict-group` / `--verdict-csv` + `--llm` / `--allow-network`）：exe 不存在时 SKIP、退出码 0
& $py -m PyInstaller --noconfirm --clean SonicCheckCLI.spec
& $py tests\test_ai_cli_frozen.py
& $py tests\test_bl006_step3.py

# 全量门禁（67 套件）
& $py tests\run_all.py

# 手动
& $py -m cli capabilities
& $py -m cli doctor --dir D:\Music
& $py -m cli scan D:\Music --seconds 5 --format json
& $py -m cli scan D:\Music --format jsonl
& $py -m cli query D:\Music --verdict fake_lossless --sort score_asc --limit 20
& $py -m cli query D:\Music --mark drm_protected
& $py -m cli report D:\Music --format md --out report.md --include-rows
& $py -m cli report D:\Music --format html --out report.html
& $py -m cli duplicates D:\Music --limit 20 --include-ignored
& $py -m cli receipts D:\Music --limit 20
& $py -m cli receipts D:\Music --batch-id 3
& $py -m cli advise D:\Music --min-severity medium --redact-paths
& $py -m cli advise D:\Music --llm --allow-network   # 可选 LLM 建议层（仅显式双 flag；需已配置 Provider）
& $py -m cli verify E:\Transfer --manifest manifest.json
& $py -m cli sentinel D:\Music                    # dry-run 只读
& $py -m cli sentinel D:\Music --write            # 写新歌标记 + 哨兵快照
& $py -m cli export D:\Music --format csv --out result.csv
& $py -m cli export D:\Music --format html --out result.html
& $py -m cli export D:\Music --out result.json
& $py -m cli export D:\Music --format md --out result.md --redact-paths
& $py -m cli plan rename D:\Music --policy quality --ttl-minutes 1440
& $py -m cli plans D:\Music --all
& $py -m cli show-plan D:\Music <plan_id>
& $py -m cli apply D:\Music <plan_id>            # 缺 --confirm → 11，零写入
& $py -m cli apply D:\Music <plan_id> --confirm --expect-digest <plan_digest>
& $py -m cli undo D:\Music <batch_id> --dry-run
& $py -m cli undo D:\Music <batch_id> --confirm
& $py -m cli plan organize D:\Music --template "{artist}/{album}/{track2}{title}"
& $py -m cli cancel-plan D:\Music <plan_id>
& $py -m cli plan dedupe D:\Music --ttl-minutes 60            # 与 duplicates 同源；已决组跳过；无候选 → 空计划 exit 0 + warning
& $py -m cli plan tag-write D:\Music --edits-json edits.json  # edits.json：{"Album A/01.flac": {"title": "新歌名"}}
& $py -m cli show-plan D:\Music <plan_id>                     # tag-write 计划 params.edits 显示改动字段
& $py -m cli apply D:\Music <plan_id> --confirm               # dedupe → _待清除/；tag-write → 先备份再原地改写
```

已验证（历史节点：2027-01-01 v3.3.0 BL-008 Step 3 本地总验收；随后已随 v3.3.0 发布，正式发布数字见上文 BL-008 段；历史 v3.2.2 数字见下一段保留不变）：`tests/test_bl008_step1.py` 61/61；`tests/test_bl008_step2.py` 55/55；`tests/test_bl008_step3.py` 35/35；`tests/test_ai_cli_frozen.py` **51/51**（`dist/SonicCheckCLI/` 已按所有者安排在 Step 3 总验收重打，**113 文件 / 51.3 MB**、不带 ffmpeg，`version` 报 `app_version 3.2.2` / `cli_schema_version 1.1`）；`test_ai_cli_protocol.py` 157/157；`test_ai_cli_phase1.py` 174/174；`test_ai_cli_phase2.py` 87/87；`test_ai_cli_phase2b.py` 86/86；`test_ai_cli_phase3.py` 374/374；`tests/run_all.py` **64 套件全绿** exit 0；`dev/audit_slots_dynamic.py` 60 入口无异常；本地验收时 `APP_VERSION` 仍 `3.2.2`；发版后 `APP_VERSION = "3.3.0"`，`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动。

已验证（2027-01-01，v3.4.0 BL-006 发版验收；已发布）：`tests/test_bl006_step1.py` **109/109**、`tests/test_bl006_step2.py` **118/118**、`tests/test_bl006_step3.py` **26/26**（冻结 exe 实测）、`tests/test_ai_cli_frozen.py` **51/51**（协议期望 1.2）；`dist/SonicCheckCLI/` 已重打为 **113 文件 / 53,799,326 bytes（51.31 MB）**、`SonicCheckCLI.exe` 5,736,785 bytes（SHA256 `27342E4D0287A3D9D5A4230B9BA770E2C3D99424EECC015A8F67F1D3972DBF3F`）、不带 ffmpeg / ffprobe，`version` 报 `app_version=3.4.0` / `engine_version 1` / `schema_version 6` / `cli_schema_version 1.2`；`tests/run_all.py` **67 套件全绿** exit 0；`dev/audit_slots_dynamic.py` **60 入口无异常** exit 0；PRD v1.6 与本文契约对照实现一致（PRD 零改动）；`APP_VERSION = "3.4.0"`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动；发版提交 `fa0e806` + 附注 tag `v3.4.0`，GitHub Release `506624224`（asset `984506167`）、AtomGit Release attach `525323`（release_status=latest）。

（历史）已验证（2026-12-29，v3.2.2 Step 3 实测）：协议套件 157/157；Phase 1 套件 174/174；Phase 2 套件 87/87；Phase 2B 套件 87/87；Phase 3 套件 374/374；冻结套件 49/49（`dist/SonicCheckCLI/` 仍是 v3.2.1 Step 5 重打的 **51.3MB / 113 文件**，不带 ffmpeg，`version` 报 `app_version 3.2.0`；v3.2.2 未重打包）；`tests/test_write_ops_core.py` 136/136；`tests/test_settings_reader.py` 46/46；`tests/test_wlock.py` 32/32；`tests/test_plan_store.py` 82/82；`tests/test_gui_write_ops.py` 90/90；`tests/run_all.py` **61 套件全绿** exit 0；`dev/audit_slots_dynamic.py` 60 入口无异常；`APP_VERSION=3.2.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动。