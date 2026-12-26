# 判定状态口径设计（六态 / 二态，v3.1.0 口径 + BL-001 as-built）

> 一句话：SonicCheck 里「判定」有三层口径——引擎的 `is_fake` 二态、模型的 `StatusKind` 七值、展示的 `verdict_for` 六态（外加过渡态）。这篇文章讲清每层是什么、谁在用、哪里还是二态，改动前先看这里。
>
> 来源基线：`core/verdicts.py`（v3.2.0 BL-001 / DEP-01 落地的 Qt-free 单一实现）、`core/analyzer.py`、`models/result_item.py`、`widgets/result_model.py`、`widgets/result_style.py`、`app_controllers.py`、`main_window.py`、`core/csv_exporter.py`、`core/html_report.py`、`core/query_filters.py`、`core/marks.py`（判定口径 v3.1.0，`ENGINE_VERSION=1`）。判定算法本身（三规则、六维评分）见 `core/analyzer.py` 与 `docs/design/ARCHITECTURE.md`，本文不重复推导。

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
  **这层仍是二态**：done 行只有「真无损 / 假无损」，不知道「疑似升频 / 有损转码」。`ResultItemDelegate` 自己调 `verdict_for` 画徽章，绕开了这段文字（见 §使用方对照表）。
- `sort_by_column` 第 4 列排序键 = `kind_of(r).value`。
- `ResultProxyModel` 筛选：`_KIND_BY_FILTER = {FILTER_TRUE: StatusKind.TRUE, FILTER_FAKE: StatusKind.FAKE}`（`FILTER_ALL="全部"`、`FILTER_TRUE="只看真无损"`、`FILTER_FAKE="只看假无损"`、`FILTER_PENDING="只看待处理"`）；「只看待处理」按 `MARK_ROLE` 的 pending 标记过滤，与判定无关。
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
| 结果表排序 / 筛选 | `sort_by_column` 第 4 列 `kind_of().value`；`ResultProxyModel.set_kind_filter` | **二态**：`只看真无损` = `StatusKind.TRUE`（**包含疑似升频**）；`只看假无损` = `StatusKind.FAKE`（**包含假无损 + 有损转码**） |
| 底部汇总卡 | `main_window.py::_refresh_summary` → `SummaryBar.update_stats` | 总曲目 = `status==done` 行数；「疑似假无损」= `is_fake` 计数；「真无损」= `verdict_for(i)[0] == "真无损"` 计数（**严格**，不含疑似升频）；平均分 = done 行平均 |
| 扫描过程日志 | `app_controllers.py::on_file_done` | **六态**（`verdict_for(item)[0]`） |
| 扫描结束汇总日志 | `app_controllers.py::on_scan_finished` | **六态**计数（真无损 / 疑似升频 / 假无损 / 有损转码）+ DRM 保护 + 失败（+ 已取消） |
| Inspector 详情（徽章、评分环 tone、摘要、详情「判定」字段） | `widgets/inspector_panel.py::set_item / show_detail` | **六态**（`verdict_for` + `verdict_summary`） |
| Inspector 对比表判定行 | `widgets/inspector_panel.py::_show_compare_group`（`METRIC_ROWS` 来自 `compare_dialog`） | **六态**（`verdict_for(i)[0]`） |
| 旧 `CompareDialog` 判定行 | `widgets/compare_dialog.py::METRIC_ROWS` | **六态**（`verdict_for`） |
| 自然语言查询结果明细（展示行） | `app_controllers.py`（`_show_readonly_result` 前构造） | **六态**（`verdict_for(item)[0]`） |
| 自然语言查询的过滤条件 | `core/query_filters.py::normalize_item` / `matches` | **二态**（`is_fake` 布尔）+ `upscale_hint` 布尔 |
| 导出范围选择「仅真无损 / 仅假无损」 | `app_controllers.py::_pick_scope` | **二态**：`is_fake == True` / `not is_fake`（疑似升频归入「仅真无损」） |
| CSV 导出列 | `core/csv_exporter.py`（`CSV_COLUMNS`） | 二态列 `假无损` + `假无损原因` + 独立 `疑似升频` 列 + `DRM/建议获取渠道` |
| HTML 报告汇总 / 行样式 / 证据卡 | `core/html_report.py` | **二态**：`fake = [i for i in done if i.is_fake]`、行 class `fake-row`、证据卡标题「假无损 / 真无损」（疑似升频只能在证据卡 `why` 里以 `⚠ upscale_hint` 追加出现）；默认只给假无损出证据卡 |
| AI 灰区裁决指标行 / 重复组保留建议 | `core/ai_advisor.py::metric_line` 等 | 文本里用二态「本地判定=假无损/真无损」，附 `upscale_hint` / 原因；AI 只建议，不改 `is_fake` |
| 待处理队列标记生成 | `core/marks.py::build_marks` | 二态 + 提示：`is_fake` → `KIND_FAKE`（高，`continue`）；否则 `upscale_hint` → `KIND_UPSCALE`（中，`continue`）；否则 `score < 阈值` 且非 `insufficient` → `KIND_LOW_SCORE` |
| 跨库查重 / 跨库只读查询 | `core/cross_dupes.py`（`CrossDupMember.is_fake`）、`core/query_filters.py` | 布尔 `is_fake`（不使用六态、不使用 `verdict_for`） |
| AI CLI 六态字段（v3.2.0 Phase 1） | `core/verdicts.py::verdict_key / verdict_counts` | **六态机器键**（见 §6）；CLI 不得 import `widgets.*` |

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
- 计划书 `docs/tasks/TASK_AI_CLI接口.md` §6.1 的 `verdict_counts` 示例与 `--verdict fake_lossless`（PRD AC-P1-3）都用这组键，**不要**在 CLI 侧另造一套映射。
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
        ├─ sort_by_column 第 4 列；ResultProxyModel 只看真/假无损筛选（二态）
        └─ core/verdicts.verdict_for(item) → (标签, tone)（六态；widgets/result_style 再导出）
              ├─ result_delegate._paint_verdict → 结果表徽章（视觉）
              ├─ inspector_panel.set_item → 徽章 / 评分环 / 摘要 / 详情「判定」
              ├─ inspector_panel 对比表 & compare_dialog 判定行
              ├─ app_controllers.on_file_done / on_scan_finished → 日志
              ├─ app_controllers 自然语言查询明细行
              └─ main_window._refresh_summary → 「真无损」卡严格计数
另：is_fake → 导出范围（_pick_scope）/ CSV / HTML 报告 / AI 指标行 / marks 生成 / query_filters
另：core/verdicts.verdict_key / verdict_counts → v3.2.0 AI CLI 的六态字段（§6）
```

## 关键决策与约束

- **引擎口径冻结（DEC-001）**：`is_fake` 与 `score` 只由 `core/analyzer.py` 产出；`upscale_hint`、`insufficient`、`spectrum` 是纯展示字段，**永远不要**把它们写回判定或评分。改三规则或评分公式必须递增 `ENGINE_VERSION` 并跑 `dev/compare_new_vs_legacy.py` 全字段比对（当前 `ENGINE_VERSION=1`）。
- **v3.1.0 的取舍**：只统一「绘制 + Inspector + 汇总卡 + 日志 + 查询明细」为六态 `verdict_for`；**故意不动**结果模型 `DisplayRole` / 排序筛选 / 旧控制器筛选 / 导出范围的二态 `is_fake` 契约（发布说明「已知问题与边界」明示，模型字段迁移留待后续版本评估）。所以现在同一首歌在结果表视觉上是「疑似升频」，在「只看真无损」筛选与「仅真无损」导出范围里仍算真无损侧——这是已知且被接受的不一致，不是 bug。
- **`verdict_for` 靠 `fake_reasons` 文本关键词分类**：`"24bit"` / `"DR仅"` → 假无损；`"截止"` / `"截断"` → 有损转码；同一条目两类原因并存时「假无损」优先；都不命中兜底假无损。**改 `core/analyzer.py` 里 `fake_reasons` 的文案会静默改变六态分类**，必须同步改 `verdict_for` 与相关测试。
- **标签字符串也是隐式契约**：`main_window._refresh_summary` 用 `verdict_for(i)[0] == "真无损"` 严格计数；测试（`tests/test_theme_p1.py`、`test_theme_review_fixes.py` 等）直接断言「真无损 / 疑似升频 / 假无损 / 有损转码 / 失败 / DRM 保护」文案。改标签要全局搜。
- **「疑似升频」是展示态不是枚举态**：`StatusKind` 里没有 UPSCALE；它只由 `kind_of == TRUE` + `detail["upscale_hint"]` 派生。给 `StatusKind` 加枚举会牵连排序、筛选与二态契约，不要顺手改。
- **`insufficient` 不改变判定标签**：静音/过短行 `is_fake=False`，`verdict_for` 仍返回「真无损」，`_refresh_summary` 仍计入「真无损」卡；只是 `verdict_summary` 优先显示「数据不足…」、`score_value` 返回 `None`、`build_marks` 不标低分。不要把 `insufficient` 当成第七种状态。
- **汇总只统计 done 行**：底部四张卡与结束汇总日志的「共 N 首」只算 `status == done`；DRM / 失败 / 已取消不进入卡片总数（日志里单独计数）。
- **单一实现在 `core/verdicts.py`（BL-001 / DEP-01，2026-12-27 落地）**：`StatusKind` / `kind_of` / `verdict_for` / `verdict_summary` / `verdict_note` / `tone_for_item` / `score_value` 已抽到 Qt-free 模块；`widgets/result_model.py` 与 `widgets/result_style.py` 改为再导出同名符号（`tests/test_verdicts_core.py` 断言 `is` 同一对象、导入 `core.verdicts` 后无 `PyQt6` / `widgets`）。**二态契约没动**：`core/query_filters.py` 仍只认 `is_fake` 与 `upscale_hint` 布尔，结果模型 `DisplayRole` / 排序筛选 / 导出范围仍是二态（BL-008 候选，Q5 拍板「合并设计、实施分开」）。CLI 侧六态请用 `verdict_key` / `verdict_counts`（§6），不要自己重写映射。

## 边界与失败模式

- **二态 / 六态不一致的具体表现**（排查时照着对）：

  | 现象 | 原因 |
  |---|---|
  | 结果表徽章写「疑似升频」，勾「只看真无损」还在，导出「仅真无损」也包含它 | 筛选/导出范围用 `is_fake=False` / `StatusKind.TRUE`，疑似升频属于 TRUE 侧 |
  | 勾「只看假无损」同时出现「假无损」和「有损转码」两行 | `FILTER_FAKE → StatusKind.FAKE`，两种都是 FAKE |
  | HTML 报告里疑似升频行的证据卡标题写「真无损」 | 报告按 `is_fake` 二分标题；`upscale_hint` 只在 `why` 里追加 `⚠ …` |
  | CSV 的「假无损」列对疑似升频是 False | 二态列；「疑似升频」是单独一列 |
  | 静音/过短文件显示「真无损」但摘要写「数据不足」 | `insufficient` 是独立展示标记，不改 `verdict_for` |
  | 假无损 + 升频提示同时存在的行显示「假无损」而非「疑似升频」 | 24bit & DR<4 同时触发三规则第 3 条与 upscale_hint；`kind_of` 先判 FAKE |
  | 某首假无损行显示「有损转码」而不是「假无损」 | `fake_reasons` 含「截止 / 截断」且不含「24bit / DR仅」；带「24bit…DR仅」字样的始终归「假无损」 |

- **新增/修改原因文案的静默破坏**：例如把 `"频谱在 …Hz 处断崖式截断"` 改成 `"频谱断崖"`，`verdict_for` 的第 9 条不再命中，该行会被归到第 10 条兜底「假无损」而不是「有损转码」；测试会红，但也可能漏（测试只覆盖已知文案）。改文案前 grep `"24bit"` / `"DR仅"` / `"截止"` / `"截断"` 与 `fake_reasons`。
- **无 Qt 环境**：`from core.verdicts import verdict_for` 干净可用（CLI / `core/` 首选）；`from widgets.result_style import verdict_for` 仍会连带加载 `PyQt6` 与 `widgets.theme`（`widgets/theme/palette.py` 顶层 import PyQt6），在纯 CLI / 打包脚本 / 测试中调用需先有可导入的 PyQt6（离屏平台）。
- **未知状态**：`models/result_item.py` 的 `status` 是普通字符串，没有枚举校验。若外部写入未知状态值，`kind_of` 落入 `PENDING` → 显示「等待」；`verdict_summary` 对非 done/非 error/drm/analyzing/cancelled 一律「等待分析。」。
- **`verdict_note` 仍是死代码**：现定义在 `core/verdicts.py`（`widgets/result_style.py` 再导出），全仓无调用；`tests/test_verdicts_core.py` 只断言它与 core 同源。改它不影响运行结果，别误以为是 Inspector 的提示来源（Inspector 用的是 `verdict_summary`）。BL-017 仍候选。
- **缓存/增量路径**：`core/incremental.py` 从库里读回 `is_fake`、`fake_reasons` 与 `detail`（JSON），`upscale_hint` / `insufficient` 也在 `detail` 里往返；旧库行若缺 `upscale_hint`，`verdict_for` 退回真无损（不报错）。
- **`_refresh_summary` 的「疑似假无损」卡用的是 `fake` 计数（`is_fake`）**：六态里二者不相等（有损转码也算 fake）；卡片标题写「疑似假无损」是宽松口径，旁边「真无损」是严格口径，两者之和不等于总数（差额一部分是疑似升频）。这不是算术错误。
- **跨库/只读查询**：`core/query_filters.py` 的 `is_fake` 过滤是二态；要求「只看有损转码」这类六态级过滤目前做不到（没有对应字段），需另设计。
- **`verdict_counts` 默认丢过渡态**：`include_transitional=False` 时分析中 / 等待 / 已取消的行不计入任何键；CLI 做「中断 / 部分完成」统计时要显式传 `include_transitional=True`，否则计数与行数对不上。

## 改动指引

| 要改的东西 | 文件 / 动作 |
|---|---|
| 改假无损三规则、评分公式、`upscale_hint` 条件 | `core/analyzer.py`（先确认 DEC-001；递增 `ENGINE_VERSION`；跑 `python dev/compare_new_vs_legacy.py` 与 `python tests/run_all.py`；同步 `docs/design/ARCHITECTURE.md` 与本文件） |
| 改六态标签 / tone / 顺序 | `core/verdicts.py::verdict_for`（`widgets/result_style.py` 只是再导出，别改那里）；同步 `verdict_summary` / `VERDICT_KEY_BY_LABEL`、`tests/test_verdicts_core.py`、`tests/test_theme_p1.py`、`tests/test_theme_review_fixes.py`，并 grep 标签字符串（`"真无损"` 等在 `main_window.py::_refresh_summary`、`app_controllers.py::on_scan_finished`） |
| 加一个新展示状态 | 先想清楚是否属于 `StatusKind`：若只是展示细分 → 在 `verdict_for` 派生 + 更新 `docs/design/UI_SHELL.md` 与测试；若改 `StatusKind` → 同时检查 `_STATUS_TEXT/_STATUS_COLOR`、`sort_by_column`、`_KIND_BY_FILTER`、`result_delegate._paint_*`、`compare_dialog.METRIC_ROWS`、全部测试 |
| 改筛选 / 排序口径 | `widgets/result_table.py` 的 `FILTER_*` 与 `_KIND_BY_FILTER`、`widgets/result_model.py::ResultProxyModel`、`sort_by_column`；`tests/test_theme_p1.py`、`tests/test_theme_p3.py`、`tests/test_theme_review_fixes.py`、`tests/test_cockpit_ui.py` |
| 改导出范围 / CSV / 报告口径 | `app_controllers.py::_pick_scope`、`core/csv_exporter.py::CSV_COLUMNS`、`core/html_report.py`（`fake` 过滤、`_row_class`、证据卡）；注意与六态的一致性取舍 |
| 改自然语言查询 | 过滤：`core/query_filters.py::normalize_item/matches`（只用 `is_fake` / `upscale_hint` 等布尔）；展示行：`app_controllers.py` 的 `verdict_for(item)[0]` |
| 改标记 | `core/marks.py`（kind 常量、`KIND_LABELS`、`build_marks` 顺序）；`docs/design/MARKS.md`；`tests/test_marks.py` |
| 给 CLI 用六态 | 已完成（BL-001 / DEP-01）：CLI / `core/` 直接 `from core.verdicts import verdict_key, verdict_counts`，不要 import `widgets.*`；改机器键只改 `core/verdicts.py`（§6） |
| 改 UI 显示位置 | 结果表：`widgets/result_delegate.py::_paint_verdict`；Inspector：`widgets/inspector_panel.py::set_item`；对比表：`widgets/inspector_panel.py::_show_compare_group`；见 `docs/design/UI_SHELL.md` |

## 验证方式

- 全量：`python tests/run_all.py`（52 个套件；2026-12-27 BL-001 落地后全绿、退出码 0）。
- 六态口径单测（Qt-free 单一实现、再导出同源、11 分支矩阵、机器键与计数）：`tests/test_verdicts_core.py`（63 项）；六态相关单测（直接断言 `verdict_for` / 徽章 / 汇总 / 日志）：`tests/test_theme_p1.py`、`tests/test_theme_review_fixes.py`、`tests/test_theme_p2c.py`；判定边界（`insufficient` 不误判假无损）：`tests/test_verdict_edges.py`；标记：`tests/test_marks.py`；AI / 查询：`tests/test_ai_core.py`、`tests/test_ai_extra.py`、`tests/test_cross_query.py`。
- 改动 `core/analyzer.py` 时：`python dev/compare_new_vs_legacy.py`（全字段 diff=0，`spectrum` / `insufficient` / `upscale_hint` 按脚本约定排除）。
- 手工核对最小集：用合成/样本库跑一次扫描，确认
  1. 假无损行徽章 =「假无损」或「有损转码」，Inspector 详情「判定」与徽章一致，对比表与旧 `CompareDialog` 一致；
  2. 高采样率但截止 <20kHz 的 `is_fake=False` 行显示「疑似升频」，汇总卡「真无损」不把它算进去；
  3. 扫描过程日志逐行写六态标签、结束日志给出六态计数 + DRM + 失败；
  4. 「只看真无损」筛选与「仅真无损」导出范围仍按二态包含疑似升频（预期行为，别当回归）；
  5. CSV 的 `假无损` / `疑似升频` 列、HTML 报告的证据卡标题与 `⚠ upscale_hint` 与表格视觉对得上。
- 改 GUI 展示 / 封装时补跑：`python dev/audit_slots_dynamic.py`（槽链静态巡检；BL-001 落地时 60 个入口无异常）。
