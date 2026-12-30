# SonicCheck v3.2.2 发布说明（补丁版：v3.2.1 + v3.2.2 合并）

> 状态：**已发布（2026-12-31）**——GitHub Release id `504216046`（`published_at 2026-12-30T16:40:44Z`，Latest / Immutable）；AtomGit 国内镜像 Release 已上架（`release_status=latest`，attach id `515290`）；tag `v3.2.2`（附注对象 `b12e7a6` → `483da36`）origin / github / AtomGit 均可见。
> 本版主题：**写锁全覆盖 + 写面补齐**——上一次正式版 v3.2.0 之后的两批内部改动（v3.2.1 补丁批次 + v3.2.2 收尾小批）合并为**一个正式补丁版本 v3.2.2** 发布。
> **合并说明**：v3.2.1 与 v3.2.2 原是两个内部批次名，本次合并为一次正式补丁发布，**不单独发布 v3.2.1**（不打 `v3.2.1` tag、不出 v3.2.1 包）；v3.2.1 批次的记录见 `docs/tasks/TASK_v3.2.1_BL-027与BL-005.md`，v3.2.2 批次见 `docs/tasks/TASK_v3.2.2_收尾小批.md`。
> **不变量**：判定口径未变（`core/analyzer.py` 零改动，`ENGINE_VERSION=1`）；状态库 schema 未变（`SCHEMA_VERSION=6`）；CLI 协议 `CLI_SCHEMA_VERSION` 仍 `"1.0"`；CLI 命令面 18 命令 / 26 错误码 / 14 档退出码不变。
> 本版 `APP_VERSION = "3.2.2"`（窗口标题、顶栏版本号、`cli/runtime.py::_FALLBACK_APP_VERSION` 同步）。

---

## 🧩 补丁内容总览

| 批次（合并入 v3.2.2） | 内容 |
|---|---|
| v3.2.1 | BL-027：`tests/test_theme_p2d.py` 退出阶段偶发崩溃修复；BL-005：`plan dedupe` / `plan tag-write` 补齐（`plan` 四子命令全部实现，`E_NOT_IMPLEMENTED` 无命令到达）；GUI 写回标签 / 去重清除 / 隔离区处置三处写入口切到写操作服务层并加锁（GUI 写入口 8 处） |
| v3.2.2 | Q-02 余量清零：还原清除 / 歌单复制 / 格式解锁产出接入同一把曲库写锁（GUI 写入口 **11 处，11/11 全部持锁**）；undo dedupe / 隔离区批次同步清理 `_待清除/.restore_map.json`；撤销 restore 批次回补清单方向修正为 `(dst, src)`；PRD 偏差 #7 正文回写 |

## 🛠 v3.2.1 部分

- **`plan dedupe <dir>`**（只写计划文件，不动音乐）：与 `duplicates` 同源分组（`discover_dup_groups`），保留策略固定 `score`（`DupGroup.keep = items[0]`）；已人工决定（keep / ignored / mixed）的组跳过；保留项缺失整组跳过；范围三件套只筛被清除候选；非保留项移入 `<曲库>/_待清除/`（只移动不删除），另写 `_待清除/.restore_map.json`；`apply --confirm` 后 `undo` 走反向 move 并同步清理对应 restore_map 条目；安全模式下拒绝生成计划（`E_STATE_CONFLICT`=12，`safe_mode_blocks_dedupe`）。
- **`plan tag-write <dir> --edits-json <文件>`**（只写计划文件，不依赖状态库）：`--edits-json` 逐文件字段映射 `{文件路径: {字段: 值}}`，字段仅 `title / artist / album / track / year / cover`；省略字段保持原值、显式 `""` 清空、`cover` 省略 / 空不改；未知字段 / 非对象 / 空对象 / 值非字符串或布尔 / 同文件重复 → `E_BAD_ARGS`(2)；`..` 逃逸 / 库外 → `E_PATH_FORBIDDEN`(13)；清单不存在 → `E_PATH_NOT_FOUND`(13)；内容指纹 `src_sha256` 落 `fingerprints`，缺指纹 fail-closed；原地改写前先备份、可 `undo`；安全模式下拒绝生成计划（`safe_mode_blocks_tag_write`）。
- **`capabilities` 同步**：`plan` 四子命令全部 `implemented=true`，`planned_subcommands` 为 `{}`；退出码 2 的 `E_NOT_IMPLEMENTED` 仅保留注册、无命令到达。
- **GUI 三入口切服务层 + 加锁**：写回标签（`plan_tag_write → apply_plan`）、去重清除（`plan_dedupe → apply_plan(batch_kind="dedupe")`）、隔离区处置（`move_ops_to_items → apply_plan(batch_kind="quarantine")`）；批次 `kind` 与 journal 动作解耦（`dedupe` / `quarantine` / `tag_write`）；GUI 写入口扩到 8 处。
- **BL-027**：`tests/test_theme_p2d.py` 解释器退出阶段偶发 `0xC0000005`（断言全绿后崩溃）修复；同类 `tests/test_theme_p2b.py` 一并修。
- **文档**：`docs/design/WRITE_SERVICE.md` v1.6、`docs/design/AI_CLI.md`、`docs/tasks/BACKLOG.md`、`README.md`、`使用说明.txt`、`docs/handoff/INDEX.md` 续二十已回写。

## 🛠 v3.2.2 部分

- **GUI 剩余三处写入口接入同一把曲库写锁**（`<曲库>/.soniccheck/write.lock`）：
  - `on_restore`（还原清除）：确认前 `build_restore_plan(clear_dir, prune=False)` 只读预览（不改写 `.restore_map.json`）；确认后持 `_write_lock(root, "还原清除")`，锁内以默认 `prune=True` 重建计划并执行；锁被占用时确认后直接返回（零移动 / 零清单改写 / 不建批次）。
  - `on_playlist`（歌单复制）：弹窗接受且匹配非空后持 `_write_lock(root, "歌单复制")`，锁内 `copy_matched` + 记账；锁被占用时零复制、不建歌单目录、不建批次。
  - 格式解锁产出：`UnlockDialog` 新增可选 `lock_factory` 注入，`_on_start` 在清临时文件 / 启动 worker 之前取锁，`_on_finished` / `reject()` 幂等放锁；`on_unlock` 注入 `_write_lock(root, "格式解锁")`；锁被占用时零输出、不启动 worker。
  - 至此 GUI 写入口 **11 处全部持锁**（Phase 3 五处 + v3.2.1 三处 + v3.2.2 三处），无未加锁入口。
- **undo dedupe / 隔离区（quarantine）批次清理还原清单**：`core/write_ops.py` 新增 `prune_dedupe_restore_map`，`undo_batch` 成功后按成功 `undo` 行（`src` 在 `_待清除/`）清理 `.restore_map.json` 对应 key；全空删除 manifest；条目级 `--entry` 只清本次成功条目；清理失败不改判撤销结果；其它批次不动 restore_map。
- **GUI「撤销上一批」同口径 + 方向修正**：`_finish_undo_side_effects` 对 dedupe / 隔离区批次同样清 restore_map；对 restore 批次的回补方向修正为 `(dst, src)`（修前误写 `(src, dst)`，方向相反）。
- **PRD 偏差 #7 正文回写**：`docs/tasks/PRD_v3.2.0_AI接入CLI.md` 升 v1.4，`plan dedupe` / `plan tag-write` 统一写「v3.2.1 补丁批次落地（源码已落、未发版；正式发布版本仍为 v3.2.0）」（该表述是 v3.2.1/v3.2.2 合并发版拍板前所写，正式发布口径以本说明为准）。
- **文档**：`docs/design/WRITE_SERVICE.md` v1.7（§15）、`docs/design/AI_CLI.md`（GUI 十一处写入口）、`docs/tasks/BACKLOG.md`、`README.md`、`使用说明.txt`、`docs/guide/ONBOARDING.md`、`docs/handoff/INDEX.md` 续二十一已回写。

## ✅ 验收记录

> 以下为 v3.2.2 合并发版 Step 2–4 的重新实测（升版本号后重跑；此前文档里的 61/61、60、49 均为历史记录，不作为本版发布证明）。

- **版本号**：`APP_VERSION = "3.2.2"`、`_FALLBACK_APP_VERSION = "3.2.2"`（Step 1）。
- **全量门禁**：`tests/run_all.py` **61/61 套件通过、退出码 0**（2026-12-30 升版本号后重跑）。首轮 60/61：唯一失败是 `test_ai_cli_frozen.py` 的「冻结包 app_version 与源码单源一致 3.2.0 != 3.2.2」（`dist/SonicCheckCLI` 还是旧包），Step 3 重打包后复跑 61/61。
- **动态审计**：`dev/audit_slots_dynamic.py` **60 个用户入口全部无异常、退出码 0**（2026-12-30 重跑）。
- **重打包**（2026-12-30，`--noconfirm --clean` 按当前源码重打）：GUI `dist/SonicCheck` 290 文件 / 447.6 MB（469,380,573 bytes，含 ffmpeg / ffprobe）；CLI `dist/SonicCheckCLI` 113 文件 / 51.3 MB（53,748,647 bytes，不带 ffmpeg）。
- **冻结包验收**：`tests/test_ai_cli_frozen.py` 通过 49 项、失败 0 项（含冻结包 `app_version=3.2.2`）；`SonicCheckCLI.exe version` 报 `app_version 3.2.2 / engine_version 1 / schema_version 6 / cli_schema_version "1.0"`；GUI `SonicCheck.exe` 可启动（offscreen 8 秒存活）；AC-P4-1 冒烟：zip 解压到中文 + 空格路径、cwd=`C:\` 跑 `doctor --dir` / `version` / `scan` / `query --redact-paths`（根路径脱敏为 `<ROOT>`）/ `report --format html --out`（2,977 bytes）/ `export --format csv --out` / `duplicates` / `sentinel` / `plan rename → show-plan → apply --confirm → undo --confirm`（改名后复原）/ 旧 `SonicCheck.exe --scan --out`（894 bytes CSV）均正常。
- **发布包**：`SonicCheck_v3.2.2_win64.zip` 209,555,233 bytes，SHA256 `F85F862151904D3629CB99306F6F03DCA481DA102A9A705E1CC16E0234B0F565`；403 条目 / 0 目录条目；顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`（`使用说明.txt` 未打入包，与 v3.2.0 结构一致）。
- **推送与一致性**：origin + github 已推回填提交 `97ed95e`（`tests` run `52794639723` success；`build.yml` tag 触发 run `52793708516` success，自动建 `v3.2.2-ci` 草稿按先例不发布不删）；AtomGit 国内镜像 2026-12-31 03:03（CST）「立即同步」成功 → `main` = `97ed95e`、tag `v3.2.2`（附注对象 `b12e7a6` → `483da36`）随之拉取，四端一致。

## ⚠️ 已知问题与边界

- **BL-008（六态 / 二态口径不统一，归 v3.3.0；Step 0 只读设计见 `docs/tasks/TASK_v3.3.0_BL-008_六态契约迁移.md`）**：
  - 已六态精确：CLI `query --verdict`、`plan … --verdict`（`item_matches_filters`）、`report`（`verdict_counts`）。
  - 仍为**聚合口径**：GUI 结果表「只看真无损 / 只看假无损」筛选（真无损侧 = 真无损 + 疑似升频；假无损侧 = 假无损 + 有损转码；error / drm 不入任一侧）；GUI 导出范围（`not i.is_fake` / `i.is_fake`）。
  - 仍为**旧二态**：`export --format html` 与 GUI 旧 HTML 报告（`core/html_report.py`，`is_fake` 二分、`fake-row`）；自然语言查询过滤（`is_fake` + `upscale_only`）。
  - 旧 CSV 导出（`core/csv_exporter.py`）为二态列，且只导 `STATUS_DONE` / `STATUS_DRM`（**不含 error 行**；状态库本就不存 error 行，error 只见于 GUI 内存结果）。
  - 顶栏「真无损」计数卡为**严格计数**（仅 `true_lossless`），与表格聚合筛选口径不同——BL-008 Step 2 消歧。
- **BL-006**：建议层不接 LLM（`advise` 纯规则，`llm_advisory` 恒 `null`，退出码 21 已注册未落地）。
- **BL-007**：MCP 适配层不做。
- **只读查询的零写边界**：`cli/library.py::connect_readonly` 遇坏库会 `_heal_corrupt_db` 隔离重建（写 `.soniccheck`），不是严格只读（BL-007 前须先修）。
- **质量债（不阻塞本补丁）**：BL-011（真机基线，放 BL-008 GUI 前）、BL-012（独立）、BL-013（排后续 GUI 迭代）。
- **BL-022**：`internal` 分支记忆回写未做；**BL-016**：旧兼容隐藏对象未删。
- `docs/skill/`、`ui-design-runs/` 未入库（未获批准）；Gitee 继续弃用，不推送也不发布。
- **CLI 不带 ffmpeg**：必须与 GUI 同包（`SonicCheckCLI\` 与 `SonicCheck.exe` 同级）或 PATH 有 ffmpeg / ffprobe，否则 `E_FFMPEG_MISSING`（13）。

## 📥 下载

| 文件 | 说明 |
|---|---|
| **SonicCheck_v3.2.2_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置；含 GUI（`SonicCheck.exe`）与 AI CLI（`SonicCheckCLI\SonicCheckCLI.exe`）；209,555,233 bytes；SHA256 `F85F862151904D3629CB99306F6F03DCA481DA102A9A705E1CC16E0234B0F565` |

- GitHub Release：[v3.2.2](https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.2.2)（Release id `504216046`，`published_at 2026-12-30T16:40:44Z`，Latest / Immutable；asset id `972814404`，state=uploaded，digest `sha256:f85f862151904d3629cb99306f6f03dca481da102a9a705e1cc16e0234b0f565` 一致；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.2/SonicCheck_v3.2.2_win64.zip` HEAD 302 → HTTP 200、Content-Length 209555233、`application/octet-stream`）
- AtomGit 国内镜像：https://atomgit.com/probe427/SonicCheck/releases （Release 已上架：`release_status=latest`，target `483da36`，正文同 GitHub Release；同名附件 `SonicCheck_v3.2.2_win64.zip`，attach id `515290`，type=attach，209,555,233 bytes，digest `sha256:f85f862151904d3629cb99306f6f03dca481da102a9a705e1cc16e0234b0f565` 一致；直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.2/SonicCheck_v3.2.2_win64.zip` HEAD HTTP 200、Content-Length 209555233、`application/zip`；临时发布令牌 `soniccheck-v322-release-temp` 用后已删并复测 401）

> 完整更新历史见各版 `docs/release/release_notes_*.md`；上一已发布版本 [v3.2.0 AI 接入 CLI](release_notes_v3.2.0.md)。

## 📚 相关文档

- 任务书：[TASK_v3.2.1_BL-027与BL-005.md](../tasks/TASK_v3.2.1_BL-027与BL-005.md)、[TASK_v3.2.2_收尾小批.md](../tasks/TASK_v3.2.2_收尾小批.md)、[TASK_v3.2.2_合并发版.md](../tasks/TASK_v3.2.2_合并发版.md)、[PLAN_v0.2_后续计划.md](../tasks/PLAN_v0.2_后续计划.md)
- 设计：[AI_CLI.md](../design/AI_CLI.md)、[WRITE_SERVICE.md](../design/WRITE_SERVICE.md)（v1.7）、[VERDICT_STATES.md](../design/VERDICT_STATES.md)
- 需求与登记：[PRD_v3.2.0_AI接入CLI.md](../tasks/PRD_v3.2.0_AI接入CLI.md)（v1.4）、[BACKLOG.md](../tasks/BACKLOG.md)
