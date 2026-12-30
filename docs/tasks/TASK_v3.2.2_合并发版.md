# 任务书：SonicCheck v3.2.2 合并补丁发版（v3.2.1 + v3.2.2 合并 · 正式号 v3.2.2）

> 状态：**Step 0–6 全部完成（2026-12-31 03:10 CST）**｜Step 5 补同步 + Step 6：tag `v3.2.2`（附注对象 `b12e7a6` → `483da36`）已推 origin + github 并随 AtomGit 镜像拉取；GitHub Release id `504216046` 已发布（Latest / Immutable）；AtomGit Release 已上架（`release_status=latest`，attach id `515290`，直链 HTTP 200）；回填提交 `97ed95e` 已推 origin + github，AtomGit `main` = `97ed95e`**｜规模：**M**｜版本口径：**正式发布号 v3.2.2**（v3.2.1 与 v3.2.2 两个内部批次合并为一次补丁发版，**不补发 v3.2.1**）
> 依据：顾问席评审 Q1「五条必要门禁」（2026-12-30）+ 所有者 2026-12-30「按推荐」拍板 C：先做到「重打 GUI + CLI 双包 + 哈希 / 文档一致性校验」，**tag / Release 另需单独批准**
> 关联：`docs/tasks/PLAN_v0.2_后续计划.md`、`docs/tasks/TASK_v3.2.1_BL-027与BL-005.md`、`docs/tasks/TASK_v3.2.2_收尾小批.md`、`docs/tasks/TASK_v3.2.0_发布.md`（发版先例）、`docs/release/release_notes_v3.2.0.md`（发布说明样板）
> 基线：**执行前重新锁定** —— 记录时点 2026-12-30：`main@11e3830`、`origin/main` = `github/main` = `ad7b330`、ahead 7；工作树仅未跟踪 `docs/skill/`、`ui-design-runs/`。**不写死领先数。**

---

## 1. 目标（一句话）

把本地 `main` 上 v3.2.1 + v3.2.2 两个内部批次的代码 / 测试 / 文档，收为一个正式补丁版本 **v3.2.2**：升版本号 → 发布说明 → 文档同步 → 全量门禁 + 动态审计 → 重打 GUI、CLI 冻结包 → 冻结 49 项 + GUI / CLI 冒烟 → 组发布 zip、哈希与文档一致性校验 → 推送 origin + GitHub、CI 绿、AtomGit 同步（四端一致）；之后等所有者**另行批准** tag / GitHub Release / AtomGit Release。

## 2. 发版口径（所有者 2026-12-30 拍板，不得自行放宽）

1. **正式发布号 = v3.2.2**。v3.2.1、v3.2.2 原是内部批次名，本次合并为**一个**正式补丁版本；发布说明里明确写这句，**不补发 v3.2.1、不打 `v3.2.1` tag、不建 v3.2.1 Release**。
2. 版本号：`APP_VERSION`、`_FALLBACK_APP_VERSION` 从 `3.2.0` → `3.2.2`；`tests/test_theme_review_fixes.py` 的 README 版本断言同步。
3. 不变：`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`CLI_SCHEMA_VERSION="1.0"`（后者是 BL-008 才升 1.1）；`core/analyzer.py` 零改动；CLI 命令面 / 错误码 / 输出 schema / 表结构均零改动。
4. **两道批准**：本次只做到 Step 5（推送 + CI + AtomGit 同步 + 四端核验 + 回报）；**Step 6（tag / GitHub Release / AtomGit Release）须另行批准**。
5. BL-011 / BL-012 / BL-013 不阻塞本次发版（评审 Q7）。

## 3. 五条必要门禁（评审 Q1，全部满足才算过）

| # | 门禁 | 本任务书落点 |
|---|---|---|
| ① | 全部提交同步 origin / GitHub / AtomGit；以**实际 HEAD** 为准（不写死提交号） | Step 5 |
| ② | 当前提交 CI 转绿 | Step 5（查 GitHub Actions `tests`） |
| ③ | 升版本号后**重跑**全量门禁 + 动态审计 | Step 2 |
| ④ | 重打**当前源码**的 GUI / CLI 冻结包；重跑冻结 49 项；GUI / CLI 冒烟 | Step 3 |
| ⑤ | 校验包哈希 / 版本号 / 入口 / 文档一致性后，**再单独**批准 tag / 正式发布 | Step 4 记录、Step 6 待批 |

> 评审注明：文档里「61/61 套件、动态 60 入口、冻结 49 项」都是**既有历史记录**，本轮未重跑；当前 `dist/SonicCheckCLI` 还是 v3.2.1 Step 5 时的旧包，**不能**当作当前源码的发布证明。本任务书里的所有门禁数字都必须 Step 2–4 重新实测并回填 §10。

## 4. 范围

### 做

- **A. 版本号与元数据**
  - `main_window.py:72` `APP_VERSION = "3.2.0"` → `"3.2.2"`
  - `cli/runtime.py:24` `_FALLBACK_APP_VERSION = "3.2.0"` → `"3.2.2"`
  - `tests/test_theme_review_fixes.py`：README 正式版断言（`当前正式发布版本 v3.2.0` / `下载当前正式版 \`SonicCheck_v3.2.0_win64.zip\``）同步为 v3.2.2
- **B. 发布说明**：新建 `docs/release/release_notes_v3.2.2.md`
  - 标题：`SonicCheck v3.2.2 —— 补丁版：写锁全覆盖与写面补齐（合并 v3.2.1 + v3.2.2）`
  - 必须写清「v3.2.1 与 v3.2.2 原为内部批次名，本次合并为一个正式补丁版本 v3.2.2，不单独发布 v3.2.1」
  - 内容来源：`TASK_v3.2.1_BL-027与BL-005.md`（BL-027 修 `tests/test_theme_p2d.py` 退出阶段偶发崩溃；BL-005 补齐 `plan dedupe` / `plan tag-write`，`E_NOT_IMPLEMENTED` 无命令到达；GUI 写回标签 / 去重清除 / 隔离区处置三入口切服务层并加锁）+ `TASK_v3.2.2_收尾小批.md`（`on_restore` / `on_playlist` / 格式解锁产出接入曲库写锁，GUI 写入口 **11/11 全部持锁**；`undo` dedupe / 隔离区批次清 `_待清除/.restore_map.json`；撤销 restore 批次回补清单方向修正；PRD #7 回写）
  - 下载区：`SonicCheck_v3.2.2_win64.zip` 字节数 / SHA256（Step 4 填）、GitHub / AtomGit 直链（Step 6 后填，发布前正文**不得含**「草稿 / 待发布 / 待回填」字样——正式发布时替换）
  - 「已知问题与边界」：BL-008 的 六态 / 二态口径**按评审修正后的现状**写（CLI query/plan/report 已六态精确、GUI 筛选为聚合、旧 HTML 导出二态；不再写「二态 → 六态」笼统句）；BL-006 / 007 / 011 / 013 照实登记
- **C. 文档同步**（把「v3.2.1 / v3.2.2 源码已落未发版」改成「已随 v3.2.2 发布」）
  - `README.md`：顶部「当前正式发布版本 v3.2.0」块（新增/替换为 v3.2.2 摘要：合并说明、写锁 11/11、`plan dedupe` / `plan tag-write` 可用、版本升级提示）、下载区 `SonicCheck_v3.2.2_win64.zip` 两处、里程碑
  - `使用说明.txt`：版本号与变更摘要
  - `docs/design/AI_CLI.md`（状态行 / 已知遗留 / 决策 34–36 的「未发版」措辞）、`docs/design/WRITE_SERVICE.md`、`docs/tasks/BACKLOG.md`（顶部增量块 + 状态）、`docs/guide/ONBOARDING.md`（在办批次段）
  - `docs/handoff/INDEX.md`：新增记录（本次评审 → 计划 v0.2 → 发版 → 推送 / CI / AtomGit 结果）；`docs/handoff/HANDOFF_新主脑席_2026-12-30.md` 不动（历史交接件）
  - 本文件 §10 实施记录
- **D. 重打包**（当前源码，不得用旧包）
  - GUI：`& $py -m PyInstaller --noconfirm --clean SonicCheck.spec` → `dist/SonicCheck/`（v3.2.0 时 290 文件 / 447.6MB，含 ffmpeg）
  - CLI：`& $py -m PyInstaller --noconfirm --clean SonicCheckCLI.spec` → `dist/SonicCheckCLI/`（v3.2.0 / v3.2.1 时 113 文件 / ~51MB，**不带 ffmpeg**）
  - 组包目录 `dist/SonicCheck_v3.2.2_win64/`：顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`（同 v3.2.0 结构；`使用说明.txt` **不打进包**）→ `dist/SonicCheck_v3.2.2_win64.zip`
- **E. 门禁实测**
  - 全量：`tests/run_all.py` → 期望 61 套件全绿、退出码 0
  - 动态：`dev/audit_slots_dynamic.py` → 期望 60 入口无异常
  - 冻结：`tests/test_ai_cli_frozen.py` → 期望 49/49（针对新包，含 `app_version=3.2.2`）
  - GUI 冒烟：`SonicCheck.exe` 可启动、版本号显示 3.2.2（或在可行范围内快速冒烟）
  - CLI 冒烟：`SonicCheckCLI.exe version` → `app_version 3.2.2`；`doctor --dir <目录>`；旧 `SonicCheck.exe --scan --out csv` 保留
  - 参照 v3.2.0 Step 3 的 AC-P4-1 冻结冒烟：解压到**中文 + 空格**路径、任意 cwd 跑 `doctor --dir` / `version` / `scan` / `query` / `report --format html --out` / `export --format csv --out` / `plan rename → show-plan → apply --confirm → undo --confirm`
- **F. 哈希与一致性校验**
  - 记录：zip 字节数、SHA256、顶层结构（三件）；CLI 包 `version` 输出的 `app_version`；GUI `APP_VERSION`
  - 一致性：README / 使用说明 / release notes / INDEX / 本任务书里的版本号与文件名全部 `3.2.2`，无残留 `v3.2.0` 作为「当前正式版」的表述；`grep 3.2.1` 只出现在「已合并、未单独发布」语境
- **G. 推送与同步**
  - `git push origin main` → `git push github main`
  - 等 GitHub Actions `tests` 对**当前 HEAD** 转绿
  - AtomGit：浏览器打开 `https://atomgit.com/probe427/SonicCheck/setting/mirror` → Pull（源 `https://github.com/GarrettFynn/SonicCheck.git`）→ 立即同步 → 确认
  - 核验：`git ls-remote https://atomgit.com/probe427/SonicCheck.git refs/heads/main` 与本地 HEAD / origin / github 一致
- **H. Step 6（另行批准，不现在做）**：附注 tag `v3.2.2`（**tag 永不复用**，对齐 `v3.2.0` 先例）→ GitHub Release 草稿 → 上传 zip、核对 size / SHA256 / digest → 检查正文无「草稿 / 待发布 / 待回填」 → Publish（**不可逆**）→ AtomGit 同步 + Release + 同名附件 + 直链核验 → 回填文档并再推 → AtomGit 再同步

### 明确不做

- 不做 BL-008 / BL-006 / BL-007；不改判定口径；不新增 CLI 参数 / 命令 / 错误码；`CLI_SCHEMA_VERSION` 仍 `1.0`。
- 不补发 v3.2.1；不打 `v3.2.1` tag；**不打 `v3.2.2` tag、不建 Release**（直到所有者单独批准）。
- 不碰 `docs/skill/`、`ui-design-runs/`；不推 gitee。
- 不改 `core/analyzer.py`；不动 `ENGINE_VERSION` / `SCHEMA_VERSION` 的语义（值不变）。
- 不做 BL-011 / BL-012 / BL-013。

## 5. 现状事实（Step 0 只读勘察，2026-12-30）

| 项 | 值 |
|---|---|
| 分支 / HEAD（记录时点） | `main` @ `11e3830`（docs(handoff) 交接提交，父 `af12387`）→ 新增本批 3 份文档后以实际 HEAD 为准 |
| origin/main = github/main（记录时点） | `ad7b330`（本地 ahead 7） |
| 版本常量 | `main_window.py:72` `APP_VERSION="3.2.0"`；`cli/runtime.py:24` `_FALLBACK_APP_VERSION="3.2.0"`；`core/analyzer.py:40` `ENGINE_VERSION=1`；`core/library_db.py:32` `SCHEMA_VERSION=6`；`cli/protocol.py:30` `CLI_SCHEMA_VERSION="1.0"` |
| 冻结包现状 | `dist/SonicCheckCLI` 仍是 v3.2.1 Step 5 时打的 113 文件 / 51.3MB 旧包；`dist/SonicCheck` 是 v3.2.0 时期旧包——**都不是当前源码** |
| 门禁历史 | 61 套件 / 动态 60 / 冻结 49 均为文档历史记录，本轮**未重跑** |
| 远端 | origin = 华为云 CodeHub；github = `git@github.com:GarrettFynn/SonicCheck.git`；AtomGit = `https://atomgit.com/probe427/SonicCheck`；gitee 不推 |
| 上次发布 | v3.2.0（tag `v3.2.0` → `3aebf91`；GitHub Release id `499497430`；AtomGit attach id `499677`；zip 209,517,983 bytes；SHA256 `B88E634D…E67302B5`） |

## 6. 分步实施（每步独立提交 / 独立验收 / 可单独停）

| Step | 内容 | 验收 | 提交 |
|---|---|---|---|
| **Step 0** | 立本任务书（+ 计划 v0.2 + BL-008 任务书） | 文档提交入库 | `docs(v3.2.2): …` |
| **Step 1** | 版本号 + 发布说明 + 文档同步（§4 A / B / C） | `tests/test_theme_review_fixes.py` 版本断言绿；`grep` 无「当前正式版 v3.2.0」残留 | `release(v3.2.2): Step 1 …` |
| **Step 2** | 门禁复跑（版本号提升后） | `tests/run_all.py` 61 套件退出码 0；`dev/audit_slots_dynamic.py` 60 入口无异常；结果回填 §10 | 若有修正另提 `fix(...)`；纯记录随 Step 4 提交 |
| **Step 3** | 重打包 GUI + CLI → 冻结 49 → 冒烟 | `test_ai_cli_frozen.py` 49/49；`SonicCheckCLI.exe version` 报 `app_version 3.2.2`；GUI 可启动；解压冒烟通过 | 记录随 Step 4 |
| **Step 4** | 组包 `dist/SonicCheck_v3.2.2_win64/` → zip → 记录字节数 / SHA256 / 顶层；哈希 / 版本号 / 入口 / 文档一致性校验 | 一致性 checklist 全过；§10 回填 | `docs(release): v3.2.2 打包与哈希回填` |
| **Step 5** | 推 origin + github → 等 CI 绿 → AtomGit 同步 → `git ls-remote` 四端核验 | 四端 HEAD 一致（记录实际 SHA）；CI 当前 HEAD success | `docs(handoff): …`（如有回填） |
| **Step 6** | **待所有者另行批准**：tag → GitHub Release → AtomGit Release → 回填 | 同 v3.2.0 发版先例 | — |

### 常用命令（PowerShell，仓库根 `$root = 'D:\Dev\SoundProject\SonicCheck'`，`$py = 'C:\Program Files\Python311\python.exe'`）

```powershell
$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'
& $py "$root\tests\run_all.py"
& $py "$root\dev\audit_slots_dynamic.py"
& $py -m PyInstaller --noconfirm --clean "$root\SonicCheck.spec"      # 建议 cwd = $root
& $py -m PyInstaller --noconfirm --clean "$root\SonicCheckCLI.spec"
& $py "$root\tests\test_ai_cli_frozen.py"
```

## 7. 风险与回滚

| 风险 | 处置 |
|---|---|
| `test_theme_review_fixes.py` 版本断言、README / 使用说明 / 文档里多处 `v3.2.0` 字符串漏改或误改 | Step 1 后全局 `grep`「当前正式发布版本」「下载当前正式版」，逐条核对；只改「当前正式版」语境，历史版本段落保留 |
| 冻结测试指向旧包（仍报 3.2.0） | 先重打再冻结；`dist/SonicCheckCLI` 必须晚于 Step 1 的版本号提交 |
| PyInstaller 清理参数 `--clean` 与缓存 | v3.2.0 用了 `--noconfirm --clean`；如遇构建目录占用，先确认无残留进程再重打 |
| CI 对当前 HEAD 红灯 | 读 Actions 日志定位；修复后重跑 Step 2–4；不推 tag、不发版 |
| AtomGit 平台限流（约 2 小时冷却） | 不硬刷：记下时间点、`git ls-remote` 证明差异，隔窗再同步；不判定为完成 |
| tag / Release 误操作 | 本任务书 Step 6 前**禁止**打 tag / 建 Release；tag 永不复用；GitHub Release 发布后不可变 |
| 提交污染 | 只显式 `git add <文件>`；`docs/skill/`、`ui-design-runs/` 不入库 |

## 8. 不变量 / 红线

- `core/analyzer.py` 零改动；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不变；`CLI_SCHEMA_VERSION="1.0"` 不变（BL-008 才动）。
- 不改 CLI 命令面 / 错误码 / 输出 schema / 数据表。
- 推送与发版分别批准；**tag / Release 另行批准**；不推 gitee。
- 只显式 `git add <文件>`（禁 `git add -A` / `git add .`）；commit message 用 UTF-8 无 BOM 文件 `git -C $root commit -F <file>`，中文前缀。
- 先只读勘察、再动手；每一步先核对输出再进入下一步。

## 9. 回填与收尾

- §10 实施记录（逐 Step 填实际结果：提交号、测试数字、包字节数 / SHA256、CI 结论、AtomGit 同步时间点、四端实际 HEAD）。
- 完成后把 `docs/handoff/INDEX.md` 对应行更新为「v3.2.2 正式发布（或待 tag / Release）」。

## 10. 实施记录

| 日期 | Step | 结果 |
|---|---|---|
| 2026-12-30 | Step 0 | 三份文档落档：`PLAN_v0.2_后续计划.md`（`416fd0a`）、本任务书（`120ad2a`）、`TASK_v3.3.0_BL-008_六态契约迁移.md`（`b8cae8f`）；已推 origin + github、AtomGit 同步，四端一致 `b8cae8f`，CI `tests`（run `52769632579`）success |
| 2026-12-30 | Step 1 | 提交 `5ae4f84`（`release(v3.2.2): Step 1 版本号升 3.2.2 + 发布说明 + 文档同步`）：`APP_VERSION` / `_FALLBACK_APP_VERSION` 3.2.0 → 3.2.2；新增 `docs/release/release_notes_v3.2.2.md`；README / 使用说明 / AI_CLI / WRITE_SERVICE / BACKLOG / ONBOARDING / INDEX 续二十三同步；`tests/test_theme_review_fixes.py` 54/54 通过 |
| 2026-12-30 | Step 2 | 版本号提升后重跑：`tests/run_all.py` 首轮 60/61（唯一失败：`test_ai_cli_frozen.py` 冻结包 `app_version 3.2.0 != 3.2.2`，系旧冻结包所致）；`dev/audit_slots_dynamic.py` 60 入口无异常、退出码 0；Step 3 重打包后复跑 `tests/run_all.py` **61/61 套件通过、退出码 0** |
| 2026-12-30 | Step 3 | 重打包（`--noconfirm --clean`）：GUI `dist/SonicCheck` 290 文件 / 447.6 MB（469,380,573 bytes，含 ffmpeg / ffprobe）；CLI `dist/SonicCheckCLI` 113 文件 / 51.3 MB（53,748,647 bytes，不带 ffmpeg）；`tests/test_ai_cli_frozen.py` **49/49 通过**（含 `app_version=3.2.2`）；`SonicCheckCLI.exe version` 报 `app_version 3.2.2`；GUI `SonicCheck.exe` offscreen 启动 8 秒存活；AC-P4-1 冒烟（zip 解压到中文 + 空格路径、cwd=`C:\`）`doctor --dir` / `version` / `scan` / `query --redact-paths`（`<ROOT>`）/ `report --format html --out` / `export --format csv --out` / `duplicates` / `sentinel` / `plan rename → show-plan → apply --confirm → undo --confirm`（改名后复原）/ 旧 `SonicCheck.exe --scan --out` 全通过 |
| 2026-12-30 | Step 4 | 组包 `dist/SonicCheck_v3.2.2_win64/`（顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`）→ `dist/SonicCheck_v3.2.2_win64.zip`：**209,555,233 bytes**、SHA256 `F85F862151904D3629CB99306F6F03DCA481DA102A9A705E1CC16E0234B0F565`、403 条目 / 0 目录条目 / 顶层三项；`release_notes_v3.2.2.md` 验收记录与下载区已回填 |
| 2026-12-30 | Step 5 | 已推 origin + github（`b8cae8f..7dcfc90`）；GitHub Actions `tests` 对 `7dcfc90` success（run `163343420078`，14:46:34Z → 14:50:05Z）；**AtomGit 同步被平台冷却挡住**（「请勿频繁操作，请95分钟后再试」，上次同步 14:25Z、本次尝试 14:52Z），AtomGit 仍 `b8cae8f` —— 待冷却结束（约 16:25Z / 00:25 CST）后补一次 Pull 同步并 `git ls-remote` 核验；**当前四端未一致**（local/origin/github 领先 AtomGit 3 个文档提交） |
| 2026-12-31 | Step 5（补） | AtomGit 镜像补同步成功（00:35 CST，「Pull → 立即同步」一次通过）：`git ls-remote` AtomGit main = `483da3616dc318ba58d04fdba15cf6dbcb32c597`，四端（local / origin / github / AtomGit）一致，门禁①满足 |
| 2026-12-31 | Step 6 | ① 附注 tag `v3.2.2`（对象 `b12e7a69e3efc8a0ef1b991c71f7f79b9cb0e562` → commit `483da36`）已推 origin + github（`ls-remote` 两端均见 `refs/tags/v3.2.2` 与 `^{}` 行）；② GitHub Release：草稿 id `504216046`（标题「SonicCheck v3.2.2 —— 写锁全覆盖 + 写面补齐（v3.2.1 + v3.2.2 合并补丁）」，正文取自 `release_notes_v3.2.2.md` 的预制草稿，`草稿 / 待发布 / 待回填` 0 命中）→ 上传 `SonicCheck_v3.2.2_win64.zip`（asset id `972814404`，209,555,233 bytes，state=uploaded，digest `sha256:f85f862151904d3629cb99306f6f03dca481da102a9a705e1cc16e0234b0f565` 一致）→ PATCH draft=false 发布（`published_at 2026-12-30T16:40:44Z`，Latest / Immutable）→ 直链 HEAD 302 → HTTP 200、Content-Length 209555233、`application/octet-stream`；③ **AtomGit tag / Release / 同名附件受阻于平台冷却**：00:46 CST「立即同步」返回「请勿频繁操作，请115分钟后再试」（上次同步 00:35 CST）→ 约 02:40 CST 后补同步（拉 tag）+ AtomGit OpenAPI 建 Release + 上传同名附件 + 直链核验；④ 回填 `release_notes_v3.2.2.md` / `INDEX.md` 续二十五 / 本任务书 / `BACKLOG.md`，提交并推 origin + github；⑤ 推 tag 触发 `build.yml`（run `52793708516`，进行中），按先例不发布不删 `v3.2.2-ci` 草稿 |
| 2026-12-31 | Step 6（补） | AtomGit 冷却结束后收尾：① 03:03 CST「Pull → 立即同步」成功：`main` = `97ed95e`、tag `v3.2.2`（`b12e7a6` → `483da36`）已拉取（四端一致）；② AtomGit OpenAPI（临时经典令牌 `soniccheck-v322-release-temp`：用户只读 / 项目读写 / Repository 读写，其余禁止）创建 Release：`tag_name=v3.2.2`、`target_commitish=483da36…`、`release_status=latest`、正文同 GitHub Release（7,816 字）；③ `upload_url` → PUT 上传 `SonicCheck_v3.2.2_win64.zip`（HTTP 200，32 s），attach id `515290`、size 209,555,233 bytes、digest `sha256:f85f862151904d3629cb99306f6f03dca481da102a9a705e1cc16e0234b0f565` 一致；④ 直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.2/SonicCheck_v3.2.2_win64.zip` HEAD HTTP 200、Content-Length 209555233、`application/zip`；`/releases/latest` = v3.2.2；⑤ 临时令牌在网页删除（列表已无该项），删除后复测 `/api/v5/user` 200 → 401（约 1–2 分钟缓存生效）；⑥ 回填 release notes / 本任务书 / INDEX 续二十六 / BACKLOG，提交并推 origin + github、AtomGit 再同步 |
