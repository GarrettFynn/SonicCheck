# SonicCheck 后续计划 v0.2（顾问席评审修订版）

> 状态：**已拍板（2026-12-30，所有者「按推荐」）**｜进度快照 **2027-01-01**：P0-A / P0-B（v3.2.2 合并发版 + AtomGit Release 上架）已完成并四端对齐；BL-008 Step 0 已复审（2027-01-01 有条件通过，M-1~M-7 落入任务书 v2）；**Step 1（core+CLI）已完成、提交并推送（`25d228c` + `10cc222`；四端 main 一致，CI success，AtomGit 已同步）**；**Step 2（GUI）已完成、提交并推送（`371fe16` + `265d8f4`；origin / GitHub 已更新，GitHub CI run `53122066511` success；AtomGit 同步被限流，仍停 `10cc222`）**；**Step 3（总验收）已完成并提交 / 推送（`17d7ec2` 代码+测试 + `2f15b9a` 文档+初稿；GitHub CI run `53142566684` success）；v3.3.0 已发布（2027-01-01）：发版提交 `36113a0` + 附注 tag `v3.3.0`（`8e72a44` → `36113a0`）推 origin / GitHub 并同步 AtomGit / gitcode（四端一致），GitHub Release id `506494810`（`published_at 2027-01-01T13:25:07Z`，asset id `983853990`，204,859,259 bytes / SHA256 `DAE78E74…3D78F`），AtomGit Release attach id `524975`（同 size / digest）；全量 64 套件全绿、动态审计 60 入口、冻结 51/51**；**BL-006 可选 LLM 建议层已随 v3.4.0 发布（2027-01-01）**：发版提交 `fa0e806` + 附注 tag `v3.4.0`（`f6c457f` → `fa0e806`）推 origin / GitHub 并同步 AtomGit / gitcode（四端 main 一致 `fa0e806`，tag 可见）；GitHub Release id `506624224`（`published_at 2027-01-01T15:49:41Z`，Latest / Immutable；asset id `984506167`，`SonicCheck_v3.4.0_win64.zip` 204,904,453 bytes / SHA256 `A021CEDB43410177FD4133DE3ED2BA88CCD50FCBF1F0360D6EEAB2D9ED08B0A6`），AtomGit Release attach id `525323`（`release_status=latest`，同 size / digest）；`APP_VERSION` 3.4.0、`CLI_SCHEMA_VERSION` 1.2、29 错误码；全量 67 套件全绿、动态审计 60 入口、冻结 26/26 + 51/51；`v3.4.0-ci` 草稿 `506626736` 保留｜规模：跨批次（P0 → P4）｜取代：`docs/handoff/HANDOFF_新主脑席_2026-12-30.md` §5 的 v0.1 计划（v0.1 原文保留不动，作为历史）
> 依据：顾问席评审结论（2026-12-30，结论「有条件通过」）+ 所有者 2026-12-30 回复「按推荐」（拍板 A–E 全部采纳，见 §4）
> 基线：**记录时点 2026-12-30** —— `main@11e3830`（docs(handoff) 交接提交），`origin/main` = `github/main` = `ad7b330`，本地 ahead 7；工作树仅有未跟踪禁区 `docs/skill/`、`ui-design-runs/`。**执行前一律以 `git rev-parse HEAD` 重新锁定，本文件不写死提交号与领先数**（评审「必须修改的最小项」第 1 条）。

---

## 1. 评审修正的现状事实（取代 v0.1 D-1 的「二态 → 六态」笼统表述）

v0.1 的 D-1 写成「二态 → 六态契约迁移」不准确。2026-12-30 只读核代码后的真实状态：

| 面 | 现状 | 依据（2026-12-30 实测） |
|---|---|---|
| CLI `query --verdict` | **六态机器键精确匹配**（`row.get("verdict") not in verdicts` 才过滤） | `cli/commands/query.py:29` |
| CLI `plan` 范围 `--verdict` | **六态精确**（`verdict_key(item) not in wanted` 才过滤；`load_items` 与 `plan dedupe` 共用 `item_matches_filters`） | `cli/commands/_write.py:115` |
| CLI `report`（json / md / html） | **六态**（`verdict_counts` 六态键） | `cli/commands/report.py`（`build_report_doc`） |
| CLI `export --format html` | **旧 HTML 二态**（走旧 `export_html_report`，`is_fake` 二分）——与 `report --format html` 是**两条路径** | `cli/commands/export.py:126` → `core/html_report.py:133、242` |
| GUI 结果表筛选（只看真 / 假无损） | **聚合**：`StatusKind.TRUE` = 真无损 + 疑似升频；`StatusKind.FAKE` = 假无损 + 有损转码 | `widgets/result_model.py:375-380`、`core/verdicts.py:44-56` |
| GUI 导出范围（仅真无损 / 仅假无损） | **聚合**：`not i.is_fake` / `i.is_fake` | `app_controllers.py:995-998` |
| 自然语言查询过滤 | **二态**：`is_fake` + `upscale_only` | `core/query_filters.py:273-274、295-296` |
| CSV 导出 | 二态列（假无损 / 疑似升频等列）；**只导 `STATUS_DONE` / `STATUS_DRM`，失败行（error）被排除** | `core/csv_exporter.py:74-75` |
| 旧 HTML 报告（GUI 导出） | 二态（`fake-row` 钩子；证据卡「假无损 / 真无损」） | `core/html_report.py:133、144、242` |
| 顶栏「真无损」计数卡 | **严格计数**（`verdict_for(i)[0] == "真无损"`），与表格「只看真无损」聚合口径**不一致**，需消歧 | `main_window.py:1265-1278` |
| 只读查询的「零写」边界 | `connect_readonly` 遇坏库会 `_heal_corrupt_db` 隔离重建（写 `.soniccheck`）→ 不是严格只读 | `cli/library.py:73-102` |
| LLM 错误码 | `E_LLM_UNAVAILABLE = (21, True, ...)`，`retryable=True` 写死 | `cli/errors.py:44` |
| CLI 协议版本 | `CLI_SCHEMA_VERSION = "1.0"` | `cli/protocol.py:30` |

## 2. 修订后的计划（v0.2）

| 优先级 | 项 | 规模 | 说明 |
|---|---|---|---|
| **P0-A** | **同步收口**：本地提交推送 → origin + GitHub → 等 CI 绿 → AtomGit「Pull → 立即同步」→ `git ls-remote` 四端核验（以执行前 HEAD 为准） | S | ✅ 已完成（2026-12-31 四端一致 `fddb74f`）；所有者 2026-12-30 已**批准推送** |
| **P0-B** | **合并补丁发版 v3.2.2**：v3.2.1 + v3.2.2 合并为一个正式补丁版本，不补发 v3.2.1 | M | ✅ 已完成（2026-12-31：GitHub Release id `504216046`、AtomGit Release attach id `515290` 均已上架）；任务书 `docs/tasks/TASK_v3.2.2_合并发版.md` |
| **P1** | **BL-008 Step 0 只读设计（硬门）** | M | ✅ 已完成并复审（2027-01-01 有条件通过）；任务书 `docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md` v2（M-1~M-7 已落地）；复审包 `docs/reviews/REVIEW_v3.3.0_BL-008_Step0_顾问席复审包.md` |
| **P2** | BL-008 Step 1–3（编码） | L | **Step 1（core+CLI）已完成并推送（`25d228c` + `10cc222`，CI success）**；**Step 2（GUI）已完成并推送（`371fe16` + `265d8f4`，CI run `53122066511` success）**；**Step 3（总验收）已完成并推送（`17d7ec2` + `2f15b9a`，CI run `53142566684` success；`test_bl008_step3.py` 35/35、全量 64 套件全绿、动态 60 入口、冻结 51/51、冻结包重打）**；**v3.3.0 已发布（2027-01-01；发版提交 `36113a0` + tag `v3.3.0`；GitHub Release `506494810` / AtomGit attach `524975`；SHA256 `DAE78E7411515A5805731DC8F2833C098E09E1910FEEFC3845480CB2F7E3D78F`）**；`CLI_SCHEMA_VERSION` 1.0→1.1；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不动 |
| **P3** | BL-006 LLM 建议层 | M | **已随 v3.4.0 发布（2027-01-01）**：六条边界全部落实——默认关闭 + 显式 `--llm --allow-network` 双 flag；复用既有 Provider / 凭据；出站聚合白名单与输出脱敏分开；单次调用 + `cfg.max_tokens` 预检（不承诺硬费用上限）；`llm_advisory` 独立隔离；预检 / 预算 exit 21、运行期失败 exit 0 规则回退且 warning 显式。协议 `CLI_SCHEMA_VERSION` 1.2、29 错误码（4 个 LLM 码）；`test_bl006_step1.py` 109/109、`test_bl006_step2.py` 118/118、`test_bl006_step3.py` 26/26（冻结包）、`test_ai_cli_frozen.py` 51/51；发版重打 `dist/SonicCheckCLI` 113 文件 / 53,799,326 bytes（`SonicCheckCLI.exe` 5,736,785 bytes / SHA256 `27342E4D0287A3D9D5A4230B9BA770E2C3D99424EECC015A8F67F1D3972DBF3F`），`version` 报 `app_version=3.4.0` / `cli_schema_version=1.2`；全量 67 套件全绿、动态审计 60 入口；`APP_VERSION` 3.4.0；发版提交 `fa0e806` + 附注 tag `v3.4.0`，GitHub Release `506624224`（asset `984506167`，204,904,453 bytes / SHA256 `A021CEDB…B0A6`），AtomGit Release attach `525323`（release_status=latest）；任务书 `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md`；发布说明 `docs/release/release_notes_v3.4.0.md` |
| **P4** | BL-007 MCP 适配层 | M | 排 BL-006 之后；首版只暴露**无写白名单** `capabilities` / `version` / `doctor` / `verify`；查询类先修 strict-readonly（`connect_readonly` 遇坏库不得自愈）；`scan` 写状态库不算严格只读；写命令全后置 |
| 可插空 | BL-022 / BL-017 / BL-023 / BL-024 | S | 不阻塞主链，可穿插 |
| 质量专项 | BL-011 真机基线（放 BL-008 GUI 前，不阻塞 v3.2.2）；BL-012 独立（BL-008 只补代表性大结果集筛选 / 导出测试）；BL-013 排后续 GUI 迭代并写触发条件 | — | 均不阻塞 v3.2.2 |
| 更后 | BL-016（放 BL-008 完成之后）；BL-020（独立） | — | 顺序按评审 Q8 |

## 3. 评审「六项必须修改的最小项」落法

| # | 评审要求 | 落点 |
|---|---|---|
| 1 | 基线不写死领先数，改为「执行前重新锁定 HEAD」 | 本文件头、两份任务书头部的基线行；执行第一步统一 `git rev-parse HEAD` + `git status --short` |
| 2 | 修正 D-1：CLI `query` / `plan` / `report` 已六态；分开 report 与 export 两条 HTML 路径 | 本文件 §1 矩阵；BL-008 任务书 §4 沿用 |
| 3 | 修 PRD AC-P1-3 冲突并补单值 `fake_lossless` 回归 | BL-008 Step 1：PRD 改措辞（单值 `fake_lossless` 只回假无损）+ 新增单值回归断言；聚合筛选走新参数 `--verdict-group true_side\|fake_side` |
| 4 | Step 0 写死：精确 / 聚合口径、过渡态分母、CSV 是否含 error 行、旧 CSV 兼容 | BL-008 任务书 §5 契约草案 + §6 待拍板项（按所有者 2026-12-30 预确认） |
| 5 | 测试 / 兼容验收分配到每个 Step | BL-008 任务书 §7 每步「新增测试 + 旧行为回归 + 独立停点」；`TASK_v3.2.2_合并发版.md` §5 每步验收 |
| 6 | BL-006 出站隐私 / 失败分类；BL-007 只读定义与首批工具名单 | 本文件 §2 P3 / P4 行；进入各自批次时落任务书 |

## 4. 拍板记录（2026-12-30，所有者回复「按推荐」）

| 项 | 拍板内容 |
|---|---|
| A 路线 | 同意评审路线：P0 收口 → v3.2.2 合并发版 → BL-008 只放行 Step 0 → BL-006 / BL-007 排后 |
| B 推送 | **批准推送**：origin + GitHub → 等 CI 绿 → AtomGit 同步 → 四端核验 |
| C 发版口径 | 正式号 **v3.2.2**；v3.2.1 + v3.2.2 合并为一次正式补丁发版，**不补发 v3.2.1**；先做到「重打 GUI + CLI 双包 + 哈希 / 文档一致性校验」，**tag / Release 另需单独批准** |
| D BL-008 Step 0 预确认 | 按评审推荐：CLI `--verdict` 保持精确（不得改成聚合）+ 新增 `--verdict-group true_side\|fake_side`；旧 CSV 默认不动 + 新增显式六态导出；过渡态不进六态合计；`CLI_SCHEMA_VERSION` 1.0→1.1；BL-008 归 v3.3.0 |
| E 文档 | 批准先写三份文档（不动代码）：本文件、`TASK_v3.2.2_合并发版.md`、`TASK_v3.3.0_BL-008_六态契约迁移.md` |

## 5. 红线（全程有效）

- 先只读勘察后动手；先推荐后拍板；未经明确批准不改代码 / 文档、不提交、不推送、不发版。
- 推送与发版是**两道独立批准**；tag / Release 单独批。
- 只显式 `git add <文件>`，禁 `git add -A` / `git add .`；`docs/skill/`、`ui-design-runs/` 永不入库。
- 不改 `core/analyzer.py` 与 `ENGINE_VERSION` / `SCHEMA_VERSION` / `APP_VERSION`（未经批准）；不推 gitee。

## 6. 下一步（按序，2027-01-01 更新）

1. ~~P0-A 同步收口 / P0-B v3.2.2 合并发版~~ ✅ 完成（四端 main 一致 `fddb74f`；GitHub Release id `504216046`、AtomGit attach id `515290`）。
2. ~~BL-008 Step 0 只读设计 + 顾问席复审~~ ✅ 完成（2027-01-01 有条件通过；M-1~M-7 落入任务书 v2）。
3. ~~BL-008 Step 1（core+CLI）实施 + 提交 / 推送~~ ✅ 完成（2027-01-01：`25d228c` 文档 + `10cc222` 代码；GitHub CI run `53119711317` success；origin / GitHub / AtomGit / gitcode 四端 main 一致 `10cc222`；验收记录见任务书 §10）。
4. ~~BL-008 Step 2（GUI，入场门 M-5）本地实施 + 验收 + 提交 / 推送~~ ✅ 完成（2027-01-01：`371fe16` GUI 代码+测试 + `265d8f4` 文档；`git push origin main` / `git push github main` 成功；GitHub Actions `tests` run `53122066511` completed / success；AtomGit 镜像页手动 Pull 被限流「请勿频繁操作，请103分钟后再试」，AtomGit / gitcode main 仍为 `10cc222`，待窗口后重试，不绕过）。
5. ~~BL-008 Step 3（总验收）+ v3.3.0 发版~~ ✅ 完成（2027-01-01：Step 3 提交 `17d7ec2` + `2f15b9a`；发版提交 `36113a0` + 附注 tag `v3.3.0`；`tests/run_all.py` 64 套件全绿、动态审计 60 入口、冻结 51/51；发布包 204,859,259 bytes / SHA256 `DAE78E7411515A5805731DC8F2833C098E09E1910FEEFC3845480CB2F7E3D78F`；GitHub Release `506494810`（asset `983853990`）、AtomGit Release attach `524975`；四端 main 一致 `36113a0`；`docs/release/release_notes_v3.3.0.md`）。
6. ~~BL-006 LLM 建议层 Step 1–3 + v3.4.0 发布~~ ✅ 完成（2027-01-01：Step 1 core `test_bl006_step1.py` 109/109、Step 2 CLI + 契约 `test_bl006_step2.py` 118/118、Step 3 冻结总验收 `test_bl006_step3.py` 26/26 + `test_ai_cli_frozen.py` 51/51；发版重打 CLI 113 文件 / 53,799,326 bytes / 协议 1.2；全量 `tests/run_all.py` 67 套件全绿、`dev/audit_slots_dynamic.py` 60 入口无异常；发版提交 `fa0e806` + 附注 tag `v3.4.0`；GitHub Release `506624224`（asset `984506167`）、AtomGit Release attach `525323`；发布包 204,904,453 bytes / SHA256 `A021CEDB43410177FD4133DE3ED2BA88CCD50FCBF1F0360D6EEAB2D9ED08B0A6`；四端 main 一致 `fa0e806`；`docs/release/release_notes_v3.4.0.md` 已回填）。
7. BL-007 MCP 适配层排下一批（进入时按计划书 P4 范围先修 strict-readonly 边界）；BL-006 已发布 v3.4.0；BL-022 / BL-017 / BL-023 / BL-024 可插空。
