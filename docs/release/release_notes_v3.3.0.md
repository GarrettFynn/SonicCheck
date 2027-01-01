# SonicCheck v3.3.0 发布说明（草稿：BL-008 六态契约迁移）

> 状态：**待发版草稿（2027-01-01；未提交、未推送、未发版）**——Step 1（core + CLI）已提交并推送 `10cc222`；Step 2（GUI）已提交并推送 `371fe16` + `265d8f4`（origin / GitHub；GitHub Actions `tests` run `53122066511` success；AtomGit 同步被限流仍停 `10cc222`）；Step 3（CSV / HTML 总验收）已在本地完成实施与总验收，尚未提交、推送或打 tag / Release。正式发布前请按文末「发版待办」补齐版本号、安装包与链接。
> 本版主题：**六态契约迁移（BL-008）——保留旧聚合 / 旧导出兼容面，同时新增六态精确口径**。
> 不变量：`core/analyzer.py` 零改动、判定口径未变（`ENGINE_VERSION=1`）；状态库 schema 未变（`SCHEMA_VERSION=6`）；CLI 命令面 18 命令 / 26 错误码 / 退出码表不变；**`CLI_SCHEMA_VERSION` 由 `1.0` 升为 `1.1`**；`APP_VERSION` 当前仍为 `3.2.2`（升版与发版另批，尚未执行）；README 仍标注「当前正式发布版本 v3.2.2」。

---

## 🧩 变更总览

| 面 | 变更 |
|---|---|
| core | `core/verdicts.py` 新增两侧聚合组、聚合计数、共享排序位次、严格六态谓词与文案常量；旧 `verdict_key` / `verdict_counts` 未改 |
| CLI | `query` / `plan rename\|organize\|dedupe` 新增 `--verdict-group true_side\|fake_side`（与 `--verdict` 互斥）；`report` 文档新增 `verdict_group_counts`；`export --format csv` 新增 `--verdict-csv legacy\|six`；协议 1.1、`capabilities.conventions.verdict_groups` |
| GUI | 结果表筛选改双轨（两侧聚合 + 4 精确项）与共享六态排序；顶栏双卡改名「严格真无损」/「假无损侧」+ 可见口径；导出范围改严格谓词（M-1 行为修正）；自然语言查询支持 `verdict_keys`；CSV 导出新增模式选择对话框 |
| CSV | 默认 `legacy` 旧 17 列 / 旧行集合逐字节不变；`six` 追加 `verdict_key` / `verdict_label` / `verdict_group` 3 列（20 列） |
| HTML | 旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row`、证据卡标题、`_CSS` 全部保留；新增独立六态汇总区 `#verdict-six-summary` 与明细行 `data-verdict` |

## 🛠 新功能与口径

### 1. 双轨六态契约（`core/verdicts.py`）

- 六态键不变：`true_lossless` / `suspected_upscale` / `fake_lossless` / `lossy_transcode` / `error` / `drm`；过渡态 `analyzing` / `pending` / `cancelled`；兜底 `unknown`。判定原因优先级仍是 `24bit` / `DR仅` 优先于 `截止` / `截断`。
- 新增聚合组（**仅对 `STATUS_DONE` 行成立**）：
  - `true_side = true_lossless + suspected_upscale`；
  - `fake_side = fake_lossless + lossy_transcode`；
  - `error` / `drm` / `unknown` / 过渡态**不进两组**。
- 新增 `verdict_group_of` / `verdict_group_counts`（固定两键），旧 `verdict_counts` 键形与 extra / unknown 行为不变；新增 `verdict_sort_rank`（共享稳定排序位次）、`verdict_matches_filter`（严格六态谓词）与 GUI 筛选文案常量。

### 2. AI CLI（协议 1.1）

- `CLI_SCHEMA_VERSION`：`1.0` → **`1.1`**。旧输出快照仅在批准白名单内变化（协议版本、`verdict_group` 能力与 filters 回显、`verdict_group_counts`、`--verdict-group` 参数声明）；`report --format md/html` 与 `export --format md` 的版本行同步显示 `1.1`。
- `query <dir> --verdict-group true_side|fake_side`：按聚合组筛选；`plan rename|organize|dedupe` 同样支持（`plan tag-write`、`report`、`export` 没有该参数）。
- `--verdict` 与 `--verdict-group` 同给 → 退出码 2 / `E_BAD_ARGS`，`error.details` 固定 `param="--verdict-group"`、`conflict_with="--verdict"`。
- `report` 文档新增 `verdict_group_counts`：与 `verdict_counts` 同一行集派生；在 `report` 任意格式的 `envelope.data`、`report --out` JSON、`export --format json --out` 文件可见；`report --format md/html` 正文与 `export` stdout data / csv / html 文件不含。
- `capabilities.conventions` 新增 `verdict_groups`，声明两组及各自包含的六态键。

### 3. GUI

- **结果表筛选**：聚合项文案改为「真无损侧（含疑似升频）」「假无损侧（含有损转码）」；新增 4 个精确项「严格真无损」「疑似升频」「假无损（狭义）」「有损转码」；第 4 列排序改用共享 `verdict_sort_rank`；筛选按 `verdict_key` 精确并与搜索交集。
- **顶栏双卡消歧（M-5）**：标题「真无损」→「严格真无损」、「疑似假无损」→「假无损侧」；界面直接显示口径 `口径：总曲目 = 严格真无损 + 疑似升频 + 假无损侧`（不是只放 tooltip），另附可访问说明；保留 4 张统计卡与旧计算行为。
- **自然语言查询**：`core/query_filters.py` 带 `verdict_key`，`matches` 支持 `verdict_keys` 白名单交集；`core/ai_advisor.py` 的查询提示与回复清洗加入 `verdict_keys`；旧 `is_fake` / `upscale_only` 兼容保留。

### 4. CSV 导出双模式（M-6）

- CLI：`export <dir> --format csv --out <path>` 新增 `--verdict-csv legacy|six`，默认 `legacy`：
  - `legacy`（默认）：旧 17 列 `CSV_COLUMNS` + 旧行集合（`STATUS_DONE` + `STATUS_DRM`），输出与旧版逐字节一致；
  - `six`：旧 17 列后**按固定顺序追加** `verdict_key` / `verdict_label` / `verdict_group`（共 20 列）。`verdict_key = verdict_key(item)`（未知兜底 `unknown`）；`verdict_label` 为对应中文标签（未知兜底「未知」）；`verdict_group` 仅 `STATUS_DONE` 行取 `true_side` / `fake_side`，其余为空串。CLI `six` 行集合 = done + DRM（状态库无历史 error 行）。
  - 非 CSV 格式（json / md / html）**显式**传入 `--verdict-csv legacy` 或 `--verdict-csv six` 一律报 `E_BAD_ARGS`（退出码 2，`details.param="--verdict-csv"`）且不写文件；省略该参数时照常忽略。
- GUI 导出 CSV：在「有 done 行」检查之后、保存路径对话框之前弹出导出模式二选一，默认第 0 项「旧版兼容（旧列＋旧行集合）」，另一项「六态完整（追加 verdict_key / verdict_label / verdict_group）」；取消不写文件。GUI `six` 行集合 = done + DRM + 当前内存 error 行（`item_to_row` 新增 `STATUS_ERROR` 空白模板：仅文件名与完整路径非空，其余空串）。
- `export` stdout 的 `data` 未新增字段（旧快照不变）。

### 5. HTML 报告追加式六态区（M-7）

- `core/html_report.py` 保留旧 6 张汇总卡 DOM / 文案 / 计数、明细行旧 class（`fake-row` / `err-row` / 空类）、证据卡标题（「假无损 / 真无损」）与 `_CSS` 原文不变。
- 在旧汇总卡之后、`<h2>明细</h2>` 之前新增独立六态汇总区 `<section id="verdict-six-summary" data-section="verdict-six">`：
  - 6 个 `<li data-verdict="<key>" data-count="N">` 按固定六态序（含 0）；
  - `六态合计 N（不含过渡态与 unknown）`；
  - 过渡态计数 >0 时输出 `data-transitional="<key>" data-count="N"` 列表；其他项 >0 时输出 `data-other-count`。
- 明细每行新增 `data-verdict="<verdict_key>"`（旧 class 保留）。GUI HTML 导出与 `export --format html` 同享；`report --format html` 是另一条路径，不受影响。

## ⚠ 行为修正与兼容性提示

- **GUI 导出范围（M-1，行为修正，不是纯兼容变更）**：旧「仅真无损」使用 `not is_fake`，会混入 DRM 行、分析中 / 等待 / 已取消行与 error 行，并不等于 `StatusKind.TRUE`；本版废除该谓词，改用严格 `true_lossless`。**副作用：选择「严格真无损」导出时会少掉上述行（有意排除）**，请勿据此认为旧选择集合完全不变；需要旧二态列 / 旧行集合时，CSV 默认 `legacy` 保持逐字节不变。
- **CLI 协议升版**：`schema_version` 由 `1.0` 升 `1.1`；对协议版本做精确断言的调用方需同步更新；其余旧字段语义不变。
- **旧兼容面保留**：`--verdict` 六态精确、旧 CSV 默认、旧 HTML 6 卡 / `fake-row` / 证据卡标题、`verdict_counts`、`is_fake` / `upscale_only`、`render_markdown` / `render_html` 均未改。
- **AtomGit 镜像暂未同步 Step 2**：手动 Pull 被限流（「请勿频繁操作，请103分钟后再试」）；AtomGit / gitcode `main` 仍为 `10cc222`，待冷却后重试；Step 3 尚未推送。

## ✅ 验收记录（2027-01-01，本地）

- **专项套件**：`tests/test_bl008_step1.py` 61/61、`tests/test_bl008_step2.py` 55/55、`tests/test_bl008_step3.py` 35/35（含共享 golden fixture：六态 + 三种过渡态 + `unknown` + DRM + `24bit+截断` 优先级）。
- **AI CLI 回归**：`test_ai_cli_protocol.py` 157/157、`test_ai_cli_phase1.py` 174/174、`test_ai_cli_phase2.py` 87/87、`test_ai_cli_phase2b.py` 86/86、`test_ai_cli_phase3.py` 374/374、`test_ai_cli_frozen.py` 51/51。
- **全量门禁**：`tests/run_all.py` **64 个测试套件全部通过**（Python 3.11）。
- **动态审计**：`dev/audit_slots_dynamic.py` **60 个用户入口全部无异常**。
- **冻结 CLI**：`dist/SonicCheckCLI` 已重打（PyInstaller 6.21.0 / Python 3.11.9），113 文件 / 51.3 MB，不带 ffmpeg / ffprobe；`SonicCheckCLI.exe version` 报 `app_version 3.2.2`（因 `APP_VERSION` 未升）、`engine_version 1`、`schema_version 6`、`cli_schema_version 1.1`。
- **提交面**：当前 `HEAD=265d8f44c2559638651060ba94eb0266e7fd69e1`（origin / github 同步；Step 2 后）；Step 3 改动（代码 / 测试 / 文档）停在本地工作树，未提交、未推送。

## ⚠️ 已知问题与边界

- **Step 3 尚未提交 / 推送 / 发版**：`APP_VERSION` / `_FALLBACK_APP_VERSION` 仍为 `3.2.2`，README / `使用说明.txt` 仍描述正式版 v3.2.2；本说明是待发版草稿，尚无 v3.3.0 安装包、校验和、tag 或 Release 链接。
- **AtomGit / gitcode 滞后**：main 停 `10cc222`；需等限流窗口结束后手动同步，不绕过。
- **BL-006**：建议层不接 LLM（`advise` 纯规则，`llm_advisory` 恒 `null`），本版未做。
- **BL-007**：MCP 适配层未做；`connect_readonly` 遇坏库自愈（写 `.soniccheck`）的非严格只读边界仍在（BL-007 前须修）。
- **跨库查重**仍未迁移六态（`core/cross_dupes.py` 使用 `is_fake` 布尔）。
- 非套件脚本 `dev/m46_gui_test.py` 仍为旧筛选文案 / 索引（未纳入门禁，未同步）。
- `docs/skill/`、`ui-design-runs/` 未入库；Gitee 继续弃用，不推送也不发布。

## 📋 发版待办（另批，未执行）

1. 所有者批准 Step 3 提交 / 推送（origin + GitHub，AtomGit 冷却后同步）。
2. `APP_VERSION` / `_FALLBACK_APP_VERSION` 升 `3.3.0`，重打 GUI + CLI 包并复跑全量门禁、动态审计、冻结测试。
3. 更新 README / `使用说明.txt` / `docs/handoff/INDEX.md` 的发版口径，补充本说明的发布状态、安装包名称 / 大小 / SHA256、GitHub / AtomGit Release 链接。
4. 另批打 `v3.3.0` tag、发布 GitHub Release 与 AtomGit 镜像附件。

## 📚 相关文档

- 任务书：[TASK_v3.3.0_BL-008_六态契约迁移.md](../tasks/TASK_v3.3.0_BL-008_六态契约迁移.md)（v2 + 实施记录 §10）
- 设计：[AI_CLI.md](../design/AI_CLI.md)（v3.3.0 BL-008 as-built）、[VERDICT_STATES.md](../design/VERDICT_STATES.md)（§7 as-built）
- 需求与登记：[PRD_v3.2.0_AI接入CLI.md](../tasks/PRD_v3.2.0_AI接入CLI.md)（v1.5，AC-BL008-1~6）、[PLAN_v0.2_后续计划.md](../tasks/PLAN_v0.2_后续计划.md)、[BACKLOG.md](../tasks/BACKLOG.md)（BL-008）、[INDEX.md](../handoff/INDEX.md)（续二十九）
- 上一已发布版本：[release_notes_v3.2.2.md](release_notes_v3.2.2.md)
