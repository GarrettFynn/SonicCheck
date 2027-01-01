# SonicCheck v3.2.0 AI 接入 CLI 产品需求文档（PRD）

> 状态：评审稿 v1.5（2027-01-01；按 v3.3.0 BL-008 Step 1–3 本地总验收回写双轨契约、`--verdict-group`、`verdict_group_counts`、CSV `legacy|six`、HTML 六态区与 M-1 / M-5 / M-6 / M-7 行为口径，见 §9.2 AC-BL008-1~6 与变更记录；未发版）｜建议版本：v3.2.0 独立里程碑（BL-008 归 v3.3.0）
> 上游计划书：
>
> [TASK_AI_CLI 接口.md](TASK_AI_CLI接口.md)
>
> （规划草案；命令面、JSON 协议、代码架构、打包等技术细节以它为准，本文不重复）
> 一句话：给 SonicCheck 增加一套
>
> **机器优先、默认只读、计划与执行分离、可撤销**
>
> 的命令行接口 
>
> `SonicCheckCLI.exe`
>
> ，让 AI 助手能直接完成扫描、查询、报告、建议与受控写操作，不依赖 GUI 自动化。



***

## 0. 评审要拍板的事



| # | 决定                | 建议                                                                                      | 不拍板的后果               |
| - | ----------------- | --------------------------------------------------------------------------------------- | -------------------- |
| ① | 是否立项、版本归属         | **批准，作为 v3.2.0 独立里程碑**（不做 v3.1.x 小版本）                                                   | 无排期，v3.2.0 主线空转      |
| ② | 首发范围              | **只读闭环（Phase 0–2）+ 受控写操作：重命名 / 目录归整 + 撤销（Phase 3）**；`dedupe` / `tag-write` 原定后置，已于 **v3.2.1 补丁批次**补齐（源码已落、未发版）；LLM 建议、MCP 后置 | 范围蔓延，Phase 3 误写风险变大  |
| ③ | 产品红线              | 认可「默认只读、写操作必须 plan → apply --confirm、全程可撤销、不提供删除命令」                                     | 安全约束进不了验收            |
| ④ | 计划书 § 十三 的 7 项待拍板 | 按本文 §8 的默认建议执行（都是可逆决定）                                                                  | 开工前仍要逐项确认，卡住 Phase 0 |

**按默认建议执行时的口径（评审不反对即生效）**：独立 console 程序 `SonicCheckCLI.exe`；同一个发布 zip 里附 `SonicCheckCLI/` 子目录；计划文件式存储、不动 `SCHEMA_VERSION=6`；建议层首期只做规则建议；写操作 v3.2.0 正式发布面为 rename /organize + undo，`dedupe` / `tag-write` 于 **v3.2.1 补丁批次**落地（源码已落、未发版；正式发布版本仍为 v3.2.0）；MCP 不进 v3.2.0。

**核对代码后新发现 3 个阻塞依赖（计划书没写，详见 §2.2）**：



1. 六态口径 `verdict_for / kind_of` 目前在 `widgets/` 下并依赖 PyQt6，而 CLI 被禁止 import widgets → 开工前要先抽成 `core/` 层 Qt-free 单一实现；

2. 计划书里的退出码 14「曲库被占用」没有现成实现 —— 代码里只有 SQLite `timeout=30` + WAL，**没有库级写锁或单实例锁** → 要列为 Phase 3 新实现项；

3. 安全模式开关 `settings/safe` 存在 QSettings（非便携在注册表、便携在 `settings.ini`），CLI 不能用 PyQt6 → 需无 Qt 读取方式（或显式参数覆盖）。



***

## 1. 背景与现状（事实）



| 事实                                                                                                                                                                                 | 来源                                                  |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| 当前正式版 **v3.1.0**（2026-12-24 发布）；`APP_VERSION=3.1.0`、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`                                                                                          | README.md、docs/handoff/INDEX.md                     |
| GUI 已覆盖：真假无损鉴定、声纹去重、标签写回 / 目录归整 / 歌单、回执中心与撤销、多库工作台、AI 辅助 6 项（**只建议不执行**）                                                                                                           | README.md                                           |
| 已有无头 CLI：`--scan`、`--export-manifest`、`--verify`、`--sentinel`（及 `--sentinel-dry-run`）；退出码 0 成功 / 2 参数错误 / 3 无音频 / 4 全部失败 / 5 校验不一致；`--threads 1..16`、`--seconds 5..120`（默认 8 / 30） | main.py                                             |
| 写操作已有「计划 → 预览 → 确认 → 执行」、journal 账本、批次 / 条目级撤销与回执、安全模式                                                                                                                             | docs/design/RECEIPTS.md、STATE\_LIBRARY.md、README.md |
| 曲库状态库为 `<曲库>/.soniccheck/library.db`；SQLite WAL + `timeout=30`；未检索到库级锁 / 单实例锁实现                                                                                                    | core/library\_db.py（代码核对）                           |
| 旧 CLI 输出是给人看的中文文本，不是稳定 JSON；计划书记载既有实测：`SonicCheck.exe` 为 `--windowed`，子进程重定向 stdout 容易为空                                                                                           | 计划书 § 一                                             |

**要解决的问题**：AI 助手（能读写文件、执行命令的代理）想替用户管理曲库时，没有可靠入口 ——GUI 点击自动化脆弱，人类可读文本不可解析。v3.0/v3.1 已经把 AI 能力做进 GUI（只建议不执行），但「AI 自己当操作者」这条路还断着。

**判断**：本期不加新判定能力，而是把已有能力（扫描 / 查询 / 报告 / 查重 / 回执 / 重命名 / 归整）做成机器可调用的接口，**复用**既有的安全体系（计划、确认、回执、撤销、安全模式），不另起一套写逻辑。



***

## 2. 需求里未明确的边界与依赖

### 2.1 未明确的边界（及默认建议）



| 编号   | 未明确的事                                                | 计划书现状                          | 本文档默认建议（评审不反对即生效）                                                                                            |
| ---- | ---------------------------------------------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| B-01 | 版本归属：v3.2.0 独立里程碑还是 v3.1.x 小版本                       | 待拍板                            | **v3.2.0 独立里程碑**                                                                                             |
| B-02 | 入口形态：独立 `SonicCheckCLI.exe` 还是 `SonicCheck.exe ai …` | 待拍板（倾向独立）                      | **独立 console 程序&#x20;**`SonicCheckCLI.exe`；旧 `SonicCheck.exe` 与旧参数原样保留                                       |
| B-03 | 发布形态：两个 zip 还是同一 zip 附目录 | 待拍板（A/B 两案） | **同一 zip 附** `SonicCheckCLI/` **子目录**（解压即用、发布资产不翻倍）。初始门槛：zip 增量 ≤ 100MB；超出或打包不稳则退回两个 zip（门槛可按实测调整）；BL-028 已按 B-16 拍板（CLI 不带 ffmpeg，门槛不变） |
| B-04 | 计划存储：文件式还是入库升 schema 7                               | 待拍板（倾向文件式）                     | **文件式** `<曲库>/.soniccheck/ai/plans/<plan_id>.json`（带 TTL 与指纹），不动 `SCHEMA_VERSION=6`                          |
| B-05 | 建议层：首期只做规则还是同期接 LLM                                  | 待拍板（倾向规则先行）                    | **首期只做规则建议**（带 `rule_id / evidence / source`）；LLM 建议后置、默认关闭。**v3.4.0 BL-006 落地**：规则建议保持确定性主结果；可选 LLM 建议层默认关闭（不读配置 / 凭据、不联网），仅同时给 `--llm` 与 `--allow-network` 才启用，结果隔离在 `llm_advisory`，不改规则 / 判定 / 评分 |
| B-06 | 写操作首期范围：只 rename/organize 还是含 dedupe/tag-write       | 待拍板（倾向 rename/organize + undo） | **v3.2.0 正式发布面：rename / organize + undo**；`dedupe` / `tag-write` 已于 **v3.2.1 补丁批次**落地（源码已落、未发版；`capabilities` 四子命令全部可用、`planned_subcommands={}`） |
| B-07 | MCP 适配是否进 v3.2.0                                     | 待拍板                            | **不进**；CLI 稳定后再评估                                                                                            |
| B-08 | 未扫描目录调用 `query / duplicates / report / advise` 的行为   | 未定义                            | **不隐式触发扫描**：返回空结果 + `warnings`（提示先 `scan`），退出码 0。若评审要更严格，可改独立错误码                                             |
| B-09 | `scan` 中途取消（Ctrl+C）的语义 | 未定义 | 已完成条目照常落库；stdout 输出 `ok:false` + `error.code="E_INTERRUPTED"`；退出码 **130**（2026-12-27 拍板，见 EX-15）；未完成行按「已取消」处理 |
| B-10 | `apply` 执行中途单条失败的语义                                  | 只写了条件不满足时不得部分执行                | 前置校验失败 = 零写入；执行中途单条失败沿用现有 journal 批次如实记账、可撤销，**不承诺整体回滚**；返回 `fail` 列表与跳过原因                                   |
| B-11 | 错误对象是否给「能不能重试」信号                                     | 未定义                            | 建议 `error` 增加 `retryable` 布尔（AI 据此决定重试 / 换参数 / 停手）                                                           |
| B-12 | 输出语言                                                 | `message` 可本地化，AI 依据 `code`    | JSON 字段名固定英文，`message` 中文；AI 判断只看 `code` 与 `details`                                                         |
| B-13 | 平台范围                                                 | 未写                             | 仅 **Windows 10/11 x64**（与 GUI 一致）；不承诺 Linux /macOS                                                           |
| B-14 | 旧 CLI 兼容期限                                           | 只说保留                           | v3.x 内只增不删；移除须另起版本并在发布说明声明                                                                                   |
| B-15 | 用户文档谁负责告诉 AI 怎么用                                     | Phase 4 提「发布文档」                | 列为 Phase 4 验收：README + `使用说明.txt` 补 AI CLI 用法、示例与退出码表                                                        |
| B-16 | CLI 冻结产物是否自带 ffmpeg / ffprobe（BL-028） | 计划书 §9.3 原写「资源仍包含 `resources/ffmpeg/`」 | **CLI 不带 ffmpeg**（2026-12-27 拍板）：改为定位同 zip 内 GUI 的 `_internal/resources/ffmpeg/`（候选 `<CLI 目录>/../_internal/resources/ffmpeg/<exe>` 与 `<CLI 目录>/../SonicCheck/_internal/resources/ffmpeg/<exe>`）或系统 PATH / 既有兜底目录；产物 364MB → 约 50MB，满足 B-03 门槛。缺失时 `doctor` 报 `missing` + hint、`scan` 抛 `E_FFMPEG_MISSING`（退出码 13）；`使用说明.txt` 写明依赖 |

### 2.2 依赖（开工前必须先成立）



| 编号     | 依赖                        | 现状（代码 / 文档核对）                                                                                                                                                        | 用到哪一步                                        | 解锁条件                                                                                           |
| ------ | ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| DEP-01 | **六态 Qt-free 单一实现**       | **已落地（2026-12-27，BL-001）**：单一实现在 `core/verdicts.py`（Qt-free，只 import `enum` + `models.result_item` 状态常量），含机器键 `verdict_key / verdict_counts`；`widgets/result_model.py`、`widgets/result_style.py` 改为再导出，GUI 导入路径与文案不变。原现状：`verdict_for` 在 `widgets/result_style.py`，`kind_of / StatusKind` 在 `widgets/result_model.py`；两文件均 import PyQt6 / 依赖 `widgets.theme`（`theme/palette.py` import PyQt6） | Phase 1 `scan / query / report` 的六态字段与「同源」验收 | 把六态分类抽到 `core/` 层单一实现，GUI `verdict_for` 改为薄封装；现有六态断言（`tests/test_theme_review_fixes.py` 等）保持通过 |
| DEP-02 | **Qt-free 写操作服务层**        | `core/` 已有 `renamer / tag_writer / organizer / journal / receipts` 等底层；但写操作编排、安全模式分支与预览确认主要在 `app_controllers.py`（FileOpsController）                                 | Phase 3 `plan / apply / undo`                | 先核对哪些编排可直接调用、哪些要抽服务；GUI 与 CLI 共用同一服务，不复制写逻辑                                                    |
| DEP-03 | **曲库写锁（新实现）**             | 代码核对：无库级锁 / 单实例锁；`core/library_db.py` 仅 `sqlite3.connect(timeout=30)` + WAL                                                                                          | Phase 3 `apply / undo` 并发保护、退出码 14           | Phase 3 新增锁文件实现 + 并发测试（AC-P3-6）                                                                |
| DEP-04 | **无 Qt 读取安全模式 / 便携设置**    | `main_window._initial_settings`：便携读 `<曲库>/.soniccheck/config/settings.ini`（QSettings IniFormat），非便携 `QSettings()`（注册表）；键为 `settings/safe`                            | Phase 3 安全模式遵循                               | 给出无 Qt 读取方式（INI /winreg），或加 `--safe-mode` 显式覆盖并在输出中声明；先实测注册表读取                                 |
| DEP-05 | 冻结 console 程序的 stdout 实测  | 计划书 § 四：现 `SonicCheck.exe` 为 `--windowed`，子进程捕获 stdout 易为空                                                                                                           | Phase 0 验收                                   | `SonicCheckCLI.spec`（console=True、onedir）+ `subprocess.run(capture_output=True)` 实测通过          |
| DEP-06 | 门禁基线                      | v3.1.0 全量 `tests/run_all.py` 48 个套件全绿；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 冻结；`python dev/audit_slots_dynamic.py` 动态巡检                                              | 每个阶段                                         | 不新增失败；新增测试进 `tests/run_all.py`；改动 GUI 接线必须跑动态巡检                                                |
| DEP-07 | scanner 已排除 `.soniccheck` | 事实（ONBOARDING：scanner 排除 `_待清除` / `_安全输出` / `.soniccheck`）                                                                                                           | 计划文件落 `.soniccheck/ai/plans/` 不被当音频枚举        | 无需动作，验收时顺带断言                                                                                   |



***

## 3. 用户、场景与非目标

### 3.1 角色



| 角色                | 是谁                                                      | 在本功能里要什么                    | 要保护什么                   |
| ----------------- | ------------------------------------------------------- | --------------------------- | ----------------------- |
| **主用户：AI 助手（代理）** | 代用户操作本地曲库的自动化代理                                         | 稳定结构化 JSON、明确退出码、能判断成败与是否重试 | ——                      |
| 委托人               | 会用 AI 助手的高级用户（SonicCheck 既有用户画像：Windows、本地曲库千～万级、在意假无损） | 让 AI 替自己跑扫描、出报告、做可撤销的整理     | 曲库文件与标签；对「AI 改了我的文件」零容忍 |
| 相邻对象              | ① 曲库音频原件与标签 ② 同一曲库上开着的 GUI 会话 ③ 既有脚本用户（旧 CLI 参数）        | 不被本功能破坏                     | 三者的现状都默认保留，不因新 CLI 改变行为 |
| 非目标用户             | 只点 GUI 的用户                                              | ——（GUI 不动，继续可用）             | ——                      |

### 3.2 非目标（本期不做 + 何时重新考虑）



| 不做                                | 为什么                              | 何时重新考虑          |
| --------------------------------- | -------------------------------- | --------------- |
| GUI 点击自动化                         | 脆弱、不可审计                          | 不做（架构路线）        |
| 改判定算法 / `core/analyzer.py` / 六态定义 | 口径冻结（DEC-001），`ENGINE_VERSION=1` | 另立引擎版本里程碑       |
| 文件删除命令                            | 文件安全红线：删除一律走隔离区、人工确认             | 不做              |
| 跳过确认的写操作                          | 误改用户文件不可逆                        | 不做              |
| 云同步 / 多用户 / 账号 / 遥测               | 纯本地工具定位与隐私边界                     | 不做              |
| 强制依赖 LLM                          | 要离线可用、不产生预算与隐私问题                 | 用户明确要求且单独评审     |
| 把整个 GUI 工作台搬进 CLI                 | 范围失控                             | 只读查询稳定后按需追加     |
| MCP 适配层                           | 先把 CLI 契约做稳                      | CLI 稳定后评估（B-07） |



***

## 4. 用户故事

> 优先级：P0 = v3.2.0 必须有；P1 = v3.2.0 应当有；P2 = 后置。



| 编号    | 用户故事                                                                      | 优先级 | 对应命令                                                              | 阶段      |
| ----- | ------------------------------------------------------------------------- | --- | ----------------------------------------------------------------- | ------- |
| US-01 | 作为 AI 助手，我想在调用前查到版本、可用命令与参数范围，以便按 schema 正确构造调用                           | P0  | `capabilities`、`version`                                          | Phase 0 |
| US-02 | 作为 AI 助手，我想在正式调用前确认 ffmpeg/ffprobe、状态库、权限与磁盘可用，以便环境不满足时能给出明确原因            | P0  | `doctor --dir`                                                    | Phase 0 |
| US-03 | 作为 AI 助手，我想对一个曲库目录扫描并拿到六态计数 + 逐行结果（JSON 或 JSONL 事件流），不打开窗口；结果与 GUI / 核心一致 | P0  | `scan`                                                            | Phase 1 |
| US-04 | 作为 AI 助手，我想按六态 / 评分 / 标记 / 关键词筛选、排序、分页查询已扫描结果                             | P0  | `query`                                                           | Phase 1 |
| US-05 | 作为 AI 助手，我想生成确定性报告（JSON / Markdown，可选 HTML）供阅读或存档                         | P0  | `report`                                                          | Phase 1 |
| US-06 | 作为 AI 助手，我想只读查看重复组与证据，不移动任何文件                                             | P1  | `duplicates`                                                      | Phase 2 |
| US-07 | 作为 AI 助手，我想查看历史批次回执，判断某批次能不能撤销                                            | P1  | `receipts`                                                        | Phase 2 |
| US-08 | 作为 AI 助手，我想拿到带证据的规则建议（先处理哪些），建议不改变判定、不碰文件                                 | P1  | `advise`                                                          | Phase 2 |
| US-09 | 作为 AI 助手，我想为改名 / 目录归整生成计划（`plan_id`、影响文件清单、前后值、风险），这一步不碰业务文件              | P1  | `plan rename <dir>` / `plan organize <dir>`、`plans <dir>`、`show-plan <dir> <plan_id>`、`cancel-plan <dir> <plan_id>` | Phase 3 |
| US-10 | 作为 AI 助手，我想带 `--confirm` 执行计划，拿到 `batch_id`、变更数、回执位置与撤销命令                 | P1  | `apply <dir> <plan_id> --confirm`（可选 `--expect-digest <sha256>`、`--safe-mode auto\|on\|off`） | Phase 3 |
| US-11 | 作为 AI 助手（或委托人），我想先 `--dry-run` 预览、再对已执行批次执行撤销（`--confirm`，可 `--entry <source>:<id>` 条目级）；冲突项被跳过并说明原因，不静默                               | P1  | `undo <dir> <batch_id> --dry-run \| --confirm`                    | Phase 3 |
| US-12 | 作为既有脚本用户，我要 `--scan` / `--verify` / `--sentinel` 等旧参数的行为与退出码不变            | P0  | 旧参数                                                               | 全程      |
| US-13 | 作为委托人（横切），我要确认：只读命令不改任何文件、缺 `--confirm` 零写入、计划过期或文件变化时拒绝执行                | P0  | 全部                                                                | 全程      |



***

## 5. 核心流程



```
AI 助手（或用户）
   │  1) capabilities / version / doctor ── 先看能做什么、环境行不行
   ▼
[只读]  scan → query / report / duplicates / receipts / advise      ← 不改任何文件
   │
   │  2) plan rename|organize <dir> ──► plan_id（不写业务文件）
   │                                  │ 过期 / 取消 / 文件变化 → 拒绝（退出码 10 / 12）
   ▼                                  ▼
3) apply <dir> <plan_id> --confirm ──► 校验全部通过 → 执行 + journal 批次
   │  缺 --confirm → 11（零写入）        → 返回 batch_id + 回执 + 撤销命令
   │  库被占用 → 14
   ▼
4) undo <dir> <batch_id> --confirm ──► 恢复成功 / 冲突跳过并说明
   （先 undo <dir> <batch_id> --dry-run 只读预览，不加锁）
```

### F-1 只读闭环（AI 日常主路径）



| 步骤 | 动作                                                 | 输入                                                                                        | 系统行为                                       | 用户（AI）可见结果                                                  |
| -- | -------------------------------------------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------ | ----------------------------------------------------------- |
| 1  | `capabilities`、`version`                           | 无                                                                                         | 返回命令、参数范围、输出 schema 版本与四个版本号               | 一个 JSON envelope                                            |
| 2  | `doctor --dir <曲库>`（可选）                            | 曲库路径                                                                                      | 检查 ffmpeg/ffprobe、状态库、权限、磁盘、锁状态；**不写业务数据** | 各项可用性结论                                                     |
| 3  | `scan <曲库>`                                        | 曲库路径 + `--threads` / `--seconds` / `--fresh` / `--format json\|jsonl` / `--out`           | 复用缓存与 GUI 同源扫描；写缓存到状态库（非业务文件）              | `verdict_counts` + `rows`；jsonl 时逐行事件、末行 `result` 或 `error` |
| 4  | `query <曲库> …`                                     | `--verdict` `--verdict-group true_side\|fake_side` `--min-score` `--max-score` `--mark` `--search` `--sort` `--limit` `--offset` | 只读查已扫描结果（`--verdict` 六态精确；`--verdict-group` 两侧聚合，二者互斥） | 过滤后的行 + 分页信息                                                |
| 5  | `report <曲库> --format json\|md\|html --out <path>` | 曲库路径                                                                                      | 生成确定性报告                                    | 报告文件绝对路径 + 大小                                               |
| 6  | `advise` / `duplicates`（可选）                        | 曲库路径                                                                                      | 规则建议 / 重复组证据，只读                            | `advisory[]` / 重复组列表                                        |

**不变量**：F-1 全程不改用户音频文件、标签与目录结构。

### F-2 受控写操作闭环（核心，AI 不得跳过任何一步）



| 步骤 | 动作                                                           | 系统行为                                                                                  | 用户（AI）可见结果                                               |
| -- | ------------------------------------------------------------ | ------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| 1  | `plan rename\|organize\|dedupe\|tag-write <曲库> …`（范围 `--verdict` / `--verdict-group true_side\|fake_side` / `--rel-path` / `--search`，`--ttl-minutes 5..10080` 默认 1440；不提供 `--select` / `--out`；`--verdict-group` 仅 rename / organize / dedupe，且与 `--verdict` 互斥 → `E_BAD_ARGS`；`dedupe` / `tag-write` 于 v3.2.1 补丁批次落地、源码已落未发版，v3.2.0 正式包内仍为 `E_NOT_IMPLEMENTED` 退出码 2） | 生成 `plan_id`、影响文件清单、每个文件前后值、风险项、`safe_mode` 状态、文件指纹（mtime + size，必要时 hash）；**只写计划文件** `<曲库>/.soniccheck/ai/plans/<plan_id>.json`，不写业务文件、不写状态库 | 计划摘要 JSON + `plan_id`（空计划 `plan_id:null`、不落盘、exit 0）                                    |
| 2  | （AI 或人审阅）`show-plan <dir> <plan_id>`；不同意 → `cancel-plan <dir> <plan_id>` | 只读展示全量（终态 / 过期计划照常 exit 0 + warning） / 取消：写 `state=cancelled` 并**保留计划文件**（不删除，`show-plan` 仍可查；不碰业务文件）                                                                 | 影响清单 / 取消结果                                              |
| 3  | `apply <dir> <plan_id> --confirm`（可选 `--expect-digest <sha256>`、`--safe-mode auto\|on\|off`）                                  | 校验四件事：计划存在未过期未取消（否则 10）、`--confirm` 已传（缺 → `E_CONFIRM_REQUIRED` 11；`--expect-digest` 与计划摘要不符 → `E_CONFIRM_MISMATCH` 11）、所有目标文件指纹未变（冲突 → 12，计划置 `conflict`）、无冲突锁（`<dir>/.soniccheck/write.lock`，被占 → `E_LIB_LOCKED` 14）。全部通过 → 执行 → 写 journal 批次 + 整库 `.bak` → 计划置 `applied` | 成功：`batch_id`、变更数、回执位置、撤销命令；失败：`error.code` + 退出码（详见 §6） |
| 4  | `undo <dir> <batch_id> --dry-run`（只读预览）→ `undo <dir> <batch_id> --confirm`（执行，可 `--entry <source>:<id>` 条目级；`--dry-run` 与 `--confirm` 同给以预览为准） | 预览只读不加锁；执行复用 `core/receipts.py` 的撤销校验与执行，持同一把写锁；安全模式开启时执行被拒（12，`--safe-mode off` 放行、`--dry-run` 不受限） | `ok` / `fail` / `skipped` 数量与原因；整批撤销跳过明细给四类原因                          |

**硬规则**：任一前置校验不满足 → 返回 10 / 11 / 12 / 14 且**零写入**；不提供隐式执行，不接受「只传 plan_id 不带 `--confirm`」。

### F-3 计划生命周期

`created` → `applied`（成功）/ `expired`（超 TTL）/ `cancelled`（cancel-plan）/ `conflict`（apply 时指纹不一致被拒，计划作废需重新 `plan`）。



* 冲突后的计划不得复用（避免 AI 对已变化文件重复 apply）。

* 计划文件落在 `<曲库>/.soniccheck/ai/plans/`，不进入音频枚举（DEP-07）。

### F-4 撤销流程

`receipts <dir>` 查到 `batch_id` → `undo <dir> <batch_id> --dry-run`（只读预览：`will_undo[]` + `skipped[]`）→ `undo <dir> <batch_id> --confirm` → 逐条校验当前状态：可撤销的执行、不可撤销 / 已冲突的跳过并给原因 → 返回统计。`--entry <source>:<id>`（source ∈ `journal` / `decision`）可条目级撤销。



* 安全模式批次里「复制」类条目按既有记账为不可撤销（`reversible=0`），在 `apply` 返回与 `receipts` 中如实标注，不假装能撤销。

### F-5 旧入口兼容（保持不变）

`SonicCheck.exe --scan <dir> --out report.csv|html [--threads N] [--seconds N] [--fresh]`、`--export-manifest`、`--verify`、`--sentinel` 的行为与退出码 0/2/3/4/5 不变；新 AI 命令只走 `SonicCheckCLI.exe`。



***

## 6. 异常状态

**总则**：不允许「退出码 0 但结果为空 / 异常」；错误统一走 envelope（`ok:false` + `error.code / message / details`，建议 + `retryable`）；stdout 只能有 JSON（日志走 stderr 或 `--log-file`）。



| 编号    | 场景                      | 触发条件                                           | 用户（AI）看到什么                                                                          | 退出码                | 恢复路径                        |
| ----- | ----------------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------- | ------------------ | --------------------------- |
| EX-01 | 参数错误                    | 缺必填、数值越界、未知子命令                                 | `ok:false`，`E_BAD_ARGS` + `details` 指到参数                                            | 2                  | 按 `capabilities` 修正参数       |
| EX-02 | 目录中没有音频                 | `scan` 目标目录无支持音频                               | `E_NO_AUDIO`                                                                        | 3                  | 核对路径                        |
| EX-03 | 全部分析失败                  | 所有文件分析失败                                       | `E_ALL_FAILED` + 失败数                                                                | 4                  | 跑 `doctor` 查 ffmpeg / 权限    |
| EX-04 | 传输校验不一致                 | `verify` 发现差异                                  | 结构化差异列表                                                                             | 5                  | 重传或重新导出清单                   |
| EX-05 | 计划不存在 / 已过期 / 已取消       | `apply` / `show-plan` / `undo` 引用了无效 `plan_id` | `E_PLAN_NOT_FOUND` / `E_PLAN_EXPIRED` / `E_PLAN_CANCELLED`                          | 10                 | 重新 `plan`                   |
| EX-06 | 写操作缺 `--confirm` 或确认不匹配 | 写操作未传 `--confirm`；或 `apply --expect-digest` 与当前计划摘要不符 | `E_CONFIRM_REQUIRED`（缺 `--confirm`）/ `E_CONFIRM_MISMATCH`（`--expect-digest` 不符）；`--confirm` 是 flag、不取值 | 11                 | 补 `--confirm` / 核对 `plan_digest`（零写入）          |
| EX-07 | 状态冲突                    | 计划生成后目标文件变化 / 计划失效 / 曲库状态冲突                    | `E_STATE_CONFLICT` + 变化文件清单                                                         | 12                 | 零写入；重新 `plan`               |
| EX-08 | 路径 / 权限错误               | 目录不存在、不可写、`..` 逃逸                              | `E_PATH_*`                                                                          | 13                 | 修正路径；不重试同一参数                |
| EX-09 | 曲库被占用                   | 同一曲库正被 GUI / 另一 CLI 写入（锁文件 `<dir>/.soniccheck/write.lock`）                         | `E_LIB_LOCKED`（`retryable=true`，`details` 给 `lock_path` / `holder`）                                                                      | 14                 | 等待对方结束或换库；只读命令与 `undo --dry-run` 仍可执行          |
| EX-10 | 内部错误                    | 未预期异常                                          | stdout 仍是 `ok:false` + `E_INTERNAL`；stderr 给诊断                                      | 20                 | 带 stderr 日志反馈；不要盲目重试        |
| EX-11 | LLM 可选层不可用 / 预算超限 | 启用 LLM 但预检不可用（未配置 / 禁用 / OpenAI 缺 key / 非法 base_url / OpenAI + 锁定保险箱）或预算超限；已发请求后的运行期失败（超时 / 网络 / HTTP 3xx·4xx·5xx / 响应非法） | 预检 / 预算：`ok:false`、`data:null`，`E_LLM_UNAVAILABLE` / `E_LLM_BUDGET_EXCEEDED`（`retryable=false`，`details` 给 `reason_code` 与 `fallback.hint` 提示同时去掉两 flag）；运行期：`ok:true`，规则结果原样保留，`llm_advisory.status="fallback"`、`llm_advisory.error` 四键安全结构、`warnings[]` 显式回退，运行期错误码只挂子对象 | 预检 / 预算 **21**；运行期 **0** | 不影响只读命令；同时去掉 `--llm` 与 `--allow-network` 获取规则建议；Ollama + 锁定保险箱不阻断 |
| EX-12 | ffmpeg / ffprobe 缺失 | `doctor` 检查到不可用；`scan` 前置检查 | `doctor` 明确报不可用（**不抛错误码**，只 `checks[].ok=false` + `healthy=false`）；`scan` 结构化失败 `E_FFMPEG_MISSING`（`retryable=false`，`details` 给 `expected_paths` + `hint`） | **13**（环境类，2026-12-27 拍板） | 安装 / 放回 `resources/ffmpeg/`；或与 GUI 同包解压（B-16） |
| EX-13 | 曲库状态库损坏                 | 打开时发现损坏                                        | `doctor` 报告；只读命令触发既有损坏自愈（隔离重建 `.corrupt-<ts>`）并给 `warnings`（**待验证现有自愈在 CLI 路径的表现**） | 0（带 warning）       | 告知用户状态已重建、需重新扫描             |
| EX-14 | 未扫描目录调用只读查询类命令          | `query / duplicates / report / advise` 指向未扫描目录 | 空结果 + `warnings`（按 B-08 默认）                                                         | 0                  | 先 `scan`                    |
| EX-15 | `scan` 中途取消 | 用户 Ctrl+C | 已完成条目落库；`ok:false` + `E_INTERRUPTED`（按 B-09 默认）；`retryable=true`，`details` 给 `completed / total`；stdout 仍是完整单个 JSON，`--out` 原子写（临时文件 + rename） | **130**（2026-12-27 拍板） | 重新 `scan` 复用缓存 |
| EX-16 | `apply` 执行中途单条失败 | 前置校验通过后某条执行失败 | `ok:false` + `error.code="E_PARTIAL_FAILED"`；`data` 仍为 null（契约不变），fail 列表与 `batch_id` 放 `error.details`（`batch_id` / `total` / `applied` / `failed` / `failed_items`（前 N 条 + `truncated`）/ `undo_hint`）；`warnings` 给一句人话提示；batch 已入 journal（按 B-10 默认）；全部失败同样用 6（`applied=0`），不复用 4 | **6**（`E_PARTIAL_FAILED`，2026-12-27 拍板） | 看回执；需要时 `undo <batch_id>` |
| EX-17 | 安全模式开启时 `apply` / `undo`         | `settings/safe` 为开（或 `--safe-mode auto/on`）                             | 计划里 `safe_mode:true`；**`apply` 只对 rename 成立**：产物写安全输出目录 `<曲库父>/<曲库名>_安全输出`（保留相对子目录），源文件零改动，`reversible:false`、`journal_action="copy"`，返回中标注不可撤销条目。**`organize` 在安全模式下拒绝执行**（`E_STATE_CONFLICT` 12，`details.reason="safe_mode_blocks_organize"`，不生成 / 不执行）；**`undo` 执行被拒**（`E_STATE_CONFLICT` 12，`details.reason="safe_mode_blocks_undo"`；`--safe-mode off` 显式放行并记 `safe_mode_source="override"`，`--dry-run` 不受限） | 0（rename 复制完成）/ 12（organize 计划、undo 执行）                  | 正常完成，按提示处理产物；`--safe-mode off` 显式放行或关安全模式 |
| EX-18 | 路径含中文 / 空格 / 长路径        | 任意命令                                           | 正常工作                                                                                | 0                  | ——                          |
| EX-19 | stdout 被污染 / 被吞         | 第三方库往 stdout 打印；冻结版输出异常                        | 契约测试拦住；`--out` 写文件兜底                                                                | ——                 | 契约测试不通过即阻断发布                |
| EX-20 | `scan` 部分文件分析失败 | 目录里有音频，但只有部分文件分析失败（成功数 > 0） | `ok:false` + `E_PARTIAL_FAILED`；`data` 仍为 null，`error.details` 给 `summary{total,ok,failed}`、`verdict_counts`、`failed_items`（前 N 条 + `truncated`）与 `hint`；已完成条目已落库，可用 `query` / `report` 读结果 | **6**（2026-12-27 拍板，与 EX-16 同码） | 看 `failed_items` 原因（权限 / 坏文件）；修完重跑 `scan`，已成功条目复用缓存 |



***

## 7. 埋点指标与观测

**结论先行：本期不新增云端埋点，也不做任何上报。** SonicCheck 是纯本地离线工具，没有账号与遥测服务，隐私边界是产品红线（不输出凭据、不输出 API Key）；给本地 CLI 加「埋点」既没有承载，也没必要。本期用两类替代：

### 7.1 随命令输出自带的可观测字段（零新增成本）



| 字段                                                                    | 含义                | AI / 用户拿它做什么             |
| --------------------------------------------------------------------- | ----------------- | ------------------------ |
| `schema_version`、`meta.{app_version, engine_version, schema_version}` | 协议与引擎版本           | 判断输出是否可信、缓存是否需重算         |
| `meta.started_at`（ISO 8601 带时区）、`meta.duration_ms`                    | 每次调用耗时            | 判断是否超时 / 变慢              |
| `warnings[]`                                                          | 非致命提示（如未扫描、状态库重建） | 决定是否继续                   |
| `error.{code, message, details, retryable?}`                          | 结构化错误             | 依据 `code` 决定重试 / 改参 / 停手 |
| 退出码枚举（0/2/3/4/5/6/10–14/20/21/130）                                          | 进程级结果             | 脚本与 AI 分流                |
| `--format jsonl` 的 `started / progress / result` 事件                   | 长任务进度             | 进度展示与超时判断                |

### 7.2 验收型指标（自动化测试即采集，机器可验）



| 指标       | 口径                                                       | 采集方式              | 目标                    |
| -------- | -------------------------------------------------------- | ----------------- | --------------------- |
| 只读零写入率   | 只读命令执行前后，曲库内音频文件的 (size, mtime, sha256) 零变化              | 新增测试（Phase 1 / 2） | 100%                  |
| 写门禁拦截率   | 缺 `--confirm` / 过期计划 / 文件变化 / 锁冲突 → 零写入且退出码为 11/10/12/14 | 新增测试（Phase 3）     | 100% 命中拦截             |
| 六态同源一致率  | 同一测试库：CLI `scan` 的六态计数与 core / GUI 口径一致                  | 新增一致性测试           | 100% 一致               |
| 旧 CLI 回归 | `--scan / --verify / --sentinel` 行为与退出码不变                | 既有测试 + 新增回归       | 通过                    |
| 全量门禁     | `python tests/run_all.py`                                | 既有                | 全绿，exit 0（当前 61 套件） |
| 冻结版捕获成功率 | `SonicCheckCLI.exe …` 经 `subprocess` 捕获到合法 JSON          | 新增冒烟（Phase 0 / 4） | 通过                    |

### 7.3 发布后的观察（定性，不设数字承诺）



* 只看用户反馈（GitHub Issue / AtomGit / 直接反馈），**不采集遥测**。观察三件事：

1. 「AI 助手按文档跑不通 scan/query/report」类反馈 → 说明契约或文档问题，修文档 / 补示例；

2. 「误写 / 误改文件」类反馈 → **目标为 0**，出现一次即阻断，关闭写命令（隐藏 `apply`）只保留只读；

3. 旧 CLI 参数报错回归 → 目标 0。

* 若以后要做定量（如调用次数统计），需用户明确同意后做本地 opt-in 日志，另行评审；基线未知，不承诺提升幅度。



***

## 8. 待拍板（计划书 § 十三，附本文档建议）



| # | 问题      | 建议                                             | 理由                                                       |
| - | ------- | ---------------------------------------------- | -------------------------------------------------------- |
| 1 | 版本归属    | v3.2.0 独立里程碑                                   | v3.1.0 已发布收尾；改动跨新程序 + 打包 + 协议，独立版本可回退                    |
| 2 | CLI 名称  | 独立 `SonicCheckCLI.exe`（console）                | `--windowed` 的 `SonicCheck.exe` stdout 不可靠，独立 console 最稳 |
| 3 | 发布形态    | 同一 zip 附 `SonicCheckCLI/` 子目录（初始门槛：增量 ≤ 100MB） | 一个包解压即用；发布资产不翻倍；超门槛再退回两个 zip                             |
| 4 | 计划存储    | 文件式，不改 schema 6                                | 避免迁移风险与旧版打开新库的隔离重建问题                                     |
| 5 | 建议层范围   | 首期只做规则建议                                       | 离线可用，不引入预算 / 隐私 / 确认流程                                   |
| 6 | 写操作首期范围 | v3.2.0 正式面：rename / organize + undo；`dedupe` / `tag-write` 于 v3.2.1 补丁批次补齐（未发版） | 风险最小，复用既有 journal /receipts；`dedupe` / `tag-write` 已在 v3.2.1 落地（BL-005 闭环），不改判定口径         |
| 7 | MCP 适配  | CLI 稳定后评估                                      | 不同时做两层协议                                                 |



***

**2026-12-27 追加拍板（Q8~Q11，详见 [ROADMAP_v3.1.1-v3.2.0.md](ROADMAP_v3.1.1-v3.2.0.md) §4）**

- Q8：CLI 冻结产物**不带** ffmpeg / ffprobe（BL-028，见 §2.1 B-16）。
- Q9：EX-12 `E_FFMPEG_MISSING` 退出码 = **13**。
- Q10：EX-15 `E_INTERRUPTED` 退出码 = **130**。
- Q11：部分失败新增 `E_PARTIAL_FAILED` + 退出码 **6**（EX-16 / EX-20）。

## 9. 验收标准（可执行）

### 9.1 全局门禁（每阶段收尾必跑）



```
python tests/run_all.py            # 全量门禁全绿，exit 0（当前 61 套件）
python dev/audit_slots_dynamic.py  # 若改动 GUI 接线 / 六态封装必跑
```



* import 审计（新增 `tests/test_ai_cli_protocol.py` 静态断言）：`cli/` 不 import `PyQt6` / `widgets` / `main_window` / `app_controllers`。

* `ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变；不触碰 `core/analyzer.py` 判定 / 评分路径（未改则无需 `dev/compare_new_vs_legacy.py`）。

### 9.2 分阶段验收（给定 — 当 — 则）



| 编号      | 给定                       | 当                                                                                               | 则                                                                                            |
| ------- | ------------------------ | ----------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| AC-P0-1 | 源码环境                     | `python -m cli capabilities`                                                                    | stdout 是合法 JSON，`ok:true`，含全部命令、参数范围与 `cli_schema_version`；exit 0                            |
| AC-P0-2 | 源码环境                     | `python -m cli version`                                                                         | 返回 app\_version /engine\_version/schema\_version /cli\_schema\_version                       |
| AC-P0-3 | 临时库目录                    | `python -m cli doctor --dir <lib>`                                                              | 报告 ffmpeg/ffprobe、状态库、权限可用性；不写业务数据                                                           |
| AC-P0-4 | 冻结目录                     | `subprocess.run([r"...\SonicCheckCLI\SonicCheckCLI.exe", "capabilities"], capture_output=True)` | stdout 可完整解析为 JSON（非空），exit 0 —— 证明 console 打包 stdout 可靠                                     |
| AC-P1-1 | 含真 / 假 / 失败合成音频的临时库      | `scan <lib> --format json`                                                                      | `ok:true`；`verdict_counts` 与 core / GUI 六态一致；`rows` 含计划书约定的关键字段；源文件 (size, mtime, sha256) 不变 |
| AC-P1-2 | 同上                       | `scan <lib> --format jsonl`                                                                     | 每行一个 JSON；末行 `event` 为 `result` 或 `error`；stdout 无杂文本                                        |
| AC-P1-3 | 已扫描库                     | `query <lib> --verdict fake_lossless --limit 1`                                                 | 返回 ≤1 行且均为假无损（精确键 `fake_lossless`，不含 `lossy_transcode`）；`--offset` 翻页生效。**v3.3.0 BL-008 起**：单值 `fake_lossless` 仍是精确语义，两侧聚合改走 `--verdict-group true_side\|fake_side`（见 AC-BL008-1）                                                        |
| AC-P1-4 | 已扫描库                     | `report <lib> --format md --out <path>`                                                         | 文件生成；含范围、参数、六态计数、版本与证据来源；无日志污染                                                               |
| AC-P1-5 | 缺 ffmpeg 的环境             | `scan`                                                                                          | 结构化失败（EX-12），不是裸 traceback                                                                   |
| AC-P2-1 | 有重复组的库                   | `duplicates <lib>`                                                                              | 只读返回重复组与证据；文件哈希前后不变                                                                          |
| AC-P2-2 | 有历史批次的库                  | `receipts <lib>` / `--batch-id <id>`                                                            | 返回批次与可撤销状态                                                                                   |
| AC-P2-3 | 已扫描库                     | `advise <lib>`                                                                                  | 每条 advisory 带 `rule_id / evidence / source`；无证据时 `advisory` 为空数组、不编造。**v3.4.0 BL-006 起**：默认 `llm_advisory=null`、`policy.llm_enabled=false`；仅 `--llm` + `--allow-network` 同给才启用可选层，`llm_advisory` 独立隔离、不改 `advisory[]` / `summary` / `unverified[]` |
| AC-P3-1 | 有可改名文件的库                 | `plan rename <lib> --policy …`                                                                  | 返回 `plan_id`；计划文件在 `<lib>/.soniccheck/ai/plans/<plan_id>.json`；业务文件零改动                       |
| AC-P3-2 | 已生成计划                    | `apply <lib> <plan_id>`（不带 `--confirm`）                                                               | exit 11 / `E_CONFIRM_REQUIRED`；零写入                                                           |
| AC-P3-3 | 已生成计划后改了一个目标文件           | `apply <lib> <plan_id> --confirm`                                                                     | exit 12 / `E_STATE_CONFLICT`；零写入；计划置 `conflict` 失效，需重新 `plan`                                              |
| AC-P3-4 | 已生成计划且文件未变               | `apply <lib> <plan_id> --confirm`                                                                     | exit 0；返回 `batch_id`、变更数、回执位置、undo 命令；journal 有对应批次；文件已改名                                    |
| AC-P3-5 | 上一步成功                    | `undo <lib> <batch_id> --dry-run` 预览 → `undo <lib> <batch_id> --confirm`                                                                               | 预览只读（`will_undo[]` / `skipped[]`）；执行后文件恢复原名；返回 ok / skipped 统计与原因                                                                  |
| AC-P3-6 | 两个进程同时对同一库 `apply`       | ——                                                                                              | 一个成功，另一个 exit 14 / `E_LIB_LOCKED`；无数据损坏                                                      |
| AC-P3-7 | 安全模式开启的库                 | 重复 AC-P3-1 \~ P3-4（rename）；`plan organize` / `undo --confirm`                                              | 计划显示 `safe_mode:true`；rename 的 apply 产物写到 `<曲库父>/<曲库名>_安全输出`、源文件零改动、返回中标注不可撤销条目；organize 生成计划与 undo 执行被拒（exit 12）                                    |
| AC-P4-1 | 冻结包解压到含中文 + 空格的路径、任意 cwd | `scan / query / report / plan / apply / undo`                                                   | 均可用；退出码与 JSON 正确                                                                             |
| AC-P4-2 | 发布包                      | 检查 README 与 `使用说明.txt`                                                                          | 有 AI CLI 用法示例与退出码表；旧 `--scan` 说明仍在                                                           |
| AC-BL008-1 | 已扫描库（共享 golden fixture：六态 / 过渡态 / DRM / unknown / `24bit+截断` 优先级） | `query <lib> --verdict-group true_side` / `fake_side`；与 `--verdict` 同给 | 两组结果 = 对应六态键并集且互不相交，仅 `STATUS_DONE` 行，不含 `drm` / `error` / `unknown` / 过渡态；同给 → exit 2 / `E_BAD_ARGS`，`details` 固定 `param="--verdict-group"`、`conflict_with="--verdict"`；`plan` 同名参数（rename / organize / dedupe）同口径 |
| AC-BL008-2 | 已扫描库 | `report <lib>` / `report --out` JSON / `export --format json --out` | `build_report_doc()` 同一行集派生 `verdict_group_counts`（固定键 `true_side` / `fake_side`，`true_side = true_lossless + suspected_upscale`，`fake_side = fake_lossless + lossy_transcode`；error / drm / unknown / 过渡态不进两组）；report 任意格式 `envelope.data`、report `--out` JSON、export json `--out` 文件可见；md / html 正文与 export stdout data / csv / html 文件不含；旧 `verdict_counts` 键形与 extra / unknown 行为不变 |
| AC-BL008-3 | GUI 结果表 / 顶栏 / 导出范围 | 筛选「严格真无损」等 4 精确项 + 两侧聚合项；顶栏双卡；选择「严格真无损」导出 CSV / HTML | 表格第 4 列走共享排序；双卡可见标题为「严格真无损」/「假无损侧」，并有可见口径 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`（M-5）；导出范围严格 `verdict_matches_filter`——旧 `not is_fake` 的「仅真无损」混入的 DRM / error / 未完成行现被有意排除（M-1 行为修正，CSV / HTML 两类回归，发布说明登记） |
| AC-BL008-4 | 已扫描库 / GUI 已扫描且当前内存含 error 行 | `export <lib> --format csv --out <p>` 默认 / `--verdict-csv legacy` / `--verdict-csv six`；GUI 导出 CSV 对话框 | 默认与显式 `legacy` 逐字节等同旧 17 列 / 旧行集合（done + DRM）；`six` = 旧 17 列后依次追加 `verdict_key` / `verdict_label` / `verdict_group`（20 列，key 未知兜底 `unknown`、label 未知兜底「未知」，group 仅 `STATUS_DONE` 非空）；CLI six 行集 = done + DRM（无历史 error）；GUI 默认项「旧版兼容（旧列＋旧行集合）」，six 行集 = done + DRM + 当前内存 error（M-6） |
| AC-BL008-5 | 任意格式 | 非 CSV 格式显式传 `--verdict-csv legacy` 或 `--verdict-csv six`（含等号形式） | exit 2 / `E_BAD_ARGS`（`details.param="--verdict-csv"`）且不写文件；省略参数时非 CSV 照常忽略；`capabilities` 声明 `--verdict-csv` choices `legacy\|six` default `legacy` 与 `conventions.verdict_groups` |
| AC-BL008-6 | 已扫描库 | `export <lib> --format html` / GUI HTML 导出 | 旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row` 类、证据卡标题不变；新增 `<section id="verdict-six-summary" data-section="verdict-six">`（6 个 `li[data-verdict][data-count]` 固定序 + `六态合计 N（不含过渡态与 unknown）` + 过渡态计数），明细每行带 `data-verdict`（M-7）；CLI export stdout data 未新增字段 |
| AC-BL006-1 | 已扫描库 | `advise <lib>`（不带新 flag） | 零配置读取 / 零凭据解密 / trap 0 请求（spy 断言 `core.ai_config.load()` / `dpapi.decrypt()` 未调用）；`llm_advisory=null`、`policy.llm_enabled=false`；`advisory[]` / `summary` / `unverified[]` 与旧版数据一致；旧参数错误行为不变 |
| AC-BL006-2 | 合法目录 / 非法目录 | `advise <lib> --llm` / `--allow-network` / 两者；非法目录 + 单 flag | 合法目录单给任一 → exit 2 `E_BAD_ARGS`，`details` 对称（`param/requires/missing/network_sent/credentials_read`），且 `connect_readonly()` / `core.ai_config.load()` / `dpapi.decrypt()` 均未调用、0 网络；非法目录 → `E_PATH_*`（13）优先；两者同给才进入 LLM 流程；`capabilities` 声明两个 flag |
| AC-BL006-3 | 已扫描库，配置指向本地 mock | 递归白名单 + canary；mock 捕获业务载荷 / 原始 body / headers；双 trap 302 | 业务载荷与请求体只含聚合计数 + 静态规则目录，无 any canary（路径 / 文件名 / 歌名歌手标签 / 证据 / unverified）；OpenAI 仅请求头有预期 `Authorization`（仅首个已配置端点）；Ollama 无 `Authorization`；302 不跟随、B 端点 0 请求；`usage` 已白名单化 |
| AC-BL006-4 | 已扫描库 + mock 合法 / 边界回复 | `advise <lib> --llm --allow-network` | exit 0；`llm_advisory.schema="cli.advise.llm/1.0"`、`status="ok"`、`source="llm"`、`evidence_scope="aggregate_only"`、1~5 条 suggestions、`id=llm_001…`、`related_rule_ids` 仅来自出站 `rules[]` 中 `count>0` 的规则；`summary/title/detail/priority/confidence` 类型与截断符合契约；>5 条 / 0 条 / NaN / Infinity 按约定拒绝；`usage` 仅三键或 null；`advisory[]` 与无 LLM 时逐字段一致；不进入 `advisory[]`；不改判定 / 评分 / 文件 |
| AC-BL006-5 | 未配置 / 禁用 / 缺 key / 非法 URL / OpenAI + 锁定保险箱 / 预算超限 | `advise <lib> --llm --allow-network` | exit 21（`E_LLM_UNAVAILABLE` 或 `E_LLM_BUDGET_EXCEEDED`），`ok:false`、`data:null`、`retryable=false`、`details.reason_code` + `fallback.hint`（要求同时去掉两 flag）齐全；0 网络调用；Ollama + 锁定保险箱不在此失败集合（应成功且无 `Authorization`） |
| AC-BL006-6 | mock 超时 / 429 / 503 / 401 / 400 / 302 / 非法 JSON | `advise <lib> --llm --allow-network` | exit 0、`ok:true`；规则 `advisory[]` 与成功规则模式一致；`llm_advisory.status="fallback"`、`llm_advisory.error.code/reason_code/retryable` 正确（401/302 为 `E_LLM_UNAVAILABLE` false，超时 / 429 / 503 为 `E_LLM_TRANSIENT` true，解析失败为 `E_LLM_RESPONSE_INVALID` true）；`warnings` 显式回退；不触发进程 21；只请求 1 次 |
| AC-BL006-7 | mock 错误体含 key / 根路径；默认与 `--redact-paths` | `advise <lib> --llm --allow-network`（可配 `--out` / `--log-file`） | stdout / stderr / `--log-file` / `--out` / `llm_advisory` 无 key、无原始响应体；例行日志无 root 绝对路径；`--redact-paths` 时根路径替换 `<ROOT>`，`meta.out` 保留实际路径（唯一例外）；原始 `AIError` 不逃逸到未预期异常日志 |
| AC-BL006-8 | 源码 / 冻结包 / 全量测试 | `version`、`capabilities`、冻结包、全量测试 | `cli_schema_version="1.2"`；`advise.exit_codes` 含 21；error_codes 含 4 个 LLM 码（29 总数）+ `capabilities.conventions.llm_advise` 写明失败分层且运行期错误只在 `llm_advisory.error`；全量 `tests/run_all.py` 全绿、动态审计 60 入口、冻结测试通过（Step 3 重打后含 HTTP 500 canary）；`ENGINE_VERSION=1` / `SCHEMA_VERSION=6` 未变 |
| AC-BL006-9 | 健康库；损坏库两个相同副本（默认 vs LLM） | `advise <lib>` / `advise <lib> --llm --allow-network` | 健康库前后全部文件（含 `.soniccheck`）+ 配置目录字节 / mtime 不变（`--out` 除外）；损坏库 LLM 模式不产生默认模式之外的新增差异；LLM 层不新增任何写入；`capabilities.safety.llm_never_writes` 注明仅 LLM 层（既有损坏库自愈不在本批修改） |

### 9.3 异常验收



* EX-01 \~ EX-20 每条在 `tests/test_ai_cli_*` 至少一个断言：`error.code` + 退出码 +（涉及写操作时）零写入断言。

* 反向断言：成功路径不得返回非零退出码或 `ok:false`。



***

## 10. 风险（产品视角）



| 风险                  | 影响              | 缓解                                                    | 触发回退的条件                              |
| ------------------- | --------------- | ----------------------------------------------------- | ------------------------------------ |
| AI 误用写命令            | 误改名 / 误整理用户文件   | 默认只读；plan → apply `--confirm`；安全模式；可撤销                | 出现任何「误写」反馈 → 关闭写命令（隐藏 `apply`），只保留只读 |
| 写逻辑两套（CLI 与 GUI 分叉） | 同一曲库结果不一致       | 先抽 Qt-free 服务层（DEP-02）+ 同源一致性测试                       | 一致性测试不过 → 阻断发布                       |
| 冻结版 stdout 被吞       | AI 拿不到结果        | 独立 console exe（DEP-05）+ subprocess 验收 + `--out` 兜底    | AC-P0-4 不过 → 不进入 Phase 1             |
| 计划生成后文件变化           | 误改用户文件          | 指纹校验、不一致直接拒绝且零写入                                      | ——                                   |
| 并发写同一曲库             | 数据损坏            | 曲库写锁（DEP-03）+ exit 14                                 | ——                                   |
| 隐私泄漏（路径 / 凭据）       | 用户目录、API Key 外泄 | `--redact-paths`；禁输出凭据 / 保险箱内容；`doctor` 只报「已配置 / 不可用」 | ——                                   |
| LLM 建议被当成判定         | 用户误解结论          | 事实与建议分离；`advisory` 标 `source / evidence`；LLM 默认关闭     | ——                                   |



***

## 11. 附：依据与状态



| 类型          | 内容                                                                                                                                     | 依据                                                                                                                  |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| 事实          | v3.1.0 状态、版本号、48 套件；旧 CLI 参数与退出码；写操作已具备计划 / 确认 / 回执 / 撤销 / 安全模式                                                                        | README.md、main.py、docs/release/release\_notes\_v3.1.0.md、docs/design/RECEIPTS.md                                    |
| 事实          | 六态 `verdict_for / kind_of` 在 `widgets/` 且依赖 PyQt6；无库级锁（仅 SQLite timeout=30 + WAL）；`settings/safe` 走 QSettings（便携 settings.ini/ 非便携注册表） | 代码核对：widgets/result\_style.py、widgets/result\_model.py、widgets/theme/palette.py、core/library\_db.py、main\_window.py |
| 推断          | AI 助手通过 CLI 调用比 GUI 自动化更可靠、可审计；用户会接受「AI 只读 + 人确认写」的分工                                                                                  | 由计划书目标与产品定位推出，待真实使用验证                                                                                               |
| 产品决定 / 默认建议 | §0 的建议、§2.1 的 B-01 \~ B-16、§8 的 7 项建议与 Q8~Q11 追加拍板                                                                                                  | 本文档提出，评审可改                                                                                                          |
| 待验证         | 冻结 console 程序 stdout 稳定性；无 Qt 读注册表；状态库损坏时 CLI 只读路径的表现；安全模式设置在 CLI 下的读取与写入表现                                                            | 分别在 Phase 0 / Phase 3 的验收中实证                                                                                        |

### 变更记录



| 日期         | 版本   | 说明                                                                                                          |
| ---------- | ---- | ----------------------------------------------------------------------------------------------------------- |
| 2026-12-27 | v1.0 | 首版评审稿：基于 `docs/tasks/TASK_AI_CLI接口.md` 规划草案迭代，补未明确边界、依赖、用户故事、核心流程、异常状态、指标与可执行验收；并核对代码补了三处阻塞依赖（DEP-01/03/04） |
| 2026-12-27 | v1.1 | 拍板回写：EX-12 退出码定 13、EX-15 定 130、EX-16 定 6（`E_PARTIAL_FAILED`，fail 列表放 `error.details`）；新增 EX-20（`scan` 部分失败，同用 6）与 B-16（CLI 不带 ffmpeg，定位同包 GUI 的 ffmpeg 或 PATH）；§7.1 退出码枚举补 6 / 130；修正门禁基线 48 → 51 |
| 2026-12-27 | v1.2 | DEP-01 现状更新为已落地（BL-001）：六态单一实现 + 机器键在 `core/verdicts.py`，`widgets/result_model.py` / `widgets/result_style.py` 改再导出；Phase 1 的六态字段与「同源」验收改用 `verdict_key / verdict_counts`（口径见 `docs/design/VERDICT_STATES.md` §6）；门禁基线 51 → 52 |
| 2026-12-27 | v1.3 | 按 Phase 3 实施结果回写 7 处偏差（与 `docs/design/WRITE_SERVICE.md` §4 对齐）：① 写命令一律带 `<dir>`（US-09/10/11、§5 流程图、F-2、F-4、AC-P3-2~5）；② EX-17 安全模式只对 `apply` rename 成立，`organize` 与 `undo` 执行被拒（12）；③ `cancel-plan` 写 `cancelled` 并保留计划文件（不删除）；④ `--confirm` 为 flag，`E_CONFIRM_MISMATCH` 用于 `--expect-digest` 不符（EX-06）；⑤ `undo` 执行需 `--confirm`，另提供 `--dry-run` 只读预览与 `--entry` 条目级；⑥ 计划范围参数 `--verdict` / `--rel-path` / `--search` + `--ttl-minutes` 默认 1440，不提供 `--select` / `--out`；⑦ `plan dedupe` / `plan tag-write` 明确 `E_NOT_IMPLEMENTED`（2，BL-005 后置）。顺手：EX-09 补锁文件路径；门禁基线 51 → 61 |
| 2026-12-29 | v1.4 | 回写偏差 #7（v3.2.1 补丁批次）：`plan dedupe` / `plan tag-write` 已于 v3.2.1 落地（源码已落、未发版；正式发布版本仍为 v3.2.0），同步更新 §0 ②、B-06、F-2 步骤 1、§8 表第 6 行；`dedupe` 只把非保留项移入 `_待清除/`、可 undo，`tag-write` 走 `--edits-json` 逐文件字段映射，安全模式双拒（12） |
| 2027-01-01 | v1.5 | 回写 v3.3.0 BL-008（Step 1–3 已完成本地总验收，未提交 / 未推送 / 未发版）：新增 §9.2 `AC-BL008-1~6`（协议 1.1、`--verdict-group` 互斥、`verdict_group_counts` 可观察输出、GUI 严格真无损 M-1 / 双卡消歧 M-5、CSV `legacy\|six` schema M-6、HTML 旧卡保留 + 六态区 M-7）；F-1 `query` 与 F-2 步骤 1 范围参数补 `--verdict-group`；AC-P1-3 注明单值 `fake_lossless` 精确语义与聚合参数；门禁基线 64 套件 / 冻结 51 / 动态审计 60 入口；`APP_VERSION` 仍 3.2.2 |
| 2027-01-01 | v1.6 | 回写 v3.4.0 BL-006（Step 2 契约先行；协议 1.2）：B-05 注明可选 LLM 建议层默认关闭 / 双 flag / 独立 `llm_advisory`；EX-11 明确预检 / 预算退出 21 与运行期回退退出 0 的失败分层；AC-P2-3 补默认关闭与隔离语义；§9.2 新增 `AC-BL006-1~9`（默认零读取、双闸授权、出站隐私与禁重定向、成功隔离、预检失败、运行期回退、脱敏日志、协议 / 冻结门禁、只读相对基线）；`llm_advisory.schema="cli.advise.llm/1.0"` |