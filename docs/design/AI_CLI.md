# SonicCheck AI CLI（v3.2.0 Phase 0：协议骨架）

> 一句话：给 AI 助手用的机器优先命令行入口——**stdout 只有 JSON、失败必结构化、默认只读**；
> 本期只落地协议骨架与三个只读命令（`capabilities` / `version` / `doctor`），并用冻结包实测证明
> 「子进程能完整捕获 stdout」（DEP-05 / AC-P0-4）。

## 目标与非目标

**目标**

- 让 AI 不依赖 GUI 自动化就能发现能力（`capabilities`）、拿到版本（`version`）、体检环境与曲库（`doctor`）。
- 把「输出通道、错误码、退出码、envelope 结构」一次定死，后续 Phase 1–3 只增命令、不改协议。
- 用 `tests/test_ai_cli_protocol.py`（128 项）把协议钉成可回归的契约，用 `tests/test_ai_cli_frozen.py`（18 项）钉住冻结包行为。

**非目标（本期不做）**

- 不做 `scan` / `query` / `report` / `duplicates` / `receipts` / `advise` / `export` / `verify` / `sentinel`（Phase 1–2）。
- 不做任何写操作（`plan` / `apply` / `undo` 属 Phase 3）；不接 LLM；不做 MCP；不做遥测。
- 不改 GUI、不改旧 CLI（`main.py --scan / --export-manifest / --verify / --sentinel` 原样保留）。
- 不动 `core/analyzer.py`（`ENGINE_VERSION=1`）与 `SCHEMA_VERSION=6`。

## 数据结构 / 接口

### 目录与职责

| 文件 | 职责 |
|---|---|
| `cli/__init__.py` | 包说明与约束（禁止 import Qt 的清单写在 docstring） |
| `cli/__main__.py` | `python -m cli` 入口（等价 `cli_main.py`） |
| `cli/app.py` | 命令注册表 `COMMANDS`、`Context`、`main()`、`_run()`、`_emit()`、`_fail()` |
| `cli/args.py` | `PROG="soniccheck-cli"`、全局参数解析、`COMMAND_BRIEFS` / `COMMAND_PARAMS` / `PLANNED`、`split_argv()`、`parse_command()`、`help_text()` |
| `cli/protocol.py` | `CLI_SCHEMA_VERSION="1.0"`、`ENVELOPE_KEYS`、`build_envelope()`、`dumps()`、`write_stdout()`（UTF-8 无 BOM）、`render_text()`、`write_out_file()` |
| `cli/errors.py` | `ERROR_SPECS`（21 个错误码 → 退出码 / retryable / 说明）、`EXIT_CODE_MEANINGS`、`CliError`、`error_catalog()`、`exit_code_table()` |
| `cli/runtime.py` | `Runtime`（`started_at` / `duration_ms` / 四个版本号 / `meta()`）、`resolve_app_version()`、`configure_logging()` |
| `cli/commands/capabilities.py` | `run_capabilities()`、`run_version()`（version 无独立文件，与 capabilities 共用版本上下文） |
| `cli/commands/doctor.py` | `run_doctor()` 与九类检查项 |
| `cli_main.py` | 独立 console 入口（冻结打包用） |
| `SonicCheckCLI.spec` | PyInstaller spec：`console=True`、onedir、`excludes=['tests']`、只带 `resources/ffmpeg/`、`upx=False` |

### envelope（`schema_version = "1.0"`）

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | CLI 协议版本（`cli_schema_version`），与 `APP_VERSION` 解耦；同大版本只增可选字段 |
| `ok` | bool | 失败恒为 `false` 且 `error` 非空 |
| `command` | string | 本次命令名；解析阶段就失败时为 `"cli"` |
| `data` | object / null | 成功时的结果；失败恒为 `null` |
| `warnings` | string[] | 成功也可能非空（如「状态库不存在」「配置目录尚不存在」） |
| `error` | object / null | `{code, message, details, retryable}`；AI **只依据 `code` 与 `details`** 判断，不解析 `message` |
| `meta` | object | `app_version` / `engine_version` / `schema_version` / `cli_schema_version` / `started_at`（ISO 8601 带时区）/ `duration_ms`；带 `--out` 时追加 `out = {path, size, sha256}` |

### 全局参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--format json\|text\|jsonl` | `json` | `jsonl` 仅属 Phase 1 的 `scan` 事件流；本期命令为非流式，传入即 `E_BAD_ARGS` |
| `--pretty` | 关 | 只影响缩进 |
| `--out <path>` | 空 | 把完整 envelope（JSON）写入文件；stdout 仍返回 envelope，并在 `meta.out` 给绝对路径 / 字节数 / sha256 |
| `--log-file <path>` | 空 | 诊断日志额外落文件（DEBUG 级） |
| `--quiet` | 关 | 抑制 stderr 的 INFO / 进度，**不抑制 ERROR**；envelope 的 `warnings` 不受影响 |
| `--version` | 关 | 等同 `version` 命令 |
| `-h/--help` | 关 | 输出 `help` envelope（JSON），usage 文本在 `data.usage` |

全局参数可出现在子命令前后；未知选项一律 `E_BAD_ARGS`（不猜、不忽略）。

### 命令面

| 命令 | 阶段 | 只读 | 参数 | 输出 schema 标识 |
|---|---|---|---|---|
| `capabilities` | 0 | ✅ | — | `cli.capabilities/1.0` |
| `version` | 0 | ✅ | — | `cli.version/1.0` |
| `doctor` | 0 | ✅ | `--dir <曲库根>`（可省，省略则跳过曲库类检查并给 warning） | `cli.doctor/1.0` |

`capabilities.data` 关键键：`commands`（含 `params` / `output_schema` / `read_only` / `writes` / `exit_codes`）、`planned`（15 个已规划命令 + `phase`）、`global_params`、`exit_codes`、`error_codes`、`write_operations`（`available: []`、`planned: ["rename","organize"]`）、`safety`（`read_only_default` / `plan_then_confirm` / `undoable` / `no_delete` / `no_telemetry` / `secrets_never_printed`）、`conventions`、`platform`。

已规划未实现的命令（调用即 `E_NOT_IMPLEMENTED`，退出码 2）：`scan` `query` `report`（Phase 1）；`duplicates` `receipts` `advise` `export`（Phase 2）；`verify` `sentinel`（Phase 标 `1-2`，计划书 §5.2 归第一阶段命令面、实施批次待定）；`plan` `plans` `show-plan` `apply` `undo` `cancel-plan`（Phase 3）。

### 错误码与退出码

| 退出码 | 含义 | 本期实际抛出 |
|---:|---|---|
| 0 | 成功 | — |
| 2 | 参数错误 / 已规划未实现 | `E_BAD_ARGS`、`E_NOT_IMPLEMENTED` |
| 3 | 目录中没有音频 | （Phase 1）`E_NO_AUDIO` |
| 4 | 全部分析失败 | （Phase 1）`E_ALL_FAILED` |
| 5 | 传输校验不一致 | （Phase 1–2）`E_VERIFY_MISMATCH` |
| 6 | 部分失败（计划新增，Phase 1 / 3） | （未实现）`E_PARTIAL_FAILED`：`scan` 部分文件分析失败 / `apply` 中途单条失败；`ok:false`、`data` 为 null，失败清单与 `batch_id` 在 `error.details` |
| 10 | 计划不存在 / 过期 / 已取消 | （Phase 3）`E_PLAN_NOT_FOUND` / `E_PLAN_EXPIRED` / `E_PLAN_CANCELLED` |
| 11 | 缺 `--confirm` / 确认不匹配 | （Phase 3）`E_CONFIRM_REQUIRED` / `E_CONFIRM_MISMATCH` |
| 12 | 状态冲突 | （Phase 3）`E_STATE_CONFLICT` |
| 13 | 路径 / 权限 / 环境缺失 | `E_PATH_NOT_FOUND`、`E_PATH_NOT_DIR`、`E_PATH_FORBIDDEN`、`E_PATH_UNREADABLE`、`E_PATH_NOT_WRITABLE`；`E_FFMPEG_MISSING`（退出码 13，2026-12-27 拍板） |
| 14 | 曲库 / 状态库被占用（`retryable=true`） | （Phase 3）`E_LIB_LOCKED` |
| 20 | 内部错误 | `E_INTERNAL`（未预期异常，traceback 只落 stderr） |
| 21 | 可选 LLM 层不可用（`retryable=true`） | （Phase 2）`E_LLM_UNAVAILABLE` |
| 130 | 被用户中断（`retryable=true`；2026-12-27 拍板） | `E_INTERRUPTED` |

退出码口径已于 2026-12-27 拍板（PRD EX-12 / EX-15 / EX-16 / EX-20）：`E_FFMPEG_MISSING` = 13、`E_INTERRUPTED` = 130、部分失败新增 `E_PARTIAL_FAILED` = 6（**本期未实现**，随 Phase 1 / Phase 3 落地）。

### doctor 检查项

| id | ok 语义 | status 取值 | 关键字段 |
|---|---|---|---|
| `ffmpeg` / `ffprobe` | 能定位 **且** `-version` 试跑成功 | `ok` / `missing` / `unusable` | `path`、`version`、`detail`、`hint` |
| `config_dir` | 存在且可写；或不存在但父目录可写（`creatable`） | `ok` / `absent` / `read_only` / `missing` | `path`、`exists`、`writable`、`creatable`、`hint` |
| `portable` | 恒 true（只报告模式） | `portable` / `local` | `root` |
| `library_root` | 恒 true（存在性已由路径校验保证） | `ok` | `path`、`soniccheck_dir` |
| `permissions` | 可读且可写 | `ok` / `read_only` | `readable`、`writable`、`disk_free_bytes`、`disk_total_bytes` |
| `state_db` | 状态库可读、integrity 通过、schema 与当前一致；「未扫描」不算失败 | `ok` / `missing` / `uninitialized` / `corrupt` / `unreadable` / `schema_mismatch` | `path`、`size`、`mtime`、`open_mode`、`integrity`、`schema_version`、`tracks`、`wal_present`、`wal_bytes`、`shm_present`、`journal_present`、`stale_risk` |
| `lock` | 恒 true（本期未实现） | `not_implemented` | `detail`（曲库写锁属 DEP-03 / Phase 3） |
| `ai_config` | 存在即可；解析失败算失败 | `present` / `absent` / `unreadable` | `path`、`enabled`（布尔或 null，**不输出任何凭据**） |

`data` 另有 `root`（绝对路径或 null）、`healthy`（全部 `ok` 为 true）、`summary = {total, ok, failed, failed_ids}`、`read_only: true`。
曲库路径不存在 / 不是目录 / 不可读 / 含 `..` 属于**路径类错误**（退出码 13），不进检查项；检查项不通过只体现在 `ok` / `healthy`，命令本身仍退出 0。

## 数据流

```
argv
 └─ args.split_argv()      全局选项（--format/--pretty/--out/--log-file/--quiet/--version/-h）
                           + 第一个非选项 token（子命令）+ 其余 token
     ├─ -h/--help          → help envelope
     ├─ --format jsonl     → E_BAD_ARGS（本期非流式）
     ├─ 无子命令 + --version → version
     ├─ 无子命令            → E_BAD_ARGS（带 usage / available）
     ├─ 未知子命令          → E_BAD_ARGS（带 available / planned）
     └─ planned 子命令      → E_NOT_IMPLEMENTED（带 phase / available）
 └─ runtime.configure_logging()   stderr handler（--quiet 时只放 ERROR）+ 可选文件 handler
 └─ args.parse_command()   子命令参数；未知参数 → E_BAD_ARGS
 └─ COMMANDS[command](ctx, ns)    ctx.rt / ctx.log / ctx.globals / ctx.warn()
 └─ protocol.build_envelope()     data / warnings / meta
 └─ app._emit()            --out 写文件并回填 meta.out；format=json 写 JSON，text 写人类可读
 └─ protocol.write_stdout()       优先写 stream.buffer 的 UTF-8 字节（无 BOM），避免控制台代码页毁中文
```

**通道隔离**：`main()` 进入后立刻 `sys.stdout = sys.stderr`，命令执行期间任何 `print` / 库日志都落 stderr；
只有最终 envelope 写回进入时保存的真实 stdout。失败路径统一走 `_fail()`：`CliError` → 结构化 envelope + `err.exit_code`；
`KeyboardInterrupt` → `E_INTERRUPTED`（130）；未预期异常 → `E_INTERNAL`（20），traceback **只**写 stderr；
`BrokenPipeError`（下游关管道）→ 退出码 0，不刷屏。

## 关键决策与约束

1. **`app_version` 单源仍是 `main_window.py:72` 的 `APP_VERSION`**。CLI 不得 import `main_window`（会拉进 PyQt6），因此源码运行时解析该字面量，冻结包没有源码时退回 `cli/runtime.py::_FALLBACK_APP_VERSION`；测试断言「解析值 == 兜底常量 == `main_window.APP_VERSION`」，冻结套件再断言冻结包版本与源码一致。
2. **doctor 对状态库一律 `immutable=1` 只读打开**。实测 `mode=ro` 在 WAL 库上会补建 `-shm`（32KB）与 `-wal`（0 字节），违反「doctor 不写盘」；`immutable=1` 不加锁、不建文件，代价是忽略未 checkpoint 的 WAL，故同时报 `wal_present` / `wal_bytes` / `stale_risk`，`stale_risk` 为真时给 warning。
3. **绝不使用 `LibraryDB.open()` 做体检**：它会建目录、建表，坏库还会隔离重建（写操作）。状态库路径取 `core.library_db` 的 `DB_DIR_NAME` / `DB_FILE_NAME`，不另写常量。
4. **「未扫描」不是失败**：`state_db.status=missing` 时 `ok=true` + warning（「该曲库尚未扫描；先跑 scan」），避免新曲库被判不健康；同理 `config_dir.status=absent`（父目录可写）算 `ok=true` + warning，doctor **不创建**目录。
5. **已规划命令不装成功**：`E_NOT_IMPLEMENTED`（退出码 2）+ `capabilities.planned` 单列，`details` 带 `phase` 与 `available`。
6. **`--help` / `--version` 也走 envelope**（`command` 为 `help` / `version`），守住「stdout 只有机器可读结果」。
7. **失败必须显式**：argparse 的 `error()` / `exit()` 被换成抛 `CliError`，stdout 永远有 JSON；不允许「退出码 0 但结果为空」。
8. **打包**：`SonicCheckCLI.spec` 与 GUI 的 `SonicCheck.spec` 并存且互不改（后者仍 `console=False`）；`upx=False`（控制台程序体积不敏感，避免构建机缺 UPX 产物不一致）。仓库 `.gitignore` 含 `*.spec`，spec 属本地打包脚本、不入库（与现有 `SonicCheck.spec` 一致）；要入库需 `git add -f SonicCheckCLI.spec`。
9. **依赖边界**：`cli/` 只 import 标准库、第三方核心依赖、`core/`；`core.analyzer` / `core.library_db` / `core.ffmpeg_locator` / `core.user_paths` 均为**函数内延迟导入**，保证 `import cli.app` 不加载 numpy / Qt（运行时审计断言 `sys.modules` 里没有 `PyQt6` / `widgets` / `main_window` / `app_controllers` / `main`）。

## 边界与失败模式

| 情况 | 行为 |
|---|---|
| 曲库路径不存在 / 非目录 / 不可读 / 含 `..` | `E_PATH_NOT_FOUND` / `E_PATH_NOT_DIR` / `E_PATH_UNREADABLE` / `E_PATH_FORBIDDEN`，退出码 13，`data=null` |
| `--out` / `--log-file` 不可写 | `E_PATH_NOT_WRITABLE`，退出码 13 |
| 状态库 > 512MB | 跳过 `PRAGMA integrity_check`（`integrity="unavailable"`），仍读 `schema_version` 与曲目数，避免体检卡住 |
| 状态库有未 checkpoint 的 WAL 或存在 `-journal` | `stale_risk=true` + warning；计数可能滞后（`open_mode="immutable"` 已披露） |
| 状态库 schema 与当前不一致 | `state_db.status="schema_mismatch"`、`ok=false`（`healthy=false`）+ warning |
| 状态库损坏 / 不可读 | `status="corrupt"` / `"unreadable"`、`ok=false` + warning（提示先备份 `.soniccheck` 再让 GUI 重建） |
| ffmpeg / ffprobe 缺失或试跑失败 | 对应检查项 `ok=false` + `hint`；**命令仍退出 0**（doctor 的职责是报告） |
| 未预期异常 | `E_INTERNAL`、退出码 20；stdout 只有结构化错误，traceback 在 stderr / `--log-file` |
| Ctrl+C | `E_INTERRUPTED`、退出码 130 |
| 下游关闭管道 | 退出码 0，不抛栈 |
| 冻结包无源码 | `app_version` 走兜底常量（测试保证与单源一致） |

**已知遗留（不在本期修）**

- `dist/SonicCheckCLI/` 产物 364MB（`_internal/resources/ffmpeg` 313.5MB + numpy 19.5MB + 运行时），超出 PRD B-03「初始门槛增量 ≤100MB」→ 登记 `BACKLOG.md` **BL-028**，**2026-12-27 已拍板（Q8）：CLI 不带 ffmpeg**，改为定位同 zip 内 GUI 的 `_internal/resources/ffmpeg/` 或系统 PATH（`core/ffmpeg_locator.py` 追加兄弟目录候选 + spec 去掉 ffmpeg datas），Phase 1 落地；本期产物仍带 ffmpeg，未重打包。
- `tests/test_theme_p2d.py` 在解释器退出阶段偶发 access violation（断言 22/22 全绿后崩溃，`run_all.py` 按退出码判失败）→ 登记 **BL-027**；与 CLI 无关（该套件不 import `cli/`，工作区无任何已跟踪文件改动）。

## 改动指引

**加一个新命令（Phase 1 起）**

1. `cli/args.py`：`COMMAND_BRIEFS` 加摘要、`COMMAND_PARAMS` 加参数表（解析器与 `capabilities` 共用同一份）；尚未实现就放 `PLANNED`。
2. `cli/commands/<name>.py`：实现 `run_<name>(ctx, ns)`，返回 `data`；告警用 `ctx.warn()`；错误抛 `CliError(code, message, details)`。
3. `cli/app.py`：`COMMANDS` 注册。
4. `tests/test_ai_cli_protocol.py`：补 envelope / 退出码 / 错误码断言；写操作另立套件（并同步 `capabilities.write_operations`）。
5. `SonicCheckCLI.spec`：入口固定，一般不用改；新增第三方依赖时确认是否要 `hiddenimports`。
6. 禁止 import `PyQt6` / `widgets` / `main_window` / `app_controllers` / `main`——静态与运行时审计会红。

**改协议字段**：只增可选字段，不改语义；破坏性变更要升 `CLI_SCHEMA_VERSION` 大版本，并同步 `capabilities.conventions`。

## 验证方式

```powershell
$py = 'C:\Program Files\Python311\python.exe'

# 协议契约（128 项）：import 审计、envelope、错误码/退出码、通道隔离、doctor 只读
& $py tests\test_ai_cli_protocol.py

# 冻结包（AC-P0-4，18 项；exe 不存在时 SKIP、退出码 0）
& $py -m PyInstaller --noconfirm SonicCheckCLI.spec
& $py tests\test_ai_cli_frozen.py

# 全量门禁（51 套件；注意 BL-027 的偶发退出崩溃）
& $py tests\run_all.py

# 手动
& $py -m cli capabilities
& $py -m cli version
& $py -m cli doctor --dir D:\Music
& $py -m cli --format text version
& $py -m cli scan D:\Music        # 期望 E_NOT_IMPLEMENTED、退出码 2
```

已验证（2026-12-27）：协议套件 128/128；冻结套件 18/18（`dist/SonicCheckCLI/SonicCheckCLI.exe`，从临时目录调用，stdout 可完整解析）；`tests/run_all.py` 51/51；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 未变；`core/analyzer.py` 零改动。
