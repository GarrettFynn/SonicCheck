# SonicCheck AI 接入 CLI 计划书

> 状态：规划草案（§十三 7 项已按 PRD §8 拍板；2026-12-27 追加 Q8~Q11 与 Phase 3 拍板 Q-01~Q08；**§5.4 已按 Phase 3 as-built 回写 2026-12-27**，实施口径以 `docs/design/AI_CLI.md` + `docs/design/WRITE_SERVICE.md` 为准）｜建议版本：v3.2.0 独立里程碑（不并入当前 v3.1.0 发版）
> 一句话：给 SonicCheck 增加一套**机器优先、默认只读、计划与执行分离、可撤销**的 CLI 接口，让 AI 能直接完成扫描、查询、报告、建议与受控写操作，而不依赖 GUI 自动化。
>
> **2026-12-27 评审配套**：产品评审层见 [PRD_v3.2.0_AI接入CLI.md](PRD_v3.2.0_AI接入CLI.md)（未明确边界与依赖 / 用户故事 / 核心流程 / 异常状态 / 指标 / 验收标准）。PRD 核对代码后补了三处本计划书未列的依赖：六态口径 `verdict_for / kind_of` 当前在 `widgets/`（需先抽到 Qt-free 层）、曲库写锁尚无实现（退出码 14 要新做）、安全模式 `settings/safe` 需无 Qt 方式读取。开工前以 PRD §2.2 为准。

---

## 一、背景与现状

### 已有基础（代码事实）

| 事实 | 证据/位置 |
|---|---|
| 已有无头 CLI 入口，且不创建 QApplication / 不 import PyQt6 | `main.py:426-498` |
| 现有模式：`--scan`、`--export-manifest`、`--verify`、`--manifest`、`--sentinel`、`--sentinel-dry-run` | `main.py:451-478` |
| `--scan` 已支持 `--threads`、`--seconds`、`--out`（CSV/HTML）、`--fresh`，默认参数与 GUI 一致 | `main.py:6-12`、`main.py:454-464` |
| CLI 与 GUI 共用曲库状态库 `<曲库>/.soniccheck/library.db` 与缓存判定 | `main.py:196-370` |
| 退出码已有约定：0 成功 / 2 参数错误 / 3 无音频 / 4 全部失败 / 5 校验不一致 | `main.py:16-18` |
| 核心引擎 Qt-free，可直接由 CLI 调用 | `core/` 仅标准库 + numpy/mutagen/cryptography 等；`docs/design/ARCHITECTURE.md` |
| 写操作已有「计划 → 预览 → 确认 → 执行」、账本/回执/撤销、安全模式约定 | `core/journal.py`、`core/receipts.py`、`core/decisions.py`、`docs/design/RECEIPTS.md` |
| 判定已有六态同源口径 | `verdict_for` / Inspector / 汇总与日志已统一六态 |

### 当前 CLI 的不足（面向 AI 接入）

1. **人类可读输出为主**：进度、结果、错误多为中文文本，缺少稳定的 JSON envelope、schema 版本与机器可解析字段。
2. **冻结版 stdout 不可靠**：`SonicCheck.exe` 是 `--windowed` 子系统，实测在子进程中重定向 stdout 时容易为空（CLI 结果依赖写文件、退出码）。AI 需要稳定的控制台入口。
3. **命令面不完整**：现有 CLI 只覆盖扫描/清单/校验/哨兵；查重、待处理队列、查询筛选、报告建议、重命名/整理等写操作主要在 GUI 或控制器中。
4. **缺少计划/确认协议**：没有可供 AI 先取计划、再携带 `plan_id` 确认执行的机器接口，也没有“计划失效检测 + 返回撤销 ID”的统一返回结构。
5. **报告格式不统一**：CSV/HTML 是面向人阅读的文件，没有统一的 JSON 报告与建议数据结构。
6. **无能力发现/健康检查**：AI 无法先查询支持哪些命令、参数范围、引擎/状态库版本、ffmpeg 是否可用。

---

## 二、目标与非目标

### 目标

1. AI 可通过一个 console 入口发现能力、执行只读任务、取得结构化结果与报告。
2. 覆盖完整闭环：**扫描 → 查询/报告 → 建议 → 生成计划 → 明确确认 → 执行 → 返回回执/撤销 ID → 撤销**。
3. stdout 永远是可解析的 JSON/JSONL；日志、进度和诊断信息与结果通道分离。
4. 默认只读、默认 dry-run；任何写文件操作必须经过计划、确认与可撤销账本。
5. CLI 与 GUI 复用同一套 `core/` 判定、状态库与写操作规则，不复制判定口径。
6. 输出可审计：包含应用版本、`ENGINE_VERSION`、`SCHEMA_VERSION`、CLI schema 版本、操作时间与依据。
7. 冻结发布后无需 Python 环境即可运行，并能在任意工作目录、中文/空格路径下工作。

### 非目标（本阶段明确不做）

- 不做 GUI 点击自动化；AI 不通过鼠标键盘模拟操作软件。
- 不改判定算法、不改 `core/analyzer.py` 口径、不改变六态定义。
- 不提供文件删除命令；文件清理仍走既有隔离区/人工确认路径。
- 不允许 AI 跳过确认直接执行重命名、整理、标签写回等写操作。
- 不做云同步、多用户、远程服务或账号体系。
- 不强制依赖 LLM；第一期报告与建议以确定性规则为主。
- 不把整个 GUI 工作台搬进 CLI（只读查询与核心任务优先）。

---

## 三、设计原则

1. **协议先行**：先定义 JSON schema、错误码、退出码与事件流，再实现命令。
2. **机器优先**：默认输出 JSON；人类可读文本通过 `--pretty` 或单独的 `text` 格式获取。
3. **只读默认**：查询、报告、查重、建议均不写文件；写操作必须 `plan` → `apply --confirm`。
4. **计划与执行分离**：`plan` 只生成带 ID、摘要、影响文件清单和状态哈希的计划，不落盘业务文件；`apply` 校验计划未过期、文件未变化后才执行。
5. **可撤销与可审计**：写操作统一走现有 journal/receipt/账本，返回 `batch_id` 与撤销命令。
6. **同源复用**：判定、扫描、缓存、报告、写操作计划全部调用 `core/`；CLI 不 import PyQt6/widgets/main_window。
7. **证据与建议分离**：扫描结论、失败原因、六态是确定性事实；“建议先处理哪些”是规则或可选模型生成的 advisory，必须带来源与依据。
8. **失败显式化**：不允许“退出码 0 但结果为空/异常”；错误必须结构化返回并可被 AI 判断是否重试。
9. **向后兼容**：保留现有 `main.py --scan` 等参数与退出码，原用法不破坏。

---

## 四、交付形态与入口

### 入口建议

- 新增独立 console 程序：**`SonicCheckCLI.exe`**（PyInstaller `console=True`），推荐独立 onedir 目录 `dist/SonicCheckCLI/`，避免与 GUI 的 `SonicCheck.exe`（`--windowed`）混用导致 stdout 丢失。
- 源码入口：`python -m cli ...` 或 `python cli_main.py ...`；后续由 PyInstaller 新 spec（例如 `SonicCheckCLI.spec`）冻结，不改现有 `SonicCheck.spec` 的 GUI 行为。
- 现有 `SonicCheck.exe` 继续保留 GUI 与旧 CLI 兼容参数；新 AI 命令走 `SonicCheckCLI.exe`。
- 可选提供 `python main.py ai <command>` 作为开发期别名，但发布包以 `SonicCheckCLI.exe` 为准。

### 输出通道约定

| 通道 | 内容 |
|---|---|
| stdout | 仅机器可读结果：单个 JSON 对象或 JSONL 事件流；UTF-8 无 BOM |
| stderr | 进度、警告、诊断日志（人类可读或 JSONL 日志，`--log-format` 控制） |
| 文件 | `--out` 写报告/导出文件；结果 JSON 中返回绝对路径、大小、SHA256（可选） |
| 退出码 | 稳定枚举，见第六节；成功/失败均按约定返回 |

### 通用全局参数

- `--format json|jsonl|text`：默认 `json`（`scan --follow` 可选 `jsonl` 事件流）。
- `--pretty`：美化 JSON，便于人看，不改变字段。
- `--out <path>`：结果或报告输出路径；不传时结果在 stdout。
- `--log-file <path>`：诊断日志落文件。
- `--quiet`：仅抑制 stderr 进度，不抑制错误。
- `--version` / `capabilities`：版本与能力发现。

---

## 五、命令面规划

> 第一阶段先做只读命令与协议骨架；写命令在第三阶段开放。所有命令都必须能在 `capabilities` 中自描述。

### 5.1 发现与诊断（只读）

| 命令 | 作用 | 主要参数 |
|---|---|---|
| `capabilities` | 返回支持的 commands、参数 schema、输出 schema 版本、可用的写操作类型 | `--format json` |
| `version` | 返回 `app_version`、`engine_version`、`schema_version`、`cli_schema_version` | 无 |
| `doctor` | 检查 ffmpeg/ffprobe、配置目录、曲库状态库、权限、磁盘与锁状态；不写业务数据 | `--dir <曲库>` |

### 5.2 只读分析（第一阶段）

| 命令 | 作用 | 主要参数 |
|---|---|---|
| `scan <dir>` | 扫描音频目录并输出结构化结果；默认复用缓存，与 GUI 同源 | `--threads 1..16`、`--seconds 5..120`、`--fresh`、`--out`、`--format json/jsonl` |
| `query <dir>` | 查询已扫描结果，按六态/评分/标记/搜索过滤并分页 | `--verdict`、`--min-score`、`--max-score`、`--mark`、`--search`、`--sort`、`--limit`、`--offset` |
| `report <dir>` | 生成确定性报告（汇总、六态分布、失败/DRM、重点条目） | `--format json|md|html`、`--out`、`--include-rows`、`--top N` |
| `duplicates <dir>` | 只读列出重复组与声纹/哈希线索（复用现有跨库/库内查重核心） | `--min-score`、`--limit`、`--include-ignored` |
| `receipts <dir>` | 只读查看历史操作回执/批次，供 AI 判断能否撤销 | `--limit`、`--batch-id` |
| `verify <dir> --manifest <path>` | 保留现有传输校验能力，输出结构化差异 | `--manifest` |
| `sentinel <dir>` | 保留哨兵能力；默认 dry-run，写状态库需显式模式 | `--dry-run` |

### 5.3 建议层（第二阶段）

| 命令 | 作用 | 说明 |
|---|---|---|
| `advise <dir>` | 根据扫描结果生成规则化建议与优先级列表 | 输出 `advisory[]`，不直接改文件；LLM 可选后置 |
| `export <dir>` | 统一导出 CSV/HTML/Markdown/JSON 到指定路径 | 复用 `core/csv_exporter.py`、`core/html_report.py` 等 |

### 5.4 受控写操作（第三阶段；**已按 2026-12-27 实施结果回写**，as-built 见 `docs/design/AI_CLI.md` + `docs/design/WRITE_SERVICE.md`）

| 命令 | 作用 | 说明 |
|---|---|---|
| `plan rename <dir>` | 生成标签改名/批量重命名计划 | `--policy quality\|title-artist\|artist-title`（默认 quality）；范围过滤 `--verdict`（可重复/逗号）、`--rel-path`（可重复；精确路径或目录前缀）、`--search`；`--ttl-minutes 5..10080`（默认 1440）；**不提供 `--select` / `--out`**；只写计划文件 `<dir>/.soniccheck/ai/plans/<plan_id>.json`，不写业务文件 / 状态库；空计划 `plan_id:null`、不落盘、exit 0 |
| `plan organize <dir>` | 生成目录归整计划 | `--template`（默认 `DEFAULT_TEMPLATE` = `{artist}/{album}/{track2}{title}`）+ 同 `plan rename` 范围参数；安全模式开启时**直接拒绝**（`E_STATE_CONFLICT` 12，`details.reason="safe_mode_blocks_organize"`，不生成计划） |
| `plan dedupe <dir>` | 生成重复组保留/隔离建议计划 | **未实现**：`E_NOT_IMPLEMENTED`（退出码 2），`PLANNED_SUBCOMMANDS`，BL-005 后置 |
| `plan tag-write <dir>` | 生成标签写回计划 | **未实现**：`E_NOT_IMPLEMENTED`（退出码 2），`PLANNED_SUBCOMMANDS`，BL-005 后置（标签写回仍只在 GUI） |
| `plans <dir>` | 列出计划摘要（默认只列未过期且 `created`） | 只读；`--limit 1..500`（默认 50）、`--all`（含终态与 `invalid`）；损坏文件以 `state="invalid"` 如实列出 |
| `show-plan <dir> <plan_id>` | 查看计划全量 + 影响清单 | 只读；`--items-limit 1..10000`（默认 500）；已取消 / 已过期 / 已执行 / 已作废计划照常 exit 0 + warning（只读审计） |
| `apply <dir> <plan_id> --confirm` | 校验计划后执行；返回 `batch_id`、变更数、备份/回执位置、撤销命令 | `--confirm` 为 flag 必填（缺 → `E_CONFIRM_REQUIRED` 11）；可选 `--expect-digest <sha256>`（不符 → `E_CONFIRM_MISMATCH` 11）、`--safe-mode auto\|on\|off`（默认 auto）；零写入顺序：设置 → 计划状态 → 确认 → 写锁（`<dir>/.soniccheck/write.lock`，占用 → `E_LIB_LOCKED` 14）→ 指纹校验（冲突 → 12，计划置 `conflict`）→ 执行 + journal 批次；安全模式下只复制到 `<曲库父>/<曲库名>_安全输出`（`reversible:false`） |
| `undo <dir> <batch_id>` | 调用现有账本/回执撤销路径 | 执行需 `--confirm`（缺 → 11）；`--dry-run` 只读预览（不加锁、与 `--confirm` 同给以预览为准）；`--entry <source>:<id>`（可重复，source ∈ `journal` / `decision`）条目级；`--safe-mode auto\|on\|off`（安全模式开启时执行被拒 12，`--dry-run` 不受限）；返回撤销结果与跳过明细（已撤销 / 原条目失败 / 不可逆 / 当前无法撤销） |
| `cancel-plan <dir> <plan_id>` | 取消未执行计划 | 写 `state=cancelled` 并**保留计划文件**（可审计、`show-plan` 可查；偏差 #3），不碰业务文件；已取消 / 已过期 → 10，已执行 / 已作废 → 12 |

> 说明：`rename/organize/tag-write` 的底层能力优先复用 `core/renamer.py`、`core/tag_renamer.py`、`core/organizer.py`、`core/tag_writer.py`、`core/journal.py`；若现有实现只存在于 GUI 控制器中，需要先抽成 Qt-free 的服务函数，再让 GUI 与 CLI 共同调用。（**已落地**：`core/write_ops.py` 服务层 + `core/plan_store.py` / `core/wlock.py` / `core/settings_reader.py`；CLI 六命令与 GUI 五处写入口共用。）

---

## 六、JSON 协议与退出码

### 6.1 统一 envelope

所有非流式命令的 stdout 返回一个 JSON 对象：

```json
{
  "schema_version": "1.0",
  "ok": true,
  "command": "scan",
  "data": {
    "root": "D:/Music",
    "total": 2,
    "verdict_counts": {
      "true_lossless": 1,
      "suspected_upscale": 0,
      "fake_lossless": 1,
      "lossy_transcode": 0,
      "error": 0,
      "drm": 0
    },
    "rows": []
  },
  "warnings": [],
  "error": null,
  "meta": {
    "app_version": "3.2.0",
    "engine_version": 1,
    "schema_version": 6,
    "started_at": "2026-12-23T22:00:00+08:00",
    "duration_ms": 1234
  }
}
```

错误对象：

```json
{
  "schema_version": "1.0",
  "ok": false,
  "command": "apply",
  "data": null,
  "warnings": [],
  "error": {
    "code": "E_CONFIRM_REQUIRED",
    "message": "写操作必须显式传入 --confirm 且计划未过期",
    "details": {"plan_id": "pln_..."}
  },
  "meta": {}
}
```

### 6.2 JSONL 事件流（`scan --format jsonl`）

每行一个 JSON 对象，至少包含 `event`，最后一行必须是 `result` 或 `error`：

```jsonl
{"event":"started","command":"scan","root":"D:/Music","total":100}
{"event":"progress","done":10,"total":100,"current":"a.flac"}
{"event":"result","ok":true,"data":{"total":100,"verdict_counts":{}}}
```

- `stdout` 不得混入普通 print/第三方库日志；第三方库输出统一重定向到 stderr 或日志文件。
- 时间统一 ISO 8601 带时区；路径返回绝对路径（Windows 分隔符可用 `/` 统一或原样返回，需在 schema 固定）。

### 6.3 错误码与退出码

在保留现有退出码 0/2/3/4/5 的基础上扩展：

| 退出码 | 含义 |
|---|---|
| 0 | 成功 |
| 2 | 参数错误（argparse 兼容） |
| 3 | 目录中没有音频文件 |
| 4 | 全部分析失败 |
| 5 | 传输校验不一致 |
| 6 | 部分失败（`E_PARTIAL_FAILED`，2026-12-27 拍板）：`scan` 部分文件分析失败 / `apply` 中途单条失败；`ok:false`，`data` 为 null，失败清单与 `batch_id` 在 `error.details` |
| 10 | 计划不存在 / 已过期 / 已取消 |
| 11 | 写操作缺少 `--confirm` 或确认不匹配 |
| 12 | 状态冲突（文件已变化 / 计划失效；资源被占用归 14） |
| 13 | 路径/权限错误或目录不可读 |
| 14 | 曲库/状态库锁定或正在被 GUI 占用 |
| 20 | 内部错误（含未预期异常，stderr 给诊断，stdout 仍给 JSON 错误） |
| 21 | AI/LLM 可选层不可用（不影响核心只读命令） |
| 130 | 被用户中断（Ctrl+C，`E_INTERRUPTED`，`retryable=true`；2026-12-27 拍板） |

### 6.4 Schema 兼容规则

- `cli_schema_version` 独立于 `APP_VERSION`；同一大版本内只新增可选字段，不删除/改名已有字段。
- 每个命令在 `capabilities` 中返回 input/output schema 标识与参数范围。
- 错误 `code` 稳定；`message` 可本地化，但 AI 不应解析 message 做判断，应依据 `code` 与 `details`。

---

## 七、安全边界与文件写入规则

1. **只读默认**：`scan/query/report/duplicates/receipts/advise/doctor` 不改用户音频文件、不改标签、不改目录结构。
2. **写操作强制两段式**：
   - `plan` 生成 `plan_id`、影响文件清单、风险等级、每个文件的前后值、输入状态指纹（mtime + size，必要时 hash）。
   - `apply` 必须同时满足：`--confirm`、`plan_id` 存在未过期、所有目标文件指纹未变化、未启用冲突锁。
   - 任一条件不满足返回退出码 10/12，且不得部分执行。
3. **无删除**：CLI 不暴露 `delete`/`rm`；重复清理只走既有隔离/待处理路径，源文件保留可恢复。
4. **安全模式**：CLI 尊重当前曲库/QSettings 的安全模式设置；写操作计划需明确显示 `safe_mode` 状态；安全模式下产物写安全输出目录，不覆盖原件。
5. **可撤销**：每次 `apply` 必须写入现有 journal/回执体系并返回 `batch_id`；`undo` 复用现有撤销校验，返回冲突而不是静默跳过。
6. **计划存储**：首期建议把计划 JSON 存在 `<曲库>/.soniccheck/ai/plans/<plan_id>.json`（带 TTL 与哈希），**不改 `SCHEMA_VERSION=6`**；若后续需要数据库持久化，再评估 schema 7 迁移。
7. **路径与隐私**：
   - 只接受明确存在的目录/文件路径，拒绝 `..` 逃逸；输出报告可脱敏用户目录（`--redact-paths` 可选）。
   - 不输出 API Key、凭据保险箱内容、密钥文件内容；`doctor` 仅报告“已配置/不可用”。
   - 网络/LLM 调用默认关闭；如启用 `--llm`，必须显式授权并走既有 AI 预算确认策略。
8. **并发锁**：同一曲库同时被 GUI/另一 CLI 写入时返回 14；只读查询允许执行但需读取一致性快照。
9. **不自动覆盖**：任何同名冲突必须进入计划风险项，由 `apply` 拒绝或按既有不覆盖策略处理。

---

## 八、报告与建议设计

### 8.1 确定性报告（`report` / `advise` 的事实部分）

建议包含：

- 扫描范围、参数（threads/seconds/fresh/cache 命中）、开始/结束时间、持续时间。
- 六态计数：`true_lossless / suspected_upscale / fake_lossless / lossy_transcode / error / drm`。
- 失败/DRM 列表及原因摘要；高优先级条目（例如置信度假无损、评分异常、重复组）。
- 每行关键字段：文件名、路径、格式/采样率/位深、评分、六态、判定原因、标记、是否缓存命中。
- 报告版本与证据来源：`engine_version`、`schema_version`、规则 ID。

### 8.2 建议结构（`advisory[]`）

```json
{
  "advisory": [
    {
      "id": "adv_001",
      "rule_id": "RULE_FAKE_LOSSLESS_REVIEW",
      "severity": "high",
      "subject": "D:/Music/a.flac",
      "title": "疑似假无损，建议人工复核",
      "evidence": ["-60dB 截止 16000Hz", "评分 42.0"],
      "suggested_action": "查看频谱证据；确认后再决定是否重命名/隔离",
      "confidence": 0.95,
      "source": "rule"
    }
  ],
  "llm_advisory": null
}
```

- 规则建议必须带 `rule_id`、证据与 `source: "rule"`。
- 可选 LLM 建议单独放 `llm_advisory`，标注 `source: "llm"`、模型标识、输入摘要与“仅供建议，不改变判定”；不得写入六态结果。
- 没有证据时输出空建议，不编造；无法判断项列入 `unverified`。

---

## 九、代码架构与复用策略

### 9.1 建议目录

```text
cli/
  __init__.py
  __main__.py
  app.py                 # 命令注册与调度
  args.py                # 参数解析、范围校验
  protocol.py            # envelope / JSONL / schema
  errors.py              # 错误码与退出码映射
  runtime.py             # 路径、锁、配置、ffmpeg/版本上下文
  plan_store.py          # 计划持久化、TTL、指纹校验
  report_builder.py      # 确定性报告与建议聚合
  commands/
    capabilities.py
    doctor.py
    scan.py
    query.py
    report.py
    duplicates.py
    receipts.py
    advise.py
    plans.py
    apply.py
    undo.py
cli_main.py              # 独立 console 入口
tests/
  test_ai_cli_protocol.py
  test_ai_cli_scan.py
  test_ai_cli_query_report.py
  test_ai_cli_plan_apply.py
  test_ai_cli_frozen.py
```

### 9.2 依赖规则

- `cli/` 仅可 import `core/`、`models/` 和标准库/第三方核心依赖；**禁止 import PyQt6、widgets、main_window、app_controllers**。增加静态测试验证 import 树。
- 现有 `main.py` 的 `run_cli` / `run_export_manifest` / `run_verify` / `run_sentinel_cli` 保留兼容入口；内部逐步改为调用 `cli/` 的共享实现，避免两套扫描/导出逻辑。
- 若某个功能仅存在于 `app_controllers.py`（如部分写操作编排），先抽出 Qt-free 服务函数到 `core/` 或新的 `services/` 层，再让 CLI 与 GUI 控制器共同调用；不把 GUI 状态机搬进 CLI。
- 所有文件写操作复用现有 `core/journal.py`、`core/receipts.py`、`core/renamer.py`、`core/tag_renamer.py`、`core/organizer.py` 等，禁止在 CLI 中重新实现一套写逻辑。

### 9.3 打包方案

- 新增 `SonicCheckCLI.spec`，入口 `cli_main.py`，`console=True`，`excludes=['tests']`；**不带 `resources/ffmpeg/`**（2026-12-27 拍板，BL-028 / PRD B-16）：ffmpeg / ffprobe 改为定位同 zip 内 GUI 的 `_internal/resources/ffmpeg/`（`<CLI 目录>/../_internal/...` 与 `<CLI 目录>/../SonicCheck/_internal/...` 两条候选）或系统 PATH / 既有兜底目录，产物约 50MB；必要的 `resources/controls/` 视报告需要再定。
- 独立产物 `dist/SonicCheckCLI/SonicCheckCLI.exe`（推荐先 onedir 独立目录）。
- 发布包可选择：
  - 方案 A：GUI 与 CLI 分两个 zip（`SonicCheck_vX_win64.zip` + `SonicCheckCLI_vX_win64.zip`）；
  - 方案 B：同一 zip 中附 `SonicCheckCLI/` 子目录（体积会增加，需评估）。**已按 PRD B-03 拍板采用本方案**：CLI 不带 ffmpeg 后增量约 50MB，满足 ≤100MB 门槛。
- 无论哪种方案，必须实测**子进程捕获 stdout/stderr** 有效，不能复用当前 `--windowed` 的 stdout 不稳定路径。

---

## 十、分阶段实施路线

> 工期为粗略估算，不含等待用户决策时间；每阶段独立可提交、可回退。

### Phase 0：协议骨架与发现（约 0.5–1 天）

- 建立 `cli/` 包、`cli_main.py`、统一 envelope/error/exit code、JSON 输出与 stderr 隔离。
- 实现 `capabilities`、`version`、`doctor`。
- 新增 `SonicCheckCLI.spec` 基础打包与 `tests/test_ai_cli_protocol.py`。
- 验收：`python -m cli capabilities` 返回合法 JSON；无 PyQt6 import；冻结 console 输出可被 subprocess 完整读取。

### Phase 1：只读扫描/查询/报告（约 1–2 天）

- 抽取/复用现有 `main.py:run_cli` 扫描逻辑为共享服务；`scan` 支持 JSON/JSONL、退出码、`--out`。
- 实现 `query`、`report`（JSON/Markdown，可选 HTML）。
- 保留旧 `--scan` 等参数兼容；补充 CLI 与 GUI/core 判定一致性测试。
- 验收：临时合成音频库上扫描结果六态与 `verdict_for` 一致；`run_all.py` 全绿；冻结 CLI 从任意 cwd 可运行。

### Phase 2：查重、回执与规则建议（约 1–2 天）

- 实现 `duplicates`、`receipts`、`advise`（纯规则建议，不接 LLM）。
- 统一报告摘要、优先级与证据字段；实现 `--redact-paths`。
- 验收：无写操作；建议全部带 `rule_id/evidence/source`；无证据时返回空数组而不是猜测。

### Phase 3：计划/确认/执行/撤销（约 2–4 天）

- 实现 `plan rename/organize/dedupe/tag-write`、`plans`、`show-plan`、`apply --confirm`、`undo`、`cancel-plan`。
- 计划文件存储、TTL、状态指纹校验、并发锁、安全模式与 journal 回执接入。
- 验收：不带 `--confirm` 零写；计划后改文件导致 apply 返回冲突且零写；执行后可 `undo` 恢复；全程不产生删除操作。

### Phase 4：冻结发布与可选 MCP（约 1–2 天，可延后）

- 冻结 `SonicCheckCLI.exe` 冒烟（scan/query/report/plan/apply 的读路径与 dry-run）、发布文档、安装包说明。
- 可选：增加 MCP Server 适配层，将 CLI 命令映射为工具；MCP 只做协议适配，不复制业务逻辑。
- 若用户确认需要 LLM 建议，再接入 `core/ai_*` 与显式预算/确认流程，单独评审。

---

## 十一、测试与验收计划

### 自动化测试

1. **协议契约测试**：所有命令输出通过 JSON Schema 校验；stdout 不含日志污染；错误返回结构一致。
2. **退出码测试**：参数错/无音频/全失败/确认缺失/计划过期/冲突/锁占用逐项断言。
3. **同源一致性**：相同测试库用 `core`/GUI 控制器/CLI 分别扫描，六态计数与关键字段一致。
4. **安全测试**：只读命令前后文件哈希/大小/mtime 零变化；缺 `--confirm` 零写入；计划过期或文件变化拒绝执行；撤销后文件恢复。
5. **并发测试**：两个 CLI/GUI 同时写同一曲库时一个获锁、另一个返回 14；只读不被破坏。
6. **路径与编码**：中文/空格路径、长路径、只读目录、缺失 ffmpeg/ffprobe、损坏状态库。
7. **Import 审计**：`cli/` 不 import PyQt6/widgets/main_window/app_controllers。
8. **冻结版冒烟**：从解压目录、任意 cwd、PowerShell 子进程捕获 stdout/stderr，核对 JSON 与退出码。
9. **回归门禁**：新增测试加入 `tests/run_all.py`，`tests/test_slot_refs.py` 不因新 CLI 破坏；现有 `test_theme_*` 等仍全绿。

### 验收标准（Phase 1 完成时）

- AI 仅凭 `capabilities` 就能知道如何调用 `scan/query/report`。
- `SonicCheckCLI.exe scan <dir> --format json` 返回合法 JSON，含六态计数与逐行结果，退出码符合约定。
- `SonicCheckCLI.exe doctor --dir <lib>` 能报告 ffmpeg/状态库/权限可用性。
- 同一目录下 CLI 判定与 GUI/核心 `verdict_for` 一致，不改变任何源文件。
- 旧 `SonicCheck.exe --scan` 行为不回退。

---

## 十二、风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 写逻辑只在 GUI 控制器中，CLI 重复实现导致口径分叉 | 计划/执行结果与 GUI 不一致 | Phase 3 前先抽 Qt-free 服务层；CLI 只编排服务；补同源契约测试 |
| 冻结窗口 exe stdout 被吞 | AI 拿不到结果 | 独立 console `SonicCheckCLI.exe`；用 subprocess 真实捕获测试；保留 `--out` 兜底 |
| 计划生成后文件变化 | 误改用户文件 | 计划记录 mtime/size/hash 指纹，apply 前逐项校验，不一致直接拒绝 |
| 并发 GUI/CLI 写同一曲库 | 状态库锁冲突/数据损坏 | 曲库级锁文件 + 退出码 14；只读快照；原子写 |
| AI 误用写命令 | 误重命名/整理 | 默认只读；plan/apply 分离；必须 `--confirm`；复用安全模式、备份、journal、撤销 |
| 计划持久化改动 `SCHEMA_VERSION=6` | 触发数据库迁移风险 | 首期计划文件落 `.soniccheck/ai/plans/`，不改 schema；数据库持久化另行评审 |
| 报告含敏感路径/密钥 | 隐私泄漏 | `--redact-paths`；禁止输出密钥/保险箱；日志脱敏；doctor 不返回凭据值 |
| LLM 建议被误当成判定 | 用户误解 | 事实/建议字段分离；advisory 标注 source/evidence；LLM 默认关闭 |
| 命令行参数膨胀/兼容冲突 | 旧脚本失效 | 新旧入口分离；旧 `--scan` 等参数保持；新命令统一 `ai` 风格或子命令；加兼容测试 |

---

## 十三、待拍板决策

1. **版本归属**：作为 v3.2.0 独立里程碑，还是先做 v3.1.x 小版本？建议 v3.2.0。
2. **CLI 名称**：`SonicCheckCLI.exe` 独立程序（推荐），还是 `SonicCheck.exe ai ...` 同程序？
3. **发布形态**：GUI 与 CLI 分两个 zip，还是同一 zip 附 `SonicCheckCLI/` 子目录？
4. **计划存储**：首期文件式计划（不改 schema 6，推荐），还是直接入库升级 `SCHEMA_VERSION=7`？
5. **建议层范围**：首期只做规则建议（推荐），还是同时接入 LLM 建议（需另评预算、隐私与确认流程）？
6. **写操作首期范围**：只开放 rename/organize，还是同时开放 dedupe/tag-write？建议先 rename/organize + undo，dedupe/tag-write 后续追加。
7. **MCP 适配**：是否在 CLI 稳定后提供 MCP Server，供具体 AI 客户端直接工具调用？

**拍板状态（2026-12-27）**：以上 7 项按 PRD §8 的默认建议执行（ROADMAP §4 Q4）。追加 Q8~Q11：CLI 不带 ffmpeg（BL-028 / PRD B-16）；`E_FFMPEG_MISSING` 退出码 13；`E_INTERRUPTED` 退出码 130；部分失败新增 `E_PARTIAL_FAILED` + 退出码 6（`scan` / `apply` 通用）。详见 [ROADMAP_v3.1.1-v3.2.0.md](ROADMAP_v3.1.1-v3.2.0.md) §4。

**Phase 3 拍板追加（2026-12-27，详见 `docs/tasks/TASK_AI_CLI_Phase3.md`）**：Q-01 `cancel-plan` 标 `cancelled` 保留计划文件；Q-02 其余 GUI 写入口（去重 / 隔离 / 还原 / 歌单 / 格式解锁）同期不加锁（已知边界）；Q-03 `undo` 执行需 `--confirm` 并提供 `--dry-run`；Q-04 新增 `E_PLAN_INVALID`（13）；Q-05 GUI 五处写入口切服务层作 Step 5 独立提交；Q-06 TTL 默认 1440 分钟；Q-07 安全模式 `undo` 执行拒绝（12，`--safe-mode off` 放行、`--dry-run` 不受限）；Q-08 整批 `undo` 补齐四类跳过明细。

---

## 十四、下一步

1. 审阅本计划书并拍板第十三节决策项。（**已完成**：§十三 7 项 + Q8~Q11 均已于 2026-12-27 拍板）
2. 拆出 `docs/tasks/TASK_AI_CLI_实施.md`（或直接在本文件追加实施清单），按 Phase 0 → Phase 1 开工。
3. Phase 0 首个交付：可运行的 `SonicCheckCLI.exe capabilities/version/doctor` + JSON envelope 契约测试；确认 stdout/stderr 和冻结打包行为后，再进入扫描命令。