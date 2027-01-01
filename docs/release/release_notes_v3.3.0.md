# SonicCheck v3.3.0 发布说明（六态契约迁移 / BL-008）

> 状态：**已发布（2027-01-01，v3.3.0）**——GitHub Release id `506494810`（`published_at 2027-01-01T13:25:07Z`，Latest / Immutable）；AtomGit 国内镜像 Release 已上架（`release_status=latest`，attach id `524975`）；tag `v3.3.0`（附注对象 `8e72a44` → `36113a0`）origin / github / AtomGit 均可见。版本号已升至 `3.3.0`，GUI / CLI 双包已重打并完成全量门禁、动态审计、冻结测试与解压冒烟。
> 本版主题：**六态契约迁移（BL-008）——保留旧聚合 / 旧导出兼容面，同时新增六态精确口径**。
> 不变量：`core/analyzer.py` 零改动、判定口径未变（`ENGINE_VERSION=1`）；状态库 schema 未变（`SCHEMA_VERSION=6`）；CLI 命令面 18 命令 / 26 错误码 / 退出码表不变；**`CLI_SCHEMA_VERSION` 由 `1.0` 升为 `1.1`**；`APP_VERSION` 由 `3.2.2` 升为 `3.3.0`（窗口标题、顶栏版本号、`cli/runtime.py::_FALLBACK_APP_VERSION` 同步）。

---

## 📥 下载与校验

| 渠道 | 文件名 | 大小 | SHA256 |
|---|---|---|---|
| GitHub Release | `SonicCheck_v3.3.0_win64.zip` | 204,859,259 bytes | `DAE78E7411515A5805731DC8F2833C098E09E1910FEEFC3845480CB2F7E3D78F` |
| AtomGit 国内镜像 | `SonicCheck_v3.3.0_win64.zip` | 204,859,259 bytes | `DAE78E7411515A5805731DC8F2833C098E09E1910FEEFC3845480CB2F7E3D78F` |

- GitHub Release：https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.3.0 （release id `506494810`，asset id `983853990`，Latest / Immutable）
- GitHub 直链：https://github.com/GarrettFynn/SonicCheck/releases/download/v3.3.0/SonicCheck_v3.3.0_win64.zip （HEAD 跟随重定向后 HTTP 200，Content-Length 204,859,259，`application/octet-stream`）
- AtomGit 国内镜像：https://atomgit.com/probe427/SonicCheck/releases （`main` = `36113a0`、tag `v3.3.0` 已同步；同名附件同 SHA256，attach id `524975`，`release_status=latest`）
- AtomGit 直链：https://atomgit.com/probe427/SonicCheck/releases/download/v3.3.0/SonicCheck_v3.3.0_win64.zip （HEAD HTTP 200，Content-Length 204,859,259，`application/zip`）
- 压缩包结构：403 个文件 / 0 个目录条目，顶层三项 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`；`使用说明.txt` 不打进包。解压即用，ffmpeg 已内置；CLI 不带 ffmpeg，自动找同包 GUI 的 `_internal/resources/ffmpeg/`。
- Gitee 继续弃用（DEC-020），不推送也不发布。

---

## 🧩 变更总览

| 面 | 变更 |
|---|---|
| core | `core/verdicts.py` 新增两侧聚合组、聚合计数、共享排序位次、严格六态谓词与文案常量；旧 `verdict_key` / `verdict_counts` 未改 |
| CLI | `query` / `plan rename\|organize\|dedupe` 新增 `--verdict-group true_side\|fake_side`（与 `--verdict` 互斥）；`report` 文档新增 `verdict_group_counts`；`export --format csv` 新增 `--verdict-csv legacy\|six`；协议 1.1、`capabilities.conventions.verdict_groups` |
| GUI | 结果表筛选改双轨（两侧聚合 + 4 精确项）与共享六态排序；顶栏双卡改名「严格真无损」/「假无损侧」+ 可见口径；导出范围改严格谓词（M-1 行为修正）；自然语言查询支持 `verdict_keys`；CSV 导出新增模式选择对话框 |
| CSV | 默认 `legacy` 旧 17 列 / 旧行集合逐字节不变；`six` 追加 `verdict_key` / `verdict_label` / `verdict_group` 3 列（20 列） |
| HTML | 旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row`、证据卡标题、`_CSS` 全部保留；新增独立六态汇总区 `#verdict-six-summary` 与明细行 `data-verdict` |
| dev | `dev/m46_gui_test.py` 同步新筛选文案、索引与 CSV 模式弹窗桩（非套件脚本，不纳入门禁） |

## 🛠 新功能与口径

### 1. 双轨六态契约（`core/verdicts.py`）

- 六态键不变：`true_lossless` / `suspected_upscale` / `fake_lossless` / `lossy_transcode` / `error` / `drm`；过渡态 `analyzing` / `pending` / `cancelled`；兜底 `unknown`。判定原因优先级仍是 `24bit` / `DR仅` 优先于 `截止` / `截断`。
- 新增聚合组（**仅对 `STATUS_DONE` 行成立**）：
  - `true_side = true_lossless + suspected_upscale`；
  - `fake_side = fake_lossless + lossy_transcode`；
  - `error` / `drm` / `unknown` / 过渡态**不进两组**。
- 新增 `verdict_group_of` / `verdict_group_counts`（固定两键），旧 `verdict_counts` 键形与 extra / unknown 行为不变；新增 `verdict_sort_rank`（共享稳定排序位次）、`verdict_matches_filter`（严格六态谓词）与 GUI 筛选文案常量。

### 2. AI CLI（协议 1.1）

- `CLI_SCHEMA_VERSION`：`1.0` → **`1.1`**。旧输出快照仅在批准白名单内变化（协议版本、`verdict_group` 能力与 filters 回显、`verdict_group_counts`、`--verdict-group` 参数声明，以及发版带来的 `app_version` 3.2.2 → 3.3.0）；`report --format md/html` 与 `export --format md` 的版本行同步显示 `1.1`。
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
- **跨库查重**仍使用二态 `is_fake` 布尔，未纳入本版六态契约迁移。

## ✅ 验收记录（2027-01-01）

- **Step 3 提交**：`17d7ec2`（CSV 双模式 / HTML 六态区 / GUI 模式选择 / 测试与 `dev/m46_gui_test.py` 同步）+ `2f15b9a`（任务书 / PLAN / BACKLOG / INDEX / AI_CLI / PRD / VERDICT_STATES 与新增 `docs/release/release_notes_v3.3.0.md`）；已推 origin + GitHub；GitHub Actions `tests` run `53142566684` completed / success（head `2f15b9a`）。
- **版本与文档**：`APP_VERSION` / `_FALLBACK_APP_VERSION` 升至 `3.3.0`；README 顶栏、下载区、AI CLI 节与里程碑 M19 更新；`使用说明.txt` 升 v3.3.0 并补充本版要点；`tests/test_theme_review_fixes.py` README 版本断言同步（54/54）；`tests/test_bl008_step1.py` 旧输出快照同步发版 `app_version` 期望（61/61）。
- **专项套件**：`tests/test_bl008_step1.py` 61/61、`tests/test_bl008_step2.py` 55/55、`tests/test_bl008_step3.py` 35/35（含共享 golden fixture：六态 + 三种过渡态 + `unknown` + DRM + `24bit+截断` 优先级）。
- **AI CLI 回归**：`test_ai_cli_protocol.py` 157/157、`test_ai_cli_phase1.py` 174/174、`test_ai_cli_phase2.py` 87/87、`test_ai_cli_phase2b.py` 86/86、`test_ai_cli_phase3.py` 374/374、`test_ai_cli_frozen.py` 51/51。
- **全量门禁**：`tests/run_all.py` **64 个测试套件全部通过**、退出码 0（Python 3.11）。
- **动态审计**：`dev/audit_slots_dynamic.py` **60 个用户入口全部无异常**、退出码 0。
- **重打包（PyInstaller 6.21.0 / Python 3.11.9，`--noconfirm --clean`）**：
  - GUI `dist/SonicCheck`：290 文件 / 447.6 MB（469,389,100 bytes，含 ffmpeg / ffprobe）；
  - CLI `dist/SonicCheckCLI`：113 文件 / 51.3 MB（53,755,906 bytes，不带 ffmpeg / ffprobe）；
  - `SonicCheckCLI.exe version` 报 `app_version 3.3.0`、`engine_version 1`、`schema_version 6`、`cli_schema_version 1.1`。
- **发布包**：`dist/SonicCheck_v3.3.0_win64.zip`，**204,859,259 bytes**，SHA256 `DAE78E7411515A5805731DC8F2833C098E09E1910FEEFC3845480CB2F7E3D78F`；403 个文件条目 / 0 个目录条目 / 顶层三项；`zipfile.testzip()` 无坏条目。
- **解压冒烟（中文 + 空格路径，cwd=`C:\`）**：`version` 报 3.3.0 / 1.1；`doctor --dir` 9/9 检查通过（ffmpeg 9.0.2 / ffprobe 8.1 兄弟目录识别 ok、状态库 schema 6、写锁 absent）；`query --verdict-group true_side` matched=2 / returned=2；`report --format html --out` 写文件成功（3926 bytes）；`export --format csv --verdict-csv six --out` 写文件成功（7 行 = 表头 + 6 数据行，20 列，追加三列 `verdict_key,verdict_label,verdict_group`）；`SonicCheck.exe` offscreen 启动 8 秒存活。
- **发版提交与 CI**：发版准备提交 `36113a0`（版本号 3.3.0 + README / 使用说明 + 发布说明定稿 + 测试断言同步）推 origin + GitHub；GitHub Actions `tests` run `53144045381` completed / success；`build` run `53144066512` completed / success（自动生成 `v3.3.0-ci` 草稿，未发布不删除）。
- **发版与镜像同步**：附注 tag `v3.3.0`（对象 `8e72a441a65c84fea26b0f0ae802db4b5b3b0574` → commit `36113a0af903d28c0035b143ce5b0f57d5a69555`）推 origin + GitHub；AtomGit 镜像页 Pull →「立即同步」一次通过，`git ls-remote` 核验 origin / GitHub / AtomGit / gitcode 四端 main 一致 `36113a0` 且 tag `v3.3.0` 可见。
- **Release 上架**：GitHub Release id `506494810` 已 Publish（`2027-01-01T13:25:07Z`，Latest / Immutable；asset id `983853990`，state=uploaded，size 204,859,259，digest 一致）；AtomGit Release 已上架（`release_status=latest`，target `36113a0`，attach id `524975`，type=attach，size / digest 一致）；GitHub 与 AtomGit 直链均实测 HTTP 200 / Content-Length 204,859,259。AtomGit 临时经典令牌 `soniccheck-v330-release-temp`（用户只读 / 项目读写 / Repository 读写，其余禁止）用后已在网页删除，旧令牌复测 401；本机临时令牌 / 响应文件已清理。

## ⚠️ 已知问题与边界

- **BL-006**：建议层不接 LLM（`advise` 纯规则，`llm_advisory` 恒 `null`），本版未做。
- **BL-007**：MCP 适配层未做；`connect_readonly` 遇坏库自愈（写 `.soniccheck`）的非严格只读边界仍在（BL-007 前须修）。
- **跨库查重**仍未迁移六态（`core/cross_dupes.py` 使用 `is_fake` 布尔）。
- **AtomGit 国内镜像**：已同步完成（`main` = `36113a0`、tag `v3.3.0` 可见；gitcode 同）；v3.3.0 Release（`release_status=latest`）与同名附件（attach id `524975`）已上架，直链 HTTP 200；临时发布令牌已删除并复测 401。CI `build` 自动创建的 `v3.3.0-ci` 草稿（id `506498613`）按惯例保留，不发布不删除。
- `dev/m46_gui_test.py` 已同步新筛选文案 / 索引与 CSV 模式弹窗桩，但仍是非套件脚本（依赖本地 `samples/`，未纳入门禁）。
- `docs/skill/`、`ui-design-runs/` 未入库；Gitee 继续弃用，不推送也不发布。

## 📚 相关文档

- 任务书：[TASK_v3.3.0_BL-008_六态契约迁移.md](../tasks/TASK_v3.3.0_BL-008_六态契约迁移.md)（v2 + 实施记录 §10）
- 设计：[AI_CLI.md](../design/AI_CLI.md)（v3.3.0 BL-008 as-built）、[VERDICT_STATES.md](../design/VERDICT_STATES.md)（§7 as-built）
- 需求与登记：[PRD_v3.2.0_AI接入CLI.md](../tasks/PRD_v3.2.0_AI接入CLI.md)（v1.5，AC-BL008-1~6）、[PLAN_v0.2_后续计划.md](../tasks/PLAN_v0.2_后续计划.md)、[BACKLOG.md](../tasks/BACKLOG.md)（BL-008）、[INDEX.md](../handoff/INDEX.md)（续二十九）
- 上一已发布版本：[release_notes_v3.2.2.md](release_notes_v3.2.2.md)
