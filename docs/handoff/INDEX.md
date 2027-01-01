# 交接包（handoff）

> 这是什么：给**接手本项目开发的另一个 AI**（当前指定：MiniMax M3.1）的自包含交接材料。
> 目标：让接手方在**不依赖前任对话上下文**的前提下，能安全、高质量地继续开发。

## 一、怎么用

1. 把整个 `docs/` 目录带到新环境（`docs/handoff/` 是入口，其余是参考资料）；
2. 把 [启动指令.md](启动指令.md) 的内容**整段粘贴**给新模型作为第一条消息；
3. 新模型按 [M3.1_工作指导.md](M3.1_工作指导.md) 的「接手三步」开始。

## 二、文件清单与阅读顺序

| 顺序 | 文件 | 作用 | 必读 |
|---|---|---|---|
| 1 | [启动指令.md](启动指令.md) | 粘贴给模型的第一条消息 | —（是给模型的） |
| 2 | [M3.1_工作指导.md](M3.1_工作指导.md) | 怎么工作：红线、工作循环、何时停下来问 | ✅ |
| 3 | [项目开发指导.md](项目开发指导.md) | 本项目怎么开发：环境、分层、验证、排查 | ✅ |
| 4 | [任务书_批6.md](任务书_批6.md) | 批 6 任务简报（已并入 v2.4.0 发布）；权威任务书已归档 `../tasks/archive/TASK_批7_v2.4闭环版.md`、`../tasks/archive/TASK_批8_v2.5跨库版.md`（批 8 已随 v2.5.1 补档版发布） | 参考 |
| 5 | `../guide/ONBOARDING.md` | 项目全景与门禁（更完整版） | 推荐 |
| 6 | `../design/*.md` | 改代码前按需查的设计书（`MULTI_LIBRARY.md`、`TAG_ORGANIZE.md` / `SENTINEL.md` / `DRM_DETECT.md`；v3.1 as-built：`UI_SHELL.md` 单壳/主题/动作注册表、`VERDICT_STATES.md` 六态展示 vs 二态筛选/导出口径） | 按需 |
| 7 | [../tasks/BACKLOG.md](../tasks/BACKLOG.md) | 需求池 / 遗留总账（BL-001~BL-026，按 v3.2.0 前置/后置、v3.1.0 遗留、跨库标注、文档流程分组）；发版前对表 | 推荐 |

## 三、⚠️ 记忆文档不在 main 上（必须随交接单独提供）

`docs/INDEX.md` 与 `docs/project-memory/` 被 `.git/info/exclude` 排除，
**不在任何远端 main 分支上**（按 DEC-009 走 internal 非公开通道）。
而交接包与启动指令要求必读 `docs/project-memory/dev/pitfalls.md`（P-001~P-028）
与 `product/decisions.md`（决策依据）。

**交接时必须额外提供**（直接拷贝目录，不走 git）：

```
docs/INDEX.md
docs/project-memory/          ← 含 decisions / pitfalls / conventions / sessions
```

若只 clone main，新模型会**读不到这些文件**——启动指令里已写明「找不到就
停下来问」，不要让它瞎猜。

> 另注（2026-12-27 核对）：`internal` 分支上的记忆文档最新提交停在 2026-12-22（`297e4c2`，含 v2.6.0 与 v3.0.0 两次发版后状态、v3.0-0 拍板 DEC-025、v3.0-1 ～ v3.0-6 全部完成状态）；**v3.1.0 发版闭环尚未回写**（已登记 `../tasks/BACKLOG.md` BL-022）。
> 仓库根 `AGENTS.md` 同样只在 `internal` / 本地，不在任何远端 main 上。交接时 main 设计书与 internal 记忆文档需一并提供，两处不做自动同步。

## 四、与主文档体系的关系

- 本目录是**交接专用**，不重复维护内容：需要细节时一律指向 `docs/` 权威文档；
- 任务书的权威源是 `../tasks/archive/TASK_批8_v2.5跨库版.md`（批 8，已随 v2.5.1 补档版发布）、
  `../tasks/TASK_批9_v2.6回执版.md`（批 9，已随 v2.6.0 发布）、
  `../tasks/TASK_批10_v3.0工作台版.md`（批 10，已随 v3.0.0 发布）与
  `../tasks/archive/TASK_批7_v2.4闭环版.md`（批 7，已随 v2.4.0 发布）与
  `../tasks/archive/TASK_批6_v2.3多库与AI加餐.md`（批 6，已并入 v2.4.0 发布），
  本目录只放简报；批 5 → `../tasks/archive/TASK_批5_v2.2整理闭环.md`；
  批 4 → `../tasks/archive/TASK_批4_缺陷清理.md`；
  批 3 → `../tasks/archive/TASK_批3_传输闭环.md`；
- 设计书描述**当前代码事实**（截至 2026-12-24：v3.1.0 已发布；`APP_VERSION=3.1.0`、
  `SCHEMA_VERSION=6`、`ENGINE_VERSION=1`；当前最新已发布版本 v3.1.0 Modern Dark 改版，tag `v3.1.0` → `c24bdeb`）；
  代码变了以源码为准，文档可能滞后——**发现不一致时以代码为准，并顺手修文档**。
- v3.1 视觉/交互与发布事实见 `../release/release_notes_v3.1.0.md`；v3.0 新增设计书：`../design/WORKBENCH.md`、`../design/PORTABLE_VAULT.md`；基准报告 `../reviews/bench_cross_v3.0-5.md`；发布说明 `../release/release_notes_v3.0.0.md`（已发布定稿）。

## 四（续）、交接时的项目状态（2026-12-24）

| 项 | 状态 |
|---|---|
| 当前已发布版本 | **v3.2.0（AI 接入 CLI）**（2026-12-27，GitHub Release id `499497430` 已 Publish，`published_at 2026-12-27T11:57:10Z`，Latest/Immutable；tag `v3.2.0` → `3aebf91`，附注 tag 对象 `444d56b`；资产 `SonicCheck_v3.2.0_win64.zip`，209,517,983 bytes，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`，asset id `951995632`，API 核验 state=uploaded、大小/digest 一致；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip` HEAD 302 → HTTP 200、Content-Length 209517983、`application/octet-stream`；AtomGit 国内镜像 Release 与同名附件已上架，attach id `499677`，直链 HTTP 200、Content-Length 209517983、`application/zip`）；上一已发布 **v3.1.0（Modern Dark 改版）**（2026-12-24，GitHub Release id `494872861`，`published_at 2026-12-23T16:20:07Z`，tag `v3.1.0` → `c24bdeb`，附注 tag 对象 `3e3c2e5`；资产 185,892,439 bytes，SHA256 `F725DBE18AB50713F38AB046052FAE70401483E312786C11AECD7C2BAE5D327D`，asset id `929066694`；AtomGit attach id `479530`）；更早 v3.0.0（id `492893033`，asset id `921968513`，AtomGit attach id `473445`）、v2.6.0（id `492579653`）、v2.5.1（id `492402851`）；v2.5.0（id `492392184`，不可变发布漏传附件无 zip）保留历史（tag 不复用） |
| 主线版本 | **v3.1.0（已发布）**（`main_window.py` `APP_VERSION=3.1.0`；`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`、`core/analyzer.py` 零改动；`b14f8ac`（v3.0.0）→ Modern Dark 迭代 → 发版提交 `c24bdeb`（附注 tag `v3.1.0` 对象 `3e3c2e5`）；发布后文档同步提交见 `git log`） |
| 当前开发（v3.1.0） | **已发布收尾完成（当前无在办批次）**：Modern Dark 改版通过 P0–P3 本地验收、独立交叉审查、审查修复、发布前短复验与 100% 真机验收；发布前最终全量 `tests/run_all.py` 48 个套件通过、退出码 0；冻结包复验覆盖空目录、停止扫描显示 `已停止 (9/80)`、安全模式重命名预览、同路径替换清旧标记、双击本地播放；正式发版 zip `dist/SonicCheck_v3.1.0_win64.zip`（185,892,439 bytes）；任务书仅工作区本地文件（未入库）；下一版本 v3.2.0 AI 接入 CLI 计划草案见 `../tasks/TASK_AI_CLI接口.md` |
| 本版内容 | v3.1.0 Modern Dark 改版：PyQt6 Widgets + QSS 全套 Modern Dark 视觉换皮并合为单壳（左导航五项 + `QStackedWidget`）；`widgets/ui_kit/` 组件集、结果表 delegate、统计卡、只读 Inspector（详情/对比/结果/处置入口预填）；动作注册表 21 项、Ctrl+K 命令面板、快捷键帮助页；可撤销 Toast、加载/空/错误三态、设置页分组卡片、扫描设置弹层；旧内联样式清零；双击结果行/跨库查歌结果调用系统默认播放器（右键同入口，只读不改文件）；停止态显示 `已停止 (analyzed/total)`、安全模式重命名预览文案修正、同路径替换后清理失效文件级标记（`core/marks.py`）；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变；发布说明 `../release/release_notes_v3.1.0.md` |
| 推送状态 | **v3.2.0**：main `3aebf91` 与附注 tag `v3.2.0`（对象 `444d56b` → commit `3aebf91`）已推送 origin（华为云 CodeHub）/ GitHub 并核验 `ls-remote`；AtomGit Pull 镜像已手动同步（`main` `3aebf91`、tag `v3.2.0` → `444d56b` → commit `3aebf91`）；回填文档提交 `cebd7b8` / `73f6941` 已推送 origin / GitHub；AtomGit 第二次 Pull 同步一度被平台限流，2026-12-27 23:57 手动「立即同步」成功——AtomGit `main` = `73f6941`，本地 / origin / github / atomgit 四端一致（本次收口提交推送后需再点一次「立即同步」）；gitee 弃用不推；发版动作已获用户明确批准。上一版 v3.1.0：main `c24bdeb` 与 tag `v3.1.0` 已推送 origin / GitHub，AtomGit 同步到 `c24bdeb` |
| GitHub Release（v3.1.0） | ✅ 已发布（id `494872861`，2026-12-23T16:20:07Z，Latest，Immutable；名称 `SonicCheck v3.1.0 —— Modern Dark 改版：全新单壳视觉与本地播放`；资产 `SonicCheck_v3.1.0_win64.zip` 185,892,439 bytes、SHA256 `F725DBE18AB50713F38AB046052FAE70401483E312786C11AECD7C2BAE5D327D`，asset id `929066694`，API 核验 state=uploaded、digest 一致，直链 HEAD HTTP 200、Content-Length 一致）；上一版 v3.0.0 id `492893033`；v3.0.0 及更早 Release 记录保留；本次通过临时 GitHub CLI OAuth 设备流上传附件并发布，发布后已撤销授权并验证旧令牌 401 |
| 国内镜像（AtomGit） | ✅ 仓库 `https://atomgit.com/probe427/SonicCheck`（同 `gitcode.com/probe427/SonicCheck`；公开；GitHub → AtomGit Pull 镜像）；v3.1.0 已手动触发同步（2026-12-24 00:26:08 +08）：`git ls-remote` main `c24bdeb`、tag `v3.1.0` → 附注 tag `3e3c2e5`（commit `c24bdeb`）；OpenAPI 创建并发布 v3.1.0 Release（`release_status=latest`，target `c24bdeb`，正文同 GitHub 发布说明）；已上传 `SonicCheck_v3.1.0_win64.zip`（attach id `479530`，185,892,439 bytes，type=attach，digest `sha256:f725dbe1…327d`），直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.1.0/SonicCheck_v3.1.0_win64.zip` 实测 HTTP 200、Content-Length 185892439、application/zip；OpenAPI 临时令牌 `soniccheck-v310-release-temp` 用完已删（API 返回 401）；单附件上限 2GB，今后 Release 附件仍需每次手工上传 |
| Gitee 发行版 | **弃用，不再同步**（2026-12-21 DEC-020：国内镜像改为 AtomGit；gitee 远端与历史欠账保留不动） |
| 下一个任务 | v3.1.0 已发布并完成国内镜像附件上架；**当前在办为 v3.1.1 小修复（见下方「四（续二）」）**；下一主线 v3.2.0 AI 接入 CLI（`../tasks/TASK_AI_CLI接口.md` 计划书 + `../tasks/PRD_v3.2.0_AI接入CLI.md` 评审稿，Q4 已拍板立项）；配套现状设计书 `../design/UI_SHELL.md`、`../design/VERDICT_STATES.md` 与需求池 `../tasks/BACKLOG.md` 已补齐 |

## 四（续二）、v3.1.1 在办状态（2026-12-27，未提交、未发版）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.1.1 小修复：BL-026 便携模式入口（工作台健康卡）+ BL-009 主题对比度；计划与实施记录 `../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.2，Q1~Q7 已按推荐拍板） |
| 代码改动 | `widgets/health_panel.py`（`show_portable` 参数、`portable_toggled` 信号、`set_portable_state`、`#PortableStatus`）、`widgets/workbench_window.py`（转发 + 委托）、`app_controllers.py`（`_workbench_portable_toggled`：未选曲库提示 / 二次确认默认「否」 / 失败复位）、`widgets/theme/tokens.py`（`TEXT_MUTED #8A8FA1` + `BTN_PRIMARY_*` 六色）、`resources/theme/dark.qss.tpl`（`#StartButton` / `#btn_adopt` 改专用渐变、新增 `#PortableStatus`） |
| 测试 | 新增 `tests/test_portable_entry_v311.py`（21/21）；`tests/test_theme_p0.py` 硬编码期望更新 + §2b 防回退（101/101）；全量 `python tests/run_all.py` 49/49；`python dev/audit_slots_dynamic.py` 60 入口无异常 |
| 文档 | `../design/UI_SHELL.md`（§3 便携入口、§5 token 表、§边界与失败模式、§验证方式）、`../tasks/BACKLOG.md`（BL-009 / BL-026 标 `已闭环 @v3.1.1（代码已落，未发版）`、BL-025 已拍板入库）、`../guide/ONBOARDING.md`（便携入口现状、49 套件、在办批次）、本文件 |
| 未做 | `APP_VERSION` 仍是 `3.1.0`；未打包、未发版、未推送；`../release/release_notes_v3.1.1.md` 仅草稿，发版前需定稿；发版动作需用户另行批准 |
| 下一主线 | v3.2.0 AI 接入 CLI（Q4 已立项，按 PRD §0 默认建议）：Phase 0 协议骨架 + 冻结 console stdout 实测 ✅ → BL-001 / DEP-01 六态 Qt-free 抽取 ✅ → Phase 1–4（下一站 Phase 1） |

## 四（续三）、v3.2.0 Phase 0 状态（2026-12-27，代码已落、未发版）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 0（协议骨架）**；任务书 `../tasks/TASK_AI_CLI_实施.md`、as-built `../design/AI_CLI.md`、排序与门禁 `../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.3） |
| 代码改动 | **全部为新增文件，未改动任何已跟踪文件**：`cli/`（`__init__` / `__main__` / `app` / `args` / `protocol` / `errors` / `runtime` / `commands/capabilities.py` / `commands/doctor.py`）、`cli_main.py`、`SonicCheckCLI.spec` |
| 测试 | 新增 `tests/test_ai_cli_protocol.py`（128/128：import 审计、envelope、错误码 / 退出码、通道隔离、doctor 只读）、`tests/test_ai_cli_frozen.py`（18/18，AC-P0-4）；全量 `python tests/run_all.py` 51/51 |
| 验收 | AC-P0-1 `capabilities`、AC-P0-2 `version`、AC-P0-3 `doctor`（状态库目录快照前后一致）、**AC-P0-4 冻结 exe 从临时目录调用且 stdout 可完整解析** 全过；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动 |
| 产物 | `dist/SonicCheckCLI/SonicCheckCLI.exe`（4.7MB）+ `_internal/`，合计 364.0MB（ffmpeg / ffprobe 313.5MB）→ 超 PRD B-03 门槛，登记 BL-028；Q8 已拍板：CLI 不带 ffmpeg（Phase 1 落地） |
| 关键取舍 | 状态库 `immutable=1` 只读（实测 `mode=ro` 会补建 `-shm` / `-wal`，违反「不写盘」）；配置目录「不存在但父目录可写」记 `absent` 且 `ok=true`；`--format jsonl` 对非流式命令 `E_BAD_ARGS`；`--help` / `--version` 走 envelope；计划中命令 → `E_NOT_IMPLEMENTED`（退出码 2）并在 `capabilities.planned` 单列 |
| 文档 | `../design/AI_CLI.md`（新增）、`../tasks/TASK_AI_CLI_实施.md`（新增）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.3）、`../tasks/BACKLOG.md`（BL-027 / BL-028）、`../guide/ONBOARDING.md`（51 套件、CLI 入口） |
| 未做 | 未推送、未发版；`APP_VERSION` 仍是 `3.1.0`；Phase 1 未开工；Q8~Q11 已拍板但代码未落地（`E_FFMPEG_MISSING`=13、`E_INTERRUPTED`=130、`E_PARTIAL_FAILED`=6、ffmpeg 兄弟目录候选、spec 去 ffmpeg） |
| 已知偶发 | `tests/test_theme_p2d.py` 解释器退出阶段偶发 access violation（BL-027），门禁可能偶发不绿；与 CLI 无关（该套件不 import `cli/`） |
| 下一批 | Phase 1 `scan` / `query` / `report`（开工时一并落地 Q8~Q11 三处代码改动）；BL-001 / DEP-01 已完成，见下节 |

## 四（续四）、v3.2.0 BL-001 / DEP-01 状态（2026-12-27，代码已落、未发版）

| 项 | 状态 |
|---|---|
| 在办批次 | BL-001 / DEP-01：六态口径抽到 `core/` 的 Qt-free 单一实现（与 BL-008 合并设计、实施分开）；as-built `../design/VERDICT_STATES.md` |
| 代码改动 | 新增 `core/verdicts.py`（Qt-free：`StatusKind` / `kind_of` / `verdict_for` / `verdict_summary` / `verdict_note` / `tone_for_item` / `score_value` + 机器键 `verdict_key` / `verdict_counts` / `VERDICT_KEYS` / `TRANSITIONAL_KEYS`）；`widgets/result_model.py`、`widgets/result_style.py` 改为再导出（删本地实现；GUI 导入路径、文案、二态契约不变） |
| 测试 | 新增 `tests/test_verdicts_core.py`（63 项：Qt-free 导入、再导出 `is` 同源、11 分支矩阵、机器键与计数、评分 / 摘要边界）；全量 `python tests/run_all.py` 52/52；`python dev/audit_slots_dynamic.py` 60 入口无异常 |
| 不变量 | `ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；结果模型 `DisplayRole` / 排序筛选 / 导出范围仍是二态（BL-008 候选，未动） |
| 文档 | `../design/VERDICT_STATES.md`（as-built：§2 / §3 / §6 机器键 / 数据流 / 关键决策 / 边界 / 改动指引 / 验证方式）、`../tasks/BACKLOG.md`（BL-001 闭环、BL-008 备注）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.5）、`../tasks/PRD_v3.2.0_AI接入CLI.md`（v1.2，DEP-01 现状）、`../tasks/TASK_AI_CLI_实施.md`、`../guide/ONBOARDING.md`（代码地图 43 模块 / 52 套件）、本文件 |
| 未做 | 本阶段代码与文档待提交（需用户批准）；未推送、未发版；Phase 1 未开工；Q8~Q11 三处代码改动未落地 |
| 下一批 | Phase 1 `scan` / `query` / `report` + Q8~Q11（`cli/errors.py` 加 `E_PARTIAL_FAILED` + 退出码 6、`core/ffmpeg_locator.py` 追加兄弟 GUI 目录候选、`SonicCheckCLI.spec` 去 ffmpeg datas，重跑 AC-P0-4） |

## 四（续五）、v3.2.0 Phase 1 状态（2026-12-27，代码已落、未发版）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 Phase 1：只读 `scan` / `query` / `report` + Q8~Q11 全部落地；as-built `../design/AI_CLI.md`（Phase 0 + Phase 1 合订） |
| 代码改动 | 新增 `cli/library.py`（路径校验 / 只读状态库与自愈 / DRM 磁盘补齐并挂标记）、`cli/rows.py`（行口径转换与六态计数）、`cli/commands/scan.py`、`cli/commands/query.py`、`cli/commands/report.py`；重写 `cli/args.py`、`cli/app.py`；扩展 `cli/protocol.py`（`jsonl_line` / `write_text_atomic`）、`cli/errors.py`（`E_PARTIAL_FAILED`=6）、`cli/commands/capabilities.py`（六命令 + `writes_state_db` + `COMMAND_EXIT_CODES`）、`cli/commands/doctor.py`、`core/ffmpeg_locator.py`（`_sibling_gui_dirs()` + `candidate_paths()`）、`SonicCheckCLI.spec`（去掉 ffmpeg datas） |
| 行为要点 | `scan` 只读扫描 + 写状态库分析缓存（不改音频文件）；失败分级 3 `E_NO_AUDIO` / 4 `E_ALL_FAILED` / 6 `E_PARTIAL_FAILED` / 13 `E_FFMPEG_MISSING` / 130 `E_INTERRUPTED`（已完成条目已落库）；`scan --format jsonl` 事件流 `started → progress… → result|error`；`query` 过滤（六态 / 评分 / `--mark` / `--search`）/ 排序 / 分页 `next_offset`，未扫描库退出码 0 + warn、坏库只读自愈；`report` json/md/html 共用同一份 doc，md/html 必配 `--out`，原子写、**失败不写 `--out`** |
| 测试 | 新增 `tests/test_ai_cli_phase1.py`（174 项）；更新 `tests/test_ai_cli_protocol.py`（132 项：六命令、退出码 6/13/130、`--mark` choice）、`tests/test_ai_cli_frozen.py`（19 项：冻结包不带 ffmpeg / ffprobe）；全量 `python tests/run_all.py` **53/53**；`python dev/audit_slots_dynamic.py` 60 入口无异常 |
| 产物 | 重打包 `dist/SonicCheckCLI/` 合计 **50.6MB**（原 364.0MB，BL-028 关闭）；开发机通过兄弟目录 `dist/SonicCheck/_internal/resources/ffmpeg/` 命中 ffmpeg（`candidate_paths` 16 条） |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 无 Qt import（静态 + 运行时审计） |
| 文档 | `../design/AI_CLI.md`（重写为 Phase 0 + Phase 1 as-built）、`../tasks/TASK_AI_CLI_实施.md`（新增 Phase 1 节）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.6）、`../tasks/BACKLOG.md`（BL-028 闭环、Phase 1 增量注记）、`../guide/ONBOARDING.md`（53 套件 / 六命令 / 50.6MB）、本文件 |
| 未做 | 待本地提交（未推送、未发版）；`verify` / `sentinel` 批次待定（`PLANNED` 标 `1-2`）；BL-008 二态→六态契约迁移未动；BL-027 仍挂（`test_theme_p2d.py` 偶发退出崩溃） |
| 下一批 | Phase 2：`duplicates` / `receipts` / `advise`（纯规则，带 `rule_id` / `evidence` / `source`）+ `--redact-paths`；先拆正式任务书再开工 |

## 四（续六）、v3.2.0 Phase 2 状态（2026-12-27，代码已落、未发版）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 2（只读 `duplicates` / `receipts` / `advise` + `--redact-paths`）**；任务书 `../tasks/TASK_AI_CLI_Phase2.md`（含实施记录与验收结果）、as-built `../design/AI_CLI.md`（Phase 0+1+2 合订）、排序与门禁 `../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.7） |
| 代码改动 | 新增 `cli/dupdetect.py`（库内重复组只读发现，复用 `core.deduper.find_duplicate_groups`；声纹 / 哈希只用状态库已缓存且 stat 匹配的值，不现场采集）、`cli/commands/duplicates.py`、`cli/commands/receipts.py`、`cli/commands/advise.py`（7 条规则，`llm_advisory` 恒 null）；修改 `cli/args.py`（三命令 + 全局 `--redact-paths`，`IMPLEMENTED` 9、`PLANNED` 9）、`cli/errors.py`（`E_BATCH_NOT_FOUND`=10、退出码 10 含义扩写）、`cli/protocol.py`（`redact_paths` + 根路径变体）、`cli/library.py`（`fetch_dup_rows` / `fetch_duplicate_decisions` / `is_decided_state` / `count_batches` / `receipt_db` 只读挂接）、`cli/app.py`（注册三命令；`Context` 脱敏链路 + 自动登记 `data.root` + `_fail`/`emit_event` 脱敏）、`cli/commands/scan.py` / `report.py`（登记根、report 落盘前脱敏 `doc`）、`cli/commands/capabilities.py`（退出码、`conventions.state_db` / `redact_paths`） |
| 行为要点 | 全部只读（仅 `scan` 写状态库缓存）；`duplicates` 证据 `tag` / `filename_signature` / `content_signature` / `fingerprint` / `content_hash`，无证据组不输出，已决组默认隐藏（`--include-ignored` 显示）；`receipts` 列表含 `scan` 批次，明细给逐条 `undoable`，安全模式复制 `reversible=false`，批次不存在 `E_BATCH_NOT_FOUND`(10)；`advise` 规则排序 / 编号、insufficient 行进 `unverified[]` 不出低分建议；`--redact-paths` 覆盖 data / warnings / error.details / report 正文落盘 / scan jsonl 事件，`meta.out` 保留实际路径；EX-13 损坏库只读自愈、EX-14 未扫描库 exit 0 + warning |
| 测试 | 新增 `tests/test_ai_cli_phase2.py`（87 项）；更新 `tests/test_ai_cli_protocol.py`（135 项：九命令、新错误码、`--redact-paths`）、`tests/test_ai_cli_frozen.py`（25 项：三新命令冻结冒烟）；`tests/test_ai_cli_phase1.py` 未动（174/174）；全量 `python tests/run_all.py` **54/54**；`python dev/audit_slots_dynamic.py` 60 入口无异常 |
| 产物 | 重打包 `dist/SonicCheckCLI/` 合计 **51.1MB**（不带 ffmpeg / ffprobe） |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 无 Qt import（静态 + 运行时审计） |
| 文档 | `../design/AI_CLI.md`（标题 / 目录表 / 全局参数 / 命令面 / 三命令 data 节 / 错误码与退出码 / 数据流 / 关键决策 13–18 / 边界表 / 已知遗留 / 验证方式）、`../tasks/TASK_AI_CLI_Phase2.md`（状态改已完成 + 实施记录 + 验收结果）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.7）、`../tasks/BACKLOG.md`（Phase 2 增量注记）、`../guide/ONBOARDING.md`（54 套件 / 九命令 / 51.1MB / 代码地图）、本文件 |
| 未做 | 本地提交尚未执行（按约定代码 + 测试一个提交、文档一个提交；不推送、不发版）；`verify` / `sentinel` / `export` 仍 `PLANNED`（批次待定）；BL-008 二态→六态契约迁移未动；BL-027 仍挂；BL-022（internal 记忆回写）仍挂 |
| 下一批 | 待用户定：① Phase 3 受控写操作（`plan` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`，开工前先定 DEP-02 写操作抽取方案与 BL-002/003/004 落法）或 ② Phase 2 剩余的 `verify` / `sentinel` / `export`；另：v3.1.1 / v3.2.0 发版与推送均未获批准 |

## 四（续七）、v3.2.0 Phase 2B 状态（2026-12-27，代码已落、未发版）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 2B（只读余项 `verify` / `sentinel` / `export`）**；任务书 `../tasks/TASK_AI_CLI_Phase2B.md`（含实施记录与验收结果）、as-built `../design/AI_CLI.md`（Phase 0+1+2+2B 合订）、排序与门禁 `../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.8）；代码 + 测试已本地提交 `21eb8ae`，文档随本轮回写提交 |
| 代码改动 | 新增 `cli/commands/verify.py`（`read_manifest` + `verifier.verify` 只读比对；不一致 `E_VERIFY_MISMATCH` 5，详情同结构放 `error.details`、`--limit` 按类截断）、`cli/commands/sentinel.py`（默认 dry-run：`connect_readonly` + `receipt_db` 只读挂接传给 `run_sentinel`；`--write` 才写 `new_song` / `pending` marks 与 `.soniccheck/sentinel_snapshot.json`）、`cli/commands/export.py`（csv / html / md / json 到 `--out`，原子写、`meta.out` 三元组；html 走同目录临时文件中转）；修改 `cli/args.py`（`FORMAT_CHOICES["export"]`、`IMPLEMENTED` 12、`PLANNED` 6 全 Phase 3、三命令参数 / schema / briefs）、`cli/errors.py`（`E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13、退出码 3 含义扩写）、`cli/library.py`（`fetch_export_rows` 全列含 `spectrum`）、`cli/commands/report.py`（抽 `collect_report_rows`）、`cli/app.py`（注册三命令）、`cli/commands/capabilities.py`（退出码 `verify [0,2,5,13,20]` / `sentinel [0,2,13,20]` / `export [0,2,3,13,20]`、`writes_state_db` = `scan` / `sentinel`、conventions） |
| 行为要点 | 三命令均不改音频 / 标签 / 目录；`verify` 目标目录零修改、不建 `.soniccheck`，一致 exit 0（extra 仅提示 + warning）→ 不一致 exit 5；`sentinel` 默认只读零写入（dry-run 必须传只读挂接的 db，否则 `run_sentinel` 会自己 `open()` 写库），未扫描库 exit 0 + warning + 全列候选，`--write` 后二次 dry-run 归零；`export` 空库 / 未扫描 → 3 `E_NOTHING_TO_EXPORT` 且不写 / 不覆盖 `--out`，缺 `--out` → 2，父目录不存在 → 13；`--redact-paths` 覆盖 export 落盘正文（`meta.out` 保留实际路径）与失败时 details/warning（根登记提前到 `validate_root` 之后） |
| 测试 | 新增 `tests/test_ai_cli_phase2b.py`（86 项）；更新 `tests/test_ai_cli_protocol.py`（136 项：十二命令、phase 2 六命令、`planned` 只剩 Phase 3 六项、`E_NOT_IMPLEMENTED` 用例改用 `plan`、新错误码）、`tests/test_ai_cli_frozen.py`（29 项：十二命令 + verify 空清单 / sentinel dry-run / export 空库 3 冻结冒烟）；`tests/test_ai_cli_phase1.py`（174）与 `tests/test_ai_cli_phase2.py`（87）未动全过；全量 `python tests/run_all.py` **55/55**；`python dev/audit_slots_dynamic.py` 60 入口无异常 |
| 产物 | 重新 PyInstaller 打包 `dist/SonicCheckCLI/` 合计 **51.1MB**（不带 ffmpeg / ffprobe） |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 无 Qt import（静态 + 运行时审计） |
| 文档 | `../design/AI_CLI.md`（标题 / 目录表 / 全局参数 / 命令面 12 命令 / 三命令 data 节 / 错误码与退出码 / 数据流 / 关键决策 19–21 / 边界表 / 已知遗留 / 验证方式）、`../tasks/TASK_AI_CLI_Phase2B.md`（状态改已完成 + 实施记录 + 验收结果）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.8）、`../tasks/BACKLOG.md`（Phase 2B 增量注记）、`../guide/ONBOARDING.md`（55 套件 / 十二命令 / 51.1MB / 代码地图）、本文件 |
| 未做 | 文档提交随本轮回写执行（代码 + 测试 `21eb8ae` 已本地提交）；不推送、不发版；Phase 3 六写命令仍 `PLANNED`；BL-008 未动；BL-027 仍挂；BL-022（internal 记忆回写）仍挂；`docs/skill/`、`ui-design-runs/` 仍未入库 |
| 下一批 | Phase 3 受控写操作（`plan` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`）：开工前先定 DEP-02 写操作抽取方案与 BL-002/003/004 落法，拆正式任务书再动代码；推送 / v3.1.1 发版 / v3.2.0 发版均待用户批准 |

## 四（续八）、v3.2.0 Phase 3 前置状态（2026-12-27，设计与实测已落、代码未开工；**已被续九更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 3（受控写操作）前置**：设计书 `../design/WRITE_SERVICE.md` **v1.0 定稿**（DEP-02 / DEP-03 / DEP-04 合并）、任务书 `../tasks/TASK_AI_CLI_Phase3.md`（Step 0~6）、排序与门禁 `../tasks/ROADMAP_v3.1.1-v3.2.0.md`（v0.9）；本地提交 `bdfa73e`（两份文档）+ `3c6ebce`（拍板与 Step 0 实测回写），未推送 |
| 文档改动 | 新增 `../design/WRITE_SERVICE.md`（现状代码事实带行号、12 条决策 D-01~D-12、四个新 `core` 模块边界与签名、命令面与参数表、apply 零写入顺序、指纹冲突分类、与 PRD / 计划书 7 处偏差、补充验收 AC-P3-8~20、拍板记录、风险与回退）、`../tasks/TASK_AI_CLI_Phase3.md`（范围 12 项、明确不做、命令面与退出码矩阵、Step 0~6、AC、门禁命令、依赖表、实施记录 Step 0 已填 / 验收结果待填） |
| 拍板 | Q-01~Q-06 按推荐定稿：`cancel-plan` 标 `cancelled` 并保留文件；其余 GUI 写入口（去重 / 隔离 / 还原 / 歌单 / 解锁）同期不加锁、登记为已知边界（靠指纹 + TTL 兜底）；`undo` 执行需 `--confirm` 并提供 `--dry-run`；新增 `E_PLAN_INVALID`(13)；GUI 切到服务层作 Step 5 独立提交独立验收；计划 TTL 默认 1440 分钟 |
| Step 0 实测 | 只读探针（`%TEMP%`，可弃）：便携 INI = `[settings]` 段 + 键 `safe` / `marks\true` / `marks\fake` / `marks\position`（bool 存 `true`/`false`，`configparser` 可读）；注册表（一次性测试组织名，测完已删）`QSettings(ORG, APP)` → `HKCU\Software\<ORG>\<APP>`，`settings/safe` 是子键 `settings` 下的 **REG_SZ 字符串 `'true'`**，`settings/marks/*` 在子键 `settings\marks` 下，`winreg` 无 Qt 回读与 QSettings 一致。本机 `HKCU\Software\SonicCheck` 存在但为空、实际设置键 `HKCU\Software\SonicCheck\SonicCheck` 不存在 → 读取走「键不存在 → 默认值」，不是「读取失败」 |
| 代码改动 | **无**（本轮零代码改动；`core/settings_reader.py` / `wlock.py` / `plan_store.py` / `write_ops.py` 与 CLI 六个写命令都还不存在） |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 仍 12 命令、无 Qt import；门禁基线仍是 Phase 2B 收尾的 55/55 |
| 未做 | Step 1~6 全部未开工；与 PRD / 计划书的 7 处偏差待回写 PRD（US-09~US-11、EX-17、F-2、计划书 §5.4）；`../guide/ONBOARDING.md` 未提 Phase 3 前置（留到 Step 6 一并回写）；BL-002 / BL-003 / BL-004 仍是「待办」（设计已定稿、代码未开工）；BL-008 未动；BL-027 仍挂；BL-022 仍挂；`docs/skill/`、`ui-design-runs/` 仍未入库；不推送、不发版 |
| 下一批 | **Step 1**：`core/settings_reader.py` + `core/wlock.py` + `core/plan_store.py` 三个新模块 + `tests/test_settings_reader.py` / `test_wlock.py` / `test_plan_store.py`（全是新增文件、零回归面）；随后 Step 2 服务层、Step 3 CLI 接线、Step 4 验收与门禁、Step 5 GUI 切换（独立提交）、Step 6 文档回写；推送 / v3.1.1 发版 / v3.2.0 发版均待用户批准 |

## 四（续九）、v3.2.0 Phase 3 Step 1 状态（2026-12-27，三个 core 模块 + 三套单测已落地；**已被续十更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 3 Step 1**：写锁 / 计划存储 / 无 Qt 设置读取三个 `core` 模块；设计书 `../design/WRITE_SERVICE.md` 升 **v1.1**（Step 1 已实施）、任务书 `../tasks/TASK_AI_CLI_Phase3.md`（Step 0/1 已完成、Step 2 待开工） |
| 提交 | 代码 + 测试一个本地提交 `216cca6`（未推送、未发版）；文档指针与实施记录另行一个文档提交 |
| 代码改动 | **全部为新增文件，零既有文件改动**：`core/settings_reader.py`、`core/wlock.py`、`core/plan_store.py`、`tests/test_settings_reader.py`、`tests/test_wlock.py`、`tests/test_plan_store.py` |
| 交付要点 | `settings_reader`：四种来源 `portable-ini` / `registry` / `default` / `error`（`error` 时写命令必须拒绝执行），只读不写设置；`wlock`：`<root>/.soniccheck/write.lock` + `msvcrt.locking(LK_NBLCK)`，**锁区 `LOCK_OFFSET=65536` 落在 EOF 之外**、`probe_write_lock` 非破坏性、放锁后清空 holder、锁文件保留；`plan_store`：`<root>/.soniccheck/ai/plans/<plan_id>.json`、原子写、`cli.plan/1.0`、`plan_digest`（不含指纹字段）、TTL 5..10080（默认 1440）懒过期、状态机 `created→applied/cancelled/conflict`、终态保留、plan_id 正则防穿越、损坏文件以 `state="invalid"` 如实列出 |
| 三处实施偏离 | ① `probe_write_lock` 不取锁（否则 doctor 探测会把并发 `apply` 挤成 14）；② 低层抛类型化异常（`LockBusy` / `LockUnavailable` / `Plan*Error`，带 `.code` / `.details`），`WriteOpError` 统一包装留到 Step 2；③ 锁区移到 EOF 之外 —— 探针实测 Windows 字节范围锁是强制锁，锁第 0 字节会让别的句柄**读**该文件直接 `PermissionError` |
| 门禁 | `tests/test_settings_reader.py` 46/46、`tests/test_wlock.py` 32/32（含跨进程 `subprocess`）、`tests/test_plan_store.py` 81/81；`tests/run_all.py` **58/58 套件**（基线 55 + 新增 3）；`dev/audit_slots_dynamic.py` 60 入口无异常 |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 仍 12 命令、无 Qt import；三个新模块导入后 `sys.modules` 无 `PyQt6` / `widgets` |
| 未做 | Step 2~6 未开工（服务层 `core/write_ops.py`、CLI 六命令、验收套件、GUI 切换、文档收尾）；与 PRD / 计划书的 7 处偏差待回写 PRD；`../guide/ONBOARDING.md` 未提 Phase 3（留 Step 6）；BL-002 / BL-003 / BL-004 仍是「待办」（BL-003 / BL-004 的模块已落地、待服务层接线）；BL-008 未动；BL-027 仍挂；BL-022 仍挂；`docs/skill/`、`ui-design-runs/` 仍未入库；不推送、不发版 |
| 下一批 | **Step 2**：新增 `core/write_ops.py`（只做编排，文件动作仍调既有 `core` 原语；统一 `WriteOpError` 包装）+ `tests/test_write_ops_core.py`；随后 Step 3 CLI 接线、Step 4 验收与门禁、Step 5 GUI 切换（独立提交）、Step 6 文档回写；推送 / v3.1.1 发版 / v3.2.0 发版均待用户批准 |

## 四（续十）、v3.2.0 Phase 3 Step 2 状态（2026-12-27，写操作服务层 + 单测已落地；**已被续十一更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 3 Step 2**：写操作服务层；设计书 `../design/WRITE_SERVICE.md` 升 **v1.2**（Step 1 / Step 2 已实施，含 §10 实施记录与 §10.4 待拍板）、任务书 `../tasks/TASK_AI_CLI_Phase3.md`（Step 0/1/2 已完成、Step 3 待开工） |
| 提交 | 代码 + 测试一个本地提交 `9bbb78f`（未推送、未发版）；文档指针与实施记录另行一个文档提交 |
| 代码改动 | **全部为新增文件，零既有文件改动**：`core/write_ops.py`、`tests/test_write_ops_core.py` |
| 交付要点 | 服务层 Qt-free、不 import `cli/`、只做编排、异常统一 `WriteOpError`；入口 `plan_rename` / `plan_organize` / `create_plan` / `fingerprint_ops` / `verify_plan` / `apply_plan` / `run_apply` / `preview_undo` / `undo_batch` / `run_undo` / `readonly_db` / `safe_output_root` / `safe_map`；记账口径 rename 可逆、安全模式 `copy` 不可逆且原文件零改动、organize 记 `organize`；单条失败不中断 |
| 零写入保证 | 草稿阶段不建 `.soniccheck`、不碰业务文件；`run_apply` 前置任一失败都不 `begin_batch`、不建状态库、不碰业务文件（冲突时只写「计划置 `conflict`」这一处元数据） |
| 扩展与偏离 | ① 服务层补全流程入口 `run_apply` / `run_undo` / `create_plan` / `readonly_db`（CLI 只做参数解析与 envelope）；② `plan_*` 增加 `settings` / `safe_mode_override` 关键字；③ 设置读不到时显式 `--safe-mode on\|off` 放行；④ 安全模式拒绝执行 `undo`；⑤ 整批 `undo` 补齐跳过明细；⑥ 记账 / 收尾 `sqlite3.Error` 记 `notes` 不抛；⑦ 缺指纹按冲突处理 |
| **新增待拍板** | **Q-07** 安全模式下 `undo` 是否拒绝执行（现拒绝，`--safe-mode off` 放行）；**Q-08** 整批 `undo` 是否补齐「已撤销 / 原条目失败 / 不可逆」跳过明细（现已补，只影响 `skipped`，不改 `ok` / `failed`）——**已于 2026-12-27 按推荐拍板（保留），见续十一** |
| 门禁 | `tests/test_write_ops_core.py` **96/96**；`tests/run_all.py` **59 套件**（基线 58 + 新增 1；唯一失败为已知 BL-027 `test_theme_p2d.py` 解释器退出阶段偶发 access violation，单跑 22/22、断言全绿）；`dev/audit_slots_dynamic.py` 60 入口无异常 |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 仍 12 命令、无 Qt import；`core/write_ops.py` 经 AST 审计无 `cli` / `PySide*` / `PyQt*` 导入、无 Qt 符号 |
| 未做 | Step 3~6 未开工（CLI 六命令 + `COMMAND_SUBCOMMANDS` + 注册 `E_PLAN_INVALID`(13) + `capabilities` 写命令标记 + `doctor` 锁检查、验收套件、冻结包冒烟、GUI 切服务层、文档收尾）；与 PRD / 计划书的 7 处偏差待回写 PRD；`../guide/ONBOARDING.md` 未提 Phase 3（留 Step 6）；BL-002 / BL-003 / BL-004 仍标「待办」（服务层已落地、待 CLI 接线与 GUI 切换）；BL-008 未动；BL-027 仍挂；BL-022 仍挂；`docs/skill/`、`ui-design-runs/` 仍未入库；不推送、不发版 |
| 下一批 | **Step 3**：CLI 六命令接线（`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`），错误码注册 `E_PLAN_INVALID`(13)，`capabilities` 写命令标记，`doctor` 锁检查；随后 Step 4 验收与门禁、Step 5 GUI 切换（独立提交）、Step 6 文档回写；推送 / v3.1.1 发版 / v3.2.0 发版均待用户批准 |

## 四（续十一）、v3.2.0 Phase 3 Step 3 状态（2026-12-27，CLI 六命令接线已落地；**已被续十二更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 3 Step 3**：CLI 六命令接线；设计书 `../design/WRITE_SERVICE.md` 升 **v1.3**（§10.4 Q-07 / Q-08 改拍板记录 + 新增 §11 实施记录与 7 项偏离）、任务书 `../tasks/TASK_AI_CLI_Phase3.md`（Step 0/1/2/3 已完成、Step 4 待开工）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md` 升 **v0.12** |
| 提交 | 代码 + 测试一个本地提交、文档一个本地提交（均未推送、未发版） |
| 代码改动 | 改 `cli/args.py`、`cli/errors.py`、`cli/app.py`、`cli/commands/capabilities.py`、`cli/commands/doctor.py`；新增 `cli/commands/_write.py`、`cli/commands/{plan,plans,show_plan,apply,undo,cancel_plan}.py`；**服务层四个模块（`core/write_ops.py` / `plan_store.py` / `wlock.py` / `settings_reader.py`）零改动**；同步 `tests/test_ai_cli_protocol.py`、`tests/test_ai_cli_phase2b.py` |
| 交付要点 | `IMPLEMENTED` 18 命令、`PLANNED={}`；`COMMAND_SUBCOMMANDS={"plan":("rename","organize")}`、`PLANNED_SUBCOMMANDS={"plan":("dedupe","tag-write")}`、`subcommand_specs()`、`string_list` spec、位置参数 `type=int` / `metavar`；注册 `E_PLAN_INVALID`(13)；`capabilities` 每命令带 `read_only` / `writes` / `writes_files` / `writes_state_db` / `writes_plan_file` + `subcommands`、六命令退出码、`write_operations.available=["rename","organize"]`、`conventions`（`write_ops` / `lock` / `safe_mode`）、`safety`（`write_requires_confirm` / `lock_before_write`）；`doctor` 锁检查改用非破坏性 `probe_write_lock`；六个写命令自己登记脱敏根（失败路径 `--redact-paths` 也生效） |
| 零写入实测 | 缺 `--confirm`（11）、`--expect-digest` 不符（11）、锁占用（14 / `E_LIB_LOCKED` / retryable）、指纹冲突（12，计划置 `conflict`）四类前置失败，业务文件与状态库快照均未变；`undo --dry-run` 只读预览零写入、不加锁 |
| 拍板 | **Q-07 / Q-08 已按推荐拍板（2026-12-27）**：安全模式 `undo` 拒绝执行（12 + `safe_mode_blocks_undo`，`--safe-mode off` 放行、`--dry-run` 不受限）；整批 `undo` 补齐跳过明细 |
| 实施偏离（7 项） | ① envelope 条目 / 跳过 / 冲突给相对路径（`src_rel` / `dst_rel` / `path_rel`），计划文件内仍存绝对路径；② `plan` 剔除磁盘上已不存在的状态库行并给 `missing_on_disk` warning（`build_rename_plan` 不校验源文件存在）；③ `undo` 退出码含 12（Q-07）、`cancel-plan` 含 12（已执行 / 已作废）；④ 计划文件 `params` 只存 `policy` / `template`，范围过滤 `filters` 只进 envelope；⑤ `--rel-path` = 精确路径或目录前缀；⑥ `--dry-run` 与 `--confirm` 同给以预览为准；⑦ `doctor` 锁被占用时 `ok` 仍为 true 并给 `writes_blocked` |
| 读码结论（勿推翻） | `build_rename_plan` 不校验源存在；伴随 `.lrc` 会进同一份计划（命中 1 行可能产出 2 条 item）；`apply` 带正确 `--expect-digest` 即真的执行；`cli/app.py` 只在成功路径自动登记脱敏根 |
| 门禁 | `tests/test_ai_cli_protocol.py` **156/156**、`tests/test_ai_cli_phase2b.py` **87/87**；端到端冒烟 **47/47 + 12/12**（临时脚本 `%TEMP%`，可弃）；`tests/run_all.py` **59 套件全绿**（本次已知 BL-027 未复现）；`dev/audit_slots_dynamic.py` **60 入口**无异常 |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；服务层零改动；`cli/` 无 Qt import |
| 未做 | Step 4~6 未开工（`tests/test_ai_cli_phase3.py` 验收套件、冻结包重打包 + `tests/test_ai_cli_frozen.py` 扩到 18 命令、GUI 切服务层、文档收尾）；**当前 `dist/SonicCheckCLI` 仍是 Step 3 之前的构建**（冻结套件仍按 12 命令断言，Step 4 需同步）；与 PRD / 计划书的 7 处偏差待回写 PRD（US-09~US-11、EX-17、F-2、计划书 §5.4）；`../guide/ONBOARDING.md` 未提 Phase 3（留 Step 6）；BL-002 / BL-003 / BL-004 仍标「待办」（CLI 侧已接线，待 Step 4 验收固化与 Step 5 GUI 切换）；BL-008 未动；BL-027 仍挂；BL-022 仍挂；`docs/skill/`、`ui-design-runs/` 仍未入库；不推送、不发版 |
| 下一批 | **Step 4**：新增 `tests/test_ai_cli_phase3.py`（把两份临时冒烟固化为仓库内套件，逐条覆盖 AC-P3-1~20 命令面侧）+ 重新 PyInstaller 打包 + `tests/test_ai_cli_frozen.py` 扩到 18 命令与写命令冒烟 + 全量门禁；随后 Step 5 GUI 切换（独立提交）、Step 6 文档回写；推送 / v3.1.1 发版 / v3.2.0 发版均待用户批准 |

## 四（续十二）、v3.2.0 Phase 3 Step 4 状态（2026-12-27，验收套件 + 冻结包 + 全量门禁已落地；**已被续十三更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 3 Step 4**：正式验收套件 + 冻结包重打包 + 全量门禁 + 三处 AC 驱动代码改动；设计书 `../design/WRITE_SERVICE.md` 升 **v1.4**（新增 §12 实施记录、§5 门禁表更新、§6 AC-P3-11 澄清注、AC-P3-19 补字段、§11.5 改「Step 5 起待办」）、任务书 `../tasks/TASK_AI_CLI_Phase3.md`（Step 0~4 已完成、Step 5 待开工 + §验收结果逐条填毕）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md` 升 **v0.13** |
| 提交 | 代码 + 测试一个本地提交、文档一个本地提交（均未推送、未发版） |
| 代码改动 | 新增 `tests/test_ai_cli_phase3.py`（约 1300 行、12 个分节 + main）；改 `tests/test_ai_cli_frozen.py`（18 命令 + `planned` 清空 + 写命令面 + 模块级 `parse` / `biz_names` / `enable_portable` / `build_scanned_lib`）；**三处 AC 驱动改动**：`core/write_ops.py::_draft()` 与 `cli/commands/plan.py` 的 `data` 补 `settings_source` / `settings_path` / `settings_error`（AC-P3-19）、`cli/commands/plan.py` 未扫描库追加「先运行 scan <dir> 再生成计划」warning（AC-P3-9）、`cli/commands/apply.py` 新增 `_relativize_details()` 使 `E_STATE_CONFLICT` 的 `details.conflicts[]` 给 `path_rel` / `dst_rel` 与 `show-plan` 同口径（AC-P3-20） |
| 验收 | **AC-P3-1~20 命令面侧逐条全绿（313/313）**；零写入实测面：缺 `--confirm`(11) / 摘要不符(11) / 锁占用(14) / 指纹冲突四类 `src_changed`·`src_missing`·`dst_exists`·`parent_conflict`(12) / 已执行(12) / 已取消(10) / 已过期(10) / 计划损坏四形态(13) / 设置读不到(12) / 安全模式 organize 与 undo 拒绝(12)；`undo --dry-run` 只读、条目级 `--entry`、Q-08 重复撤销全跳过；并发（父进程持锁 → 14 + `doctor` `held`；两进程竞争恰好一个 exit 0、文件各改名一次、只记一批）；执行期单条失败 `E_PARTIAL_FAILED`(6) 已成功条目不回滚 |
| 首跑与修正 | 首跑 299 通过 / 8 失败，**8 项全为测试设计问题、非产品缺陷**：① 冲突场景 `.soniccheck/write.lock` 被算作写入（取锁必然创建）→ 快照排除锁文件与 sqlite 边车并新增「失败后锁已释放」断言（`probe_write_lock`）；② 安全模式 apply 会记账 `copy` 批次并留整库 `.bak` → 快照改 `include_state=False`，AC-P3-17 与显式 `--safe-mode on` 只断言业务文件零改动；③ `apply` 冲突明细给绝对路径 → 落到代码改动 ③。复跑 **313/313，exit 0** |
| 冻结包 | 重新 PyInstaller 打包 `dist/SonicCheckCLI/` **51.2MB / 113 文件 / 不带 ffmpeg**；`tests/test_ai_cli_frozen.py` **41/41**（写命令冻结冒烟：源解释器造已扫描曲库 → 冻结 exe 走 `plan rename --redact-paths` → `plans` → `show-plan` → `apply` 缺 `--confirm`(11 零写入) → `apply --confirm --expect-digest`(0) → `undo --dry-run`(0) → `undo --confirm`(0 文件复原) → `plan organize`(0) → `cancel-plan`(0) → `plan dedupe`(2)） |
| 门禁 | phase3 **313/313**、frozen **41/41**、protocol 156/156、phase2b 87/87、write_ops_core 96/96、Step 1 三套单测全绿（46 / 32 / 81）；`tests/run_all.py` **60 套件**（59 绿，唯一失败 `test_theme_p2d.py` 为已知 BL-027 解释器退出阶段偶发崩溃，单跑 22/22 全绿、断言无失败，非本步引入）；`dev/audit_slots_dynamic.py` **60 入口**无异常 |
| 口径定稿（勿推翻） | **AC-P3-11**：设计书 §6 原文把 `show-plan` 与 `apply` 并列写成 exit 10，与任务书错误码矩阵及 Q-01 冲突 → 定稿 `apply` / `cancel-plan` 严格 10、`show-plan` 作为只读审计命令对已取消 / 已过期 / 已执行 / 已作废计划**照常 exit 0** + warning + `state` / `effective_state` / `expired`（文档澄清，不改代码）。另确认：`plan_digest` 不含 `created_at` / `expires_at` / 指纹；`.soniccheck/write.lock` 属协调产物不计入零写入；`capabilities.conventions.paths` 仍写「一律绝对路径」而写命令 envelope 给相对路径（§11.2 偏离 ①，本轮未改该字符串）；**本机注册表现已有真实设置**（`HKCU\Software\SonicCheck\SonicCheck`，读取走 `source="registry"`），套件一律用 `SONICCHECK_CONFIG_DIR` + 便携 INI 隔离 |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 无 Qt import；服务层对外接口未破坏（`test_write_ops_core.py` 96/96） |
| 未做 | Step 5（GUI 四类写入口切服务层 + 加锁）与 Step 6（`../design/AI_CLI.md` as-built、`../guide/ONBOARDING.md`、handoff 归档）未开工；与 PRD / 计划书的 7 处偏差待回写 PRD（US-09~US-11、EX-17、F-2、计划书 §5.4）；BL-002 / BL-003 / BL-004 仍标「待办」（CLI 侧已验收固化，待 Step 5 GUI 切换后闭环）；BL-008 未动；BL-027 仍挂；BL-022 仍挂；`docs/skill/`、`ui-design-runs/` 仍未入库；不推送、不发版 |
| 下一批 | **Step 5**：GUI 四类写入口改调 `core.write_ops` 并加锁（独立提交、独立验收；逐入口切换 + 每步全量门禁 + 同源一致性测试）；随后 Step 6 文档收尾；推送 / v3.1.1 发版 / v3.2.0 发版均待用户批准 |

## 四（续十三）、v3.2.0 Phase 3 Step 5 状态（2026-12-27，GUI 五处写入口切服务层 + 曲库写锁已落地；**已被续十四更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 3 Step 5**：GUI 五处写入口切服务层 + 加锁（独立提交、独立验收）；设计书 `../design/WRITE_SERVICE.md` 升 **v1.5**（新增 §13 Step 5 实施记录、§3.3 锁覆盖矩阵 GUI 行、§11.5 收口）、任务书 `../tasks/TASK_AI_CLI_Phase3.md`（Step 0~5 已完成、Step 6 待开工 + Step 5 实施记录）、`../tasks/ROADMAP_v3.1.1-v3.2.0.md` 升 **v0.14**、`../tasks/BACKLOG.md`（BL-002 / BL-003 / BL-004 闭环） |
| 提交 | 代码 + 测试一个本地提交、文档一个本地提交（均未推送、未发版） |
| 代码改动 | 改 `core/write_ops.py`（新增 `ops_to_items()` 并进 `__all__`；`apply_plan()` 追加四个**可选**参数 `journal_action` / `begin_note` / `end_summary` / `with_results`，默认值与 CLI 完全一致）；改 `app_controllers.py`（新增 `write_ops` / `wlock` import、模块级 `_GuiWriteLock`、控制器 `_write_root()` / `_write_lock()`；`_run_rename_plan` + 新增 `_run_rename_plan_untracked()`、`_organize_move`、`_organize_tag_write`、`on_undo_batch`、`_apply_receipt_undo` 五处入口）；改 `tests/test_write_ops_core.py`（新增 `section_j()` + `_SpyDB`，96 → **104**）、`tests/test_slot_refs.py`（`LOCAL_FILES['app_controllers.py']` 登记 `_GuiWriteLock`）；新增 `tests/test_gui_write_ops.py` |
| 切换口径 | 改名（一键重命名 / 标签改名 / AI 命名建议）与归整的「执行 + 记账」统一到 `write_ops.apply_plan`；回执撤销的预览 / 执行改 `preview_undo` + `undo_batch`；写标签与「撤销上一批」**只加锁**（服务层无对应入口 / journal 反向语义与 receipt 路径不同）；计划构建、确认对话框、逐条日志、表格 / `_results` 同步留在 GUI 侧，行为不变；AI 命名流程仍用 `build_rename_plan(items, stem_fn=_stem_fn)`（服务层 `plan_rename` 不支持 `stem_fn`） |
| 锁 | 与 CLI 共用 `core.wlock`（`command="GUI <动作>"`）；`LockBusy` / `LockUnavailable` / 锁层异常 / 曲库根为空 → `log_error` + `QMessageBox.warning` + **零写入**，绝不静默降级；确认对话框在锁外、写阶段才取锁；五处入口互不嵌套（同进程第二个句柄 `EACCES`）；无状态库降级路径仍持锁；`_begin` / `_record` / `_end` 三个记账 helper 保留（去重 / 隔离 / 还原 / 歌单 / 解锁仍在用） |
| 三条有意行为差异 | ① 状态库可用但 `begin_batch` 失败 → `apply_plan` 抛 `E_INTERNAL` 整体拒绝（旧 GUI 为不记账继续）；无状态库（`db is None`）保留旧降级路径；② 整批回执撤销跳过明细变多（服务层补齐四类：已撤销 / 原条目失败 / 不可逆 / 当前无法撤销），确认弹窗「另有 N 项将被跳过」与末尾「跳过 N」计数可能变大；③ GUI 不加指纹校验门（CLI 的 `verify_plan` 是因为由 AI 驱动） |
| 新套件 | `tests/test_gui_write_ops.py` **42/42**：A 改名（标签改名 / 一键重命名 / 安全模式）、B 归整、C 写标签、D 撤销上一批、E 回执条目 / 整批 / 取消、F 五入口锁互斥零写入、G GUI 计划与 `plan_rename` / `plan_organize` 草稿逐条同源、H 无状态库降级；首跑 40/42，两项失败全为断言写法（Windows 反斜杠 vs 正斜杠）→ `rel_files` / B4 改 `as_posix()` 后 42/42 |
| 门禁 | `tests/test_gui_write_ops.py` **42/42**、`tests/test_write_ops_core.py` **104/104**、`test_rename_flow.py` 6/6、`test_receipts.py` 63/63、`test_receipts_ui.py` 32/32、`test_workbench_ui.py` 33/33、`test_journal_undo.py` 20 项、`test_organizer.py` 33/33、`test_tag_writer.py` 31/31、`test_file_ops.py` 全绿、`test_wlock.py` 32/32、`test_slot_refs.py` 通过；`test_ai_cli_phase3.py` 313/313、`test_ai_cli_frozen.py` 41/41、`test_ai_cli_protocol.py` 156/156 未变；`tests/run_all.py` **61 套件全绿**（已知 BL-027 `test_theme_p2d.py` 本轮未复现，22/22）；`dev/audit_slots_dynamic.py` **60 入口**无异常 |
| 坑（已修） | `tests/test_slot_refs.py` 静态槽链审计遍历 `app_controllers.py` 全部 `ClassDef`，新类 `_GuiWriteLock` 未登记 → `KeyError: '_GuiWriteLock'`；登记进 `LOCAL_FILES['app_controllers.py']` 后通过（51 类 / 561 方法） |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 无 Qt import；服务层仍 Qt-free 且不 import `cli/`（`test_write_ops_core.py` A6 / A8 审计通过）；记账口径不变（batch kind `rename` / `tag_rename` / `organize` / `copy`，安全模式强制 `copy` + `reversible=false`，摘要文案与 Step 4 之前逐字一致）；冻结包未重打包（Step 5 不涉及打包） |
| 未做 | Step 6（`../design/AI_CLI.md` as-built、`../guide/ONBOARDING.md`、handoff 归档）未开工；与 PRD / 计划书的 7 处偏差待回写 PRD（US-09~US-11、EX-17、F-2、计划书 §5.4）；Q-02 登记的「其余 GUI 写入口不加锁」仍是已知边界（去重 / 隔离 / 还原 / 歌单 / 格式解锁）；BL-008 未动；BL-027 仍挂（本轮未复现）；BL-022 仍挂；`docs/skill/`、`ui-design-runs/` 仍未入库；不推送、不发版 |
| 下一批 | **Step 6**：文档收尾（`../design/AI_CLI.md` as-built、`../guide/ONBOARDING.md` 补 Phase 3、handoff 归档）+ PRD 7 处偏差回写；推送 / v3.1.1 发版 / v3.2.0 发版均待用户批准 |

代码事实以 `git log` 与源码为准。

## 四（续十四）、v3.2.0 Phase 3 Step 6 状态（2026-12-27，文档收尾已落地；**Phase 3 全部完成**；**已被续十五更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **Phase 3 Step 6（文档收尾）已完成**；**Phase 3 Step 0~6 全部完成**（本地提交、**未推送、未发版**）；v3.2.0 主线：18 命令（`PLANNED` 清空，`plan dedupe` / `tag-write` 后置 BL-005）、26 错误码、`cli/` 无 Qt import、`core/` 47 模块、门禁 **61 套件全绿** |
| 提交 | 文档一个本地提交（不推送）；`main` 上一提交 `c79dc87`（Step 5 文档），领先 `origin/main` 约 25+1 个提交 |
| 改动文档清单（Step 6） | `../design/AI_CLI.md`（升为含 Phase 3 的 as-built：18 命令命令面、六写命令 `data`、退出码 10/11/12/14 落地、doctor `lock` 改 `probe_write_lock`、新增「GUI 五处写入口」节与写操作数据流、关键决策 22~33、边界与失败模式追加 Phase 3 行、已知遗留与「PRD 偏差回写」表、验证方式 61 套件 + 六写命令示例）；`../guide/ONBOARDING.md`（AI CLI 行 → 18 命令；示例补六写命令；冻结包 51.2MB；门禁 61 套件并补列 6 个新套件；代码地图 `cli/` / `app_controllers.py` / `core/` 47 模块；tests 61 套件；在办批次补 Phase 3 完成、ROADMAP v0.15、handoff 续十四）；`../tasks/PRD_v3.2.0_AI接入CLI.md` 升 **v1.3**；`../tasks/TASK_AI_CLI接口.md`（状态行 + §5.4 重写 + 拍板追加 Q-01~Q08）；`../tasks/TASK_AI_CLI_Phase3.md`（状态行「Step 0 ~ Step 6 全部完成」+ 分步表 Step 5 / Step 6 标 ✅ + DEP-02 v1.5 + Step 6 实施记录）；`../tasks/ROADMAP_v3.1.1-v3.2.0.md` 升 **v0.15**（状态行 / §0.1 / §2.4 / Step 6 实施记录 / 变更记录 v0.15）；`../tasks/BACKLOG.md`（追加 Step 6 增量段）；本文件（续十三标注 + 续十四） |
| PRD v1.3 回写 7 处偏差 | ① 写命令一律带 `<dir>`：`show-plan <dir> <plan_id>` / `apply <dir> <plan_id> --confirm` / `undo <dir> <batch_id>` / `cancel-plan <dir> <plan_id>` / `plans <dir>`（US-09/10/11、§5 流程图、F-2、F-4、AC-P3-2~5）；② EX-17 安全模式只对 `apply` rename 成立（产物到 `<曲库父>/<曲库名>_安全输出`、源零改动、`reversible:false`、`journal_action="copy"`），`organize` 生成计划与 `undo` 执行被拒（12，`safe_mode_blocks_organize` / `safe_mode_blocks_undo`；`--safe-mode off` 放行、`--dry-run` 不受限）；③ `cancel-plan` 写 `cancelled` 并**保留计划文件**（不删除）；④ `--confirm` 为 flag，`E_CONFIRM_MISMATCH` 用于 `--expect-digest` 不符（EX-06）；⑤ `undo` 执行需 `--confirm`，另提供 `--dry-run` 只读预览（与 `--confirm` 同给以预览为准）与 `--entry <source>:<id>`；⑥ 计划范围参数 `--verdict` / `--rel-path` / `--search` + `--ttl-minutes 5..10080` 默认 1440，不提供 `--select` / `--out`；⑦ `plan dedupe` / `plan tag-write` 明确 `E_NOT_IMPLEMENTED`（2，BL-005 后置）。顺手：EX-06 / EX-09 措辞（EX-09 补锁文件 `<dir>/.soniccheck/write.lock`）、门禁 51 → 61、变更记录 v1.3 行 |
| 门禁 | 本步纯文档、**零代码 / 零测试改动**，门禁数字沿用 Step 5 实测：`test_ai_cli_protocol.py` **156**、`test_ai_cli_phase1.py` 174、`test_ai_cli_phase2.py` 87、`test_ai_cli_phase2b.py` **87**、`test_ai_cli_phase3.py` **313**、`test_ai_cli_frozen.py` **41**、`test_write_ops_core.py` **104**、`test_settings_reader.py` 46、`test_wlock.py` 32、`test_plan_store.py` 81、`test_gui_write_ops.py` **42**；`tests/run_all.py` **61 套件全绿**（BL-027 本轮未复现，22/22）；`dev/audit_slots_dynamic.py` **60 入口**无异常；冻结包 `dist/SonicCheckCLI/` **51.2MB / 113 文件 / 不带 ffmpeg**（Step 4 重打包，Step 5 / 6 未重打包）；文档自查 0 断链；`docs/skill/`、`ui-design-runs/` 未进暂存 |
| 不变量 | `APP_VERSION` 仍 `3.1.0`；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动；`cli/` 无 Qt import；服务层 Qt-free 不 import `cli/` |
| 未做 / 未决 | 推送、v3.1.1 / v3.2.0 发版（均待用户批准）；BL-008（二态→六态契约迁移）未动；BL-027（`test_theme_p2d.py` 偶发退出崩溃，本轮未复现）仍挂；BL-022（internal 分支记忆回写）仍挂；`docs/skill/`、`ui-design-runs/` 未批准入库；Q-02 已知边界（其余 GUI 写入口：去重 / 隔离 / 还原 / 歌单 / 格式解锁 **不加锁**，靠指纹 + TTL 兜底）；`plan dedupe` / `plan tag-write` 未实现（BL-005 后置，`E_NOT_IMPLEMENTED` 2）；LLM 建议不接（`llm_advisory` 恒 null）、MCP 不进 v3.2.0；`export_receipt` / `change_report` 导出仍只由 GUI 用 |
| 下一批（待用户定） | 候选：① 推送 / v3.1.1 / v3.2.0 发版决策（发版前对 BACKLOG 表，BL-027 仍挂）；② Phase 4（冻结发布 + README 与 `使用说明.txt` 补 AI CLI 用法与退出码表 + 可选 MCP）；③ BL-008 是否与 Phase 4 同期；④ BL-022 internal 记忆回写。`docs/design/WRITE_SERVICE.md` §11.5 / §13.7 的「Step 6 未开工 / 7 处偏差待回写」仍按 v1.5 原样（若需同步可升 v1.6，但 BACKLOG / 任务书版本指针需一并改） |

## 四（续十五）、v3.2.0 P0 发版收尾状态（2026-12-27，Step 1–3 已完成；**已被续十六更新**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 **P0 发版收尾（Phase 4）**；用户「按推荐」拍板：**v3.1.1 并入 v3.2.0 一次发**（覆盖 Q3，不打 `v3.1.1` tag、不单独出包），发版 zip 同 v3.1.0 结构 + `SonicCheckCLI/` 子目录（`使用说明.txt` 不打进包）；`../tasks/ROADMAP_v3.1.1-v3.2.0.md` 升 **v0.16**（新增 §1.8 发版收尾进度）、`../tasks/BACKLOG.md` 增量 + BL-009 / BL-026 状态改 `已闭环 @v3.2.0（并入 v3.2.0，代码已落、未发版）` |
| 基线 | main 上一提交 `5c984d5`（Step 6 文档）；Step 1 改动待本地提交（不推送） |
| Step 1 改动 | `main_window.py:72` `APP_VERSION = "3.2.0"`；`cli/runtime.py:24` `_FALLBACK_APP_VERSION = "3.2.0"`；`README.md`（顶部版本块 v3.2.0 AI 接入 CLI / 目录 / 快速开始下载区 `SonicCheck_v3.2.0_win64.zip` + AtomGit 直链 / 新增「AI CLI（SonicCheckCLI）」整节：18 命令表、全局参数、用法示例、退出码表 / 目录结构补 `cli/` 与写操作服务层 / 里程碑 M18）；`使用说明.txt`（标题 v3.2.0 + 「命令行模式」：旧 `--scan` / `--sentinel` + AI CLI 用法与退出码表，对齐 PRD AC-P4-2）；新建 `../release/release_notes_v3.2.0.md`（草稿，下载区待回填）；`../release/release_notes_v3.1.1.md` 状态行改「已并入 v3.2.0，未单独发版」；`tests/test_theme_review_fixes.py::test_release_notes` 的 README 版本断言同步到 v3.2.0；本文件续十五 |
| 不变量 | `ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动；只改了两处版本常量、README / 使用说明 / 发布说明与一处测试断言；`tests/test_plan_store.py` 里的 `"3.1.0"` 是夹具值，未改 |
| 未做 / 下一步 | **Step 2**：`tests/run_all.py` 61 套件 + `dev/audit_slots_dynamic.py` 60 入口；**Step 3**：重打 GUI（`dist/SonicCheck` 现为 12-26 旧包，早于 Step 5）与 CLI（版本常量变了必须重打）→ `tests/test_ai_cli_frozen.py` 41/41 → 组 `dist/SonicCheck_v3.2.0_win64/`（`SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`）→ `SonicCheck_v3.2.0_win64.zip` → 中文 + 空格路径任意 cwd 冻结冒烟（AC-P4-1，含旧 `--scan`）；**Step 4–5（需用户再批准）**：推 `origin` / `github` main → 打 `v3.2.0` tag → GitHub Release 草稿 → 传资产核对 SHA256 → Publish → AtomGit 同步 → 回填发布说明与 README 的字节数 / SHA256 / id → 最终文档提交。注意：GitHub Release 不可变（发布后不可改）；CI 推 tag 只自动出 GUI 的 `v3.2.0-ci` 草稿（不含 CLI），正式包人工打 |
| Step 2–3 结果（2026-12-27） | 门禁：`tests/run_all.py` **60/61 绿**（唯一失败为已知 BL-027 `test_theme_p2d.py`：断言 22/22 全过、退出阶段崩溃，同日单跑 22/22 exit 0；首跑时 `test_ai_cli_frozen.py` 因旧冻结包仍报 3.1.0 失败 1 项，重打包后 **41/41**，含 `app_version=3.2.0`）；`dev/audit_slots_dynamic.py` 60 入口通过。重打包：GUI `dist/SonicCheck` 290 文件 / 447.6MB；CLI `dist/SonicCheckCLI` 113 文件 / 51.2MB、`version` 报 `3.2.0`、不带 ffmpeg。发布包 `dist/SonicCheck_v3.2.0_win64.zip`（**209,517,983 bytes**，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`，顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`）解压到中文 + 空格路径、从 `C:\` 实测 AC-P4-1：`doctor --dir`（ffmpeg / ffprobe 兄弟目录 ok、写锁 free）、`scan`、`query`（`--redact-paths` → `<ROOT>`）、`report --format html --out`、`export --format csv --out`、`duplicates`、`sentinel`、`plan rename → show-plan → apply --confirm`（applied 2 / failed 0）→ `undo --confirm`（全部复原）、旧 `SonicCheck.exe --scan --out csv` 全通过。顺带修正 README / `使用说明.txt` 的 `doctor` 示例为 `doctor --dir <目录>`（`doctor` 无位置参数）；`release_notes_v3.2.0.md` 已回填打包与冒烟数据（Release id / AtomGit attach id 待发布后回填）。改动待本地提交 |

## 四（续十六）、v3.2.0 已发布状态（2026-12-27）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.0 AI 接入 CLI **已发布（2026-12-27）**：Step 4-1 推送 main、Step 4-2 附注 tag `v3.2.0`、Step 5-1/5-2 GitHub Release 草稿 + 资产核对、Step 5-3 Publish、Step 5-4 AtomGit 同步与上架、Step 5-5 文档回填全部完成；v3.1.1 并入本版一次发布（不打 `v3.1.1` tag）；当前无在办批次 |
| 提交 | 发布提交 `3aebf91331c44eb52c9983defa194b304993ce3a`（`3aebf91`，任务书 `docs(v3.2.0): 添加发布任务书 TASK_v3.2.0_发布.md（Step 4-5 交接新会话执行）`）；附注 tag `v3.2.0` 对象 `444d56be8b025de312e11392b04ce065af927768`（→ commit `3aebf91`）；回填文档提交 `cebd7b8`（`docs(v3.2.0): 发布记录回填（GitHub Release / AtomGit / handoff 续十六）`）+ `73f6941`（AtomGit 限流勘误）；本次收口提交（两个打包 spec 入库 + 「待补」表述收口 + 两份反馈入库）见 `git log` |
| GitHub Release | ✅ 已发布（id `499497430`，`published_at 2026-12-27T11:57:10Z`，Latest，Immutable；名称 `SonicCheck v3.2.0 —— AI 接入 CLI：机器优先命令行入口与受控写操作`；资产 `SonicCheck_v3.2.0_win64.zip`，209,517,983 bytes，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`，asset id `951995632`，state=uploaded，digest 一致；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip` HEAD 302 → HTTP 200、Content-Length 209517983、`application/octet-stream`）；推 tag 后 CI build / tests 失败（`.gitignore` 的 `*.spec` 使 `SonicCheck.spec` / `SonicCheckCLI.spec` 未入库、`test_ai_cli_protocol.py` 3 项失败），`v3.2.0-ci` 草稿未生成——2026-12-28 已修：`.gitignore` 放行 `!SonicCheck.spec` / `!SonicCheckCLI.spec`，两个打包 spec 入库 |
| 国内镜像 | ✅ AtomGit `https://atomgit.com/probe427/SonicCheck`：Pull 镜像已手动同步（`main` `3aebf91`、tag `v3.2.0` → `444d56b` → commit `3aebf91`）；v3.2.0 Release 已上架（`release_status=latest`，target `3aebf91331c44eb52c9983defa194b304993ce3a`），附件 `SonicCheck_v3.2.0_win64.zip` attach id `499677`（type=attach，209,517,983 bytes，digest `sha256:b88e634dd3b9cbad26c405d436266ea0151b2e03328d60ea306bcc13e67302b5` 一致）；直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip` 实测 HTTP 200、Content-Length 209517983、`application/zip`；临时经典令牌 `soniccheck-v320-release-temp` 用完已删（旧令牌 401） |
| 推送状态 | main `3aebf91` 与 tag `v3.2.0` 已推送 origin（华为云 CodeHub）/ GitHub，AtomGit 已 Pull 同步到 `3aebf91`；回填文档提交 `cebd7b8` / `73f6941` 已推 origin / GitHub；AtomGit 第二次 Pull 同步一度被平台限流，2026-12-27 23:57 手动「立即同步」成功——AtomGit `main` = `73f6941`，四端一致，**待补项已清零**（本次收口提交推送后需再同步一次）；gitee 弃用不推 |
| 下一步 | v3.2.0 发布闭环（GitHub Release / AtomGit / 文档回填均完成）；后续候选：BL-008（二态→六态契约迁移）、BL-027（`test_theme_p2d.py` 偶发退出崩溃）、BL-022（internal 分支记忆回写）、BL-005（`plan dedupe` / `plan tag-write` 后置）；CI 的 `*.spec` 入库问题已于 2026-12-28 修复（两个打包 spec 随版本库保存） |

## 四（续十七）、v3.2.1 补丁批次状态（2026-12-29，Step 0–3 已完成；Step 4–6 未开工）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.1 补丁批次 = **BL-027**（`tests/test_theme_p2d.py` 退出阶段偶发 access violation）+ **BL-005**（CLI 写面补全 `plan dedupe` / `plan tag-write`）；所有者 2026-12-29 批注「**先不发版**」（要发另写发版任务书 `TASK_v3.2.0_发布.md` 同款）；权威任务书 `../tasks/TASK_v3.2.1_BL-027与BL-005.md`（§5.1 拍板 Q1~Q8 全部按推荐；§10 实施记录；§11 Step 0 勘察结论 + 4 处实现方式修正） |
| 分支 / 提交 | main HEAD = `fda6a98`（Step 3 记录 + 本轮 handoff；本行随后又有一条 docs 提交记录推送完成，HEAD 以 `git log` 为准）；本地链：`3d734c4`（Step 0 文档）→ `c983a9d`（Step 1 BL-027）→ `38f3458`（Step 2 服务层，+564/−53）→ `3aad81f`（Step 2 记录）→ `c61fea0`（Step 3，+433/−100）→ `fda6a98`（Step 3 记录 + 续十七）。**已推送**（origin + github，2026-12-29 所有者「批准推送」，`c983a9d..fda6a98`，推送后核验三方一致）；AtomGit main 仍停在 `73f6941`（落后 9 个提交），待所有者在网页点「立即同步」 |
| Step 进度 | Step 0 ✅ 只读勘察（§11）｜Step 1 ✅ BL-027 修复（复现 3/20 → 0/30，断言仍 22/22，`c983a9d`）｜Step 2 ✅ 服务层（`38f3458`）｜Step 3 ✅ CLI 接线（`c61fea0`）｜**Step 4 ⏳ 未开工**（验收：`tests/test_ai_cli_phase3.py` 补 dedupe / tag-write 的 AC；`tests/test_ai_cli_frozen.py` 冻结冒烟补两条链路；全量门禁 + `dev/audit_slots_dynamic.py` 60 入口）｜**Step 5 ⏳ 未开工**（Q7：GUI `on_dedupe` / `_run_quarantine` / `_organize_tag_write` 切服务层 + 加锁，独立提交独立门禁）｜**Step 6 ⏳ 未开工**（`WRITE_SERVICE.md` / `AI_CLI.md` / `BACKLOG.md` / handoff / README / `使用说明.txt`；本批不发版，不写 release notes） |
| Step 2 落地口径（服务层，`c983a9d` 之后在 `core/`） | `plan_store.ALLOWED_KINDS = ("rename","organize","dedupe","tag-write")`；`write_ops.plan_dedupe(root, groups, *, settings=None, safe_mode_override="auto")`（`params={"keep_strategy":"score"}`，调 `core.deduper.build_clear_plan`，非保留项 → `<root>/_待清除/`）；`write_ops.plan_tag_write(root, edits, ...)`（`params.edits={abs:{title,artist,album,track,year,cover}}` 进摘要；草稿 `fingerprints={abs: sha256}` 由 `create_plan` 经 `versions` 注入顶层、**不进摘要**）；安全模式**生成计划与执行双拒**（`_safe_blocked`，`E_STATE_CONFLICT` + `safe_mode_blocks_dedupe` / `safe_mode_blocks_tag_write`，organize 原消息逐字不变）；`verify_plan` 对 `tag-write` 按 sha256 校验、**缺指纹按 `src_changed` fail-closed**、不判 `dst_exists` / `parent_conflict`；`apply_plan` dedupe 走 `execute_move_plan` + 记账后写 `record_restore_map(<root>/_待清除/)`；tag-write 走 `_apply_tag_write`（按 `params.edits` 重算 → `default_backup_root` → `execute_write_plan` → `record_tag_writes`（保 `post_sha256`）→ `refresh_track_cache`）；`cli/dupdetect.py` 新增 Qt-free `discover_dup_groups(root, conn, *, marks_map=None)`，`discover_duplicates` 改为消费它（输出逐字节不变） |
| Step 3 落地口径（CLI，`c61fea0`） | `cli/args.py`：`COMMAND_SUBCOMMANDS["plan"]=("rename","organize","dedupe","tag-write")`，`PLANNED_SUBCOMMANDS={}`（→ `capabilities.planned_subcommands == {}`）；`plan.dedupe` 参数 = `dir` + `--verdict` / `--rel-path` / `--search` / `--ttl-minutes`；`plan.tag-write` 参数 = `dir` + `--edits-json`（必填，缺 → `E_BAD_ARGS` 2，details 带 `param`/`usage`）+ `--ttl-minutes`。`cli/commands/plan.py`：dedupe 用 `discover_dup_groups`（与 `duplicates` 同源）→ 已人工决定 keep/ignored/mixed 的组不纳入 → 范围三件套**只筛被清除的候选**（保留项永不动）→ 保留项文件缺失整组跳过 → `plan_dedupe`；tag-write 读 `--edits-json` → `plan_tag_write`（不依赖状态库，未扫描也能出计划）。**`--edits-json` 格式**（`cli/tag_edits.py`）：`{ "相对或库内绝对路径": {"title": "...", "artist": "...", ...} }`，字段仅 `title/artist/album/track/year/cover`；**省略的字段 = 保持原值**（读当前标签补齐）、显式 `""` = 清空、`cover` 省略或空 = 不改封面；未知字段 / 非对象 / 空对象 / 值非字符串 / 同一文件重复 → `E_BAD_ARGS`(2)；`..` 逃逸 / 越出曲库根 → `E_PATH_FORBIDDEN`(13)；文件不存在 / 格式不支持 / 标签无变化 → 进 `skipped`（exit 0）。`cli/commands/_write.py` 新增 `item_matches_filters`（范围三件套统一谓词，`load_items` 改消费它）。`capabilities`：`write_operations.available = ["rename","organize","dedupe","tag-write"]`、`not_implemented=[]`、文案同步 |
| ⚠️ Step 4 开工必看（雷） | ① `tests/test_ai_cli_frozen.py` 第 395–401 行**仍在断言** `plan dedupe → exit 2 / E_NOT_IMPLEMENTED`——那是对**旧冻结包（v3.2.0 构建的 `dist/SonicCheckCLI`）**的断言，所以现在全量门禁仍绿；Step 4 重打包冻结包后**必须同步改**成已接线断言（该夹具 `wlib` 无重复组 → 期望 exit 0 + `saved=false` 空计划），否则套件必红。② 重打包用 PyInstaller 6.21.0（见 `docs/guide/ONBOARDING.md`），重打后 `dist/SonicCheckCLI` 版本仍报 `3.2.0`（本批不发版不改版本号）。③ Step 4 建议补的 AC：dedupe 已 decided 组不纳入、`--search` 只筛候选不筛保留项、tag-write 省略=保持原值 / `""`=清空 / 未知字段 2 / `..` 13 / 非对象 2、安全模式 12 + reason、apply→undo 复原（dedupe 文件回原位、tag-write 标签复原）。④ Step 5 锚点：`app_controllers.py::_organize_tag_write`(:2742) / `_run_dedupe`(:3160) / `_run_quarantine`(:3690) / `on_restore`(:3228) / `_apply_cross_dup_quarantine`(:2305) |
| 不变量 | `core/analyzer.py` 零改动；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.2.0`（不发版不改）；`docs/skill/`、`ui-design-runs/` 仍禁入库（**禁止 `git add -A`**）；gitee 弃用不推（DEC-020）；提交用 `git -C $root commit -F <UTF8 无 BOM msg 文件>` |
| 门禁（2026-12-29） | Step 3 后 `tests/run_all.py` **61 套件全绿** exit 0；单跑：`test_ai_cli_protocol.py` 157、`test_ai_cli_phase2b.py` 86、`test_ai_cli_phase3.py` 313、`test_write_ops_core.py` 127、`test_plan_store.py` 82 全绿。另跑 Step 3 端到端冒烟（临时目录 + 隔离配置，不进套件）：dedupe plan→apply（移入 `_待清除/`，写还原清单）→ undo 文件回原位；tag-write plan→show-plan→apply（标签写入）→ undo 标签复原；安全模式 12 + `safe_mode_blocks_dedupe` / `safe_mode_blocks_tag_write`；未知字段 2 / `..` 13 / 非对象 2。**GitHub Actions**：main `2593d3f` tests run `52383601782` **success**（`fda6a98` 的 `52383469693` 也 success；`c983a9d` 起连续绿） |
| 外部动作（只能所有者做） | AtomGit 镜像 main 停在 `73f6941`（落后 9 个提交），需网页「项目设置 → 仓库镜像 → Pull → 立即同步」；本机连不上 atomgit.com（代理拒绝），`api.github.com` 可达 |
| 环境 | Windows 本机 `GARRETTFYNN4070`（PowerShell 7.6.4，**Bash 禁用**）；仓库 `D:\Dev\SoundProject\SonicCheck`；Python `C:\Program Files\Python311\python.exe`；跑测试 `$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'` |
| 下一步（推荐顺序） | ① **Step 4 验收**（CLI 侧收口：AC + 冻结冒烟 + 重打包 + `dev/audit_slots_dynamic.py`）；② Step 5 GUI 切服务层 + 加锁（独立提交）；③ Step 6 文档收尾；④ 全部做完后用一句「批准推送」推 origin + github，再由所有者在 AtomGit 点一次「立即同步」；⑤ v3.2.1 是否发版另议（当前拍板：不发版） |

## 四（续十八）、v3.2.1 补丁批次状态（2026-12-29，Step 0–4 已完成；Step 5–6 未开工）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.1 补丁批次（BL-027 已修 + BL-005 CLI 写面已接线并验收）；本批不发版（所有者批注「先不发版」）；权威任务书 `../tasks/TASK_v3.2.1_BL-027与BL-005.md` |
| 分支 / 提交 | main HEAD = `e32085c`（Step 4，本地未推送）；链：`3d734c4`→`c983a9d`→`38f3458`→`3aad81f`→`c61fea0`→`fda6a98`→`2593d3f`→`a8cbff8`（以上已推送 origin + github）→`e32085c`（Step 4，本地待批准推送）；AtomGit main 仍停 `73f6941`（推送后落后 12 个提交） |
| Step 进度 | Step 0 ✅ 只读勘察（§11）｜Step 1 ✅ BL-027 修复｜Step 2 ✅ 服务层（`38f3458`）｜Step 3 ✅ CLI 接线（`c61fea0`）｜**Step 4 ✅ 验收（`e32085c`）**｜**Step 5 ⏳ 未开工**（Q7：GUI `on_dedupe` / `_run_quarantine` / `_organize_tag_write` 切服务层 + 加锁，独立提交独立门禁）｜**Step 6 ⏳ 未开工**（`WRITE_SERVICE.md` / `AI_CLI.md` / `BACKLOG.md` / handoff / README / `使用说明.txt`；本批不发版，不写 release notes） |
| Step 4 落地（`e32085c`） | `tests/test_ai_cli_phase3.py` 新增 `t_bl005_dedupe` / `t_bl005_tag_write`（在 `t_filters_and_extras` 之前调用；313 → **373 项**：dedupe plan→show-plan→apply→undo 复原、已人工决定组不纳入、`--search` 只筛候选、`--rel-path` / `--verdict`、安全模式 12 + reason；tag-write 省略=保持原值 / `""`=清空 / 无变化进 skipped / 未知字段 2（`unknown_fields`）/ `..` 13 / 库外绝对路径 13 / 非对象·空对象·布尔值·同文件重复 2 / 清单不存在 13 / 缺 `--edits-json` 2 / 安全模式 12 + reason）；`tests/test_ai_cli_frozen.py` 旧断言「plan dedupe → exit 2 / `E_NOT_IMPLEMENTED`」改为已接线断言（`wlib` 无重复组 → exit 0 / `saved=false` / `plan_id=null` / `groups_total=0`），并新增 `build_dup_lib` 夹具 + 冻结 dedupe（plan→apply `--expect-digest`→undo 回原位）与冻结 tag-write（ffmpeg 合成 flac → plan→apply→undo 标签复原）两条链路 + capabilities BL-005 声明断言（41 → **48 项**）；冻结包已重打（`python -m PyInstaller --noconfirm SonicCheckCLI.spec`，PyInstaller 6.21.0 → `dist/SonicCheckCLI` **113 文件 / 51.3MB / 不带 ffmpeg**，`version` 仍报 `3.2.0`） |
| 口径提醒 | ① CLI `undo` dedupe 只走 journal 反向移动，**不回删** `_待清除/.restore_map.json`（manifest 是持久记账；死条目由 GUI「还原清除」`build_restore_plan` 自动清理）——对比业务文件时排除它；② 冻结 tag-write 链路需本机 ffmpeg（源解释器 `find_ffmpeg()` 合成 flac），找不到时打印跳过不失败（CI windows-latest 有 ffmpeg，phase2b 已依赖）；③ 冻结 exe `APP_VERSION` 仍 `3.2.0`，不带 ffmpeg（Q8 不变）；④ Step 4 的 AC 在 phase3 里用 marks 直接写库（`kind=duplicate` / `status=keep`）造「已人工决定」组，未引入新夹具文件 |
| 门禁（2026-12-29 Step 4 后） | `test_ai_cli_phase3.py` **373/373**；`test_ai_cli_frozen.py` **48/48**；`tests/run_all.py` **61 套件全绿 exit 0**；`dev/audit_slots_dynamic.py` **60 入口**无异常 exit 0；`core/analyzer.py` 零改动；`APP_VERSION=3.2.0` / `ENGINE_VERSION=1` / `SCHEMA_VERSION=6`（本批不发版不改版本号） |
| 不变量 | `docs/skill/`、`ui-design-runs/` 仍禁入库（**禁止 `git add -A`**）；gitee 弃用不推（DEC-020）；提交用 `git -C $root commit -F <UTF8 无 BOM msg 文件>`；推送 / 发版另行批准 |
| 环境 | Windows 本机 `GARRETTFYNN4070`（PowerShell 7.6.4，**Bash 禁用**）；仓库 `D:\Dev\SoundProject\SonicCheck`；Python `C:\Program Files\Python311\python.exe`；跑测试 `$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'` |
| 下一步（推荐顺序） | ① **Step 5（Q7）** GUI 去重 / 写标签 / 隔离入口切服务层 + 加锁（锚点 `app_controllers.py::_organize_tag_write`(:2742) / `_run_dedupe`(:3160) / `_run_quarantine`(:3690) / `on_restore`(:3228) / `_apply_cross_dup_quarantine`(:2305)；`tests/test_gui_write_ops.py` 扩项；独立提交独立门禁）；② Step 6 文档收尾（`WRITE_SERVICE.md` / `AI_CLI.md` / `BACKLOG.md` / handoff / README / `使用说明.txt`；不发版不写 release notes）；③ 说「批准推送」后推 origin + github（`e32085c` 及后续），所有者在 AtomGit 点一次「立即同步」；④ v3.2.1 是否发版另议（当前拍板：不发版） |

## 四（续十九）、v3.2.1 补丁批次状态（2026-12-29，Step 0–5 已完成；Step 6 未开工）——**已被续二十更新**

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.1 补丁批次（BL-027 已修 + BL-005 CLI 写面已接线并验收 + Q7 GUI 三入口已切服务层并加锁）；本批不发版（所有者批注「先不发版」）；权威任务书 `../tasks/TASK_v3.2.1_BL-027与BL-005.md`（§10 已记 Step 5） |
| 分支 / 提交 | main HEAD = `98b3add`（Step 5，**本地未推送**）；链：`3d734c4`→`c983a9d`→`38f3458`→`3aad81f`→`c61fea0`→`fda6a98`→`2593d3f`→`a8cbff8`（已推送 origin + github）→`e32085c`（Step 4）→`085bf80`（Step 4 记录）→`98b3add`（Step 5）——后三者均本地待批准推送；AtomGit main 仍停 `73f6941`（推送后落后 15 个提交） |
| Step 进度 | Step 0 ✅ ｜Step 1 ✅ BL-027 ｜Step 2 ✅ 服务层 ｜Step 3 ✅ CLI 接线 ｜Step 4 ✅ 验收（`e32085c`）｜**Step 5 ✅（`98b3add`）**｜**Step 6 ⏳ 未开工**（`WRITE_SERVICE.md` / `AI_CLI.md` / `BACKLOG.md` / handoff / README / `使用说明.txt`；不发版不写 release notes） |
| Step 5 落地（`98b3add`，6 文件 +951/−153） | **core/write_ops.py**：公开 `move_ops_to_items(ops)`；`apply_plan(..., batch_kind="")` / `_apply_tag_write(..., batch_kind="")` 让批次表 kind 与 journal action 解耦（留空时 dedupe 非安全模式记 `"dedupe"`，其余同 `journal_action`；显式传入可记 `"quarantine"`）；tag-write `with_results` 行加 `backup`；`__all__` 补三项。**app_controllers.py**：`_organize_tag_write` / `_run_dedupe` / `_run_quarantine` 改调 `write_ops.plan_tag_write` / `plan_dedupe` / `move_ops_to_items` + `apply_plan`，三入口全部套 `_write_lock`（对话框/预览在锁外；新增 `_write_settings()` 返回 `source="gui"` 设置不读注册表；`db is None` 保留旧降级路径仍持锁；`_run_quarantine` 返回成功移入数，`_apply_cross_dup_quarantine` 按返回值累计）。`on_restore` **未改**（Q7 只点名三入口；Q-02 已知边界留 Step 6 `WRITE_SERVICE.md` 锁矩阵写明）。**测试**：`tests/test_gui_write_ops.py` 42 → **78**（C1–C8 重写、F3、G3/G4、H5–H10 无状态库降级三入口、I1–I9 去重、J1–J9 隔离、K1–K6 真实写标签端到端含撤销）；`tests/test_write_ops_core.py` 127 → **133**（K6b/K11b dedupe 批次 kind、K11c–K11e、K18b） |
| 口径修正 / 坑（已修） | ① `apply_plan` dedupe 批次 kind 由误记 `"move"` 修正为 `"dedupe"`（`BATCH_KIND_LABELS` 无 `"move"`，回执无中文标签；`journal_action` 仍 `"move"` 不变）；隔离区处置记 `"quarantine"`。② `plan_*` 草稿**不含 `root`**（CLI 由 `plan_store.create_plan` 注入）——GUI 直接 `apply_plan` 前必须 `draft["root"] = root`，否则去重 `record_restore_map` 写相对 `""` 路径抛 `OSError` 被 `notes` 吞掉、**静默丢还原清单**（tag-write 备份 rel 退化）；K11c–K11e 守此不变量。③ `tests/test_theme_p2b.py` 复现与 BL-027 同类退出阶段偶发 `0xC0000005`（全量门禁 1 次 + 单跑 5 次 1 次，断言均 54/54）→ 按 BL-027 同一「控件 → 设置」显式释放顺序收尾，修后 10/10 exit 0。④ 冻结包按最新源码重打：`dist/SonicCheckCLI` **113 文件 / 51.3MB / 不带 ffmpeg**，`version` 仍 `3.2.0`；`tests/test_ai_cli_frozen.py` 增冻结 receipts dedupe 批次 kind/标签断言（48 → **49**） |
| 门禁（2026-12-29 Step 5 后） | `test_gui_write_ops.py` **78/78**、`test_write_ops_core.py` **133/133**、`test_receipts.py` 63/63、`test_cross_ui.py` 43/43、`test_file_ops.py` 32/32、`test_journal_undo.py` 全绿、`test_ai_cli_phase3.py` **373/373**、`test_ai_cli_frozen.py` **49/49**（重打后）、`test_theme_p2b.py` 10/10 exit 0；`tests/run_all.py` **61 套件全绿 exit 0**；`dev/audit_slots_dynamic.py` **60 入口**无异常 exit 0 |
| 不变量 | `APP_VERSION=3.2.0`（不发版不改）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`；`core/analyzer.py` 零改动；`cli/` 无 Qt import；服务层 Qt-free 不 import `cli/`；`docs/skill/`、`ui-design-runs/` 仍禁入库（禁止 `git add -A`）；gitee 弃用不推 |
| 未决 / 外部动作 | ① 推送待批准：本地积压 `e32085c`、`085bf80`、`98b3add` + 本次 docs 提交；推送后所有者在 AtomGit 网页点一次「立即同步」；② v3.2.1 发版拍「先不发版」，Step 6 不写 release notes；③ CLI `undo` dedupe 不回删 `_待清除/.restore_map.json`（Step 4 已登记，用户未回应，可不改）；④ `on_restore` 仍不加锁（Q-02 边界） |
| 下一步 | **Step 6 文档收尾**：`WRITE_SERVICE.md`（as-built + 锁矩阵 + 新 kind）、`AI_CLI.md`（子命令表 / 错误码 / `planned_subcommands` 清空）、`BACKLOG.md`（BL-005 / BL-027 状态）、README / `使用说明.txt`（命令面变化）、handoff 收口；完成后回「批准推送」再推 origin + github |

## 四（续二十）、v3.2.1 补丁批次收口（2026-12-29，Step 0–6 全部完成；**已推送 origin + github 并 AtomGit 同步，四端对齐 `62692bc`、CI success**，本批不发版）

> 后续更新：v3.2.2 收尾小批已清掉本节未决 ②③④（restore_map / 三入口补锁 / PRD #7 回写），见下方「续二十一」。

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.1 补丁批次 = BL-027（已修）+ BL-005（`plan dedupe` / `plan tag-write` + Q7 GUI 三入口已落）；**Step 0–6 全部完成于本地 `main`**；所有者拍板「**先不发版**」（不写 `docs/release/release_notes_v3.2.1.md`，不改 `APP_VERSION`）；权威任务书 `../tasks/TASK_v3.2.1_BL-027与BL-005.md`（§10 已补 Step 6 行） |
| 分支 / 提交 | Step 6 提交 `f488393`（文档收尾）+ 记录 `62692bc`；本地链：`3d734c4`→`c983a9d`→`38f3458`→`3aad81f`→`c61fea0`→`fda6a98`→`2593d3f`→`a8cbff8`→`e32085c`→`085bf80`→`98b3add`→`a17453d`→`f488393`→`62692bc`（**全部已推送 origin + github**）；2026-12-29 由 AI 代操作 AtomGit「仓库镜像 → Pull → 立即同步」成功，`git ls-remote` 四端一致 `62692bc`；GitHub Actions `tests` run 52416454646 success；文档回填提交 `bd5cc4c` 已推 origin + github，但 AtomGit 第二次同步被平台限流（提示 115 分钟后再试），**AtomGit 暂停 `62692bc`、落后 1 个文档提交**，冷却后需补一次「立即同步」 |
| Step 进度 | Step 0 ✅ ｜Step 1 ✅ BL-027（`c983a9d`）｜Step 2 ✅ 服务层（`38f3458`）｜Step 3 ✅ CLI 接线（`c61fea0`）｜Step 4 ✅ 验收（`e32085c`）｜Step 5 ✅ GUI 三入口 + 加锁（`98b3add`）｜**Step 6 ✅ 文档收尾（`f488393`）** |
| 推送与外部动作 | ✅ 2026-12-29 所有者「批准推送」：`e32085c..62692bc` 已推 origin（华为云，`a8cbff8..62692bc`）+ github（`a8cbff8..62692bc`）；✅ AtomGit 同步已由 AI 在已登录浏览器执行：项目 `probe427/SonicCheck` → 项目设置 → 仓库镜像 → Pull → 立即同步 → 同步成功（页面显示「更新于刚刚」），`git ls-remote` 核验 main `62692bc`；✅ CI `tests` run 52416454646 success；本机到 atomgit.com 网络实测可达（HTTP 200）；⚠️ 回填文档提交 `bd5cc4c` 推 origin+github 后，AtomGit 二次同步被限流（「请勿频繁操作，请115分钟后再试」），冷却后补点一次「立即同步」即可 |
| Step 6 文档改动 | ① `docs/design/WRITE_SERVICE.md` 升 **v1.6**：状态头 + §2 非目标 + §3.1 新入口（`plan_dedupe` / `plan_tag_write` / `move_ops_to_items` / `apply_plan(batch_kind)`）+ §3.3 锁矩阵（GUI 三入口 ✅、剩余边界 `on_restore` / `on_playlist` / 格式解锁）+ §3.5 命令面（四子命令）+ §4 偏差 #7 标注已消除 + §5 测试表（133 / 373 / 49 / 78 / 61 套件 / 60 入口）+ §13.7 Q-02 更新 + 新增 **§14 v3.2.1 实施记录**（14.1 服务层 / 14.2 CLI / 14.3 GUI / 14.4 测试门禁 / 14.5 不变量与未决）。② `docs/design/AI_CLI.md` 全面回写：标题 / 摘要 / 状态验收数值（protocol 157、phase3 373、frozen 49、write_ops_core 133、plan_store 82、gui 78、settings 46、wlock 32；冻结包 51.3MB / 113 文件；`APP_VERSION=3.2.0`，v3.2.1 未发版）/ 目录职责（`cli/tag_edits.py`、`discover_dup_groups`、`plan.py` 分支、`write_ops` 新入口、`app_controllers` 八处、spec 已入库）/ 命令表与 `capabilities`（四子命令、`planned_subcommands={}`、`available` 四子命令、`not_implemented=[]`）/ 新增 `plan dedupe` 与 `plan tag-write` 整节（参数、口径、data、错误面）/ `apply`（journal_action `move` / `tag_write`、批次 kind、还原清单、备份恢复）/ 错误码表（`E_NOT_IMPLEMENTED` 无命令到达；12 增 `safe_mode_blocks_dedupe` / `safe_mode_blocks_tag_write`；13 增 `--edits-json` 错误面）/ GUI 八处写入口节 / 写操作数据流 / 关键决策 10、12、26、28、33 更新 + 新增 34、35 / 边界与失败模式（dedupe / tag-write 8 行）/ 已知遗留（BL-027 已修、BL-005 已闭环、Q-02 余量、restore_map 遗留、冻结包大小）/ PRD 偏差 #7 标注 / 验证方式与示例（去 `E_NOT_IMPLEMENTED`，补 `--edits-json`）。③ `docs/tasks/BACKLOG.md`：顶部追加 v3.2.1 增量块；总览 A/B 行更新；BL-005 状态改「已闭环 @v3.2.1（代码 / 测试 / 文档已落，未发版）」+ 详情；BL-027 状态改「已修复（v3.2.1 本地提交 `c983a9d`，本批先不发版）」+ 记 `test_theme_p2b.py` 同类修复（`98b3add`）。④ `README.md`：`plan` 命令行扩四子命令；原「dedupe / tag-write 未实现」注改为「v3.2.1 补丁批次（源码已落、未发版；当前正式发布版本仍为 v3.2.0）」；写锁 bullet 改 GUI 八处；安全模式加 dedupe / tag-write；退出码 2 行注明 `E_NOT_IMPLEMENTED` 无命令到达；M18 补一句 v3.2.1 源码增量（保留 v3.2.0 正式发布口径与下载字样，未触碰 `test_release_notes` 断言）。⑤ `使用说明.txt`：18 命令列表改 `plan rename|organize|dedupe|tag-write` + v3.2.1 未发版说明 + dedupe / tag-write 一行口径 + 退出码 2 注 + 示例追加两条。⑥ `docs/guide/ONBOARDING.md`：AI CLI 行改四子命令（dedupe / tag-write 标 v3.2.1 未发版）+ GUI 八处写入口 + `SonicCheckCLI.spec` 已入库 + `app_controllers` 补 v3.2.1 三入口 + 在办批次补 v3.2.1 状态；⑦ `docs/tasks/TASK_v3.2.1_BL-027与BL-005.md`：状态行改「Step 0~6 全部完成（本地待推）、先不发版」；§10 补 Step 6 行与卡点更新 |
| 门禁（2026-12-29 Step 6 后） | Step 6 为纯文档：`tests/test_theme_review_fixes.py`（含 `test_release_notes` README 断言）通过；文档改动不触碰代码与测试；沿用 Step 5 实测：`tests/run_all.py` **61 套件全绿 exit 0**、`dev/audit_slots_dynamic.py` **60 入口**无异常；`tests/test_write_ops_core.py` 133/133、`test_gui_write_ops.py` 78/78、`test_ai_cli_phase3.py` 373/373、`test_ai_cli_frozen.py` 49/49、`test_ai_cli_protocol.py` 157/157、`test_plan_store.py` 82/82、`test_settings_reader.py` 46/46、`test_wlock.py` 32/32 |
| 不变量 | `APP_VERSION=3.2.0`（不发版不改）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`；`core/analyzer.py` 零改动；`cli/` 无 Qt import；服务层 Qt-free 不 import `cli/`；`docs/skill/`、`ui-design-runs/` 仍禁入库（禁止 `git add -A`）；gitee 弃用不推 |
| 未决 / 外部动作 | ① v3.2.1 是否发版另议（当前拍板先不发版，要发另写发版任务书）；② CLI `undo` dedupe 不回删 `_待清除/.restore_map.json`（死条目由 GUI「还原清除」打开时 `build_restore_plan` 自动清理，Step 4 已登记）；③ `on_restore` / `on_playlist` / 格式解锁产出仍不加锁（Q-02 余量）；④ PRD v1.3 偏差 #7 正文是否回写未定（文档已在 WRITE_SERVICE §4 / AI_CLI 偏差表标注「v3.2.1 已消除」） |
| 下一步（推荐顺序） | ① 已完成：推送 origin + github + AtomGit 同步 + CI success（四端一致 `62692bc`）；② v3.2.1 是否发版：建议**先不发版、观察一轮**（发则另写发版任务书并另行批准，同时顺带回写 README 版本块 / 使用说明标题 / release notes v3.2.1）；③ 若继续开发：推荐开小批 v3.2.2 清遗留（`on_restore`/`on_playlist`/格式解锁补锁、CLI undo 清 restore_map、PRD #7 正文回写），之后单独立批 BL-008（二态→六态契约迁移），BL-006（LLM 建议层）排后，BL-022 纯流程活可插空 |

## 四（续二十一）、v3.2.2 收尾小批收口（2026-12-29，Step 0–3 全部完成；**本地提交、未推送、先不发版**）

| 项 | 状态 |
|---|---|
| 在办批次 | v3.2.2 收尾小批（Q-02 余量三入口补锁 + undo dedupe/隔离区清理 restore_map + 撤销 restore 回补方向修正 + PRD 偏差 #7 正文回写）；**Step 0–3 全部完成于本地 `main`**；所有者拍板「**先不发版**」（不改 `APP_VERSION`、不写 release notes、不重打包）；权威任务书 `../tasks/TASK_v3.2.2_收尾小批.md`（§10 已回填） |
| 分支 / 提交 | 本地链：`b323a67`（Step 0 任务书）→`f036d67`（Step 1 GUI 三入口补锁）→`de0fc7e`（Step 2 restore_map 清理 + 方向修正）→`2f71e93`（Step 3 门禁稳健性修复）→`85a0578`（Step 3 文档收尾）→记录提交；**全部未推送**，四端（origin / github / AtomGit）仍停在 `ad7b330`（v3.2.1 推送 + 同步后的文档回填状态） |
| Step 进度 | Step 0 ✅ 任务书｜Step 1 ✅ GUI 余量三入口补锁（`f036d67`）｜Step 2 ✅ undo dedupe/隔离区清 restore_map + 撤销 restore 方向修正（`de0fc7e`）｜**Step 3 ✅ PRD 回写 + 文档收尾 + 全量门禁** |
| 代码改动 | `core/deduper.py::build_restore_plan(clear_dir, *, prune=True)`（`prune=False` 只读预览）；`app_controllers.py` `on_restore` / `on_playlist` / `on_unlock` 补锁（`on_unlock` 向 `UnlockDialog` 注入 `lock_factory`）；`widgets/unlock_dialog.py` `lock_factory` + `_acquire_write_lock` / `_release_write_lock`（`_on_start` 取锁失败不启动 worker、`_on_finished` / `reject` 幂等放锁）；`core/write_ops.py` 新增公开 `prune_dedupe_restore_map(db, undo_batch_id, selected_journal_ids=None)`，`undo_batch` 对 `kind in ("dedupe","quarantine")` 撤销成功后清理；`app_controllers.py::_finish_undo_side_effects` 同口径并修正撤销 `restore` 批次回补清单方向为 `(dst, src)`。**GUI 写入口共 11 处、11/11 全部持锁，无未加锁入口**；不动判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.2.0`）；不扩 CLI 命令面 / 错误码 / 表结构 |
| 测试 | `tests/test_gui_write_ops.py` **90/90**（78 → 90；L1–L9 + L2b/L2c/L2d，`_Box.addButton` 返回带 `.text()` 的 `_BoxButton`）；`tests/test_write_ops_core.py` **136/136**（133 → 136；K11f/K11g/K11h）；`tests/test_ai_cli_phase3.py` **374/374**（373 → 374；`t_bl005_dedupe` 补 undo 后 `.restore_map.json` 删除断言）；`tests/test_ai_cli_protocol.py` 157/157、`tests/test_ai_cli_frozen.py` 49/49（未重打包，`dist/SonicCheckCLI` 仍 v3.2.1 Step 5 的 113 文件 / 51.3MB / 不带 ffmpeg）、`tests/test_wlock.py` 32/32、`tests/test_plan_store.py` 82/82、`tests/test_settings_reader.py` 46/46 不变 |
| 门禁（2026-12-29 Step 3 实测） | `tests/run_all.py` **61 套件全绿 exit 0**；`dev/audit_slots_dynamic.py` **60 入口无异常**；首轮全量暴露 2 处门禁问题并**已修**：① `tests/test_receipts.py` restore 侧效应夹具用假 undo 行 `src=newA, dst=oldA`（与 `core/journal.py::execute_undo` 真实方向相反），按真实口径改 `src=oldA, dst=newA`（断言仍 `{"newA":"oldA"}`），63/63；② `tests/test_play_local.py` 14/14 断言后退出阶段偶发 `0xC0000005`（单跑 1/5 复现，BL-027 同类），按「显式释放 `w/rt/sp` + `sendPostedEvents(DeferredDelete)`」修，修后连续 10/10 exit 0；③ `tests/test_theme_p3.py`「淡入结束清理透明特效」固定 `qWait(180)` 满套件负载下偶发超时（第二轮全量 1 次），改轮询至多 2s，46/46 稳定。修后第三轮全量 `61/61` 通过、`audit_slots_dynamic.py` 60 入口无异常 |
| 文档改动 | ① `docs/tasks/PRD_v3.2.0_AI接入CLI.md` 升 **v1.4**（偏差 #7 正文回写：状态行 / §0 ② / §0 默认口径 / §2.1 B-06 / §6 F-2 步骤 1 / §8 表第 6 行 / 变更记录）。② `docs/design/WRITE_SERVICE.md` 升 **v1.7**（§3.3 锁矩阵 11/11 全 ✅；§4 / §7 / §13.7 / §14.2–§14.5 更新；新增 §15 实施记录）。③ `docs/design/AI_CLI.md`（GUI 十一处写入口整节、决策 26/35 更新 + 新增决策 36、边界表 / 已知遗留 / 偏差 #7 / 计数 / 改动指引 §15）。④ `docs/tasks/BACKLOG.md`（顶部 v3.2.2 增量块；总览 A 行；BL-005 遗留标已闭环 @v3.2.2）。⑤ `README.md`（v3.2.2 未发版段；写锁 bullet 11 处全持锁；M18 补注）。⑥ `使用说明.txt`（写操作三步走段补 v3.2.2 说明）。⑦ `docs/guide/ONBOARDING.md`（AI CLI 行 / `app_controllers` 行 / 在办批次补 v3.2.2）。⑧ `docs/tasks/TASK_v3.2.2_收尾小批.md` §5 Q4/Q5、§6、§7、§10 回填。⑨ 本文件续二十标注 + 续二十一 |
| 不变量 | `APP_VERSION=3.2.0`（不发版不改）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`；`core/analyzer.py` 零改动；`cli/` 无 Qt import；服务层 Qt-free 不 import `cli/`；锁语义不变（空 root / 被占 / 不可用一律拒绝，绝不静默降级无锁写；确认 / 选择对话框在锁外；同进程禁止嵌套取锁）；不删业务文件；`docs/skill/`、`ui-design-runs/` 仍禁入库（禁止 `git add -A`）；gitee 弃用不推 |
| 未决 / 外部动作 | ① **推送待批准**：本地积压 `b323a67`、`f036d67`、`de0fc7e`、`2f71e93`、`85a0578` + 记录提交，未推；所有者说「批准推送」后推 origin + github，再在 AtomGit「仓库镜像 → Pull → 立即同步」并 `git ls-remote` 核验（平台约 2 小时冷却）② v3.2.1 / v3.2.2 是否发版另议（当前拍板先不发版，要发另写发版任务书，届时改 `APP_VERSION`、写 release notes、重打包）③ 下一批候选：BL-008（二态→六态契约迁移，单独立批）、BL-006（LLM 建议层）、BL-007（MCP）、BL-022（internal 记忆回写，可插空） |
| 关键坑 / 口径提醒 | ① `on_restore` 确认前必须 `prune=False` 只读预览（否则锁被占时仍写 manifest），确认后在锁内以默认 `prune=True` 重建；② `on_playlist` 的 `from widgets.playlist_dialog import PlaylistDialog` 是函数内导入，测试用模块级替换 + finally 恢复；③ `UnlockDialog` 的锁覆盖只从 `_on_start` 到 `_on_finished` / `reject()`，选文件阶段不占锁；④ undo 行口径：`src`=撤销前位置、`dst`=撤销后落点，故「撤销 restore 批次」回补清单需 `(dst, src)`；dedupe / quarantine 撤销清理只认成功 `undo` 行且 `src` 父目录为 `_待清除`；⑤ `_Box.addButton` 现返回 `_BoxButton`（带 `.text()`），`clickedButton()` 返回同一对象 |

---

## 续二十二、交接给新主脑席（2026-12-30）

| 项 | 说明 |
|---|---|
| 交接文档 | `docs/handoff/HANDOFF_新主脑席_2026-12-30.md`（交接任务书 + 附录「交接启动提示词」） |
| 交接时状态 | 正式版 v3.2.0；HEAD `af12387`（v3.2.2 本地 6 提交未推，外加本交接文档提交）；未发版；下一步等所有者转发顾问席审核意见 |
| 新主脑席首轮动作 | 只读核对 git 基线 → 读交接任务书与 §0 指定文档 → 复述基线 → 等顾问席意见与所有者拍板；未经批准不改文件/不提交/不推送/不发版 |


---

## 续二十三、顾问席评审 → 计划 v0.2 → 三份文档 + 同步收口（2026-12-30）

| 项 | 说明 |
|---|---|
| 触发 | 所有者转发顾问席评审结论（「有条件通过」）→ 2026-12-30 回复「按推荐」（拍板 A–E 全采纳） |
| 拍板 A–E | A 路线：P0 收口 → v3.2.2 合并发版 → BL-008 只放行 Step 0 → BL-006 / 007 排后；B 批准推送；C 正式号 **v3.2.2**（v3.2.1 + v3.2.2 合并，不补发 v3.2.1），先做到「重打双包 + 哈希 / 文档一致性校验」，tag / Release 另批；D BL-008 Step 0 按评审推荐预确认；E 批准写三份文档 |
| 三份文档 | `docs/tasks/PLAN_v0.2_后续计划.md`（提交 `416fd0a`）、`docs/tasks/TASK_v3.2.2_合并发版.md`（`120ad2a`）、`docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md`（`b8cae8f`） |
| 推送与同步 | 已推 origin + github（`ad7b330..b8cae8f`）；AtomGit 镜像「Pull → 立即同步」（更新于刚刚）；`git ls-remote` 四端一致 `b8cae8f3eb4d8e7e9e75c8a74080e79ca7f506b6`；GitHub Actions `tests` success（run `52769632579`） |
| 现状口径修正（评审） | v0.1 的「二态 → 六态契约迁移」不准确：CLI `query --verdict` / `plan … --verdict` / `report` 已六态精确；GUI 表格筛选与导出范围为聚合（真无损侧 = 真无损 + 疑似升频；假无损侧 = 假无损 + 有损转码）；`export --format html` 与 GUI HTML 报告为旧二态（`is_fake`）；自然语言过滤二态（`is_fake` + `upscale_only`）；旧 CSV 二态列且只导 `STATUS_DONE` / `STATUS_DRM`（不含 error 行）；顶栏「真无损」计数卡为严格计数 |
| 下一步 | 按 `TASK_v3.2.2_合并发版.md` Step 1→5 执行（版本号 3.2.2 / 发布说明 / 文档同步 → 门禁复跑 → 重打 GUI + CLI → 冻结 49 + 冒烟 → 哈希一致性 → 推送 + CI + AtomGit）；**tag / Release 待所有者另行批准**；BL-008 只放行 Step 0 只读设计（已立任务书，待顾问复审） |

---

## 续二十四、v3.2.2 合并补丁发版 Step 1–5（2026-12-30；AtomGit 待冷却补同步）

| 项 | 说明 |
|---|---|
| 批准 | 所有者 2026-12-30「按推荐」拍板 A–E：路线 P0 收口 → v3.2.2 合并发版 → BL-008 只放行 Step 0；正式号 v3.2.2（v3.2.1 + v3.2.2 合并，不补发 v3.2.1）；先做到「重打双包 + 哈希 / 文档一致性校验」，**tag / Release 另批** |
| Step 1 | 提交 `5ae4f84`（release(v3.2.2)）：`APP_VERSION` / `_FALLBACK_APP_VERSION` → 3.2.2；新增 `docs/release/release_notes_v3.2.2.md`；README / 使用说明 / AI_CLI / WRITE_SERVICE / BACKLOG / ONBOARDING / INDEX 续二十三同步；`tests/test_theme_review_fixes.py` 54/54 |
| Step 2 | `tests/run_all.py` 首轮 60/61（唯一失败：冻结包 app_version 3.2.0 != 3.2.2，旧包所致）；`dev/audit_slots_dynamic.py` 60 入口无异常；重打包后复跑 `tests/run_all.py` **61/61 通过、退出码 0** |
| Step 3 | 重打包（`--noconfirm --clean`）：GUI `dist/SonicCheck` 290 文件 / 447.6 MB（含 ffmpeg / ffprobe）；CLI `dist/SonicCheckCLI` 113 文件 / 51.3 MB（不带 ffmpeg）；`tests/test_ai_cli_frozen.py` **49/49**；`SonicCheckCLI.exe version` → `app_version 3.2.2`；GUI offscreen 启动 8 秒存活；AC-P4-1 冒烟（zip 解压到中文 + 空格路径、cwd=`C:\`）doctor / version / scan / query --redact-paths / report html / export csv / duplicates / sentinel / plan rename → show-plan → apply --confirm → undo --confirm（改名后复原）/ 旧 `SonicCheck.exe --scan --out`（894 bytes CSV）全通过 |
| Step 4 | 组包 `dist/SonicCheck_v3.2.2_win64/`（顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`）→ `dist/SonicCheck_v3.2.2_win64.zip` **209,555,233 bytes**、SHA256 `F85F862151904D3629CB99306F6F03DCA481DA102A9A705E1CC16E0234B0F565`、403 条目 / 0 目录条目；提交 `7dcfc90` 回填 `release_notes_v3.2.2.md` 与 TASK §10 Step 0–4 |
| Step 5（部分） | 已推 origin + github（`b8cae8f..7dcfc90`）；GitHub Actions `tests` 对 `7dcfc90` success（run `163343420078`，14:46:34Z → 14:50:05Z）；**AtomGit 同步被平台冷却挡住**（「请勿频繁操作，请95分钟后再试」；上次同步 14:25Z、本次尝试 14:52Z），AtomGit 仍 `b8cae8f` —— 约 16:25Z / 00:25 CST 后补一次 Pull 同步并 `git ls-remote` 核验；**当前四端未一致**（local/origin/github 领先 AtomGit 3 个文档提交） |
| Step 6（待批） | 附注 tag `v3.2.2` → GitHub Release 草稿 → 上传 zip、核对 size / SHA256 → Publish → AtomGit Release + 附件 → 回填直链并再推、再同步——**须所有者另行批准** |
---

## 续二十五、v3.2.2 合并补丁发版 Step 5 补同步 + Step 6 tag / GitHub Release（2026-12-31；AtomGit Release 待冷却）

| 项 | 说明 |
|---|---|
| 批准 | 所有者 2026-12-30「按推荐」：批准按 `TASK_v3.2.2_合并发版.md` 推进（含 Step 6：tag `v3.2.2` → GitHub Release → AtomGit Release → 回填） |
| Step 5 补（00:35 CST） | 冷却结束后 AtomGit 镜像「Pull → 立即同步」一次通过；`git ls-remote` AtomGit main = `483da3616dc318ba58d04fdba15cf6dbcb32c597`，四端一致（local / origin / github / AtomGit）→ 门禁①过 |
| tag | 附注 tag `v3.2.2`（对象 `b12e7a69e3efc8a0ef1b991c71f7f79b9cb0e562` → commit `483da36`）已推 origin + github；AtomGit 侧待冷却后随镜像补同步 |
| GitHub Release | ✅ 已发布：id `504216046`、`published_at 2026-12-30T16:40:44Z`、Latest / Immutable；标题「SonicCheck v3.2.2 —— 写锁全覆盖 + 写面补齐（v3.2.1 + v3.2.2 合并补丁）」；资产 `SonicCheck_v3.2.2_win64.zip`，209,555,233 bytes，SHA256 `F85F862151904D3629CB99306F6F03DCA481DA102A9A705E1CC16E0234B0F565`，asset id `972814404`（state=uploaded，digest 一致）；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.2/SonicCheck_v3.2.2_win64.zip` HEAD 302 → HTTP 200、Content-Length 209555233、`application/octet-stream` |
| AtomGit 国内镜像 | main 已同步 `483da36`；**tag / Release / 同名附件未上架**：2026-12-31 00:46 CST「立即同步」被平台冷却拦截（「请勿频繁操作，请115分钟后再试」，上次同步 00:35 CST）→ 约 02:40 CST 后补同步（拉 tag）→ AtomGit OpenAPI 建 Release（`release_status=latest`、target `483da36`、正文同 GitHub Release）+ 上传同名附件 + 直链核验 → 回填 |
| 回填 | `release_notes_v3.2.2.md` 状态行 / 推送与一致性 / 下载区；本 INDEX 续二十五；`TASK_v3.2.2_合并发版.md` 状态行 + §10 Step 5 补 / Step 6；`BACKLOG.md` 顶部增量块；提交并推 origin + github |
| 待办 | ① AtomGit 冷却结束后：补同步（拉 `v3.2.2` tag）、AtomGit Release + 同名附件 + 直链核验、回填 attach id / 直链、再推 + 再同步；② `build.yml`（run `52793708516`）看结果（自动建 `v3.2.2-ci` 草稿，不发布不删）；③ BL-008 Step 0 设计稿待顾问席复审 |
---

## 续二十六、v3.2.2 发版收尾：AtomGit Release 上架 + 回填（2026-12-31 03:10 CST；Step 6 全部完成）

| 项 | 说明 |
|---|---|
| 触发 | 所有者 2026-12-31「继续Atomgit收尾」 |
| AtomGit 同步（03:03 CST） | 冷却结束，镜像页 Pull →「立即同步」→ 确定，一次通过：`main` = `97ed95e`、tag `v3.2.2`（`b12e7a6` → `483da36`）已拉取，四端 `main` 一致 `97ed95e` |
| AtomGit Release | ✅ 已上架（OpenAPI，临时经典令牌 `soniccheck-v322-release-temp`：用户只读 / 项目读写 / Repository 读写，其余禁止）：`tag_name=v3.2.2`、`target_commitish=483da36…`、`release_status=latest`、正文同 GitHub Release（7,816 字） |
| AtomGit 附件 | `SonicCheck_v3.2.2_win64.zip`：PUT 上传 HTTP 200（32 s）；attach id `515290`、type=attach、209,555,233 bytes、digest `sha256:f85f862151904d3629cb99306f6f03dca481da102a9a705e1cc16e0234b0f565` 一致；直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.2/SonicCheck_v3.2.2_win64.zip` HEAD HTTP 200、Content-Length 209555233、`application/zip`；`/releases/latest` = v3.2.2 |
| 令牌回收 | 网页删除成功（列表仅剩 `fynn-gitcode-mirror`）；删除后复测 `/api/v5/user` 200 → 401（约 1–2 分钟缓存生效）；本机临时令牌文件已删 |
| 回填 | `release_notes_v3.2.2.md`（状态行 / 推送与一致性 / AtomGit 下载区 attach id `515290` + 直链实测）；本 INDEX 续二十六；`TASK_v3.2.2_合并发版.md` 状态行→Step 0–6 全部完成 + §10 Step 6（补）；`BACKLOG.md` 顶部增量块；提交并推 origin + github → AtomGit 再同步 |
| 待办 | BL-008 Step 0 设计稿待顾问席复审（§4–§7 + 五个 Q：Q-B1/B2/G1/C1/H1）；`v3.2.2-ci` 草稿（id `504219209`）按先例不发布不删 |
---

## 续二十七、BL-008 Step 0 复审 → 任务书 v2 → Step 1（core+CLI）本地实施（2027-01-01；未提交、未推送；Step 2 / Step 3 未放行）

| 项 | 说明 |
|---|---|
| 触发 | 所有者 2026-12-31 指示「把 Step 0 设计稿整理成顾问席复审包」→ 提交复审；2027-01-01 回传顾问席意见（有条件通过，M-1~M-7）；随后指示「列出需要我决策的事项，其他按你推荐执行」→ 按推荐启动 Step 1（core+CLI）本地实施 |
| 复审基线 | `HEAD=fddb74fbf5a7ab66c57b0d743f42dceff8ce302f`（四端一致）；任务书 v1 blob `f79cf12a5fcbff2d480080b3c1861db28cc82fb3` 与复审包声明一致；未重开 Q-A1~A4 |
| 顾问席结论 | **有条件通过**（K-1 / K-2 / K-6 需修订；K-3 / K-4 / K-5 有条件通过；K-7 通过）；必须修改 M-1~M-7；逐 Q：Q-B1 同意 A（互斥 `E_BAD_ARGS`，details 固定 `param="--verdict-group"`、`conflict_with="--verdict"`）、Q-B2 同意 A（附 M-2 / M-3）、Q-G1 采用 A 加强版（双卡可见消歧「严格真无损」/「假无损侧」+ 可访问说明 `总曲目 = 严格真无损 + 疑似升频 + 假无损侧`）、Q-C1 同意 A（附 M-6）、Q-H1 同意 A（附 M-7）；**附条件放行 Step 1（core+CLI）**；M-5~M-7 登记为 Step 2 / Step 3 入场门；**不放行 Step 2 / Step 3，不授权提交、推送或发版** |
| 复审意见落地 | 任务书升级 v2：M-1~M-7 落入 §4 / §5 / §6 / §7 / §8 / §11（M-1 改正 M7 实际为 `not is_fake`、登记 GUI 导出行为修正；M-2 收紧六态聚合仅 `STATUS_DONE`、24bit/DR 优先、旧 `verdict_counts` 键形不变；M-3 CLI 适用面去 `report`、注明 `build_report_doc` 复用面；M-4 快照白名单 + phase2 / phase2b 回归 + Step 2 停点补「经批准再进 Step 3」；M-5~M-7 登记入场门）；复审包 `docs/reviews/REVIEW_v3.3.0_BL-008_Step0_顾问席复审包.md` §12 与附录回填、工作树描述修正；只读回读核验通过。实施前发现 md/html `cli_schema_version` 版本行会随 1.0→1.1 变化，任务书 §5.2 / §5.6 / §8 文案修正为「除 `cli_schema_version` 版本行外文本不变」 |
| Step 1 代码（本地未提交） | `core/verdicts.py`：新增 `VERDICT_GROUPS=("true_side","fake_side")`、`VERDICT_GROUP_KEYS`、`verdict_group_of`（仅 done 四态键，error/drm/过渡态/unknown 返回 `""`）、`verdict_group_counts`（固定键序，缺失按 0，extra 忽略）；旧 `verdict_counts` 未改。`cli/protocol.py`：`CLI_SCHEMA_VERSION` `1.0`→`"1.1"`。`cli/args.py`：query 与 plan rename/organize/dedupe 新增 `--verdict-group`（choices 两组；report/export 与 plan tag-write 无）。`query.py`：filters 回显 `verdict_group`、过滤、与 `--verdict` 互斥抛 `E_BAD_ARGS`（退出码 2，details 固定）。`_write.py`：`item_matches_filters` / `load_items` 增 `verdict_group` 形参并透传。`plan.py`：filters 回显、互斥校验、`_dedupe_draft` / `load_items` 透传。`report.py`：`build_report_doc` 新增 `verdict_group_counts`（同一行集派生；`report` envelope.data / `--out` JSON 与 `export --format json --out` 文件可见；md/html 正文与 export stdout data / csv / html 不含）。`capabilities.py`：conventions 新增 `verdict_groups`。`docs/tasks/PRD_v3.2.0_AI接入CLI.md` AC-P1-3 措辞修正 |
| Step 1 测试（本地未提交） | 新增共享 golden fixture `tests/golden_verdict_fixture.py`（六态 5 条 done + DRM 假文件 + 过渡态 + unknown + `06_priority_24bit_cutoff.flac` 验证 24bit/DR 优先于截止；`build_items` / `build_rows` / `build_library` / 常量）、`tests/bl008_snapshot_util.py`（16 键旧输出快照采集与归一化）、`tests/fixtures/bl008_step1_legacy_snapshot.json`（改代码前采集的 16 键基线，80994 bytes）、`tests/test_bl008_step1.py`（61 项：core / capabilities / query / report / export / plan / 白名单快照回归）；更新 `tests/test_ai_cli_protocol.py`（3 处协议版本断言 1.0→1.1）、`tests/test_ai_cli_phase3.py`（filters 精确断言含 `verdict_group: ""`）；`tests/test_ai_cli_frozen.py` 仍断言旧冻结 exe 1.0（未重建） |
| 测试结果（Python 3.11 `C:\Program Files\Python311\python.exe`） | `test_bl008_step1.py` **61/61**、`test_ai_cli_protocol.py` **157/157**、`test_ai_cli_frozen.py` **49/49**、`test_ai_cli_phase3.py` **374/374**、`test_verdicts_core.py` **63/63**、`test_ai_cli_phase1.py` **174/174**、`test_ai_cli_phase2.py` **87/87**、`test_ai_cli_phase2b.py` **86/86**；全量 `tests/run_all.py` **62 个测试套件全部通过**（以 Python 3.11 运行；默认 `python` 为沙箱 3.13 缺 PyQt6 / mutagen） |
| 文档同步 | 本 INDEX 续二十七；`docs/tasks/PLAN_v0.2_后续计划.md`（头状态 / §2 P0-A、P0-B、P1、P2 / §6 下一步）；`docs/tasks/BACKLOG.md` 顶部增量块 + BL-008 行；任务书 §10 实施记录 |
| 未决 / 待所有者拍板 | ① 本批（文档同步 + Step 1 代码 / 测试 / fixture）是否提交、拆几个提交；② 是否推送 origin + GitHub 并 AtomGit 同步；③ 是否放行 Step 2（GUI，入场门 M-5）；Step 3 需另行放行（入场门 M-6 + M-7）；④ 冻结 CLI exe 是否重建（本步未重建，frozen test 仍断言 1.0）；发版另批 |

---

## 续二十八、BL-008 Step 1 提交推送 → Step 2（GUI）本地实施与验收（2027-01-01；Step 2 未提交、未推送；Step 3 未放行）

| 项 | 说明 |
|---|---|
| 触发 | 所有者 2027-01-01 批复「批准提交」「批准推送」「放行 Step 2」；并决定冻结 CLI exe 留到 Step 3 总验收 / 发版前再重打 |
| Step 1 提交与推送 | 文档 `25d228c` + 代码 `10cc222`（Step 1 core+CLI，协议 1.1）；GitHub Actions `tests` run `53119711317` completed / success；AtomGit 镜像 Pull → 立即同步完成；`git ls-remote` 核验 origin / GitHub / AtomGit / gitcode 四端 main 一致 `10cc2220390d56166f0b1f8c6c4e6d2a7961eba5` |
| Step 2 实施（本地未提交） | `core/verdicts.py` 新增共享排序 / 谓词 / 文案常量（`VERDICT_SORT_KEYS`、`VERDICT_SORT_RANK`、`verdict_sort_rank`、`verdict_matches_filter`、`VERDICT_GROUP_LABELS`、`VERDICT_KEY_FILTER_LABELS`）；`widgets/result_model.py` 第 4 列共享排序 + `ResultProxyModel.set_verdict_filter` 精确过滤；`widgets/result_table.py` 新文案「真无损侧（含疑似升频）」「假无损侧（含有损转码）」+ 4 精确项（严格真无损 / 疑似升频 / 假无损（狭义）/ 有损转码），combo 宽度约束 + tooltip 防 1280 工具栏截断；`widgets/summary_bar.py` 双卡标题「严格真无损」/「假无损侧」+ 可见口径 label `口径：总曲目 = 严格真无损 + 疑似升频 + 假无损侧` + 可访问说明 / tooltip（保留 4 张 StatCard 与旧行为）；`app_controllers.py::_pick_scope` 统一按 `verdict_matches_filter` 判定并补 4 精确项（M-1：旧 `not is_fake` 的「仅真无损」废弃，严格真无损有意排除 DRM / error / 未完成行；其它 7 处调用兼容）；`core/query_filters.py` normalize 带 `verdict_key` + `matches` 支持 `verdict_keys` 白名单交集；`core/ai_advisor.py` `_QUERY_SYSTEM` 补 `verdict_keys` + `parse_query_reply` 白名单清洗；`widgets/guide_dialog.py` 文案同步；`tests/golden_verdict_fixture.py` detail 补全；`tests/test_cockpit_ui.py` 与 `dev/audit_slots_dynamic.py` 文案同步 |
| Step 2 新增测试 | `tests/test_bl008_step2.py` **55/55** 通过（核心共享排序 / 谓词 / 文案、ResultTable 筛选与搜索交集、第 4 列稳定六态排序、SummaryBar 双卡与口径、NL `verdict_keys` 清洗 / 交集 / 兼容、`_pick_scope` 与 M-1 CSV / HTML 两类导出回归） |
| 门禁结果（Python 3.11） | `test_theme_p1.py` 71/71、`test_theme_review_fixes.py` 54/54、`test_cockpit_ui.py` 74/74、`test_verdicts_core.py` 63/63、`test_cross_query.py` 48/48；全量 `tests/run_all.py` **63 个测试套件全部通过**；`dev/audit_slots_dynamic.py` **60 入口无异常** |
| 文档同步 | 本 INDEX 续二十八；`docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md` 头部 / §3 / §7 / §10；`docs/tasks/PLAN_v0.2_后续计划.md` 头状态 / §2 P2 / §6；`docs/tasks/BACKLOG.md` 顶部增量块 + BL-008 行；均本地工作树更新，未提交、未推送 |
| 未决 / 待所有者拍板 | ① 是否批准提交 Step 2（代码 / 测试 / 文档，拆几个提交）；② 是否批准推送 origin + GitHub 并 AtomGit 同步；③ 是否放行 Step 3（总验收，入场门 M-6 + M-7）；④ 冻结 CLI exe 按所有者决定留到 Step 3 总验收 / 发版前再重打；发版另批；非套件 `dev/m46_gui_test.py` 仍为旧筛选文案 / 索引（未纳入门禁） |

---

## 续二十九、BL-008 Step 2 提交推送 → Step 3（总验收）本地完成（2027-01-01；Step 3 未提交、未推送、未发版）

| 项 | 说明 |
|---|---|
| 触发 | 所有者 2027-01-01 批复「批准提交」「批准推送」「放行 Step 3」（上轮建议的下下一步：Step 2 入库推送 + 放行总验收） |
| Step 2 提交与推送 | 两提交：`371fe16`（GUI 六态筛选 / 导出范围 / 双卡消歧 / NL `verdict_keys` + `tests/test_bl008_step2.py`）+ `265d8f4`（任务书 / PLAN / BACKLOG / INDEX 文档同步）；`git push origin main` 与 `git push github main` 成功；HEAD / origin main / github main = `265d8f44c2559638651060ba94eb0266e7fd69e1`；GitHub Actions `tests` run `53122066511` completed / success |
| AtomGit 同步 | 内置浏览器在 AtomGit 镜像页 `setting/mirror` 执行 Pull →「立即同步」→ 确认，被平台限流：「请勿频繁操作，请103分钟后再试」；`git ls-remote` 核验 `https://atomgit.com/probe427/SonicCheck.git` 与 `https://gitcode.com/probe427/SonicCheck.git` 的 `refs/heads/main` 仍为 `10cc2220390d56166f0b1f8c6c4e6d2a7961eba5`；未绕过限流，待冷却窗口后重试 |
| Step 3 CSV（M-6） | `core/csv_exporter.py`：新增 `CSV_VERDICT_COLUMNS=['verdict_key','verdict_label','verdict_group']`、`CSV_SIX_COLUMNS`（旧 17 + 3 = 20 列）、模式常量（`legacy` / `six`）与中文标签、`build_csv_rows(items, verdict_csv='legacy')`、`_validate_mode` / `_include_item` / `_verdict_cells`；legacy 输出与旧版逐字节一致（行集合 = done + DRM）；six 追加 3 列（key=`verdict_key(item)`、label=`VERDICT_LABEL_BY_KEY` 兜底「未知」、group 仅 `STATUS_DONE` 取 `verdict_group_of(key)` 否则空串），GUI six 行集 = done + DRM + 当前内存 error（`item_to_row` 新增 `STATUS_ERROR` 空白模板，仅文件名 / 完整路径），CLI six = done + DRM（无历史 error）。`cli/args.py` export 新增 `--verdict-csv legacy\|six`（默认 legacy，跟踪显式传入）；`cli/commands/export.py` 非 CSV 格式显式传 `legacy` 或 `six` 一律 `E_BAD_ARGS`（`details.param="--verdict-csv"`），省略时照常忽略；export stdout data 未加新字段（旧快照不变） |
| Step 3 GUI CSV 导出 | `app_controllers.py::on_export_csv` 在「有 done 行」检查之后、`QFileDialog` 之前用 `QInputDialog.getItem` 选择导出模式：选项「旧版兼容（旧列＋旧行集合）」「六态完整（追加 verdict_key / verdict_label / verdict_group）」，默认第 0 项「旧版兼容」、不可编辑；取消直接 return 不写文件；映射到 `export_csv(items, path, verdict_csv=...)`；其它导出函数与旧 7 处 `_pick_scope` 调用不受影响 |
| Step 3 HTML（M-7） | `core/html_report.py` 新增 `_six_summary_section(items)`：旧 6 卡 DOM / 文案 / 计数、`fake-row` / `err-row` 类、证据卡标题逻辑、`_CSS` 均保持不变；在旧卡之后、`<h2>明细</h2>` 之前插入 `<section id="verdict-six-summary" data-section="verdict-six">`（全部 inline style），固定序 6 个 `<li data-verdict="<key>" data-count="N">`（含 0）、`六态合计 N（不含过渡态与 unknown）`、过渡态 `data-transitional` 与 other 计数（仅计数 >0 时输出）；明细每行加 `data-verdict="<verdict_key>"`（旧 class 保留） |
| Step 3 测试 | 新建 `tests/test_bl008_step3.py` **35/35**（core CSV legacy / six / error 空白模板 / 公式转义 / unknown 兜底 / DRM 一致性；CLI export 默认 legacy、显式 legacy 逐字节同、six 20 列与 golden 行、非 CSV `json` / `md` / `html` × `legacy` / `six` 6 个 `E_BAD_ARGS` 负例且不写文件、省略正常、`--verdict-csv=six` 等号形式、capabilities 声明；GUI 对话框选项 / current=0 / 不可编辑 / legacy / six 行集合 / 取消不写文件；HTML 旧 6 卡整块字符串不变、11 行 `data-verdict`、六态区计数 / 过渡态 pending=2 / `fake-row`=3 / `err-row`=5 / 证据卡标题含 `include_true_cards=True`、CLI export html 集成 12 个 `data-verdict`）；`tests/bl008_snapshot_util.py` 新增 `strip_step3_html_additions`；`tests/test_bl008_step1.py` export_csv 仍逐字节等于基线、export_html 剥离 Step3 批准新增后与基线逐键一致并断言新 section / `data-verdict` 存在（61/61）；`tests/test_bl008_step2.py` 补 `QInputDialog` fake（55/55）；`tests/test_ai_cli_frozen.py` 协议断言 1.1 + capabilities `--verdict-csv` / `--verdict-group` / `conventions.verdict_groups` + 冻结 `export six` 冒烟（51/51） |
| 冻结 CLI 重打 | 按所有者「留到 Step 3 总验收 / 发版前再重打」执行 `& 'C:\Program Files\Python311\python.exe' -m PyInstaller --noconfirm --clean SonicCheckCLI.spec`（PyInstaller 6.21.0 / Python 3.11.9）；`dist/SonicCheckCLI` **113 文件 / 51.3 MB**，不带 ffmpeg / ffprobe；`SonicCheckCLI.exe version` 报 `app_version=3.2.2`、`engine_version=1`、`schema_version=6`、`cli_schema_version=1.1`（APP_VERSION 未改） |
| 门禁结果（Python 3.11） | `test_bl008_step3.py` 35/35、`test_bl008_step1.py` 61/61、`test_bl008_step2.py` 55/55、`test_ai_cli_frozen.py` 51/51；受影响套件 `test_ai_cli_protocol.py` 157/157、`phase1` 174/174、`phase2` 87/87、`phase2b` 86/86、`phase3` 374/374；全量 `tests/run_all.py` **64 个测试套件全部通过**；`dev/audit_slots_dynamic.py` **60 入口无异常** |
| 文档同步 | 本 INDEX 续二十九；`docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md` 头部 / §3 / §7 / §10；`docs/tasks/PLAN_v0.2_后续计划.md` 头状态 / §2 P2 / §6；`docs/tasks/BACKLOG.md` 顶部增量块 + BL-008 行；`docs/design/AI_CLI.md`（协议 1.1 / `--verdict-group` / `verdict_group_counts` / `--verdict-csv` / HTML 六态区 as-built）；`docs/tasks/PRD_v3.2.0_AI接入CLI.md`（v1.5 + 新 AC）；`docs/design/VERDICT_STATES.md`（v3.3.0 BL-008 as-built）；新建 `docs/release/release_notes_v3.3.0.md`（待发版草稿，登记 M-1 行为修正）；均本地工作树更新，未提交、未推送。README 未改（测试仍锁「当前正式发布版本 v3.2.2」） |
| 未决 / 待所有者拍板 | ① 是否批准提交 Step 3（代码 / 测试 / 文档，拆几个提交）；② 是否批准推送 origin + GitHub，以及 AtomGit 冷却后同步；③ 是否发 v3.3.0（`APP_VERSION` / `_FALLBACK_APP_VERSION` 升版、README / 使用说明、打 tag、GitHub / AtomGit Release 另批）；④ 冻结 CLI 包内 `app_version` 仍报 3.2.2（因未升版），发版时统一；⑤ 非套件 `dev/m46_gui_test.py` 仍为旧筛选文案 / 索引（未纳入门禁） |

---

## 续三十、BL-008 v3.3.0 六态契约迁移发版完成（2027-01-01；Step 1–3 全部入库，v3.3.0 已发布）

| 项 | 说明 |
|---|---|
| 触发 | 所有者 2027-01-01 批复「批准提交」「批准推送」「放行 Step 3」并确认 v3.3.0 发版（升版本号、重打双包、更新 README/使用说明、打 tag、创建 GitHub / AtomGit Release、回填文档）；发版前同步更新非套件 `dev/m46_gui_test.py` |
| Step 3 提交与推送 | 两提交：`17d7ec2`（`feat(bl-008): Step 3 总验收——CSV 双模式、HTML 六态摘要与冻结协议 1.1`，含 `dev/m46_gui_test.py` 更新）+ `2f15b9a`（`docs(bl-008): Step 3 总验收记录、as-built 回写与 v3.3.0 发布说明草稿`）；`git push origin main` / `git push github main` 成功，GitHub Actions `tests` run `53142566684` completed / success；`dev/m46_gui_test.py` `py_compile` 通过，实际执行因缺 `samples/` 样本目录报 FileNotFoundError（仍为非套件本地脚本） |
| v3.3.0 发版准备 | `main_window.py::APP_VERSION` / `cli/runtime.py::_FALLBACK_APP_VERSION` 3.2.2 → 3.3.0；README（顶栏 v3.3.0、要点、下载区双链、AI CLI schema 1.1 / query / export 参数、M19）与 `使用说明.txt`（v3.3.0 标题、本版要点、示例）更新；`test_theme_review_fixes.py` 54/54；`test_bl008_step1.py` 同步快照 `app_version` 发版期望 61/61；全量 `tests/run_all.py` **64 套件全绿** exit 0；动态审计 60 入口无异常；`test_ai_cli_frozen.py` 51/51 |
| 重打包与发布包 | PyInstaller 6.21.0 / Python 3.11.9 `--noconfirm --clean`：GUI 290 文件 / 469,389,100 bytes（447.6 MB，含 ffmpeg/ffprobe）；CLI 113 文件 / 53,755,906 bytes（51.3 MB，不含 ffmpeg/ffprobe；`version` 报 3.3.0 / engine 1 / schema 6 / cli_schema 1.1）；stage `dist/SonicCheck_v3.3.0_win64` 403 文件 / 523,145,006 bytes；发布包 `dist/SonicCheck_v3.3.0_win64.zip` **204,859,259 bytes** / **403 entries / 0 dirs** / **SHA256 `DAE78E7411515A5805731DC8F2833C098E09E1910FEEFC3845480CB2F7E3D78F`** / testzip None |
| 解压冒烟 | 临时目录（中文 + 空格路径，cwd `C:\`）：`version` 3.3.0 / 1.1；`doctor --dir` healthy 9/9（ffmpeg 9.0.2 / ffprobe 8.1 同包识别 ok）；`query --verdict-group true_side` matched=2 returned=2；`report --format html --out` 3926 bytes；`export --format csv --verdict-csv six --out` 7 行（表头 + 6 数据行）、20 列（追加 `verdict_key,verdict_label,verdict_group`）；`SonicCheck.exe` offscreen 存活 8s |
| 发版提交与 CI | `36113a0` `release(v3.3.0): 升 3.3.0 并回填打包与验收数据` 推 origin + GitHub；`tests` run `53144045381` completed / success；`build` run `53144066512`（event tag `v3.3.0`）completed / success，自动生成 `v3.3.0-ci` 草稿 Release id `506498613`（按历史惯例不发布不删除）；附注 tag `v3.3.0` 对象 `8e72a441a65c84fea26b0f0ae802db4b5b3b0574` → commit `36113a0`，推 origin + GitHub |
| AtomGit 同步 | 内置浏览器 AtomGit 镜像页 Pull →「立即同步」→ 确认，一次通过（更新于刚刚）；`git ls-remote` 核验 `https://atomgit.com/probe427/SonicCheck.git` 与 `https://gitcode.com/probe427/SonicCheck.git`：main `36113a0`、tag `v3.3.0` → 附注 `8e72a44` → commit `36113a0`（origin / GitHub / AtomGit / gitcode 四端一致）；原有 mirror / release 两个 tab 保留未关 |
| AtomGit Release | 新建临时经典令牌 `soniccheck-v330-release-temp`（用户只读 / 项目读写 / Repository 读写，其余禁止；长度 24）；`POST https://atomgit.com/api/v5/repos/probe427/SonicCheck/releases` 创建并上架（tag `v3.3.0`、target `36113a0…`、name `SonicCheck v3.3.0 —— 六态契约迁移（BL-008）`、`release_status=latest`、正文同 release notes 文件；created_at `2027/1/1 21:23:15`）；`GET …/releases/v3.3.0/upload_url?file_name=SonicCheck_v3.3.0_win64.zip` → PUT（header 按返回，`Invoke-WebRequest -InFile`）HTTP 200；核验 `/releases/tags/v3.3.0` status latest、attach **id `524975`**、type attach、size 204859259、digest `sha256:dae78e74…3d78f`；`/releases/latest` = `v3.3.0`；页面 `/releases/tag/v3.3.0` 200；直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.3.0/SonicCheck_v3.3.0_win64.zip` HEAD 200 / Content-Length 204859259 / `application/zip`；临时令牌网页删除后旧令牌调 `/api/v5/user` 401（列表剩 `fynn-gitcode-mirror`），本机临时令牌与请求/响应文件已删 |
| GitHub Release | 用 `~/.git-credentials` 的 github token（仅作 Bearer 头，未打印）：Release id **`506494810`**、asset id **`983853990`**、size 204859259、state uploaded、digest 一致；PATCH 发布 draft=false / make_latest=true：`published_at 2027-01-01T13:25:07Z`、Immutable、页面 `https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.3.0`；`/releases/latest` = id `506494810`；`v3.3.0-ci` draft `506498613` 保留；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.3.0/SonicCheck_v3.3.0_win64.zip` HEAD 200 / Content-Length 204859259 / `application/octet-stream`；页面 200 |
| 文档回填 | 本 INDEX 续三十；`docs/release/release_notes_v3.3.0.md`（状态行 / 下载区 / 验收 / 已知问题补 Release id、attach id、CI 与直链实测）；`docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md`（头状态 / 版本 v2.2 / §10 发版行）；`docs/tasks/PLAN_v0.2_后续计划.md`（头状态 / §2 P2 / §6 第 5 项）；`docs/tasks/BACKLOG.md`（顶部 v3.3.0 已发布增量块 + BL-008 行改为已闭环 @v3.3.0（已发布））；均本地工作树更新，随后提交推送 |
| 后续 | 下一主线 = BL-006 LLM 建议层 → BL-007 MCP 适配层（BL-022 / BL-017 / BL-023 / BL-024 可插空）；`v3.3.0-ci` 草稿保留不发布不删；`%TEMP%` 下解压冒烟目录与日志待清理 |

---

## 续三十一、BL-006 v3.4.0 可选 LLM 建议层 Step 1–3 本地总验收（2027-01-01；未提交、未推送、未发版）

| 项 | 说明 |
|---|---|
| 触发 | 所有者 2027-01-01「6 个 Q 全按推荐，放行 Step 1」→ Step 1 顾问席复核通过后「确认放行 Step 2」→ Step 2 顾问席复核通过后「确认放行 Step 3」；基线 `main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`；任务书 `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md` §7 |
| Step 1（core） | `core/ai_client.py` 向后兼容（`AIError` 可选元数据；`chat(..., allow_redirects=True)` 默认不变；`_NoRedirectHandler`；结构化超时 / HTTP / 响应分类）+ 新增 Qt-free `core/ai_advise.py`（聚合白名单、严格响应解析、usage 三键清洗、错误分类、预检 / 预算、单次编排）+ `tests/test_bl006_step1.py` **109/109**；旧回归 37/37、57/57、49/49；顾问席只读复核 D1 通过、D2 建议放行 Step 2、D3 无保留项 |
| Step 2（CLI + 契约） | `CLI_SCHEMA_VERSION` 1.1→**1.2**；`advise` 新增 `--llm` / `--allow-network`（默认关闭零读取 / 零网络；单 flag `E_BAD_ARGS` 2，发生在连接数据库 / 读配置前）；4 个 LLM 码共 **29 码**（退出码均 21）；预检 / 预算 exit 21，运行期超时 / 429 / 503 / 401 / 400 / 302 / 非法响应 exit 0 + 规则回退 + 固定 warning；`llm_advisory` 独立字段 `cli.advise.llm/1.0`；`advise` 例行日志移除 root 绝对路径；`capabilities.conventions.llm_advise` + `safety.llm_*`；PRD v1.6 与 `docs/design/AI_CLI.md` 契约同批先行；`tests/test_bl006_step2.py` **118/118**（本地 mock HTTP、真实双 trap 302 A=1 / B=0、spy 零读取、递归白名单 + canary、健康库只读、损坏库双副本相对基线）；`test_ai_cli_protocol.py` 158/158、`test_bl008_step1.py` 61/61；旧 CLI 回归 phase1 174/174、phase2 87/87、phase2b 86/86、phase3 374/374；顾问席独立复核 D1 通过、D3 无保留项、D2 建议放行 Step 3；M-5~M-8 硬门通过 |
| Step 3（总验收） | 新增 `tests/test_bl006_step3.py` **26/26**（只测冻结 exe：协议 1.2 / 版本 3.3.0 / capabilities 18 命令 29 码 / 默认关闭 0 网络 / 单 flag 拒发 / 预检 disabled 与预算超限 exit 21 且 0 请求 / mock 成功且出站原始 body 无 8 类 canary + 四通道无泄漏 / HTTP 500 + key + 路径 canary 回退 exit 0 且 error 精确 + 四通道无泄漏 / 无库 NO_DATA skip 0 请求）；`tests/test_ai_cli_frozen.py` 第 174 行协议期望 1.1→1.2 后 **51/51**（旧冻结冒烟、写命令 / BL-005 链路全过） |
| 冻结包与门禁 | `PyInstaller --noconfirm --clean SonicCheckCLI.spec` 重打 `dist/SonicCheckCLI`：**113 文件 / 53,799,325 bytes（51.31 MB）**，`SonicCheckCLI.exe` 5,736,784 bytes / SHA256 `AFB6E285C9B306DA12DE31A0102E32C49AF06BF0189A85CB38A7ADA1FA0B5EC0`，不带 ffmpeg / ffprobe；`version` 报 `app_version 3.3.0` / `cli_schema_version 1.2` / `engine_version 1` / `schema_version 6`；全量 `tests/run_all.py` **67 个测试套件全部通过** exit 0；`dev/audit_slots_dynamic.py` **60 入口无异常** exit 0 |
| 文档回填 | `docs/reviews/ACCEPT_v3.4.0_BL-006_Step3_验收报告.md`；`docs/design/AI_CLI.md`（Step 3 as-built + 冻结 / 验证数字）；`docs/tasks/BACKLOG.md`（顶部增量块 + 总览 B 行 + BL-006 行改已闭环 @v3.4.0 本地总验收）；`docs/tasks/PLAN_v0.2_后续计划.md`（头状态 / §2 P3 / §6）；本 INDEX 续三十一；新建 `docs/release/release_notes_v3.4.0.md` 草稿（状态：未发布）；任务书头部 + §12 回填；PRD v1.6 对照最终实现一致（本轮零改动） |
| 未决 / 约束 | 仍不授权 `git add` / commit / push / tag / Release / 发版，均须所有者另行逐项批准；`APP_VERSION` 仍 3.3.0（发版批再升 3.4.0）；联网验证仅本地 mock / 回环，不外推真实外部 Provider 可用性；`docs/skill/`、`ui-design-runs/` 未入库；不推 gitee；Step 3 停在总验收停点待所有者决策 |

---

## 续三十二、BL-006 v3.4.0 可选 LLM 建议层发版完成（2027-01-01；Step 1–3 + 发版全部入库，v3.4.0 已发布）

| 项 | 说明 |
|---|---|
| 触发 | 所有者 2027-01-01「批准执行」并经发版范围澄清选择「全套发版」（覆盖本地发版准备、提交、推送、附注 tag、GitHub Release、AtomGit 同步与 Release；不推 gitee）；发版前基线 `main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`；发版前快照 `snapshots/bl006-v3.4.0-release-pre/` |
| 发版准备 | `main_window.py::APP_VERSION` / `cli/runtime.py::_FALLBACK_APP_VERSION` 3.3.0 → **3.4.0**；README（当前正式版 v3.4.0、v3.4.0 要点与下载区、协议 1.2、`advise` 双 flag、29 错误码、M20）、`使用说明.txt`、`docs/release/release_notes_v3.4.0.md`、`tests/test_theme_review_fixes.py`（README 版本断言）、`tests/test_bl006_step3.py`（冻结版本期望 3.4.0）同步 |
| 测试与重打包 | 定向测试 `test_theme_review_fixes.py` 54/54、`test_ai_cli_protocol.py` 158/158；PyInstaller 6.21.0 / Python 3.11 `--noconfirm --clean`：GUI `dist/SonicCheck` 290 文件 / 469,391,060 bytes（447.65 MB；`SonicCheck.exe` 6,270,576 bytes / SHA256 `E820E7B1B344EA49F23C0382CAE2D75F3D215D329FEFA209F846DB261F27FC26`，含 ffmpeg / ffprobe）；CLI `dist/SonicCheckCLI` **113 文件 / 53,799,326 bytes（51.31 MB）**（`SonicCheckCLI.exe` 5,736,785 bytes / SHA256 `27342E4D0287A3D9D5A4230B9BA770E2C3D99424EECC015A8F67F1D3972DBF3F`，不含 ffmpeg / ffprobe；`version` 报 `app_version=3.4.0` / `cli_schema_version=1.2` / `engine_version=1` / `schema_version=6`） |
| 全量门禁与冒烟 | 全量 `tests/run_all.py` **67 个测试套件全部通过** exit 0；`dev/audit_slots_dynamic.py` **60 入口全部无异常** exit 0；冻结 `test_bl006_step3.py` 26/26、`test_ai_cli_frozen.py` 51/51；发布包 `dist/SonicCheck_v3.4.0_win64.zip` **204,904,453 bytes** / SHA256 `A021CEDB43410177FD4133DE3ED2BA88CCD50FCBF1F0360D6EEAB2D9ED08B0A6` / **403 文件、0 目录条目** / `testzip()` None；中文 + 空格路径解压冒烟：冻结 `version` 3.4.0 / 1.2、`doctor --dir` exit 0 + ffmpeg / ffprobe ok、`capabilities` 29 错误码 / 18 命令 / `advise` 双 flag 默认 false、GUI `SonicCheck.exe` 存活 8 秒 |
| 发版提交与 CI | 显式 `git add` 30 个文件（不含 `docs/skill/`、`ui-design-runs/`）→ 提交 `fa0e8065672f7213f5f1c653140152f6adf44607`（`release(v3.4.0): BL-006 可选 LLM 建议层接入 CLI 并完成发版准备`，30 files changed，5217 insertions(+)，122 deletions(-)）；`git push origin main` / `git push github main` 成功（`e8e9f80..fa0e806`）；附注 tag `v3.4.0` 对象 `f6c457f327c396a67e6f2d0ecea475c752f81416` → commit `fa0e806`，推 origin + GitHub；GitHub Actions `tests` run `53160657643` completed / success、`build` run `53160685697` completed / success |
| GitHub Release | 草稿 `506624224` 上传资产 `SonicCheck_v3.4.0_win64.zip`（`curl` HTTP 201；asset id `984506167`，state uploaded，size 204904453，digest 一致）后 PATCH 发布（HTTP 200）：`draft=false`、`published_at 2027-01-01T15:49:41Z`、**Immutable**、`/releases/latest` = id `506624224`、tag `v3.4.0`；名称 `SonicCheck v3.4.0 —— 可选 LLM 建议层接入 CLI（BL-006）`；页面 `https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.4.0` 200；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.4.0/SonicCheck_v3.4.0_win64.zip` HEAD（跟随重定向）200 / Content-Length 204904453 / `application/octet-stream`；`v3.4.0-ci` 草稿 id `506626736`（target `main`，资产 `SonicCheck_v3.4.0_win64_CI.zip` 183,299,048 bytes）按惯例保留，不发布不删除 |
| AtomGit 同步 | 内置浏览器 AtomGit 仓库镜像页 Pull →「立即同步」→ 确认，成功（更新于刚刚）；API 核验 AtomGit 与 gitcode：`main` = `fa0e8065672f7213f5f1c653140152f6adf44607`、tag `v3.4.0` 可见（origin / GitHub / AtomGit / gitcode 四端 main 一致 `fa0e806`） |
| AtomGit Release | 沿用本机 `.git-credentials` 已存 `gitcode.com` 凭据（`fynn-gitcode-mirror` 对应凭据，仅作 Bearer 头，未打印；未新建临时令牌）`POST https://atomgit.com/api/v5/repos/probe427/SonicCheck/releases` HTTP 200 创建并上架（tag `v3.4.0`、target `fa0e806…`、name 同 GitHub、`release_status=latest`、正文同 release body、body len 9948、created_at `2027-01-01 23:48:24`）；`GET …/releases/v3.4.0/upload_url?file_name=SonicCheck_v3.4.0_win64.zip` → PUT HTTP 200（27.4 s）；核验 `/releases/tags/v3.4.0`：status latest、target `fa0e806…`、attach **id `525323`**、type attach、size 204904453、digest `sha256:a021cedb43410177fd4133de3ed2ba88ccd50fcbf1f0360d6eeab2d9ed08b0a6`；`/releases/latest` = `v3.4.0`；页面 `/releases/tag/v3.4.0` 200；直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.4.0/SonicCheck_v3.4.0_win64.zip` HEAD 200 / Content-Length 204904453 / `application/zip` |
| 文档回填 | `docs/release/release_notes_v3.4.0.md`（状态 / 下载区 / 发布记录回填实际 ID / attach / digest / CI）；`docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md`（头部进展 + §12 发版行）；`docs/tasks/BACKLOG.md`（顶部 v3.4.0 已发布增量 + 总览 B 行 + BL-006 行改已闭环 @v3.4.0（已发布））；`docs/tasks/PLAN_v0.2_后续计划.md`（头状态 / §2 P3 / §6）；`docs/design/AI_CLI.md`（v3.4.0 发布状态 / APP_VERSION 3.4.0 / 最终冻结 CLI 数据）；本 INDEX 续三十二；PRD v1.6 与最终实现一致（本轮零改动）；回填后按显式 `git add` 提交并推 origin + GitHub，尝试 AtomGit 二次同步 |
| 回填提交与二次同步 | 6 份回填文档提交 `b9ee1bf64c04aba07d5c450255a6a91e4dea0078`（`docs(release): 回填 v3.4.0 发布记录与验收状态`），已推 origin / GitHub（`fa0e806..b9ee1bf`）；随后在 AtomGit 仓库镜像页再次 Pull →「立即同步」，被平台限流「请勿频繁操作，请114分钟后再试」；API 核验 AtomGit / gitcode `main` 仍为 `fa0e806`（落后 1 个回填提交），冷却结束后补点一次「立即同步」即可；未绕过限流 |
| 后续 | 下一主线 = BL-007 MCP 适配层（进入时先修 strict-readonly 边界）→ BL-022 / BL-017 / BL-023 / BL-024 可插空；`v3.4.0-ci` 草稿保留不发布不删；Gitee 仍弃用不推不发布；联网验证仅本地 mock / 回环，不代表真实外部 Provider 可用性；`docs/skill/`、`ui-design-runs/` 未入库 |

---

## 续三十三、BL-010 对比表路径消歧完成与收尾小批（2027-01-02；ffa55fc 已提交推送，四端一致）

| 项 | 说明 |
|---|---|
| 触发 | 所有者选定 BL-010 为 Fynn PACT 第二批收尾后首发验证（决策簿 PDEC-0106）；任务书 `docs/tasks/TASK_BL-010_对比表路径消歧.md` v1.0；基线 `cc5fe1a3` |
| 实现与验收 | `widgets/inspector_panel.py` 新增模块级纯函数 `_display_paths` + 路径行接入；目标套件 54→64/64、全量 67 套件、动态审计 60 入口均 exit 0；顾问席独立复核通过（无必须修改项，O-1 空 filepath 边缘只登记）；文档回填后三态验收通过、首发六条全满足 |
| 提交与推送 | `ffa55fc55b152d7b465f9f1209bdcca856f600dc`（父 `cc5fe1a3`，5 files 449+/5−）；所有者「批准」commit + push；origin（华为云 CodeHub）/ GitHub / AtomGit / gitcode 四端 main 一致；gitee 弃用未推；未打 tag、未发版 |
| 收尾小批 | 所有者「按你推荐来」批准三项打包：BACKLOG / 任务书「未提交」字样改已提交 `ffa55fc`；本 INDEX 续三十三；决策簿 PDEC-0107 收尾补记；任务书 `docs/tasks/TASK_BL-010-CLOSE_收尾小批.md`；纯文档批，代码零改动 |
| 后续 | 下一真实开发任务直接按 Fynn PACT 执行（不预设第三批改造）；历史清账项（决策簿中央库 / 创作库同步、`第三方skill登记.md`、ZCode 副本）另开小授权；`docs/skill/`、`ui-design-runs/` 未入库 |
