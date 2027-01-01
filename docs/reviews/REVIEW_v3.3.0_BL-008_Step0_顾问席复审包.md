# BL-008「六态契约迁移」Step 0 设计稿 · 顾问席复审包

> **提交**：主脑席（执行层） → 顾问席（独立复审）｜**整理日期**：2027-01-01｜**状态**：已复审（2027-01-01，有条件通过；结论见 §12）
> **复审对象**：`docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md` §4–§7（Step 0 只读设计稿 v1；blob `f79cf12a5fcbff2d480080b3c1861db28cc82fb3`）
> **复审后**：任务书已按顾问席 M-1~M-7 修订为 v2（工作树现行稿 blob `4c25fcf80ab66764c180741051322f83a1ae6781`，未提交，落地对照见任务书 §11；该 blob 含实施前 md/html 版本行文案勘误与 Step 1 实施记录，见任务书 §10）
> **基线**：`main@fddb74fbf5a7ab66c57b0d743f42dceff8ce302f`（local = origin = github = atomgit 四端一致）；复审时工作树未跟踪：本复审包 `docs/reviews/REVIEW_v3.3.0_BL-008_Step0_顾问席复审包.md`、`docs/skill/`、`ui-design-runs/`（本包自身未跟踪，归档时不与后续业务代码提交混在一起）；Step 1 实施后新增改动 / 未跟踪文件见任务书 §10
> 本包所有代码行号均按上述 HEAD 在 2027-01-01 只读实测，可直接回仓库核对
> **边界**：Step 0 是**只读设计**；提交复审时 **Step 1–3 均未放行**；复审结论见 §12（Step 1 附条件放行，Step 2 / Step 3 未放行；不授权提交、推送或发版）

---

## 0. 一页速览（30 秒）

| 项 | 内容 |
|---|---|
| **审什么** | BL-008 六态契约迁移的 Step 0 设计稿四件：① 现状矩阵（as-built，13 个消费面）② 六态 / 聚合 / 过渡态契约草案 ③ 5 个待复审 Q ④ 分步计划（Step 1–3，各带「新增测试 + 旧行为回归 + 独立停点」） |
| **要你给什么** | ① 总结论：通过 / 有条件通过 / 不通过；② 5 个 Q 的逐项结论（Q-B1 / Q-B2 / Q-G1 / Q-C1 / Q-H1）；③ 必须修改项（编号、最小化）；④ 可选建议；⑤ 是否放行 Step 1 |
| **已拍板、不重开** | 所有者 2026-12-30「按推荐」预确认：Q-A1 `--verdict` 保持六态精确（不改聚合）、聚合另走新参数 `--verdict-group true_side\|fake_side`；Q-A2 旧 CSV 默认不动 + 新增显式六态导出；Q-A3 过渡态不进六态合计（单独定序、单独分母）；Q-A4 `CLI_SCHEMA_VERSION` 1.0→1.1、BL-008 归 v3.3.0、`ENGINE_VERSION=1` / `SCHEMA_VERSION=6` 不动 |
| **硬边界** | 不改 `core/analyzer.py`；不破 `is_fake` / `upscale_only` / `fake-row` 兼容面；不做 BL-006 / BL-007 / BL-016 / BL-020；不推 gitee |
| **本次整理补充** | ① 两处行号级更正（§3.1 C-01、C-02）+ 一条口径提示（C-03）；② Q-C1 原任务书没给推荐，本包补了一个建议口径（§6）——请一并裁定 |

---

## 1. 复审范围

| 在范围（请审） | 不在范围（不用看） |
|---|---|
| 现状矩阵是否与代码一致、可复核；契约有无内部矛盾、是否破兼容面；5 个 Q 的推荐口径；分步计划 / 验收 / 停点是否可执行；不变量是否被违反 | Step 1–3 具体实现与代码质量；BL-006 / BL-007 / 其它条目；v3.2.2 发版本身 |

背景一句：v3.2.2 合并补丁已发布并收尾（四端 main `fddb74f`，tag `v3.2.2`，GitHub / AtomGit Release 与附件均就绪）；按 `PLAN_v0.2_后续计划.md` 的拍板路线，P0 收口、P0-B 发版均已完成，**P1 = 本次 BL-008 Step 0 只读设计（硬门）**；复审通过前不进 P2（Step 1–3 编码）。

---

## 2. 上一轮评审「六条必须修改项」的落点（衔接核对）

| # | 上轮评审要求（2026-12-30） | 本批落点 |
|---|---|---|
| 1 | 基线不写死领先数，执行前重新锁 HEAD | 任务书头部「基线：执行前重新锁定 HEAD」；本包已重锁 `fddb74f` |
| 2 | 修正 D-1：CLI `query` / `plan` / `report` 已六态；`report --format html` 与 `export --format html` 是两条路径 | 任务书 §4 矩阵 M1–M4（本包 §3） |
| 3 | 修 PRD AC-P1-3 冲突（单值 `fake_lossless` 只回假无损）+ 补单值回归；聚合走新参数 `--verdict-group` | 任务书 §5.2 + §7 Step 1 |
| 4 | Step 0 写死：精确 / 聚合口径、过渡态分母、CSV 是否含 error 行、旧 CSV 兼容 | 任务书 §5 契约 + §6 Q 表（本包 §5、§6） |
| 5 | 测试 / 兼容验收分配到每个 Step | 任务书 §7 三列：新增测试 + 旧行为回归 + 独立停点 |
| 6 | BL-006 出站隐私 / 失败分类；BL-007 只读定义与首批工具名单 | `PLAN_v0.2_后续计划.md` §2 的 P3 / P4 行（进入各自批次时落任务书） |

---

## 3. 现状矩阵（as-built，13 个消费面）

> 行号 = `main@fddb74f` 实测；「现状口径」是**当前代码行为**，不是期望。

| # | 消费面 | 现状口径 | 代码依据（HEAD `fddb74f`） |
|---|---|---|---|
| M1 | CLI `query --verdict` | **六态精确**（按机器键等值匹配） | `cli/commands/query.py:27-30`（`row.get("verdict") not in verdicts` 才排除）；行字段 `verdict` 来自 `cli/rows.py:99`（`verdict_key(item)`）；参数定义见 §3.1 C-01 |
| M2 | CLI `plan … --verdict`（范围） | **六态精确** | `cli/commands/_write.py:114-116`（`verdict_key(item) not in wanted` → 排除）；`load_items` 与 `plan dedupe` 共用 `item_matches_filters`（`_write.py:100-117`）；参数 `cli/args.py:298-301` |
| M3 | CLI `report`（json / md / html） | **六态** `verdict_counts` | `cli/commands/report.py:62` `build_report_doc`；`:70` 调 `cli/rows.py:126-138 count_rows_by_verdict(rows)`（键从 `VERDICT_KEYS` 起步，非六态键追加在后）；json 字段 `report.py:103-104`；html 渲染 `report.py:228 render_html` |
| M4 | CLI `export --format html` | **旧 HTML 二态** | `cli/commands/export.py:126` → `core/html_report.py:136 export_html_report`；行样式 `html_report.py:128-133`（`fake-row` @133）；证据卡标题 `html_report.py:242`（`"假无损" if i.is_fake else "真无损"`） |
| M5 | CLI `export --format csv` | 旧 CSV（二态列），只导 done + drm | `core/csv_exporter.py:72-80`（`status == STATUS_DONE or STATUS_DRM` @74-75）；列 `csv_exporter.py:62-66`（假无损 / 假无损原因 / 疑似升频）；CLI 侧另有一份同口径过滤 `cli/commands/export.py:31` |
| M6 | GUI 结果表筛选（只看真 / 假无损） | **聚合** | `widgets/result_table.py:30-34`（`FILTER_TRUE = "只看真无损"` → `StatusKind.TRUE`；`FILTER_FAKE` → `StatusKind.FAKE`）；`widgets/result_model.py:375-380`（`_kind` 过滤走 `KIND_ROLE`）；`core/verdicts.py:44-56` `kind_of`：`STATUS_DONE` → `FAKE if is_fake else TRUE` |
| M7 | GUI 导出范围（仅真 / 仅假无损） | **聚合** | `app_controllers.py:995-998`：`btn_fake` → `i.is_fake`；`btn_true` → `not i.is_fake`（入口 `app_controllers.py:1002-1005` 导出 CSV、`:1029` 导出报告共用 `_pick_scope`） |
| M8 | GUI 旧 HTML 报告导出 | **二态** | `app_controllers.py:1045` → `export_html_report(items, …)`；`core/html_report.py:143-146`（`fake = [i for i in done if i.is_fake]` @144） |
| M9 | 自然语言查询过滤 | **二态** `is_fake` + `upscale_only` | `core/query_filters.py:236-237`（取字段）、`:273-274`（`is_fake` 布尔）、`:295-296`（`upscale_only` 只认 `upscale_hint` 为真） |
| M10 | 顶栏「真无损」计数卡 | **严格六态**（与表格聚合筛选不一致） | `main_window.py:1265-1278`（`true_cnt` 用 `verdict_for(i)[0] == "真无损"` @1270-1271；同一函数 `fake = sum(... i.is_fake)` @1269）；卡名 `widgets/summary_bar.py:29-32`（「疑似假无损」/「真无损」） |
| M11 | 只读查询的「零写」边界 | 坏库会自愈（写 `.soniccheck`） | `cli/library.py:73-102 connect_readonly`（`sqlite3.DatabaseError` → `_heal_corrupt_db` @101 → 返回 None） |
| M12 | LLM 错误码 | `E_LLM_UNAVAILABLE = (21, True, …)`，retryable 写死 | `cli/errors.py:44` |
| M13 | CLI 协议版本 | `CLI_SCHEMA_VERSION = "1.0"` | `cli/protocol.py:30` |

### 3.1 本次整理对任务书 §4 的两处更正 + 一条口径提示

- **C-01（更正 M1 原句「值域 = 六态机器键」）**：`--verdict` 的 argparse 取值实测是 `list(ALL_VERDICT_KEYS)`（10 个：六态 6 + 过渡态 `analyzing`/`pending`/`cancelled` + `unknown`），见 `cli/args.py:184-189`（query）与 `cli/args.py:298-301`（plan）。但**状态库（`tracks`）里只有 done 行**（`core/incremental.py:107 item_from_cache` 恒 `status=STATUS_DONE`），`query` 再从磁盘补 `drm` 行（`cli/commands/query.py:112-117`）→ 结果集里只会出现 `true_lossless` / `suspected_upscale` / `fake_lossless` / `lossy_transcode` / `drm` 五键；`error` 与过渡态键在 `query` 结果里**恒为空集**（`plan` 同样只读 tracks、无 drm 行）。→ 契约建议写成「`--verdict` 值域 = `ALL_VERDICT_KEYS`；实际可命中 = done 四键（+ query 的 drm）」，避免评审词句与代码不一致。
- **C-02（补精确 M3）**：`report` 的六态计数**不是**直接调 `core.verdicts.verdict_counts`，而是 `cli/commands/report.py:70` 调 `cli/rows.py:126-138 count_rows_by_verdict(rows)`（键序从 `VERDICT_KEYS` 起、非六态键追加在末尾；`report.py:103` 输出为 `verdict_counts`）。
- **C-03（口径提示，Q-G1 相关）**：`main_window._refresh_summary` 同一函数内 `fake` 用 `i.is_fake`（= 假无损 + 有损转码 的**聚合** `fake_side`），`true_cnt` 用严格 `verdict_for(i)[0] == "真无损"`（**不含**疑似升频）——所以顶栏「疑似假无损」卡是聚合侧、「真无损」卡是严格侧，`total = fake + true` 不成立（差额是疑似升频）。`docs/design/VERDICT_STATES.md` §边界与失败模式（L208 起）已写明这不是算术错误；Q-G1 消歧时不能只动「真无损」一张卡。

---

## 4. 定义（单一来源 `core/verdicts.py`）

**六态（结果轴）** `VERDICT_KEYS`（固定序，`core/verdicts.py:196-197`）：

| 键 | 展示标签（`VERDICT_KEY_BY_LABEL` `verdicts.py:179-190`） | 归哪侧 | 判定要点（`verdict_for` `core/verdicts.py:59-85`） |
|---|---|---|---|
| `true_lossless` | 真无损 | `true_side` | `TRUE` 且无 `upscale_hint` |
| `suspected_upscale` | 疑似升频 | `true_side` | `TRUE` 且 `detail.upscale_hint` 为真 |
| `fake_lossless` | 假无损 | `fake_side` | `FAKE`；reasons 含 `24bit` 或 `DR仅`（或兜底） |
| `lossy_transcode` | 有损转码 | `fake_side` | `FAKE`；reasons 含 `截止` 或 `截断` |
| `error` | 失败 | 不属于任一侧 | `STATUS_ERROR`；**状态库不存**（`tracks` 只收 done 行；只有 GUI 内存结果可能有 `error` 行） |
| `drm` | DRM 保护 | 不属于任一侧 | `STATUS_DRM`；tracks 不存，`query` 从磁盘补齐（`drm_rows_on_disk`） |
| `analyzing` / `pending` / `cancelled` | 分析中 / 等待 / 已取消 | **过渡态** | `TRANSITIONAL_KEYS`（`verdicts.py:200`），**不进六态合计** |
| `unknown` | 未知 | 兜底 | 仅当标签不在映射里（`verdicts.py:206-209`） |

- **两侧聚合（`kind_of`，`core/verdicts.py:44-56`）**：`true_side` = `true_lossless` ∪ `suspected_upscale`（= `StatusKind.TRUE`，即 `not is_fake`）；`fake_side` = `fake_lossless` ∪ `lossy_transcode`（= `StatusKind.FAKE`，即 `is_fake`）；`error` / `drm` 不属于任何一侧。
- **过渡态 / 分母**（`verdict_counts` `core/verdicts.py:212-234`）：默认 `include_transitional=False` → 过渡态不计入任何键；只有真出现 `unknown` 才追加 `unknown` 键。

---

## 5. 契约草案（待复审）

### 5.1 五条原则

1. **聚合保留、精确新增**，两个名字不得混用：聚合叫 `true_side` / `fake_side`，精确叫六态机器键。
2. **CLI `--verdict` 保持六态精确**（现状已精确，不得改成聚合；单值 `fake_lossless` 只回假无损）。
3. **共享谓词**：聚合 / 精确判定统一从 `core/verdicts.py` 导出（`verdict_key` / `kind_of` / 六态稳定序），GUI / CLI / 查询过滤器不得各自写一份。
4. **过渡态**：`analyzing` / `pending` / `cancelled`（及 `unknown`）不进六态合计，单独计数、单独分母；排序排在六态之后。
5. **兼容优先**：旧 CSV 默认输出、旧 HTML 钩子（`fake-row`）、旧 `is_fake` / `upscale_only` 语义都不得被破坏。

### 5.2 CLI（Step 1）

| 项 | 契约 |
|---|---|
| `--verdict` | 保持六态精确（`query` / `plan …` / `report`），不改语义；值域表述按 §3.1 C-01 修正 |
| `--verdict-group` | **新增**：`true_side` / `fake_side`，聚合筛选（`true_side` = true_lossless + suspected_upscale；`fake_side` = fake_lossless + lossy_transcode） |
| 组合 | `--verdict` 与 `--verdict-group` 同给 → 见 Q-B1 |
| `report` | 六态 `verdict_counts` 基础上是否加组汇总 → 见 Q-B2 |
| `capabilities` | 声明 `--verdict-group` 参数与值域；`conventions` 补精确 / 聚合口径说明 |
| 协议版本 | `CLI_SCHEMA_VERSION` 1.0 → 1.1 |
| PRD | 修 AC-P1-3 措辞（单值 `fake_lossless` 只回假无损）+ 补单值回归（PRD 原文 `docs/tasks/PRD_v3.2.0_AI接入CLI.md:382`） |

### 5.3 GUI（Step 2）

| 项 | 契约 |
|---|---|
| 表格旧聚合入口 | 保留，改文案：「真无损侧（含疑似升频）」「假无损侧（含有损转码）」 |
| 新增 4 精确项 | 严格真无损 / 疑似升频 / 假无损（狭义）/ 有损转码 |
| 导出范围 | 与表格同一套谓词（六态精确 + 两侧聚合） |
| 顶栏「真无损」卡 | 与表格筛选消歧 → 见 Q-G1（含 §3.1 C-03 提示） |
| 排序 | 共享 `core/verdicts.py` 的稳定六态排序；过渡态单独定序、单独分母 |
| 自然语言查询 | 白名单 `verdict_keys`（六态键）；兼容 `is_fake` / `upscale_only`；与旧过滤组合 = 交集 |

### 5.4 CSV（Step 3）

- 旧 CSV 默认输出**不变**（列名 / 顺序 / 行集合）。
- 新增**显式**六态完整导出模式（CLI 新参数 / GUI 新选项 → 见 Q-C1）。
- error 行口径：**GUI 内存结果可纳入；CLI 状态库不入 error 行**（`report` notes 已写明）——写死进契约。

### 5.5 HTML（Step 3，两条路径分开）

| 路径 | 现状 | 契约方向 |
|---|---|---|
| `report --format html`（CLI） | 六态（`cli/commands/report.py:228 render_html`） | 保持；补过渡态 / 分母口径说明 |
| `export --format html` 与 GUI HTML 导出 | 旧 `core/html_report.py` 二态（`is_fake` 二分、`fake-row`） | 待定 → 见 Q-H1 |

### 5.6 兼容验收

- Step 1 前采集「旧输出快照」：`query`（单值 `fake_lossless` 等）/ `report`（json）/ `export --format csv` / `export --format html` 的现状输出，作为回归比对基线。

---

## 6. 待复审的 5 个 Q（本次复审的核心）

> 说明：Q-A1~A4 已由所有者预确认（见 §0 一页速览），无需重开；以下是留给顾问席裁定的 5 个 Q。每项给「选项 / 推荐 / 理由 / 不采纳的后果 / 影响面」。

### Q-B1 `--verdict` 与 `--verdict-group` 同时给出时怎么处理？

- 选项 A（**推荐**）：**互斥**，同给报 `E_BAD_ARGS`（退出码 2，`error.details.param` 指明冲突参数对）；`query` 与 `plan` 同规则。
- 选项 B：取交集（`--verdict fake_lossless --verdict-group fake_side` → 假无损）。
- 选项 C：取并集。
- 理由：§5.1 原则 1「两个名字不得混用」；交集会让「精确 ∩ 聚合」隐式成立，等于给混用开口子；报错最省歧义、测试简单。
- 不采纳（取交集）的后果：AI 调用方可能误以为两种参数可自由叠加，口径解释成本转嫁到文档；交集为空 / 非空边界更难讲清。
- 影响面：`cli/commands/query.py`、`cli/commands/_write.py` 各加一处互斥校验 + 负例测试。

### Q-B2 `report` 是否增加聚合组计数？

- 选项 A（**推荐**）：新增**非破坏性**字段 `verdict_group_counts: {"true_side": n, "fake_side": n}`（六态 `verdict_counts` 原样保留，不替换、不删除）。
- 选项 B：不加（消费者自己把六态相加）。
- 选项 C：把 `verdict_counts` 改成组结构（破坏性，不建议）。
- 理由：与 GUI / CLI 同一组命名；AI 消费者无需知道分组规则即可直接用。
- 不采纳（B）的后果：AI 读报告需自行聚合，规则一改就漂移。
- 影响面：`cli/commands/report.py`（`build_report_doc`）+ `docs/design/AI_CLI.md` as-built 段；json 快照回归需允许新增字段。

### Q-G1 顶栏「真无损」卡与表格聚合筛选如何消歧？

- 选项 A（**推荐**）：卡名改「**严格真无损**」+ tooltip「不含疑似升频；表格筛选『真无损侧』= 真无损 + 疑似升频」；同排「疑似假无损」卡保留，tooltip 说明它是 `is_fake` 聚合（= 假无损 + 有损转码 = 假无损侧），并说明两张卡与 `total` 不成 `total = fake + true`（差额为疑似升频，§3.1 C-03）。
- 选项 B：只加 tooltip，不改文案。
- 选项 C：把顶栏「真无损」也改成聚合口径（改语义，不建议）。
- 理由：§3.1 C-03 显示同一 `_refresh_summary` 内两卡口径本就不对称；只加 tooltip 不留文字痕迹（截图 / 读屏不友好，对 BL-013 无障碍不利）。
- 不采纳（B）的后果：用户仍会把「真无损」对齐到表格「只看真无损」（含疑似升频）。
- 影响面：`widgets/summary_bar.py:29-32`（卡名）、`main_window.py:1265-1278`（数据）+ 既有断言文案的测试。

### Q-C1 显式六态 CSV 导出的入口形态（CLI 参数名 / GUI 选项）

> **任务书原未给推荐，本包补全建议**——请顾问席裁定。

- 选项 A（**推荐**）：CLI 用**枚举参数** `export <dir> --format csv --out <path> --verdict-csv legacy|six`（默认 `legacy`；只对 `--format csv` 有意义，对其它 format 显式传了报 `E_BAD_ARGS`）；GUI 在「导出 CSV」流程里给同样二选一（默认「旧版兼容（旧列）」；可选「六态完整」）。
- 选项 B：新 format 值 `--format csv6`（`--format` 多一个枚举）。
- 选项 C：布尔开关 `--six-state-csv`（旧列不动、尾部追加三列）。
- 理由：与既有 `--format` 枚举分离、可扩展（以后想加 `--verdict-csv` 第 3 种值不用动 `--format` 值域）；默认 `legacy` 保证旧输出不变；GUI / CLI 同一套枚举词、复用同一份导出函数。
- 不采纳的后果：若走 B（`--format csv6`），`--format` 值域被污染、`capabilities` / `_FORMATS` 表多一处；若走 C（纯追加列），「六态完整」不止列变化（GUI 场景还要纳入 error 行）就表达不了。
- 影响面：`cli/args.py` export 参数表、`cli/commands/export.py`、`core/csv_exporter.py`（新函数或可选参数，旧 `export_csv` 签名不动）、`app_controllers.py:1002-1024`、`docs/design/AI_CLI.md`。

### Q-H1 `export --format html` 与 GUI HTML 导出是否迁六态？

- 选项 A（**推荐**）：**保留** `fake-row` 钩子与证据卡二分标题不变（兼容面不动）；每行新增 `data-verdict="<键>"` 属性 + 报告顶部新增六态汇总区（与 `verdict_counts` 同源，含过渡态单列、单独分母）。
- 选项 B：把证据卡标题也改六态文案（破旧）。
- 选项 C：完全不改 HTML。
- 理由：只加不改——旧 CSS / 测试 / 下游解析全保；六态信息以 additive 方式进 HTML。
- 不采纳（C）的后果：`export --format html` 永远停在二态，与 `report --format html` 差一整代口径。
- 影响面：`core/html_report.py:128-133, 143-146, 240-247` + 相关测试。

---

## 7. 分步计划（Step 1–3 未放行；每步：新增测试 + 旧行为回归 + 独立停点）

| Step | 内容 | 新增测试 | 旧行为回归 | 停点 |
|---|---|---|---|---|
| **Step 0**（本次） | 只读设计：矩阵 + 契约 + Q 表 | 无（不改代码） | 无 | **交顾问复审，通过前不写代码** |
| **Step 1**（core + CLI） | `verdict_group` 参数、`capabilities`、`CLI_SCHEMA_VERSION` 1.1、PRD AC-P1-3 修正 | 新增 `--verdict-group` 正 / 负例；单值 `fake_lossless` 回归（PRD 冲突项）；`query.py` / `_write.py` 谓词测试 | 旧输出快照比对（query / report / export csv / export html）；`test_ai_cli_protocol.py` / `test_ai_cli_phase1.py` / `phase3` / 冻结 49 重跑 | 独立停点：Step 1 验收报告 → 等批准再进 Step 2 |
| **Step 2**（GUI） | 表格筛选文案 + 4 精确项、导出范围谓词、顶栏消歧、共享排序、NL `verdict_keys` | 新增精确 / 聚合筛选测试；NL `verdict_keys` 白名单 + `is_fake` / `upscale_only` 兼容 + 交集 | 既有 GUI 测试回归（`test_theme_*` / `test_gui_write_ops` 等） | 独立停点：Step 2 验收报告 |
| **Step 3**（总验收） | CSV / HTML 收口 + 总验收 | 显式六态 CSV 导出；HTML 双路径 | 旧 CSV 默认逐字节 / 行集合不变；全量门禁 61 套件；动态审计 60 入口；冻结包重打 + 冻结 49；文档收尾（AI_CLI / PRD / VERDICT_STATES / release notes） | 总验收报告 → 交所有者决定发版 |

## 8. 验收标准

- **Step 0**：矩阵与代码行号可复核；§5 契约无内部矛盾；§6 每个 Q 都有结论或推荐。
- **Step 1**：`--verdict fake_lossless` 单值只回假无损（旧 PRD AC-P1-3 冲突项回归）；`--verdict-group true_side` 与 `fake_side` 结果 = 两组六态键并集且互不相交；旧输出快照仍一致（除新增字段外）。
- **Step 2**：GUI 旧聚合入口文案已改、4 精确项可用、导出范围同谓词、顶栏与表格消歧。
- **Step 3**：旧 CSV 默认不变；全量门禁 + 动态审计 + 冻结包全绿；文档口径一致。

## 9. 不变量（红线）

- `core/analyzer.py` 零改动；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变。
- `--verdict` 精确语义不得改；旧 CSV 默认不得改；旧 `is_fake` / `upscale_only` / `fake-row` 兼容面不得破。
- 不做 BL-006 / BL-007 / BL-016 / BL-020（各有归属）。
- 只显式 `git add <文件>`；不碰 `docs/skill/`、`ui-design-runs/`；不推 gitee。

---

## 10. 请你按这个清单逐项过（复审检查表）

| # | 检查项 | 通过？/ 备注 |
|---|---|---|
| K-1 | 现状矩阵 13 行是否与 `main@fddb74f` 代码一致（含 §3.1 的 C-01 / C-02 更正） | |
| K-2 | §4 六态 / 两侧聚合 / 过渡态定义是否自洽、是否与 `core/verdicts.py` 一致 | |
| K-3 | §5 契约是否守住 §9 不变量（旧 CSV / `fake-row` / `is_fake` / `upscale_only` 兼容面） | |
| K-4 | Q-B1 / Q-B2 / Q-G1 / Q-C1 / Q-H1 每个 Q 的推荐是否成立（逐项给结论） | |
| K-5 | §7 分步计划是否每步都有「新增测试 + 旧行为回归 + 独立停点」、粒度是否合适 | |
| K-6 | §8 验收标准是否可机器验证；有无遗漏的兼容面 | |
| K-7 | 是否存在范围外夹带（BL-006 / BL-007 / 其它条目） | |

## 11. 请按这个格式回我（复审结论模板）

```text
【总结论】通过 / 有条件通过 / 不通过

【必须修改项】（有则列，编号 M-x；每条一句话说清改哪、改成什么；无则写「无」）
- M-1 ...

【可选建议】
- ...

【逐 Q 结论】
- Q-B1：同意推荐 A / 改选 B / 改选 C / 其它：…（一句话理由）
- Q-B2：...
- Q-G1：...
- Q-C1：...
- Q-H1：...

【放行意见】是否放行 BL-008 Step 1（core + CLI）？放行 / 附条件放行（条件：…）/ 不放行
```

## 12. 复审结论回填区（复审后由主脑席填）

| 项 | 内容 |
|---|---|
| 复审日期 | 2027-01-01 |
| 结论 | **有条件通过**（K-1 / K-2 / K-6 需修订；K-3 / K-4 / K-5 有条件通过；K-7 通过）。基线：`HEAD=fddb74f`，任务书 v1 blob `f79cf12a…` 一致；未重开 Q-A1~A4 |
| 必须修改项 | **M-1 ~ M-7**（M-1~M-4 已落入任务书 v2 并完成只读回读核验——回读时 blob `50a7ddc583fc8e3fe3ad9b93d37e1b70463aa89c`；其后仅追加 md/html 版本行文案勘误（任务书 §5.2 / §5.6 / §8）与 Step 1 实施记录（§10），现行稿 blob `4c25fcf80ab66764c180741051322f83a1ae6781`；M-5~M-7 登记为 Step 2 / Step 3 入场门）。落点见任务书 §11 |
| 逐 Q 结论 | Q-B1：同意推荐 A（理由＝防冗余或矛盾过滤；`details` 固定 `param="--verdict-group"`、`conflict_with="--verdict"`）｜Q-B2：同意推荐 A（附 M-2 / M-3）｜Q-G1：A 加强版（双卡可见消歧：「严格真无损」+「假无损侧」，可访问说明写 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`）｜Q-C1：同意推荐 A（附 M-6）｜Q-H1：同意推荐 A（附 M-7） |
| 放行范围 | **附条件放行 Step 1（core + CLI）**——条件（M-1~M-4 落入任务书并完成只读回读核验）已满足（2027-01-01，见任务书 §10）；复审时尚未开始 Step 1 编码；其后所有者 2027-01-01 指示「列出需要我决策的事项，其他按你推荐执行」→ **Step 1 已本地实施并自测 / 全量 62 套件全绿，未提交、未推送**（见任务书 §10）。**Step 2 / Step 3 未放行**（入场门 M-5 ~ M-7）。**不授权提交、推送或发版** |

**必须修改项清单（顾问席原文要点）**

| # | 要求（摘要） | 落点（任务书 v2） |
|---|---|---|
| M-1 | 修正 M7 及导出迁移口径：`app_controllers.py:995-998` 的「仅真无损」实为 `not is_fake`，可能含 DRM / 未完成行，并非 `StatusKind.TRUE`；改 `true_side` 后有意排除 → 登记 GUI 行为修正，补 CSV / HTML 两类回归及发布说明，不称旧选择集合不变 | §4 M7 行；§5.1 原则 6；§5.3 导出范围行；§7 Step 2；§8 Step 2 |
| M-2 | 收紧六态定义与分母：两侧聚合仅 `STATUS_DONE` 成立；删无限定「`true_side = not is_fake`」；写明 `24bit` / `DR仅` 优先于 `截止` / `截断`；`unknown` 与过渡态分开；保留旧 `verdict_counts` 键形与 extra / unknown 行为；新契约另定义六态合计 / 过渡态 / 其他项，不得暗改旧 report | §4 定义块；§5.1 原则 4/5/6；§5.2 `verdict_group_counts` 行 |
| M-3 | 修正 CLI 适用面：§5.2 的 `--verdict` 删 `report`；Q-B2 注明 `build_report_doc()` 被 `export --format json/md` 复用，写清 `verdict_group_counts` 出现在哪些可观察输出 | §5.2 `--verdict` 行、`verdict_group_counts 出现位置` 行；§4 M3 行；§6 Q-B2 |
| M-4 | Step 1 快照差异改白名单（仅协议版本 1.1、`verdict-group` 能力与回显、`verdict_group_counts` 等批准字段，其余结构不变）；Step 1 回归补 `test_ai_cli_phase2.py`、`test_ai_cli_phase2b.py`；Step 2 停点补「经批准再进 Step 3」 | §5.6；§7 Step 1 / Step 2；§8 Step 1 |
| M-5 | Q-G1 双卡可见消歧：「真无损」→「严格真无损」、「疑似假无损」→「假无损侧」，可访问说明写明 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`，不能只藏 tooltip | §5.3 顶栏行；§6 Q-G1；§7 Step 2 入场门；§8 Step 2 |
| M-6 | Q-C1 补齐 six CSV schema：旧 17 列后追加 `verdict_key` / `verdict_label` / `verdict_group` 的名称、顺序、空值规则；GUI six = done + DRM + 当前内存 error、CLI 无历史 error；GUI 默认项写「旧版兼容（旧列＋旧行集合）」；非 CSV 显式传 `legacy` 或 `six` 都报 `E_BAD_ARGS` | §5.4；§6 Q-C1；§7 Step 3 入场门；§8 Step 3 |
| M-7 | Q-H1 写清旧汇总卡：保留现有汇总卡和 DOM 不变，新增明确命名的六态汇总区，每行 `data-verdict`；验收同时断言旧卡 / `fake-row` / 证据卡标题不变及新属性 / 六态计数正确 | §5.5；§6 Q-H1；§7 Step 3 入场门；§8 Step 3 |

**可选建议**：① 共享 golden fixture（六态、过渡态三键、`unknown`、DRM、`24bit+截断` 优先级）→ 已登记任务书 §7 Step 1 新增测试列；② Q-B1 `error.details` 固定 `param` / `conflict_with` → 已落任务书 §5.2；③ 复审包自身未跟踪 → 本包头部工作树描述已修正。

**放行意见原文要点**：附条件放行 BL-008 Step 1（core + CLI）；条件是先将 M-1~M-4 落入任务书并完成只读回读核验；M-5~M-7 同步登记为 Step 2 / Step 3 对应入场门。此次意见不放行 Step 2、Step 3，也不授权提交、推送或发版。顾问席本轮仅只读复审（未改文件、未跑测试、未提交推送）。

---

## 附录 A：给顾问席的提交提示词（可直接粘贴）

```text
你是 SonicCheck 项目的独立顾问席。请只读复审 BL-008「六态契约迁移」的 Step 0 设计稿。

复审包在仓库 docs/reviews/REVIEW_v3.3.0_BL-008_Step0_顾问席复审包.md（若你能读仓库 D:\Dev\SoundProject\SonicCheck，当前 HEAD 应为 fddb74fbf5a7ab66c57b0d743f42dceff8ce302f；若不能读仓库，以复审包正文为准）。

请按复审包 §10 的 7 项检查表逐项过，并按 §11 的模板回复：总结论（通过 / 有条件通过 / 不通过）+ 必须修改项（编号、最小化）+ 可选建议 + 5 个 Q（Q-B1 / Q-B2 / Q-G1 / Q-C1 / Q-H1）的逐项结论 + 对 BL-008 Step 1 的放行意见。

注意：Q-A1~A4 已由所有者拍板，不重开；本次只审 Step 0 设计稿，Step 1–3 未放行、不在复审范围。
```

## 附录 B：材料索引（给能读仓库的评审方）

| 文件 | 用途 | 版本锚 |
|---|---|---|
| `docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md` | 复审对象（v1 §4–§7） | blob `f79cf12a5fcbff2d480080b3c1861db28cc82fb3` @ `fddb74f` |
| `docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md`（v2，复审后修订） | M-1~M-7 落地稿（§11 对照、§12 结论；含后续文案勘误与 Step 1 实施记录） | 回读时 blob `50a7ddc583fc8e3fe3ad9b93d37e1b70463aa89c`；现行工作树 blob `4c25fcf80ab66764c180741051322f83a1ae6781`（未提交） |
| `docs/tasks/PLAN_v0.2_后续计划.md` | 已拍板路线与拍板 A–E | blob `d79d4f5201765830a9cdf0490b321382c2a9d2ca` @ `fddb74f` |
| `core/verdicts.py` | 六态单一定义源 | blob `0d842d0f4cda8415b7f81f98ea09d563e3269bc7` @ `fddb74f` |
| `docs/design/VERDICT_STATES.md` | 口径权威边界（§边界与失败模式 L208 起） | @ `fddb74f` |
| `docs/tasks/PRD_v3.2.0_AI接入CLI.md` | AC-P1-3 冲突原文（L382） | @ `fddb74f` |
| `docs/design/AI_CLI.md` | CLI 协议 / 命令 / 错误码 as-built | @ `fddb74f` |
| `docs/design/WRITE_SERVICE.md` | 写服务层（不在本次范围） | — |
