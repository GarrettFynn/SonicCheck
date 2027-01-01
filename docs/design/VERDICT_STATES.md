# 判定状态口径设计（六态 / 二态，v3.1.0 口径 + BL-001 as-built + v3.3.0 BL-008 as-built）

> 一句话：SonicCheck 里「判定」有三层口径——引擎的 `is_fake` 二态、模型的 `StatusKind` 七值、展示的 `verdict_for` 六态（外加过渡态）。这篇文章讲清每层是什么、谁在用、哪里还是二态，改动前先看这里。
>
> 来源基线：`core/verdicts.py`（v3.2.0 BL-001 / DEP-01 落地的 Qt-free 单一实现）、`core/analyzer.py`、`models/result_item.py`、`widgets/result_model.py`、`widgets/result_style.py`、`app_controllers.py`、`main_window.py`、`core/csv_exporter.py`、`core/html_report.py`、`core/query_filters.py`、`core/marks.py`（判定口径 v3.1.0，`ENGINE_VERSION=1`）。判定算法本身（三规则、六维评分）见 `core/analyzer.py` 与 `docs/design/ARCHITECTURE.md`，本文不重复推导。
>
> **v3.3.0 BL-008 更新提示（2027-01-01）**：BL-008 采用「**保留旧聚合 + 新增六态精确**」双轨，不是单向二态改六态。§1–§3 的引擎 / 模型 / 展示层定义未变；§4 使用方对照表已按 Step 1–3 as-built 更新（涉及旧筛选 / 导出 / CSV / HTML / NL 的消费面）；§6 机器键补充聚合组与共享谓词；**§7 为 v3.3.0 迁移记录（M-1~M-7）**。历史 v3.1.0「二态未迁移」段落仅作背景，不再代表现行导出 / 筛选 / CSV / HTML 口径。

## 目标与非目标

**目标**

- 给「同一首歌到底显示成什么状态、算哪一档」一个可查的单一答案：字段来源、判定顺序、tone 颜色、每个消费方用的是哪层口径。
- 标出二态契约与六态展示尚未统一的地方（v3.1.0 明确保留的缺口），避免改 UI 或改导出时把两边当成一回事。
- 标出改判定文案/新增状态时会被牵连的文件与测试。

**非目标**

- 不重写、不解释假无损三规则与六维评分公式（`core/analyzer.py` 为冻结区，`ENGINE_VERSION=1`，改口径须递增引擎版本并跑全字段比对，见 DEC-001）。
- 不描述 v3.2.0 AI CLI 的迁移方案（见 `docs/tasks/PRD_v3.2.0_AI接入CLI.md` 的 DEP-01 与 §8）；这里只记 as-built：Qt-free 单一实现已落在 `core/verdicts.py`（BL-001 / DEP-01，2026-12-27），`widgets/` 改为再导出。
- 不把「标记（marks）」当判定：标记是另一套独立数据（`docs/design/MARKS.md`），见 §边界与失败模式。

## 数据结构 / 接口

### 1. 引擎层（事实字段，`core/analyzer.py` + `models/result_item.py`）

`ResultItem` 与判定相关的字段：

| 字段 | 类型 | 含义 / 来源 |
|---|---|---|
| `status` | str | `STATUS_PENDING="pending"` / `STATUS_ANALYZING="analyzing"` / `STATUS_DONE="done"` / `STATUS_ERROR="error"` / `STATUS_CANCELLED="cancelled"`（v2.0）/ `STATUS_DRM="drm"`（v2.2.0） |
| `is_fake` | bool | **唯一进入引擎判定的布尔**：done 行由 `analyzer.analyze()` 的 `fake_lossless` 写入；缓存/增量路径（`core/incremental.py`）原样往返 |
| `fake_reasons` | list[str] | 命中三规则时追加的原因文案（见下），可多条并存 |
| `score` / `cutoff_60db` / `dr` | float | 六维评分与两项主指标（展示、排序、筛选、评分条用） |
| `detail["upscale_hint"]` | str | 疑似升频**展示提示**，空串表示无；`core/analyzer.py::upscale_hint(meta, cutoffs, dr)` 产出；**不参与判定/评分**（V14-3） |
| `detail["insufficient"]` | bool | 数据不足（`cutoffs['-60dB'] <= 0 or dr == 0`，如静音/过短）；**仅展示，不参与判定/评分**（v2.0.2） |
| `detail["cutoffs"]` / `cliff` / `cliff_freq` / `dr` / `correlation` / `peak` / `spectrum` / `meta` | 混合 | 原始证据（`spectrum` 为 256 点频谱概要）；`spectrum`/`insufficient`/`upscale_hint` 在 `dev/compare_new_vs_legacy.py` 全字段比对时排除 |
| `detail["drm_hint"]` | str | DRM 提示文案（`core/drm.py`） |

`analyzer.analyze()` 的假无损三规则（`core/analyzer.py:541-551`，原样摘录条件）：

1. `cliff and cliff_freq < 20000` → 追加 `"频谱在 {cliff_freq:.0f}Hz 处断崖式截断"`；
2. `0 < cutoffs['-60dB'] < 16000` → 追加 `"-60dB截止仅 {…}Hz"`；
3. `meta['bit_depth'] >= 24 and 0 < dr < 4` → 追加 `"24bit但DR仅{dr:.1f}dB，疑似有损源升频"`。

任意一条成立 → `fake_lossless = True`。`upscale_hint` 的两条独立条件（`core/analyzer.py:578-592`）：`sample_rate >= 88200 and 0 < cutoff-60dB < 20000`，或 `bit_depth >= 24 and 0 < dr < 6`。

> 注意：24bit 且 DR<4 的歌**同时**满足假无损第 3 条和 upscale_hint；因为 `is_fake=True`，它最终显示为「假无损」，不会显示「疑似升频」。`疑似升频` 只出现在 `is_fake=False` 的行上（见 §决策表）。

### 2. 模型层：`StatusKind` / `kind_of`（`core/verdicts.py`，Qt-free）

```python
# core/verdicts.py（BL-001 / DEP-01）：只 import enum + models.result_item 的状态常量
class StatusKind(Enum):
    TRUE = "true"; FAKE = "fake"; ERROR = "error"; ANALYZING = "analyzing"
    PENDING = "pending"; CANCELLED = "cancelled"; DRM = "drm"

def kind_of(item: ResultItem) -> StatusKind:
    # done → FAKE if item.is_fake else TRUE
    # error → ERROR；analyzing → ANALYZING；cancelled → CANCELLED；drm → DRM；其余 → PENDING

# widgets/result_model.py 顶层改为再导出，GUI 侧导入路径不变：
from core.verdicts import StatusKind, kind_of
```

- 7 个枚举值 = **六态判定所需的 4 个结果轴（TRUE / FAKE / ERROR / DRM）+ 3 个过渡态（ANALYZING / PENDING / CANCELLED）**。
- 模型角色：`KIND_ROLE = UserRole+2`（仅第 4 列「状态」）、`RESULT_ITEM_ROLE = UserRole+3`（整个 `ResultItem`）、`PATH_ROLE`、`MARK_ROLE`、`SPECTRUM_ROLE`。
- `DisplayRole` 第 4 列为 `_STATUS_TEXT[kind_of(item)]`：`● 真无损`、`● 假无损`、`! 失败`、`分析中…`、`○ 等待`、`已取消`、`DRM 保护`；`ForegroundRole` 取 `_STATUS_COLOR`（TRUE `sem_ok`、FAKE/ERROR `sem_bad`、DRM `sem_warn`、其余 `text_muted`）。
  **`DisplayRole` 这一层仍是二态**：done 行只有「真无损 / 假无损」，不知道「疑似升频 / 有损转码」。`ResultItemDelegate` 自己调 `verdict_for` 画徽章，绕开了这段文字（见 §使用方对照表）；v3.3.0 BL-008 未改 `DisplayRole` 文本，筛选与导出另走六态 / 聚合双轨（§7）。
- `sort_by_column` 第 4 列排序键 = 共享稳定位次 `verdict_sort_rank(verdict_key(item))`（v3.3.0 BL-008；旧 `kind_of(r).value` 仅历史口径）。
- `ResultProxyModel` 筛选（v3.3.0 BL-008）：`set_verdict_filter` 走 `verdict_matches_filter`，支持 `FILTER_ALL="全部"`、聚合项「真无损侧（含疑似升频）」「假无损侧（含有损转码）」、4 个精确项「严格真无损」「疑似升频」「假无损（狭义）」「有损转码」；`FILTER_PENDING="只看待处理"` 仍按 `MARK_ROLE` 的 pending 标记过滤，与判定无关。旧 `_KIND_BY_FILTER = {FILTER_TRUE: StatusKind.TRUE, FILTER_FAKE: StatusKind.FAKE}` 二态映射已由 BL-008 替换（历史）。
- **Qt 依赖**：`core/verdicts.py` 是 Qt-free（`tests/test_verdicts_core.py` 断言导入后 `sys.modules` 里没有 `PyQt6` / `widgets`），CLI 与 `core/` 可直接复用 `kind_of` / `StatusKind`。`widgets/result_model.py` 仍因 `QAbstractTableModel` 与模块级 `widgets.theme.color()` 生成的 `COLOR_*` 而依赖 Qt，所以它顶层 `from core.verdicts import StatusKind, kind_of` **再导出**同名符号，GUI 侧 `from widgets.result_model import StatusKind, kind_of` 保持不变。

### 3. 展示层：`verdict_for`（`core/verdicts.py`，Qt-free）

```python
def verdict_for(item: ResultItem) -> tuple[str, str]:  # (展示标签, tone)
```

`tone ∈ {"ok", "warn", "bad", "info", "neutral"}`，经 `TONE_TOKEN` 映射到主题色（ok→`sem_ok`、warn→`sem_warn`、bad→`sem_bad`、info→`sem_info`、neutral→`text_muted`、accent→`accent_text`）；`badge_colors(tone)` 给徽章返回（底、边、前景）三色。

判定顺序（自上而下，命中即返回）：

| # | 条件 | 返回标签 | tone | 说明 |
|---|---|---|---|---|
| 1 | `kind is ERROR` | 失败 | bad | 非 done |
| 2 | `kind is DRM` | DRM 保护 | warn | 非 done，不参与评分 |
| 3 | `kind is ANALYZING` | 分析中 | info | 过渡态 |
| 4 | `kind is PENDING` | 等待 | neutral | 过渡态 |
| 5 | `kind is CANCELLED` | 已取消 | neutral | 过渡态 |
| 6 | `kind is TRUE` 且 `item.detail.get("upscale_hint")` 为真 | 疑似升频 | warn | 仅 `is_fake=False` 的行可出现 |
| 7 | `kind is TRUE` | 真无损 | ok | 含静音/过短的 `insufficient` 行（标签仍为真无损） |
| 8 | `kind is FAKE` 且 `fake_reasons` 拼接串含 `"24bit"` 或 `"DR仅"` | 假无损 | bad | 与第 2 条原因（截止）并存时**优先**判假无损 |
| 9 | `kind is FAKE` 且原因串含 `"截止"` 或 `"截断"` | 有损转码 | bad | 来自规则 1（断崖截断）或规则 2（截止） |
| 10 | `kind is FAKE` 其余情况 | 假无损 | bad | 兜底（原因文案不带上述关键词时） |
| 11 | 其他 | 未知 | neutral | 理论上到不了 |

**六态划分（展示口径）**：真无损 / 疑似升频 / 假无损 / 有损转码 / 失败 / DRM 保护；另外 3 个过渡态：分析中 / 等待 / 已取消。

```
is_fake=True  → StatusKind.FAKE → 假无损 或 有损转码（按 fake_reasons 关键词二选一）
is_fake=False → StatusKind.TRUE → 疑似升频（有 upscale_hint）或 真无损
非 done       → 失败（error）/ DRM 保护（drm）/ 分析中 / 等待 / 已取消
```

`core/verdicts.py` 内的配套函数（`widgets/result_style.py` 顶层 `from core.verdicts import ...` 再导出，导入路径不变）：

- `verdict_summary(item) -> str`：Inspector 摘要一句话。`status != done` 按状态给文案；`detail["insufficient"]` 优先返回「数据不足（静音或过短），未参与真假判定。」（**先于** 疑似升频/假无损分支）；疑似升频返回 `upscale_hint`；假无损/有损转码返回 `fake_reasons` 拼接；否则给「频谱延伸至…」/「未发现截断或转码痕迹…」。
- `verdict_note(item) -> (icon_name, text)`：Inspector 提示卡的复述文案；**当前没有调用点**（保留函数，仍无测试引用）。
- `tone_for_item(item)` = `verdict_for(item)[1]`；`score_value(item)`：非 done 或 `insufficient` 或 `score <= 0` 返回 `None`，否则钳到 0–100。
- 机器可读键（v3.2.0 新增）：`verdict_key(item)` / `verdict_counts(items, *, include_transitional=False)` / `VERDICT_KEYS` / `TRANSITIONAL_KEYS`，见 §6。
- `item_subtitle` / `format_text` / `duration_text` / `mark_summary`：留在 `widgets/result_style.py`，展示辅助，不参与判定。
- **Qt 依赖**：`core/verdicts.py` 无 Qt。`widgets/result_style.py` 仍 `from widgets.theme import color as token_color`（`widgets.theme` 会 import PyQt6），所以它只再导出 `verdict_for` / `verdict_summary` / `verdict_note` / `tone_for_item` / `score_value`，不再自己实现，也不再 import `widgets.result_model`。

### 4. 使用方对照表（最重要的一页）

| 场景 | 代码位置 | 口径 |
|---|---|---|
| 结果表「状态」列徽章（视觉） | `widgets/result_delegate.py::_paint_verdict`（`verdict_for`） | **六态** |
| 结果表「状态」列 `DisplayRole` / `ForegroundRole` | `widgets/result_model.py::data` | **二态**（`kind_of`：真无损/假无损 + 失败/DRM/过渡态） |
| 结果表排序 / 筛选 | `sort_by_column` 第 4 列 `verdict_sort_rank`（v3.3.0 BL-008 共享稳定位次）；`ResultProxyModel.set_verdict_filter` / `verdict_matches_filter` | **双轨**：聚合项「真无损侧（含疑似升频）」= `true_lossless` + `suspected_upscale`；「假无损侧（含有损转码）」= `fake_lossless` + `lossy_transcode`；另有 4 个精确项「严格真无损」「疑似升频」「假无损（狭义）」「有损转码」（仅 `STATUS_DONE` 四键命中；DRM / error / 过渡态不命中）；筛选与搜索交集、按 `verdict_key` 精确 |
| 底部汇总卡 | `main_window.py::_refresh_summary` → `SummaryBar.update_stats` | 总曲目 = `status==done` 行数；v3.3.0 BL-008 双卡可见标题「严格真无损」= `verdict_for(i)[0] == "真无损"` 严格计数（不含疑似升频）；「假无损侧」= `is_fake` 计数（done 行 = 假无损 + 有损转码）；可见口径 label `口径：总曲目 = 严格真无损 + 疑似升频 + 假无损侧`（另附可访问说明 / tooltip）；平均分 = done 行平均 |
| 扫描过程日志 | `app_controllers.py::on_file_done` | **六态**（`verdict_for(item)[0]`） |
| 扫描结束汇总日志 | `app_controllers.py::on_scan_finished` | **六态**计数（真无损 / 疑似升频 / 假无损 / 有损转码）+ DRM 保护 + 失败（+ 已取消） |
| Inspector 详情（徽章、评分环 tone、摘要、详情「判定」字段） | `widgets/inspector_panel.py::set_item / show_detail` | **六态**（`verdict_for` + `verdict_summary`） |
| Inspector 对比表判定行 | `widgets/inspector_panel.py::_show_compare_group`（`METRIC_ROWS` 来自 `compare_dialog`） | **六态**（`verdict_for(i)[0]`） |
| 旧 `CompareDialog` 判定行 | `widgets/compare_dialog.py::METRIC_ROWS` | **六态**（`verdict_for`） |
| 自然语言查询结果明细（展示行） | `app_controllers.py`（`_show_readonly_result` 前构造） | **六态**（`verdict_for(item)[0]`） |
| 自然语言查询的过滤条件 | `core/query_filters.py::normalize_item` / `matches`；`core/ai_advisor.py::_QUERY_SYSTEM` / `parse_query_reply` | **v3.3.0 BL-008**：normalize 带 `verdict_key`，`matches` 支持 `verdict_keys` 白名单交集（AI 回复经白名单清洗）；旧 `is_fake` 布尔 + `upscale_hint` 布尔 / `upscale_only` 兼容保留 |
| 导出范围选择 | `app_controllers.py::_pick_scope`（`verdict_matches_filter`） | **v3.3.0 BL-008（M-1 行为修正）**：聚合「真无损侧」= `true_lossless` + `suspected_upscale`；「假无损侧」= `fake_lossless` + `lossy_transcode`；另支持 4 个精确项（严格真无损 / 疑似升频 / 假无损（狭义）/ 有损转码）；旧 `not is_fake` 的「仅真无损」**废弃**——严格真无损有意排除旧集合混入的 DRM / error / 未完成行（登记为 GUI 行为修正）；旧 `is_fake` 的「仅假无损」语义对应新「假无损侧」 |
| CSV 导出列 | `core/csv_exporter.py`（`CSV_COLUMNS` / `CSV_SIX_COLUMNS` / `build_csv_rows`） | **v3.3.0 BL-008（M-6）**：`legacy` 默认 = 旧 17 列（二态列 `假无损` + `假无损原因` + 独立 `疑似升频` + `DRM/建议获取渠道`）与旧行集合（done + DRM）逐字节不变；`six` = 旧 17 列 + `verdict_key` / `verdict_label` / `verdict_group`（20 列；group 仅 done 非空），CLI six 行集 = done + DRM，GUI six = done + DRM + 当前内存 error（`item_to_row` 新增 `STATUS_ERROR` 空白模板）；`export --verdict-csv legacy\|six` 仅 CSV 可用，GUI 导出对话框默认「旧版兼容（旧列＋旧行集合）」 |
| HTML 报告汇总 / 行样式 / 证据卡 | `core/html_report.py` | **v3.3.0 BL-008（M-7）**：旧 6 卡 DOM / 文案 / 计数、行 class `fake-row` / `err-row`、证据卡标题「假无损 / 真无损」（疑似升频只在 `why` 里 `⚠ upscale_hint`）**保持不变**；新增 `<section id="verdict-six-summary" data-section="verdict-six">` 六态汇总区（6 个 `li[data-verdict][data-count]` 固定序 + 六态合计不含过渡态 / unknown + 过渡态计数），明细每行加 `data-verdict="<verdict_key>"` |
| AI 灰区裁决指标行 / 重复组保留建议 | `core/ai_advisor.py::metric_line` 等 | 文本里用二态「本地判定=假无损/真无损」，附 `upscale_hint` / 原因；AI 只建议，不改 `is_fake` |
| 待处理队列标记生成 | `core/marks.py::build_marks` | 二态 + 提示：`is_fake` → `KIND_FAKE`（高，`continue`）；否则 `upscale_hint` → `KIND_UPSCALE`（中，`continue`）；否则 `score < 阈值` 且非 `insufficient` → `KIND_LOW_SCORE` |
| 跨库查重 / 跨库只读查询 | `core/cross_dupes.py`（`CrossDupMember.is_fake`）、`core/query_filters.py` | 布尔 `is_fake`（不使用六态、不使用 `verdict_for`） |
| AI CLI 六态字段（v3.2.0 Phase 1 + v3.3.0 BL-008） | `core/verdicts.py::verdict_key / verdict_counts / verdict_group_of / verdict_group_counts / verdict_sort_rank / verdict_matches_filter` | **六态机器键**（见 §6 / §7）；CLI 不得 import `widgets.*`；`query` / `plan rename\|organize\|dedupe` 支持 `--verdict-group true_side\|fake_side`（与 `--verdict` 互斥），`report` 文档新增 `verdict_group_counts` |
| CLI CSV / HTML 导出（v3.3.0 BL-008 Step 3） | `cli/commands/export.py`；`core/csv_exporter.py::build_csv_rows`；`core/html_report.py::export_html_report` | CSV 默认 `legacy`，显式 `--verdict-csv six` 追加六态 3 列；HTML 旧卡 / 证据卡保留 + 六态区 + `data-verdict`；口径见 §7 |

### 5. 标记（marks）不是判定

`core/marks.py` 的 `KIND_*` 是**问题标记**，与六态是两套数据：

| kind | `KIND_LABELS` | 触发（`build_marks`） |
|---|---|---|
| `fake_lossless` | 假无损 | `item.is_fake`（高优先级） |
| `upscale` | 疑似升频 | `not is_fake` 且 `detail["upscale_hint"]` 非空 |
| `low_score` | 评分偏低 | 非假无损、无升频提示、非 `insufficient`、`score < low_score_threshold` |
| `duplicate` | 重复 | 重复组非保留项（另一条路径） |
| `new_song` | 新歌 | 新歌哨兵（v2.2.0 B） |
| `drm_protected` | DRM 保护 | 受 DRM 保护文件 |

- 标记存于曲库状态库（`SCHEMA_VERSION=6`），不改 `is_fake` / `score`，也不改六态。
- 三个「文件级」问题标记（fake / upscale / low_score）互斥：`is_fake` 命中后 `continue`，不再叠低分或升频标记。
- 结果表第 5 列「标记」的显示由 `mark_summary(rows)` / `ResultTableModel` 独立处理（`MARK_ROLE`），与 `verdict_for` 无关；`只看待处理` 筛选也是按标记的 `status == "pending"`，不是按六态。

### 6. 机器可读键（v3.2.0 新增，CLI 用）

`core/verdicts.py` 在不改 GUI 文案与二态契约的前提下，给 CLI / AI 一层稳定键：

| 展示标签 | 机器键 | 归属 |
|---|---|---|
| 真无损 | `true_lossless` | `VERDICT_KEYS`（六态） |
| 疑似升频 | `suspected_upscale` | 同上 |
| 假无损 | `fake_lossless` | 同上 |
| 有损转码 | `lossy_transcode` | 同上 |
| 失败 | `error` | 同上 |
| DRM 保护 | `drm` | 同上 |
| 分析中 / 等待 / 已取消 | `analyzing` / `pending` / `cancelled` | `TRANSITIONAL_KEYS`（过渡态） |
| 未知 | `unknown` | 兜底，`verdict_for` 正常到不了 |

- `verdict_key(item) -> str`：按 `verdict_for(item)[0]` 查 `VERDICT_KEY_BY_LABEL`，查不到返回 `"unknown"`；`VERDICT_LABEL_BY_KEY` 是逆映射。
- `verdict_counts(items, *, include_transitional=False) -> dict`：键顺序固定为 `VERDICT_KEYS`（`include_transitional=True` 时再接 `TRANSITIONAL_KEYS`），未出现的键也保留 0；默认**不**统计过渡态行（它们不计入任何键），需要完整覆盖时传 `include_transitional=True`；只有真出现「未知」标签才追加 `unknown`。
- **v3.3.0 BL-008 追加（旧 `verdict_counts` 未改）**：
  - `VERDICT_GROUPS = ("true_side", "fake_side")`、`VERDICT_GROUP_KEYS`：`true_side = true_lossless + suspected_upscale`，`fake_side = fake_lossless + lossy_transcode`；**两侧聚合仅对 `STATUS_DONE` 行成立**；`error` / `drm` / `unknown` / 过渡态不进两组。
  - `verdict_group_of(key) -> str`：仅上述 4 个 done 键返回组名，其余返回 `""`；`verdict_group_counts(items) -> {"true_side": int, "fake_side": int}`（固定两键、缺失按 0；与 `verdict_counts` 同一行集派生）。
  - `VERDICT_SORT_KEYS` / `VERDICT_SORT_RANK` / `verdict_sort_rank(key)`：共享稳定排序位次（第 4 列排序与筛选 / 导出共用）。
  - `verdict_matches_filter(item, key)`：严格六态谓词（done 四键）；`VERDICT_GROUP_LABELS` / `VERDICT_KEY_FILTER_LABELS`：GUI 筛选文案常量。
- 计划书 `docs/tasks/TASK_AI_CLI接口.md` §6.1 的 `verdict_counts` 示例与 `--verdict fake_lossless`（PRD AC-P1-3）都用这组键，**不要**在 CLI 侧另造一套映射。v3.3.0 BL-008 后：单值 `--verdict fake_lossless` 仍是精确语义，聚合改走 `--verdict-group true_side|fake_side`（二者互斥，同给 `E_BAD_ARGS`，details 固定 `param="--verdict-group"` / `conflict_with="--verdict"`）。
- 改键名属于协议变更：同步 `cli/`、`capabilities`、计划书 §6.1 与本节。

## 数据流

```
core/analyzer.analyze()
  ├─ meta / cutoffs / cliff / cliff_freq / dr / correlation / peak / spectrum
  ├─ fake_lossless + fake_reasons        → ResultItem.is_fake / fake_reasons（status=done）
  ├─ upscale_hint（展示提示，不入判定）
  └─ insufficient（展示提示，不入判定）
        │
        ▼  ResultItem（models/result_item.py）
core/verdicts.kind_of(item) → StatusKind（7 值，Qt-free 单一实现）
        ├─ widgets/result_model 再导出 → data(DisplayRole/ForegroundRole)「状态」列文本/颜色（二态）
        ├─ sort_by_column 第 4 列 → v3.3.0 BL-008 共享 verdict_sort_rank；ResultProxyModel.set_verdict_filter（聚合两侧 + 4 精确项）
        └─ core/verdicts.verdict_for(item) → (标签, tone)（六态；widgets/result_style 再导出）
              ├─ result_delegate._paint_verdict → 结果表徽章（视觉）
              ├─ inspector_panel.set_item → 徽章 / 评分环 / 摘要 / 详情「判定」
              ├─ inspector_panel 对比表 & compare_dialog 判定行
              ├─ app_controllers.on_file_done / on_scan_finished → 日志
              ├─ app_controllers 自然语言查询明细行
              └─ main_window._refresh_summary → 「严格真无损」卡严格计数
v3.3.0 BL-008 双轨：
  ├─ core/verdicts.verdict_key / verdict_counts → 旧六态机器键（不变）
  ├─ core/verdicts.verdict_group_of / verdict_group_counts → CLI query/plan --verdict-group、report.verdict_group_counts
  ├─ core/csv_exporter.build_csv_rows（legacy 旧 17 列 / six 追加 verdict_key·verdict_label·verdict_group）→ CLI export csv / GUI CSV 导出
  ├─ core/html_report.export_html_report → 旧 6 卡 / fake-row / 证据卡标题保留 + 六态区 #verdict-six-summary + 行 data-verdict
  └─ app_controllers._pick_scope / query_filters（verdict_key / verdict_keys）→ 导出范围严格谓词 / NL 过滤；旧 is_fake 兼容面保留
```

## 关键决策与约束

- **引擎口径冻结（DEC-001）**：`is_fake` 与 `score` 只由 `core/analyzer.py` 产出；`upscale_hint`、`insufficient`、`spectrum` 是纯展示字段，**永远不要**把它们写回判定或评分。改三规则或评分公式必须递增 `ENGINE_VERSION` 并跑 `dev/compare_new_vs_legacy.py` 全字段比对（当前 `ENGINE_VERSION=1`）。
- **v3.1.0 的取舍（历史）**：只统一「绘制 + Inspector + 汇总卡 + 日志 + 查询明细」为六态 `verdict_for`；**故意不动**结果模型 `DisplayRole` / 排序筛选 / 旧控制器筛选 / 导出范围的二态 `is_fake` 契约（发布说明「已知问题与边界」明示，模型字段迁移留待后续版本评估）。所以现在同一首歌在结果表视觉上是「疑似升频」，在「只看真无损」筛选与「仅真无损」导出范围里仍算真无损侧——这是已知且被接受的不一致，不是 bug。
- **v3.3.0 BL-008 的取舍（2027-01-01，Step 1–3 本地总验收）**：**双轨并存**——保留旧聚合 / 旧 CSV 默认 / 旧 HTML 6 卡 / 旧 `is_fake` 与 `verdict_counts` 兼容面，同时新增六态精确口径：表格筛选「真无损侧 / 假无损侧 + 4 精确项」、导出范围严格 `verdict_matches_filter`、NL `verdict_keys`、CSV `legacy|six`、HTML 旧卡保留 + 独立六态区 + `data-verdict`。两侧聚合**仅对 `STATUS_DONE` 行成立**；`error` / `drm` / `unknown` / 过渡态不进两组；原因优先级 `24bit` / `DR仅` 优先于 `截止` / `截断`。M-1：旧 `not is_fake` 的「仅真无损」会混入 DRM / error / 未完成行，现严格真无损有意排除，登记为 GUI 行为修正，不得声称旧选择集合完全不变。详见 §7。
- **`verdict_for` 靠 `fake_reasons` 文本关键词分类**：`"24bit"` / `"DR仅"` → 假无损；`"截止"` / `"截断"` → 有损转码；同一条目两类原因并存时「假无损」优先；都不命中兜底假无损。**改 `core/analyzer.py` 里 `fake_reasons` 的文案会静默改变六态分类**，必须同步改 `verdict_for` 与相关测试。
- **标签字符串也是隐式契约**：`main_window._refresh_summary` 用 `verdict_for(i)[0] == "真无损"` 严格计数；测试（`tests/test_theme_p1.py`、`test_theme_review_fixes.py` 等）直接断言「真无损 / 疑似升频 / 假无损 / 有损转码 / 失败 / DRM 保护」文案。改标签要全局搜。
- **「疑似升频」是展示态不是枚举态**：`StatusKind` 里没有 UPSCALE；它只由 `kind_of == TRUE` + `detail["upscale_hint"]` 派生。给 `StatusKind` 加枚举会牵连排序、筛选与二态契约，不要顺手改。
- **`insufficient` 不改变判定标签**：静音/过短行 `is_fake=False`，`verdict_for` 仍返回「真无损」，`_refresh_summary` 仍计入「真无损」卡；只是 `verdict_summary` 优先显示「数据不足…」、`score_value` 返回 `None`、`build_marks` 不标低分。不要把 `insufficient` 当成第七种状态。
- **汇总只统计 done 行**：底部四张卡与结束汇总日志的「共 N 首」只算 `status == done`；DRM / 失败 / 已取消不进入卡片总数（日志里单独计数）。
- **单一实现在 `core/verdicts.py`（BL-001 / DEP-01，2026-12-27 落地；v3.3.0 BL-008 扩展）**：`StatusKind` / `kind_of` / `verdict_for` / `verdict_summary` / `verdict_note` / `tone_for_item` / `score_value` 已抽到 Qt-free 模块；`widgets/result_model.py` 与 `widgets/result_style.py` 改为再导出同名符号（`tests/test_verdicts_core.py` 断言 `is` 同一对象、导入 `core.verdicts` 后无 `PyQt6` / `widgets`）。**v3.3.0 BL-008 追加**：`verdict_group_of / verdict_group_counts / VERDICT_GROUPS / VERDICT_GROUP_KEYS`、`verdict_sort_rank / VERDICT_SORT_KEYS / VERDICT_SORT_RANK`、`verdict_matches_filter`、`VERDICT_GROUP_LABELS / VERDICT_KEY_FILTER_LABELS`；旧 `is_fake` / `kind_of` / `verdict_for` 与 `verdict_counts` 语义未改。CLI 侧六态请用 `verdict_key` / `verdict_counts`（§6），聚合请用 `verdict_group_of` / `verdict_group_counts`，不要自己重写映射。

## 边界与失败模式

- **二态 / 六态不一致的具体表现**（排查时照着对；带 ★ 的为 v3.1.0–v3.2.x 历史表现，v3.3.0 BL-008 已按 §7 迁移）：

  | 现象 | 原因 |
  |---|---|
  | ★ 结果表徽章写「疑似升频」，勾「只看真无损」还在，导出「仅真无损」也包含它 | v3.1.0 筛选 / 导出范围用 `is_fake=False` / `StatusKind.TRUE`；v3.3.0 起改名为「真无损侧（含疑似升频）」聚合项；旧「仅真无损」导出范围废弃，改「严格真无损」= `true_lossless`（排除疑似升频 / DRM / error / 未完成行） |
  | ★ 勾「只看假无损」同时出现「假无损」和「有损转码」两行 | v3.1.0 `FILTER_FAKE → StatusKind.FAKE`；v3.3.0 起该聚合项文案为「假无损侧（含有损转码）」，另有精确项「假无损（狭义）」「有损转码」 |
  | HTML 报告里疑似升频行的证据卡标题写「真无损」 | 旧证据卡按 `is_fake` 二分标题；`upscale_hint` 只在 `why` 里追加 `⚠ …`；v3.3.0 M-7 保留证据卡标题不变，新增六态区与 `data-verdict` 提供精确口径 |
  | CSV 的「假无损」列对疑似升频是 False | 旧 17 列二态列；「疑似升频」是单独一列；v3.3.0 `legacy` 默认不变，`six` 追加 `verdict_key` / `verdict_label` / `verdict_group` |
  | 静音/过短文件显示「真无损」但摘要写「数据不足」 | `insufficient` 是独立展示标记，不改 `verdict_for` |
  | 假无损 + 升频提示同时存在的行显示「假无损」而非「疑似升频」 | 24bit & DR<4 同时触发三规则第 3 条与 upscale_hint；`kind_of` 先判 FAKE |
  | 某首假无损行显示「有损转码」而不是「假无损」 | `fake_reasons` 含「截止 / 截断」且不含「24bit / DR仅」；带「24bit…DR仅」字样的始终归「假无损」（`24bit` / `DR仅` 优先于 `截止` / `截断`） |

- **新增/修改原因文案的静默破坏**：例如把 `"频谱在 …Hz 处断崖式截断"` 改成 `"频谱断崖"`，`verdict_for` 的第 9 条不再命中，该行会被归到第 10 条兜底「假无损」而不是「有损转码」；测试会红，但也可能漏（测试只覆盖已知文案）。改文案前 grep `"24bit"` / `"DR仅"` / `"截止"` / `"截断"` 与 `fake_reasons`。
- **无 Qt 环境**：`from core.verdicts import verdict_for` 干净可用（CLI / `core/` 首选）；`from widgets.result_style import verdict_for` 仍会连带加载 `PyQt6` 与 `widgets.theme`（`widgets/theme/palette.py` 顶层 import PyQt6），在纯 CLI / 打包脚本 / 测试中调用需先有可导入的 PyQt6（离屏平台）。
- **未知状态**：`models/result_item.py` 的 `status` 是普通字符串，没有枚举校验。若外部写入未知状态值，`kind_of` 落入 `PENDING` → 显示「等待」；`verdict_summary` 对非 done/非 error/drm/analyzing/cancelled 一律「等待分析。」。
- **`verdict_note` 仍是死代码**：现定义在 `core/verdicts.py`（`widgets/result_style.py` 再导出），全仓无调用；`tests/test_verdicts_core.py` 只断言它与 core 同源。改它不影响运行结果，别误以为是 Inspector 的提示来源（Inspector 用的是 `verdict_summary`）。BL-017 仍候选。
- **缓存/增量路径**：`core/incremental.py` 从库里读回 `is_fake`、`fake_reasons` 与 `detail`（JSON），`upscale_hint` / `insufficient` 也在 `detail` 里往返；旧库行若缺 `upscale_hint`，`verdict_for` 退回真无损（不报错）。
- **`_refresh_summary` 的「假无损侧」卡用的是 `fake` 计数（`is_fake`）**：对 done 行等价于 `fake_lossless + lossy_transcode`；「严格真无损」是 `verdict_for(i)[0] == "真无损"`（仅 `true_lossless`）；加上「疑似升频」（`suspected_upscale`）后三分区之和 = `done` 总曲目（v3.3.0 双卡已改名并在界面上给出可见口径 label：`总曲目 = 严格真无损 + 疑似升频 + 假无损侧`，旧「疑似假无损 / 真无损」文案不再作为现行标题）。
- **跨库/只读查询**：`core/cross_dupes.py` 仍用 `is_fake` 布尔（不使用六态）；单库 NL 查询 `core/query_filters.py` 自 v3.3.0 起支持 `verdict_keys` 白名单交集（`normalize_item` 带 `verdict_key`），旧 `is_fake` / `upscale_only` 兼容保留；跨库查询未迁移六态。
- **`verdict_counts` 默认丢过渡态**：`include_transitional=False` 时分析中 / 等待 / 已取消的行不计入任何键；CLI 做「中断 / 部分完成」统计时要显式传 `include_transitional=True`，否则计数与行数对不上。v3.3.0 `verdict_group_counts` 只统计 done 四键，`error` / `drm` / `unknown` / 过渡态不进两组。

## 改动指引

| 要改的东西 | 文件 / 动作 |
|---|---|
| 改假无损三规则、评分公式、`upscale_hint` 条件 | `core/analyzer.py`（先确认 DEC-001；递增 `ENGINE_VERSION`；跑 `python dev/compare_new_vs_legacy.py` 与 `python tests/run_all.py`；同步 `docs/design/ARCHITECTURE.md` 与本文件） |
| 改六态标签 / tone / 顺序 | `core/verdicts.py::verdict_for`（`widgets/result_style.py` 只是再导出，别改那里）；同步 `verdict_summary` / `VERDICT_KEY_BY_LABEL`、`tests/test_verdicts_core.py`、`tests/test_theme_p1.py`、`tests/test_theme_review_fixes.py`，并 grep 标签字符串（`"真无损"` 等在 `main_window.py::_refresh_summary`、`app_controllers.py::on_scan_finished`） |
| 加一个新展示状态 | 先想清楚是否属于 `StatusKind`：若只是展示细分 → 在 `verdict_for` 派生 + 更新 `docs/design/UI_SHELL.md` 与测试；若改 `StatusKind` → 同时检查 `_STATUS_TEXT/_STATUS_COLOR`、`sort_by_column`、`_KIND_BY_FILTER`、`result_delegate._paint_*`、`compare_dialog.METRIC_ROWS`、全部测试 |
| 改筛选 / 排序口径 | `widgets/result_table.py` 的筛选文案 / 项（`VERDICT_KEY_FILTER_LABELS` / `VERDICT_GROUP_LABELS`）、`widgets/result_model.py::ResultProxyModel.set_verdict_filter`、`sort_by_column`（`verdict_sort_rank`）；`core/verdicts.py::verdict_matches_filter`；`tests/test_theme_p1.py`、`tests/test_theme_p3.py`、`tests/test_theme_review_fixes.py`、`tests/test_cockpit_ui.py`、`tests/test_bl008_step2.py` |
| 改导出范围 / CSV / 报告口径 | `app_controllers.py::_pick_scope`（`verdict_matches_filter`）、`core/csv_exporter.py`（`CSV_COLUMNS` / `CSV_SIX_COLUMNS` / `build_csv_rows`）、`core/html_report.py`（旧 `fake` 过滤 / `_row_class` / 证据卡 + `_six_summary_section` / `data-verdict`）；保持旧 `legacy` 逐字节、旧 6 卡 DOM 与 `fake-row` 不变（见 §7） |
| 改自然语言查询 | 过滤：`core/query_filters.py::normalize_item/matches`（`verdict_key` + `verdict_keys` 白名单交集，旧 `is_fake` / `upscale_only` 兼容）；AI 回复清洗：`core/ai_advisor.py::_QUERY_SYSTEM` / `parse_query_reply`；展示行：`app_controllers.py` 的 `verdict_for(item)[0]` |
| 改标记 | `core/marks.py`（kind 常量、`KIND_LABELS`、`build_marks` 顺序）；`docs/design/MARKS.md`；`tests/test_marks.py` |
| 给 CLI 用六态 | 已完成（BL-001 / DEP-01）：CLI / `core/` 直接 `from core.verdicts import verdict_key, verdict_counts`，不要 import `widgets.*`；改机器键只改 `core/verdicts.py`（§6） |
| 改 UI 显示位置 | 结果表：`widgets/result_delegate.py::_paint_verdict`；Inspector：`widgets/inspector_panel.py::set_item`；对比表：`widgets/inspector_panel.py::_show_compare_group`；见 `docs/design/UI_SHELL.md` |

## 验证方式

- 全量：`python tests/run_all.py`（2027-01-01 BL-008 Step 3 总验收实测 **64 个套件全绿**、退出码 0；历史 v3.2.0 为 52 套件）。
- 六态口径单测（Qt-free 单一实现、再导出同源、11 分支矩阵、机器键与计数）：`tests/test_verdicts_core.py`（63 项）；六态相关单测（直接断言 `verdict_for` / 徽章 / 汇总 / 日志）：`tests/test_theme_p1.py`、`tests/test_theme_review_fixes.py`、`tests/test_theme_p2c.py`；判定边界（`insufficient` 不误判假无损）：`tests/test_verdict_edges.py`；标记：`tests/test_marks.py`；AI / 查询：`tests/test_ai_core.py`、`tests/test_ai_extra.py`、`tests/test_cross_query.py`。
- **v3.3.0 BL-008 专项**：`tests/test_bl008_step1.py`（61 项：core 聚合 / CLI `--verdict-group` / `report.verdict_group_counts` / 旧输出白名单快照）、`tests/test_bl008_step2.py`（55 项：共享排序 / 谓词 / 文案、表格筛选、双卡消歧、NL `verdict_keys`、M-1 CSV / HTML 导出回归）、`tests/test_bl008_step3.py`（35 项：CSV legacy / six schema 与负例、GUI 导出对话框、HTML 旧卡保留 / 六态区 / `data-verdict`）；共享 golden fixture：`tests/golden_verdict_fixture.py`（六态 + 过渡态三键 + unknown + DRM + `24bit+截断` 优先级）。
- 改动 `core/analyzer.py` 时：`python dev/compare_new_vs_legacy.py`（全字段 diff=0，`spectrum` / `insufficient` / `upscale_hint` 按脚本约定排除）。
- 手工核对最小集：用合成/样本库跑一次扫描，确认
  1. 假无损行徽章 =「假无损」或「有损转码」，Inspector 详情「判定」与徽章一致，对比表与旧 `CompareDialog` 一致；
  2. 高采样率但截止 <20kHz 的 `is_fake=False` 行显示「疑似升频」，顶栏「严格真无损」卡不把它算进去，「假无损侧」卡也不含它；可见口径 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`；
  3. 扫描过程日志逐行写六态标签、结束日志给出六态计数 + DRM + 失败；
  4. 「真无损侧（含疑似升频）」聚合筛选 / 导出范围仍包含疑似升频（双轨兼容）；「严格真无损」筛选 / 导出只含 `true_lossless`（排除疑似升频、DRM、error、未完成行）；
  5. CSV 默认（旧版兼容）= 旧 17 列 / 旧行集合；显式 `six` / GUI 选「六态完整」追加 `verdict_key` / `verdict_label` / `verdict_group`；HTML 旧 6 卡 / 证据卡标题不变，另有 `#verdict-six-summary` 六态区与明细行 `data-verdict`。
- 改 GUI 展示 / 封装时补跑：`python dev/audit_slots_dynamic.py`（2027-01-01 BL-008 Step 3 实测 60 个入口无异常）。

## 7. v3.3.0 BL-008 六态契约迁移 as-built（2027-01-01，Step 1–3 本地总验收，待发版）

> 状态：Step 1（core + CLI）提交并推送 `10cc222`；Step 2（GUI）提交并推送 `371fe16` + `265d8f4`（origin / GitHub；GitHub CI run `53122066511` success；AtomGit 被限流仍停 `10cc222`）；Step 3（CSV / HTML 总验收）本地完成，**未提交、未推送、未发版**；`APP_VERSION` 仍 `3.2.2`。契约原文见 `docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md` v2，CLI as-built 见 `docs/design/AI_CLI.md`。

### 7.1 双轨契约（定义与分母）

- **六态键**（`core/verdicts.py`，单一定义源）：`true_lossless` / `suspected_upscale` / `fake_lossless` / `lossy_transcode` / `error` / `drm`；过渡态 `analyzing` / `pending` / `cancelled`；兜底 `unknown`。判定原因优先级：`24bit` / `DR仅` 优先于 `截止` / `截断`（`verdict_for` 原文未改）。
- **两侧聚合（仅 `STATUS_DONE` 行成立）**：`true_side = true_lossless + suspected_upscale`；`fake_side = fake_lossless + lossy_transcode`；`error` / `drm` / `unknown` / 过渡态**不进两组**；旧 `verdict_counts` 键形与 extra / unknown 行为保留；`verdict_group_counts` 另定义为固定两键。
- **保留的旧口径（禁止暗改）**：`--verdict` 六态精确；旧 CSV 默认 17 列逐字节 / 行集合（done + DRM）；旧 HTML 6 卡 DOM / `fake-row` / `err-row` / 证据卡标题；旧 `is_fake` / `upscale_only` 兼容；`verdict_counts`；`render_markdown` / `render_html`（除协议版本行）；`core/analyzer.py`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`。

### 7.2 M-1 ~ M-7 落地对照

| 意见 | 落地（as-built） |
|---|---|
| M-1 GUI 导出范围行为修正 | `app_controllers.py::_pick_scope` 统一走 `verdict_matches_filter`；旧「仅真无损」`not is_fake` 废弃（旧谓词会混入 DRM / error / 未完成行）；严格 `true_lossless` 有意排除这些行；登记为 GUI 行为修正，`tests/test_bl008_step2.py` 含 CSV / HTML 两类回归；发布说明登记 |
| M-2 六态定义与分母 | 聚合仅 done；`verdict_group_of` 对非 done 四键返回 `""`；`verdict_counts` 未改；新 `verdict_group_counts` 独立定义；`24bit` / `DR仅` 优先于 `截止` / `截断` |
| M-3 CLI 适用面 | `--verdict` 仅 query / plan（report 无该参数）；`build_report_doc()` 同时被 `export --format json/md` 复用；`verdict_group_counts` 出现在 `report` 任意格式 `envelope.data`、`report --out` JSON、`export --format json --out` 文件；md / html 正文与 export stdout / csv / html 不含 |
| M-4 Step 1 快照白名单 | 允许差异仅：协议版本 1.1、`verdict_group` 能力与 filters 回显、`verdict_group_counts`、`--verdict-group` 参数声明；`test_ai_cli_phase2.py` / `test_ai_cli_phase2b.py` 纳入 Step 1 回归面（`test_bl008_step1.py` 61/61） |
| M-5 双卡可见消歧 | `widgets/summary_bar.py` 标题「严格真无损」/「假无损侧」+ 可见口径 label `口径：总曲目 = 严格真无损 + 疑似升频 + 假无损侧` + 可访问说明 / tooltip（不把另一张卡解释只藏 tooltip） |
| M-6 新 CSV schema | `CSV_SIX_COLUMNS` = 旧 17 列 + `verdict_key` / `verdict_label` / `verdict_group`（20 列；key 未知 → `unknown`，label 未知 →「未知」，group 仅 done 非空）；CLI six 行集 = done + DRM，GUI six = done + DRM + 当前内存 error（`STATUS_ERROR` 空白模板行：仅文件名 / 完整路径非空）；GUI 默认项「旧版兼容（旧列＋旧行集合）」；非 CSV 显式传 `legacy` 或 `six` 一律 `E_BAD_ARGS`（`param="--verdict-csv"`） |
| M-7 HTML 旧汇总卡 | 旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row`、证据卡标题、`_CSS` 不变；新增 `<section id="verdict-six-summary" data-section="verdict-six">`（6 个 `li[data-verdict][data-count]` 固定序 + `六态合计 N（不含过渡态与 unknown）` + 过渡态 `data-transitional` / other 计数），明细每行 `data-verdict`；`tests/test_bl008_step3.py` 断言旧 6 卡整块字符串不变及新属性 / 计数正确 |

### 7.3 验证记录

- 专项：`test_bl008_step1.py` 61/61、`test_bl008_step2.py` 55/55、`test_bl008_step3.py` 35/35。
- AI CLI：`test_ai_cli_protocol.py` 157/157、`test_ai_cli_phase1.py` 174/174、`test_ai_cli_phase2.py` 87/87、`test_ai_cli_phase2b.py` 86/86、`test_ai_cli_phase3.py` 374/374、`test_ai_cli_frozen.py` 51/51（冻结包 113 文件 / 51.3 MB，不带 ffmpeg / ffprobe，`version` 报 `app_version 3.2.2` / `cli_schema_version 1.1`）。
- 全量：`tests/run_all.py` **64 套件全绿**；`dev/audit_slots_dynamic.py` **60 入口无异常**。
- 未决：Step 3 提交 / 推送与 v3.3.0 发版（`APP_VERSION` / `_FALLBACK_APP_VERSION` 升版、README / 使用说明、tag / Release / AtomGit 同步）待所有者另行批准；当前 README 仍锁正式版 v3.2.2；非套件 `dev/m46_gui_test.py` 仍为旧筛选文案 / 索引（未纳入门禁）。
