# 任务书：v3.3.0 BL-008 六态契约迁移（Step 0 只读设计 · 硬门）

> 状态：**只放行 Step 0（只读设计，2026-12-30）；Step 1–3 未放行**（待顾问席复审本设计后另行批准）｜规模：**L**｜目标版本：**v3.3.0**（新功能批次，不混 v3.2.2 补丁）
> 依据：顾问席评审 Q2 / Q3 / Q6（2026-12-30）+ 所有者 2026-12-30「按推荐」预确认（§6）
> 关联：`docs/tasks/PLAN_v0.2_后续计划.md`、`docs/design/VERDICT_STATES.md`、`docs/tasks/PRD_v3.2.0_AI接入CLI.md`（AC-P1-3 冲突）、`docs/tasks/BACKLOG.md`（BL-008）、`core/verdicts.py`
> 基线：**执行前重新锁定 HEAD**（记录时点 2026-12-30 `main@11e3830`，不写死领先数）。

---

## 1. 背景

BL-008 的本意是让「六态」（true_lossless / suspected_upscale / fake_lossless / lossy_transcode / error / drm）在 CLI、GUI、自然语言查询、CSV / HTML 导出各面口径一致。

评审指出：v0.1 把 BL-008 写成「二态 → 六态契约迁移」**不准确**——CLI 的 `query` / `plan` / `report` 三处**已经是六态精确**，真正还是二态 / 聚合的是 GUI 表格筛选、GUI 导出范围、自然语言过滤、CSV、旧 `export --format html` 与顶栏计数。所以 BL-008 不是单向把二态改六态，而是**「保留聚合口径 + 新增六态精确口径」双轨**：两个名字、两套入口不得混用。

## 2. 目标

1. **现状矩阵（as-built）**：各消费面的口径 / 键 / 依据 → §4（Step 0 产出）。
2. **统一契约**：六态精确 vs 两侧聚合的定义、过渡态排序与分母、共享稳定排序、CSV / HTML 两条路径 → §5（Step 0 产出，待复审）。
3. **分步计划与验收**：Step 1–3 的内容、每步「新增测试 + 旧行为回归 + 独立停点」→ §7。
4. **待拍板项**：Step 0 要写死的口径 → §6。

## 3. 范围

### Step 0（**本次唯一放行**，只读，不改任何代码 / 文档）

- 只读勘察这些文件（已做，见 §4）：`core/verdicts.py`、`cli/commands/query.py`、`cli/commands/_write.py`、`cli/commands/report.py`、`cli/commands/export.py`、`core/html_report.py`、`core/csv_exporter.py`、`core/query_filters.py`、`widgets/result_model.py`、`app_controllers.py`、`main_window.py`、`cli/protocol.py`、`cli/library.py`、`cli/errors.py`。
- 产出：本文件 §4 矩阵 + §5 契约 + §6 Q 表 + §7 分步计划。
- 交顾问席复审；**复审通过前不写代码**。

### Step 1–3（未放行，仅写计划）

- **Step 1（core + CLI）**：聚合筛选参数、PRD 修正、`CLI_SCHEMA_VERSION` 1.0→1.1、旧输出快照比对。
- **Step 2（GUI）**：表格筛选文案 + 新增 4 个精确项、导出范围谓词、顶栏卡消歧、共享排序、自然语言 `verdict_keys`。
- **Step 3（总验收）**：CSV / HTML 两条路径收口 + 全量门禁 + 动态审计 + 冻结包 + 文档（`AI_CLI.md` / `PRD` / `VERDICT_STATES.md` / release notes）。

## 4. 现状矩阵（Step 0 只读产出，2026-12-30）

| 消费面 | 现状口径 | 键 / 谓词 | 过渡态 / 分母 | 依据 |
|---|---|---|---|---|
| CLI `query --verdict` | **六态精确** | `row.get("verdict") not in verdicts` 才过滤；值域 = 六态机器键 | 只统计库里 analyzed 的曲目；state DB **无 error 行**（见下） | `cli/commands/query.py:29` |
| CLI `plan … --verdict`（范围） | **六态精确** | `verdict_key(item) not in wanted` 才过滤；`load_items` 与 `plan dedupe` 共用 `item_matches_filters` | 同上 | `cli/commands/_write.py:115` |
| CLI `report`（json / md / html） | **六态** | `verdict_counts` 六态键；总/已处理/未处理分母另有统计 | 分母 `total_analyzed` 等 | `cli/commands/report.py`（`build_report_doc`） |
| CLI `export --format html` | **旧 HTML 二态** | `core/html_report.py` `is_fake` 二分、`fake-row` 钩子；与 `report --format html` 是**两条路径** | — | `cli/commands/export.py:126` |
| CLI `export --format csv` | 旧 CSV（二态列） | `core/csv_exporter.py` 只导 `STATUS_DONE` / `STATUS_DRM`；**error 行被排除** | 失败行不进 CSV | `core/csv_exporter.py:74-75` |
| GUI 结果表筛选（只看真 / 假无损） | **聚合** | `StatusKind.TRUE` = 真无损 + 疑似升频；`StatusKind.FAKE` = 假无损 + 有损转码 | 过渡态（analyzing / pending / cancelled）单独状态 | `widgets/result_model.py:375-380`、`core/verdicts.py:44-56` |
| GUI 导出范围（仅真无损 / 仅假无损） | **聚合** | `not i.is_fake` / `i.is_fake` | — | `app_controllers.py:995-998` |
| GUI 旧 HTML 报告导出 | **二态** | `fake = [i for i in done if i.is_fake]`；证据卡「假无损 / 真无损」 | — | `core/html_report.py:133、144、242` |
| 自然语言查询过滤 | **二态** | `is_fake` + `upscale_only` | — | `core/query_filters.py:273-274、295-296` |
| 顶栏「真无损」计数卡 | **严格六态**（`verdict_for(i)[0] == "真无损"`），与表格「只看真无损」聚合口径不一致 | 严格真无损 | — | `main_window.py:1265-1278` |
| 只读查询的「零写」边界 | `connect_readonly` 遇坏库会 `_heal_corrupt_db` 隔离重建（写 `.soniccheck`） | — | 非严格只读 | `cli/library.py:73-102` |
| LLM 错误码 | `E_LLM_UNAVAILABLE = (21, True, …)`，`retryable=True` 写死 | — | — | `cli/errors.py:44` |
| CLI 协议版本 | `CLI_SCHEMA_VERSION = "1.0"` | — | — | `cli/protocol.py:30` |

**六态 / 过渡态定义（`core/verdicts.py`，单一定义源）**

- `VERDICT_KEYS = ("true_lossless", "suspected_upscale", "fake_lossless", "lossy_transcode", "error", "drm")`
- `TRANSITIONAL_KEYS = ("analyzing", "pending", "cancelled")`
- `ALL_VERDICT_KEYS = VERDICT_KEYS + TRANSITIONAL_KEYS + ("unknown",)`
- 既有聚合语义（GUI `kind_of`）：`TRUE` = true_lossless + suspected_upscale；`FAKE` = fake_lossless + lossy_transcode；**error / drm 不属于任何一侧聚合**。

## 5. 契约草案（Step 0 产出，待顾问复审）

### 5.1 原则

1. **聚合口径保留，精确口径新增**；两个名字不得混用：聚合叫 `true_side` / `fake_side`，精确叫六态机器键。
2. **CLI `--verdict` 保持六态精确**（现状已精确，不得改成聚合；单值 `fake_lossless` 只回假无损）。
3. **共享谓词**：所有「聚合 / 精确」判定统一从 `core/verdicts.py` 导出（如 `verdict_key` / `kind_of` / 六态稳定序），GUI / CLI / 查询过滤器不得各自写一份。
4. **过渡态**：`analyzing` / `pending` / `cancelled`（及 `unknown`）**不进六态合计**，单独计数、单独分母；排序排在六态之后（单独定序）。
5. **兼容优先**：旧 CSV 默认输出、旧 HTML 钩子（`fake-row`）、旧 `is_fake` / `upscale_only` 语义都不得被破坏。

### 5.2 CLI（Step 1）

| 项 | 契约 |
|---|---|
| `--verdict` | 保持六态精确（`query` / `plan …` / `report`），不改语义 |
| `--verdict-group` | **新增**：`true_side \| fake_side`，聚合筛选；`true_side` = true_lossless + suspected_upscale，`fake_side` = fake_lossless + lossy_transcode |
| 组合 | `--verdict` 与 `--verdict-group` 同时给：Step 0 要写死（建议交集 = 空集或报 `E_BAD_ARGS`；见 §6 Q-B1） |
| `report` | 六态 `verdict_counts` 基础上是否加组汇总（建议加 `verdict_group_counts`，非破坏性字段，见 §6 Q-B2） |
| `capabilities` | 声明 `--verdict-group` 参数与值域；`conventions` 补精确 / 聚合口径说明 |
| 协议版本 | `CLI_SCHEMA_VERSION` `1.0` → `1.1` |
| PRD | 修 AC-P1-3 措辞（单值 `fake_lossless` 只回假无损）+ 补单值回归 |

### 5.3 GUI（Step 2）

| 项 | 契约 |
|---|---|
| 表格旧聚合入口 | 保留，改文案：「真无损侧（含疑似升频）」「假无损侧（含有损转码）」 |
| 新增 4 精确项 | 严格真无损 / 疑似升频 / 假无损（狭义）/ 有损转码 |
| 导出范围 | 与表格同一套谓词（六态精确 + 两侧聚合） |
| 顶栏「真无损」卡 | 与表格筛选消歧：文案标「严格真无损」或加 tooltip 说明（见 §6 Q-G1） |
| 排序 | 共享 `core/verdicts.py` 的稳定六态排序；过渡态单独定序、单独分母 |
| 自然语言查询 | 白名单 `verdict_keys`（六态键）；兼容 `is_fake` / `upscale_only`；与旧过滤组合 = **交集** |

### 5.4 CSV（Step 3）

- 旧 CSV 默认输出**不变**（列名 / 顺序 / 行集合）。
- 新增**显式**六态完整导出模式（CLI 新参数 / GUI 新选项，见 §6 Q-C1）。
- error 行口径：**GUI 内存结果可纳入；CLI 状态库不入 error 行**（`report` notes 已写明）——Step 0 写死进契约。

### 5.5 HTML（Step 3，两条路径分开）

| 路径 | 现状 | 契约方向 |
|---|---|---|
| `report --format html`（CLI） | 六态 | 保持；补过渡态 / 分母口径说明 |
| `export --format html` 与 GUI HTML 导出 | 旧 `core/html_report.py` 二态（`is_fake` 二分、`fake-row`） | 待 Step 0 写死：保留 `fake-row` 钩子不变、新增 `data-verdict` 属性 / 六态汇总区（见 §6 Q-H1） |

### 5.6 兼容验收

- Step 1 前采集「旧输出快照」：`query`（单值 `fake_lossless` 等）/ `report`（json）/ `export --format csv` / `export --format html` 的现状输出，作为回归比对基线。

## 6. 待拍板 / 预确认（所有者 2026-12-30 已「按推荐」预确认，复审时如有改动以复审为准）

| # | 问题 | 预确认口径（推荐） | 状态 |
|---|---|---|---|
| Q-A1 | `--verdict` 是否改成聚合？ | **不改**，保持六态精确；聚合走新增 `--verdict-group true_side\|fake_side` | 已预确认 |
| Q-A2 | 旧 CSV 默认怎么处理？ | **不动**；新增显式六态导出模式 | 已预确认 |
| Q-A3 | 过渡态进不进六态合计？ | **不进**；单独定序、单独分母 | 已预确认 |
| Q-A4 | 协议版本与归属 | `CLI_SCHEMA_VERSION` 1.0 → 1.1；BL-008 归 **v3.3.0**；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不动 | 已预确认 |
| Q-B1 | `--verdict` 与 `--verdict-group` 同时出现 | 待 Step 0 写死（建议：两者互斥，同给报 `E_BAD_ARGS`） | 待复审 |
| Q-B2 | `report` 是否增加聚合组计数 | 待 Step 0 写死（建议：新增非破坏性字段 `verdict_group_counts`） | 待复审 |
| Q-G1 | 顶栏「真无损」卡与表格聚合筛选如何消歧 | 待 Step 0 写死（建议：卡片文案改「严格真无损」+ tooltip 解释与「真无损侧」差） | 待复审 |
| Q-C1 | 显式六态导出模式的入口形态（CLI 参数名 / GUI 选项） | 待 Step 0 写死 | 待复审 |
| Q-H1 | `export --format html` / GUI HTML 是否迁移六态 | 待 Step 0 写死（建议保留 `fake-row` 钩子、新增 `data-verdict`） | 待复审 |

## 7. 分步计划（每步：新增测试 + 旧行为回归 + 独立停点）

| Step | 内容 | 新增测试 | 旧行为回归 | 停点 |
|---|---|---|---|---|
| **Step 0**（放行） | 只读设计：§4 矩阵 + §5 契约 + §6 Q 表 | 无（不改代码） | 无 | **交顾问复审，通过前不写代码** |
| **Step 1** | core + CLI：`verdict_group` 参数、`capabilities`、`CLI_SCHEMA_VERSION` 1.1、PRD AC-P1-3 修正 | 新增 `--verdict-group` 正 / 负例；单值 `fake_lossless` 回归（PRD 冲突项）；`query.py` / `_write.py` 谓词测试 | 旧输出快照比对（query / report / export csv / export html）；`test_ai_cli_protocol.py` / `test_ai_cli_phase1.py` / `phase3` / 冻结 49 重跑 | 独立停点：Step 1 验收报告 → 等批准再进 Step 2 |
| **Step 2** | GUI：表格筛选文案 + 4 精确项、导出范围谓词、顶栏消歧、共享排序、NL `verdict_keys` | 新增精确 / 聚合筛选测试；NL `verdict_keys` 白名单 + `is_fake` / `upscale_only` 兼容 + 交集 | 既有 GUI 测试回归（`test_theme_*` / `test_gui_write_ops` 等） | 独立停点：Step 2 验收报告 |
| **Step 3** | CSV / HTML 收口 + 总验收 | 显式六态 CSV 导出；HTML 双路径 | 旧 CSV 默认逐字节 / 行集合不变；全量门禁 61 套件；动态审计 60 入口；冻结包重打 + 冻结 49；文档收尾（AI_CLI / PRD / VERDICT_STATES / release notes） | 总验收报告 → 交所有者决定发版 |

## 8. 验收标准

- Step 0：矩阵与代码行号可复核；§5 契约无内部矛盾；§6 每个 Q 都有结论或推荐。
- Step 1：`--verdict fake_lossless` 单值只回假无损（旧 PRD AC-P1-3 冲突项回归）；`--verdict-group true_side` 与 `fake_side` 结果 = 两组六态键并集且互不相交；旧输出快照仍一致（除新增字段外）。
- Step 2：GUI 旧聚合入口文案已改、4 精确项可用、导出范围同谓词、顶栏与表格消歧。
- Step 3：旧 CSV 默认不变；全量门禁 + 动态审计 + 冻结包全绿；文档口径一致。

## 9. 不变量

- `core/analyzer.py` 零改动；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变。
- `--verdict` 精确语义不得改；旧 CSV 默认不得改；旧 `is_fake` / `upscale_only` / `fake-row` 兼容面不得破。
- 不做 BL-006 / BL-007 / BL-016 / BL-020（各有归属）。
- 只显式 `git add <文件>`；不碰 `docs/skill/`、`ui-design-runs/`；不推 gitee。

## 10. 实施记录

| 日期 | Step | 结果 |
|---|---|---|
| 2026-12-30 | Step 0 | 只读勘察完成，§4 矩阵 / §5 契约 / §6 Q 表起草（本文件）→ 待提交 → 交顾问席复审；Step 1–3 未放行 |
