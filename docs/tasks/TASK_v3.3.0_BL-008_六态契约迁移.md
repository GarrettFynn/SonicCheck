# 任务书：v3.3.0 BL-008 六态契约迁移（Step 0 设计 · 顾问席复审修订稿 v2）

> 状态：**v3.3.0 已发布（2027-01-01）**：Step 0 复审（有条件通过）→ Step 1（core + CLI）→ Step 2（GUI）→ Step 3（总验收）全部完成；发版提交 `36113a0` 与附注 tag `v3.3.0`（`8e72a44` → `36113a0`）已推 origin / GitHub 并同步 AtomGit / gitcode（四端 main 一致 `36113a0`）；GitHub Release id `506494810`（`published_at 2027-01-01T13:25:07Z`，Latest / Immutable；asset id `983853990`，204,859,259 bytes）与 AtomGit Release（`release_status=latest`，attach id `524975`，同名同 SHA256）均已上架，双端直链实测 HTTP 200（详见 §10 与 `docs/release/release_notes_v3.3.0.md`）
> 依据：顾问席评审 Q2 / Q3 / Q6（2026-12-30）+ 所有者 2026-12-30「按推荐」预确认（§6）+ **顾问席 Step 0 复审意见（2027-01-01，有条件通过：M-1~M-7，见 §11 / §12）**
> 关联：`docs/tasks/PLAN_v0.2_后续计划.md`、`docs/design/VERDICT_STATES.md`、`docs/tasks/PRD_v3.2.0_AI接入CLI.md`（AC-P1-3 冲突）、`docs/tasks/BACKLOG.md`（BL-008）、`core/verdicts.py`、`docs/reviews/REVIEW_v3.3.0_BL-008_Step0_顾问席复审包.md`
> 基线：**执行前重新锁定 HEAD**（记录时点 2026-12-30 `main@11e3830`；**复审时点 2027-01-01 `main@fddb74f`**，不写死领先数）。
> 版本：v1 = 复审对象（blob `f79cf12a5fcbff2d480080b3c1861db28cc82fb3` @ `fddb74f`）；**v2 = 按顾问席 M-1~M-7 修订后的现行稿（本文件）**；v2.1 = Step 1–3 完成后回写执行状态与实施记录（契约内容未改）；v2.2 = v3.3.0 发版回填（提交 / tag / CI / Release / AtomGit 同步，契约内容未改）。

---

## 1. 背景

BL-008 的本意是让「六态」（true_lossless / suspected_upscale / fake_lossless / lossy_transcode / error / drm）在 CLI、GUI、自然语言查询、CSV / HTML 导出各面口径一致。

评审指出：v0.1 把 BL-008 写成「二态 → 六态契约迁移」**不准确**——CLI 的 `query` / `plan` 两处 `--verdict` 已经是六态精确，`report` 的 `verdict_counts` 也是六态计数；真正还是二态 / 聚合的是 GUI 表格筛选、GUI 导出范围、自然语言过滤、CSV、旧 `export --format html` 与顶栏计数。所以 BL-008 不是单向把二态改六态，而是**「保留聚合口径 + 新增六态精确口径」双轨**：两个名字、两套入口不得混用。

## 2. 目标

1. **现状矩阵（as-built）**：各消费面的口径 / 键 / 依据 → §4（Step 0 产出）。
2. **统一契约**：六态精确 vs 两侧聚合的定义、过渡态排序与分母、共享稳定排序、CSV / HTML 两条路径 → §5（Step 0 产出，已按复审意见修订）。
3. **分步计划与验收**：Step 1–3 的内容、每步「新增测试 + 旧行为回归 + 独立停点」→ §7。
4. **待拍板项**：Step 0 要写死的口径 → §6（5 个 Q 已由顾问席复审给出结论）。

## 3. 范围

### Step 0（**已完成并复审：2027-01-01 有条件通过**，只读，不改任何代码）

- 只读勘察这些文件（已做，见 §4）：`core/verdicts.py`、`cli/commands/query.py`、`cli/commands/_write.py`、`cli/commands/report.py`、`cli/commands/export.py`、`core/html_report.py`、`core/csv_exporter.py`、`core/query_filters.py`、`widgets/result_model.py`、`app_controllers.py`、`main_window.py`、`cli/protocol.py`、`cli/library.py`、`cli/errors.py`。
- 产出：本文件 §4 矩阵 + §5 契约 + §6 Q 表 + §7 分步计划。
- 复审：顾问席 2027-01-01 结论「有条件通过」；必须修改项 M-1~M-7 的落点见 §11。

### Step 1（core + CLI）：**已完成、提交并推送（2027-01-01；`25d228c` 文档 + `10cc222` 代码）**

- 聚合筛选参数 `--verdict-group`、PRD 修正、`CLI_SCHEMA_VERSION` 1.0→1.1、旧输出快照**白名单**比对（§5.6）、回归补 `test_ai_cli_phase2.py` / `test_ai_cli_phase2b.py`。
- 推送与同步：origin / GitHub / AtomGit / gitcode 四端 main 一致 `10cc222`；GitHub Actions `tests` run `53119711317` completed / success。

### Step 2（GUI）：**已完成、提交并推送（2027-01-01；`371fe16` 代码 + `265d8f4` 文档）**

- 表格筛选文案 + 新增 4 个精确项、导出范围谓词（含 M-1 行为修正登记）、顶栏双卡可见消歧（M-5）、共享排序、自然语言 `verdict_keys`。
- 验收：`test_bl008_step2.py` 55/55、全量 63 套件全绿、动态审计 60 入口通过。
- 提交与推送：`git push origin main` / `git push github main` 成功；GitHub Actions `tests` run `53122066511` completed / success；AtomGit 镜像页手动 Pull 被限流（「请勿频繁操作，请103分钟后再试」），AtomGit / gitcode main 仍为 `10cc222`。
- 停点：所有者 2027-01-01 批准提交 / 推送并放行 Step 3。

### Step 3（总验收）：**已放行并完成本地实施与总验收（2027-01-01，未提交、未推送、未发版）**

- CSV（M-6）/ HTML（M-7）两条路径收口 + 全量门禁 + 动态审计 + 冻结包重打 + 文档回写（`AI_CLI.md` / `PRD` / `VERDICT_STATES.md` / release notes）。
- 结果：`test_bl008_step3.py` 35/35、全量 **64 套件全绿**、动态审计 **60 入口无异常**、冻结测试 **51/51**、冻结包重打（113 文件 / 51.3 MB）。
- 停点：总验收报告 → 交所有者决定 Step 3 提交 / 推送 / 发版（当前未提交、未推送、未发版；APP_VERSION 仍 3.2.2）。

## 4. 现状矩阵（Step 0 只读产出，2026-12-30；2027-01-01 按 M-1 / M-3 修订）

| 消费面 | 现状口径 | 键 / 谓词 | 过渡态 / 分母 | 依据 |
|---|---|---|---|---|
| CLI `query --verdict` | **六态精确** | `row.get("verdict") not in verdicts` 才过滤；argparse 值域 = `list(ALL_VERDICT_KEYS)`（10 键：六态 6 + 过渡态 3 + `unknown`，`cli/args.py:184-189`）；实际可命中 = done 四键 + `drm`（`error` / 过渡态键恒空集） | 只统计库里 analyzed 的曲目；state DB **无 error 行**（见下）；`query` 从磁盘补 `drm` 行 | `cli/commands/query.py:27-30`、`cli/rows.py:99` |
| CLI `plan … --verdict`（范围） | **六态精确** | `verdict_key(item) not in wanted` 才过滤；`load_items` 与 `plan dedupe` 共用 `item_matches_filters`；参数 `cli/args.py:298-301` | 同上（只读 tracks，无 drm 行） | `cli/commands/_write.py:114-116` |
| CLI `report`（json / md / html） | **六态** | `verdict_counts` 六态计数：`build_report_doc` 调 `cli/rows.py:126-138 count_rows_by_verdict(rows)`（键从 `VERDICT_KEYS` 起步，六态之外的键按出现顺序追加在末尾）；**`report` 没有 `--verdict` 参数**（参数表 = `dir` / `--format` / `--include-rows` / `--top`） | 分母 = `scope.total`（tracks 行 + 磁盘 DRM 行） | `cli/commands/report.py:62,70,103-104`、`cli/args.py`（report 参数表） |
| CLI `export --format html` | **旧 HTML 二态** | `core/html_report.py` `is_fake` 二分、`fake-row` 钩子；与 `report --format html` 是**两条路径** | — | `cli/commands/export.py:126` |
| CLI `export --format csv` | 旧 CSV（二态列） | `core/csv_exporter.py` 只导 `STATUS_DONE` / `STATUS_DRM`；**error 行被排除**；17 列（`CSV_COLUMNS` `csv_exporter.py:16-21`） | 失败行不进 CSV | `core/csv_exporter.py:72-80` |
| GUI 结果表筛选（只看真 / 假无损） | **聚合** | `StatusKind.TRUE` = 真无损 + 疑似升频；`StatusKind.FAKE` = 假无损 + 有损转码 | 过渡态（analyzing / pending / cancelled）单独状态 | `widgets/result_table.py:30-34`、`widgets/result_model.py:375-380`、`core/verdicts.py:44-56` |
| GUI 导出范围（仅真无损 / 仅假无损） | **二态 `is_fake` 谓词（M-1 修订：不是严格聚合）** | `btn_fake` → `i.is_fake`；`btn_true` → `not i.is_fake`；取自 `mw._results.values()`（含 DRM 行 `:644` 与 error / 未完成行 `:752`，**不限 `STATUS_DONE`**）→「仅真无损」可能混入 DRM、未完成、error 行，**≠ `StatusKind.TRUE`** | — | `app_controllers.py:995-998`（`_pick_scope`）；`app_controllers.py:644` / `:752`（`_results` 写入点）；`models/result_item.py:23`（`is_fake` 默认 `False`） |
| GUI 旧 HTML 报告导出 | **二态** | `fake = [i for i in done if i.is_fake]`；证据卡「假无损 / 真无损」 | — | `core/html_report.py:133、144、242` |
| 自然语言查询过滤 | **二态** | `is_fake` + `upscale_only` | — | `core/query_filters.py:273-274、295-296` |
| 顶栏「真无损」计数卡 | **严格六态**（`verdict_for(i)[0] == "真无损"`），与表格「只看真无损」聚合口径不一致；同排「疑似假无损」卡走 `is_fake` 聚合 | 严格真无损 | — | `main_window.py:1265-1278`、`widgets/summary_bar.py:29-32` |
| 只读查询的「零写」边界（**外部约束参考，非六态消费面**） | `connect_readonly` 遇坏库会 `_heal_corrupt_db` 隔离重建（写 `.soniccheck`） | — | 非严格只读 | `cli/library.py:73-102` |
| LLM 错误码（**外部约束参考，非六态消费面**） | `E_LLM_UNAVAILABLE = (21, True, …)`，`retryable=True` 写死 | — | — | `cli/errors.py:44` |
| CLI 协议版本（Step 1 变更对象） | `CLI_SCHEMA_VERSION = "1.0"` | — | — | `cli/protocol.py:30` |

**六态 / 过渡态 / 兜底定义（`core/verdicts.py`，单一定义源；按 M-2 收紧）**

- 六态（结果轴，固定序）`VERDICT_KEYS = ("true_lossless", "suspected_upscale", "fake_lossless", "lossy_transcode", "error", "drm")`（`verdicts.py:196-197`）。
- 过渡态（**不属于六态**）`TRANSITIONAL_KEYS = ("analyzing", "pending", "cancelled")`（`:200`）。
- 兜底键（**不属于六态、也不属于过渡态**）`unknown`（`:203` `ALL_VERDICT_KEYS`；仅当展示标签不在 `VERDICT_KEY_BY_LABEL` 时由 `verdict_key` 返回 `unknown`，`:206-209`）。
- **判定顺序（`verdict_for` `:59-85`，先按 `kind_of` `:44-56` 分流）**：
  1. 非 done：`error` → 失败；`drm` → DRM 保护；`analyzing` / `pending` / `cancelled` → 过渡态三键；
  2. `STATUS_DONE` 且 `is_fake=False`（`StatusKind.TRUE`）：`detail.upscale_hint` 为真 → `suspected_upscale`，否则 `true_lossless`；
  3. `STATUS_DONE` 且 `is_fake=True`（`StatusKind.FAKE`）：`fake_reasons` 含 `24bit` 或 `DR仅` → `fake_lossless`；否则含 `截止` 或 `截断` → `lossy_transcode`；否则兜底 `fake_lossless`。→ **`24bit` / `DR仅` 优先于 `截止` / `截断`**（两类原因同时存在时归 `fake_lossless`，不归 `lossy_transcode`）。
- **两侧聚合只对 `STATUS_DONE` 成立**：`true_side` = `true_lossless` ∪ `suspected_upscale`；`fake_side` = `fake_lossless` ∪ `lossy_transcode`；`error` / `drm` / 过渡态 / `unknown` **不属于任何一侧**。**不得写无限定的「`true_side = not is_fake`」**——该等式只在 done 行上成立；DRM、未完成、error 行 `is_fake` 默认 `False` 但都不在 `true_side`。
- **旧 `verdict_counts` 契约（不得改）**（`core/verdicts.py:212-234`）：默认 `include_transitional=False` → 键形固定为 `VERDICT_KEYS` 六键（含 0），过渡态不计入任何键；只有真的出现 `unknown` 才追加 `unknown` 键；`include_transitional=True` 时才追加 `TRANSITIONAL_KEYS`。`cli/rows.py:126-138 count_rows_by_verdict(rows)`（`report.py:70` 调）同样从 `VERDICT_KEYS` 起步，六态之外的任何键（`extra`，含 `unknown` / 过渡态若出现）按出现顺序追加在末尾。
- **新契约的计数口径（另行定义，不借新分母暗改旧 `report`）**：
  - **六态合计** = 六态 6 键计数之和；
  - **过渡态** = `TRANSITIONAL_KEYS` 三键分别计数，**不进六态合计**，单独分母；
  - **其他项** = 六态与过渡态之外的键（`unknown` 或 `extra`），**不进六态合计**、也不并入过渡态。

## 5. 契约草案（Step 0 产出；2027-01-01 按复审意见修订）

### 5.1 原则

1. **聚合口径保留，精确口径新增**；两个名字不得混用：聚合叫 `true_side` / `fake_side`，精确叫六态机器键。
2. **CLI `--verdict` 保持六态精确**（现状已精确，不得改成聚合；单值 `fake_lossless` 只回假无损）。
3. **共享谓词**：所有「聚合 / 精确」判定统一从 `core/verdicts.py` 导出（如 `verdict_key` / `kind_of` / 六态稳定序），GUI / CLI / 查询过滤器不得各自写一份。
4. **过渡态与 `unknown` 分开**：`analyzing` / `pending` / `cancelled` **不进六态合计**，单独计数、单独分母，排序排在六态之后（单独定序）；`unknown` 是兜底键、**不是过渡态**，也不进六态合计。
5. **兼容优先**：旧 CSV 默认输出、旧 HTML 钩子（`fake-row`）、旧 `is_fake` / `upscale_only` 语义、旧 `verdict_counts` 键形与 extra / unknown 行为都不得被破坏；新契约只以**新增字段 / 新增区块 / 新增模式**出现。
6. **行为变化必须显式登记**：凡旧行为被有意修正（如 GUI 导出范围由 `not is_fake` 改为严格 `true_side` 会排除 DRM / 未完成行，M-1），登记进验收报告 + release notes，**不得宣称旧选择集合完全不变**。

### 5.2 CLI（Step 1）

| 项 | 契约 |
|---|---|
| `--verdict` | 保持六态精确；**只适用 `query` / `plan …`**，`report` 没有该参数（不在适用面，M-3）；不改语义；argparse 值域 = `list(ALL_VERDICT_KEYS)`，实际可命中 = done 四键（+ `query` 的 `drm`）（§4 M1） |
| `--verdict-group` | **新增**（`query` / `plan …`）：`true_side \| fake_side`；按行 `verdict` 键过滤：`true_side` 保留 `{true_lossless, suspected_upscale}`，`fake_side` 保留 `{fake_lossless, lossy_transcode}`；`drm` / `error` / `unknown` / 过渡态均不属于任一组；**`true_side` 的谓词不得写成 `not is_fake`** |
| 组合（Q-B1 已定） | `--verdict` 与 `--verdict-group` 同时给出 → `E_BAD_ARGS`（退出码 2）；`error.details` 固定 `{"param": "--verdict-group", "conflict_with": "--verdict"}`（可附加上下文键）；`query` / `plan` 同规则。理由：防止冗余或矛盾过滤（不解释成「禁止一切交集」） |
| `report` / `verdict_group_counts`（Q-B2 已定） | 新增**非破坏性**字段 `verdict_group_counts: {"true_side": n, "fake_side": n}`，与 `verdict_counts` 同一份行集计算：`true_side = counts["true_lossless"] + counts["suspected_upscale"]`，`fake_side = counts["fake_lossless"] + counts["lossy_transcode"]`；`error` / `drm` / `unknown` / 过渡态不进两组；`verdict_counts` 键形与取值不变（不暗改旧 report） |
| `verdict_group_counts` 出现位置（M-3） | 只挂在 `build_report_doc()`（`cli/commands/report.py:62`）的返回文档字典上：① `report` 任意 `--format` 的 stdout `envelope.data`；② `report --format json --out <file>` 的 JSON 文件；③ `export --format json --out <file>` 的 JSON 文件（`cli/commands/export.py:142` 复用 `build_report_doc`，`doc` 经 `json.dumps` 写入）。**字段本身不出现**于：`render_markdown` / `render_html` 正文（本步不改这两个函数；md / html 正文除 `cli_schema_version` 版本行 `1.0` → `1.1` 外文本不变）、`export` 的 stdout `data`（`export.py:158-171`，只保留既有 `verdict_counts`）、`export --format csv` / `html` 文件 |
| `capabilities` | `query` / `plan` 参数表声明 `--verdict-group` 与值域；`conventions` 补精确 / 聚合口径说明；`cli_schema_version` 随 `CLI_SCHEMA_VERSION` 输出 1.1 |
| 协议版本 | `CLI_SCHEMA_VERSION` `1.0` → `1.1`（`cli/protocol.py:30`）→ `envelope.schema_version`、`capabilities.cli_schema_version`、`version.cli_schema_version`、`report` 文档 `versions.cli_schema_version` 同步 1.1；各命令 `output_schema` 标识（`cli.query/1.0` 等）不变 |
| PRD | 修 AC-P1-3 措辞（单值 `fake_lossless` 只回假无损）+ 补单值回归（PRD 原文 `docs/tasks/PRD_v3.2.0_AI接入CLI.md:382`） |

### 5.3 GUI（Step 2）

| 项 | 契约 |
|---|---|
| 表格旧聚合入口 | 保留，改文案：「真无损侧（含疑似升频）」「假无损侧（含有损转码）」（`widgets/result_table.py:30-31`）；谓词仍 `StatusKind.TRUE` / `FAKE`（仅 done 行） |
| 新增 4 精确项 | 严格真无损 / 疑似升频 / 假无损（狭义）/ 有损转码（按 `verdict_key` 等值） |
| 导出范围（M-1 修正） | 与表格同一套谓词（六态精确 + 两侧聚合），**一律从 `verdict_key(item)` 判定**；旧「仅真无损」= `not i.is_fake`（`mw._results` 中 DRM / 未完成 / error 行也会被纳入）改为严格 `true_lossless` → **有意排除这些行**，登记为「GUI 导出行为修正」，补 **CSV / HTML 两类回归** + release notes（不宣称旧选择集合不变） |
| 顶栏卡消歧（Q-G1 加强版 / M-5） | 「真无损」→「**严格真无损**」（`card_true`：`verdict_for(i)[0] == "真无损"`，不含疑似升频）；「疑似假无损」→「**假无损侧**」（`card_fake`：`is_fake` 聚合 = fake_lossless + lossy_transcode）；两卡以**可访问说明**（`setAccessibleDescription`）+ tooltip 同步写明：`总曲目 = 严格真无损 + 疑似升频 + 假无损侧`（不能只藏在 tooltip → 可访问说明必须有；卡片文案 / 副文案可见） |
| 排序 | 共享 `core/verdicts.py` 的稳定六态排序；过渡态单独定序、单独分母 |
| 自然语言查询 | 白名单 `verdict_keys`（六态键）；兼容 `is_fake` / `upscale_only`；与旧过滤组合 = **交集** |

### 5.4 CSV（Step 3，M-6）

- 两种模式，**默认 `legacy`**：
  - **`legacy`（旧版兼容，默认）**＝ 旧 17 列 + 旧行集合（`STATUS_DONE` / `STATUS_DRM`，`core/csv_exporter.py:74-75`），列名 / 顺序 / 空值 / 行集合 / 行顺序全部不变。
  - **`six`（六态完整）**：
    - 旧 17 列原样排在前面（固定顺序：`文件名`、`格式`、`编码`、`采样率`、`位深度`、`比特率_kb`、`截止_40dB`、`截止_60dB`、`截止_80dB`、`动态范围_dB`、`立体声相关`、`假无损`、`假无损原因`、`疑似升频`、`综合评分`、`完整路径`、`DRM/建议获取渠道`）；
    - **其后追加 3 列，顺序固定**：`verdict_key`、`verdict_label`、`verdict_group`；
    - **行集合**：**GUI 六态模式 = `STATUS_DONE` + `STATUS_DRM` + 当前内存中的 `STATUS_ERROR` 行**（pending / analyzing / cancelled 不导出）；**CLI `export --format csv --verdict-csv six` = done + DRM**（状态库无历史 error 行，`tracks` 只收 done 行）；行顺序同现有导出顺序（CLI 按 `rel_path` 升序；GUI 按 `_pick_scope` 返回顺序）；
    - **追加列取值 / 空值规则**：

      | 列 | 取值 | 空值规则 |
      |---|---|---|
      | `verdict_key` | 该行 `verdict_key`：done 行 = `true_lossless` / `suspected_upscale` / `fake_lossless` / `lossy_transcode`；DRM 行 = `drm`；error 行 = `error` | done / DRM / error 行必非空；不写 `unknown`（除非行键按 `verdict_key()` 兜底即 `unknown`） |
      | `verdict_label` | `VERDICT_LABEL_BY_KEY[verdict_key]`（真无损 / 疑似升频 / 假无损 / 有损转码 / DRM 保护 / 失败；`unknown` → `未知`） | 行行必有值 |
      | `verdict_group` | 仅 done 且属两组：`true_side`（true_lossless / suspected_upscale）或 `fake_side`（fake_lossless / lossy_transcode） | **`error`、`drm`、`unknown`、过渡态及一切非 done 行一律为空字符串 `""`** |

    - error 行的旧 17 列沿用 DRM 空白模板（`文件名` = stem（`_esc_formula` 转义）、`完整路径` = filepath，其余旧列为空字符串）；DRM 行旧 17 列与 legacy 完全一致；文本列沿用 `_esc_formula` 公式注入防护。
- **入口**：
  - CLI：`export <dir> --format csv --out <path> --verdict-csv legacy|six`，**默认 `legacy`**；`--verdict-csv` 只对 `--format csv` 有效：**非 CSV 格式显式传 `legacy` 或 `six` 都报 `E_BAD_ARGS`**（`error.details.param = "--verdict-csv"`；测试覆盖 json / md / html × legacy / six 四个负例）。
  - GUI：导出 CSV 对话框二选一，**默认项文案「旧版兼容（旧列＋旧行集合）」**，另一项「六态完整（追加 verdict_key / verdict_label / verdict_group）」。
- 旧 CSV 默认输出**不变**（列名 / 顺序 / 空值 / 行集合 / 行顺序）。

### 5.5 HTML（Step 3，两条路径分开；Q-H1 + M-7）

| 路径 | 现状 | 契约 |
|---|---|---|
| `report --format html`（CLI） | 六态（`cli/commands/report.py:228 render_html`） | 保持；本批不改 |
| `export --format html` 与 GUI HTML 导出（`core/html_report.py:136 export_html_report`） | 旧 `core/html_report.py` 二态（`is_fake` 二分、`fake-row`、证据卡） | **只加不改（M-7）**，见下 |

- **保留旧汇总卡与 DOM 不变**：`<div class="cards">` 6 张旧卡（扫描成功 / 真无损 / 假无损 / DRM 保护 / 失败/其他 / 平均评分）的文案、位置、DOM 与计数口径**原样保留**。
- **新增独立六态汇总区**：明确命名（如 `<section id="verdict-six-summary" data-section="verdict-six">`），六态固定序 6 项，每项带 `data-verdict="<六态键>"`（含 0 项也输出）；过渡态若存在单列、**不进六态合计**。
- **明细表行**：`<tr>` 保留旧类名（`fake-row` / `err-row` / 空，`html_report.py:128-133` 不变）并**新增 `data-verdict="<键>"`**（所有行）。
- **证据卡**：`.ecard h3` 标题文本不变（`{文件名}　假无损（评分 x）` / `真无损（评分 x）`，`html_report.py:242` 不变）。
- **验收断言**：同一输入下旧卡文本与数值、`fake-row` 行集合、证据卡标题与旧输出一致；`data-verdict` 与每行 `verdict_key` 一致；新六态汇总区六键计数 = 六态行数且 `data-verdict` 六键齐全；六态合计不含过渡态。

### 5.6 兼容验收（M-4）

- Step 1 前采集「旧输出快照」：`query`（单值 `fake_lossless` 等）/ `report`（json）/ `export --format csv` / `export --format html` 的现状输出，作为回归比对基线。
- **Step 1 快照差异白名单**——允许变化**仅限**：
  1. 协议版本：`envelope.schema_version`、`capabilities.cli_schema_version`、`version.cli_schema_version`、`report` 文档 `versions.cli_schema_version` / report 的 md、html 正文与 `export --format md` 正文里的 `cli_schema_version` 版本行由 `1.0` → `1.1`；各命令 `output_schema` 标识（`cli.query/1.0` 等）不变；
  2. `capabilities`：`query` / `plan` 参数表新增 `--verdict-group`（含 choices 与说明）、`conventions` 新增口径说明条目；既有字段不变；
  3. `report` 文档（json 形态）：新增 `verdict_group_counts` 字段（键序 `true_side` → `fake_side`）；
  4. `query` / `plan` 新参数 `--verdict-group` 的正 / 负例行为，及两命令输出的 `data.filters` 回显新增 `verdict_group` 字段（`cli/commands/query.py:89`、`cli/commands/plan.py:228`）；旧过滤参数与回显不变。
  - **白名单之外任何差异**（键增删改、类型、数组顺序、md / html 文本除 `cli_schema_version` 版本行外的任何差异）一律算回归失败。

## 6. 待拍板 / 预确认（Q-A1~A4 所有者 2026-12-30 已预确认且复审未重开；Q-B1~Q-H1 已由顾问席 2027-01-01 复审定稿）

| # | 问题 | 结论 | 状态 |
|---|---|---|---|
| Q-A1 | `--verdict` 是否改成聚合？ | **不改**，保持六态精确；聚合走新增 `--verdict-group true_side\|fake_side` | 已预确认（复审未重开） |
| Q-A2 | 旧 CSV 默认怎么处理？ | **不动**；新增显式六态导出模式 | 已预确认（复审未重开） |
| Q-A3 | 过渡态进不进六态合计？ | **不进**；单独定序、单独分母 | 已预确认（复审未重开） |
| Q-A4 | 协议版本与归属 | `CLI_SCHEMA_VERSION` 1.0 → 1.1；BL-008 归 **v3.3.0**；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不动 | 已预确认（复审未重开） |
| Q-B1 | `--verdict` 与 `--verdict-group` 同时出现 | **同意推荐 A**：两者互斥，同给报 `E_BAD_ARGS`；`error.details` 固定 `param="--verdict-group"`、`conflict_with="--verdict"`；理由＝防止冗余或矛盾过滤（不解释成「禁止一切交集」） | 已复审（2027-01-01 同意）→ §5.2 |
| Q-B2 | `report` 是否增加聚合组计数 | **同意推荐 A（附 M-2 / M-3）**：新增 `verdict_group_counts`，同一份行集计算：`true_side = true_lossless + suspected_upscale`，`fake_side = fake_lossless + lossy_transcode`；error / DRM / unknown / 过渡态不进两组；出现位置见 §5.2（含 `export --format json` 复用 `build_report_doc`） | 已复审 → §5.2 |
| Q-G1 | 顶栏「真无损」卡与表格聚合筛选如何消歧 | **采纳 A 加强版（M-5）**：「真无损」→「严格真无损」、「疑似假无损」→「假无损侧」（双卡可见消歧）；可访问说明写明 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`（不只在 tooltip） | 已复审 → §5.3，Step 2 入场门 |
| Q-C1 | 显式六态导出模式的入口形态（CLI 参数名 / GUI 选项） | **同意推荐 A（附 M-6）**：`export --verdict-csv legacy\|six`，默认 `legacy`；非 CSV 显式传 `legacy` 或 `six` 都报 `E_BAD_ARGS`；GUI 默认项「旧版兼容（旧列＋旧行集合）」；six 列 / 行集合 / 空值契约见 §5.4 | 已复审 → §5.4，Step 3 入场门 |
| Q-H1 | `export --format html` / GUI HTML 是否迁移六态 | **同意推荐 A（附 M-7）**：保留旧汇总卡 DOM、`fake-row`、证据卡标题；新增独立六态汇总区 + 每行 `data-verdict`；验收断言旧卡 / fake-row / 证据卡标题不变且新属性 / 六态计数正确 | 已复审 → §5.5，Step 3 入场门 |

## 7. 分步计划（每步：新增测试 + 旧行为回归 + 独立停点）

| Step | 内容 | 新增测试 | 旧行为回归 | 停点 / 入场门 |
|---|---|---|---|---|
| **Step 0**（已完成并复审 2027-01-01） | 只读设计：§4 矩阵 + §5 契约 + §6 Q 表 | 无（不改代码） | 无 | 顾问席复审：有条件通过 → M-1~M-4 落入任务书并只读回读核验（§11） |
| **Step 1**（core + CLI）**已完成、提交并推送（2027-01-01；`25d228c` + `10cc222`；四端一致，CI success）** | `verdict_group` 参数、`capabilities`、`CLI_SCHEMA_VERSION` 1.1、PRD AC-P1-3 修正 | 新增 `--verdict-group` 正 / 负例（含 `E_BAD_ARGS` 的 `param` / `conflict_with` 固定字段）；单值 `fake_lossless` 回归（PRD 冲突项）；`query.py` / `_write.py` 谓词测试；**新建共享 golden fixture**（六态、过渡态 3 键、`unknown`、DRM、`24bit+截断` 优先级）供 Step 1–3 共用 | 旧输出快照**白名单**比对（§5.6）；`test_ai_cli_protocol.py` / `test_ai_cli_phase1.py` / **`test_ai_cli_phase2.py` / `test_ai_cli_phase2b.py`** / `phase3` / 冻结 49 重跑 | 独立停点：Step 1 验收报告 → 所有者已批准提交 / 推送并放行 Step 2 |
| **Step 2**（GUI）**已完成、提交并推送（2027-01-01；`371fe16` + `265d8f4`；CI success）** | 表格筛选文案 + 4 精确项、导出范围谓词（M-1 修正 + 登记）、顶栏双卡消歧（M-5）、共享排序、NL `verdict_keys` | 新增 `test_bl008_step2.py`（55 项）；NL `verdict_keys` 白名单 + `is_fake` / `upscale_only` 兼容 + 交集；**M-1 两类回归：导出范围选严格真无损时 DRM / 未完成 / error 行不写入 CSV 与 HTML** | 既有 GUI 测试回归（`test_theme_*` / `test_cockpit_ui.py` / `test_verdicts_core.py` / `test_cross_query.py`）；全量 63 套件全绿；动态审计 60 入口通过 | 独立停点：Step 2 验收完成（§10）→ 所有者 2027-01-01 批准提交 / 推送并放行 Step 3；AtomGit 同步被限流待重试 |
| **Step 3**（总验收）**已放行；本地实施与总验收完成（2027-01-01，未提交、未推送、未发版）** | CSV / HTML 收口 + 总验收（M-6 / M-7 入场门已满足） | `test_bl008_step3.py` 35 项：显式六态 CSV 导出（17+3 列、空值规则、非 CSV 显式传值 `E_BAD_ARGS` 负例）；HTML 旧卡 / `fake-row` / 证据卡标题不变 + `data-verdict` + 独立六态区断言；共享 golden fixture 全链复用 | 旧 CSV 默认逐字节 / 行集合不变；全量门禁 **64 套件全绿**；动态审计 **60 入口无异常**；冻结包重打 + 冻结 **51/51**；文档收尾（AI_CLI / PRD / VERDICT_STATES / release notes） | 总验收报告 → 交所有者决定 Step 3 提交 / 推送 / 发版（当前未提交、未推送、未发版） |

## 8. 验收标准

- **Step 0**：矩阵与代码行号可复核；§5 契约无内部矛盾；§6 每个 Q 都有结论或推荐。→ 2027-01-01 复审「有条件通过」，M-1~M-7 已落入本稿（§11）。
- **Step 1**：① `--verdict fake_lossless` 单值只回假无损（旧 PRD AC-P1-3 冲突项回归）；② `--verdict-group true_side` 与 `fake_side` 结果 = 两组六态键并集且互不相交，**不含 `drm` / `error` / `unknown` / 过渡态**；③ `--verdict` 与 `--verdict-group` 同给 → `E_BAD_ARGS`，`details` 含 `param="--verdict-group"`、`conflict_with="--verdict"`；④ `report` 文档 `verdict_group_counts` 键序 / 取值满足 §5.2，且 `verdict_counts` 键形与取值不变；⑤ **旧输出快照差异不超出 §5.6 白名单**（协议版本 1.1、capabilities 新参数与说明、report 新字段、新参数与 filters 回显），白名单之外任何差异（含 md / html 文本除 `cli_schema_version` 版本行外的任何差异）算失败。
- **Step 2**：GUI 旧聚合入口文案已改、4 精确项可用；导出范围走 `verdict_key` 谓词并**按 M-1 排除旧「仅真无损」混入的 DRM / 未完成 / error 行（已登记为修正，CSV / HTML 两类回归绿）**；顶栏双卡文案为「严格真无损」/「假无损侧」且可访问说明含 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`（M-5）。
- **Step 3**：旧 CSV 默认逐字节 / 行集合不变；six CSV 满足 §5.4（17+3 列、行集合、空值规则、非 CSV 显式传 `legacy` 或 `six` 报 `E_BAD_ARGS`）；HTML 满足 §5.5（旧卡 / `fake-row` / 证据卡标题不变 + 新六态区 + `data-verdict` 正确）；全量门禁 + 动态审计 + 冻结包全绿；文档口径一致。

## 9. 不变量

- `core/analyzer.py` 零改动；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变。
- `--verdict` 精确语义不得改；旧 CSV 默认不得改；旧 `is_fake` / `upscale_only` / `fake-row` 兼容面不得破；`verdict_counts` 键形与 extra / unknown 行为不得改；`render_markdown` / `render_html` 本批不改；旧 HTML 汇总卡 DOM 不得改。
- 不做 BL-006 / BL-007 / BL-016 / BL-020（各有归属）。
- 只显式 `git add <文件>`；不碰 `docs/skill/`、`ui-design-runs/`；不推 gitee。

## 10. 实施记录

| 日期 | Step | 结果 |
|---|---|---|
| 2026-12-30 | Step 0 | 只读勘察完成，§4 矩阵 / §5 契约 / §6 Q 表起草（v1）→ 提交 → 交顾问席复审；Step 1–3 未放行 |
| 2027-01-01 | Step 0 复审 | 顾问席复审：**有条件通过**（K-1 / K-2 / K-6 需修订；K-3 / K-4 / K-5 有条件通过；K-7 通过）；必须修改 M-1~M-7；逐 Q：Q-B1 A / Q-B2 A / Q-G1 A 加强版 / Q-C1 A / Q-H1 A；**附条件放行 Step 1（core + CLI）**，条件＝M-1~M-4 落入任务书并完成只读回读核验；M-5~M-7 登记为 Step 2 / Step 3 入场门；**不放行 Step 2 / Step 3，不授权提交、推送或发版** |
| 2027-01-01 | Step 0 修订（v2） | 按 M-1~M-7 修订本任务书 §4 / §5 / §6 / §7 / §8 / §11；可选建议 3 条已登记（共享 golden fixture、Q-B1 details 固定字段、复审包工作树描述修正） |
| 2027-01-01 | 只读回读核验 | 回读本文件 v2 全文核对 M-1~M-7 落点（§11 映射表逐项）+ `git hash-object` 记录新 blob；未改任何代码、未提交、未推送 |
| 2027-01-01 | 文案勘误（v2 工作树稿） | 实施 Step 1 前核对代码发现：`render_markdown` / `render_html` 会打印 `cli_schema_version` 行，协议 1.0→1.1 后 `report` md/html 与 `export --format md` 正文该行同步变化 → §5.2 / §5.6 / §8 的「md/html 文本不变」改为「除 `cli_schema_version` 版本行外文本不变」；并将 §5.6 白名单表述补上「新参数与 filters 回显」 |
| 2027-01-01 | Step 1 实施（本地，未提交未推送） | 所有者指示「列出需要我决策的事项，其他按你推荐执行」后按推荐启动：`core/verdicts.py` 新增 `VERDICT_GROUPS` / `VERDICT_GROUP_KEYS` / `verdict_group_of` / `verdict_group_counts`（旧 `verdict_counts` 未改）；`cli/protocol.py` `CLI_SCHEMA_VERSION` 1.0→1.1；`cli/args.py` query 与 plan rename/organize/dedupe 新增 `--verdict-group`（report/export 无）；`query.py` / `plan.py` filters 回显 + 过滤 + 互斥 `E_BAD_ARGS`（details 固定 `param="--verdict-group"`、`conflict_with="--verdict"`）；`_write.py` `item_matches_filters` / `load_items` 增形参并透传；`report.py` `build_report_doc` 新增 `verdict_group_counts`（同一行集派生；`export --format json` 复用）；`capabilities.py` conventions 新增 `verdict_groups`；`docs/tasks/PRD_v3.2.0_AI接入CLI.md` AC-P1-3 措辞修正；新增 `tests/golden_verdict_fixture.py`、`tests/bl008_snapshot_util.py`、`tests/fixtures/bl008_step1_legacy_snapshot.json`（改代码前采集的 16 键基线）、`tests/test_bl008_step1.py`（61 项）；更新 `test_ai_cli_protocol.py` 3 处版本断言与 `test_ai_cli_phase3.py` filters 回显断言 |
| 2027-01-01 | Step 1 自测 | `C:\Program Files\Python311\python.exe`：`test_bl008_step1.py` 61/61、`test_ai_cli_protocol.py` 157/157、`test_ai_cli_frozen.py` 49/49（旧 1.0 冻结构建未重建，仍断言 1.0）、`test_ai_cli_phase3.py` 374/374、`test_verdicts_core.py` 63/63、`phase1` 174/174、`phase2` 87/87、`phase2b` 86/86；全量 `tests/run_all.py` **62 个测试套件全部通过**（含新增 `test_bl008_step1.py`；以 Python 3.11 运行；默认沙箱 `python` 3.13 缺 PyQt6 / mutagen） |
| 2027-01-01 | Step 1 文档同步 | `PLAN_v0.2_后续计划.md`（头状态 / §2 P0-A、P0-B、P1、P2 / §6 下一步）、`BACKLOG.md` 顶部增量块 + BL-008 行、`docs/handoff/INDEX.md` 续二十七；均本地工作树更新，未提交、未推送 |
| 2027-01-01 | Step 1 提交 / 推送 / 同步 | 所有者批复「批准提交」「批准推送」「放行 Step 2」「冻结 CLI exe 留到 Step 3 总验收 / 发版前再重打」。Step 1 按两提交落库并推送：`25d228c`（文档同步）+ `10cc222`（Step 1 core+CLI，协议 1.1）；GitHub Actions `tests` run `53119711317` completed / success；AtomGit 镜像页 Pull → 立即同步完成，`git ls-remote` 核验 origin / GitHub / AtomGit / gitcode 四端 main 一致 `10cc222` |
| 2027-01-01 | Step 2 启动（所有者放行） | 所有者已放行 Step 2（GUI，含 M-1 / M-5 入场门）；冻结 CLI exe 按所有者决定不现在重建，留到 Step 3 总验收 / 发版前再重打 |
| 2027-01-01 | Step 2 实施（本地，未提交未推送） | `core/verdicts.py` 新增共享排序 / 谓词 / 文案常量（`VERDICT_SORT_KEYS` / `VERDICT_SORT_RANK` / `verdict_sort_rank` / `verdict_matches_filter` / `VERDICT_GROUP_LABELS` / `VERDICT_KEY_FILTER_LABELS`）；`widgets/result_model.py` 第 4 列改共享排序位次 + `ResultProxyModel.set_verdict_filter` 精确过滤；`widgets/result_table.py` 筛选文案改为真无损侧（含疑似升频）/ 假无损侧（含有损转码）/ 严格真无损 / 疑似升频 / 假无损（狭义）/ 有损转码，combo 宽度约束 + tooltip 防 1280 工具栏截断；`widgets/summary_bar.py` 双卡标题改「严格真无损」/「假无损侧」+ 可见口径 label `口径：总曲目 = 严格真无损 + 疑似升频 + 假无损侧` + 可访问说明 / tooltip（保留 4 张 StatCard 与旧行为）；`app_controllers.py::_pick_scope` 统一按 `verdict_matches_filter` 判定并补 4 精确项，旧 `not is_fake` 的「仅真无损」废弃（M-1：严格真无损有意排除 DRM / error / 未完成行）；`core/query_filters.py` normalize 带 `verdict_key` + `matches` 支持 `verdict_keys` 白名单交集；`core/ai_advisor.py` `_QUERY_SYSTEM` 补 `verdict_keys` + `parse_query_reply` 白名单清洗；`widgets/guide_dialog.py` 文案同步；`tests/golden_verdict_fixture.py` detail 补全；`tests/test_cockpit_ui.py` 与 `dev/audit_slots_dynamic.py` 文案同步 |
| 2027-01-01 | Step 2 验收（本地） | 新增 `tests/test_bl008_step2.py` **55/55** 通过（核心共享排序 / 谓词 / 文案、ResultTable 筛选与搜索交集、第 4 列稳定六态排序、SummaryBar 双卡与口径、NL `verdict_keys` 清洗 / 交集 / 兼容、`_pick_scope` 与 M-1 CSV / HTML 两类导出回归）；受影响套件 `test_theme_p1.py` 71/71、`test_theme_review_fixes.py` 54/54、`test_cockpit_ui.py` 74/74、`test_verdicts_core.py` 63/63、`test_cross_query.py` 48/48 通过；`tests/run_all.py` **63 个测试套件全部通过**；`dev/audit_slots_dynamic.py` **60 入口无异常**。非套件脚本 `dev/m46_gui_test.py` 仍为旧筛选文案 / 索引，本轮未同步、未纳入门禁 |
| 2027-01-01 | Step 2 文档同步 | 本任务书头部 / §3 / §7 / §10 回写 Step 1 提交推送与 Step 2 验收；`PLAN_v0.2_后续计划.md`、`BACKLOG.md`、`docs/handoff/INDEX.md` 续二十八同步；Step 2 代码 / 测试 / 文档均停在本地工作树，未提交、未推送，待所有者批准 |
| 2027-01-01 | Step 2 提交 / 推送 / CI | 所有者批复「批准提交」「批准推送」「放行 Step 3」。Step 2 按两提交落库并推送：`371fe16`（GUI 六态筛选 / 导出范围 / 双卡消歧 / NL `verdict_keys` + `tests/test_bl008_step2.py`）+ `265d8f4`（任务书 / PLAN / BACKLOG / INDEX 文档同步），`git push origin main` 与 `git push github main` 成功；GitHub Actions `tests` run `53122066511` completed / success（head `265d8f4`）；AtomGit 镜像页 Pull →「立即同步」被限流（提示「请勿频繁操作，请103分钟后再试」），`git ls-remote` 核验 AtomGit / gitcode main 仍为 `10cc2220390d56166f0b1f8c6c4e6d2a7961eba5`（待窗口后重试，不绕过） |
| 2027-01-01 | Step 3 实施（本地，未提交未推送未发版） | **M-6 CSV**：`core/csv_exporter.py` 新增 `CSV_VERDICT_COLUMNS` / `CSV_SIX_COLUMNS`（20 列）/ 模式常量与标签、`build_csv_rows(items, verdict_csv)`、`_validate_mode` / `_include_item` / `_verdict_cells`；legacy 输出逐字节不变，six 追加 `verdict_key` / `verdict_label` / `verdict_group`（group 仅 `STATUS_DONE` 非空），GUI six 行集 = done + DRM + 当前内存 error（`item_to_row` 新增 `STATUS_ERROR` 空白模板），CLI six = done + DRM；`cli/args.py` export 新增 `--verdict-csv legacy|six`（默认 legacy，跟踪显式传入）；`cli/commands/export.py` 非 CSV 显式传 `legacy` 或 `six` 一律 `E_BAD_ARGS`（`param="--verdict-csv"`）；`app_controllers.py::on_export_csv` 在 QFileDialog 前用 `QInputDialog.getItem` 选导出模式（默认「旧版兼容（旧列＋旧行集合）」）。**M-7 HTML**：`core/html_report.py` 新增 `_six_summary_section(items)`（`<section id="verdict-six-summary" data-section="verdict-six">`，6 个 `li[data-verdict][data-count]` 固定序、`六态合计 N（不含过渡态与 unknown）`、过渡态 `data-transitional` / other 计数），明细行加 `data-verdict`；旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row` 类、证据卡标题、`_CSS` 均未动。**测试**：新建 `tests/test_bl008_step3.py`（35 项）；`tests/bl008_snapshot_util.py` 新增 `strip_step3_html_additions`；`tests/test_bl008_step1.py` export_html 旧快照按批准新增剥离后逐键一致（61/61）；`tests/test_bl008_step2.py` 补 `QInputDialog` fake（55/55）；`tests/test_ai_cli_frozen.py` 协议断言升 1.1 + capabilities `--verdict-csv` / `--verdict-group` / `conventions.verdict_groups` + 冻结 `export six` 冒烟（51/51）。**冻结包**：按所有者「留到 Step 3 总验收 / 发版前再重打」执行 `PyInstaller --noconfirm --clean SonicCheckCLI.spec`（PyInstaller 6.21.0 / Python 3.11.9），`dist/SonicCheckCLI` 113 文件 / 51.3 MB，不含 ffmpeg / ffprobe；`version` 报 `app_version 3.2.2` / `cli_schema_version 1.1` |
| 2027-01-01 | Step 3 总验收（本地） | `test_bl008_step3.py` 35/35、`test_bl008_step1.py` 61/61、`test_bl008_step2.py` 55/55、`test_ai_cli_frozen.py` 51/51；受影响套件 `test_ai_cli_protocol.py` 157/157、`phase1` 174/174、`phase2` 87/87、`phase2b` 86/86、`phase3` 374/374；`tests/run_all.py` **64 个测试套件全部通过**；`dev/audit_slots_dynamic.py` **60 入口无异常**。APP_VERSION 未改（仍 3.2.2），未发版；README 仍锁正式版 v3.2.2 |
| 2027-01-01 | Step 3 文档回写（本地，未提交未推送） | 本任务书头部 / §3 / §7 / §10；`docs/tasks/PLAN_v0.2_后续计划.md`（头状态 / §2 P2 / §6）；`docs/tasks/BACKLOG.md`（顶部增量块 + BL-008 行）；`docs/handoff/INDEX.md` 续二十九；`docs/design/AI_CLI.md`（头部 v3.3.0 说明 / 协议 1.1 / `--verdict-group` / `verdict_group_counts` / `--verdict-csv` / HTML 六态区 / 新增「BL-008 六态契约迁移（v3.3.0）as-built」/ 验证方式）；`docs/tasks/PRD_v3.2.0_AI接入CLI.md` v1.5（AC-BL008-1~6 + F-1 / F-2 参数 + 变更记录）；`docs/design/VERDICT_STATES.md`（头部提示 / §4 消费面 / §6 机器键 / 数据流 / 关键决策 / 边界 / 改动指引 / 验证 / 新增 §7 as-built）；新建 `docs/release/release_notes_v3.3.0.md`（登记 M-1 行为修正）。README / `使用说明.txt` / `APP_VERSION` 未动；均未提交、未推送 |
| 2027-01-01 | Step 3 提交 / 推送 / CI | 所有者批复「需要我拍板的第一个事情批准，第二个也批准，第三个按你的建议来开始执行」后落库：`17d7ec2`（CSV 双模式 / HTML 六态区 / GUI 模式选择 / Step 3 测试 / `dev/m46_gui_test.py` 新筛选文案与索引及 CSV 模式弹窗桩）+ `2f15b9a`（Step 3 文档回写 + 发布说明初稿）；`git push origin main` 与 `git push github main` 成功；GitHub Actions `tests` run `53142566684` completed / success（head `2f15b9a`） |
| 2027-01-01 | v3.3.0 发版准备 | `APP_VERSION` / `_FALLBACK_APP_VERSION` 升 `3.3.0`；README（顶栏 / 下载区 / AI CLI 节 / M19）与 `使用说明.txt`（v3.3.0 + 本版要点 + 示例）更新；`test_theme_review_fixes.py` README 版本断言同步（54/54）；`test_bl008_step1.py` 旧快照同步 `app_version` 发版期望（61/61）；PyInstaller 重打 GUI（290 文件 / 447.6 MB）与 CLI（113 文件 / 51.3 MB；`version` 报 3.3.0 / 1.1）；`tests/run_all.py` **64 套件全绿**、动态审计 **60 入口无异常**、`test_ai_cli_frozen.py` **51/51**；发布包 `dist/SonicCheck_v3.3.0_win64.zip` **204,859,259 bytes** / SHA256 `DAE78E7411515A5805731DC8F2833C098E09E1910FEEFC3845480CB2F7E3D78F`（403 文件 / 0 目录条目 / 顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`）；中文 + 空格路径解压冒烟（version / doctor 9/9 含 ffmpeg 9.0.2 / query `--verdict-group true_side` matched=2 / report html / export csv six 20 列 6 数据行 / GUI 8s 存活）通过 |
| 2027-01-01 | v3.3.0 发版与 Release | 发版准备提交 `36113a0` 推 origin + GitHub（GitHub Actions `tests` run `53144045381` completed / success；`build` run `53144066512` completed / success，自动建 `v3.3.0-ci` 草稿 id `506498613`，不发布不删除）；附注 tag `v3.3.0`（对象 `8e72a44` → `36113a0`）推 origin + GitHub；AtomGit 镜像页 Pull →「立即同步」一次通过（`git ls-remote` 核验 AtomGit / gitcode main = `36113a0`、tag `v3.3.0` 可见，四端一致）；GitHub Release id `506494810` 已 Publish（`published_at 2027-01-01T13:25:07Z`，Latest / Immutable；asset id `983853990`、state=uploaded、size 204,859,259、digest 一致；直链 HTTP 200 / Content-Length 204859259 / `application/octet-stream`）；AtomGit Release 已上架（`release_status=latest`、target `36113a0`、attach id `524975` / size 204,859,259 / digest 一致；直链 HTTP 200 / Content-Length 204859259 / `application/zip`）；AtomGit 临时经典令牌 `soniccheck-v330-release-temp`（用户只读 / 项目读写 / Repository 读写，其余禁止）用后网页删除，旧令牌复测 401，本机临时文件清理；发布说明 / 本任务书 / PLAN / BACKLOG / INDEX 回填提交并推 origin + GitHub |

## 11. 复审意见落地对照（M-1~M-7，2027-01-01）

| # | 顾问席要求（摘要） | 本稿落点 |
|---|---|---|
| M-1 | 修正 M7 及导出迁移口径：`not is_fake` 会含 DRM / 未完成行、并非 `StatusKind.TRUE`；改 `true_side` 后有意排除 → 登记 GUI 行为修正，补 CSV / HTML 两类回归及发布说明，不称旧选择集合不变 | §4 M7 行；§5.1 原则 6；§5.3 导出范围行；§7 Step 2；§8 Step 2 |
| M-2 | 收紧六态定义与分母：两侧聚合仅 `STATUS_DONE` 成立；删无限定「`true_side = not is_fake`」；写明 `24bit` / `DR仅` 优先于 `截止` / `截断`；`unknown` 与过渡态分开；保留旧 `verdict_counts` 键形与 extra / unknown 行为；新契约另定义六态合计 / 过渡态 / 其他项，不得暗改旧 report | §4 定义块（判定顺序、聚合边界、旧契约、新计数口径）；§5.1 原则 4/5/6；§5.2 `verdict_group_counts` 行 |
| M-3 | 修正 CLI 适用面：§5.2 `--verdict` 删 `report`；Q-B2 注明 `build_report_doc()` 被 `export --format json/md` 复用，写清 `verdict_group_counts` 的可观察输出 | §5.2 `--verdict` 行、`verdict_group_counts 出现位置` 行；§4 M3 行；§6 Q-B2 |
| M-4 | Step 1 快照差异改白名单（协议版本 1.1、verdict-group 能力与回显、verdict_group_counts 等批准字段，其余结构不变）；补 `test_ai_cli_phase2.py`、`test_ai_cli_phase2b.py`；Step 2 停点补「经批准再进 Step 3」 | §5.6；§7 Step 1 / Step 2；§8 Step 1 |
| M-5 | Q-G1 双卡可见消歧：「真无损」→「严格真无损」、「疑似假无损」→「假无损侧」；可访问说明写 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`，不能只藏 tooltip | §5.3 顶栏行；§6 Q-G1；§7 Step 2 入场门；§8 Step 2 |
| M-6 | Q-C1 补齐 six CSV schema：旧 17 列后追加 `verdict_key` / `verdict_label` / `verdict_group` 的名称、顺序、空值规则；GUI six = done + DRM + 当前内存 error、CLI 无历史 error；GUI 默认项写「旧版兼容（旧列＋旧行集合）」；非 CSV 显式传 `legacy` 或 `six` 都报 `E_BAD_ARGS` | §5.4；§6 Q-C1；§7 Step 3 入场门；§8 Step 3 |
| M-7 | Q-H1 写清旧汇总卡：保留旧卡与 DOM 不变，新增明确命名六态汇总区，每行 `data-verdict`；验收断言旧卡 / `fake-row` / 证据卡标题不变及新属性 / 六态计数正确 | §5.5；§6 Q-H1；§7 Step 3 入场门；§8 Step 3 |

**可选建议（已登记采纳）**：① 共享 golden fixture 覆盖六态、过渡态三键、`unknown`、DRM、`24bit+截断` 优先级 → §7 Step 1 新增测试列；② Q-B1 `error.details` 固定 `param` / `conflict_with` → §5.2 组合行、§6 Q-B1；③ 复审包自身为未跟踪文件 → 复审包头部工作树描述已修正（`docs/reviews/REVIEW_…md`、`docs/skill/`、`ui-design-runs/`）。

## 12. 顾问席复审结论（2027-01-01，原文要点）

- **总结论：有条件通过**。基线核对：`HEAD=fddb74fbf5a7ab66c57b0d743f42dceff8ce302f`，任务书 blob 与复审包声明的 `f79cf12a…` 一致；未重开 Q-A1~A4。主体方向、双轨契约和分步思路成立；修订前不应直接开始 Step 1 编码。
- **放行意见：附条件放行 BL-008 Step 1（core + CLI）**——条件：M-1~M-4 落入任务书并完成只读回读核验；M-5~M-7 同步登记为 Step 2 / Step 3 对应入场门。**此次意见不放行 Step 2、Step 3，也不授权提交、推送或发版。**
- 顾问席本轮仅做只读复审（未改文件、未跑测试、未提交或推送）。
