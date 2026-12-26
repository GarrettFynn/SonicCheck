# SonicCheck 阶段性开发总结（v2.4.0 → v3.0.0）

> **检查基线**：`main @ b14f8ac`（GitHub main 与本地一致；`tag v3.0.0` → `9c09480`）  
> **检查日期**：2026-12-22  
> **检查范围**：以 v2.4.0–v3.0.0 阶段为主线，回看 v1.0–v2.3 版本脉络；核验内容包括源码实现、测试门禁、打包产物与远端 Release 元数据。  
> **工作区状态**：除未跟踪的 `docs/skill/`、`ui-design-runs/` 外，无未提交改动；`core/analyzer.py` 自 v2.4.0 以来零改动。

## 一、直接结论

**v2.4.0–v3.0.0 阶段路线已完成既定范围交付并形成发版闭环，完成度高：**

- **版本交付 4/4**：v2.4.0（发现→决定）、v2.5.x（跨库版，v2.5.1 为同代码补档）、v2.6.0（回执版）、v3.0.0（工作台版）全部发布。
- **v3.0.0 批次 7/7**：v3.0-0～v3.0-6 全部完成并发布；GitHub Release 与 AtomGit 国内镜像 Release/附件均已上架同名同 SHA256 的 zip。
- **决策与不变量**：D-01～D-18 全部拍板并落地（其中 D-09 的「按需核实」为明确后置项；D-18 结合 DEC-020 为 Gitee 弃用）；`core/analyzer.py` 零改动、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.0.0`。
- **当前质量门禁（2026-12-22 本轮复跑）**：`tests/run_all.py` 38/38 套件通过（37 个功能套件共 1,206 项通过 + `test_slot_refs.py` 静态槽链审计通过）；`dev/audit_slots_dynamic.py` 60 个用户入口全部无异常；`tests/test_slot_refs.py` 31 个类、362 个方法可解析。

**但不能表述为「全部指标满分」**：跨库查重 3×10k 合成基准约 21.9s，未达到设计参考目标 ≤10s（查询约 3.45s，达到 ≤5s 目标）；这是明确的性能优化项，不是功能缺失或发布阻断。另有「工作台只读聚合」「便携保险箱口令不可恢复」「不做云同步/多用户/跨平台/多步流水线」等既定边界，不应计为漏做。

---

## 二、检查基线与证据矩阵

**身份卡**：`SonicCheck @ main b14f8ac（tag v3.0.0 → 9c09480）`，工作区有 2 个未跟踪目录（`docs/skill/`、`ui-design-runs/`），无已跟踪文件改动。  
**证据等级**：下表除注明「历史记录，未重跑」外，均为 2026-12-22 本轮直接读取源码、复跑门禁、校验本地 zip、调用 GitHub/AtomGit 公开 API 与 `git ls-remote` 得到的结果。

| 检查阶段 / 主题 | 主要定位（literal locator） | 观察到的实现 / 结果 | 主张范围 | 状态 |
|---|---|---|---|---|
| 发版基线不变量 | `main_window.py:59`；`core/library_db.py:32`；`core/analyzer.py:40`；`git diff v2.4.0..HEAD -- core/analyzer.py` | `APP_VERSION="3.0.0"`、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`；`core/analyzer.py` 无 diff；自 v2.4.0 共 74 个文件变更，+14,235 / -883 行 | 当前 `main` 快照 | confirmed |
| v2.4.0 发现接到决定 | `docs/release/release_notes_v2.4.0.md`；`core/dupkeep_decisions.py`；`widgets/suggestion_review_dialog.py`；`git log v2.4.0` | 驾驶舱下钻、AI 重复组保留建议复核闭环、诚实空值/便携换机凭据提示落地；发布记录 28 套件全绿、54 入口无异常 | v2.4.0 发布范围与记录 | confirmed |
| v2.5.x 跨库版 | `docs/release/release_notes_v2.5.1.md`；`core/query_filters.py`；`core/cockpit.py:164`；`core/cross_dupes.py:405` | 跨库自然语言只读查询（只发查询句+字段说明，本地只读过滤）、跨库重复候选四层证据、逐库确认隔离；v2.5.0 漏附件后以 v2.5.1 同代码补档 | v2.5.x 发布范围与补档事实 | confirmed |
| v2.6.0 回执版 | `docs/release/release_notes_v2.6.0.md`；`core/library_db.py:143`；`core/receipts.py:175,278,459`；`core/decisions.py:39` | `decision_log` 表与 schema 6 迁移；决策账本、回执中心、批次级+条目级撤销、Markdown/CSV/HTML 回执导出；发布记录 33 套件、57 入口、29 类 309 方法 | v2.6.0 发布范围与记录 | confirmed |
| v3.0.0 工作台与接线 | `widgets/workbench_window.py:25`；`main_window.py:79,583,589`；`app_controllers.py:1367,3199` | `WorkbenchWindow` 非模态壳、`MainWindow.folder_changed` 信号、顶栏入口、控制器 `on_workbench` 接线存在；`tests/test_workbench_ui.py` 31/31 通过 | 当前实现 + 本轮测试 | confirmed |
| v3.0.0 保险箱 / AI / 跨库限额 | `core/portable_vault.py:66,170,206`；`core/ai_providers.py:86`；`core/ai_budget.py:154`；`core/ai_config.py:24`；`core/cockpit.py:22`；`core/cross_dupes.py:49` | 保险箱 scrypt+AES-GCM（`cryptography` 仅在 `_import_aesgcm` 内惰性导入）；`CONFIG_VERSION=2` 与 Provider 能力；查询 50,000 行/10s、查重 50,000 行/15s 每库上限；对应测试通过 | 当前实现 + 本轮测试 | confirmed |
| 本轮全量门禁复跑 | `tests/run_all.py`；`dev/audit_slots_dynamic.py`；`tests/test_slot_refs.py` | 38/38 套件通过；37 个功能套件 1,206 项通过；动态巡检 60 个入口无异常；静态槽链审计 31 类 362 方法通过（退出码均为 0） | 本机 Python 3.11.9 环境本次运行 | confirmed |
| 打包与远端发布 | `dist/SonicCheck_v3.0.0_win64.zip`；GitHub API；AtomGit API；`git ls-remote` | zip 175,824,687 bytes，SHA256 `55da8fec…f3b2d` 与远端一致；GitHub Release id `492893033`，asset `921968513` state=uploaded；AtomGit attach `473445`、`release_status=latest`、target `9c09480`；tag `ae5b483` → `9c09480` | 本轮校验的产物与远端元数据 | confirmed |
| 打包版冒烟（发布记录） | `docs/release/release_notes_v3.0.0.md`；`docs/tasks/TASK_批10_v3.0工作台版.md` | 打包版 12 秒 FLAC `--scan` 退出码 0、CSV 2 行正确；冻结版保险箱 `VAULT_FROZEN_OK` 退出码 0；`dist/SonicCheck/` 258 文件 / 469,026,101 bytes | 2026-12-22 发版时记录；本轮未重跑打包与冻结冒烟 | confirmed（记录） |
| 性能参考目标 | `docs/reviews/bench_cross_v3.0-5.md` | 3×10k：跨库查询约 3.45s（≤5s 达标）；查重约 21.85s / 22.99s（>10s 未达）；峰值内存约 41–97 MiB | 2026-12-22 开发机版本化基准记录；本轮未重跑 | confirmed（记录） |
| 真实桌面人工走查 | 本轮无手工桌面操作记录 | 仅验证自动化 UI 测试与动态巡检，未在本轮对打包版逐项人工点按验证 | 本机 Windows 桌面打包版实际交互 | unknown |

**环境备注**：本轮复跑使用项目约定解释器 `C:\Program Files\Python311\python.exe`（Python 3.11.9，依赖齐备）。系统默认 `python` 为 3.13 且未安装项目依赖，直接运行测试会因缺包失败——这是本机环境差异，不是项目回归；报告中的通过结果来自 Python 3.11.9 复跑。

---

## 三、阶段完成情况总览

### 3.1 版本交付

| 版本 | 日期 | 主题 | 主要交付 | 验证 / 发布状态 |
|---|---|---|---|---|
| v2.4.0 | 2026-12-21 | 发现→决定 | 驾驶舱下钻（待处理队列/曲目只读定位）；AI 重复组保留建议复核闭环（采用/忽略/撤销、同名冲突保护、建议缓存 v2）；诚实空值、便携换机 AI 凭据提示、查询范围文案统一。包含此前未单独发版的 v2.3.0「多库驾驶舱 + AI 加餐」能力 | 已发布；28 套件全绿、54 入口无异常 |
| v2.5.0 / v2.5.1 | 2026-12-22 | 跨库版 | 跨库自然语言只读查询（AI 只翻译过滤条件，本地只读已扫描在线曲库）；跨库重复候选四层证据（hash > signature > fingerprint > weak_name）；跨库查重对话框 + 逐库确认隔离；v2.5.0 Release 漏传附件后以 v2.5.1 同代码补档 | 已发布；v2.5.1 含安装包附件，v2.5.0 保留作历史记录 |
| v2.6.0 | 2026-12-22 | 回执版 | schema 6 与 `decision_log`；待处理队列保留/忽略与 AI 重复组决策统一入账；回执中心（批次/明细/筛选）；批次级+条目级撤销；Markdown/CSV/HTML 回执导出；5→6 迁移前强制备份 | 已发布；33 套件、57 入口、29 类 309 方法 |
| v3.0.0 | 2026-12-22 | 工作台版 | 非模态工作台 + 四个只读面板（健康/跨库查歌/跨库查重/整理记录）；便携模式凭据保险箱；AI Provider 能力化与发送预览；跨库查询/查重限额、进度与取消打磨；`dev/bench_cross.py` 基准 | 已发布；38 套件、60 入口、31 类 362 方法 |

### 3.2 完成度核对（按可计数口径，不设加权总分）

| 口径 | 计划 / 要求 | 实际 | 完成度 |
|---|---|---|---|
| 路线图版本 | v2.4.0–v3.0.0 共 4 个版本 | 4 个版本全部发布 | **4/4** |
| v3.0 任务批次 | v3.0-0 ～ v3.0-6 | 7 个批次全部完成并入发布 | **7/7** |
| 产品决策 | D-01 ～ D-18 | 全部已拍板并登记；D-09 按需核实后置、D-18 对应 Gitee 弃用 | **18/18** |
| 质量门禁（本轮复跑） | 全量测试 / UI 巡检 / 槽链审计 | 38 套件；1,206 项功能检查；60 入口；31 类 362 方法 | **全部通过** |
| 发版闭环 | 提交 + tag + GitHub Release + AtomGit 镜像与附件 + 文档同步 | 全部完成并核验；附件 SHA256 与本地一致 | **已完成** |
| 性能参考目标 | 3×10k：查询 ≤5s、查重 ≤10s | 查询约 3.45s 达标；查重约 21.9s 未达 | **1/2 达标** |
| 明确非目标 | 云同步、多用户、账号体系、跨平台、多步整理任务单/流水线、Gitee | 未进入本期范围，文档与发布说明明示 | **不计漏做** |

**完成度判断**：按「既定范围是否交付、是否可验证、是否可发布」三项口径，阶段目标已完成；性能参考目标与人工走查是下一阶段应补的两类质量工作，不影响本次版本可发布结论，但应进入后续维护视野。

---

## 四、代码库理解与架构梳理

### 4.1 分层关系

```text
┌──────────────────────────────── GUI ────────────────────────────────┐
│ main_window.py（布局/信号接线/QSettings/APP_VERSION）                │
│        │                                                            │
│        ├── app_controllers.py（ScanController / FileOpsController） │
│        │         ├── widgets/（28 个组件：对话框、只读面板、工作台）  │
│        │         └── threads/（扫描调度与 worker）                    │
└────────┼────────────────────────────────────────────────────────────┘
         ▼
   core/（42 个模块，Qt-free；本轮检索未发现 PyQt6 导入）
         ├── SQLite：`<曲库>/.soniccheck/library.db`（schema 6）
         ├── 文件操作：预览 → 确认 → 执行 → journal → 可撤销
         └── 外部边界：numpy / ffmpeg / urllib（AI）/ cryptography（仅保险箱）
```

**分层硬规则（文档声明 + 本轮代码抽查）**：

- `core/` 不依赖 PyQt6/widgets；本轮检索仅发现注释中的 `PyQt6` 字样，无实际导入。
- `cryptography` 只在 `core/portable_vault.py:66` 的 `_import_aesgcm()` 内惰性导入；`core/ai_config.py` 仅在注释中提及，未导入。
- 破坏性操作保持「计划 → 预览 → 确认 → 执行」；人工决定统一进入 `decision_log`，文件操作进入 `journal`；撤销不自动连锁后续批次。
- 工作台与只读面板只发信号、不直接写文件/库；切库仍由主窗口控制，旧对话框保留兼容入口。
- AI 保持「只建议不执行」；发送预览不序列化 `cfg`/`Authorization`，Ollama 不发 `Authorization`。

### 4.2 当前规模（源码统计口径）

| 区域 | 规模 |
|---|---|
| `core/` 模块 | 42 个（不含 `__init__.py`），约 12,271 行 |
| `widgets/` 模块 | 28 个 |
| `app_controllers.py` | 约 4,121 行 |
| `main_window.py` | 700 行 |
| 测试文件 | 38 个 `test_*.py`；本次门禁 38 套件通过 |
| 自 v2.4.0 以来变更 | 74 个文件，+14,235 / -883 行（含文档、测试、UI 与 core） |

### 4.3 v3.0.0 重点能力核验

| 能力 | 实装证据 | 测试 / 核验 | 边界与说明 |
|---|---|---|---|
| 非模态工作台 | `widgets/workbench_window.py:25`；`main_window.py:79,583,589`；`app_controllers.py:1367` | `tests/test_workbench_ui.py` 31/31；动态巡检 60 入口覆盖 | 只读聚合与入口复用；工作台内不切库、不扫描、不移动文件；旧 `CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 保留 |
| 便携凭据保险箱 | `core/portable_vault.py:66,170,206`；`core/ai_config.py:113`；`core/user_paths.py` `_PORTABLE_FILES` | `tests/test_portable_vault.py` 54/54；门禁通过 | 口令 + scrypt（显式 `maxmem=64MiB`）+ AES-256-GCM；口令忘记不可恢复；不防键盘记录/恶意软件/内存抓取；缺组件禁用且不降级明文 |
| AI Provider 能力化 | `core/ai_providers.py:86`；`core/ai_budget.py:154`；`core/ai_config.py:24` | `tests/test_ai_provider.py` 37/37；门禁通过 | OpenAI 兼容 + Ollama 预设；`capabilities.vision` 控制多模态置灰/拒绝；所有 7 个 AI 确认框附发送预览；AI 不可用不影响本地功能 |
| 跨库限额、进度与取消 | `core/cockpit.py:22,164`；`core/cross_dupes.py:49,405`；`widgets/cross_search_panel.py` / `cross_dup_panel.py` | `tests/test_cross_polish.py` 15/15；`dev/bench_cross.py` 三场景通过 | 每库 50,000 首上限；查询 10s / 查重 15s 上限；达到时明示部分结果，不静默截断；基准为参考目标，未设 CI 硬阈值 |
| 回执与决策账本（v2.6 基础，v3.0 复用） | `core/library_db.py:143`；`core/receipts.py:175,278,459`；`core/decisions.py:39` | `tests/test_receipts.py` 63/63、`test_receipts_ui.py` 32/32（门禁复跑通过） | schema 6；旧版（≤ v2.5.1）打开 schema 6 库会走旧版高版本库隔离逻辑，升级文档已给出恢复说明 |

---

## 五、质量门禁与发布核验

### 5.1 本轮重新运行

| 命令 | 结果 | 说明 |
|---|---|---|
| `C:\Program Files\Python311\python.exe tests/run_all.py` | 退出码 0；**38/38 套件通过** | 37 个功能套件共 **1,206 项**通过；`test_slot_refs.py` 输出槽链审计通过 |
| `C:\Program Files\Python311\python.exe dev/audit_slots_dynamic.py` | 退出码 0；**60 个用户入口全部无异常** | 动态 UI 槽位巡检 |
| `C:\Program Files\Python311\python.exe tests/test_slot_refs.py` | 退出码 0；**31 个类 362 个方法** | 所有 `self.` / `mw.` 引用链可解析 |

### 5.2 本地产物与远端状态

| 项目 | 核验结果 |
|---|---|
| 发版包 | `dist/SonicCheck_v3.0.0_win64.zip`：175,824,687 bytes；SHA256 `55da8fec0c4ba1d8bbcf3c5e7bb0953b02467d1b4da9849825d48f08984f3b2d`（本轮重新计算，与 GitHub/AtomGit 一致） |
| 解压目录 | `dist/SonicCheck/`：258 个文件，469,026,101 bytes |
| Git tag | `v3.0.0`（附注 tag 对象 `ae5b483bbf8d8967599f3bfdde933b9c882deb86`）→ commit `9c09480e7051bd4f2c90c789ab1e166161d4fd8b`；GitHub/AtomGit 均指向该 tag |
| GitHub Release | Release id `492893033`；tag `v3.0.0`；asset `SonicCheck_v3.0.0_win64.zip`，asset id `921968513`，state=`uploaded`，size=175,824,687，digest 与本地一致；`draft=false`、`prerelease=false` |
| AtomGit Release | `release_status=latest`，target `9c09480e7051bd4f2c90c789ab1e166161d4fd8b`；附件 `SonicCheck_v3.0.0_win64.zip`，attach id `473445`，size=175,824,687 |
| 分支状态 | GitHub `main` = `b14f8ac`（含发版后文档同步）；AtomGit 镜像 `main` = `9c09480`（发版提交）；两者 tag 与 Release 资产一致 |
| 工作区 | 无已跟踪改动；未跟踪 `docs/skill/`、`ui-design-runs/` 不参与发布 |

**发布记录（本轮未重跑，来自发版记录）**：PyInstaller 构建成功；打包版 `--scan` 12 秒 FLAC 冒烟退出码 0、CSV 2 行正确；冻结版保险箱 `VAULT_FROZEN_OK` 退出码 0；发版时曾完成 `7z t` 校验。

---

## 六、完成度评估与遗留项

| 类型 | 事项 | 证据 | 影响 | 建议 |
|---|---|---|---|---|
| 重要（性能） | 跨库查重 3×10k 约 21.9s，未达 ≤10s 参考目标 | `docs/reviews/bench_cross_v3.0-5.md`；`release_notes_v3.0.0.md` | 大曲库查重等待时间偏长；已有进度、取消、每库上限与部分结果提示，不阻断发布 | 后续小批优化 stale 校验的批量 stat；优化前后用同一夹具复测，不设 CI 硬阈值 |
| 已知后置 | D-09「按需核实所选候选」未实施；`verify_pair_hashes` 为预留接口 | `DECISIONS_v2.4-v3.0.md` D-09；`release_notes_v3.0.0.md` | 跨库查重证据仍基于上次扫描缓存；弱同名不可处置，stale 会禁处置 | 若用户需要，可单独立小批实现「所选候选按需核实 hash/声纹」 |
| 操作风险 | schema 6 库不要用 ≤ v2.5.1 旧版打开；旧版会走隔离重建。迁移前强制 `.bak` 备份 | `release_notes_v2.6.0.md`；`core/library_db.py` | 误用旧版打开会出现「曲库像清空」 | 保持现有升级警告；分发时保留备份说明 |
| 安全边界 | 保险箱口令忘记不可恢复；不防恶意软件、键盘记录、弱口令或内存抓取 | `docs/design/PORTABLE_VAULT.md`；`release_notes_v3.0.0.md` | 属于已声明的威胁模型边界，不是实现缺陷 | 使用说明中保持明示；不承诺不可证明的安全属性 |
| 验证盲区 | 本轮未对打包版做真实桌面人工走查 | 本轮仅有自动化门禁、巡检与 API/哈希核验 | `unknown`：自动化覆盖之外的交互细节（焦点、视觉、真实模型请求）仍需人工确认 | 下一小批前做一次 10–15 分钟手工冒烟（工作台/保险箱/Provider/跨库查重） |
| 非阻塞观察 | AtomGit 镜像 `main` 比 GitHub `main` 少一条发版后文档提交（`9c09480` vs `b14f8ac`） | `git ls-remote` 本轮结果 | 不影响 tag、Release 与附件；仅镜像分支未包含文档同步提交 | 如需镜像分支完全一致，在 AtomGit Pull 页再点一次「立即同步」即可 |

**明确不做（不是未完成）**：云同步、多用户、账号体系、跨平台、非 Windows 平台、多步整理任务单/自动化流水线、绕过 DRM、Gitee 同步/发行（DEC-020）。

---

## 七、下一阶段建议（建议，不是既定排期）

1. **先做发版后人工验收**：用 `SonicCheck_v3.0.0_win64.zip` 在 Windows 10/11 实机走一遍：打开/复用工作台、切库自动刷新、旧对话框兼容、保险箱解锁/错误口令/关闭便携、Provider 预设与 `vision=false` 置灰、跨库查询取消与部分结果提示、回执撤销与导出。通过后再决定是否需要 `v3.0.1` 修修补补。
2. **如果继续维护线，优先一个小批解决两项质量债**：跨库查重 stale 校验批量化（目标把 3×10k 接近或压到 10s 内）；D-09 的 `verify_pair_hashes` 按需核实。两者都应保持 `core/analyzer.py` 零改动、`SCHEMA_VERSION=6` 与只读/确认纪律。
3. **下一大版本方向待用户拍板**：当前无在办批次；在明确产品主题前，不建议继续叠加新模块。若以稳定性为主，先发小批维护版；若以新能力为主，按「任务书 → 拍板决策 → 分批实施 → 发版评审」的既有节奏立项。

---

## 八、证据索引

- 发布说明：`docs/release/release_notes_v2.4.0.md`、`release_notes_v2.5.1.md`、`release_notes_v2.6.0.md`、`release_notes_v3.0.0.md`
- 路线与决策：`docs/tasks/ROADMAP_v2.4-v3.0.md`、`docs/tasks/DECISIONS_v2.4-v3.0.md`、`docs/tasks/TASK_批10_v3.0工作台版.md`
- 设计与基准：`docs/design/ARCHITECTURE.md`、`docs/design/WORKBENCH.md`、`docs/design/PORTABLE_VAULT.md`、`docs/design/RECEIPTS.md`、`docs/design/CROSS_LIBRARY.md`、`docs/reviews/bench_cross_v3.0-5.md`
- 关键源码：`main_window.py`、`app_controllers.py`、`widgets/workbench_window.py`、`core/portable_vault.py`、`core/ai_providers.py`、`core/ai_budget.py`、`core/cockpit.py`、`core/cross_dupes.py`、`core/receipts.py`、`core/decisions.py`、`core/library_db.py`、`core/analyzer.py`
- 本轮运行记录：`tests/run_all.py`（38/38 套件）、`dev/audit_slots_dynamic.py`（60 入口）、`tests/test_slot_refs.py`（31 类 362 方法）；GitHub/AtomGit 公开 API 与 `git ls-remote` 查询结果；本地 zip SHA256 复算结果。