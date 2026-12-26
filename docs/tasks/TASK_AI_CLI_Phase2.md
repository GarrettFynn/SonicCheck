# AI CLI 实施（v3.2.0 Phase 2：查重、回执与规则建议）

状态：已完成（2026-12-27）｜对应计划书 [TASK_AI_CLI接口.md](TASK_AI_CLI接口.md) §5.2 / §7 / §8.2 / §10 Phase 2｜PRD [PRD_v3.2.0_AI接入CLI.md](PRD_v3.2.0_AI接入CLI.md) US-06~08、B-08、EX-13/14、AC-P2-1~3

## 背景与目标

Phase 0（协议骨架）与 Phase 1（`scan` / `query` / `report`）已完成并本地提交（`bad4f6b`，未推送）。
Phase 2 补齐只读查询面的下半部分，让 AI 助手在不改任何文件的前提下拿到三类信息：

- `duplicates <dir>`：库内重复组、建议保留项与证据（标签 / 文件名+内容签名 / 声纹 / 全文件哈希线索）；
- `receipts <dir>`：历史操作批次回执与可撤销状态（F-4「receipts → undo」链路的前半段，`undo` 属 Phase 3）；
- `advise <dir>`：纯规则、带证据的建议清单（`advisory[]`，`source: "rule"`，LLM 后置且本期关闭）；
- 全局 `--redact-paths`：输出中的曲库根路径替换为 `<ROOT>`，供把输出交给外部模型时脱敏。

## 范围

1. `cli/commands/duplicates.py`：只读列出重复组与证据。参数：`--min-score`（保留项评分下限）、`--limit`（默认 50）、`--include-ignored`（含已人工处理的组）。
2. `cli/commands/receipts.py`：只读列出批次回执（`--limit`，默认 20）；`--batch-id <id>` 返回单批次明细与逐条可撤销状态。复用 `core.receipts.receipt_detail / list_receipt_batches`（只读挂接 `LibraryDB`，不初始化、不 checkpoint、不写库）。
3. `cli/commands/advise.py`：按六态 / 评分 / 标记 / 重复组生成规则建议 `advisory[]`；参数：`--min-severity high|medium|low`（默认 low）、`--limit`（默认 100）。
4. 共享只读查重发现 `cli/dupdetect.py`：从状态库 `tracks` 行重建 `ResultItem` 调 `core.deduper.find_duplicate_groups`（复用库内查重核心，不改判定口径）；声纹只读状态库已缓存的指纹（校验 size / mtime / `FINGERPRINT_VERSION`），不现场采集、不写库；哈希线索只认校验通过的 `content_hash`（`algo == blake2b` 且 size / mtime 一致）。
5. 全局选项 `--redact-paths`（命令前 / 后均可写）：对 `envelope.data`、`warnings`、`error.details`、`report` 正文（json / md / html 文件）、`scan --format jsonl` 事件做根路径替换；`meta.out` 保留实际文件路径（操作指针，文件由调用方自己指定）。
6. 新错误码 `E_BATCH_NOT_FOUND`（退出码 10）：`receipts --batch-id` 指定的批次不存在，`details` 带 `batch_id` 与可用范围提示。
7. `cli/args.py` / `cli/app.py` / `cli/commands/capabilities.py` / `cli/errors.py` / `cli/protocol.py` / `cli/library.py` 同步：三命令移出 `PLANNED`、参数表、输出 schema `cli.duplicates/1.0` / `cli.receipts/1.0` / `cli.advise/1.0`、退出码 `[0, 2, 13, 20]`（`receipts` 另含 10）、`global_params` 加 `--redact-paths`、`conventions` 说明。
8. 新增 `tests/test_ai_cli_phase2.py`；更新 `tests/test_ai_cli_protocol.py`（九命令、`planned` 断言改为剩余计划命令、错误码表、`--redact-paths`）、`tests/test_ai_cli_frozen.py`（冻结包对三命令 / `--redact-paths` 的只读冒烟）。
9. 文档同步：`docs/design/AI_CLI.md`（as-built 补 Phase 2）、本任务书、`ROADMAP_v3.1.1-v3.2.0.md`、`BACKLOG.md`、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`。
10. 门禁：`tests/run_all.py`（54 套件）、`test_ai_cli_protocol.py`、`test_ai_cli_phase2.py`、`test_ai_cli_phase1.py`、`test_ai_cli_frozen.py`、重新 PyInstaller 打包冻结 CLI、`dev/audit_slots_dynamic.py`；本地提交，不推送。

## 明确不做

- `verify` / `sentinel` / `export`（仍为 `PLANNED`，批次另行确认）；
- LLM 建议（`llm_advisory` 恒为 `null`，不读 API Key、不联网）；
- 任何写操作（不改音频文件 / 标签 / 目录结构 / 状态库；`scan` 仍是唯一写状态库缓存的命令）；
- `undo` / `apply` / `plan`（Phase 3）；
- 不实现 `FingerprintWorker` 式现场采样，不在 CLI 里写声纹缓存；
- 不新增 `duplicates --include-ignored` 之外的决策写回、不改变 `core/analyzer.py`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`。

## 设计决策

### duplicates

- 行口径沿用 `cli.rows.row_from_db_row`（23 字段，`cached=true`），成员附 `role: "keep" | "candidate"` 由 `cli.rows` 之外补充字段（不改已有 23 字段含义）。
- 组：`{group_key, label, keep_rel_path, keep_path, member_count, fp_note, evidence[], decision_state, decided, members[]}`。
  - `group_key = core.marks.group_key_of(成员相对路径)`，与 GUI 标记同源；
  - `evidence[]` 为 `{kind, detail, ...}`：`tag`（同 title+artist）、`filename_signature`（同名且内容签名一致）、`content_signature`（时长 / DR / 相关 / -60dB 截止在容差内，列命中成员对≤20 对）、`fingerprint`（声纹相似，附 `fp_note`）、`content_hash`（全文件 blake2b 一致，附 `value` 前 16 位）；**没有证据的组不输出**；
  - `decision_state`：按状态库 `marks`（`kind='duplicate'`、同 `group_key`）汇总为 `none / pending / keep / ignored / mixed`；`decided = state in (keep, ignored, mixed 含决定项)`。默认隐藏 `decided=true` 的组，`--include-ignored` 时返回。
- 过滤顺序：发现组 → 按 `--min-score` 过滤（比较保留项 `score`；`score` 为 null 视为不满足）→ 按已决状态过滤 → 记录 `total_groups`（发现总数）与 `filtered_groups`（过滤后）、`returned`、`truncated`；按 `label.lower()`、`group_key` 排序。
- 原子性：只读连接（`connect_readonly`），未扫描库（EX-14）返回空 `groups` + warning，退出码 0；损坏库沿用 EX-13 只读自愈 + warning。读取前后音频文件哈希由测试断言不变（AC-P2-1）。

### receipts

- 只读挂接：`LibraryDB(root)` 实例仅设置 `_conn = connect_readonly(...)` 返回的连接，绝不调用 `open()/close()`（`close()` 会 checkpoint）；读完直接关闭连接。
- 列表：`list_receipt_batches(db, limit)`，`total_batches` 来自 `SELECT COUNT(*) FROM batches`（>0 条时 `truncated = total > returned`）。**批次列表包含 CLI / GUI 的 `scan` 批次（kind=`scan`，`reversible=false`）**——`scan` 写批次记录，`receipts` 如实列出、不隐藏。
- 每条批次摘要：`{batch_id, kind, kind_label, started, finished, is_finished, summary, entry_count, undoable_count, undone_count, reversible, undo_hint}`；`reversible = undoable_count > 0`；`undo_hint` 仅在可撤销时给 `undo <batch_id>（撤销写命令属 Phase 3；本命令只读，不改任何文件）`。
- `--batch-id <id>`：`data.mode="detail"`，`batch` 含 `entries[]`：`{source, entry_id, action, label, target, ok, reversible, undone, undoable, reason}`（`undoable = ok and reversible and not undone`，安全模式复制类条目 `reversible=false` 如实输出）。批次不存在 → `E_BATCH_NOT_FOUND`（10）。
- 未扫描库 → `has_db=false`、`batches=[]`（detail 模式报 `E_BATCH_NOT_FOUND`）+ warning，退出码 0。

### advise

- 规则表（全部确定性、Qt-free、无网络；每条建议必带 `rule_id / evidence / source:"rule"`）：

| rule_id | 触发条件 | severity | confidence | 证据示例 |
|---|---|---|---|---|
| `RULE_FAKE_LOSSLESS_REVIEW` | `verdict == fake_lossless` | high | 0.95 | `-60dB 截止 NHz`、`评分 X`、`fake_reasons` |
| `RULE_SUSPECTED_UPSCALE_REVIEW` | `verdict == suspected_upscale` | medium | 0.80 | `upscale_hint`（非空才列）、评分、截止 |
| `RULE_LOSSY_TRANSCODE_REVIEW` | `verdict == lossy_transcode` | medium | 0.90 | 评分、截止、格式/采样率/位深 |
| `RULE_LOW_SCORE_REVIEW` | 非数据不足且 `score < 60` 且非 fake/upscale/lossy | medium（score<45）否则 low | 0.70 | `综合评分 X 低于阈值 60` |
| `RULE_DUPLICATE_GROUP_REVIEW` | 未决重复组（`dupdetect`） | medium | 0.95（hash/声纹）/ 0.85（签名）/ 0.60（仅标签/文件名） | 成员相对路径列表、`fp_note` / 签名 / 哈希证据 |
| `RULE_ANALYSIS_FAILED` | `verdict == error` 且 `error` 非空 | medium | 0.90 | `error: …` |
| `RULE_DRM_PROTECTED` | `verdict == drm` | low | 1.00 | DRM 原因、扩展名；建议仅合规提示（用官方 App，不建议破解） |

- `unverified[]`：数据不足（`insufficient=true`，静音 / 过短评分不可靠）的行，`{rel_path, reason}`；不为其生成低分建议。
- `advisory[]` 条目：`{id:"adv_001", rule_id, severity, subject(保留项或相对路径), title, evidence[], suggested_action, confidence, source:"rule"}`；排序：severity（high>medium>low）→ 规则表顺序 → 评分升序（null 最后）→ `rel_path`；`id` 在过滤（`--min-severity`）后按排序编号。`--limit` 截断（`summary.total` 为过滤后总数、`summary.returned` 为实际条数，本条不含 `truncated` 字段）。
- 无命中时 `advisory` 为 `[]`（AC-P2-3），不编造；`llm_advisory: null`；`summary` 给 `total / returned / by_severity / by_rule`。
- 未扫描库 → 空 `advisory` + warning，退出码 0（EX-14）。

### --redact-paths

- `cli.protocol.redact_paths(obj, roots)`：递归替换所有字符串中出现的根路径（`str(root)` 与其 `/`、`\` 两种分隔符变体，大小写不敏感，最长优先）为 `<ROOT>`；返回新对象，不改原对象。
- 成功路径：命令返回后由 `app._run` 收集 `data["root"]`（及 `ctx.add_redact_root` 登记的值）统一脱敏 `data`、`warnings`、jsonl `result`；失败路径 `_fail` 用已登记根脱敏 `error`；`Context.emit_event` 对 jsonl 事件同样脱敏。
- `report`：`run_report` 在写文件前对 `doc` 脱敏，因此 `--out` 的 json / md / html 正文里也不出现根路径；`meta.out.path` 保持实际路径。
- 只读命令共用的 `report`/`query`/`scan` 一致支持（同为全局选项），`duplicates` / `receipts` / `advise` 等价；不改变默认输出（默认不脱敏）。

## 分步实施

1. 写本任务书（先设计后动手）。
2. `cli/args.py`：`--redact-paths` 全局参数、三命令参数表 / 格式白名单 / 阶段 / schema / 简介，`IMPLEMENTED` / `PLANNED` 调整。
3. `cli/errors.py`：`E_BATCH_NOT_FOUND`（10）与退出码 10 含义扩写。
4. `cli/protocol.py`：`redact_paths`；`cli/library.py`：`fetch_dup_rows` / `fetch_duplicate_mark_states` 等只读辅助、`open_receipt_db` 只读挂接。
5. `cli/dupdetect.py` + `cli/commands/duplicates.py`。
6. `cli/commands/receipts.py`。
7. `cli/commands/advise.py`。
8. `cli/app.py` / `cli/commands/capabilities.py`：注册三命令、`Context` 脱敏、`emit_event` 脱敏、`report` 正文脱敏、能力表。
9. `tests/test_ai_cli_phase2.py`：合成素材（同内容双份 + 同标签双份 + 指纹缓存 + 哈希缓存 + 已决标记）、批次回执 fixture（可撤销 / 不可撤销 / 已撤销 / 决定条目）、advise 规则与空证据、`--redact-paths`、EX-13/14、参数校验、只读断言（音频哈希前后不变、状态库文件字节不变）。
10. 更新 `test_ai_cli_protocol.py` / `test_ai_cli_frozen.py`，跑全量门禁，修回归。
11. 重新打包 `dist/SonicCheckCLI/`，冻结冒烟。
12. 文档回写 + 本地提交（不推送）。

## 验收标准

| 编号 | 场景 | 命令 | 判据 |
|---|---|---|---|
| AC-P2-1 | 有重复组的库 | `duplicates <lib>` | 只读返回重复组与证据（`evidence[]` 非空、成员 / 保留项明确）；文件哈希前后不变、状态库字节不变 |
| AC-P2-2 | 有历史批次的库 | `receipts <lib>` / `--batch-id <id>` | 返回批次与可撤销状态；安全模式复制类条目 `reversible=false` 如实标注；不存在的批次 → `E_BATCH_NOT_FOUND`（10） |
| AC-P2-3 | 已扫描库 | `advise <lib>` | 每条 advisory 带 `rule_id / evidence / source:"rule"`；干净库无证据时 `advisory == []`；`llm_advisory` 为 null；`unverified` 收数据不足行 |
| AC-P2-4 | 任一命令 | `--redact-paths` | 输出数据 / 报告正文中曲库根路径替换为 `<ROOT>`，默认输出不变 |
| AC-P2-5 | 未扫描 / 损坏库 | 三命令 | EX-14 空结果 + warning 退出码 0；EX-13 只读自愈 + warning 退出码 0 |
| AC-P2-6 | 全量门禁 | `tests/run_all.py` 等 | 54 套件全绿、协议 / 冻结套件更新通过、冻结 CLI 可运行三新命令 |
| AC-P2-7 | 不变量 | CLI import 审计 | `cli/` 不 import PyQt6 / widgets / main_window / app_controllers / main；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动 |

## 风险与回退

- 风险：只读挂接 `LibraryDB` 方法若误触写路径（如 `close()` checkpoint）会改状态库 → 实现只用只读连接 + `get_batch/journal_of_batch/list_decisions/list_batches`，测试断言状态库文件哈希不变；回退：删除新命令文件并还原 `cli/args.py`/`app.py`/`capabilities.py` 的注册（单提交可回退）。
- 风险：`deduper.find_duplicate_groups` 在单库万首时签名并查集为 O(n²)（按时长分桶），CLI 只读无进度条；当前与 GUI 同口径、可接受，若实测慢再考虑分页 / 上限参数（本期不加）。
- 风险：`--redact-paths` 采用字符串替换，非根路径中的用户目录（如配置目录 / 临时目录）不替换；文档明确范围仅「曲库根路径」，不宣称完整匿名化。
- 风险：错误码 10 含义扩为「计划 / 批次不存在、已过期或已取消」，需同步 `EXIT_CODE_MEANINGS` 与 `AI_CLI.md`。
- 回退：每步本地提交；不推送、不发版；`PLANNED` 三命令恢复为 `E_NOT_IMPLEMENTED` 即可禁用新命令。

## 依赖

- `core.deduper.find_duplicate_groups` / `_tag_key` / `_same_signature`（只读复用，不改核心）；
- `core.fingerprint.FINGERPRINT_VERSION / fingerprint_matches`；`core.manifest.HASH_ALGO`；
- `core.receipts.receipt_detail / list_receipt_batches`；`core.library_db.LibraryDB` 只读挂接；`core.marks.group_key_of / KIND_DUPLICATE`；
- `core.verdicts`（六态）、`core.marks.DEFAULT_LOW_SCORE`（60）；
- Phase 1 的 `cli.library.connect_readonly / fetch_track_rows / fetch_marks / validate_root`、`cli.rows.row_from_db_row`、`cli.protocol`、`cli.runtime`。

## 实施记录（2026-12-27）

实际落地的文件与任务书设计有几处命名/落点偏差，以代码与 [AI_CLI.md](../design/AI_CLI.md) as-built 为准：

- **新增代码**：`cli/dupdetect.py`、`cli/commands/duplicates.py`、`cli/commands/receipts.py`、`cli/commands/advise.py`、`tests/test_ai_cli_phase2.py`。
- **修改代码**：`cli/args.py`（`--redact-paths`、三命令 schema/参数/阶段、`IMPLEMENTED` 9 个、`PLANNED` 9 个）、`cli/errors.py`（`E_BATCH_NOT_FOUND`=10、退出码 10 含义扩写）、`cli/protocol.py`（`_root_variants` + `redact_paths`）、`cli/library.py`（`fetch_dup_rows` / `fetch_duplicate_decisions` / `is_decided_state` / `count_batches` / `receipt_db`——实际函数名与任务书里的草拟名 `fetch_duplicate_mark_states` / `open_receipt_db` 不同）、`cli/app.py`（注册三命令；`Context.redact_roots` / `add_redact_root()` / `redact_enabled` / `redact()`；`_run` 自动登记 `data["root"]` 并脱敏 `data`/`warnings`/jsonl result；`_fail` 脱敏 error；`emit_event` 脱敏）、`cli/commands/scan.py`（登记脱敏根）、`cli/commands/report.py`（登记脱敏根 + 落盘前脱敏 `doc`）、`cli/commands/capabilities.py`（`COMMAND_EXIT_CODES` 三命令、`conventions.state_db` / `exit_codes` / `redact_paths`）。
- **测试**：`tests/test_ai_cli_protocol.py`（135 项，九命令 / 新错误码 / `--redact-paths`）、`tests/test_ai_cli_frozen.py`（25 项，三新命令冻结冒烟）。`tests/test_ai_cli_phase1.py` 未动（174/174）。
- **实测修正的假设**（已写入测试与文档）：
  - `scan` summary 的 `ok` 含 DRM 行（total=8、ok=8、analyzed=7、drm=1）；
  - `receipts` 的 `total_batches` 含 `scan` 自身批次（`kind="scan"`），测试 fixture 期望 3 批（[b2, b1, scan]）；
  - `write_text_atomic` 不建父目录，`report --out` 的父目录须由调用方先建好；
  - Windows 临时目录短路径（`ADMINI~1`）与 `resolve()` 后真实路径不一致，测试统一用 `str(lib.resolve())` 作根；
  - 伪造声纹缓存用 128 个不同 uint32 词经 `db.set_fingerprint` 写入，才能命中 `fp_note`「声纹相似 100%」；
  - `advise` 无 `truncated` 字段（用 `summary.total` / `summary.returned` 表达截断）。

## 验收结果（2026-12-27）

| 编号 | 结果 | 证据 |
|---|---|---|
| AC-P2-1 | ✅ | `test_ai_cli_phase2.py`：duplicates 2 组（同内容副本 → `content_hash` / `fingerprint`；同标签双曲 → `tag`）、成员 23 字段 + `role`、`--min-score` / `--limit` / `--format text`、音频与状态库字节零变 |
| AC-P2-2 | ✅ | receipts 列表（含 scan 批次，倒序）、明细 entries、`undoable` 计算、安全模式复制 `reversible=false`、已撤批、`--limit`、不存在批次 `E_BATCH_NOT_FOUND`(10) |
| AC-P2-3 | ✅ | advise 5 类命中（fake / upscale / lossy / low_score / duplicate_group / error / drm 合规提示）、排序 / 编号 / summary；干净库 `advisory=[]`；insufficient 行进 `unverified[]` 且不出低分建议；`llm_advisory=null`；状态库零变；已决重复组跳过 |
| AC-P2-4 | ✅ | `--redact-paths` 全链路：duplicates / advise / receipts / query / report（md、json `--out` 文件正文）/ scan `--format jsonl` 事件 → 根路径变 `<ROOT>`；`protocol.redact_paths` 大小写 + 斜杠变体单测；默认输出不变 |
| AC-P2-5 | ✅ | 未扫描库三命令退出码 0 + warning（`has_db=false`）；`--batch-id` 未扫描 → `E_BATCH_NOT_FOUND`；EX-13 损坏库三命令只读自愈 exit 0 + warning + `.corrupt-*` 生成 |
| AC-P2-6 | ✅ | `test_ai_cli_phase2.py` 87/87；`test_ai_cli_protocol.py` 135/135；`test_ai_cli_phase1.py` 174/174；重新 PyInstaller 打包 `dist/SonicCheckCLI/` 51.1MB（不带 ffmpeg / ffprobe）；`test_ai_cli_frozen.py` 25/25；`tests/run_all.py` 54/54；`dev/audit_slots_dynamic.py` 60 入口无异常（`QT_QPA_PLATFORM=offscreen`） |
| AC-P2-7 | ✅ | 协议套件 import 审计通过；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.1.0`、`core/analyzer.py` 零改动 |

文档回写：`docs/design/AI_CLI.md`（标题 / 目录表 / 全局参数 / 命令面 / 三命令 data 节 / 错误码与退出码 / 数据流 / 关键决策 13–18 / 边界表 / 已知遗留 / 验证方式）、`docs/tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.7）、`docs/tasks/BACKLOG.md`、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`。提交方式：本地提交、不推送（代码 + 测试一个提交，文档一个提交）。