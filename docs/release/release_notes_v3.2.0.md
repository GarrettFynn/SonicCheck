# SonicCheck v3.2.0 发布说明（AI 接入 CLI）

> 状态：**已发布**（v3.2.0，2026-12-27；GitHub Release id `499497430`，`published_at 2026-12-27T11:57:10Z`；AtomGit 国内镜像 attach id `499677`）。
> 本版主题：**给 AI 助手用的机器优先命令行入口 `SonicCheckCLI`**——stdout 只有 JSON、失败必结构化、默认只读、写操作走「计划 → 看明细 → 确认执行 → 可撤销」；同时并入原定的两处用户可见小修（便携模式入口、主题对比度）。
> **合并说明**：原计划单独发版的 v3.1.1（BL-026 便携入口 + BL-009 对比度）**已并入本版一次发布**，不再单独打 tag 或出包；其记录见 `release_notes_v3.1.1.md`（状态行已改「已并入 v3.2.0」）。
> **不变量**：判定口径未变（`core/analyzer.py` 零改动，`ENGINE_VERSION=1`）；状态库 schema 未变（`SCHEMA_VERSION=6`）；便携配置迁移逻辑不变（`enable_portable` / `disable_portable` 行为未改）；全局 accent token 不变；旧兼容入口（隐藏 `btn_cockpit` / `CockpitDialog`、旧 `--scan` / `--sentinel` 参数）保留；`cli/` 与 `core/write_ops.py` 等服务层保持 Qt-free 且不互相越层 import。
> 本版 `APP_VERSION = "3.2.0"`（窗口标题、顶栏版本号、`cli/runtime.py::_FALLBACK_APP_VERSION` 同步）。

---

## 🤖 AI CLI（v3.2.0 主线）

- **一个新入口**：`SonicCheckCLI.exe`（发布包内 `SonicCheckCLI\` 子目录，与 `SonicCheck.exe` 同级）；源码运行等价 `python -m cli`。不打开窗口，stdout 只有 JSON（统一 envelope，`schema_version "1.0"`），日志与 `print` 全部改道 stderr，通道隔离。
- **18 个命令**（`capabilities.commands` 18 项、`planned` 清空）：
  - 只读基座：`capabilities` / `version` / `doctor`
  - 只读分析三件套：`scan`（`--threads 1..16`、`--seconds 5..120`、`--fresh`、`--format json|text|jsonl`）/ `query`（`--verdict` / `--min-score` / `--max-score` / `--mark` / `--search` / `--sort` / `--limit` / `--offset`）/ `report`（`json` / `md` / `html`，`md` / `html` 需 `--out`）
  - 只读查询面：`duplicates`（分层证据）/ `receipts`（批次与可撤销状态）/ `advise`（纯规则建议，不接 LLM）
  - 只读余项：`verify`（按传输清单校验目标介质）/ `sentinel`（默认 dry-run，`--write` 才写状态库）/ `export`（csv / html / md / json 到 `--out`）
  - 受控写面六个：`plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo` / `cancel-plan`
  - 后置子命令：`plan dedupe` / `plan tag-write` 返回 `E_NOT_IMPLEMENTED`（退出码 2），登记 BL-005
- **协议与错误码**：26 个错误码，退出码 0 / 2 / 3 / 4 / 5 / 6 / 10 / 11 / 12 / 13 / 14 / 20 / 21 / 130；失败时 stdout 仍是完整 error envelope（`ok:false`、`data:null`、`error.code/message/details/retryable`），traceback 只落 stderr。
- **只读保证**：只读 12 命令零业务文件改动；`--redact-paths` 把输出、`warnings`、`error.details`、`report` 与 `export` 落盘正文、`scan --format jsonl` 事件里的曲库根路径统一替换为 `<ROOT>`（成功与失败路径同样脱敏）。
- **受控写操作闭环**：`plan`（只写计划文件，不动音乐）→ `show-plan` 看明细与 `plan_digest` → `apply --confirm`（可选 `--expect-digest` 防篡改）→ `undo --confirm`（`--dry-run` 只读预览、`--entry` 指定条目）；计划 TTL 默认 1440 分钟，`cancel-plan` 保留计划文件。
- **写安全**：取曲库写锁 `<曲库>/.soniccheck/write.lock`（`msvcrt.locking` 非阻塞，锁区落在 EOF 之外；占用时 `E_LIB_LOCKED`=14、`retryable=true`）；apply / undo 前整库 `.bak` 备份；`apply` 先做计划指纹全量校验（`src_missing` / `src_changed` / `dst_exists` / `parent_conflict`，冲突计划置 `conflict` 并返回 `E_STATE_CONFLICT`=12）；安全模式下 rename 改为复制到安全输出目录（`reversible:false`，原文件零改动），organize 与 undo 执行被拒（12）；单条失败不中断，整批有失败返回 `E_PARTIAL_FAILED`=6，成功明细在 `error.details`。
- **CLI 包不带 ffmpeg**：从 364MB 降到约 51MB；运行期沿「内置目录 → 同包 GUI 兄弟目录（`<exe父目录>/_internal/resources/ffmpeg/`）→ `_MEIPASS` → PATH」定位 ffmpeg，缺任一返回 `E_FFMPEG_MISSING`（13，`expected_paths` 列出全部候选），`doctor` 同步体检并给出 hint。

## 🧱 写操作服务层与 GUI 切换（Phase 3）

- 新增四个 Qt-free `core` 模块：`core/settings_reader.py`（无 Qt 读用户设置：`portable-ini` / `registry` / `default` / `error` 四来源）、`core/wlock.py`（写锁 + 非破坏性 `probe_write_lock`，`doctor` 用它报 `absent` / `free` / `held`）、`core/plan_store.py`（计划文件原子写、懒过期、状态机 `created→applied/cancelled/conflict`、损坏文件如实列出）、`core/write_ops.py`（写操作编排：`plan_rename` / `plan_organize` / `verify_plan` / `run_apply` / `run_undo` 等，异常统一 `WriteOpError`）。
- **GUI 五处写入口切到同一服务层并共用同一把写锁**：一键重命名 / 标签改名 / AI 命名建议（`_run_rename_plan`）、归整目录（`_organize_move`）、写回标签（`_organize_tag_write`，加锁）、回执条目撤销（`_apply_receipt_undo` → `preview_undo` + `undo_batch`）、撤销上一批（`on_undo_batch`，加锁）；锁失败一律日志 + 弹窗 + **零写入**，绝不静默降级；确认对话框留在锁外，写阶段才取锁。
- 与 CLI 共用同一份 `apply_plan` / `undo_batch` 记账口径（journal 批次、整库 `.bak`、`_cleanup_done` 语义不变）。

## 🧭 便携模式入口补回（原 v3.1.1 · BL-026）

- 工作台左侧健康卡新增「便携模式（配置随当前曲库走）」复选框与状态说明（`#PortableStatus`）：未开启显示「配置在本机」，开启后显示绑定曲库路径。
- 未选当前曲库时勾选 → 提示「请先在主窗口选择曲库文件夹，再开启便携模式」，状态与文件均不变；启用 / 关闭都二次确认（默认「否」），启用文案写明目标目录 `<曲库>/.soniccheck/config/`、不覆盖 U 盘已有同名配置、不改动任何音频文件；绑定在别的曲库时追加改绑说明；关闭只删本机指针，U 盘配置原样保留；取消 / 失败 / 未选曲库时勾选态自动复位。
- 开关不置灰（绑定在别的曲库时仍允许直接关闭）；`HealthPanel` 默认不创建该控件，驾驶舱兼容对话框仍用自带页脚开关，不会出现两个便携开关。

## 🎨 主题对比度达标（原 v3.1.1 · BL-009）

- `TEXT_MUTED`：`#6B7080` → `#8A8FA1`——对卡片 5.77:1、内嵌 5.96:1、窗口底 6.08:1、选中行 4.73:1（四种表面全部 ≥ 4.5:1；原值 3.08–3.96:1）。
- 主按钮白字：新增主按钮专用渐变 token `BTN_PRIMARY_*`，`#StartButton`（常态 / 悬停 / 按下）与 `#btn_adopt` 改用；全局 accent 渐变（边框、进度条、选中描边）不变。

| 状态 | 渐变 | 白字对比度 |
|---|---|---|
| 常态 | `#6F52E0` → `#3570E0` | 5.30:1 / 4.62:1 |
| 悬停 | `#7858E4` → `#3871E2` | 4.87:1 / 4.54:1 |
| 按下 | `#5F4BCE` → `#2A62D0` | 6.21:1 / 5.59:1 |

- `TEXT_DISABLED`（`#555A69`）按 WCAG 豁免，未动。

## 📚 发布物料（Phase 4 / P0 收尾）

- `APP_VERSION` 与 `_FALLBACK_APP_VERSION` 升到 `3.2.0`；README 顶部版本块、下载区与里程碑（M18）切到 v3.2.0，并新增「AI CLI（SonicCheckCLI）」整节（18 命令表、用法示例、退出码表）；`使用说明.txt` 补命令行模式（旧 `--scan` / `--sentinel` 仍在 + AI CLI 用法与退出码表）；`release_notes_v3.1.1.md` 标注已并入本版；`tests/test_theme_review_fixes.py` 的 README 版本断言同步到 v3.2.0。

## ✅ 验收记录

- **全量门禁**：`tests/run_all.py` **61 套件全绿**、退出码 0（Step 5 实测；BL-027 `test_theme_p2d.py` 退出阶段偶发崩溃本轮未复现，单跑 22/22）；`dev/audit_slots_dynamic.py` 60 入口无异常。
- **AI CLI 套件**：协议 156 项 / Phase 1 174 项 / Phase 2 87 项 / Phase 2B 87 项 / Phase 3 313 项 / 冻结包 41 项（exe 存在时真跑，含六写命令冻结冒烟与「CLI 包不带 ffmpeg」断言）。
- **服务层单测**：`test_write_ops_core.py` 104 项 / `test_settings_reader.py` 46 项 / `test_wlock.py` 32 项 / `test_plan_store.py` 81 项 / `test_gui_write_ops.py` 42 项。
- **便携入口**：`test_portable_entry_v311.py` 21 项；**主题门禁**：`test_theme_p0.py` 101 项（含 §2b 对比度防回退）。
- **冻结打包与冒烟**：GUI `dist/SonicCheck` 290 文件 / 447.6MB（含内置 ffmpeg）；CLI `dist/SonicCheckCLI` 113 文件 / 51.2MB 且**不含 ffmpeg**；`tests/test_ai_cli_frozen.py` **41/41**（含 `app_version=3.2.0` 与六写命令冻结冒烟）；`dev/audit_slots_dynamic.py` 60 入口无异常。发布包 `SonicCheck_v3.2.0_win64.zip`（209,517,983 bytes，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`）解压到**含中文与空格**的路径、从任意 cwd（`C:\`）实测（AC-P4-1）：`doctor --dir`（ffmpeg / ffprobe 经发布包 `_internal` 兄弟目录定位为 `ok`，写锁 `free`）、`scan`（2 首全部成功，exit 0）、`query`（matched 2 / returned 2；`--verdict fake_lossless --redact-paths` 时 `root=<ROOT>`）、`report --format html --out`（生成中文文件名报告）、`export --format csv --out`、`duplicates` / `sentinel`（exit 0）、`plan rename → show-plan → apply --confirm`（applied 2 / failed 0，文件落盘改名）→ `undo --confirm`（改名全部复原）全链路通过；旧 `SonicCheck.exe --scan <目录> --out <csv>` 退出码 0、CSV 正常产出。
- **未做**：原生 125% / 150% DPI 真机复验、真机人工走查（沿用 v3.1.0 已知边界）。

## ⚠️ 已知问题与边界

- **CLI 写面只开 rename / organize**：`plan dedupe` / `plan tag-write` 为已规划未实现（`E_NOT_IMPLEMENTED`=2，BL-005）；建议层不接 LLM（`advise` 纯规则，`llm_advisory` 恒 `null`，退出码 21 已注册未落地，BL-006）；MCP 适配层不做（BL-007）。
- **CLI 不带 ffmpeg**：必须与 GUI 同包（`SonicCheckCLI\` 与 `SonicCheck.exe` 同级）或 PATH 有 ffmpeg / ffprobe，否则 `E_FFMPEG_MISSING`（13）。
- **写锁覆盖范围**：CLI 六个写命令 + GUI 五处写入口已共用同一把曲库写锁；其余既有 GUI 写入口（如去重清除、歌单导入等）按 Q-02 拍板**同期未加锁**，登记为已知边界——两者并发写同一曲库时以状态库自身校验与冲突跳过兜底。
- **BL-027**：`tests/test_theme_p2d.py` 在解释器退出阶段偶发 `0xC0000005`（断言 22/22 全绿后崩溃），`run_all.py` 按退出码会判失败；本轮未复现，未擅自改 GUI 套件。
- **BL-008**：结果模型 `DisplayRole` / 排序筛选 / 旧控制器筛选 / 导出范围仍沿用二态 `is_fake` 契约（疑似升频暂归「仅真无损」侧）；屏幕绘制、Inspector、汇总卡、日志、查询明细与 CLI `query --verdict` 已用六态 `verdict_for`。
- **BL-022**：`internal` 分支记忆回写（`docs/INDEX.md` / `docs/project-memory/` 停在 v3.0.0 批次 10）未做，需切 `internal` 分支单独处理。
- 旧兼容入口保留隐藏对象未删（BL-016）；`docs/skill/`、`ui-design-runs/` 未入库（未获批准）。
- 正式发版 zip：`SonicCheck_v3.2.0_win64.zip`（209,517,983 bytes，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`），GitHub Release 与 AtomGit 国内镜像附件同名同 SHA256，以各自 v3.2.0 发布页为准（GitHub Release id `499497430` / asset id `951995632`；AtomGit attach id `499677`）。Gitee 继续弃用（DEC-020），不推送也不发布。

## 📥 下载

| 文件 | 说明 |
|---|---|
| **SonicCheck_v3.2.0_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置；含 GUI（`SonicCheck.exe`）与 AI CLI（`SonicCheckCLI\SonicCheckCLI.exe`）；209,517,983 bytes，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5` |

- GitHub Release：[v3.2.0](https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.2.0)（Release id `499497430`，asset id `951995632`；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip` 实测 HTTP 200、Content-Length 209517983、`application/octet-stream`）
- AtomGit 国内镜像：https://atomgit.com/probe427/SonicCheck/releases （`main` 与 tag `v3.2.0` 已同步；v3.2.0 Release 与同名附件已上架，attach id `499677`；直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip` 实测 HTTP 200、Content-Length 209517983、`application/zip`）

> 完整更新历史见各版 `docs/release/release_notes_*.md`；上一已发布版本 [v3.1.0 Modern Dark 改版](release_notes_v3.1.0.md)。

## 📚 相关文档

- 设计：[AI_CLI.md](../design/AI_CLI.md)（Phase 0+1+2+2B+3 as-built）、[WRITE_SERVICE.md](../design/WRITE_SERVICE.md)（v1.5）、[ARCHITECTURE.md](../design/ARCHITECTURE.md)、[DATA_MODEL.md](../design/DATA_MODEL.md)
- 接入：[ONBOARDING.md](../guide/ONBOARDING.md)
- 需求与任务：[PRD_v3.2.0_AI接入CLI.md](../tasks/PRD_v3.2.0_AI接入CLI.md)（v1.3）、[BACKLOG.md](../tasks/BACKLOG.md)、[ROADMAP_v3.1.1-v3.2.0.md](../tasks/ROADMAP_v3.1.1-v3.2.0.md)