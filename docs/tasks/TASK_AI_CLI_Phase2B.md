# AI CLI 实施（v3.2.0 Phase 2B：`export` / `verify` / `sentinel` 余项只读补全）

状态：已完成（2026-12-27；本地提交 `21eb8ae`，未推送）｜对应计划书 [TASK_AI_CLI接口.md](TASK_AI_CLI接口.md) §5.2（`verify` / `sentinel`）、§5.3（`export`）｜PRD [PRD_v3.2.0_AI接入CLI.md](PRD_v3.2.0_AI接入CLI.md) EX-04、EX-14、US-12

## 背景与目标

Phase 2（`duplicates` / `receipts` / `advise` + `--redact-paths`）已本地提交（`553f411` / `4c95021`，未推送）。
`capabilities.planned` 里只剩两类：Phase 3 的 6 个写命令（`plan` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`），以及计划书 §5.2 / §5.3 已列但批次未定的 3 个只读余项 `verify` / `sentinel` / `export`。

本批把余项 3 个命令补齐，把 `PLANNED` 清到只剩 Phase 3 写命令，再进入 Phase 3（先定 DEP-02 抽取方案）：

- `verify <dir> --manifest <path>`：拿传输清单逐文件比对目标目录，输出结构化差异（缺失 / 多余 / 大小不符 / hash 不符），只读；不一致报 `E_VERIFY_MISMATCH`（退出码 5，EX-04）；
- `sentinel <dir>`：新歌哨兵；默认 **dry-run**（只读：不写 marks、不写快照）；显式 `--write` 才写「新歌」标记进待处理队列并更新哨兵快照（只动 `.soniccheck`，不改音频）；
- `export <dir> --format csv|html|md|json --out <path>`：把已扫描结果统一导出到指定文件（CSV 复用 `core.csv_exporter` 列口径、HTML 复用 `core.html_report`（含频谱证据卡）、MD / JSON 复用 `report` 的报告文档）；`--out` 原子写，**不碰** `.soniccheck` 与业务文件。

三个命令都不改音频 / 标签 / 目录结构；`verify` 只读目标目录；`sentinel` 默认只读，`--write` 只写状态库 marks 与哨兵快照；`export` 只写用户 `--out` 指定的那一个文件。

## 范围

1. `cli/commands/verify.py`：`run_verify(ctx, ns)`；参数 `dir`（位置）、`--manifest <path>`（必填）、`--limit`（每类差异列表最多列 N 条，1~10000，默认 200）；复用 `core.manifest.read_manifest` + `core.verifier.verify`。
2. `cli/commands/sentinel.py`：`run_sentinel_cli(ctx, ns)`；参数 `dir`（位置）、`--write`（flag，默认关 = dry-run）、`--seconds`（5~120，默认 30，与 scan / 哨兵默认一致）；复用 `core.sentinel.run_sentinel`。
3. `cli/commands/export.py`：`run_export(ctx, ns)`；参数 `dir`（位置）、`--format csv|html|md|json`（默认 `json`）、`--out <path>`（必填，命令自己原子写并置 `handled_out` / `out_info`）。
4. `cli/args.py`：`FORMAT_CHOICES` 加 `export: ("csv","html","md","json")`；`IMPLEMENTED` 增至 12 个；`COMMAND_PHASES` 三命令 = 2；`COMMAND_OUTPUT_SCHEMAS` 加 `cli.verify/1.0` / `cli.sentinel/1.0` / `cli.export/1.0`；`COMMAND_BRIEFS` 三条；`COMMAND_PARAMS` 三张表；`PLANNED` 删 3 项，剩 6 项（`plan` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`，全为 Phase 3）。
5. `cli/errors.py`：新增 `E_MANIFEST_INVALID`（13，清单读取失败 / 非法 JSON / 版本不符）与 `E_NOTHING_TO_EXPORT`（3，没有可导出的行：未扫描或空库）；`EXIT_CODE_MEANINGS[3]` 扩为「目录中没有音频文件 / 没有可导出结果」。
6. `cli/library.py`：新增 `fetch_export_rows(conn)`（tracks 全列含 `spectrum`，供 export 的 HTML / CSV 用；仍只读）。
7. `cli/commands/report.py`：抽出 `collect_report_rows(root, ctx)`（读状态库 + 磁盘 DRM 补齐，report / export 共用，行为不变），`run_report` 改调它。
8. `cli/app.py`：注册三命令（`verify` / `sentinel` / `export`）。
9. `cli/commands/capabilities.py`：`COMMAND_EXIT_CODES` 加 `verify: [0,2,5,13,20]`、`sentinel: [0,2,13,20]`、`export: [0,2,3,13,20]`；`writes_state_db` 改为 `scan` 与 `sentinel`（仅 `--write`）；`conventions.state_db` / `conventions.export` 文案更新。
10. `tests/test_ai_cli_phase2b.py`（新增）；更新 `tests/test_ai_cli_protocol.py`（十二命令、`planned` 断言改为只剩 Phase 3 六项、`E_NOT_IMPLEMENTED` 用例改用 `plan`、错误码表、写状态库断言）、`tests/test_ai_cli_frozen.py`（十二命令 + 三新命令冻结冒烟）。
11. 门禁：`tests/test_ai_cli_phase2b.py`、`test_ai_cli_protocol.py`、`test_ai_cli_phase1.py`、`test_ai_cli_phase2.py`、重新 PyInstaller 打包 + `test_ai_cli_frozen.py`、`tests/run_all.py`、`dev/audit_slots_dynamic.py`（`QT_QPA_PLATFORM=offscreen`）。
12. 文档回写：`docs/design/AI_CLI.md`、本任务书、`ROADMAP_v3.1.1-v3.2.0.md`（v0.8）、`BACKLOG.md`、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`（续七）；本地提交（代码 + 测试一个提交、文档一个提交），**不推送、不发版**。

## 明确不做

- Phase 3 的 6 个写命令（`plan` / `plans` / `show-plan` / `apply` / `undo` / `cancel-plan`）仍为 `PLANNED`，调用返回 `E_NOT_IMPLEMENTED`；
- 不改旧 CLI（`main.py --scan / --export-manifest / --verify / --sentinel` 原样保留）；
- 不接回执导出（`core.receipts.export_receipt` / `core.change_report.export_batch_report` 仍只由 GUI 用）；`export` 只导出扫描结果（csv / html / md / json）；
- `sentinel` 不新增监视目录配置（只看 `<dir>` 一个根；GUI 的 QSettings 监视目录列表不读不写）；不写急件批次（与 GUI 哨兵一致：只写 marks + 快照）；
- 不提供删除 / 隔离 / 解锁；不改 `core/analyzer.py`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`；不新增网络 / LLM。

## 设计决策

### verify

- 位置 `dir` 是**目标介质目录**（只读），`--manifest` 是清单文件路径（`core.manifest.read_manifest` 只读）。
- `dir` 走 `cli.library.validate_root`（不存在 / 非目录 / 不可读 / `..` → 13）。
- 清单路径：含 `..` → `E_PATH_FORBIDDEN`（13）；不存在或不是普通文件 → `E_PATH_NOT_FOUND`（13，`details.param="--manifest"`）；`ManifestError`（读不了 / 非 JSON / 版本不符 / 缺 `files`）→ `E_MANIFEST_INVALID`（13，`details={path, reason}`）。
- 比对复用 `core.verifier.verify(manifest, str(root))`（不重写口径：`ok` 只看缺失 / 大小不符 / hash 不符，`extra` 仅提示；只读，不改目标目录）。
- 结果结构（**成功与失败共用同一份详情**）：
  - `schema:"cli.verify/1.0"`、`root`、`manifest:{path, format_version, generated_at, tool_version, root_name, file_count, total_bytes}`、`ok`、`checked`、`total_bytes`、`limit`、`counts:{missing, extra, size_mismatch, hash_mismatch}`、`truncated:{missing, extra, size_mismatch, hash_mismatch}`、四个列表（各类截断到 `--limit` 条，路径为清单里的相对 POSIX 路径）、`notes[]`。
  - **不一致**（`ok=false`）：抛 `CliError("E_VERIFY_MISMATCH", …)`，上述详情全部放 `error.details`（EX-04：结构化差异列表；`data` 按协议恒为 null），退出码 **5**；`error.details.hint` 给「重传或重新导出清单」。
  - **一致**（`ok=true`）：`data` 返回同结构，退出码 0（`extra` 非空不影响结论，仅提示）。
- 退出码：`[0, 2, 5, 13, 20]`。

### sentinel

- 默认 **dry-run**（只读）：状态库用 `cli.library.connect_readonly` + `receipt_db()` 只读挂接传给 `core.sentinel.run_sentinel(db=…, dry_run=True)`；不写 marks、不写快照、不建目录。未扫描库 → `has_db=false`，状态库里没有基线时全部候选按「新增」列表返回（仍只读，exit 0，不再额外 warn「先 scan」以外的行为与其它只读命令一致）。
- `--write`（显式非 dry-run）：调 `run_sentinel([str(root)], str(root), dry_run=False, analyze_seconds=…)`，由它 `LibraryDB.open()` 写「新歌」mark（pending）并原子写 `.soniccheck/sentinel_snapshot.json`；**音频文件零改动**；不写批次记录（与 GUI 哨兵一致）。库不可用时 `run_sentinel` 自带兜底（db=None 时仍写快照并 `enqueued=0`，如实返回）。
- 结果结构：`schema:"cli.sentinel/1.0"`、`root`、`mode:"dry_run"|"write"`、`dry_run`、`scanned`、`skipped_outside`、`skipped_dirs`、`new_count`、`changed_count`、`cache_hits`、`enqueued`、`snapshot_path`、`new_songs:[{rel_path, name, size, mtime, cached, change("new"|"changed")}]`、`notes[]`。列表不裁剪（新歌量小；`scanned` 给全量）。
- OSError（快照写不进去）→ `E_PATH_NOT_WRITABLE`（13）。
- 未扫描库 + dry-run：`connect_readonly` 给 warning（沿用 EX-14 口径），`has_db=false`，exit 0。
- 退出码：`[0, 2, 13, 20]`。

### export

- 数据源：与 `report` 同一份行（状态库 tracks 只读 + 磁盘 DRM 补齐；`collect_report_rows`）；未扫描 / 空库且无 DRM 行 → `E_NOTHING_TO_EXPORT`（退出码 3，details `{root, has_db, hint:"先运行 scan"}`），**不写空文件**。
- `--out` 必填（否则 `E_BAD_ARGS`），**原子写**（`write_text_atomic`）；父目录不存在按既有约定报 `E_PATH_NOT_WRITABLE`（13）；命令自己写文件并置 `ctx.handled_out` / `ctx.out_info`，`meta.out` 给实际路径 / 字节数 / sha256；stdout 仍是 envelope JSON。
- 四种格式：
  - `csv`（默认 `--format json` 之外最常用）：复用 `core.csv_exporter.CSV_COLUMNS` + `item_to_row`（列口径、公式注入防护不变；UTF-8 带 BOM 便于 Excel）；行集合 = 状态库行（`item_from_cache` 重建，含频谱）+ 磁盘 DRM 行；`rows_exported` 为写入行数；
  - `html`：复用 `core.html_report.export_html_report(items, str(root), 临时文件)`（含六态汇总卡、明细表、假无损证据卡 + 内联 SVG 频谱、DRM 提示）；临时文件与 `--out` 同目录，读出文本（`--redact-paths` 时脱敏）后用 `write_text_atomic` 原子写到 `--out`，随后删临时文件；
  - `md`：`build_report_doc(..., fmt="md", include_rows=True)` + `render_markdown`（全量明细行）；
  - `json`（默认）：`build_report_doc(..., fmt="json", include_rows=True)` 的缩进 JSON（与 `report --format json --include-rows --out` 同构）。
- `--redact-paths`：根路径登记后对落盘正文同样脱敏（CSV 的「完整路径」列、HTML 的扫描目录、MD / JSON 里的 root / path），`meta.out` 保留实际路径（与 report 一致）。
- 结果结构：`schema:"cli.export/1.0"`、`root`、`format`、`rows_exported`、`has_db`、`verdict_counts`、`scope:{include_rows:true, top:10}`、`notes[]`。产物路径只在 `meta.out`（已保留实际路径，不重复进 data）。
- 退出码：`[0, 2, 3, 13, 20]`。

### 共享 / 口径

- `report` 的读库逻辑抽到 `collect_report_rows(root, ctx)`，`run_report` 与 `run_export` 共用（行口径、DRM 补齐、warning 顺序不变，Phase 1 套件回归）。
- `cli/library.fetch_export_rows` 只读列（不取 fingerprint / hash），不改库。
- `capabilities`：`writes_state_db` 名单 = `["scan", "sentinel"]`（`sentinel` 仅 `--write`；在 `conventions.state_db` 与参数描述里写明）；`export` 写明「只写 --out 指定文件，不写状态库 / 不改音频」。
- 不新增退出码；退出码 3 的含义扩为「目录中没有音频文件 / 没有可导出结果」，退出码 5 首次落地（`E_VERIFY_MISMATCH`，EX-04）。

## 分步实施

1. 写本任务书。
2. `cli/errors.py`：`E_MANIFEST_INVALID` / `E_NOTHING_TO_EXPORT` + 退出码 3 含义。
3. `cli/args.py`：三命令参数表 / 格式白名单 / 阶段 / schema / 简介，`IMPLEMENTED` / `PLANNED` 调整。
4. `cli/library.py`：`fetch_export_rows`；`cli/commands/report.py`：抽 `collect_report_rows`。
5. `cli/commands/verify.py`、`cli/commands/sentinel.py`、`cli/commands/export.py`。
6. `cli/app.py` 注册；`cli/commands/capabilities.py` 退出码 / `writes_state_db` / conventions。
7. `tests/test_ai_cli_phase2b.py`（见下）；更新 `test_ai_cli_protocol.py` / `test_ai_cli_frozen.py`。
8. 跑门禁 → 修回归 → 重新打包 → 冻结冒烟 → 全量 `run_all.py` + 动态巡检。
9. 文档回写 + 本地提交（不推送）。

## 验收标准

| 编号 | 场景 | 命令 | 判据 |
|---|---|---|---|
| AC-P2B-1 | 已扫描库 + 其传输清单 + 另一份副本目标目录 | `verify <target> --manifest <m>` | 一致时 exit 0、`ok:true`、`checked` 等于清单条目数、`counts` 全 0；目标目录在 `--limit` 截断下列表按类截断并标 `truncated` |
| AC-P2B-2 | 同一目标目录改坏一个文件（大小变化 / 同大小改内容）、删一个、放一个多余文件 | `verify` | exit 5、`E_VERIFY_MISMATCH`、`error.details` 给 `missing` / `size_mismatch` / `hash_mismatch` / `extra` 结构化列表与 `counts`；`extra` 单独存在时仍 exit 0；目标目录零修改 |
| AC-P2B-3 | 清单不存在 / 非 JSON / 版本不符 / 含 `..` | `verify` | 分别 `E_PATH_NOT_FOUND` / `E_MANIFEST_INVALID` / `E_MANIFEST_INVALID` / `E_PATH_FORBIDDEN`，均退出码 13，不写任何文件 |
| AC-P2B-4 | 已扫描库 + 新增一个音频 | `sentinel <lib>`（dry-run） | exit 0、`dry_run:true`、`new_songs` 列出新增项（`change:"new"`）、`enqueued:0`；状态库字节与哨兵快照前后不变（不创建 `.soniccheck/sentinel_snapshot.json`），marks 无新增 |
| AC-P2B-5 | 同上 | `sentinel <lib> --write` | exit 0、`dry_run:false`、`enqueued` 等于新歌数；状态库 marks 表出现 `kind=new_song, status=pending`；快照文件写出；音频文件 sha256/mtime 不变；二次 dry-run 不重复报新歌 |
| AC-P2B-6 | 已扫描库（含真 / 假 / 有损 / 升频 / DRM） | `export <lib> --format csv/html/md/json --out <f>` | 文件生成且非空、`meta.out` 给路径 / 字节数 / sha256；CSV 表头与 `CSV_COLUMNS` 一致、UTF-8 BOM、行数 = `rows_exported`；HTML 含证据卡 / 明细表且无外链；MD 含六态表与全量明细；JSON 是报告文档（`report:"soniccheck.report/1.0"`、`rows` 全量）；未扫描 / 空库 → `E_NOTHING_TO_EXPORT`（3）且不产生文件；缺 `--out` → `E_BAD_ARGS`（2）；父目录不存在 → `E_PATH_NOT_WRITABLE`（13） |
| AC-P2B-7 | 任意 | `--redact-paths` | verify 的 root、sentinel 的 root / snapshot_path、export 落盘正文（CSV / HTML / MD / JSON 里的根路径）全部变 `<ROOT>`，`meta.out` 仍是实际路径；默认输出不变 |
| AC-P2B-8 | 全量门禁 | `tests/run_all.py` 等 | 新套件全过、协议 / 冻结套件更新通过、55 套件全绿、动态巡检 60 入口无异常、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 无 Qt import |

## 风险与回退

- 风险：`sentinel --write` 写状态库 → 只在显式 `--write` 时走可写连接；dry-run 用只读连接挂接 `LibraryDB`（`_conn` 注入，不调 `open()/close()`），测试断言 dry-run 前后状态库字节与快照不变。
- 风险：`sentinel` 首次运行无快照时以 tracks 作基线（`_baseline_from_db`），未扫描库则所有文件都算「新增」——如实返回并给 warning（EX-14 口径），不阻止。
- 风险：`export html` 复用 `core.html_report` 会写临时文件 → 临时文件放 `--out` 同目录、`finally` 清理；失败转 `E_PATH_NOT_WRITABLE`，不留下半截目标文件。
- 风险：`export` 与 `report` 读库逻辑漂移 → 抽共用 `collect_report_rows`，两处同一实现。
- 回退：每笔独立本地提交；三命令移除 `IMPLEMENTED` / 还原 `PLANNED` 即可禁用；不推送、不发版。

## 依赖

- `core.manifest.read_manifest / ManifestError / manifest_summary`、`core.verifier.verify / format_summary`；
- `core.sentinel.run_sentinel / SentinelReport / snapshot_path`；
- `core.csv_exporter.CSV_COLUMNS / item_to_row`、`core.html_report.export_html_report`、`core.incremental.item_from_cache`；
- Phase 1 / 2 的 `cli.library.validate_root / connect_readonly / receipt_db / fetch_track_rows`、`cli.rows`、`cli.protocol.write_text_atomic`、`cli.commands.report.build_report_doc / render_markdown / collect_report_rows`。

## 实施记录（2026-12-27）

实际落地与任务书设计有少量偏差，以代码与 [AI_CLI.md](../design/AI_CLI.md) as-built 为准：

- **新增代码**：`cli/commands/verify.py`（`run_verify`）、`cli/commands/sentinel.py`（`run_sentinel_cli`）、`cli/commands/export.py`（`run_export` + `_csv_text`）、`tests/test_ai_cli_phase2b.py`。
- **修改代码**：`cli/errors.py`（`E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13，退出码 3 含义扩写）、`cli/args.py`（`FORMAT_CHOICES["export"]=("csv","html","md","json")`、`IMPLEMENTED` 12、`COMMAND_PHASES` / `COMMAND_OUTPUT_SCHEMAS` / `COMMAND_BRIEFS` / `COMMAND_PARAMS` 三命令、`GLOBAL_OPTIONS` 里 `--format` 描述补 export 用法、`PLANNED` 删 3 剩 6 全 Phase 3）、`cli/library.py`（`fetch_export_rows`：tracks 全列含 `spectrum`，字节化，仍只读）、`cli/commands/report.py`（抽 `collect_report_rows(root, ctx)`，`run_report` 改调它，行为不变）、`cli/app.py`（注册三命令）、`cli/commands/capabilities.py`（`COMMAND_EXIT_CODES` 三命令、`writes_state_db` = `name in ("scan","sentinel")`、`conventions.jsonl / state_db / exit_codes / redact_paths`）。
- **与任务书草稿的实现差异**：
  - `export` 没有走 `collect_report_rows`（它用 `fetch_track_rows` 不取 `spectrum`），而是自己用 `fetch_export_rows` 一次读库同时产出「行字典（`row_from_db_row`）」与「`ResultItem`（`item_from_cache`）」，避免为 HTML / CSV 二次开库与重复 warning；口径与 `report` 相同（同一 `row_from_db_row` + `drm_rows_on_disk`）。`collect_report_rows` 仍保留给 `report` 使用。
  - `sentinel` 的 `data` 在任务书字段之外多给 `has_db`（记录本次运行前状态库是否存在，与其它只读命令同口径）；`snapshot_path` 在 dry-run 下是「将会写入」的快照路径（`core.sentinel.run_sentinel` 初始化时即给出），dry-run 实际不写该文件。
  - `export` 的 `data` 按任务书补了 `scope:{include_rows:true, top:10}`；产物路径只在 `meta.out`。
  - `verify` 的 `--manifest` 必填校验放在 `run_verify` 里（`parse_command` 只校验位置参数必填），缺失时报 `E_BAD_ARGS` 且 `details.param="--manifest"`。
  - `export` 在 `validate_root` 之后立刻 `ctx.add_redact_root(root)`：E_NOTHING_TO_EXPORT 的 `details.root` 与「尚未扫描」warning 也走脱敏（冻结冒烟发现的漏网：原先登记在读取之后，warning 带真实根路径）。
  - HTML 导出用 `tempfile.mkstemp` 在 `--out` 同目录建临时文件 → `export_html_report` 写它 → 读文本（脱敏）→ `unlink` → `write_text_atomic` 写 `--out`；`mkstemp` / 写临时文件失败同样转 `E_PATH_NOT_WRITABLE`（13）。
- **测试**：`tests/test_ai_cli_phase2b.py`（86 项）；`tests/test_ai_cli_protocol.py` 更新为 136 项（十二命令、phase 2 六命令、`planned` 只剩 Phase 3 六项、`E_NOT_IMPLEMENTED` 用例改用 `plan`、新错误码）；`tests/test_ai_cli_frozen.py` 更新为 29 项（十二命令 + verify 空清单 / sentinel dry-run / export 空库 3 冻结冒烟）。`tests/test_ai_cli_phase1.py`（174）与 `tests/test_ai_cli_phase2.py`（87）未动、全过。
- **实测口径备忘**：夹具库（4 首合成 + 同内容副本 + sine_a + `locked.m4p`）= 6 条入 tracks + 1 DRM = 7 行，清单 6 文件；`sentinel` 扫描候选含 `locked.m4p`（DRM 不入 tracks → 首次 dry-run 会把它列为「新增」），`--write` 后入快照，二次 dry-run 归零。

## 验收结果（2026-12-27）

| 编号 | 结果 | 证据 |
|---|---|---|
| AC-P2B-1 | ✅ | verify 一致：exit 0 / `cli.verify/1.0` / `checked=6` / `counts` 全 0 / `truncated` 四键 false / manifest 摘要（path、format_version=1、file_count=6、tool_version）/ 目标目录快照一致且未建 `.soniccheck`；extra 单独存在时 exit 0 + warning |
| AC-P2B-2 | ✅ | verify 不一致：exit 5 `E_VERIFY_MISMATCH`，`error.details` 四类各 1（missing / size_mismatch / hash_mismatch / extra）相对 POSIX 路径、`counts`、`hint`、`data=null`、`--limit 1` 截断且 `truncated.missing=true`、目标目录零修改 |
| AC-P2B-3 | ✅ | 缺 `--manifest`→2 `E_BAD_ARGS`；清单不存在 / 是目录→13 `E_PATH_NOT_FOUND`（`details.param="--manifest"`）；`..`→13 `E_PATH_FORBIDDEN`；非 JSON / 版本不符 / 缺 `files`→13 `E_MANIFEST_INVALID`（`details.path` + `details.reason`）；目标不存在 / 是文件→13；`--limit` 越界→2 |
| AC-P2B-4 | ✅ | sentinel dry-run：exit 0 / `mode=dry_run` / `has_db=true` / `enqueued=0` / 已入 tracks 曲目不报新增 / 状态库与快照前后完全一致且不建快照；新增 `05_new_song.flac` 后 `change=new`、`new_count` +1；未扫描库 exit 0 + `has_db=false` + 全列候选 + warning + 不建 `.soniccheck` |
| AC-P2B-5 | ✅ | sentinel `--write`：exit 0 / `mode=write` / `enqueued=new_count` / marks 表 `new_song` + `pending` 与 `enqueued` 对应 / 哨兵快照写出且 `snapshot_path` 指向它 / 音频快照零改动 / 写后 dry-run 归零；快照不可写→13 `E_PATH_NOT_WRITABLE`；`--seconds` 越界→2 |
| AC-P2B-6 | ✅ | export 四格式 + 默认 json：CSV UTF-8 BOM + 表头 17 列 + 7 行（6 曲目 + 1 DRM）、列口径 = `CSV_COLUMNS`；MD / JSON 全量明细（`include_rows=true`、`rows` 7 条、`report:"soniccheck.report/1.0"`）；HTML `<!DOCTYPE html>` + 明细 + 扫描目录；`meta.out` 三元组与文件一致；四成品后目录无临时文件；空库 / 有音频但未扫描→3 `E_NOTHING_TO_EXPORT` 不写 / 不覆盖 `--out`、不建 `.soniccheck`；缺 `--out`→2；`--format text`→2；父目录不存在（csv / html）→13；`..`→13；未知选项→2 |
| AC-P2B-7 | ✅ | `--redact-paths`：export csv / md / html 落盘正文脱敏且 `meta.out` 保留实际路径、envelope.data 脱敏；export 失败时 `details.root=<ROOT>` 且 warning 不含真实根路径；verify 一致 / 不一致的 root 走脱敏（`add_redact_root(root, mpath)`） |
| AC-P2B-8 | ✅ | `test_ai_cli_phase2b.py` 86/86；`test_ai_cli_protocol.py` 136/136；`test_ai_cli_phase1.py` 174/174；`test_ai_cli_phase2.py` 87/87；重新 PyInstaller 打包 `dist/SonicCheckCLI/` 51.1MB（不带 ffmpeg / ffprobe）｜`test_ai_cli_frozen.py` 29/29；`tests/run_all.py` 55/55；`dev/audit_slots_dynamic.py` 60 入口无异常；`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动；协议 import 审计通过 |

文档回写：`docs/design/AI_CLI.md`（标题 / 目录表 / 全局参数 / 命令面 12 命令 / verify·sentinel·export 三节 / 错误码与退出码 / 数据流 / 关键决策 19–21 / 边界表 / 已知遗留 / 验证方式）、本任务书、`docs/tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.8）、`docs/tasks/BACKLOG.md`、`docs/guide/ONBOARDING.md`（55 套件 / 十二命令 / 51.1MB）、`docs/handoff/INDEX.md`（续七）。提交方式：本地提交、不推送（代码 + 测试 `21eb8ae`，文档一笔）。