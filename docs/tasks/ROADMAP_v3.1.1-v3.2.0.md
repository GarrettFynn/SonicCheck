# SonicCheck v3.1.1–v3.2.0 开发计划（下一阶段）

> **状态**：**v3.2.0 已发布（2026-12-27）**（GitHub Release id `499497430` / asset id `951995632` / AtomGit attach id `499677`；tag `v3.2.0` → `3aebf91`，附注 tag 对象 `444d56b`；回填文档已提交并推送 origin / github；AtomGit `main` 已同步到 `73f6941`（2026-12-27 23:57 手动 Pull 核验，本地 / origin / github / atomgit 四端一致；本次收口提交推送后需再同步一次）｜计划稿 **v0.19**（2026-12-28）——**P0 发版收尾已启动（2026-12-27，用户「按推荐」拍板）：① v3.1.1 并入 v3.2.0 一次发布（覆盖下文的 Q3「单独发版」），不再打 `v3.1.1` tag、不单独出包，`release_notes_v3.1.1.md` 标「已并入 v3.2.0」；② 发版 zip 保持 v3.1.0 同结构，只多 `SonicCheckCLI/` 子目录（`使用说明.txt` 仍只在仓库更新、不打进包）；P0 Step 1（版本号 3.2.0、README 版本块 / 下载区 / 里程碑 M18 / 新增「AI CLI（SonicCheckCLI）」节、`使用说明.txt` 补命令行模式、`docs/release/release_notes_v3.2.0.md` 草稿、`test_theme_review_fixes.py` 断言同步、文档回写）已落地；**Step 2–3 已完成（2026-12-27）**：全量门禁 60/61 绿（唯一失败为已知 BL-027：`test_theme_p2d.py` 断言 22/22 全过后退出阶段崩溃，同日单跑 22/22 exit 0）、`test_ai_cli_frozen.py` 41/41（`app_version=3.2.0`）、动态巡检 60 入口通过；GUI 重打包 290 文件 / 447.6MB、CLI 重打包 113 文件 / 51.2MB（不带 ffmpeg、`version` 报 3.2.0）；`dist/SonicCheck_v3.2.0_win64.zip` 209,517,983 bytes / SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`，中文 + 空格路径任意 cwd 冻结冒烟 AC-P4-1 通过（doctor / scan / query / report / export / duplicates / sentinel / plan → show-plan → apply → undo / 旧 `--scan`）；**推送 / 发版已完成（2026-12-27）**；Q1~Q11 已按推荐拍板（Q8~Q11 为 Phase 0 遗留的打包与退出码口径）；**v3.1.1 两项（BL-026 + BL-009）已随 v3.2.0 发布（`f4e8c4d` 代码 / `0601f1a` 文档）**；**v3.2.0 Phase 0（协议骨架）已完成**（AC-P0-1~4 全过）；**BL-001 / DEP-01（六态 Qt-free 抽取）已完成（2026-12-27）：`core/verdicts.py` + `tests/test_verdicts_core.py` 63 项**；**v3.2.0 Phase 1（只读 `scan` / `query` / `report` + Q8~Q11 落地）已完成（2026-12-27）：`tests/test_ai_cli_phase1.py` 174 项、冻结 CLI 50.6MB（不带 ffmpeg）、BL-028 关闭**；**v3.2.0 Phase 2（只读 `duplicates` / `receipts` / `advise` + `--redact-paths` + `E_BATCH_NOT_FOUND`）已完成（2026-12-27）：`tests/test_ai_cli_phase2.py` 87 项全过、协议 135 项、冻结 25 项（51.1MB）、全量门禁 54/54**；**v3.2.0 Phase 2B（只读余项 `verify` / `sentinel` / `export`，`PLANNED` 清到只剩 Phase 3 六项）已完成（2026-12-27）：`tests/test_ai_cli_phase2b.py` 86 项、协议 136 项、冻结 29 项（51.1MB）、全量门禁 55/55**；**v3.2.0 Phase 3 前置已完成（2026-12-27，纯文档 + 只读实测）：设计书 `docs/design/WRITE_SERVICE.md`（Q-01~Q-06 按推荐拍板）、任务书 `docs/tasks/TASK_AI_CLI_Phase3.md`（Step 0~6）、Step 0 设置读取实测完成**；**v3.2.0 Phase 3 Step 1 已完成（2026-12-27）：`core/settings_reader.py` + `core/wlock.py` + `core/plan_store.py` 三个 Qt-free 模块 + 三套单测（46/46、32/32、81/81），本地提交 `216cca6`，全量门禁 58/58、动态巡检 60 入口通过**；**v3.2.0 Phase 3 Step 2 已完成（2026-12-27）：`core/write_ops.py` 写操作服务层 + `tests/test_write_ops_core.py` 96/96，本地提交 `9bbb78f`，全量门禁 59 套件（唯一失败为已知 BL-027）、动态巡检 60 入口通过**；**v3.2.0 Phase 3 Step 3 已完成（2026-12-27）：CLI 六命令接线（`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`）+ `COMMAND_SUBCOMMANDS` + `E_PLAN_INVALID`(13) + `capabilities` 写命令标记与 `subcommands` + `doctor` 锁检查，服务层零改动；协议套件 156/156、Phase 2B 套件 87/87、端到端冒烟 47/47 + 12/12、全量门禁 59 套件全绿、动态巡检 60 入口通过；Q-07 / Q-08 按推荐拍板**；**v3.2.0 Phase 3 Step 4 已完成（2026-12-27）：`tests/test_ai_cli_phase3.py` 313/313（AC-P3-1~20 命令面侧逐条全绿）、`tests/test_ai_cli_frozen.py` 扩到 18 命令 + 写命令冻结冒烟 41/41、重新 PyInstaller 打包 51.2MB / 113 文件（不带 ffmpeg）、三处 AC 驱动的代码改动（`settings_source` / `settings_path` / `settings_error` 入 envelope、未扫描库「先运行 scan」warning、`apply` 冲突明细相对化与 `show-plan` 同口径）、全量门禁 **60 套件**（59 绿 + 已知 BL-027）、动态巡检 60 入口通过；AC-P3-11 口径已在文档定稿（`apply` / `cancel-plan` 严格 10，`show-plan` 只读审计照常 exit 0）；**v3.2.0 Phase 3 Step 5 已完成（2026-12-27）：GUI 五处写入口切服务层 + 加锁（改名 / 归整切 `apply_plan`，回执撤销切 `preview_undo` + `undo_batch`，写标签与「撤销上一批」只加锁）、服务层 `apply_plan` 追加四个可选参数与 `ops_to_items()`（默认与 CLI 一致）、新增 `tests/test_gui_write_ops.py` 42/42、`tests/test_write_ops_core.py` 104/104、全量门禁 61 套件全绿、动态巡检 60 入口通过；**v3.2.0 Phase 3 Step 6 已完成（2026-12-27）：文档收尾——`docs/design/AI_CLI.md` 升为含 Phase 3 的 as-built、`docs/guide/ONBOARDING.md` 补 Phase 3（18 命令 / 61 套件 / core 47 模块）、PRD 升 **v1.3** 回写 7 处偏差、计划书 §5.4 回写、任务书 Step 6 记录、BACKLOG 增量、handoff 续十四；**Phase 3 全部完成（Step 0~6），`PLANNED` 清空、18 命令、26 错误码；已随 v3.2.0 发布**｜**基线**：规划期基线 v3.1.0（2026-12-24；`APP_VERSION=3.1.0`）；当前已发布 v3.2.0（2026-12-27；`APP_VERSION=3.2.0`、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`）
> **配套文档**：[BACKLOG.md](BACKLOG.md)（需求池 BL-001~028）、[PRD_v3.2.0_AI接入CLI.md](PRD_v3.2.0_AI接入CLI.md)（评审稿 v1.3）、[TASK_AI_CLI接口.md](TASK_AI_CLI接口.md)（计划书；命令面、JSON 协议、代码架构、打包细节以它为准，本文不重复）、[TASK_AI_CLI_实施.md](TASK_AI_CLI_实施.md)（Phase 0 任务书与实施记录）、[AI_CLI.md](../design/AI_CLI.md)（CLI as-built，含 Phase 3）、[UI_SHELL.md](../design/UI_SHELL.md)、[VERDICT_STATES.md](../design/VERDICT_STATES.md)、[WRITE_SERVICE.md](../design/WRITE_SERVICE.md)（Phase 3 写操作服务层设计书 v1.5）、[TASK_AI_CLI_Phase3.md](TASK_AI_CLI_Phase3.md)（Phase 3 任务书）
> **使用方式**：本文件只排顺序、范围、门禁与待拍板。每阶段开工前按 `docs/guide/DOCS_CONVENTION.md` 拆正式任务书（v3.1.1 → `TASK_v3.1.1_便携入口与对比度.md`；v3.2.0 → `TASK_AI_CLI_实施.md`）。所有代码与文档改动默认不提交、不推送；**发版动作需另行批准**。

---

## 0. 总纲

### 0.1 排序与理由

| 顺序 | 阶段 | 内容 | 规模 | 进入条件 | 不做 / 不先做的后果 |
|---:|---|---|---|---|---|
| 1 | v3.1.1 小修复 | BL-026 便携模式可见入口 + BL-009 主题对比度（**已完成，未发版**） | S（半天到 1 天） | 用户确认 BL-026 不是 P2d 有意暂收（§4 Q1，已拍板） | 已发布版本里便携模式与便携凭据保险箱在界面上不可达；发布说明挂着的对比度遗留继续挂 |
| 2 | v3.2.0 Phase 0 | 协议骨架（`capabilities` / `version` / `doctor`）+ 冻结 console stdout 实测 —— **已完成（2026-12-27，AC-P0-1~4 通过）** | S–M（0.5–1 天） | PRD §0 四项拍板（§4 Q4） | 整个 v3.2.0 最大的技术不确定性（冻结版 stdout 被吞）没被证伪，Phase 1 会在错误假设上开工 |
| 3 | Phase 1 前置 | BL-001 / DEP-01：六态口径抽到 `core/` 的 Qt-free 单一实现（与 BL-008 合并设计）—— **已完成（2026-12-27，门禁 52/52）** | M | Phase 0 的 AC-P0-4 通过 | Phase 1 开不了工；若先做 BL-008 再抽，同一套口径要抽两遍 |
| 4 | Phase 1 | 只读 `scan` / `query` / `report` + Q8~Q11 落地 —— **已完成（2026-12-27，验收套件 174/174、门禁 53/53）** | M（1–2 天） | AC-P0-4 通过 + BL-001 完成 | v3.2.0 只读闭环没打通，Phase 2–4 无从谈起 |
| 5 | Phase 2 | `duplicates` / `receipts` / `advise` + `--redact-paths` —— **已完成（2026-12-27，验收套件 87/87、协议 135、冻结 25、门禁 54/54）** | M（1–2 天） | Phase 1 退出 ✅ | v3.2.0 只读面不完整，AI 拿不到查重 / 回执 / 建议 |
| 6 | Phase 2B | 只读余项 `verify` / `sentinel` / `export` —— **已完成（2026-12-27，验收套件 86/86、协议 136、冻结 29、门禁 55/55）** | S–M（0.5–1 天） | Phase 2 退出 ✅（按推荐：先把只读面补齐再进 Phase 3） | `verify` / `sentinel` / `export` 挂着 `E_NOT_IMPLEMENTED`，AI 拿不到传输校验 / 新歌哨兵 / 统一导出，只读面不闭合 |
| 7 | Phase 3–4 | 受控写操作（`plan` / `apply` / `undo`）→ 冻结发布；**Phase 3 前置已完成（2026-12-27：设计书 + 任务书 + Step 0 实测），Step 1 已完成（三个 `core` 模块 + 三套单测），Step 2 已完成（`core/write_ops.py` 服务层 + 单测 96/96），Step 3 CLI 六命令接线已完成，Step 4 已完成（验收套件 313/313 + 冻结包重打包 51.2MB + 写命令冻结冒烟 41/41 + 全量门禁 60 套件），Step 5 已完成（GUI 五处写入口切服务层 + 加锁，新套件 42/42 + 全量门禁 61 套件全绿），Step 6 已完成（文档收尾：AI_CLI as-built 含 Phase 3 / ONBOARDING / PRD v1.3 回写 7 处偏差 / 计划书 §5.4 / 任务书 / BACKLOG / handoff 续十四）—— **Phase 3 全部完成** | L（合计约 3–6 天） | 各阶段门禁（§2.5）；Phase 3 进入条件已满足（DEP-02 方案确认 ✅） | v3.2.0 主线空转 |

排序依据：**先修已发布版本的可达性缺口，再证伪最不确定的技术假设，最后才写量大面广的功能代码。** 第 1 步与第 2 步互不依赖，可并行；但 v3.1.1 是否单独发版由 §4 Q3 决定。

### 0.2 全程不变量（任何阶段不得违反）

- `core/analyzer.py` 判定口径与评分公式不动（DEC-001 口径冻结）。若必须动：附 `dev/compare_new_vs_legacy.py` 全字段比对 diff=0，并递增 `ENGINE_VERSION`。
- `SCHEMA_VERSION=6` 不变（v3.2.0 计划文件式存储，不升 schema）。
- 每阶段收尾必跑：`python tests/run_all.py` 全绿（新增 `tests/test_*.py` 会被自动发现）；改动 GUI 接线或六态封装时加跑 `python dev/audit_slots_dynamic.py`。
- 旧入口行为不回退：`SonicCheck.exe --scan / --export-manifest / --verify / --sentinel`（`main.py:446–483`）保持原样。
- `cli/` 不得 import `PyQt6` / `widgets` / `main_window` / `app_controllers`（新增静态断言，见 PRD §9.1）。
- 文档随代码走：`design/` 写 as-built，改代码顺手修文档；发版同步 README、release notes、handoff、BACKLOG。

### 0.3 本计划不做

- 不加新判定能力、不接 LLM 建议、不做 MCP（PRD B-05 / B-07）。
- 不做 BL-016 旧入口清理（需单独立任务书）、BL-012 / BL-018 压测与跨库性能、BL-010 / BL-011 / BL-013~015 验收缺口。
- 不做 BL-022 / BL-023 / BL-024 / BL-025 文档与入库流程（另议，见 §4 Q6 / Q7）。
- 不推 Gitee（DEC-020 弃用）；不在本计划内执行任何发版动作。

---

## 1. v3.1.1 小修复：便携模式入口 + 主题对比度

### 1.1 目标与非目标

**目标**

- 便携模式在 v3.1 单壳里有可见、可理解的入口，并保持既有安全语义：启用需已选当前曲库、失败不留半启用状态、关闭只删本机指针且 U 盘配置保留。
- `TEXT_MUTED` 与主按钮白字对比度达到 WCAG AA 正文标准（4.5:1）。

**非目标**

- 不重做便携配置迁移逻辑（`enable_portable` / `disable_portable` 行为不变）。
- 不删隐藏的 `btn_cockpit` 与 `CockpitDialog`（属 BL-016）。
- 不改便携凭据保险箱加密方案；不做多主题 / 主题切换。

### 1.2 现状与差距（代码事实，2026-12-27 核对）

| 事实 | 证据 |
|---|---|
| 便携模式唯一开关是 `CockpitDialog.chk_portable` | `widgets/cockpit_dialog.py:60`（信号 `portable_toggled` 见 `:27` / `:86`） |
| 开关链路：`on_cockpit` 内 `on_portable` → `MainWindow.apply_portable_mode` → `core.user_paths.enable_portable / disable_portable` | `app_controllers.py:1386–1401`、`main_window.py:1085–1114`、`core/user_paths.py:82–135` |
| 该对话框唯一入口 `btn_cockpit` 在 v3.1.0 P2d 被隐藏，但对象与信号仍在 | `main_window.py:439`（创建）、`:445`（`.hide()`）、`:649`（仍连 `on_cockpit`） |
| 21 个注册动作里没有驾驶舱 / 便携入口 | `main_window.py:666–778`（`_setup_actions` 的 ActionSpec 列表） |
| 设置页「便携凭据保险箱」要求已是便携模式：非便携时 `chk_vault` 置灰并提示「保险箱仅便携模式可用（当前为本机配置）」 | `app_controllers.py:1235`（`vault_portable=bool(portable_root())`）、`widgets/settings_dialog.py:237–241` |
| 便携状态存在本机指针文件 `~/.soniccheck/portable_root.txt`；指针失效（U 盘拔了）时 `portable_root()` 返回空串 | `core/user_paths.py:23–24`、`:54–71` |
| 启用时把本机配置（`ai_config.json` / `libraries.json` / `settings.ini` / `credential_vault.json`）复制到 `<曲库>/.soniccheck/config/`，不覆盖 U 盘已有文件，最后写指针；关闭只删指针 | `core/user_paths.py:27`、`:82–124`、`:127–135` |
| `TEXT_MUTED = #6B7080` 对卡片 3.76:1、内嵌 3.89:1、窗口底 3.96:1、选中行 3.08:1（均 < 4.5:1） | `widgets/theme/tokens.py:32`；对比度按 `tests/test_theme_p0.py:34–47` 的算法复算 |
| 主按钮白字对强调渐变：白对 `#8B6CFF` 3.69:1、白对 `#4C8EFF` 3.17:1 | `resources/theme/dark.qss.tpl:81–88`（`#StartButton`）、`:839–844`（`#btn_adopt`）；`$text_on_accent` 全模板仅这两处使用 |
| 改 token 会撞硬编码断言 | `tests/test_theme_p0.py:56–65` 写死 `text_muted` / `accent_start` / `accent_end` 等值 |
| 置灰文字随 token 走，不需要改测试 | `tests/test_v22_ui.py:72–74`、`:145` 断言的是 `theme_color("text_muted")` |

### 1.3 方案

#### 1.3.1 便携模式入口（BL-026）——方案 A（Q1 / Q2 已拍板）

**推荐：在工作台左侧 `HealthPanel` 增加「便携模式」开关，作用对象固定为「当前曲库」，立即生效 + 二次确认。**

理由：便携是「配置随当前曲库走」的库级属性；多曲库上下文的常驻入口在 v3.1 只剩工作台健康卡（驾驶舱已隐藏）；`HealthPanel` 是纯视图、只发信号（`widgets/health_panel.py:19–100`），加开关不碰文件系统；控制器侧在 `on_workbench` 的接线处加一个处理函数即可（`app_controllers.py:1461–1487`），复用 `on_portable` 的既有三段逻辑。

实施要点（**已按此落地**，两处与初稿不同，见下）：

1. `widgets/health_panel.py`：新增 `chk_portable`（文案「便携模式（配置随当前曲库走）」；tooltip 说明 U 盘 / 换机场景）与 `portable_toggled = pyqtSignal(bool)`；新增 `set_portable_state(enabled, bound_root="")`：勾选态 = `bool(enabled)`，状态标签 `#PortableStatus` 显示「已开启：配置随「<root>」走」/「未开启：配置在本机」。**不置灰**：初稿设想「绑定在别的曲库时置灰开关」，落地时放弃——那会挡住「绑定曲库不是当前曲库时关闭便携」这条合法路径。
2. `widgets/workbench_window.py`：按既有转发方式加 `hp.portable_toggled.connect(self.portable_toggled.emit)`（参照 `:196–222`），并加 `set_portable_state` 委托。
3. `app_controllers.py`：`on_workbench` 接 `wb.portable_toggled.connect(self._workbench_portable_toggled)`；`_workbench_refresh` 里补 `wb.set_portable_state(bool(portable_root()), portable_root())`；处理函数：未选当前曲库 → warning 并复位；启用 / 关闭都弹二次确认（默认「否」），启用文案写明目标目录、不覆盖 U 盘已有配置、不改音频、U 盘拔出退回本机，绑定在别的曲库时追加「确认后改为当前曲库」；关闭文案写明当前绑定与「U 盘配置原样保留」；确认后调 `apply_portable_mode`（启用传 `cur`，关闭传 `portable_root() or cur`），失败 warning；**结尾统一 `_workbench_refresh()` 复位**。
4. 不改 `CockpitDialog`（保留兼容，BL-016 统一清理时再删）。`HealthPanel` 新增构造参数 `show_portable: bool = False`，**默认不建控件**——`CockpitDialog` 内嵌健康卡且自带页脚 `chk_portable`（`widgets/cockpit_dialog.py:53–87`），默认创建会出现两个便携开关；工作台显式传 `show_portable=True`。
5. 保险箱联动不用额外处理：便携状态变化后，`apply_portable_mode` 已调用 `_check_portable_ai_key()` / `_check_portable_vault_locked()`（`main_window.py:1110–1112`）；设置页的保险箱可用性每次打开都按 `portable_root()` 现算（`app_controllers.py:1235`）。
6. 兼容性护栏：新标签用 `objectName="PortableStatus"`（不用 `MutedHint` / `SubHeading`，`tests/test_workbench_ui.py` 断言工作台内这两个 objectName 各 2 个），不使用 `setStyleSheet`（该测试断言无内联样式残留）；`set_portable_state` 内部 `blockSignals` 避免信号回环；`tests/test_readonly_panels.py`、`tests/test_theme_p1.py`、`tests/test_theme_review_fixes.py` 的无参构造行为不变。

**备选 B（改动更小，但不推荐做首选）**：设置页「高级」组加开关，OK 时生效。缺点是模态框内改状态与「取消」语义冲突（取消后开关已改），且同一次会话里保险箱区块的可用性不会重算，要额外加刷新逻辑。

**备选 C**：顶栏曲库切换器菜单项。缺点是菜单项承载状态开关不直观。

#### 1.3.2 主题对比度（BL-009）——**已落地取值**

- `TEXT_MUTED`：`#6B7080` → **`#8A8FA1`**（对卡片 5.77:1、内嵌 5.96:1、窗口底 6.08:1、选中行 4.73:1，四种表面全部 ≥ 4.5:1），仍明显低于 `TEXT_SECONDARY = #9CA0AB`（7.11:1），层级可分辨。
- 主按钮白字：**不改全局 `$accent_start` / `$accent_end`**（它们同时用于边框、焦点环、进度条渐变：`dark.qss.tpl:63` / `:153` / `:186` / `:338` / `:956`），新增按钮专用 token `BTN_PRIMARY_*` 并注册进 `TOKENS`（`btn_primary_start` 等 6 个键，不注册会在渲染后残留 `$`），只用于 `#StartButton`（base / hover / pressed）与 `#btn_adopt`（base）的渐变。落地取值：

| 状态 | 渐变 | 白字对比度 |
|---|---|---|
| base | `#6F52E0` → `#3570E0` | 5.30:1 / 4.62:1 |
| hover | `#7858E4` → `#3871E2` | 4.87:1 / 4.54:1 |
| pressed | `#5F4BCE` → `#2A62D0` | 6.21:1 / 5.59:1 |

  与初稿的差别：初稿写「hover 不再比常态更亮（改用 `border-color: $accent_text` 表达悬停）」，落地保留了一档**略亮但仍 ≥ 4.5:1** 的 hover 填充（`#7858E4` / `#3871E2`），悬停反馈更明显；`border-color: $accent_text` 同时保留。
- 同步更新 `tests/test_theme_p0.py` 的硬编码期望值（`text_muted` → `#8A8FA1`），并新增 §2b 防回退断言：`text_muted` 对四种表面 ≥ 4.5:1；六个按钮 token 对白字 ≥ 4.5:1；模板中含 `color: $text_on_accent` 的块必须引用 `$btn_primary_start`（恰好 2 块）；渲染 QSS 含新色值。
- `TEXT_DISABLED`（`#555A69`）按 WCAG 豁免，不动。

### 1.4 分步实施（每步可独立提交、可回退）

| 步 | 内容 | 主要改动文件 | 验证 | 状态 |
|---:|---|---|---|---|
| 1 | 便携开关视图层 | `widgets/health_panel.py`、`widgets/workbench_window.py` | 新套件 `tests/test_portable_entry_v311.py`：信号发射、状态同步不发信号、两种构造 | 已完成 |
| 2 | 控制器接线 + 确认弹窗 + 刷新 | `app_controllers.py` | 同上（取消 / 未选曲库 / 失败 / 真实启用与关闭）；另跑 `python dev/audit_slots_dynamic.py` | 已完成（巡检 60 入口无异常） |
| 3 | 对比度 token + QSS + 测试 | `widgets/theme/tokens.py`、`resources/theme/dark.qss.tpl`、`tests/test_theme_p0.py` | `python tests/test_theme_p0.py`（101/101，含 §2b 防回退） | 已完成 |
| 4 | 全量门禁 | — | `python tests/run_all.py` 全绿 | 已完成（49/49） |
| 5 | 文档同步 | `docs/design/UI_SHELL.md`（便携入口与 token 值）、`docs/tasks/BACKLOG.md`（BL-026 / BL-009 状态）、`docs/release/release_notes_v3.1.1.md`（若发版） | 文档自查 + 断链检查 | 进行中（UI_SHELL / BACKLOG / 本计划已回写） |

### 1.5 验收标准（给定 — 当 — 则）

| 编号 | 给定 | 当 | 则 |
|---|---|---|---|
| AC-1 | 未开便携、已选当前曲库 | 在工作台勾选「便携模式」并确认 | `<曲库>/.soniccheck/config/` 出现 `portable.json` 与复制过来的配置；本机指针文件写入该曲库路径；日志提示配置目录；`portable_root()` 返回该曲库 |
| AC-2 | 未选择曲库 | 勾选「便携模式」 | 提示「请先在主窗口选择曲库文件夹」；状态与文件均不变 |
| AC-3 | 已开便携 | 取消勾选并确认 | 只删本机指针；U 盘配置原样保留；`portable_root()` 返回空串 |
| AC-4 | 已开便携且保险箱已启用 | 重新打开设置 | 「便携凭据保险箱」可勾选（非置灰），状态文案为「已启用（口令保护）」 |
| AC-5 | 曲库目录不存在或不可写 | 启用便携 | 弹 warning；无半启用状态（不写指针、不留 marker） |
| AC-6 | 便携绑定在曲库 A、当前曲库是 B | 打开工作台 / 操作开关 | 开关**不置灰**（初稿的置灰已放弃，见 §1.3.1），状态标签显示「已开启：配置随「A」走」；勾选启用时确认文案追加「便携模式当前绑定在 A，确认后改为当前曲库」；取消勾选时按绑定根 A 关闭（不受当前曲库影响），确认文案写明当前绑定 |
| AC-7 | 任意 | 跑门禁 | `python tests/run_all.py` 全绿（48 + 新增 = 49）；`python dev/audit_slots_dynamic.py` 通过 |
| AC-8 | 任意 | 计算对比度 | `text_muted` 对四种表面、主按钮白字对按钮 token 均 ≥ 4.5:1（由测试断言） |

### 1.6 风险与回退

| 风险 | 影响 | 缓解 | 回退 |
|---|---|---|---|
| 用户以为关闭便携会丢配置 | 误操作焦虑 | 确认文案写明「U 盘里的配置保留，可随时重开」；关闭只删指针（现状即如此） | 文案回退 |
| 开关与隐藏驾驶舱并存，出现两个入口 | 后续清理时遗漏 | 驾驶舱保持隐藏；BL-016 统一清理 | `git revert` |
| token 变亮导致视觉层级变平 | 弱提示不再「弱」 | `#8A8FA1` / `#858A9C` 二选一，保留与 secondary 的差距；出图目视 | 只改回 `tokens.py` 与测试期望 |
| 开关位置不符合预期 | 返工 | 先在 §4 Q2 拍板再动手 | 视图层与控制器层分步提交，可只回退其中一步 |

### 1.7 发版清单（**需用户批准后才执行**）

1. `main_window.py:72` `APP_VERSION` → `3.1.1`。
2. `docs/release/release_notes_v3.1.1.md`：已知问题与边界逐条对齐 BACKLOG。
3. README：下载链接与版本号、里程碑补一条小版本说明。
4. `docs/handoff/INDEX.md` 状态表；`docs/tasks/BACKLOG.md`：BL-026 / BL-009 标 `已闭环 @v3.1.1` 并移入归档区。
5. 打包 `dist/SonicCheck_v3.1.1_win64.zip` → GitHub Release + AtomGit 附件（单附件上限 2GB，需手工上传）；Gitee 不推。
6. 推送 origin / GitHub，并手动触发 AtomGit 镜像同步。

**当前进度（2026-12-27，v0.16 更新）**：**Q3 已被 P0 拍板覆盖——v3.1.1 并入 v3.2.0 一次发布**，本节的 6 步发版清单不再单独执行；对应动作并入 v3.2.0 发版（`APP_VERSION` 升 `3.2.0`，打包 `dist/SonicCheck_v3.2.0_win64.zip`，Release / AtomGit 同步都走 `v3.2.0`）。原 1 已随 Step 1 完成（版本号已升 `3.2.0`）；2 已改状态行「已并入 v3.2.0，未单独发版」；3 已做（README 版本块 / 下载区 / M18 与 `使用说明.txt` 已切 v3.2.0 并补 AI CLI）；4 待发版后把 BL-026 / BL-009 标 `已闭环 @v3.2.0`；5、6 未做（待用户批准）。v3.1.1 的代码与文档仍保留在 main 历史（`f4e8c4d` / `0601f1a`）。

### 1.8 v3.2.0 P0 发版收尾进度（2026-12-27）

- **拍板**：v3.1.1 并入 v3.2.0 一次发；发版 zip 同 v3.1.0 结构（`SonicCheck.exe` + `_internal/`）+ `SonicCheckCLI/` 子目录，不加 `使用说明.txt`。
- **Step 1（已完成，本地提交）**：`main_window.py` `APP_VERSION` / `cli/runtime.py` `_FALLBACK_APP_VERSION` → `3.2.0`；README 顶部版本块 / 目录 / 下载区 / 新增「AI CLI（SonicCheckCLI）」节（18 命令 / 用法示例 / 退出码表）/ 目录结构 / 里程碑 M18；`使用说明.txt` 标题升 v3.2.0 + 「命令行模式」；`docs/release/release_notes_v3.2.0.md` 草稿；`release_notes_v3.1.1.md` 状态行；`tests/test_theme_review_fixes.py` README 版本断言同步（v3.1.0 → v3.2.0）；BACKLOG / handoff 续十五。
- **Step 2（已完成，2026-12-27）**：`tests/run_all.py` 首跑 59/61（`test_ai_cli_frozen.py` 因旧 CLI 冻结包还报 3.1.0 失败 1 项；`test_theme_p2d.py` 为已知 BL-027）→ 重打包后复跑 **60/61 绿**（唯一失败仍是 BL-027 `test_theme_p2d.py`：断言 22/22 全过、退出阶段崩溃；同日单跑 22/22、exit 0）；`dev/audit_slots_dynamic.py` 60 入口无异常。
- **Step 3（已完成，2026-12-27）**：`pyinstaller --noconfirm --clean SonicCheck.spec` → `dist/SonicCheck` 290 文件 / 447.6MB（含内置 ffmpeg）；`pyinstaller --noconfirm SonicCheckCLI.spec` → `dist/SonicCheckCLI` 113 文件 / 51.2MB、不含 ffmpeg、`version` 报 `app_version 3.2.0`；`tests/test_ai_cli_frozen.py` **41/41**；组 `dist/SonicCheck_v3.2.0_win64/`（`SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`）→ `dist/SonicCheck_v3.2.0_win64.zip` **209,517,983 bytes**，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`；解压到中文 + 空格路径、从 `C:\` 实测 AC-P4-1：`doctor --dir`（ffmpeg / ffprobe 经发布包 `_internal` 兄弟目录 `ok`、写锁 `free`）/ `scan`（2 首 exit 0）/ `query`（matched 2，`--redact-paths` 时 `root=<ROOT>`）/ `report --format html --out` / `export --format csv --out` / `duplicates` / `sentinel` / `plan rename → show-plan → apply --confirm`（applied 2 / failed 0）→ `undo --confirm`（改名全部复原）/ 旧 `SonicCheck.exe --scan --out csv`（exit 0）全通过。顺带发现并修正：README 与 `使用说明.txt` 的 `doctor` 示例应为 `doctor --dir <目录>`（`doctor` 无位置参数，写错会返回 `E_BAD_ARGS` 2）。
- **Step 4–5（已完成，2026-12-27）**：main `3aebf91` 推 `origin` / `github`；附注 tag `v3.2.0`（对象 `444d56b` → commit `3aebf91`）推 `origin` / `github`；GitHub Release 草稿（id `499497430`）→ 上传 `SonicCheck_v3.2.0_win64.zip`（asset id `951995632`）→ API 核对 size 209517983 / digest `sha256:b88e634d…67302b5` / state uploaded → Publish（`published_at 2026-12-27T11:57:10Z`，Latest，Immutable；直链经 `github.com` 302 → HTTP 200、Content-Length 209517983、`application/octet-stream`）→ AtomGit Pull 手动同步（`main` `3aebf91`、tag `v3.2.0` → `444d56b` → `3aebf91`）+ Release 上架（`release_status=latest`，target `3aebf913…`，attach id `499677`，直链 HTTP 200、Content-Length 209517983、`application/zip`）→ 回填 `release_notes_v3.2.0.md` / `handoff/INDEX.md`（续十六） / ROADMAP / BACKLOG / 任务书 → 回填文档提交并推 `origin` / `github`（AtomGit 第二次 Pull 同步一度被平台限流，2026-12-27 23:57 已手动同步到位：AtomGit `main` = `73f6941`，四端一致）。CI：推 tag 后 build（run 52102298094）与 tests（run 52102258581）失败——`.gitignore` 的 `*.spec` 使 `SonicCheck.spec` / `SonicCheckCLI.spec` 未入库，`test_ai_cli_protocol.py` 3 项失败，`v3.2.0-ci` 草稿未生成；2026-12-28 已修：`.gitignore` 放行两个打包 spec 入库。

---

## 2. v3.2.0 AI 接入 CLI（按 PRD + 计划书执行）

### 2.1 目标与非目标

- 目标：给 SonicCheck 增加机器优先、默认只读、计划与执行分离、可撤销的 `SonicCheckCLI.exe`，让 AI 助手不依赖 GUI 自动化就能完成扫描、查询、报告、建议与受控写操作（PRD 一句话）。
- 非目标：见 PRD §3.2（不做删除命令、不做跳过确认的写操作、不做遥测、不强制依赖 LLM、不把 GUI 工作台搬进 CLI）。

### 2.2 开工前置

**拍板（PRD §0）**：① 是否立项为 v3.2.0 独立里程碑；② 首发范围（只读 Phase 0–2 + 受控写操作 rename / organize + undo，Phase 3）；③ 产品红线（默认只读、plan → apply `--confirm`、全程可撤销、无删除命令）；④ 计划书 § 十三 的 7 项按 PRD §8 默认建议执行。PRD 写明「评审不反对即生效」，一句「按默认建议」即可放行 Phase 0。

**依赖（PRD §2.2）**

| 编号 | 依赖 | 状态 | 本计划对应 |
|---|---|---|---|
| DEP-01 | 六态 Qt-free 单一实现 | **已完成（2026-12-27：`core/verdicts.py` + `tests/test_verdicts_core.py` 63 项，门禁 52/52）** | §0.1 第 3 步（BL-001，与 BL-008 合并设计） |
| DEP-02 | Qt-free 写操作服务层 | **Step 2 已落地（2026-12-27）**：`core/write_ops.py`（只做编排、文件动作仍调既有 core 原语、统一 `WriteOpError`）+ `tests/test_write_ops_core.py` 96 项；**Step 3 CLI 接线已完成（服务层闭环）**；设计书 v1.3（Q-01~Q-06 与 Q-07 / Q-08 均已拍板） | Phase 3 进入条件（BL-002）✅ 方案已确认 + 服务层已实施 + CLI 已接线 |
| DEP-03 | 曲库写锁 / 单实例锁 | **Step 1 已落地（2026-12-27）**：`core/wlock.py`（`msvcrt.locking` 非阻塞、失败 → `E_LIB_LOCKED` / 14；锁区落在 EOF 之外；`probe` 非破坏性）+ `tests/test_wlock.py` 32 项（含跨进程） | Phase 3 新实现项（BL-003） |
| DEP-04 | 无 Qt 读取安全模式 / 便携设置 | **Step 0 布局实测 + Step 1 已落地（2026-12-27）**：`core/settings_reader.py`（便携 INI / 注册表 / default / error 四来源，只读）+ `tests/test_settings_reader.py` 46 项 | Phase 3（BL-004） |
| DEP-05 | 冻结 console 程序 stdout 实测 | **已验证（2026-12-27，AC-P0-4 通过）** | Phase 0 首要验收；实测记录见 §2.3 |
| DEP-06 | 门禁基线 | 满足（51 套件全绿，含 v3.1.1 与 Phase 0 新增套件） | 每阶段收尾 |
| DEP-07 | scanner 已排除 `.soniccheck` | 满足 | 验收时顺带断言 |

### 2.3 Phase 0：协议骨架与 stdout 实测（下一批要写的代码）

**范围**

- `cli/` 包骨架：`__init__.py`、`__main__.py`、`app.py`、`args.py`、`protocol.py`、`errors.py`、`runtime.py`，以及 `commands/capabilities.py`、`commands/doctor.py`；`version` 命令同批实现（计划书 §9.1 的 `commands/` 清单里没有独立 `version.py`，落点在 `app.py` 或 `capabilities.py`，开工时定）。
- `cli_main.py` 独立 console 入口。
- `SonicCheckCLI.spec`：`console=True`、onedir、`excludes=['tests']`，资源仍带 `resources/ffmpeg/`（计划书 §9.3；**Phase 0 按此实现，Q8 拍板后 Phase 1 起改为不带 ffmpeg**，见 §4 Q8 / PRD B-16）。现 `SonicCheck.spec:29` 是 `console=False`，不要改它。
- `tests/test_ai_cli_protocol.py`：envelope 结构、退出码、stdout 无日志污染、`cli/` 的 import 审计（不 import PyQt6 / widgets / main_window / app_controllers）。

**明确不做**：`scan` / `query` / `report`（Phase 1）；任何写操作；LLM；MCP。

**验收**（PRD §9.2）：AC-P0-1 `python -m cli capabilities` 输出合法 JSON 且 `ok:true`；AC-P0-2 `version` 返回四个版本号；AC-P0-3 `doctor --dir <lib>` 报告 ffmpeg / 状态库 / 权限且不写业务数据；AC-P0-4 冻结目录里 `subprocess.run([... "capabilities"], capture_output=True)` 能完整解析 JSON、exit 0。门禁：`python tests/run_all.py` 全绿。

**风险与回退**：AC-P0-4 不过就停在这里——先试 `--out` 兜底或调整打包（console=True + onedir），不进入 Phase 1。Phase 0 的代码全在新目录，回退 = 删 `cli/`、`cli_main.py`、`SonicCheckCLI.spec` 与新测试，不影响现有 GUI 与旧 CLI。

**工期**：0.5–1 天（计划书 §十）。

**实施记录（2026-12-27，已完成）**

- 落地：`cli/`（`__init__` / `__main__` / `app` / `args` / `protocol` / `errors` / `runtime` / `commands/{capabilities,doctor}`）、`cli_main.py`、`SonicCheckCLI.spec`（`console=True`、onedir、`excludes=['tests']`、只带 `resources/ffmpeg/`、`upx=False`）、`tests/test_ai_cli_protocol.py`、`tests/test_ai_cli_frozen.py`；as-built 设计书 `docs/design/AI_CLI.md`、任务书 `docs/tasks/TASK_AI_CLI_实施.md`。**未改动任何已跟踪文件**。
- 开工时定的落点：`version` 与 `capabilities` 同模块；`--help` / `--version` 走 envelope（守住「stdout 只有 JSON」）；`--format jsonl` 对非流式命令 `E_BAD_ARGS`；`--out` 写文件并在 `meta.out` 给 `path` / `size` / `sha256`；计划中命令 → `E_NOT_IMPLEMENTED`（退出码 2）并在 `capabilities.planned` 单列。
- AC 结果：AC-P0-1 / AC-P0-2 / AC-P0-3 / **AC-P0-4** 全过；协议套件 128/128、冻结套件 18/18、全量门禁 51/51；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动。
- 关键取舍：状态库用 sqlite3 `immutable=1`（**实测 `mode=ro` 会补建 `-shm`（32KB）与 `-wal`（0 字节）**，违反「doctor 不写盘」），并报 `wal_present` / `wal_bytes` / `shm_present` / `journal_present` / `stale_risk`；配置目录「不存在但父目录可写」记 `absent` 且 `ok=true`（doctor 不创建目录），避免新机器被判不健康。
- 产物：`dist/SonicCheckCLI/SonicCheckCLI.exe`（4.7MB）+ `_internal/`，合计 **364.0MB**（ffmpeg / ffprobe 313.5MB + numpy 19.5MB + 运行时）→ 超出 PRD B-03「初始门槛增量 ≤100MB」，登记 **BL-028**；**Q8 已拍板（2026-12-27）：CLI 不带 ffmpeg，改为定位同 zip 内 GUI 的 `_internal/resources/ffmpeg/` 或系统 PATH**，Phase 1 落地（`core/ffmpeg_locator.py` 追加兄弟目录候选 + spec 去掉 ffmpeg datas + 补测试），Phase 0 产物不重打包。
- 遗留：`tests/test_theme_p2d.py` 解释器退出阶段偶发 access violation（断言 22/22 全绿后崩溃，`run_all.py` 按退出码判失败），与 Phase 0 无关（该套件不 import `cli/`，工作区无已跟踪文件改动），登记 **BL-027**，未擅自改 GUI 套件。
- 遗留口径**已拍板（Q8~Q11，2026-12-27）**：`E_FFMPEG_MISSING` 退出码 **13**（EX-12）、`E_INTERRUPTED` **130**（EX-15）、部分失败新增 `E_PARTIAL_FAILED` + 退出码 **6**（EX-16，PRD 另补 EX-20 覆盖 `scan` 部分失败）；`E_PARTIAL_FAILED` 本期未实现，随 Phase 1 / Phase 3 落地（`cli/errors.py` + 协议套件 + `capabilities`）。

### 2.4 Phase 1–4 概要

| 阶段 | 范围 | 进入条件 | 退出条件 | 工期 | 关联 BL |
|---|---|---|---|---|---|
| Phase 1 | 只读 `scan` / `query` / `report`（JSON / JSONL / Markdown），旧 `--scan` 保持兼容 —— **已完成（2026-12-27）** | AC-P0-4 通过 ✅ + BL-001 完成 ✅（`core/verdicts.py`）+ Q8~Q11 口径已落地 ✅（ffmpeg 兄弟目录候选、`E_PARTIAL_FAILED` / 6、`E_FFMPEG_MISSING` / 13、`E_INTERRUPTED` / 130） | AC-P1-1 ~ AC-P1-5 全过（`tests/test_ai_cli_phase1.py` 174 项）；与 core / GUI 六态一致（`verdict_counts` 六键齐全） | 1–2 天 | BL-001、BL-008 |
| Phase 2 | `duplicates` / `receipts` / `advise`（纯规则，带 `rule_id` / `evidence` / `source`）+ `--redact-paths` + `E_BATCH_NOT_FOUND`(10) —— **已完成（2026-12-27）** | Phase 1 退出 ✅ | AC-P2-1 ~ AC-P2-7 全过（`tests/test_ai_cli_phase2.py` 87 项）；无写操作（只读断言音频与状态库字节不变） | 1–2 天 | — |
| Phase 2B | 只读余项：`verify`（拿传输清单校验目标介质，`E_VERIFY_MISMATCH` / 5）+ `sentinel`（默认 dry-run，`--write` 才写新歌标记 + 哨兵快照）+ `export`（csv / html / md / json 到 `--out`，`E_NOTHING_TO_EXPORT` / 3）；`PLANNED` 清到只剩 Phase 3 六项 —— **已完成（2026-12-27）** | Phase 2 退出 ✅ | AC-P2B-1 ~ AC-P2B-8 全过（`tests/test_ai_cli_phase2b.py` 86 项）；verify / export / sentinel(dry-run) 只读零修改 | 0.5–1 天 | — |
| Phase 3 | `plan` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`；计划文件、TTL、指纹校验、曲库写锁、安全模式、journal 接入 —— **前置 + Step 1 + Step 2 + Step 3 + Step 4 已完成（2026-12-27：三个 `core` 模块 + 三套单测 + `core/write_ops.py` 服务层 96/96 + CLI 六命令接线 + 验收套件 313/313 + 冻结包重打包 51.2MB / 写命令冻结冒烟 41/41 + 全量门禁 61 套件全绿），Step 5 已完成（GUI 五处写入口切服务层 + 加锁，`tests/test_gui_write_ops.py` 42/42），Step 6 已完成（文档收尾），**Phase 3 全部完成** | DEP-02 抽取方案确认 ✅（设计书 + Q-01~Q-08 拍板）+ Phase 2 退出 ✅ | AC-P3-1 ~ AC-P3-7（含并发 exit 14、安全模式）+ 设计书 §6 的 AC-P3-8~20 —— **AC-P3-1~20 命令面侧已逐条验收全绿（Step 4）** | 2–4 天 | BL-002、BL-003、BL-004 |
| Phase 4 | 冻结 `SonicCheckCLI.exe` 冒烟、发布文档、安装包说明（MCP 本期不做） | Phase 3 退出 | AC-P4-1 ~ AC-P4-2 | 1–2 天 | BL-007（后置） |

**Phase 1 实施记录（2026-12-27，已完成；本地提交、未推送）**

- 新增：`cli/library.py`、`cli/rows.py`、`cli/commands/scan.py`、`cli/commands/query.py`、`cli/commands/report.py`、`tests/test_ai_cli_phase1.py`（174 项）；改写 `cli/args.py`、`cli/app.py`；扩展 `cli/protocol.py`、`cli/commands/capabilities.py`、`cli/commands/doctor.py`、`cli/errors.py`、`core/ffmpeg_locator.py`、`SonicCheckCLI.spec`；同步 `tests/test_ai_cli_protocol.py`（132 项）与 `tests/test_ai_cli_frozen.py`（19 项）。
- Q8 落地：spec 去掉 ffmpeg datas，冻结 CLI 从 364.0MB 降到 **50.6MB**（BL-028 关闭）；`core/ffmpeg_locator.py` 追加 `_sibling_gui_dirs()`（同包 GUI 的 `_internal/resources/ffmpeg/`、`resources/ffmpeg/`）与 `candidate_paths()`。
- Q9~Q11 落地：`cli/errors.py` 新增 `E_PARTIAL_FAILED`（6）；`E_FFMPEG_MISSING`=13、`E_INTERRUPTED`=130 已实测；`capabilities` 六命令移出 planned，`capabilities.planned` 余 12 项。
- 验收要点：五态 + DRM 全覆盖（true 93 / fake 51 / lossy 45 / upscale 76）且音频文件 sha256/mtime 不变；二次 scan 全缓存、`--fresh` 重算；部分失败 6 / 全失败 4 / 无音频 3 / 缺 ffmpeg 13 / Ctrl+C 130（已完成条目已落库、jsonl 以 error 事件收尾）；query 过滤 / 排序 / 分页 `next_offset` / `--mark`；report json/md/html 共用同一份 doc，md/html 必配 `--out`、原子写、失败不写 `--out`；`scan --format jsonl` 事件流 started → progress → result|error。
- 门禁：`tests/run_all.py` **53/53**；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动；未改 GUI 接线，`dev/audit_slots_dynamic.py` 60 个用户入口无异常（`core/ffmpeg_locator.py` 仅增候选路径，GUI 默认查找顺序不变）。
- 未决：`verify` / `sentinel` 是否纳入 Phase 1 批次（仍标 `1-2`）；BL-008 二态→六态契约迁移是否同期（本期未动）；`ui-design-runs/`、`docs/skill/` 是否入库未确认。
- as-built 详见 `docs/design/AI_CLI.md`（Phase 0 + Phase 1 合订版）。

**Phase 2 实施记录（2026-12-27，已完成；本地提交、未推送）**

- 新增：`cli/dupdetect.py`（库内重复组只读发现，复用 `core.deduper.find_duplicate_groups`）、`cli/commands/duplicates.py`、`cli/commands/receipts.py`、`cli/commands/advise.py`、`tests/test_ai_cli_phase2.py`（87 项）；修改 `cli/args.py`（三命令 + 全局 `--redact-paths`，`IMPLEMENTED` 9、`PLANNED` 9）、`cli/errors.py`（`E_BATCH_NOT_FOUND`=10，退出码 10 含义扩写）、`cli/protocol.py`（`redact_paths` + 根路径变体）、`cli/library.py`（`fetch_dup_rows` / `fetch_duplicate_decisions` / `is_decided_state` / `count_batches` / `receipt_db` 只读挂接）、`cli/app.py`（注册三命令；`Context` 脱敏链路 + 自动登记 `data["root"]` + `_fail`/`emit_event` 脱敏）、`cli/commands/scan.py` / `report.py`（登记根、report 落盘前脱敏 `doc`）、`cli/commands/capabilities.py`（退出码、`conventions.state_db` / `redact_paths`）；同步 `tests/test_ai_cli_protocol.py`（135 项）、`tests/test_ai_cli_frozen.py`（25 项，新增三命令冻结冒烟）。
- 能力面：`capabilities.commands` 9 个（capabilities / version / doctor / scan / query / report / duplicates / receipts / advise），`planned` 剩 9 个（`export` ∈ 2；`verify` `sentinel` = `1-2`；`plan` `plans` `show-plan` `apply` `undo` `cancel-plan` ∈ 3）。
- 验收要点：duplicates 两路证据（`content_hash`/`fingerprint`、`tag`）与 23 字段 + `role`，已决组默认隐藏、`--include-ignored` 显示，`--min-score`/`--limit`/`--format text`；receipts 列表含 `scan` 批次（倒序）、明细 `undoable`、安全模式复制 `reversible=false`、已撤批、`E_BATCH_NOT_FOUND`(10)；advise 7 条规则、排序 / 编号 / summary、干净库 `advisory=[]`、insufficient 行进 `unverified[]`、`llm_advisory=null`、已决重复组跳过；`--redact-paths` 覆盖 data / warnings / error.details / report 正文落盘（json/md/html）/ scan jsonl 事件，`meta.out` 保留实际路径；EX-13 损坏库只读自愈、EX-14 未扫描库 exit 0 + warning。
- 门禁：`tests/test_ai_cli_phase2.py` 87/87、`test_ai_cli_protocol.py` 135/135、`test_ai_cli_phase1.py` 174/174、重新 PyInstaller 打包 `dist/SonicCheckCLI/` 51.1MB（不带 ffmpeg / ffprobe）、`test_ai_cli_frozen.py` 25/25、`tests/run_all.py` **54/54**、`dev/audit_slots_dynamic.py` 60 入口无异常；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动。
- 任务书：`docs/tasks/TASK_AI_CLI_Phase2.md`（含实施记录与验收结果）；as-built 见 `docs/design/AI_CLI.md`（Phase 0 + 1 + 2 合订版）。
- 未决（下一批前需确认）：`verify` / `sentinel` / `export` 是否纳入后续批次；Phase 3 需要先定 DEP-02（写操作抽取）方案与 BL-002/003/004 的落法；BL-008 未动；未推送、未发版。

**Phase 2B 实施记录（2026-12-27，已完成；本地提交 `21eb8ae`，未推送）**

- 新增：`cli/commands/verify.py`、`cli/commands/sentinel.py`、`cli/commands/export.py`、`tests/test_ai_cli_phase2b.py`（86 项）；修改 `cli/args.py`（三命令参数表、`FORMAT_CHOICES["export"]=("csv","html","md","json")`，`IMPLEMENTED` 12、`PLANNED` 6 且全为 Phase 3）、`cli/errors.py`（`E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13，退出码 3 含义扩写）、`cli/library.py`（`fetch_export_rows`：tracks 全列含 `spectrum`，仍只读）、`cli/commands/report.py`（抽 `collect_report_rows(root, ctx)` 共用读库口径）、`cli/app.py`（注册三命令）、`cli/commands/capabilities.py`（三命令退出码 `verify [0,2,5,13,20]` / `sentinel [0,2,13,20]` / `export [0,2,3,13,20]`；`writes_state_db` = `["scan","sentinel"]`；conventions 文案）；同步 `tests/test_ai_cli_protocol.py`（136 项）、`tests/test_ai_cli_frozen.py`（29 项，三新命令冻结冒烟）。
- 能力面：`capabilities.commands` 12 个（九命令 + verify / sentinel / export），`planned` 只剩 6 个 Phase 3 写命令；退出码 5 首次落地（`E_VERIFY_MISMATCH`，EX-04）。
- 验收要点：verify 一致 exit 0（`counts` 全 0、`truncated` 四键全 false）/ 不一致 exit 5（`error.details` 给 missing / size_mismatch / hash_mismatch / extra 四类结构化列表 + `counts` + `hint`，`--limit` 按类截断）/ extra 单独存在仍 exit 0 + warning / 清单不存在·非 JSON·版本不符·缺 files·`..` 均退出码 13；sentinel dry-run 零写入（状态库字节 + 哨兵快照均不变）、新增文件 `change=new`、未扫描库全列候选 + warning、`--write` 写 `kind=new_song, status=pending` 标记与快照（`enqueued` = 新歌数）、写后 dry-run 归零、快照不可写 → 13；export 四格式 + 默认 json、CSV 带 BOM 表头 = `CSV_COLUMNS`、HTML 含明细与扫描目录、MD / JSON 全量明细（`include_rows=true`）、`meta.out` 三元组与文件一致、无临时文件残留、空库 / 未扫描 → 3 且不写 / 不覆盖 `--out`、缺 `--out` → 2、父目录不存在 → 13、`--redact-paths` 对落盘正文脱敏（`meta.out` 保留实际路径，失败时 `details.root=<ROOT>` 且 warning 脱敏）。
- 门禁：`tests/test_ai_cli_phase2b.py` 86/86、`test_ai_cli_protocol.py` 136/136、`test_ai_cli_phase1.py` 174/174、`test_ai_cli_phase2.py` 87/87、重新 PyInstaller 打包 `dist/SonicCheckCLI/` 51.1MB（不带 ffmpeg / ffprobe）、`test_ai_cli_frozen.py` 29/29、`tests/run_all.py` **55/55**、`dev/audit_slots_dynamic.py` 60 入口无异常；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.1.0`、`core/analyzer.py` 零改动。
- 任务书：`docs/tasks/TASK_AI_CLI_Phase2B.md`（含实施记录与验收结果）；as-built 见 `docs/design/AI_CLI.md`（Phase 0 + 1 + 2 + 2B 合订版）。
- 下一步：Phase 3 受控写操作（需先定 DEP-02 写操作抽取方案与 BL-002/003/004 落法）；BL-008 未动；推送 / v3.1.1 发版 / v3.2.0 发版均待批准。

**Phase 3 前置实施记录（2026-12-27，已完成；纯文档 + 只读实测，代码未开工；本地提交 `bdfa73e` / `3c6ebce`，未推送）**

- 设计书：新增 `docs/design/WRITE_SERVICE.md`（DEP-02 / DEP-03 / DEP-04 合并，**v1.0 定稿**）：现状代码事实（带行号）、12 条决策 D-01~D-12、四个新 `core` 模块的边界与签名（`write_ops.py` / `plan_store.py` / `wlock.py` / `settings_reader.py`）、命令面与参数表、apply 零写入顺序、指纹冲突分类、与 PRD / 计划书的 7 处偏差、补充验收 AC-P3-8~20、拍板记录、风险与回退。
- 任务书：新增 `docs/tasks/TASK_AI_CLI_Phase3.md`：范围 12 项、明确不做、命令面与退出码矩阵、Step 0~6 分步（每步可独立提交回退）、AC-P3-1~7 + 补充验收、门禁命令、依赖表、实施记录（Step 0 已填）与验收结果（待填）。
- Q-01~Q-06 按推荐拍板（设计书 §7）：`cancel-plan` 标 `cancelled` 并保留文件；其余 GUI 写入口（去重 / 隔离 / 还原 / 歌单 / 解锁）同期不加锁、登记为已知边界（靠指纹 + TTL 兜底）；`undo` 执行需 `--confirm` 并提供 `--dry-run`；新增 `E_PLAN_INVALID`(13)；GUI 切到服务层作为 Step 5 独立提交独立验收；计划 TTL 默认 1440 分钟。
- Step 0 设置读取实测（只读，探针脚本放 `%TEMP%`）：便携 INI 为 `[settings]` 段 + 键 `safe` / `marks\true` / `marks\fake` / `marks\position`（bool 存 `true`/`false`，`configparser` 可读）；注册表（一次性测试组织名，测完即删）`QSettings(ORG, APP)` → `HKCU\Software\<ORG>\<APP>`，`settings/safe` 为子键 `settings` 下的 **REG_SZ 字符串 `'true'`**，`settings/marks/*` 在子键 `settings\marks` 下，`winreg` 无 Qt 回读与 QSettings 一致。本机 `HKCU\Software\SonicCheck` 存在但为空、实际设置键 `HKCU\Software\SonicCheck\SonicCheck` 不存在 → 读取走「键不存在 → 默认值」，不是「读取失败」。
- 与 PRD / 计划书的 7 处偏差待回写 PRD（US-09~US-11、EX-17、F-2、计划书 §5.4）：命令统一带 `<dir>`；安全模式下 organize 拒绝执行（只 rename 走安全输出）；`cancel-plan` 保留文件；`--confirm` 为 flag、`E_CONFIRM_MISMATCH` 用于 `--expect-digest` 不符；`undo` 需 `--confirm` + `--dry-run`；范围参数用 `--verdict` / `--rel-path` / `--search` 取代语义未定义的 `--select`；`plan dedupe` / `plan tag-write` 明确 `E_NOT_IMPLEMENTED`（BL-005 后置）。
- 未做（前置收尾时的状态，Step 1 落地见下一块）：Step 1~6 全部未开工（`core/settings_reader.py` / `wlock.py` / `plan_store.py` / `write_ops.py` 与 CLI 六命令都不存在）；`docs/guide/ONBOARDING.md` 未提 Phase 3 前置（留到 Step 6 一并回写）；BL-008 未动；推送 / v3.1.1 发版 / v3.2.0 发版均待批准。

**Phase 3 Step 1 实施记录（2026-12-27，已完成；三个新 `core` 模块 + 三套单测，零既有文件改动；代码 + 测试一个本地提交 `216cca6`，未推送）**

- `core/settings_reader.py`（新）：无 Qt 读用户设置，四种来源 `portable-ini` / `registry` / `default` / `error`（`error` 时写命令必须拒绝执行，不得当成「安全模式关」）；`resolve_safe_mode` / `describe` / `apply_marks_config` / `settings_source_is_usable`；只读，不写注册表、不写设置文件。
- `core/wlock.py`（新）：`<root>/.soniccheck/write.lock` + `msvcrt.locking(LK_NBLCK)` 非阻塞，失败 → `LockBusy`（`E_LIB_LOCKED` / 14）；**锁区 `LOCK_OFFSET=65536` 落在 EOF 之外**（探针实测 Windows 字节范围锁是强制锁，锁第 0 字节会让别的句柄读该文件直接 `PermissionError`）；holder 诊断 JSON 写文件前部（上限 4096 字节），放锁后清空、锁文件保留；`probe_write_lock` 非破坏性（不取锁、不建目录、不写盘），用 ctypes `OpenProcess` + `GetExitCodeProcess` 判 pid 存活。
- `core/plan_store.py`（新）：`<root>/.soniccheck/ai/plans/<plan_id>.json`、临时文件 + `os.replace` 原子写、`PLAN_SCHEMA="cli.plan/1.0"`、`plan_digest`（对 `{kind, params, items(src/dst/kind), safe_mode, marks_config}` 取 sha256，**不含**指纹字段）、TTL 5..10080（默认 1440）懒过期、状态机 `created → applied / cancelled / conflict`（`expired` 为读取时派生）、终态文件保留、plan_id 正则防路径穿越、损坏文件以 `state="invalid"` 如实列出；类型化异常带 `.code` / `.details`。
- 门禁：`tests/test_settings_reader.py` 46/46、`tests/test_wlock.py` 32/32（含跨进程 `subprocess`）、`tests/test_plan_store.py` 81/81；`tests/run_all.py` **58/58 套件**（基线 55 + 新增 3）；`dev/audit_slots_dynamic.py` 60 入口无异常。
- 实施中对设计书的三处主动偏离（已回写设计书 §3.2 / §3.3 / §9）：① `probe_write_lock` 不取锁；② 低层抛类型化异常，`WriteOpError` 统一包装留到 Step 2；③ 锁区移到 EOF 之外 + 放锁后清空 holder。
- 不变量保持：`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 仍 12 命令且无 Qt import；三个新模块导入后 `sys.modules` 无 `PyQt6` / `widgets`。
- 下一步：Step 2 服务层 `core/write_ops.py`（只做编排，统一 `WriteOpError`）+ `tests/test_write_ops_core.py`；与 PRD / 计划书的 7 处偏差仍待回写 PRD。

**Phase 3 Step 2 实施记录（2026-12-27，已完成；服务层 `core/write_ops.py` + 单测，零既有文件改动；代码 + 测试一个本地提交 `9bbb78f`，未推送）**

- `core/write_ops.py`（新）：Qt-free、不 import `cli/`；只做编排，文件动作仍调 `core/renamer` / `tag_renamer` / `organizer` / `journal` / `receipts` / `library_db`；异常统一 `WriteOpError(code, message, details, retryable)`。
- 入口：`plan_rename` / `plan_organize`（草稿，零写入）/ `create_plan`（空计划不落盘）/ `fingerprint_ops` / `verify_plan`（`src_missing` / `src_changed` / `dst_exists` / `parent_conflict`，安全模式按映射后目标判定，缺指纹 fail-closed）/ `apply_plan`（调用方保证已持锁）/ `run_apply`（零写入顺序全流程）/ `preview_undo` / `undo_batch` / `run_undo`（`dry_run` 只读不加锁）/ `readonly_db`（`undo --dry-run` 用，不建库、不 checkpoint）/ `safe_output_root` / `safe_map`。
- 记账口径：rename 记 `rename`（可逆）、安全模式记 `copy`（`reversible=False`、原文件零改动）、organize 记 `organize`；单条失败不中断，失败明细进 `failed_items`。
- 门禁：`tests/test_write_ops_core.py` **96/96**；`tests/run_all.py` **59 套件**（基线 58 + 新增 1；唯一失败为已知 BL-027 `test_theme_p2d.py` 退出阶段偶发 access violation，单跑 22/22）；`dev/audit_slots_dynamic.py` 60 入口无异常。
- 实施中的扩展与偏离（已回写设计书 §10.2）：① 服务层补全流程入口 `run_apply` / `run_undo` / `create_plan` / `readonly_db`；② `plan_*` 增加 `settings` / `safe_mode_override` 关键字；③ 设置读不到时显式 `--safe-mode on|off` 放行；④ 安全模式拒绝执行 `undo`（`safe_mode_blocks_undo`）；⑤ 整批 `undo` 补齐跳过明细；⑥ 记账 / 收尾 `sqlite3.Error` 记 `notes` 不抛；⑦ 缺指纹按冲突处理。
- **Q-07 / Q-08 已按推荐拍板（2026-12-27）**（设计书 §10.4）：安全模式下 `undo` 拒绝执行（12 + `safe_mode_blocks_undo`，`--safe-mode off` 放行、`--dry-run` 不受限）、整批 `undo` 补齐跳过明细 —— Step 3 已按此接线。
- 不变量保持：`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 仍 12 命令且无 Qt import。
- 下一步（已完成）：Step 3 CLI 接线（六命令 + `COMMAND_SUBCOMMANDS` + 注册 `E_PLAN_INVALID`(13) + `capabilities` 写命令标记 + `doctor` 锁检查），见下一块。

**Phase 3 Step 3 实施记录（2026-12-27，已完成；CLI 六命令接线，服务层零改动；代码 + 测试一个本地提交、文档一个本地提交，未推送）**

- `cli/args.py`：18 个 `IMPLEMENTED`、`PLANNED={}`；`COMMAND_SUBCOMMANDS={"plan":("rename","organize")}` / `PLANNED_SUBCOMMANDS={"plan":("dedupe","tag-write")}` / `SUBCOMMAND_BRIEFS` / `subcommand_specs()`；六命令参数面（`--policy` / `--template` / `--verdict` / `--rel-path` / `--search` / `--ttl-minutes` / `--confirm` / `--expect-digest` / `--dry-run` / `--entry` / `--safe-mode` / `--all` / `--items-limit`）；新增 spec 类型 `string_list`、位置参数 `type=int` 与 `metavar`；缺子命令 / 未知子命令 → `E_BAD_ARGS`，`dedupe` / `tag-write` → `E_NOT_IMPLEMENTED`。
- `cli/errors.py`：注册 `E_PLAN_INVALID`(13, retryable=False)。`cli/app.py`：注册 18 命令，help envelope 增 `planned_subcommands`。
- 新增 `cli/commands/{_write,plan,plans,show_plan,apply,undo,cancel_plan}.py`；`_write.py` 为共用适配（core 异常 → `CliError`、相对路径、条目 / 跳过 / 冲突字典、`load_items` 过滤与 `stats`）。
- `cli/commands/capabilities.py`：每命令统一写入面四字段（`writes_files` / `writes_state_db` / `writes_plan_file` + `writes`）+ `subcommands`；六命令退出码（`plan [0,2,12,13,20]` / `plans [0,2,13,20]` / `show-plan [0,2,10,13,20]` / `apply`·`undo [0,2,6,10,11,12,13,14,20,130]` / `cancel-plan [0,2,10,12,13,20]`）；`write_operations.available=["rename","organize"]`；`conventions` 补 `write_ops` / `lock` / `safe_mode`；`safety` 补 `write_requires_confirm` / `lock_before_write`。
- `cli/commands/doctor.py`：`_lock_check` 改用 `core.wlock.probe_write_lock`（非破坏性），状态 `absent` / `free` / `held` / `unavailable`；被占用时 `ok` 仍为 true 并给 `writes_blocked`。
- 写命令自己登记脱敏根（`ctx.add_redact_root`），失败路径 `--redact-paths` 同样生效。
- 实施偏离 7 项（设计书 §11.2）：envelope 给相对路径、`plan` 剔除磁盘不存在的状态库行并 warning、`undo` / `cancel-plan` 退出码含 12、计划文件 `params` 不存范围过滤、`--rel-path` = 精确路径或目录前缀、`--dry-run` 与 `--confirm` 同给以预览为准、`doctor` 锁占用时 `ok` 仍 true。
- 门禁：`tests/test_ai_cli_protocol.py` **156/156**、`tests/test_ai_cli_phase2b.py` **87/87**（已同步 18 命令 / `planned` 清空 / 写命令标记 / 二级子命令 / doctor 锁）；端到端冒烟 **47/47 + 12/12**（六命令全链路、零写入门禁、安全模式、锁占用、指纹冲突、失败路径脱敏）；`tests/run_all.py` **59 套件全绿**（本次已知 BL-027 未复现）；`dev/audit_slots_dynamic.py` **60 入口**无异常。
- 不变量保持：`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、服务层四个模块零改动、`cli/` 无 Qt import。
- 下一步：Step 4 —— `tests/test_ai_cli_phase3.py` 正式验收套件（把两份临时冒烟固化进仓库）+ 冻结包重打包与 `tests/test_ai_cli_frozen.py` 扩到 18 命令；与 PRD / 计划书的 7 处偏差仍待回写 PRD；推送 / 发版均待批准。

**Phase 3 Step 4 实施记录（2026-12-27，已完成；验收套件 + 冻结包重打包 + 三处 AC 驱动代码改动 + 全量门禁；代码 + 测试一个本地提交、文档一个本地提交，未推送）**

- 新增 `tests/test_ai_cli_phase3.py`（约 1300 行、12 个分节 + main）：AC-P3-1~20 命令面侧逐条验收，附错误码矩阵（观测退出码 ⊆ `capabilities` 声明）、`--redact-paths` 成功与失败路径、TTL / `--items-limit` / `--limit` 边界、capabilities 写命令面、doctor 锁 `absent` / `free`、执行期单条失败 `E_PARTIAL_FAILED`(6)、并发（父进程持锁 + 两进程竞争）；夹具在临时目录直接写状态库行（不依赖 ffmpeg），配置用 `SONICCHECK_CONFIG_DIR` + 便携指针 / INI 隔离（**本机注册表现已有真实设置**，`source` 会变成 `registry`，不隔离会污染断言）。
- 首跑 299 通过 / 8 失败，8 项全为测试设计问题（非产品缺陷）：① 冲突场景的 `.soniccheck/write.lock` 被算作写入（取锁必然创建）→ 快照排除锁文件与 sqlite 边车，并新增「失败后锁已释放」断言；② 安全模式 apply 会记账 `copy` 批次并留整库 `.bak` → 快照改 `include_state=False`，AC-P3-17 与显式 `--safe-mode on` 只断言业务文件零改动；③ `apply` 冲突明细给绝对路径（与 `show-plan` 的 `path_rel` / `dst_rel` 不一致）→ 落到代码改动 ③。复跑 **313/313，exit 0**。
- 三处 AC 驱动的代码改动：① `core/write_ops.py::_draft()` + `cli/commands/plan.py` 的 `data` 补 `settings_source` / `settings_path` / `settings_error`（AC-P3-19，服务层 `test_write_ops_core.py` 96/96 未受影响）；② `cli/commands/plan.py` 未扫描库追加「先运行 scan <dir> 再生成计划」warning（AC-P3-9，仍 exit 0 + 不落盘 + 不建 `.soniccheck`）；③ `cli/commands/apply.py` 新增 `_relativize_details()`，`E_STATE_CONFLICT` 的 `details.conflicts[]` 统一给 `path_rel` / `dst_rel`（AC-P3-20 + 偏离 ①，失败路径不再泄漏曲库根）。
- `tests/test_ai_cli_frozen.py` 扩写：capabilities 断言十二命令 → 十八命令 + `planned == []` + 写命令面四字段；新增模块级 `parse()` / `biz_names()` / `enable_portable()` / `build_scanned_lib()` 与写命令冻结冒烟（源解释器造已扫描曲库，冻结 exe 走 `plan rename --redact-paths` → `plans` → `show-plan` → `apply` 缺 `--confirm`(11 零写入) → `apply --confirm --expect-digest`(0) → `undo --dry-run`(0) → `undo --confirm`(0 文件复原) → `plan organize`(0) → `cancel-plan`(0) → `plan dedupe`(2)）。
- 重新 PyInstaller 打包：`dist/SonicCheckCLI/` **51.2 MB / 113 文件 / 不带 ffmpeg**；冻结套件 **41/41，exit 0**。
- 门禁：`test_ai_cli_phase3.py` 313/313、`test_ai_cli_frozen.py` 41/41、`test_ai_cli_protocol.py` 156/156、`test_ai_cli_phase2b.py` 87/87、`test_write_ops_core.py` 96/96、三套 Step 1 单测全绿；`dev/audit_slots_dynamic.py` **60 入口**无异常；`tests/run_all.py` **60 套件**（59 绿，唯一失败 `test_theme_p2d.py` 为已知 BL-027，单跑 22/22 全绿、断言无失败，非本步引入）。
- AC-P3-11 口径定稿（文档澄清，不改代码）：`apply` / `cancel-plan` 严格 10；`show-plan` 是只读审计命令，已取消 / 已过期 / 已执行 / 已作废照常 exit 0 + warning + `state` / `effective_state` / `expired`。
- 不变量保持：`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 无 Qt import、服务层接口未破坏。
- 下一步：Step 5 —— GUI 四类写入口切服务层 + 加锁（独立提交、独立验收，逐入口切换、每步全量门禁）；随后 Step 6 文档收尾（`docs/design/AI_CLI.md` as-built、`docs/guide/ONBOARDING.md`、handoff 归档）。与 PRD / 计划书的 7 处偏差仍待回写 PRD；BL-008 / BL-027 / BL-022 仍挂账；推送 / v3.1.1 发版 / v3.2.0 发版均待批准。

**Phase 3 Step 5 实施记录（2026-12-27，已完成；GUI 五处写入口切服务层 + 曲库写锁；代码 + 测试一个本地提交、文档一个本地提交，未推送）**

- 服务层增量扩展（`core/write_ops.py`）：新增 `ops_to_items()`（进 `__all__`）与 `apply_plan()` 四个**可选**参数 `journal_action` / `begin_note` / `end_summary` / `with_results`；默认值与 CLI 完全一致（默认不返回 `results`、批次文案仍为 `CLI <kind>：成功 N，失败 M`），CLI 六命令零变化。
- GUI 侧（`app_controllers.py`）：新增模块级 `_GuiWriteLock` + 控制器 `_write_root()` / `_write_lock()`；`_run_rename_plan`（一键重命名 / 标签改名 / AI 命名建议）与 `_organize_move` 的**执行 + 记账**改调 `write_ops.apply_plan`；`_apply_receipt_undo` 的预览 / 执行改调 `write_ops.preview_undo` / `undo_batch`；`_organize_tag_write` 与 `on_undo_batch` **只加锁**（服务层无对应入口 / 语义不同）。计划构建、确认对话框、逐条日志、表格 / `_results` 同步全部留在 GUI 侧，行为不变。
- 锁语义：与 CLI 共用 `core.wlock`（`command="GUI <动作>"`）；`LockBusy` / `LockUnavailable` / 锁层异常 / 曲库根为空 → 日志 + 弹窗 + **零写入**，绝不静默降级；确认对话框在锁外，写阶段才取锁；五处入口互不嵌套。
- 保留旧路径：无状态库（`db is None`）仍走「不记账直接执行」（仍持锁）；`_begin` / `_record` / `_end` 三个记账 helper 保留（去重 / 隔离 / 还原 / 歌单 / 解锁仍在用）。
- 新增 `tests/test_gui_write_ops.py`（**42/42**）：A 改名（标签改名 / 一键重命名 / 安全模式）、B 归整、C 写标签、D 撤销上一批、E 回执条目 / 整批撤销、F 五入口锁互斥零写入、G GUI 计划与 CLI 草稿同源、H 无状态库降级；`tests/test_write_ops_core.py` 增 J 节（**104/104**）；`tests/test_slot_refs.py` 登记新类 `_GuiWriteLock`。
- 门禁：`tests/run_all.py` **61 套件全绿**（BL-027 `test_theme_p2d.py` 本轮未复现，22/22）；`dev/audit_slots_dynamic.py` **60 入口**；`test_rename_flow.py` 6/6、`test_receipts.py` 63/63、`test_receipts_ui.py` 32/32、`test_workbench_ui.py` 33/33、`test_wlock.py` 32/32；`test_ai_cli_phase3.py` 313/313 与冻结冒烟 41/41 未变。
- 行为差异（详见设计书 §13.4）：状态库可用但 `begin_batch` 失败 → 整体拒绝（旧为不记账继续）；整批回执撤销的跳过明细变多；GUI 不加指纹校验门。Q-02 登记的「其余 GUI 写入口不加锁」仍是已知边界。
- 不变量保持：`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动、`cli/` 无 Qt import、服务层对 CLI 的接口未破坏。
- 下一步：Step 6 —— 文档收尾（`docs/design/AI_CLI.md` as-built、`docs/guide/ONBOARDING.md`、handoff 归档）。与 PRD / 计划书的 7 处偏差仍待回写 PRD；BL-008 / BL-027 / BL-022 仍挂账；推送 / v3.1.1 发版 / v3.2.0 发版均待批准。

**Phase 3 Step 6 实施记录（2026-12-27，已完成；纯文档收尾，无代码 / 测试改动，本地提交、未推送、未发版）**

- `docs/design/AI_CLI.md` 升为含 Phase 3 的 as-built（头部状态与验收数字、目录职责表补四新模块 + `app_controllers.py` + 七个写命令文件、18 命令命令面、六写命令 `data`、退出码 10/11/12/14 落地、doctor `lock` 改 `probe_write_lock`、新增「GUI 五处写入口」节与写操作数据流、关键决策 22~33、边界与失败模式追加 Phase 3 行、已知遗留与「PRD 偏差回写」表、验证方式 61 套件 + 六写命令示例）。
- `docs/guide/ONBOARDING.md` 补 Phase 3（AI CLI 行 → 18 命令；跑起来示例补六写命令；冻结包 51.2MB；门禁 61 套件并补列 6 个新套件；代码地图 `cli/` / `app_controllers.py` / `core/` 47 模块；tests 61 套件；在办批次补 Phase 3 全部完成、ROADMAP v0.15、handoff 续十四）。
- `docs/tasks/PRD_v3.2.0_AI接入CLI.md` 升 **v1.3**：回写 WRITE_SERVICE §4 的 7 处偏差（写命令带 `<dir>`；安全模式只对 rename 成立、organize 与 undo 执行被拒；`cancel-plan` 保留计划文件；`--confirm` flag + `E_CONFIRM_MISMATCH` 给 `--expect-digest`；`undo` 需 `--confirm` + `--dry-run` + `--entry`；计划范围参数与 `--ttl-minutes`；`plan dedupe` / `tag-write` 为 `E_NOT_IMPLEMENTED`），顺手改 EX-06 / EX-09 措辞与门禁 51 → 61，补变更记录 v1.3 行。
- `docs/tasks/TASK_AI_CLI接口.md`：状态行注明已按 Phase 3 as-built 回写；§5.4 重写；拍板状态追加 Q-01~Q-08。
- `docs/tasks/TASK_AI_CLI_Phase3.md`：状态行「Step 0 ~ Step 6 全部完成」、分步表 Step 5 / Step 6 标 ✅、DEP-02 指 v1.5、追加 Step 6 实施记录。
- `docs/tasks/BACKLOG.md` 追加 Step 6 增量段；`docs/handoff/INDEX.md` 续十三标题标注 + 末尾追加续十四。
- 文档自查：相对链接目标全部存在（0 断链）；`git status --short` 确认 `docs/skill/`、`ui-design-runs/` 未进暂存；门禁数字沿用 Step 5 实测（61 套件全绿），本步未改代码、未重跑。
- 未做 / 未决：推送、v3.1.1 / v3.2.0 发版、BL-008 / BL-027 / BL-022、`docs/skill/` / `ui-design-runs/` 入库、Q-02 已知边界、`plan dedupe` / `tag-write`（BL-005 后置）、LLM / MCP 不做；下一批待用户定（Phase 4 冻结发布与可选 MCP / README 与使用说明补 AI CLI 用法）。

### 2.5 阶段门禁（每阶段收尾）

1. `python tests/run_all.py` 全绿；改 GUI 接线加跑 `python dev/audit_slots_dynamic.py`。
2. import 审计通过；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变；未改 `core/analyzer.py` 则无需 `dev/compare_new_vs_legacy.py`。
3. 文档同步：`docs/design/` 补 as-built（CLI 相关设计书）、`docs/tasks/BACKLOG.md` 状态更新、`docs/handoff/INDEX.md` 版本与状态表。
4. 每阶段独立提交、可回退；发版需另行批准。
5. 已知偶发项：`tests/test_theme_p2d.py` 在解释器退出阶段偶发 access violation（**BL-027**），`run_all.py` 会按退出码判失败但断言全绿——遇到时先单跑确认，再决定是否修套件。
6. 新增 / 变更错误码与退出码时，同步 `capabilities.error_codes` / `exit_codes`、协议套件与 `docs/design/AI_CLI.md`（Q9~Q11 已定案：`E_FFMPEG_MISSING`=13、`E_INTERRUPTED`=130、部分失败 `E_PARTIAL_FAILED`=6）。

---

## 3. 暂不排期（保持 BACKLOG 现状）

- BL-005 ~ BL-007：v3.2.0 后置（dedupe / tag-write 写命令、LLM 建议、MCP）。
- BL-008：与 BL-001 合并设计（BL-001 已落地，单一实现在 `core/verdicts.py`）；Phase 1 一并评估，单独迁移模型字段仍留后续版本。
- BL-010 ~ BL-015：Inspector 路径行、DPI 真机复验、万级压测、无障碍、超长路径、非管理员权限。
- BL-016 / BL-017：旧入口清理（需单独立任务书）、`verdict_note()` 死代码。
- BL-018 ~ BL-021：跨库查重性能、按需核实候选、标签写回格式扩展、哨兵快照清理。
- BL-022 ~ BL-025：internal 记忆回写、`docs/reference/` 目录、v3.1.0 阶段性总结、文档入库。

---

## 4. 待拍板事项（Q1~Q11 已于 2026-12-27 按推荐拍板）

> Phase 3 另有一批 Q-01~Q-06（设计书 §7），同样已于 2026-12-27 按推荐拍板，与本节 Q1~Q11 不是同一批；结论与连带动作见 `docs/design/WRITE_SERVICE.md` §7。

> 拍板结论：Q1 判定 BL-026 是漏了入口并补；Q2 入口放工作台健康卡；Q3 v3.1.1 单独发版（**打包 / 发布 / 推送仍需另行批准**）；Q4 v3.2.0 立项、PRD §0 四项按默认建议；Q5 BL-001 与 BL-008 合并设计、实施分开；Q6 本轮文档入库（排除 `docs/skill/` 与 `dev/_*.txt`，后者加 `.gitignore`）；Q7 internal 回写只本地提交、不推远端；Q8 CLI 不带 ffmpeg（Phase 1 落地）；Q9 `E_FFMPEG_MISSING` 退出码 13；Q10 `E_INTERRUPTED` 退出码 130；Q11 部分失败新增 `E_PARTIAL_FAILED` + 退出码 6（`scan` / `apply` 通用）。

| # | 问题 | 建议 | 不拍板的后果 |
|---:|---|---|---|
| Q1 | BL-026 是 P2d 有意暂收，还是漏了入口？ | **判定为漏了入口**，按 §1.3.1 补。依据：P2d 的措辞是「顶栏旧入口退役…旧控件与对话框保留隐藏兼容」（`release_notes_v3.1.0.md:32`、`:66`），只讲退役与兼容、没有给替代；该版「已知问题与边界」四条里没有便携开关（`:64–71`）；`ARCHITECTURE.md:175`、`MULTI_LIBRARY.md:107` 仍把便携开关写成驾驶舱的一部分；设置页保险箱仍要求便携模式（`settings_dialog.py:237–241`） | 便携模式与便携保险箱在 v3.1 界面不可达；若判定为有意暂收，v3.1.1 只做对比度并把 BL-026 记为已接受边界 |
| Q2 | 便携入口放在哪 | 工作台健康卡（方案 A） | 开工位置不确定，返工成本 S 级 |
| Q3 | v3.1.1 是否单独发版 | 单独发（两处都是用户可见变化，代码量小） | 修复一直挂在工作区，随 v3.2.0 一起发会拖到数周后 |
| Q4 | v3.2.0 是否立项，§0 四项是否按默认建议 | 立项并按默认建议（都可逆） | Phase 0 不能开工，v3.2.0 主线空转 |
| Q5 | BL-001 与 BL-008 是否合并为一次抽取 | **合并设计、实施分开**：同一份口径契约 + 同一批测试；BL-001 必做（Phase 1 前置），BL-008 的模型字段 / 筛选 / 导出迁移按 Phase 1 时间盒决定是否同期，超范围就留 v3.2.x | 分开做要么抽两遍，要么中间态两套口径并存 |
| Q6 | 本轮文档（PRD、计划书、BACKLOG、两份设计书、本计划）是否入库 | 入库（BL-025），`docs/skill/` 与 `dev/_*.txt` 排除 | 交接与阶段性总结时读不到，工作区越积越乱 |
| Q7 | internal 分支 v3.1.0 记忆回写（BL-022）是否本轮做 | 与 Q6 一起做（切分支提交，不推远端） | 记忆文档停在 v3.0.0，下一个接手的人拿到过期状态 |
| Q8 | CLI 冻结产物带不带 ffmpeg（BL-028） | **不带**：改为定位同 zip 内 GUI 的 `_internal/resources/ffmpeg/`（`<CLI 目录>/../_internal/...`、`<CLI 目录>/../SonicCheck/_internal/...`）或系统 PATH / 既有兜底目录；产物 364MB → 约 50MB，满足 B-03「增量 ≤100MB」。缺失时 `doctor` 报 `missing` + hint、`scan` 抛 `E_FFMPEG_MISSING`（13）；`使用说明.txt` 写明依赖 | Phase 4 打包才发现超门槛：要么临时上调门槛（发布包 186MB → 约 520MB，附件仍手工上传、镜像同步与下载成本上升），要么返工改 spec + 补测试；Phase 1 的 `scan` 还会在「ffmpeg 一定在包里」的错误假设上写 |
| Q9 | EX-12 `E_FFMPEG_MISSING` 退出码 | **13**（环境类），不新增码；`retryable=false`，`details` 给 `expected_paths` + `hint`；`doctor` 不抛错误码（只 `checks[].ok=false` + `healthy=false`） | Phase 1 `scan` 在 13 与新码之间反复；`capabilities.error_codes` 已按 13 声明，越晚改越要动 `cli/errors.py` + 协议套件 + 设计书 |
| Q10 | EX-15 `E_INTERRUPTED` 退出码 | **130**；`retryable=true`，`details` 给 `completed / total`；stdout 必须是完整单个 JSON，`--out` 原子写（临时文件 + rename） | Phase 1 扫描中断行为不定（可能抛栈、退出码 1），AI 分不清「取消」与「崩溃」 |
| Q11 | EX-16 部分失败（及 PRD 缺的 `scan` 部分失败） | 新增 `E_PARTIAL_FAILED` + 退出码 **6**：`ok:false`、`data` 仍为 null，失败清单与 `batch_id` / 计数放 `error.details`（`batch_id` / `total` / `applied` / `failed` / `failed_items` + `truncated` / `undo_hint`），`warnings` 给一句人话；`scan` 部分失败同用 6（`details` 另给 `summary` 与 `verdict_counts`，已完成条目已落库可 `query`），全部失败仍用 4；`apply` 全部失败也用 6（`applied=0`），不复用 4 | Phase 3 写操作（最高风险面）结果语义不定；「部分写入成功」可能看起来像成功 |

**推荐组合**：Q1~Q11 全部按上表建议执行；对应开工顺序就是 §0.1 的 1 → 2 → 3 → 4。若 Q3 选「不发版」，v3.1.1 的代码仍先提交到 main，只把发版动作并入 v3.2.0。**Q8~Q11 的代码改动随 Phase 1 一起做**（Phase 0 已提交的产物不动、不重打包）。

---

## 5. 变更记录

| 日期 | 版本 | 说明 |
|---|---|---|
| 2026-12-27 | v0.1 | 首版：按 v3.1.0 代码核对排出 v3.1.1（BL-026 + BL-009）→ v3.2.0 Phase 0（DEP-05）→ BL-001 / DEP-01 → Phase 1–4；补便携入口方案与候选色值、可执行验收、发版清单与 7 项待拍板 |
| 2026-12-27 | v0.2 | Q1~Q7 按推荐拍板；v3.1.1 两项落地：便携入口（放弃置灰锁定、`show_portable` 参数、兼容性护栏）+ 对比度（`TEXT_MUTED #8A8FA1`、新增 `BTN_PRIMARY_*` 六色、防回退门禁 §2b）；新套件 `tests/test_portable_entry_v311.py` 21/21，全量 49/49，动态巡检 60 入口通过；回写 §1.3.1 / §1.3.2 / §1.4 / §1.5（AC-6）与 §4 拍板结论。发版动作仍未执行 |
| 2026-12-27 | v0.3 | v3.2.0 Phase 0 完成：`cli/` 协议骨架 + `capabilities` / `version` / `doctor` + `cli_main.py` + `SonicCheckCLI.spec` + `tests/test_ai_cli_protocol.py` / `tests/test_ai_cli_frozen.py`；AC-P0-1~4 全过（协议 128/128、冻结 18/18、全量 51/51）；状态库改 `immutable=1` 只读、配置目录 `absent` 语义；登记 BL-027（p2d 退出阶段偶发崩溃）与 BL-028（CLI 产物 364MB 超 B-02 门槛）；回写 §0.1 / §2.2 / §2.3 / §2.5；新增 `docs/design/AI_CLI.md` 与 `docs/tasks/TASK_AI_CLI_实施.md`。发版动作仍未执行 |
| 2026-12-27 | v0.4 | Q8~Q11 拍板并回写文档：CLI 不带 ffmpeg（PRD 新增 B-16、计划书 §9.3 改写、BACKLOG BL-028 转「待办（已拍板）」）；EX-12 退出码 13、EX-15 退出码 130、部分失败新增 `E_PARTIAL_FAILED` + 退出码 6（PRD §6 EX-12/15/16 定案并补 EX-20 `scan` 部分失败、§7.1 枚举补 6 / 130、计划书 §6.3 补 6 / 130 并把「曲库被占用」从 12 归到 14）；`E_PARTIAL_FAILED` 与 ffmpeg 兄弟目录候选随 Phase 1 落地；回写 §2.3 / §2.4 / §2.5 / §4。发版动作仍未执行 |
| 2026-12-27 | v0.5 | BL-001 / DEP-01 落地：新增 `core/verdicts.py`（Qt-free 六态单一实现 + 机器键 `verdict_key / verdict_counts`），`widgets/result_model.py`、`widgets/result_style.py` 改再导出；新套件 `tests/test_verdicts_core.py` 63 项，全量门禁 52/52、动态巡检 60 入口通过；as-built 回写 `docs/design/VERDICT_STATES.md`（§2 / §3 / §6 / 数据流 / 关键决策 / 边界 / 改动指引 / 验证方式）、`docs/tasks/BACKLOG.md`（BL-001 闭环、BL-008 备注）、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md`、PRD（v1.2，DEP-01 现状）与 `TASK_AI_CLI_实施.md`；下一批 = Phase 1（`scan` / `query` / `report`）+ Q8~Q11 三处代码改动。发版动作仍未执行 |
| 2026-12-27 | v0.6 | v3.2.0 Phase 1 完成：只读 `scan` / `query` / `report` 落地（`cli/library.py`、`cli/rows.py`、`cli/commands/scan.py` / `query.py` / `report.py`，`cli/args.py` / `cli/app.py` 重写，`scan --format jsonl` 事件流，`report` json/md/html 共用同一份 doc）；Q8~Q11 全部落地（冻结 CLI 去 ffmpeg：364.0MB → 50.6MB，BL-028 关闭；`E_PARTIAL_FAILED`=6、`E_FFMPEG_MISSING`=13、`E_INTERRUPTED`=130 实测；失败不写 `--out`、DRM 行挂标记、`--mark` 取值校验三处坑已修）；新套件 `tests/test_ai_cli_phase1.py` 174 项，协议 132 项、冻结 19 项，全量门禁 53/53、动态巡检 60 入口通过；as-built 重写 `docs/design/AI_CLI.md`，回写 `TASK_AI_CLI_实施.md`（Phase 1 节）、`BACKLOG.md`、`ONBOARDING.md`、`handoff/INDEX.md`（续五）；下一批 = Phase 2。发版动作仍未执行 |
| 2026-12-27 | v0.7 | v3.2.0 Phase 2 完成：只读 `duplicates` / `receipts` / `advise` 落地（`cli/dupdetect.py` 复用 `core.deduper.find_duplicate_groups`、`cli/commands/duplicates.py` / `receipts.py` / `advise.py`，`LibraryDB` 只读挂接不 close/checkpoint）；全局 `--redact-paths`（data / warnings / error.details / report 正文落盘 / scan jsonl 事件，`meta.out` 保留实际路径）；新增 `E_BATCH_NOT_FOUND`=10、退出码 10 含义扩写；`IMPLEMENTED` 9 命令、`PLANNED` 9 个；新套件 `tests/test_ai_cli_phase2.py` 87 项，协议 135 项、冻结 25 项，重新 PyInstaller 打包 51.1MB（不带 ffmpeg），全量门禁 54/54、动态巡检 60 入口通过；独立任务书 `docs/tasks/TASK_AI_CLI_Phase2.md`，as-built 回写 `docs/design/AI_CLI.md`（Phase 0+1+2 合订），回写 `BACKLOG.md`、`ONBOARDING.md`、`handoff/INDEX.md`（续六）；下一批（待用户定）= Phase 3 受控写操作（需先定 DEP-02 抽取方案）或 `verify` / `sentinel` / `export`。发版动作仍未执行 |
| 2026-12-27 | v0.8 | v3.2.0 Phase 2B 完成：只读余项 `verify` / `sentinel` / `export` 落地（`cli/commands/verify.py` / `sentinel.py` / `export.py`、`cli/library.py::fetch_export_rows`、`cli/commands/report.py::collect_report_rows`）；新增 `E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13，退出码 5 首次落地（`E_VERIFY_MISMATCH`）；`IMPLEMENTED` 12 命令、`PLANNED` 只剩 Phase 3 六项；`writes_state_db` = `["scan","sentinel"]`；新套件 `tests/test_ai_cli_phase2b.py` 86 项，协议 136 项、冻结 29 项，重新打包 51.1MB（不带 ffmpeg），全量门禁 55/55、动态巡检 60 入口通过；任务书 `docs/tasks/TASK_AI_CLI_Phase2B.md`，as-built 回写 `docs/design/AI_CLI.md`，回写 `BACKLOG.md`、`ONBOARDING.md`、`handoff/INDEX.md`（续七）；下一批 = Phase 3 受控写操作（先定 DEP-02）。发版动作仍未执行 |
| 2026-12-27 | v0.9 | v3.2.0 Phase 3 前置完成（纯文档 + 只读实测，代码未开工）：新增设计书 `docs/design/WRITE_SERVICE.md` v1.0（DEP-02 / DEP-03 / DEP-04 合并；12 条决策 D-01~D-12；四个新 `core` 模块边界；命令面与参数表；apply 零写入顺序；指纹冲突分类；与 PRD / 计划书 7 处偏差；补充验收 AC-P3-8~20）与任务书 `docs/tasks/TASK_AI_CLI_Phase3.md`（Step 0~6、AC、门禁命令、依赖表）；Q-01~Q-06 按推荐拍板（cancel 保留文件 / 其余 GUI 写入口同期不加锁 / `undo` 需 `--confirm` + `--dry-run` / 新增 `E_PLAN_INVALID`(13) / GUI 切换作 Step 5 独立提交 / TTL 默认 1440 分钟）；Step 0 设置读取实测（便携 INI 与注册表两条布局已验证，本机无真实用户设置）；回写 §0.1 / §2.2 / §2.4 / §4 与 `BACKLOG.md`（BL-002~004 转「待办」）、`handoff/INDEX.md`（续八）；下一批 = Phase 3 Step 1（`core/settings_reader.py` + `wlock.py` + `plan_store.py` + 三套单测）。发版动作仍未执行 |
| 2026-12-27 | v0.10 | v3.2.0 Phase 3 Step 1 完成：新增 `core/settings_reader.py`（无 Qt 读设置，四来源 `portable-ini` / `registry` / `default` / `error`，只读）、`core/wlock.py`（`<root>/.soniccheck/write.lock` + `msvcrt.locking(LK_NBLCK)`，失败 → `LockBusy` / `E_LIB_LOCKED` 14；锁区 `LOCK_OFFSET=65536` 落在 EOF 之外；放锁清空 holder、锁文件保留；`probe_write_lock` 非破坏性）、`core/plan_store.py`（`<root>/.soniccheck/ai/plans/<plan_id>.json`、原子写、`cli.plan/1.0`、`plan_digest` 不含指纹、TTL 5..10080 默认 1440 懒过期、状态机 `created→applied/cancelled/conflict`、终态保留、plan_id 正则防穿越、损坏文件以 `state="invalid"` 列出、类型化异常带 `.code` / `.details`）；三套新单测 46/46、32/32（含跨进程）、81/81，全量门禁 58/58（基线 55 + 新增 3）、动态巡检 60 入口通过；零既有文件改动，`APP_VERSION` / `ENGINE_VERSION` / `SCHEMA_VERSION` / `analyzer` 全部未动；设计书升 v1.1 并回写三处实施偏离（probe 不取锁 / 低层类型化异常 / 锁区移出 EOF），任务书与 `handoff/INDEX.md`（续九）同步；代码 + 测试本地提交 `216cca6`，未推送；下一批 = Phase 3 Step 2（`core/write_ops.py` 服务层）。发版动作仍未执行 |
| 2026-12-27 | v0.11 | v3.2.0 Phase 3 Step 2 完成：新增 `core/write_ops.py`（Qt-free、不 import `cli/`、只做编排、异常统一 `WriteOpError`；入口 `plan_rename` / `plan_organize` / `create_plan` / `fingerprint_ops` / `verify_plan` / `apply_plan` / `run_apply` / `preview_undo` / `undo_batch` / `run_undo` / `readonly_db` / `safe_output_root` / `safe_map`）+ `tests/test_write_ops_core.py` **96/96**；零既有文件改动；全量门禁 **59 套件**（基线 58 + 新增 1，唯一失败为已知 BL-027 `test_theme_p2d.py` 退出阶段偶发崩溃，单跑 22/22）、动态巡检 60 入口通过；设计书升 v1.2（新增 §10 实施记录、§10.4 待拍板 Q-07 / Q-08），任务书、BACKLOG、`handoff/INDEX.md`（续十）同步；代码 + 测试本地提交 `9bbb78f`，未推送；下一批 = Phase 3 Step 3（CLI 六命令接线）。发版动作仍未执行 |
| 2026-12-27 | v0.12 | v3.2.0 Phase 3 Step 3 完成：CLI 六命令接线（`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`）落地，服务层零改动；`cli/args.py` 扩到 18 命令 + `COMMAND_SUBCOMMANDS` / `PLANNED_SUBCOMMANDS` / `subcommand_specs()` + `string_list` spec + 位置参数 `type=int` / `metavar`，`cli/errors.py` 注册 `E_PLAN_INVALID`(13)，`cli/app.py` 注册 18 命令，新增 `cli/commands/{_write,plan,plans,show_plan,apply,undo,cancel_plan}.py`，`capabilities` 补写入面四字段 / `subcommands` / 六命令退出码 / `write_operations` / `conventions` / `safety`，`doctor` 锁检查改用非破坏性 `probe_write_lock`；Q-07 / Q-08 按推荐拍板；协议套件 **156/156**、Phase 2B 套件 **87/87**（已同步）、端到端冒烟 **47/47 + 12/12**、全量门禁 **59 套件全绿**、动态巡检 60 入口通过；设计书升 v1.3（§10.4 改拍板记录 + 新增 §11 实施记录与 7 项偏离），任务书、BACKLOG、`handoff/INDEX.md`（续十一）同步；下一批 = Phase 3 Step 4（`tests/test_ai_cli_phase3.py` 验收套件 + 冻结包重打包）。发版动作仍未执行 |
| 2026-12-27 | v0.13 | v3.2.0 Phase 3 Step 4 完成：新增 `tests/test_ai_cli_phase3.py`（AC-P3-1~20 命令面侧逐条验收 + 错误码矩阵 + `--redact-paths` 成功/失败路径 + TTL / `--items-limit` / `--limit` 边界 + capabilities 写命令面 + doctor 锁 + 执行期单条失败 `E_PARTIAL_FAILED`(6) + 并发）**313/313**；首跑 8 项失败全为测试设计问题（锁文件被算作写入 / 安全模式 `.bak` / 冲突明细绝对路径）已修；`tests/test_ai_cli_frozen.py` 扩到 18 命令 + 写命令冻结冒烟 **41/41**；重新 PyInstaller 打包 **51.2MB / 113 文件（不带 ffmpeg）**；三处 AC 驱动代码改动（`settings_source` / `settings_path` / `settings_error` 入 envelope、未扫描库「先运行 scan」warning、`apply` 冲突明细 `path_rel` / `dst_rel` 相对化）；全量门禁 **60 套件**（59 绿 + 已知 BL-027 `test_theme_p2d.py`，单跑 22/22）、动态巡检 60 入口通过；AC-P3-11 口径定稿（`apply` / `cancel-plan` 严格 10，`show-plan` 只读审计照常 exit 0）；设计书升 v1.4（新增 §12 实施记录、AC-P3-11 澄清注、AC-P3-19 补字段），任务书（状态 / 依赖 / 验收结果逐条）、BACKLOG、`handoff/INDEX.md`（续十二）同步；下一批 = Phase 3 Step 5（GUI 四类写入口切服务层 + 加锁）。发版动作仍未执行 |
| 2026-12-27 | v0.14 | v3.2.0 Phase 3 Step 5 完成：GUI 五处写入口切服务层 + 曲库写锁落地——服务层 `core/write_ops.py` 追加 `ops_to_items()` 与 `apply_plan()` 四个可选参数（`journal_action` / `begin_note` / `end_summary` / `with_results`，默认与 CLI 完全一致）；`app_controllers.py` 新增 `_GuiWriteLock` + `_write_root()` / `_write_lock()`，`_run_rename_plan` / `_organize_move` 改调 `apply_plan`，`_apply_receipt_undo` 改调 `preview_undo` + `undo_batch`，`_organize_tag_write` / `on_undo_batch` 只加锁；锁失败（占用 / 不可用 / 异常 / 根为空）一律日志 + 弹窗 + 零写入，绝不静默降级，确认对话框在锁外；无状态库降级路径与 `_begin` / `_record` / `_end` 保留；新增 `tests/test_gui_write_ops.py` **42/42**、`tests/test_write_ops_core.py` J 节 **104/104**、`tests/test_slot_refs.py` 登记新类；全量门禁 **61 套件全绿**（BL-027 本轮未复现）、动态巡检 60 入口通过，`test_ai_cli_phase3.py` 313/313 与冻结冒烟 41/41 未变；设计书升 v1.5（新增 §13 实施记录 + §3.3 锁矩阵更新 + §11.5 收口），任务书（状态 + Step 5 记录）、BACKLOG（BL-002 / BL-003 / BL-004 闭环）、`handoff/INDEX.md`（续十三）同步；下一批 = Phase 3 Step 6（文档收尾）。发版动作仍未执行 |
| 2026-12-27 | v0.15 | v3.2.0 Phase 3 Step 6 完成（**Phase 3 全部完成，v3.2.0 主线 18 命令 / 协议 156 项 / 全量门禁 61 套件**）：纯文档收尾、本地提交、未推送、未发版——`docs/design/AI_CLI.md` 升为含 Phase 3 的 as-built（18 命令命令面、六写命令 `data`、退出码 10/11/12/14 落地、doctor `lock` 改 `probe_write_lock`、新增「GUI 五处写入口」节与写操作数据流、关键决策 22~33、边界与失败模式追加 Phase 3 行、已知遗留与「PRD 偏差回写」表、验证方式 61 套件 + 六写命令示例），`docs/guide/ONBOARDING.md` 补 Phase 3（18 命令 / 61 套件 / core 47 模块 / 冻结包 51.2MB / 代码地图 / 在办批次），`docs/tasks/PRD_v3.2.0_AI接入CLI.md` 升 **v1.3**（回写 7 处偏差：写命令带 `<dir>`、安全模式只对 rename 成立且 organize/undo 执行被拒、`cancel-plan` 保留计划文件、`--confirm` flag + `E_CONFIRM_MISMATCH` 给 `--expect-digest`、`undo` 需 `--confirm` + `--dry-run` + `--entry`、计划范围参数与 `--ttl-minutes`、`plan dedupe|tag-write` 为 `E_NOT_IMPLEMENTED`；EX-06 / EX-09 措辞；门禁 51 → 61；变更记录 v1.3），`docs/tasks/TASK_AI_CLI接口.md` §5.4 回写 + 拍板追加 Q-01~Q08，`docs/tasks/TASK_AI_CLI_Phase3.md` 标 Step 5 / 6 完成 + Step 6 记录，`docs/tasks/BACKLOG.md` 增量、`docs/handoff/INDEX.md` 续十四；文档自查 0 断链，`docs/skill/`、`ui-design-runs/` 未入库；下一步待用户定：推送、v3.1.1 / v3.2.0 发版、Phase 4（冻结发布与可选 MCP / README 与使用说明补 AI CLI 用法）、BL-008、BL-027 |
| 2026-12-27 | v0.16 | P0 发版收尾启动（用户「按推荐」拍板）：v3.1.1 并入 v3.2.0 一次发（覆盖 Q3）、发版 zip 同 v3.1.0 结构只加 `SonicCheckCLI/` 子目录（新增 §1.8）；Step 1 落地：`APP_VERSION` / `_FALLBACK_APP_VERSION` 升 `3.2.0`；README 顶部版本块 / 下载区（`SonicCheck_v3.2.0_win64.zip`）/ 里程碑 M18 切 v3.2.0 + 新增「AI CLI（SonicCheckCLI）」整节（18 命令表 / 用法示例 / 退出码表 / 全局参数）；`使用说明.txt` 升 v3.2.0 + 「命令行模式」（旧 `--scan` / `--sentinel` 保留 + AI CLI 用法与退出码表）；`docs/release/release_notes_v3.2.0.md` 草稿；`release_notes_v3.1.1.md` 状态行改「已并入 v3.2.0」；`tests/test_theme_review_fixes.py` README 仅版本断言同步（v3.1.0 → v3.2.0）；BACKLOG 增量 + BL-009 / BL-026 状态改 `@v3.2.0`、handoff 续十五。下一步 = Step 2 门禁、Step 3 重打包 + 冻结冒烟；推送 / 发版仍待批准 |
| 2026-12-27 | v0.17 | P0 Step 2–3 完成：门禁复跑 **60/61 绿**（唯一失败为已知 BL-027 `test_theme_p2d.py`：断言 22/22 全过后退出阶段崩溃，同日单跑 22/22 exit 0；首跑时 `test_ai_cli_frozen.py` 因旧冻结包报 3.1.0 失败 1 项，重打包后 **41/41**）、动态巡检 60 入口通过；GUI 重打包 `dist/SonicCheck` 290 文件 / 447.6MB、CLI 重打包 `dist/SonicCheckCLI` 113 文件 / 51.2MB（不带 ffmpeg、`version` 报 3.2.0）；发布包 `dist/SonicCheck_v3.2.0_win64.zip` **209,517,983 bytes** / SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`（顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`）；中文 + 空格路径、任意 cwd 冻结冒烟 AC-P4-1 全通过（doctor `--dir` / scan / query / report / export / duplicates / sentinel / plan rename → show-plan → apply --confirm → undo --confirm / 旧 `--scan`）；README / `使用说明.txt` 的 `doctor` 示例修正为 `doctor --dir <目录>`；`release_notes_v3.2.0.md` 回填打包与冒烟数据（下载表已填字节数 / SHA256，Release id / AtomGit attach id 待发布后回填）。下一步 = Step 4–5 推送与发布（待用户批准） |
| 2026-12-27 | v0.18 | **v3.2.0 已发布（2026-12-27）**：Step 4–5 完成——main `3aebf91` 推 origin / github，附注 tag `v3.2.0`（对象 `444d56b` → `3aebf91`）推双端；GitHub Release id `499497430`（`published_at 2026-12-27T11:57:10Z`，Latest，Immutable），资产 `SonicCheck_v3.2.0_win64.zip` 209,517,983 bytes（SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`），asset id `951995632`，直链 302 → HTTP 200、Content-Length 209517983；AtomGit Pull 同步（`main` `3aebf91`、tag `v3.2.0`）+ Release 上架（`release_status=latest`，target `3aebf91331c44eb52c9983defa194b304993ce3a`，attach id `499677`，直链 HTTP 200、Content-Length 209517983、`application/zip`）；回填 `release_notes_v3.2.0.md`、`handoff/INDEX.md`（续十五标已被续十六更新 + 续十六）、`BACKLOG.md`（BL-009 / BL-026 改已发布）、`TASK_v3.2.0_发布.md`（已完成 + 执行记录）；CI build / tests 因 `.gitignore` 的 `*.spec`（`SonicCheck.spec` / `SonicCheckCLI.spec` 未入库）失败、`v3.2.0-ci` 草稿未生成（仅记录，与本任务无关） |
| 2026-12-28 | v0.19 | **发布握手收口 + CI 转绿**：AtomGit 第二次 Pull 同步到位（2026-12-27 23:57 手动「立即同步」，AtomGit `main` = `73f6941`，本地 / origin / github / atomgit 四端一致，待补项清零）；`.gitignore` 放行 `!SonicCheck.spec` / `!SonicCheckCLI.spec`，两个打包 spec 随版本库保存（`tests/test_ai_cli_protocol.py` §9 的 3 项断言在全新检出不再失败，发布包构建配方可复现），`SonicCheckCLI.spec` 顶部说明同步改写；`docs/design/AI_CLI.md` 状态改「已随 v3.2.0 发布」、`APP_VERSION = 3.2.0`；`handoff/INDEX.md`（四（续）推送状态 / 续十六提交、GitHub Release、推送状态、下一步）、本文件状态行与 §1.8、`TASK_v3.2.0_发布.md`（状态行 + §7）里的「限流待补」表述全部收口为已同步；两份发布握手反馈文档入库（`docs/reviews/`）。零代码改动；本提交推送后需在 AtomGit 再点一次「立即同步」 |
