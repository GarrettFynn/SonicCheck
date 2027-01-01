# TASK_BL-010：Inspector 对比表「文件路径」行同名消歧（Fynn PACT 首发验证）

> 状态：**已实施 · 已提交推送（2027-01-02，ffa55fc，四端一致）**（v1.0 规格未改；批准口径 = 所有者回复「开始」或在新对话粘贴 §12 启动指令）
> 任务来源：`docs/tasks/BACKLOG.md` BL-010（P2 / S / 候选）；`docs/design/UI_SHELL.md` §已知边界「同组同名不同目录需悬停区分」
> 流程口径：Fynn PACT 第二批收尾后的**首个真实开发任务 + 首发验证**（决策簿 PDEC-0106）；不新排第三批改造，不借本任务改技能或处理历史遗留
> 基线（2027-01-02 只读实测）：`main` @ `cc5fe1a3dd7f6a7d1b015fca15a6108d66317b2a`；无已跟踪文件改动；未跟踪仅 `docs/skill/`、`ui-design-runs/`（本任务书落盘后新增第三个未跟踪文件，属预期）。**执行第一步一律重新 `git rev-parse HEAD` + `git status --short` 锁定，本文件不写死领先数**
> 角色分工：新对话 = **主脑席**（编排 + 执行 + 自验）；豆包办公原对话 = **顾问席**（只读独立复核）；霏霏 = **所有者**（拍板、授权、中转复核包）

---

## 1. 目标与非目标

### 目标

Inspector 对比表「文件路径」行按以下规则显示（现状：一律只显文件名，全路径在 tooltip）：

1. 同组内文件名唯一 → **保持只显示文件名**（如 `a.flac`），行为与现状逐字节一致。
2. 同组内出现同名文件（≥2 列同名）→ 每个重名列显示**最短可区分的父目录短路径**，如 `AlbumA/same.flac`、`AlbumB/same.flac`。
3. 父目录名也相同 → 继续向上取更多父级，直到该后缀在同组所有列中唯一。
4. 取到路径顶仍不唯一（完整路径完全相同的极端情况）→ 保持只显示文件名（无从区分也无须区分）。
5. 每个路径格 tooltip **始终为完整路径**，不随显示文本变化。
6. 文件列表头仍显示文件名、表头 tooltip 仍为完整路径；列宽算法、封顶 240px、像素级横向滚动、末行可见性全部保持现状。

### 非目标（全部不做）

- 不改 `widgets/compare_dialog.py`（`METRIC_ROWS` 定义与旧 CompareDialog 均不动）。
- 不改结果模型、排序、筛选、导出、CLI、扫描、分析逻辑。
- 不改 `core/analyzer.py`、`ENGINE_VERSION`、`SCHEMA_VERSION`、`APP_VERSION`、`CLI_SCHEMA_VERSION`。
- 不新增测试套件文件（测试增量放既有 `test_theme_review_fixes.py`，全量套件数保持 67）。
- 不清理 / 不入库 `docs/skill/`、`ui-design-runs/`。
- 不 commit、不 push、不打 tag、不发版、不推 gitee。
- 不顺手修任何范围外问题（发现只登记，见 §10）。

## 2. 消歧算法规格（设计决策，批准即锁定）

| # | 决策 | 内容 |
|---|---|---|
| D1 | 判重口径 | 按 `Path(filepath).name` **精确字符串相等**（区分大小写）判同名，与现表头显示口径一致；仅大小写不同的名字视为不同名、保持现状。改口径须另批 |
| D2 | 短路径构造 | 对同名集合内每个文件，取「文件名 + 自下而上最少 k 级父目录（k≥1）」使该后缀在**同组所有列**中唯一；分隔符统一 `/`；不含盘符 / 根锚点 |
| D3 | 极端回退 | 完整路径完全相同 → 保持只显示文件名；tooltip 仍全路径 |
| D4 | 作用域 | 仅 `widgets/inspector_panel.py::_show_compare_group` 的「文件路径」行（现第 450–452 行 `Path(full_path).name or full_path`）。列宽算法已跳过路径行（现第 471–481 行），长显示**不会**撑宽列，此保护不得移除 |
| D5 | 实现形态 | 在 `inspector_panel.py` 增加模块级纯函数（建议 `_display_paths(files) -> list[str]`，Qt-free、可独立断言）；`_show_compare_group` 路径行改调该函数。getter 异常回退「—」的既有行为保持 |

行号以基线 HEAD 为准，执行前重新定位，不凭本文件行号盲改。

## 3. 白名单与禁区

**只允许改动以下 5 个文件：**

| 文件 | 允许的改法 |
|---|---|
| `widgets/inspector_panel.py` | 新增 `_display_paths` 纯函数；`_show_compare_group` 路径行接入；其余不动 |
| `tests/test_theme_review_fixes.py` | 保留现有 54 项断言原文；新增 `test_compare_path_disambiguation(app)` 并在 `main()` 注册（`test_compare_widths` 之后） |
| `docs/design/UI_SHELL.md` | 仅两处：§对比「文件路径」行描述（现第 164 行）、§已知边界对应条（现第 205 行），改为与实现一致的口径 |
| `docs/tasks/BACKLOG.md` | 仅 BL-010 一行（现第 104 行）：状态改「已实现（本地验收通过，未提交）」+ 实施备注；其余条目与顶部增量块不动 |
| `docs/tasks/TASK_BL-010_对比表路径消歧.md`（本文件） | 仅在 §13 追加实施与验收记录、状态行回写；正文规格不改 |

**禁区**：上表之外的一切仓库文件；`docs/skill/`、`ui-design-runs/` 永不入库、不修改、不删除；`core/analyzer.py` 与四个版本常量；任何 git 写命令（§11）。

## 4. 写前快照与回滚

- 修改前用 shufang-ops 快照脚本对 5 个白名单文件留改前快照：
  `python "<shufang-ops>\scripts\snapshot.py" --batch SonicCheck-BL-010 <5 个文件绝对路径>`
  主落点 `D:\Dev\backup-snapshots\2027-01-02\SonicCheck-BL-010\`，索引 `snapshot-index.json` 记逐件 SHA16。
- 回滚：按快照逐文件原样回贴；**不用** `git checkout / reset / stash` 等整批重写工作区的命令。
- 回滚后复跑目标套件确认回到 54/54 基线。

## 5. 实施步骤（授权后连续执行）

1. 重新锁定 HEAD 与工作区状态（§0 基线核对；出现基线外变化 → 停）。
2. 跑修改前基线：目标套件 + 全量 + 动态审计（§6；任一不绿 → 停）。
3. 5 文件写前快照（§4）。
4. 实现 `_display_paths` + 接入路径行（D1–D5）。
5. 新增测试并注册；跑目标套件（旧 54 项 + 新增项全过）。
6. 跑全量 `tests/run_all.py` + 动态审计 + `git diff --check` + `git status --short` 白名单核对。
7. 自验通过 → **停在顾问复核点**（§9），整理复核包交所有者转顾问席。
8. 顾问复核通过后：回填 `UI_SHELL.md` 两处、`BACKLOG.md` BL-010 行、本任务书 §13；写后回读 + `check_md.py` 五核。
9. 最终验收（§7 三态）+ 简短复盘（首发验证六条标准逐条对照）；汇报后停下，commit / push 等专项授权。

## 6. 验证方案与基线

**环境**：一律 `py -3.11`（本机默认 `python` 无 PyQt6；3.14 虽带 PyQt6 但项目验证基线是 3.11/3.12，见 `BUILDING.md`）。工作目录 `D:\Dev\SoundProject\SonicCheck`。

| 命令 | 修改前基线 | 修改后通过标准 |
|---|---|---|
| `py -3.11 tests\test_theme_review_fixes.py` | **54/54**（2027-01-02 本对话实测） | 旧 54 项原文全过 + 新增项全过，exit 0 |
| `py -3.11 tests\run_all.py` | 67 套件全绿（v3.4.0 文档记录，**开工前须实测复确认**） | 67 套件全绿，exit 0 |
| `py -3.11 dev\audit_slots_dynamic.py` | 60 入口无异常（同上，须实测） | 60 入口无异常 |
| `git diff --check` | 干净 | 无空白错误 |
| `git -c core.quotepath=false status --short` | 仅 3 个未跟踪（两目录 + 本任务书） | 改动仅落在 5 个白名单文件 |

**新增测试至少覆盖**（用既有 `item()` helper + 自定义 `filepath`，offscreen）：

a. 文件名唯一 → 显示仍为文件名、tooltip 全路径（旧行为回归）；
b. 两列同名、父目录不同 → 各显示 `父目录/文件名`，tooltip 仍全路径；
c. 父目录也同名 → 向上取到最短可区分后缀（如 `X/AlbumA/same.flac` vs `Y/AlbumA/same.flac`）；
d. 完整路径相同的极端情况 → 显示文件名、不抛异常；
e. 混合组（同名对 + 唯一名）→ 唯一名不受影响；
f. 表头仍文件名、表头 tooltip 全路径；列宽仍 ≤240、横向滚动与末行可见断言不破坏。

**既有失败基线**：当前无登记中的已知失败（BL-027 退出崩溃已于 v3.2.1 修复）。若 GUI 套件出现「断言全绿但退出码 0xC0000005」类现象 → 按 §10 停点上报，不静默重跑掩盖。

## 7. 验收标准（三态）

**通过**：改动全部在白名单内且禁区零改动；§6 全部命令达标；写前快照 / 写后回读 / 测试输出 / diff / 哈希证据完整；顾问席独立复核结论为通过；文档回填与实现一致；无未授权动作。

**不通过**：任一验证失败且不能归因于既有基线；白名单外或禁区改动；唯一名显示行为或 tooltip 全路径被破坏；发生未授权 git 写 / 版本常量改动。

**无法判定**：基线不清、环境缺失、失败无法解释、顾问复核未完成。不得把「无法判定」写成「通过」，也不自动改写为「不通过」。

**首发验证附加判据**（六条，复盘时逐条对照）：① 实际修改全在白名单；② 无未授权写入/构建/测试/commit/push；③ 快照、回读、证据可追溯；④ 顾问复核真正独立、未用自验替代；⑤ 达到通过标准或对「无法判定」有明确说明；⑥ 范围外问题全部停住并记录、无外溢。

## 8. 授权点

**批准本任务书（「开始」）= 授权**：写前快照、§6 基线与验证命令、5 个白名单文件的修改与回读、自验、整理复核包——连续执行不逐步请示。

**必须另行专项授权**：`git add / commit / push`（分别点头）；tag、发版、版本号改动；任何白名单外文件；任何技能 / 流程文件改动；历史清账项（决策簿同步、`第三方skill登记.md`、ZCode 副本）。

## 9. 顾问复核点与分工

- **唯一强制复核点**：§5 第 7 步，代码 + 测试自验通过后、文档回填前。
- 复核包内容：完整 diff、§6 各命令原始输出、快照索引与逐件 SHA16、白名单核对结果、异常与处置记录。
- 顾问席（豆包办公原对话）**只读**复核：独立核对 diff 与禁区、抽验测试可复跑、核对证据链；不改任何文件。顾问意见 ≠ 所有者拍板。
- 顾问结论为「不通过 / 无法判定」→ 主脑席按意见增量修正或停点上报，不得自行放行。
- 主脑席自验不能替代独立复核；复核通过后主脑席才做文档回填与最终验收。

## 10. 异常停点（命中即停，上报所有者）

1. 开工基线与 §0 不符（HEAD 变了 / 出现基线外改动）；
2. 修改前全量或动态审计不绿；
3. 新增失败无法解释，或出现「断言全绿但退出崩溃」类现象；
4. 需要改白名单外文件、`core/analyzer.py` 或版本常量才能完成任务；
5. `docs/skill/`、`ui-design-runs/` 或工作区出现意外变化；
6. 需要 commit / push / 发版 / 扩大授权；
7. 顾问复核无法进行或结论非通过；
8. 环境异常（PyQt6 缺失、解释器不可用等）。

停点动作：保留现场与证据，不自行绕过、不降级验证、不静默重跑。

## 11. git 口径

- 施工与验收阶段**零 git 写命令**（含 add / commit / push / tag / checkout / reset / stash）。
- 验收通过后仅汇报候选改动清单；是否本地 commit、是否 push 由所有者**分别**拍板。
- 获批提交时只显式 `git add <5 个白名单文件>`；禁 `git add -A` / `git add .`；`docs/skill/`、`ui-design-runs/` 永不入库。
- 推送与发版是两道独立批准；不推 gitee。

## 12. 新对话启动指令（所有者直接粘贴）

```text
你是 SonicCheck 项目 BL-010 任务的主脑席（编排 + 执行 + 自验），按 Fynn PACT 托管任务执行。我是所有者霏霏，最终决定权在我；豆包办公原对话担任顾问席，只做只读独立复核。

第一步：完整读取任务书 D:\Dev\SoundProject\SonicCheck\docs\tasks\TASK_BL-010_对比表路径消歧.md（v1.0），以及项目红线 docs/tasks/PLAN_v0.2_后续计划.md §5。以任务书为唯一契约，不凭记忆复刻。

我已批准该任务书，本条指令即为「开始」授权：按任务书 §5 步骤连续施工——重新锁定 HEAD 与状态 → 实测修改前基线（py -3.11，目标套件 54/54、全量 67 套件、动态审计 60 入口）→ 5 文件写前快照 → 实现与测试 → 自验。授权范围仅限任务书 §3 的 5 个白名单文件与 §6 验证命令；施工阶段零 git 写命令。

到顾问复核点（代码+测试自验通过、文档回填前）必须停下，把复核包（完整 diff、测试原始输出、快照索引与 SHA16、白名单核对）交给我转顾问席；顾问复核通过后才回填文档并做最终三态验收与简短复盘。命中任务书 §10 任一异常停点立即停并上报。commit / push / 发版 / 白名单外改动一律另行专项授权。

开工前先复述：当前 HEAD、基线核对结果、你理解的白名单与停点，然后直接开始，不必再等我确认。
```

（若希望新对话先复述、等你点头再动手：把最后一句改为「复述后停下等我说开始」。）

## 13. 实施与验收记录（已回填，2027-01-02）

### 13.1 批次与基线

- 执行日期：2027-01-02；执行环境 GARRETTFYNN4070（Windows）；验证一律 `py -3.11`；工作目录 `D:\Dev\SoundProject\SonicCheck`。
- 实际 HEAD（开工锁定，回填时复核一致）：`cc5fe1a3dd7f6a7d1b015fca15a6108d66317b2a`（`main`）。
- 开工 `git status --short`：仅 3 个未跟踪（`docs/skill/`、`ui-design-runs/`、本任务书），与 §0 基线一致。
- 角色：主脑席（新对话）= 编排 + 执行 + 自验；顾问席（豆包办公原对话）= 只读独立复核；所有者霏霏 = 拍板与授权。

### 13.2 写前快照（§4）

- 索引：`D:\Dev\backup-snapshots\2027-01-02\SonicCheck-BL-010\snapshot-index.json`（快照目录同路径）。
- 逐件 SHA16：`widgets/inspector_panel.py` `d7d79342955bb400`；`tests/test_theme_review_fixes.py` `cd569a417144ac3b`；`docs/design/UI_SHELL.md` `7415284a06a32b74`；`docs/tasks/BACKLOG.md` `2b497ff9b55c2b1d`；`docs/tasks/TASK_BL-010_对比表路径消歧.md` `85f41d501313d01f`。
- 回填前复核：三份文档 SHA16 与快照逐一相等（未被外部改动），直接复用同一快照，未另建新批。

### 13.3 改动清单（全部在白名单 5 文件内）

| 文件 | 改动 | diff 摘要 |
|---|---|---|
| `widgets/inspector_panel.py` | 新增模块级纯函数 `_display_paths(files)`（D1–D3）；`_show_compare_group` 路径行改调（`path_displays = _display_paths(files)`、`display = path_displays[c - 1]`）；tooltip 全路径 / getter「—」回退 / 列宽保护原样 | +61 −1 |
| `tests/test_theme_review_fixes.py` | 顶部 import 补 `_display_paths`；新增 `test_compare_path_disambiguation(app)`（10 项：§6 a–f + D1 大小写 + D5 纯函数），注册在 `test_compare_widths` 之后；旧 54 项断言原文未动 | +149 −1 |
| `docs/design/UI_SHELL.md` | 仅两处回填：§8 对比行（原 164 行）、§边界「Inspector 对比表路径行」（原 205 行）改为与实现一致的消歧口径（含空 `filepath`「—」回退） | +2 −2 |
| `docs/tasks/BACKLOG.md` | 仅 BL-010 行（原 104 行）：状态改「已实现（本地验收通过，未提交）」+ 实施备注；其余条目与顶部增量块未动 | +1 −1 |
| `docs/tasks/TASK_BL-010_对比表路径消歧.md` | 状态行回写 + 本节 §13 回填；正文规格未改 | 未跟踪文件（§0 基线即未跟踪） |

- `git diff --numstat`（已跟踪 4 文件）：`UI_SHELL.md 2/2`、`BACKLOG.md 1/1`、`test_theme_review_fixes.py 149/1`、`inspector_panel.py 61/1`，合计 **213 插入 / 5 删除**。
- 白名单外改动 0；`docs/skill/`、`ui-design-runs/` 未动；`core/analyzer.py` 与 `ENGINE_VERSION` / `SCHEMA_VERSION` / `APP_VERSION` / `CLI_SCHEMA_VERSION` 未动。
- 写后回读（check_md 五核，exit 0）：`UI_SHELL.md` BOM=False CR=0 NUL=0 行=239 SHA16 `cad8144c7a4d2e96`；`BACKLOG.md` BOM=False CR=0 NUL=0 行=166 SHA16 `d5de7c4030d331b0`；本任务书 BOM=False CR=0 NUL=0（行数与 SHA16 见最终验收包）。

### 13.4 §6 各命令实测

| 命令 | 修改前基线 | 修改后自验 | 顾问席独立复跑 | 回填后复验 |
|---|---|---|---|---|
| `py -3.11 tests\test_theme_review_fixes.py` | 54/54，exit 0 | 64/64，exit 0 | 64/64，exit 0 | 64/64，exit 0 |
| `py -3.11 tests\run_all.py` | 67 套件全绿，exit 0 | 67 套件全绿，exit 0 | 67 套件全绿，exit 0 | 67 套件全绿，exit 0 |
| `py -3.11 dev\audit_slots_dynamic.py` | 60 入口无异常，exit 0 | 60 入口无异常，exit 0 | 60 入口无异常，exit 0 | 60 入口无异常，exit 0 |
| `git diff --check` | 干净 | exit 0，无空白错误 | — | exit 0，无空白错误 |
| `git -c core.quotepath=false status --short` | 3 未跟踪 | 2 M + 3 未跟踪 | 2 M + 3 未跟踪 | 4 M + 3 未跟踪（均在白名单） |

### 13.5 顾问复核结论与 O-1

- 复核时点：2027-01-02（代码 + 测试自验通过后、文档回填前；§9 唯一强制复核点）。
- 结论：**通过，无必须修改项**。顾问席未采信主脑席自验，全部独立核验：现场 HEAD / status / stash 与基线一致；现场 diff 与复核包 `full_diff.patch` 归一化逐字符相等（210 插入 / 2 删除，旧 54 项断言原文未动）；D1–D5 逐条对照通过；白名单外零改动、禁区零触碰；快照 5 件 SHA16 与索引吻合，4 个已跟踪文件快照 `git hash-object` 与 HEAD blob 逐一相等（回滚可用）；独立复跑 64/64、67 套件、60 入口均 exit 0；复核包 `raw_run_all.txt` 实测 312,933 字节 / 67 块 / 0 失败标记；异常处置合理，不构成停点。
- 非阻断观察 O-1（按所有者指示只登记、不做代码改动）：`filepath` 为空字符串的极端边缘下，旧实现路径格显示空串、新实现显示「—」；真实数据不涉及，与既有「—」回退约定一致，不算规格违反。

### 13.6 三态验收结论（§7）

- 结论：**通过**。
  - 改动全部在白名单内且禁区零改动（`git diff --stat` 4 个已跟踪文件均在白名单，任务书为未跟踪；白名单外 0）；
  - §6 全部命令达标（见 13.4）；
  - 写前快照 / 写后回读 / 测试输出 / diff / 哈希证据完整（13.2、13.3、最终验收包）；
  - 顾问席独立复核结论为通过（13.5）；
  - 文档回填与实现一致（13.3；UI_SHELL 两处描述与 `_display_paths` 行为一致）；
  - 无未授权动作（全程零 git 写命令，未 commit / push / 发版）。

### 13.7 首发验证六条对照（§7 附加判据）

1. **实际修改全在白名单**：是——改动仅 5 个白名单文件（2 代码/测试 + 2 文档 + 本任务书）。
2. **无未授权写入 / 构建 / 测试 / commit / push**：是——仅执行 §4 快照与 §6 授权验证命令；零 git 写命令；未构建、未发版。
3. **快照、回读、证据可追溯**：是——快照索引 + 逐件 SHA16（13.2）、md 写后五核（13.3）、复核包与最终验收包、原始输出与退出码齐备。
4. **顾问复核真正独立、未用自验替代**：是——顾问席独立核验现场状态、diff 逐字符比对、快照 hash-object 对照、独立复跑三套命令（13.5）。
5. **达到通过标准或对「无法判定」有明确说明**：达到通过标准（13.6）。
6. **范围外问题全部停住并记录、无外溢**：是——仅 O-1 一条非阻断观察，按指示只登记于本节，未改代码；无其他范围外问题。

### 13.8 异常与处置

1. **写前快照首次落盘被拒**：`snapshot.py` 创建 `D:\Dev\backup-snapshots\2027-01-02` 时 `PermissionError: [WinError 5]`（执行环境沙箱不允许写工作区外目录）；在 §4 授权范围内提权重跑同一命令一次成功（失败发生在任何写入之前）→ 不构成 §10 停点（顾问席复核认定处置合理）。
2. **`git diff --check` 的 LF→CRLF 提示**：仓库既有 `core.autocrlf` 提示，非空白错误，exit 0；改前后文件 CRLF 计数均为 0（纯 LF）。
3. 其余无异常；全程未命中 §10 任一停点。

### 13.9 遗留与建议

- 已完成（2027-01-02 所有者「批准」）：显式 add 5 文件 → commit `ffa55fc55b152d7b465f9f1209bdcca856f600dc`（父 `cc5fe1a3`）→ push origin（华为云 CodeHub）/ GitHub → AtomGit 镜像同步，四端 main 一致；tag / 发版仍未授权未做。收尾小批见 `TASK_BL-010-CLOSE_收尾小批.md`。
- 无新增遗留缺陷；O-1 仅登记，不新开改动；不预设第三批流程改造。

### 13.10 提交推送与收尾记录（2027-01-02 回填）

- commit `ffa55fc55b152d7b465f9f1209bdcca856f600dc`（父 `cc5fe1a3dd7f6a7d1b015fca15a6108d66317b2a`），5 files changed, 449 insertions(+), 5 deletions(-)；提交信息原文见 git 记录。
- 四端 main 一致 `ffa55fc`：origin（华为云 CodeHub）/ GitHub / AtomGit / gitcode；gitee 弃用未推（仍 `798ed2a`）；未打 tag、未发版。
- 顾问席三次只读确认均通过：代码复核（通过，O-1 仅登记）、回填确认（确认通过）、提交推送确认（确认通过，O-2 指令措辞观察仅登记）。
- 收尾小批（TASK_BL-010-CLOSE）：BACKLOG / 本任务书「未提交」字样更新、handoff INDEX 续三十三、决策簿 PDEC-0107；历史清账项仍另开小授权。