# SonicCheck AI CLI（v3.2.0 Phase 0 + Phase 1 + Phase 2 + Phase 2B as-built）

> 一句话：给 AI 助手用的机器优先命令行入口——**stdout 只有 JSON（`scan` 可切 JSONL 事件流）、
> 失败必结构化、默认只读**。Phase 0 定死协议骨架与 `capabilities` / `version` / `doctor`；
> Phase 1 落地只读三件套 `scan` / `query` / `report` 与 Q8~Q11 三处拍板改动（CLI 不带 ffmpeg、
> `E_PARTIAL_FAILED`=6、`E_INTERRUPTED`=130）；Phase 2 补齐只读查询面 `duplicates` / `receipts` /
> `advise`（纯规则建议，不接 LLM）与全局 `--redact-paths`；Phase 2B 补齐只读余项 `verify`（拿传输清单校验目标介质）
> / `sentinel`（新歌哨兵，默认 dry-run） / `export`（csv / html / md / json 统一导出），`PLANNED` 清到只剩 Phase 3 六个写命令。

状态（2026-12-27）：Phase 0 + Phase 1 + Phase 2 + Phase 2B 已完工并本地提交（未推送、未发版）。
验收：`tests/test_ai_cli_protocol.py` 136 项、`tests/test_ai_cli_phase1.py` 174 项、
`tests/test_ai_cli_phase2.py` 87 项、`tests/test_ai_cli_phase2b.py` 86 项、`tests/test_ai_cli_frozen.py` 29 项全过；全量门禁 55 套件全绿。
`APP_VERSION` 仍 `3.1.0`，`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变，`core/analyzer.py` 零改动。

## 目标与非目标

**目标（已完成）**

- 让 AI 不依赖 GUI 自动化即可：发现能力（`capabilities`）→ 拿版本（`version`）→ 体检环境（`doctor`）
  → 只读扫描曲库（`scan`，写状态库分析缓存）→ 过滤 / 排序 / 分页查结果（`query`）→ 出报告（`report`，json / md / html）
  → 查重（`duplicates`）→ 查回执（`receipts`）→ 拿带证据的规则建议（`advise`）
  → 传输校验（`verify`）→ 哨兵检查新歌（`sentinel`）→ 导出结果文件（`export`）；需要把输出交给外部模型时加 `--redact-paths`。
- 输出通道、envelope、错误码、退出码一次定死；后续阶段只增命令、不改协议。
- 契约可回归：协议套件 + Phase 1 / Phase 2 / Phase 2B 验收套件 + 冻结包冒烟套件。

**非目标（本期不做）**

- 不做 `plan` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`（仍 `E_NOT_IMPLEMENTED`，`PLANNED` 6 个，属 Phase 3）；
  `export` 只导扫描结果，不接回执 / 变更报告导出（仍只由 GUI 用）。
- 不做任何业务文件写操作（重命名 / 移动 / 删除）；不接 LLM（`llm_advisory` 恒为 `null`，不读凭据、不联网）；不做 MCP；不做遥测。
- 不改 GUI、不改旧 CLI（`main.py --scan / --export-manifest / --verify / --sentinel` 原样保留）。
- 不动 `core/analyzer.py`（判定与评分口径冻结）。

## 数据结构 / 接口

### 目录与职责

| 文件 | 职责 |
|---|---|
| `cli/__init__.py` | 包说明与约束（禁止 import Qt 的清单写在 docstring） |
| `cli/__main__.py` | `python -m cli` 入口（等价 `cli_main.py`） |
| `cli/app.py` | 命令注册表 `COMMANDS`（12 个）、`Context`（含 `event_sink` / `handled_out` / `out_info` / `redact_roots` / `add_redact_root()` / `redact_enabled` / `redact()`）、`main()`、`_run()`、`_emit()`、`_fail()` |
| `cli/args.py` | `PROG="soniccheck-cli"`、全局参数（含 `--redact-paths`）、`COMMAND_BRIEFS` / `COMMAND_PARAMS` / `PLANNED`（6 个，全为 Phase 3）/ `FORMAT_CHOICES` / `MARK_KINDS`、`split_argv()`（只扫子命令之前的 token）、`parse_command()`（命令解析器同时接受共享全局选项，后写覆盖先写）、`help_text()` |
| `cli/protocol.py` | `CLI_SCHEMA_VERSION="1.0"`、`build_envelope()`、`dumps()`、`jsonl_line()`、`write_stdout()`、`write_text_atomic()`（同目录临时文件 + `os.replace` + fsync，失败转 `E_PATH_NOT_WRITABLE`）、`write_out_file()`、`render_text()`（dict 列表显示「N 条」）、**`redact_paths(obj, roots)`（Phase 2：根路径替换为 `<ROOT>`，大小写不敏感 + 正/反斜杠变体 + 最长优先）** |
| `cli/errors.py` | `ERROR_SPECS`（25 个错误码 → 退出码 / retryable / 说明，含 `E_PARTIAL_FAILED`=6、`E_BATCH_NOT_FOUND`=10、`E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13）、`EXIT_CODE_MEANINGS`、`CliError`、`error_catalog()`、`exit_code_table()` |
| `cli/runtime.py` | `Runtime`（`meta()` 六项）、`resolve_app_version()`、`configure_logging()` |
| `cli/library.py` | `validate_root()`（与 doctor 同口径的 13 类路径错误）、`connect_readonly()`（只读打开状态库：无库 → warn；`-wal` 有字节 → `mode=ro`；否则 `immutable=1`；坏库 → 调 `LibraryDB.open()` 自愈隔离重建并 warn）、`fetch_track_rows()`、`fetch_marks()`、`db_last_checked()`、`drm_rows_on_disk()`（从磁盘补齐 DRM 行并挂状态库标记）；**Phase 2 追加**：`fetch_dup_rows()`（tracks 全列含声纹 / 哈希缓存，不取 spectrum）、`fetch_duplicate_decisions()` / `is_decided_state()`（duplicate 标记决定状态）、`count_batches()`、`receipt_db()`（只读连接挂接到 `LibraryDB`，不 open / close / checkpoint）；**Phase 2B 追加**：`fetch_export_rows()`（tracks 全列含 `spectrum`，`bytes` 化，供 `export` 的 CSV / HTML 重建用，仍只读） |
| `cli/rows.py` | 行口径转换 `item_from_analysis()` / `item_from_drm()` / `row_from_item()` / `row_from_db_row()`、`count_rows_by_verdict()` |
| `cli/dupdetect.py` | **Phase 2 新增**：库内重复组只读发现 `discover_duplicates(root, conn)`——复用 `core.deduper.find_duplicate_groups`；声纹 / 全文件哈希只读状态库已缓存且当前文件 stat 仍匹配的值（不现场采集、不写库）；每组证据 `evidence[]`（`tag` / `filename_signature` / `content_signature` / `fingerprint` / `content_hash`），无证据的组不输出；`decision_state` / `decided` 来自 duplicate 标记；成员行为标准 23 字段 + `role`（keep / candidate） |
| `cli/commands/capabilities.py` | `run_capabilities()`（含 `writes_state_db`、`phase`、`output_schema`、`exit_codes`、`conventions.redact_paths`）、`run_version()`、`COMMAND_EXIT_CODES`（12 命令）、`writes_state_db` = `scan` / `sentinel` |
| `cli/commands/doctor.py` | `run_doctor()` 与九类检查项（路径校验委托 `cli.library.validate_root`） |
| `cli/commands/scan.py` | `run_scan()`：前置 ffmpeg 检查、并发分析、缓存复用、批次记录、进度事件、失败分级、Ctrl+C 收尾 |
| `cli/commands/query.py` | `run_query()`：读状态库 + 磁盘 DRM 补齐 → 过滤 / 排序 / 分页 |
| `cli/commands/report.py` | `run_report()`：`collect_report_rows(root, ctx)`（只读读库 + 磁盘 DRM 补齐，与 `export` 同口径）+ `build_report_doc()` 纯函数 + `render_markdown()` / `render_html()` + 原子写 `--out`；`--redact-paths` 时写文件前先脱敏 `doc` |
| `cli/commands/duplicates.py` | **Phase 2 新增**：`run_duplicates()`——只读列重复组，`--min-score` / `--limit` / `--include-ignored`，默认隐藏已决组 |
| `cli/commands/receipts.py` | **Phase 2 新增**：`run_receipts()`——复用 `core.receipts.receipt_detail / list_receipt_batches`，列表 / `--batch-id` 明细，批次不存在 `E_BATCH_NOT_FOUND`（10） |
| `cli/commands/advise.py` | **Phase 2 新增**：`run_advise()`——纯规则建议（`RULES` 7 条，`--min-severity` / `--limit`，`unverified[]`，`llm_advisory` 恒 `null`） |
| `cli/commands/verify.py` | **Phase 2B 新增**：`run_verify()`——`read_manifest` + `verifier.verify` 只读比对目标介质；不一致抛 `E_VERIFY_MISMATCH`（5），详情（与成功同结构）放 `error.details`；`--limit` 按类截断 |
| `cli/commands/sentinel.py` | **Phase 2B 新增**：`run_sentinel_cli()`——默认 dry-run（`connect_readonly` + `receipt_db` 只读挂接传给 `core.sentinel.run_sentinel(db=…, dry_run=True)`）；`--write` 才写「新歌」marks 与哨兵快照 |
| `cli/commands/export.py` | **Phase 2B 新增**：`run_export()`——csv（`CSV_COLUMNS` + `item_to_row`）/ html（`core.html_report.export_html_report` + 同目录临时文件 + `write_text_atomic`）/ md / json（`build_report_doc(..., include_rows=True)`）；`--out` 必填、原子写、`meta.out` 三元组 |
| `cli_main.py` | 独立 console 入口（冻结打包用） |
| `SonicCheckCLI.spec` | PyInstaller spec：`console=True`、onedir、`excludes=['tests']`、**不带 ffmpeg**（Q8）、`upx=False`；属本地打包脚本不入库（`.gitignore` 含 `*.spec`） |
| `core/ffmpeg_locator.py` | 追加 `_sibling_gui_dirs()` 与 `candidate_paths()`（Q8：内置目录 → 同包 GUI 目录 `<包根>/_internal/resources/ffmpeg/` 与 `<包根>/SonicCheck/resources/ffmpeg/` → `_MEIPASS` → PATH） |

### envelope（`schema_version = "1.0"`）

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | CLI 协议版本，与 `APP_VERSION` 解耦；同大版本只增可选字段 |
| `ok` | bool | 失败恒为 `false` 且 `error` 非空 |
| `command` | string | 本次命令名；解析阶段就失败时为 `"cli"` |
| `data` | object / null | 成功时的结果；失败恒为 `null` |
| `warnings` | string[] | 成功也可能非空（如「状态库不存在」「配置目录尚不存在」「已隔离重建为空库」） |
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
| `--format` | `json` | 按命令白名单（`FORMAT_CHOICES`）：默认命令 / `capabilities` / `query` / `duplicates` / `receipts` / `advise` 为 `json|text`；`scan` 为 `json|text|jsonl`；`report` 为 `json|md|html`（`md`/`html` 必须配 `--out`，否则 `E_BAD_ARGS`）；`export` 为 `csv|html|md|json`（`--out` 必填，否则 `E_BAD_ARGS`；`csv`/`html`/`md`/`json` 都写文件，stdout 仍是 envelope JSON） |
| `--pretty` | 关 | 只影响缩进（json / jsonl 的 result 行之外） |
| `--out <path>` | 空 | **成功时**写文件：普通命令写完整 envelope JSON；`report --format md/html` 写报告正文、`report --format json --out` 写报告文档 JSON（此时 `envelope.data` 仍内联同一份文档）；`export` 的四种格式都由命令自己原子写 `--out` 并回填 `meta.out`（`data` 里不含路径）；均回填 `meta.out`。**失败时一律不写 `--out`**（避免把 error envelope 覆盖进 `report.md`，也避免 `--out` 不可写时二次抛错） |
| `--log-file <path>` | 空 | 诊断日志额外落文件（DEBUG 级） |
| `--quiet` | 关 | 抑制 stderr 的 INFO / 进度，**不抑制 ERROR**；envelope 的 `warnings` 不受影响 |
| `--redact-paths` | 关 | **Phase 2**：输出中的曲库根路径替换为 `<ROOT>`——覆盖 `envelope.data`、`warnings`、`error.details`、`report` 正文（json / md / html 落盘文件同样脱敏）、`export` 落盘正文（csv / html / md / json）、`scan --format jsonl` 事件；`data.root` 变 `<ROOT>`，成员 / 保留项 / 状态库路径前缀一并替换；`meta.out.path` 保留实际路径以便定位文件；默认不脱敏 |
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
| `report <dir>` | 1 | ✅ | ❌ | ❌（`--out` 只写用户指定报告文件） | `cli.report/1.0`（报告文档另有 `report:"soniccheck.report/1.0"`） |
| `duplicates <dir>` | 2 | ✅ | ❌ | ❌ | `cli.duplicates/1.0` |
| `receipts <dir>` | 2 | ✅ | ❌ | ❌ | `cli.receipts/1.0` |
| `advise <dir>` | 2 | ✅ | ❌ | ❌ | `cli.advise/1.0` |
| `verify <dir> --manifest <p>` | 2 | ✅（目标目录零修改） | ❌ | ❌ | `cli.verify/1.0` |
| `sentinel <dir>` | 2 | ✅（默认 dry-run；`--write` 写状态库） | ❌（音频零改动） | 仅 `--write`：新歌 marks + 哨兵快照 | `cli.sentinel/1.0` |
| `export <dir> --out <p>` | 2 | ✅ | ❌（`--out` 只写用户指定导出文件） | ❌ | `cli.export/1.0` |

`capabilities.data` 关键键：`commands`（12 项；每项含 `name` / `phase` / `params`（含 `min`/`max`/`choices`/`default`/`positional`）/ `output_schema` / `read_only` / `writes` / `writes_state_db` / `exit_codes`）、`planned`（6 个，全为 Phase 3：`plan` `plans` `show-plan` `apply` `undo` `cancel-plan`；只读命令已全部移出）、`global_params`、`exit_codes`、`error_codes`、`write_operations`、`safety`、`conventions`（含 `state_db` / `exit_codes` / `redact_paths` 说明）、`platform`。`duplicates` / `receipts` / `advise` 的 `exit_codes` 分别为 `[0,2,13,20]` / `[0,2,10,13,20]` / `[0,2,13,20]`；`verify` / `sentinel` / `export` 分别为 `[0,2,5,13,20]` / `[0,2,13,20]` / `[0,2,3,13,20]`。`writes_state_db` 仅 `scan` 与 `sentinel`（后者只 `--write`）。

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

**`query <dir>`**（参数：位置 `dir`；`--verdict` 可重复 / 逗号分隔（六态机器键）；`--min-score` / `--max-score`（0..100，无评分行被排除，min>max → `E_BAD_ARGS`）；`--mark <kind>`（`fake_lossless/upscale/low_score/duplicate/new_song/drm_protected`）；`--search <子串>`（rel_path + name，大小写不敏感）；`--sort path|name|score_desc|score_asc`（无评分排最后）；`--limit 1..10000` 默认 100；`--offset 0..1e9`）

- `data = {root, filters:{verdict, min_score, max_score, mark, search}, sort, limit, offset, has_db, total_tracks, matched, returned, next_offset, verdict_counts（过滤后、翻页前的六态计数）, rows}`；
- 未扫描目录（无状态库）→ 退出码 0、`has_db:false`、计数全 0、`rows:[]` + warning（提示先 `scan`）；不创建任何文件；
- 状态库存在但 0 条 tracks → warning；损坏库 → 只读自愈（隔离为 `library.db.corrupt-<ts>` + 重建空库 + warning）、退出码 0；
- DRM 文件不入状态库，`query` / `report` 每次从磁盘只读补齐（只查扩展名 / 容器盒子，不解码），并挂上状态库中的标记，保证 `verdict_counts.drm` / `--mark drm_protected` 与 GUI 同口径。

**`report <dir>`**（参数：位置 `dir`；`--format json|md|html` 默认 json；`--out <path>`（md/html 必填）；`--include-rows`；`--top 0..1000` 默认 10）

报告文档 `doc` 字段：`report:"soniccheck.report/1.0"`、`generated_at`（带时区）、`scope:{root, total, include_rows, top}`、`params:{format, include_rows, top, highlight_order}`、`versions:{app_version, engine_version, schema_version, cli_schema_version}`、`evidence:{source, db_path, has_db, db_schema_version, engine_version, verdict_source, coverage, last_checked}`、`verdict_counts`、`summary:{total, by_verdict, bad_like, tracks_with_marks, marks_pending}`、`highlights`（优先级 `fake_lossless > lossy_transcode > suspected_upscale > error > drm`，同级评分升序、路径升序，前 `top` 条；`top=0` 为空）、`failed`、`drm`、`marks:{by_kind, by_status}`、`rows`（仅 `--include-rows`）、`warnings`、`notes`。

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
- `batches[] = {batch_id, kind, kind_label, started, finished, is_finished, summary, entry_count, undoable_count, undone_count, reversible, undo_hint}`；`reversible = undoable_count > 0`，可撤销时 `undo_hint` 提示「undo <batch_id>（撤销写命令属 Phase 3；本命令只读）」；
- 明细模式 `data = {..., mode:"detail", batch_id, batch:{…批次摘要同列表项, entries[]}}`；`entries[] = {source("journal"|"decision"), entry_id, action, label, target, ok, reversible, undone, undoable, reason}`，`undoable = ok and reversible and not undone`；安全模式复制类条目 `reversible=false` 如实输出；
- `--batch-id` 不存在（含未扫描库）→ `E_BATCH_NOT_FOUND`（退出码 10，`details = {batch_id, has_db, hint}`）；列表模式未扫描库 → 退出码 0、`has_db:false`、`batches:[]` + warning；
- 实现只读挂接 `LibraryDB`（只设置 `_conn`，不调 `open()/close()`、不 checkpoint、不写库；读完直接关连接）；复用 `core.receipts.receipt_detail / list_receipt_batches`。

**`advise <dir>`**（Phase 2，只读、纯规则；参数：位置 `dir`；`--min-severity high|medium|low` 默认 low；`--limit 1..1000` 默认 100）

- `data = {schema:"cli.advise/1.0", root, generated_at, filters:{min_severity, limit}, policy:{low_score_threshold:60.0, rule_ids[7], llm_enabled:false}, has_db, summary:{total, returned, by_severity:{high,medium,low}, by_rule}, advisory[], llm_advisory:null, unverified[], notes[]}`；
- `advisory[] = {id:"adv_001", rule_id, severity, subject, title, evidence[], suggested_action, confidence, source:"rule"}`；`id` 在 `--min-severity` 过滤后按排序编号；排序：severity（high>medium>low）→ 规则表顺序 → 评分升序（null 最后）→ 路径；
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

- 没有证据不出建议 → 干净库 `advisory:[]`；`llm_advisory` 恒 `null`（不读凭据、不联网）；数据不足行（`insufficient=true`）进 `unverified[] = {rel_path, reason}`，不为它生成低分建议；未扫描目录 → 退出码 0、`has_db:false`、`advisory:[]` + warning。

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

**`export <dir> --out <path>`**（Phase 2B，只读；参数：位置 `dir`；`--format csv|html|md|json` 默认 `json`（全局 `--format`，白名单 `FORMAT_CHOICES["export"]`）；`--out <path>` 必填）

- 数据源与 `report` 同一行口径：状态库 `tracks` 只读（`fetch_export_rows` 全列含 `spectrum`）+ 磁盘 DRM 行（`drm_rows_on_disk`）；行集合 = 6 条 tracks + 1 DRM 等全部已扫描结果；空库 / 未扫描且无 DRM → `E_NOTHING_TO_EXPORT`（退出码 3，`details={root, has_db, format, hint}`），不写 / 不覆盖 `--out`；
- `--out` 必填（缺失→`E_BAD_ARGS` 2，`param="--out"`）；四格式都**原子写**（`write_text_atomic`；HTML 先写 `--out` 同目录临时文件再重写目标、`finally` 清理临时文件）；父目录不存在 / 不可写 → `E_PATH_NOT_WRITABLE`（13）；成功时 `meta.out={path, size, sha256}` 与文件一致，`data` 不含产物路径；stdout 仍是 envelope JSON（`--format text` 不支持，→ `E_BAD_ARGS`）；
- 四种格式：
  - `csv`：`CSV_COLUMNS` 17 列 + `item_to_row`（与旧 `export_csv` 同列口径、公式注入防护、UTF-8 BOM）；行 = 状态库行（`item_from_cache` 重建）+ DRM 行（`item_from_drm`）；`rows_exported` = 写入行数（含 DRM）；
  - `html`：`core.html_report.export_html_report(items, str(root), tmp)`（六态汇总卡 + 明细表 + 假无损证据卡 + 内联 SVG 频谱 + DRM 提示，无脚本无外链）；`rows_exported` = 其返回的明细行数；HTML 内「扫描目录」默认为实际根路径（`--redact-paths` 时替换为 `<ROOT>`）；
  - `md`：`build_report_doc(..., fmt="md", include_rows=True)` + `render_markdown()`（全量明细）；
  - `json`（默认）：`build_report_doc(..., fmt="json", include_rows=True)` 的缩进 JSON（`report:"soniccheck.report/1.0"`，`rows` 全量，与 `report --format json --include-rows --out` 同构）；
- `data = {schema:"cli.export/1.0", root, format, rows_exported, has_db, verdict_counts, scope:{include_rows:true, top:10}, notes[]}`；
- `--redact-paths`：落盘正文（CSV 完整路径列 / HTML 扫描目录与正文里的根路径 / MD·JSON 的 root·path）同样脱敏为 `<ROOT>`，`meta.out.path` 保留实际路径；失败时 `details.root` 与 warning 同样脱敏（`run_export` 在 `validate_root` 后立即 `ctx.add_redact_root(root)`）。

### 错误码与退出码

| 退出码 | 含义 | 实际抛出 |
|---:|---|---|
| 0 | 成功 | — |
| 2 | 参数错误 / 已规划未实现 | `E_BAD_ARGS`、`E_NOT_IMPLEMENTED` |
| 3 | 目录中没有音频 / 没有可导出结果 | `E_NO_AUDIO`、`E_NOTHING_TO_EXPORT`（Phase 2B，`export` 空库 / 未扫描） |
| 4 | 全部分析失败 | `E_ALL_FAILED` |
| 5 | 传输校验不一致 | `E_VERIFY_MISMATCH`（Phase 2B 落地：`verify` 不一致，结构化差异在 `error.details`） |
| 6 | 部分失败 | `E_PARTIAL_FAILED`（`scan` 部分文件分析失败；`apply` 中途单条失败属 Phase 3）；`ok:false`、`data:null`，明细在 `error.details` |
| 10 | 计划 / 回执批次不存在、已过期或已取消 | `receipts --batch-id` 的 `E_BATCH_NOT_FOUND`（Phase 2 已落地）；Phase 3 `E_PLAN_*` |
| 11 | 缺 `--confirm` / 确认不匹配 | （Phase 3）`E_CONFIRM_*` |
| 12 | 状态冲突 | （Phase 3）`E_STATE_CONFLICT` |
| 13 | 路径 / 权限 / 环境缺失 | `E_PATH_NOT_FOUND`、`E_PATH_NOT_DIR`、`E_PATH_FORBIDDEN`、`E_PATH_UNREADABLE`、`E_PATH_NOT_WRITABLE`、`E_FFMPEG_MISSING`、`E_MANIFEST_INVALID`（Phase 2B，`verify --manifest`） |
| 14 | 曲库 / 状态库被占用（`retryable=true`） | （Phase 3）`E_LIB_LOCKED` |
| 20 | 内部错误 | `E_INTERNAL`（未预期异常，traceback 只落 stderr） |
| 21 | 可选 LLM 层不可用（`retryable=true`） | `E_LLM_UNAVAILABLE` 已注册，Phase 2 未接 LLM（`llm_advisory` 恒 `null`） |
| 130 | 被用户中断（`retryable=true`） | `E_INTERRUPTED` |

退出码口径（2026-12-27 拍板，PRD EX-12 / EX-15 / EX-16 / EX-20）：`E_FFMPEG_MISSING` = 13、`E_INTERRUPTED` = 130、`E_PARTIAL_FAILED` = 6，三者均已在 Phase 1 落地并实测；Phase 2 新增 `E_BATCH_NOT_FOUND` = 10（退出码 10 含义同步扩为「计划 / 回执批次不存在、已过期或已取消」）；Phase 2B 新增 `E_NOTHING_TO_EXPORT` = 3（退出码 3 含义扩为「目录中没有音频文件 / 没有可导出结果」）、`E_MANIFEST_INVALID` = 13，并首次落地退出码 5（`E_VERIFY_MISMATCH`，EX-04）。

### doctor 检查项（不变）

| id | ok 语义 | status 取值 | 关键字段 |
|---|---|---|---|
| `ffmpeg` / `ffprobe` | 能定位 **且** `-version` 试跑成功 | `ok` / `missing` / `unusable` | `path`、`version`、`detail`、`hint` |
| `config_dir` | 存在且可写；或不存在但父目录可写（`creatable`） | `ok` / `absent` / `read_only` / `missing` | `path`、`exists`、`writable`、`creatable`、`hint` |
| `portable` | 恒 true（只报告模式） | `portable` / `local` | `root` |
| `library_root` | 恒 true | `ok` | `path`、`soniccheck_dir` |
| `permissions` | 可读且可写 | `ok` / `read_only` | `readable`、`writable`、`disk_free_bytes`、`disk_total_bytes` |
| `state_db` | 状态库可读、integrity 通过、schema 一致；「未扫描」不算失败 | `ok` / `missing` / `uninitialized` / `corrupt` / `unreadable` / `schema_mismatch` | `path`、`size`、`mtime`、`open_mode`、`integrity`、`schema_version`、`tracks`、`wal_present`、`wal_bytes`、`shm_present`、`journal_present`、`stale_risk` |
| `lock` | 恒 true（未实现） | `not_implemented` | `detail` |
| `ai_config` | 存在即可；解析失败算失败 | `present` / `absent` / `unreadable` | `path`、`enabled`（**不输出任何凭据**） |

`doctor` 与 `validate_root` 现共用 `cli/library.py::validate_root`，路径错误判定只有一份实现。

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
         ├─ PLANNED（6 个，全 Phase 3）→ E_NOT_IMPLEMENTED（带 phase / available）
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

## 关键决策与约束

1. **`app_version` 单源仍是 `main_window.py` 的 `APP_VERSION`**：CLI 不 import `main_window`，源码运行时解析字面量，冻结包退回 `cli/runtime.py::_FALLBACK_APP_VERSION`；测试断言三者一致。
2. **Q8：CLI 不带 ffmpeg**。`SonicCheckCLI.spec` 去掉 ffmpeg datas，冻结包从 364.0MB 降到 **50.6MB**；定位顺序改为：内置目录（开发机 `resources/ffmpeg/`，每层向上）→ **同包 GUI 兄弟目录**（`<exe父目录>/_internal/resources/ffmpeg/`、`.../bin/`、`<exe父目录>/SonicCheck/resources/ffmpeg/`）→ `_MEIPASS` → PATH。发布 zip 布局假设：`<包根>/SonicCheck.exe` 与 `<包根>/SonicCheckCLI/SonicCheckCLI.exe` 同目录；开发机 `dist/` 下 `dist/SonicCheck/`（GUI）与 `dist/SonicCheckCLI/` 并放同样命中。缺任一即 `E_FFMPEG_MISSING`（13），`expected_paths` 列全部候选。
3. **Q11：`E_PARTIAL_FAILED` = 6**。`scan` 有成功也有失败 → 退出码 6、`ok:false`、`data:null`；成功条目已落库（`query` 可见），失败清单在 `details.failed_items`（截断上限 20，`failed_truncated` 标示），`details.summary = {total, ok, failed}`、`details.verdict_counts` 与成功条目一致（失败不计入 `error` 键）。
4. **Q9 / Q10：`E_FFMPEG_MISSING` = 13、`E_INTERRUPTED` = 130（`retryable=true`）**。中断时已完成条目已落库，`details.persisted=true` 并提示重跑会复用缓存。
5. **失败不写 `--out`**。`_fail()` 只输出 stdout 结构化错误：既不把 error envelope 覆盖进用户目标文件（如 `report.md`），也避免 `--out` 不可写时二次抛错吞掉原始错误（Phase 1 测试抓到并修复）。成功时 `--out` 一律原子写（临时文件 + `os.replace` + fsync），写失败转 `E_PATH_NOT_WRITABLE`（13）。
6. **`report` 的三种格式共用同一份 `doc`**：`build_report_doc()` 纯函数产出，json 直接进 `envelope.data`，md/html 由 `render_markdown()` / `render_html()` 渲染；三份 `verdict_counts` 与 `query` / `scan` 同源同口径。
7. **query / report 只读打开状态库**：无库 → 不创建任何文件并 warning；有 `-wal` 字节 → `mode=ro`（可能补建 `-shm`，属 SQLite 只读限制，已披露）；否则 `immutable=1`；损坏库 → 只在「确有库但打不开」时调用 `LibraryDB.open()` 隔离重建（原库留存 `library.db.corrupt-<ts>`）并 warning。`query` 多次调用不改 `library.db`（sha256 断言）。
8. **DRM 口径补齐**：DRM 文件不入 `tracks` 表；`scan` 直接来自目录识别，`query` / `report` 用 `drm_rows_on_disk()` 每次只读补齐并挂状态库标记，因此 `verdict_counts.drm`、`--mark drm_protected`、`summary.tracks_with_marks` 三处一致。
9. **`--mark` 的合法取值来自 `core.marks` 常量**（`MARK_KINDS`），非法值 → `E_BAD_ARGS`；`--verdict` 合法取值来自 `core.verdicts.ALL_VERDICT_KEYS`；`--mark` 的默认空串在解析器里按「未指定」（`None`）处理，不参与可选值校验。
10. **已规划命令不装成功**：`E_NOT_IMPLEMENTED`（2）+ `capabilities.planned` 单列（Phase 1 已把 `scan` / `query` / `report` 移出 planned）。
11. **依赖边界**：`cli/` 只 import 标准库、第三方核心依赖、`core/`；`core.*` 均为函数内延迟导入；静态 + 运行时审计断言 `cli/` 不拉进 `PyQt6` / `widgets` / `main_window` / `app_controllers` / `main`。
12. **打包**：`SonicCheckCLI.spec` 与 GUI 的 `SonicCheck.spec` 并存且互不改；`upx=False`；`.gitignore` 含 `*.spec`，spec 属本地打包脚本不入库。
13. **Phase 2 `duplicates` 复用库内查重核心**：`cli/dupdetect.py` 从 `tracks` 行重建 `ResultItem` 调 `core.deduper.find_duplicate_groups`（标签 / 文件名+签名 / 内容签名三路，可选声纹第三路），不复制任何分组口径；声纹 / 哈希只读状态库已缓存且与当前文件 `stat` 一致的值（`fp_version == FINGERPRINT_VERSION`、`fp_size/fp_mtime`、`hash_algo == blake2b`、`hash_size/hash_mtime` 校验），不在 CLI 现场采样、不写缓存。每组的 `evidence[]` 只写实际成立的线索，没证据的组不输出（宁缺勿猜）。
14. **已决重复组默认隐藏**：按 `core.marks.group_key_of()` 与状态库 `marks(kind='duplicate')` 的 `status` 汇总 `decision_state`（`none/pending/keep/ignored/mixed`），`decided=true` 默认不列，`--include-ignored` 返回并在字段里如实标注；`advise` 的 `RULE_DUPLICATE_GROUP_REVIEW` 同步跳过已决组。
15. **`receipts` 只读挂接**：`LibraryDB` 的 `open()/close()` 会建表 / `PRAGMA wal_checkpoint`，因此 `cli.library.receipt_db()` 只把 `connect_readonly()` 的连接挂到实例上，仅调用 `get_batch / list_batches / journal_of_batch / list_decisions` 纯读方法，读完直接关连接；`total_batches` 取 `batches` 表总数（含 `scan` 写入的批次）。
16. **`advise` 纯规则**：7 条规则全部确定性、证据来自状态库行或 `dupdetect`；`llm_advisory` 恒 `null`、`policy.llm_enabled=false`，不读 API Key、不联网；数据不足行进 `unverified[]` 且不生成低分建议；无命中时 `advisory:[]`。规则建议不改变六态判定与评分。
17. **`--redact-paths` 范围**：只做字面量根路径替换（`data.root` 收集进 `ctx.redact_roots`，自动生成正 / 反斜杠变体、大小写不敏感、最长优先），覆盖 `envelope.data`、`warnings`、`error.details`、`report` 正文落盘文件（json / md / html）与 `scan --format jsonl` 事件；`meta.out.path` 保留实际路径（操作指针）。不宣称完整匿名化：配置目录 / 临时目录等非根路径不替换。
18. **`E_BATCH_NOT_FOUND` = 10**：`receipts --batch-id` 指向不存在的批次（含未扫描 / 损坏重建后无批次的库）返回结构化错误，`details = {batch_id, has_db, hint}`；退出码 10 含义同步扩为「计划 / 回执批次不存在、已过期或已取消」。
19. **`verify` 成功与失败共用同一份结果结构**：`ok=true` 进 `data`（退出码 0），`ok=false` 抛 `E_VERIFY_MISMATCH` 把同一份结构（另加 `hint`）放 `error.details`（退出码 5）；比对直接复用 `core.verifier.verify`，不重写口径（`extra` 仅提示、不算失败）；差异列表按类截断到 `--limit`（默认 200，1..10000），`counts` 始终全量、`truncated` 标出被截断的类。
20. **`sentinel` 默认只读、写要 `--write`**：dry-run 必须把只读挂接的 `receipt_db` 传给 `run_sentinel`——否则 `run_sentinel` 在库文件存在时会自己 `LibraryDB.open()` 写库；`--write` 才算「写状态库」（`writes_state_db:true`），只写 `marks(kind=new_song, status=pending)` 与哨兵快照，不写批次、不动音频；首次无快照以 `tracks` 为基线、无库则全部候选按新增（EX-14 口径，exit 0 + warning）。
21. **`export` 与 `report` 同一行口径、只多写一个 `--out` 文件**：行 = 状态库行（`row_from_db_row`，与 `report` 同一 `collect_report_rows` 口径；`export` 自读 `fetch_export_rows` 以同时拿到 `spectrum`）+ `drm_rows_on_disk`；行集合 / `verdict_counts` 与 `report` 一致；`--out` 必填且原子写（HTML 走同目录临时文件中转），失败不写 / 不覆盖原文件；`--redact-paths` 对落盘正文生效而 `meta.out.path` 保留实际路径；`export` 不导回执 / 变更报告（仍只由 GUI 用），且不碰 `.soniccheck`。

## 边界与失败模式

| 情况 | 行为 |
|---|---|
| 曲库路径不存在 / 非目录 / 不可读 / 含 `..` | `E_PATH_NOT_FOUND` / `E_PATH_NOT_DIR` / `E_PATH_UNREADABLE` / `E_PATH_FORBIDDEN`，退出码 13，`data=null` |
| 必填位置参数 `<dir>` 缺失 / 数值越界 / 非法 choice / 未知选项 | `E_BAD_ARGS`，退出码 2，`details` 带 usage 或 `param` / `min` / `max` |
| `--out` 父目录不存在 / 指向目录 / 不可写 | `E_PATH_NOT_WRITABLE`，退出码 13；已有目标文件保持原样；不残留临时文件 |
| `--format jsonl` + `--out`；`report --format md/html` 缺 `--out`；`query --format jsonl`；`report --format text` | `E_BAD_ARGS`，退出码 2 |
| `query --min-score` > `--max-score` | `E_BAD_ARGS`，退出码 2 |
| 未扫描目录上 `query` / `report` | 退出码 0、`has_db:false` / `total:0` + warning，不创建 `.soniccheck` |
| 未扫描目录上 `duplicates` / `advise` | 退出码 0、`has_db:false`、空结果（`groups:[]` / `advisory:[]`）+ warning，不创建 `.soniccheck` |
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

**已知遗留（不在本期修）**

- `tests/test_theme_p2d.py` 在解释器退出阶段偶发 access violation（断言全绿后崩溃）→ **BL-027**（P1/S），与 CLI 无关。
- Phase 3 六个写命令（`plan` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`）仍为 `PLANNED`（`E_NOT_IMPLEMENTED`）；进入前需先定 DEP-02 写操作抽取方案与 BL-002/003/004 落法。
- LLM 建议（`llm_advisory`）不接，`E_LLM_UNAVAILABLE` 仅保留注册。
- `sentinel` 只看 `<dir>` 一个根，不读不写 GUI 的 QSettings 监视目录列表。
- BL-008（二态→六态契约迁移）本期未动。
- BL-028（CLI 产物体积）**已关闭**：Q8 落地后 `dist/SonicCheckCLI/` 合计 50.6MB（原 364.0MB）；Phase 2 重新打包后 51.1MB（不带 ffmpeg）。
- `core.receipts.export_receipt()` 与 `core.change_report.export_batch_report()` 仍只由 GUI 用（`export` 只导扫描结果，不导回执 / 变更报告）。

## 改动指引

**加一个新命令（Phase 3 起）**

1. `cli/args.py`：`COMMAND_BRIEFS` 加摘要、`COMMAND_PARAMS` 加参数表（解析器与 `capabilities` 共用同一份）、`FORMAT_CHOICES` 加格式白名单、`IMPLEMENTED` / `COMMAND_PHASES` / `COMMAND_OUTPUT_SCHEMAS` 登记、从 `PLANNED` 移出；`capabilities.py` 的 `COMMAND_EXIT_CODES` 补退出码集合。
2. `cli/commands/<name>.py`：实现 `run_<name>(ctx, ns)` 返回 `data`；告警用 `ctx.warn()`；错误抛 `CliError(code, message, details)`；需要写 `--out` 文件时用 `write_text_atomic()` 并置 `ctx.handled_out` / `ctx.out_info`；命令自己写文件（如 report）要在写前 `ctx.add_redact_root(root)` + `ctx.redact(doc)`。
3. `cli/app.py`：`COMMANDS` 注册；如需事件流复用 `ctx.emit_event()`（自动按 `--redact-paths` 脱敏）；只读命令复用 `cli.library.connect_readonly()`，只读挂接 `LibraryDB` 用 `receipt_db()`（不要调 `open()/close()`）。
4. `tests/test_ai_cli_protocol.py` 补命令清单 / 退出码 / 错误码断言；新命令另立验收套件；写操作另立套件并同步 `capabilities.write_operations`。
5. 禁止 import `PyQt6` / `widgets` / `main_window` / `app_controllers` / `main`。

**改协议字段**：只增可选字段，不改语义；破坏性变更要升 `CLI_SCHEMA_VERSION` 大版本，并同步 `capabilities.conventions`。

## 验证方式

```powershell
$py = 'C:\Program Files\Python311\python.exe'

# 协议契约（136 项）：import 审计、envelope、十二命令清单、错误码/退出码、通道隔离、doctor 只读
& $py tests\test_ai_cli_protocol.py

# Phase 1 验收（174 项）：五态 scan、缓存/--fresh、失败分级 3/4/6、query 过滤排序分页、report json/md/html、
# --out 原子写与失败不写盘、jsonl 事件流、Q8 兄弟 ffmpeg 候选、Q10 缺 ffmpeg、Q11 Ctrl+C 落库
& $py tests\test_ai_cli_phase1.py

# Phase 2 验收（87 项）：duplicates 证据与已决过滤、receipts 批次/明细/可撤销状态、advise 规则与排序、
# 干净库 advisory=[] 与 unverified、--redact-paths（data / report 正文 / jsonl）、EX-13/14、只读零修改
& $py tests\test_ai_cli_phase2.py

# Phase 2B 验收（86 项）：verify 一致/不一致/截断/清单错误，sentinel dry-run 零写入/--write/快照，export 四格式/原子写/空库/脱敏
& $py tests\test_ai_cli_phase2b.py

# 冻结包（29 项，含 verify / sentinel / export 只读冒烟与「CLI 包不带 ffmpeg / ffprobe」）：exe 不存在时 SKIP、退出码 0
& $py -m PyInstaller --noconfirm SonicCheckCLI.spec
& $py tests\test_ai_cli_frozen.py

# 全量门禁（55 套件）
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
& $py -m cli verify E:\Transfer --manifest manifest.json
& $py -m cli sentinel D:\Music                    # dry-run 只读
& $py -m cli sentinel D:\Music --write            # 写新歌标记 + 哨兵快照
& $py -m cli export D:\Music --format csv --out result.csv
& $py -m cli export D:\Music --format html --out result.html
& $py -m cli export D:\Music --out result.json
& $py -m cli export D:\Music --format md --out result.md --redact-paths
& $py -m cli plan D:\Music        # 期望 E_NOT_IMPLEMENTED（phase 3）、退出码 2
```

已验证（2026-12-27）：协议套件 136/136；Phase 1 套件 174/174；Phase 2 套件 87/87；Phase 2B 套件 86/86；冻结套件 29/29（`dist/SonicCheckCLI/` 合计 51.1MB，不带 ffmpeg）；`tests/run_all.py` 55/55；`dev/audit_slots_dynamic.py` 60 入口无异常；`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动。