# AI CLI 实施（v3.2.0 Phase 0：协议骨架）

> 状态：**Phase 0 已完成**（2026-12-27；代码 + 测试 + 冻结实测全过；本地提交、未推送、未发版）｜预计规模：S–M（0.5–1 天）
> 配套：[design/AI_CLI.md](../design/AI_CLI.md)（as-built 设计书）、[TASK_AI_CLI接口.md](TASK_AI_CLI接口.md)（计划书；命令面与协议细节以它为准）、[PRD_v3.2.0_AI接入CLI.md](PRD_v3.2.0_AI接入CLI.md)（评审稿 v1.0）、[ROADMAP_v3.1.1-v3.2.0.md](ROADMAP_v3.1.1-v3.2.0.md)（排序与门禁）

## 背景与目标

v3.2.0 要给 AI 助手一个机器优先的命令行入口。整个里程碑最大的技术不确定性是 **DEP-05：冻结（PyInstaller console）程序的 stdout 能不能被子进程完整捕获**——如果不能，Phase 1 的 `scan` / `query` 会在错误假设上开工。

Phase 0 的目标就是把这件事证伪，同时把「输出通道、envelope、错误码、退出码」一次定死，让后续阶段只增命令、不改协议。

## 范围

- `cli/` 包骨架：`__init__.py`、`__main__.py`、`app.py`、`args.py`、`protocol.py`、`errors.py`、`runtime.py`、`commands/__init__.py`、`commands/capabilities.py`、`commands/doctor.py`。
- 三个只读命令：`capabilities`、`version`、`doctor --dir <曲库>`。
- `cli_main.py` 独立 console 入口。
- `SonicCheckCLI.spec`：`console=True`、onedir、`excludes=['tests']`、只带 `resources/ffmpeg/`。
- `tests/test_ai_cli_protocol.py`（协议契约 + import 审计）、`tests/test_ai_cli_frozen.py`（AC-P0-4 冻结冒烟）。
- as-built 设计书 `docs/design/AI_CLI.md` 与本任务书。

## 明确不做

- 不做 `scan` / `query` / `report` / `duplicates` / `receipts` / `advise` / `export` / `verify` / `sentinel`（Phase 1–2），调用它们返回 `E_NOT_IMPLEMENTED`。
- 不做任何写操作（Phase 3）；不接 LLM；不做 MCP；不做遥测；不做删除命令。
- 不改 GUI、不改旧 CLI（`main.py --scan / --export-manifest / --verify / --sentinel` 原样保留）、不改 `SonicCheck.spec`。
- 不动 `core/analyzer.py`（`ENGINE_VERSION=1`）与 `SCHEMA_VERSION=6`。

## 设计要点

完整口径见 [design/AI_CLI.md](../design/AI_CLI.md)；本任务只列实施时必须守住的约束：

1. `cli/` 只 import 标准库 / 第三方核心依赖 / `core/`，**禁止** `PyQt6` / `widgets` / `main_window` / `app_controllers` / `main`（静态 AST 审计 + 子进程运行时审计双保险）。
2. stdout 只有机器可读结果（单个 JSON 对象、UTF-8 无 BOM）；命令执行期间 `sys.stdout` 指向 stderr。
3. 失败必须结构化：`ok:false` + `error.{code,message,details,retryable}`，`data=null`；未预期异常兜底 `E_INTERNAL`（20），traceback 只落 stderr。
4. `app_version` 单源仍是 `main_window.py` 的 `APP_VERSION`：CLI 解析源码字面量 + 兜底常量，测试断言三者一致。
5. doctor **只读**：不用 `LibraryDB.open()`，状态库用 sqlite3 `immutable=1` 打开，不创建任何文件。
6. 已规划命令不装成功：`E_NOT_IMPLEMENTED`（退出码 2）+ `capabilities.planned` 单列。

## 分步实施

| 步 | 内容 | 产出 | 验证 | 状态 |
|---:|---|---|---|---|
| 1 | 协议层 | `cli/protocol.py`、`cli/errors.py`、`cli/runtime.py` | 单元级：envelope 字段、退出码表、版本解析 | 已完成 |
| 2 | 参数与调度 | `cli/args.py`、`cli/app.py`、`cli/__main__.py`、`cli_main.py` | `--help` / `--version` / 未知子命令 / planned 命令 / jsonl 拒绝 | 已完成 |
| 3 | 三个只读命令 | `cli/commands/capabilities.py`、`cli/commands/doctor.py` | AC-P0-1 ~ AC-P0-3；doctor 不写盘 | 已完成 |
| 4 | 协议契约测试 | `tests/test_ai_cli_protocol.py` | 128 项全过（含 import 审计、通道隔离、错误映射） | 已完成 |
| 5 | 冻结打包与实测 | `SonicCheckCLI.spec`、`tests/test_ai_cli_frozen.py` | AC-P0-4：冻结 exe 从临时目录调用，stdout 可完整解析 | 已完成（18 项全过） |
| 6 | 全量门禁 | — | `python tests/run_all.py` 51/51 | 已完成 |
| 7 | 文档同步 | `docs/design/AI_CLI.md`、本文件、`ROADMAP`、`BACKLOG`（BL-027 / BL-028）、`handoff/INDEX.md`、`guide/ONBOARDING.md` | 断链与漂移自查 | 已完成 |

## 验收标准

| 编号 | 命令 | 期望 |
|---|---|---|
| AC-P0-1 | `python -m cli capabilities` | 退出码 0；stdout 解析为单个 JSON；`ok:true`；`data.commands` 含 `capabilities` / `version` / `doctor`（带 `params` / `output_schema` / `read_only`）；含 `cli_schema_version`、`planned`、`exit_codes`、`error_codes`、`safety` |
| AC-P0-2 | `python -m cli version` | 退出码 0；`data` 含 `app_version` / `engine_version` / `schema_version` / `cli_schema_version`；`app_version == main_window.APP_VERSION` |
| AC-P0-3 | `python -m cli doctor --dir <曲库>` | 退出码 0；检查项覆盖 ffmpeg / ffprobe / 配置目录 / 便携 / 曲库 / 权限 / 状态库 / 锁 / ai_config；**状态库目录文件快照前后完全一致**（不写业务数据、不建 sidecar） |
| AC-P0-4 | `subprocess.run([dist/SonicCheckCLI/SonicCheckCLI.exe, "capabilities"], capture_output=True, cwd=<临时目录>)` | 退出码 0；stdout 可完整解析为单个 JSON；`ok:true`；stdout 无日志行 |
| 门禁 | `python tests/run_all.py` | 51 个套件全绿、退出码 0 |
| 门禁 | import 审计 | `cli/` 无 Qt / GUI 模块导入（静态 + 运行时） |
| 门禁 | 版本常量 | `ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变；`core/analyzer.py` 零改动 |

## 实施记录（2026-12-27）

**落地文件（12 个，全部新增，未改动任何已跟踪文件）**

`cli/__init__.py`、`cli/__main__.py`、`cli/app.py`、`cli/args.py`、`cli/protocol.py`、`cli/errors.py`、`cli/runtime.py`、`cli/commands/__init__.py`、`cli/commands/capabilities.py`、`cli/commands/doctor.py`、`cli_main.py`、`SonicCheckCLI.spec`，以及 `tests/test_ai_cli_protocol.py`、`tests/test_ai_cli_frozen.py`。

**开工时定下的落点（计划书留的口子）**

- `version` 命令没有独立文件，与 `capabilities` 同放 `cli/commands/capabilities.py`（共用版本上下文）。
- `--help` 也走 envelope（`command="help"`），不打印纯文本到 stdout。
- `--format jsonl` 对本期非流式命令直接 `E_BAD_ARGS`（jsonl 只属 Phase 1 的 `scan`）。
- `--out` 写完整 envelope 到文件，stdout 仍返回 envelope 并在 `meta.out` 给 `path` / `size` / `sha256`。
- `E_FFMPEG_MISSING` 退出码 **13**、`E_INTERRUPTED` **130** —— 2026-12-27 已拍板定案（Q9 / Q10；此前 PRD EX-12 / EX-15 标「待定」）。Q11 新增的 `E_PARTIAL_FAILED` / 退出码 6 本期未实现。

**实测数据**

- 协议契约 `tests/test_ai_cli_protocol.py`：**128/128**。
- 冻结冒烟 `tests/test_ai_cli_frozen.py`：**18/18**；产物 `dist/SonicCheckCLI/SonicCheckCLI.exe`（4.7MB）+ `_internal/`，合计 **364.0MB**；PyInstaller 构建约 12–20 秒。
- 全量门禁 `tests/run_all.py`：**51/51**（49 + 2 个新套件）。
- 冻结包 `doctor` 能定位并试跑内置 ffmpeg / ffprobe（`_internal/resources/ffmpeg/`）。

**踩到的坑（都已处理）**

1. **`mode=ro` 不是只读**：WAL 状态库用 `mode=ro` 打开时，SQLite 会补建 `library.db-shm`（32KB）与 `library.db-wal`（0 字节）——被「doctor 不新增 / 不改写状态库文件」的快照断言当场抓到。改为 `immutable=1`（不加锁、不建文件），并补 `wal_present` / `wal_bytes` / `shm_present` / `journal_present` / `stale_risk` 字段与 warning，代价（忽略未 checkpoint 的 WAL）显式披露。
2. **配置目录语义**：冻结包在 `SONICCHECK_CONFIG_DIR` 指向不存在目录时曾报 `config_dir ok=false`（新机器会被判不健康）。改为「不存在但父目录可写 → `status=absent`、`ok=true`、`creatable=true` + warning」，doctor 仍不创建目录。
3. **测试自身 bug**：`planned` 是 dict 时遍历写成了遍历 key（`'str' object has no attribute 'get'`），已修。
4. **门禁偶发不绿**：`tests/test_theme_p2d.py` 断言 22/22 全绿后，解释器退出阶段偶发 access violation（0xC0000005），`run_all.py` 按退出码判失败。复现率：单跑 8 次 1 次、3 次 1 次、全量门禁 2 次里 1 次。**与 Phase 0 无关**（该套件不 import `cli/`，`git status` 显示无任何已跟踪文件改动），未擅自改 GUI 套件，登记为 **BL-027**。

**登记的新遗留**

- **BL-027**：`test_theme_p2d.py` 退出阶段偶发 access violation，导致门禁偶发失败（P1 / S）。
- **BL-028**：`SonicCheckCLI` 冻结产物 364MB，超出 PRD B-03「初始门槛增量 ≤100MB」（P1 / S）。**2026-12-27 已拍板（Q8）：CLI 不带 ffmpeg，改为定位同 zip 内 GUI 的 `_internal/resources/ffmpeg/` 或系统 PATH**，Phase 1 落地。

## 风险与回退

| 风险 | 影响 | 缓解 | 回退 |
|---|---|---|---|
| 冻结 console stdout 被吞（DEP-05） | Phase 1 无法开工 | 已用 AC-P0-4 实测证伪（18/18） | 若回归：`--out` 兜底或调整打包，先停在 Phase 0 |
| doctor 意外写盘 | 违背「只读」承诺 | 快照断言 + `immutable=1` | 改回只读实现即可，无数据风险 |
| 协议字段后续要改 | AI 侧适配成本 | 同大版本只增可选字段；破坏性变更升 `CLI_SCHEMA_VERSION` | 字段级回退 |
| 产物体积超门槛 | 发布包变大 | 已拍板（Q8）：CLI 不带 ffmpeg，Phase 1 落地 | spec 去掉 `resources/ffmpeg` datas + `ffmpeg_locator` 追加兄弟目录候选 |

**回退方式**：Phase 0 的代码全在新目录——删 `cli/`、`cli_main.py`、`SonicCheckCLI.spec`、`tests/test_ai_cli_protocol.py`、`tests/test_ai_cli_frozen.py`（以及 `dist/SonicCheckCLI/`、`build/SonicCheckCLI/`）即可，不影响现有 GUI 与旧 CLI。

## 依赖

| 编号 | 依赖 | 状态 |
|---|---|---|
| DEP-05 | 冻结 console 程序 stdout 实测 | **已验证（AC-P0-4 通过）** |
| DEP-06 | 门禁基线 | 满足（51 套件全绿） |
| DEP-07 | scanner 已排除 `.soniccheck` | 满足（Phase 1 验收时顺带断言） |
| DEP-01 | 六态 Qt-free 单一实现（BL-001） | **已完成（2026-12-27）**：`core/verdicts.py` + `tests/test_verdicts_core.py`（63 项），门禁 52/52 |
| DEP-02 / 03 / 04 | 写操作服务层 / 曲库写锁 / 无 Qt 安全模式 | 未做（Phase 3） |

## 下一批

**Phase 1：只读 `scan` / `query` / `report`**（BL-001 / DEP-01 已于 2026-12-27 完成：六态单一实现在 `core/verdicts.py`，见 `docs/design/VERDICT_STATES.md`）。详见 [ROADMAP_v3.1.1-v3.2.0.md](ROADMAP_v3.1.1-v3.2.0.md) §0.1 第 4 步与 §2.4。Phase 1 开工时一并落地 Q8~Q11（ffmpeg 兄弟目录候选、`E_PARTIAL_FAILED` / 退出码 6）。
