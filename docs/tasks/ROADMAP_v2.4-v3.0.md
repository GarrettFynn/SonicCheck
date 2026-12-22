# SonicCheck v2.4.0–v3.0.0 开发设计书（后续大版本路线）

> **状态**：规划与设计稿（v2.4.0 已发布；**v2.5.1 补档版已发布（2026-12-22，代码同 v2.5.0，DEC-021/022）**；**v2.6.0 回执版已发布（2026-12-22，GitHub Release id `492579653`，tag `v2.6.0` → `0353919`；AtomGit 国内镜像 Release/附件已上架，DEC-023；落地事实见 [RECEIPTS.md](../design/RECEIPTS.md)）**；**v3.0.0 工作台版已发布（2026-12-22，GitHub Release id `492893033`，`published_at 2026-12-22T14:08:49Z`，tag `v3.0.0` → `9c09480`；资产 `SonicCheck_v3.0.0_win64.zip` 175,824,687 bytes，SHA256 `55da8fec…f3b2d`，asset id `921968513`；AtomGit 国内镜像 Release/附件已上架，attach id `473445`；D-13～D-18 按推荐 A 拍板、DEC-025；落地事实见 [WORKBENCH.md](../design/WORKBENCH.md) / [PORTABLE_VAULT.md](../design/PORTABLE_VAULT.md) / [release_notes_v3.0.0.md](../release/release_notes_v3.0.0.md) 与 [TASK_批10_v3.0工作台版.md](TASK_批10_v3.0工作台版.md)）**）。v2.5.0 已落地事实见 [CROSS_LIBRARY.md](../design/CROSS_LIBRARY.md)。
> **修订**：v1.1（2026-12-21 审查后修订，见[设计审查与可行性评估](../reviews/v2.4-v3.0-design-review.md)）；2026-12-22 状态更新（v2.5.1 已发布，v2.5.0 无附件事故由 v2.5.1 补档；v2.6.0 已发布；v3.0.0 已发布）。
> **基线**：v3.0.0 已发布（2026-12-22，GitHub Release id `492893033`，tag `v3.0.0` → `9c09480`，资产 `SonicCheck_v3.0.0_win64.zip` 175,824,687 bytes；`APP_VERSION=3.0.0`、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`）；v2.4.0–v3.0.0 路线已全部交付，后续版本待规划。
> **配套文档**：[待拍板事项详解](DECISIONS_v2.4-v3.0.md)、[设计审查与可行性评估](../reviews/v2.4-v3.0-design-review.md)、[v2.3.0 交付评审与 v2.4.0 建议方案](../reviews/v2.3.0-review-and-v2.4-plan.xml)、[跨库查询与查重](../design/CROSS_LIBRARY.md)、[多曲库设计](../design/MULTI_LIBRARY.md)、[AI 辅助](../design/AI_ASSIST.md)、[数据模型](../design/DATA_MODEL.md)。
> **使用方式**：每个版本开工前，从对应章节拆出正式任务书（按 `docs/guide/DOCS_CONVENTION.md`）；本文件只做跨版本协同与设计约束，不替代任务书。

---

## 0. 总纲

### 0.1 版本序列与主题

| 版本 | 主题 | 一句话目标 | 主要结果 | 规模 | 状态 |
|---|---|---|---|---|---|
| **v2.4.0** | 闭环版 | 把「发现」接到「决定」 | 驾驶舱下钻；AI 重复组建议可采纳/忽略/撤销；诚实空值与换机引导；查询范围文案 | M–L（4 批） | ✅ 已发布 v2.4.0（2026-12-21，含 v2.3.0 能力） |
| **v2.5.0** | 跨库版 | 一次看多个库，只读跨库查与查重 | 跨库自然语言查询；跨库重复候选（分层证据）；逐库处置入口 | L（6 批） | ✅ 已发布 v2.5.1 补档版（2026-12-22；D-06～D-09 按 A，DEC-021；v2.5.0 GitHub 漏传附件留历史，v2.5.1 代码完全相同） |
| **v2.6.0** | 回执版 | 每一次决定都有回执、可回看、可撤销 | 统一决策账本 `decision_log`（schema 6）；回执中心；批次/条目级撤销；回执导出 | L（5 批） | ✅ 已发布（D-10～D-12 已拍板 A，2026-12-22，DEC-023；GitHub Release id `492579653`，tag `v2.6.0` → `0353919`；AtomGit 镜像 Release/附件已上架） |
| **v3.0.0** | 工作台版 | 可信、可携带的本地整理工作台 | 非模态工作台；便携凭据保险箱；AI Provider 能力与发送预览；跨库限额/进度/取消与基准 | XL（6 批） | ✅ 已发布（2026-12-22，GitHub Release id `492893033`，tag `v3.0.0` → `9c09480`；AtomGit 国内镜像 Release/附件已上架，attach id `473445`；D-13～D-18 按推荐 A 拍板，DEC-025；任务书 TASK_批10） |

**版本依赖**：

```
v2.4.0 已发布（含 v2.3.0 能力）
   ├─→ v2.5.x 跨库版（跨库 NL 查询 / 跨库查重）← ✅ 已发布 v2.5.1 补档版（2026-12-22；DEC-021/022）
   │      └─→ v3.0.0 工作台版（工作台壳 / 跨库能力整合）
   └─→ v2.6.0 回执版（decision_log / 回执中心 / 撤销）← ✅ 已发布（2026-12-22，DEC-023）
          └─→ v3.0.0 工作台版（回执面板 / 便携凭据 / Provider）
```

- v2.5 与 v2.6 在 v2.4 完成后**互不阻塞**；建议先 v2.5 再 v2.6（先让跨库能力可用，再用回执收口审计）。
- v3.0 依赖 v2.5 的跨库只读接口与 v2.6 的账本/回执模型；若前序版本被削减，v3.0 对应范围同步缩减。

### 0.2 全程不变量（任何版本不得违反）

| 不变量 | 具体约束 | 违反后果 |
|---|---|---|
| **判定口径冻结** | `core/analyzer.py` 不改；假无损三规则与六维评分公式原样；`ENGINE_VERSION = 1`。新指标仅展示不评分 | 历史结论不可比；违反 DEC-001 |
| **单库单库** | 一个曲库一个 `<曲库根>/.soniccheck/library.db`；不合并多库状态库；跨库只读 | 多库状态冲突；换盘失效 |
| **AI 只建议** | AI 不进判定、不进评分、不移动/删除/改标签；AI 建议只有**用户在界面逐条确认**后才可写入本库状态库 | 违反 DEC-013；误操作不可控 |
| **数据发送边界** | 不发送音频本体 / PCM；文本能力只发查询句或紧凑指标行/统计摘要；多模态只发频谱 PNG + 指标行；不发送密钥与本机绝对路径 | 隐私与成本失控 |
| **破坏性操作** | 预览 → 确认 → 执行 → journal/备份 → 可撤销；源文件只读，输出不覆盖，不真删除 | 违反 AGENTS.md、DEC-004/005 |
| **分层** | `core/` 无 Qt；`threads/` 只依赖 core/models；widgets 不直接写文件；写库只在主线程；worker 需要读库用独立只读连接 | 无法独立测试、线程竞态 |
| **迁移只增不改** | 新表/新列走 `SCHEMA_VERSION + 1` 与 `_migrate`；不删列不改列；高版本库被旧程序打开按既有规则隔离重建 | 丢记忆；数据不可恢复 |
| **依赖克制** | 默认不新增第三方运行依赖；确需新增（如 v3.0 加密）必须单列决策 | 打包体积/许可证/离线安装问题 |
| **发版纪律** | 草稿 Release 先行；tag 永不复用；CI 资产 `{tag}-ci` 独立；推送/tag/发版需用户批准；Gitee 暂缓至另行拍板 | 违反 DEC-010 |

### 0.3 跨版本工程约定

1. **每个版本按批交付**：一个批次一个可独立回退的 commit；批末 `python tests/run_all.py` 全绿 + `python dev/audit_slots_dynamic.py` 无异常。
2. **新用户入口必登记**：`main_window.py` 接线 + `dev/audit_slots_dynamic.py` 登记 + `tests/test_slot_refs.py` 的 `LOCAL_FILES`；涉及网络或写用户目录的入口在巡检里 monkeypatch 成安全桩。
3. **UI 测试不联网**：AI 入口用桩 `_start_ai` / mock `chat`；新开数据库只开临时目录，不触碰真实用户配置（`SONICCHECK_CONFIG_DIR` 隔离）。
4. **每版收尾更新**：`docs/design/` 对应设计书（只写已落地事实）、`docs/release/release_notes_vX.Y.Z.md`、`docs/INDEX.md` 状态表、`project-memory`（按席位回写）、发版清单。**本文件不描述当前代码事实，不随小改动同步**。
5. **估算口径**：不承诺日历日期；用规模（S ≤ 1 批、M 2–3 批、L 3–5 批、XL 5–8 批）与先后顺序管理。单人维护时，宁可少做一项，不把两个高风险批次叠在一起。

### 0.4 审查结论与可行性边界（2026-12-21 回写）

审查报告见 [v2.4–v3.0 设计审查与可行性评估](../reviews/v2.4-v3.0-design-review.md)。结论为**有条件通过**：版本方向与安全边界成立，但原稿的几项实现假设与现有代码不符（事务提交方式、批次备份、建议缓存结构、旧库降级行为、声纹指纹与 hash 缓存版本校验等），已在本文各节修正。开工前的硬前提：

| 版本 | 可行性结论 | 必须满足的前提 | 可裁剪/降级点 |
|---|---|---|---|
| v2.4.0 | **高**：范围最小、风险可控，可开工 | D-01～D-05 拍板；R-01/R-02/R-05/R-07 的修订落实到任务书；`dupkeep` 缓存升级 v2（旧缓存不采用） | 「忽略」可不入历史；v2.4 不建账本 |
| v2.5.0 | **中高**：查询子项可行性高；跨库查重需限界 | D-06～D-09 拍板；先交付「跨库 NL 查询 + 只读查重发现」，逐库处置单独验收；全量声纹比对设缓存数量上限/可关闭；证据须校验缓存版本且标注「基于上次扫描」 | 不启用全量声纹比对；逐库处置可后移为 2.5.x；不做按需 hash 核实 |
| v2.6.0 | **中**：账本与回执价值明确，但 schema 迁移与撤销 API 是新增工作量 | D-10～D-12 拍板；迁移前强制备份；扩展 `journal` 条目级撤销 API；保留「撤销 restore 批次时补回还原清单」；旧版降级警告 | D-11 可先只做批次级；条目级撤销单列小批 |
| v3.0.0 | **中低**：方向成立但跨度大，建议按块交付 | D-13～D-17 拍板；先抽只读面板再加 `WorkbenchWindow`；`MainWindow` 新增 `folder_changed` 信号；凭据解锁逻辑放控制器，core 不弹窗 | 凭据保险箱可独立为 v3.1；Provider 能力与发送预览可先于工作台壳 |

**性能口径（避免验收不可测）**：跨库 NL 本地过滤以 3 库 × 10k 合成夹具为参考，目标 ≤ 5s（后台线程、可取消）；跨库查重（不含全量声纹/全量 hash）目标 ≤ 10s；声纹全量比对为可选增强，不纳入硬指标，超过缓存条目上限时跳过并在结果 `meta` 中说明。

---

## 1. v2.4.0 闭环版：把「发现」接到「决定」（已发布）

### 1.1 目标与非目标

**目标（结果）**

1. 从驾驶舱看到「待处理 146 首」后，**≤ 2 步**进入该库待处理队列；从跨库查歌结果**直接打开所在曲库并定位曲目**。
2. AI 重复组保留建议从「只弹文本」变成**逐组可操作**：采用前二次确认、写入本库决策记录、可撤销；**不移动、不删除、不改标签**。
3. 离线/未扫描曲库的曲目、假无损、待处理显示「—」，不再把「读不到」伪装成 0，合计只统计在线且可读的库。
4. 便携模式换到新机器首次打开时，明确提示「AI 凭据需重填」并可直达 AI 设置；自然语言查询入口/结果标明「当前扫描结果」。

**明确不做**

- 不做跨库自然语言查询、跨库重复候选（v2.5）；
- 不做统一决策账本 `decision_log`、回执中心（v2.6）；
- 不做便携配置加密（v3.0）；不做一键批量采纳所有建议；
- 不触碰 `core/analyzer.py` 与判定口径；不新增表、**保持 `SCHEMA_VERSION = 5`**（若拍板 D-02 改为直接建账本，则升 schema 6，其余设计不变）；
- 不改 `CockpitDialog` 的模态形态（v2.4 只加动作与诚实空值；非模态工作台留给 v3.0）。

### 1.2 现状与差距（v2.3.0 代码事实）

| 位置 | 现状 | v2.4 要补的断点 |
|---|---|---|
| `widgets/cockpit_dialog.py` | 7 列健康表；`set_rows` 用 `int(r.get(...) or 0)` 填曲目/假无损/待处理；`on_open` 只 `set_folder(root)`；`search_table` 无激活信号 | 非在线显示「—」；待处理列/按钮下钻；查歌结果激活定位；离线/读取失败不误切换 |
| `core/cockpit.py` / `LibraryDB.read_health` | 离线/未扫描返回 `tracks=fake=pending=0`、`last_checked=""`；`status` 已有四态 | 保留原始状态语义，区分「0 条」与「未知」；聚合摘要只统计可读库 |
| `app_controllers._ai_dupkeep` / `_show_dupkeep_suggestions` | AI 建议只缓存 `ai_cache(kind='dupkeep')`；用 `QMessageBox.setDetailedText` 展示；控制器只校验 keep 是成员文件名 | 需要可操作建议列表、采用/忽略/撤销、决策持久化、标记协调 |
| `core/marks.py` / `MarksDialog` | 重复标记只生成非保留项；`keep_override` 只是 `DupGroup` 运行时字段；标记决定无历史 | 采用建议 = 持久化该组「保留项指定」并协调重复标记；不改文件 |
| `core/ai_config.py` / `core/dpapi.py` | API key 为 DPAPI 密文；换机器解密失败按「未配置」；界面无专门提示 | 检测便携配置已加载 + DPAPI 解不开 key → 一次性引导到 AI 设置 |
| `app_controllers._ai_query` / `ai_advisor` | 只过滤当前扫描结果 `STATUS_DONE`；入口/结果未强调范围 | 文案统一标注「当前扫描结果」 |

### 1.3 用户流程与交互设计

#### 1.3.1 驾驶舱下钻（Now-1）

**健康卡表**

- 列保持 7 列，含义收紧：
  - `曲目 / 假无损 / 待处理`：仅当 `status == "在线"` 时显示数值；`未扫描 / 读取失败 / 离线` 一律显示 `—`。
  - 顶部摘要改为：`共 N 个曲库（在线 X 个，可统计 Y 个；曲目合计 Z 首）`；不把未知当 0。
- 新增动作：
  - 选中在线库 → 按钮「打开待处理队列」或**双击**该行 → 切到该库并打开 `MarksDialog`（读该库状态库中已有 `pending` 标记；不强制重新扫描）。
  - 选中离线/未扫描/读取失败库 → 同样动作或「打开所选」时：只给说明（原因 + 不切换），不静默切库。
  - 「打开所选」仍保留为「切到该库根目录」（只切库，不打开队列），老路径不破坏。
- 实现注意：`set_folder(root)` 会清空主窗口上次结果并关闭当前库；随后 `on_marks()` 走 `refresh_marks(db, with_groups=True)` 时 `mw._results` 为空，`find_duplicate_groups([])` 为空，`prune_marks()` 只删「tracks 无且磁盘无」的孤儿，**已有标记保留**；队列可正常展示并对其中文件执行隔离/保留/忽略。若当前窗口正在扫描（`mw._scan_manager.is_running or mw.scan._enumerating`），先拒绝下钻并提示「扫描中，稍后再试」。
- 模态对话框时序：`on_cockpit` 当前用 `dlg.exec()` 模态阻塞；新信号只记录请求（`pending_action` / `pending_track`），等 `exec()` 返回、对话框关闭后再统一执行 `set_folder → on_marks / DetailDialog`，避免在模态事件循环中重入主窗口导致状态错位。

**跨库查歌结果表**

- 结果表新增激活：双击或回车 → 发出 `open_track_requested(root, rel_path)`。
- 控制器处理：
  1. 校验曲库在线且状态库可读；否则提示并刷新摘要，不切换。若正在扫描，拒绝并提示「扫描中，稍后再试」。
  2. `touch_library(root)` → 记录请求，待驾驶舱关闭后 `mw.set_folder(root)`。
  3. 若目标曲目已在主窗口结果表（按 `resolve()` 后绝对路径匹配）：选中并滚动到该行。
  4. 若不在当前结果表：用新增的只读方法 `LibraryDB.read_track(root, rel_path)`（只读 URI，不建库、不迁移）取缓存行，用 `core.incremental.item_from_cache(abs_path, row)` 重建只读 `ResultItem`，打开 `DetailDialog(item, mw)`；**不自动触发全库/增量扫描**（避免意外长任务）。文件已不在磁盘、记录缺失或读取失败 → 提示「曲目已不在该库或记录缺失」；不使用会写库/建库的 `get_track` 路径。
- 离线/读取失败库的查歌结果不会出现；摘要继续显示 searched / offline / errors 计数（与 v2.3 一致）。

#### 1.3.2 AI 重复组建议：采用 / 忽略 / 撤销（Now-2）

**入口与对话框**

- 菜单项 `AI 助手 ▾ → 重复组保留建议` 保持不变；AI 请求/缓存/预算逻辑不变。
- 请求完成后不再用 `QMessageBox` 展示，改为新对话框 `SuggestionReviewDialog`（纯视图）：
  - 表格列：`组 / 成员 / AI 建议保留 / 置信度 / 理由 / 当前保留 / 状态`。
  - 成员列展示该组成员文件名（必要时带所在子目录短名）；同一文件名重复出现时，在 UI 标记「同名冲突，需手工选择」。
  - 状态列：`待决定 / 已采用 / 已忽略 / 已失效（组已变化）`。
  - 底部按钮：`采用所选`、`忽略所选`、`撤销所选`、`关闭`；一次只选一组，减少误操作面。
- **建议数据结构（审查修订 R-05）**：`_ai_dupkeep` 归一化每条建议时必须带组身份与成员路径，不能只有 `label/keep/confidence/reason`：
  - 每次从当前 `mw._results` 的 `STATUS_DONE` 分组得到 `groups`，计算 `group_key = group_key_of(rel_paths)`，建议结构为 `{group_key, label, keep_filename, keep_rel(可空，仅唯一匹配时), members:[{filename, rel_path, score}], confidence, reason, cache_key}`。
  - `ai_cache` 中建议缓存 payload 升级为 `version: 2`，至少保存 `label, keep_filename, keep_rel(可空), group_key, members:[{filename, rel_path}], confidence, reason`；命中缓存后与**当前组**重新核对 `group_key`，不一致按已失效处理。
  - v2.3.0 写下的 v1 缓存（无 `group_key/rel_path`）不直接采用：视为旧缓存，界面不提供「采用」并提示重新运行建议，重新请求后覆盖。
- **采用**（二次确认）：
  - 确认文案必须写明：`将把「X」设为该重复组的保留项；不会移动、删除或改名任何文件。` 
  - 校验：组仍存在且成员未变（`group_key` 命中）；`keep_filename` 通过当前组 `members` 能唯一映射到一个 `rel_path`（优先用 payload 的 `keep_rel`，但必须仍在该组成员中）；若同名成员 >1 或映射不唯一，拒绝并提示「AI 只给了文件名，无法区分同名文件，请自行到待处理队列处理」。
  - 一次性原子写入（单连接单事务，见 1.4.2）：保存旧状态到 `history`、保存该组 `marks_snapshot`、写 `override_keep_rel`/`decision`、按新保留项协调 `duplicate` 标记。
  - 标记协调规则：新保留项若是 `duplicate` 标记则删除该条；其余成员**新建** `duplicate` 标记（`status='pending'`）或刷新已有 `duplicate` 标记的 `severity/reason/suggestion`（保留已有 `status/created/decided_at`）；不把原本人工 `keep/ignored` 的记忆无条件重置。注意：`upsert_mark` 的现有 `ON CONFLICT` 不更新 `group_key`，所以组 key 变化时必须删除旧组行、重建新组行，不能只 upsert。
  - **不产生任何 journal 文件操作、不移动/删除/改名文件**；日志写明 adopted 组与 keep 文件名。
- **忽略**：
  - 记录「该组建议已被忽略」（状态压入 `history`，`decision='ignored'`），**不改变当前保留项/`override_keep_rel`，也不改现有标记状态**，不抓标记快照；不移动文件。再次打开显示「已忽略」，可通过「撤销」回到上一状态。
- **撤销**：
  - 若该组当前状态为「已采用」：弹出 `history` 最近状态，原子恢复 `decision`/`override_keep_rel`；若刚撤销的是「采用」，用 `marks_snapshot` 恢复该组原有标记（含原 `status`、`decided_at`、`created`），没有快照时按恢复后的保留项重新协调；不丢失原有 keep/ignored 记忆。
  - 若当前为「已忽略」：弹出上一状态（通常回到 `adopted` 或 `none`），不触碰标记；`override_keep_rel` 随状态恢复。
  - `history` 为空时拒绝撤销并提示「没有可撤销的决策」；不支持 redo（再次采用/忽略即可）。重复点击/并发以再次读到的 DB 当前状态为准，不匹配则提示「状态已变化，请刷新」。
  - 若组已变化（成员/路径变化 → `group_key` 不再匹配）或目标文件不在库：拒绝撤销并说明「重复组已变化，请重新运行建议」；宁可不做，不猜。
- 组变化后的旧决策：不自动应用；在新组的建议列表里自然重新出现（`group_key` 变）。旧记录保留在 `ai_cache` 直到被清理或迁移（v2.6）。

**决策存储（schema=5 方案，D-02；payload v2）**

- 复用 `ai_cache` 表，使用**保留前缀与 kind**：`key = "dupkeep_decision:<group_key>"`，`kind = "dupkeep_decision"`，`model = ""`（或当前建议模型，便于审计但不参与预算）。
- `payload` 结构（JSON）：

```json
{
  "version": 2,
  "decision": "adopted",
  "override_keep_rel": "华语/专辑/01 歌.flac",
  "keep_filename": "01 歌.flac",
  "history": [
    {"decision": "none", "override_keep_rel": ""}
  ],
  "marks_snapshot": [
    {
      "rel_path": "华语/专辑/02 歌.flac",
      "kind": "duplicate",
      "group_key": "a1b2c3d4e5f60718",
      "severity": "high",
      "reason": "与 01 歌.flac 重复",
      "suggestion": "",
      "status": "keep",
      "created": "2026-12-20 10:00:00",
      "decided_at": "2026-12-20 10:05:00"
    }
  ],
  "suggestion_key": "dupkeep:...",
  "model": "gpt-4o-mini",
  "confidence": 0.87,
  "reason": "无损 24bit/96kHz 且 DR 更高",
  "decided_at": "2026-12-21 20:00:00"
}
```

- 状态机与账本：当前有效状态只看 `decision` + `override_keep_rel`；每次操作前把旧 `(decision, override_keep_rel)` 压入 `history`（上限 32 条，超出丢最旧）；`ignore` 只改 `decision`、保留 `override_keep_rel`；`undo` 弹出最后一条并设为当前；`marks_snapshot` 仅在 `adopted` 时保存（忽略时保留原快照或 `null`），恢复快照后清空。payload 校验失败或 `version < 2` 的决策行不生效、不删除，留待 v2.6 迁移时清理。
- **必须同步修改 `LibraryDB.clear_ai_cache()`**：只清 `kind <> 'dupkeep_decision'` 的行（或提供 `include_decisions=False` 默认参数），否则用户「清空 AI 缓存」会把人工决策一并抹掉；补测试锁定。
- 读侧：`load_dupkeep_overrides(db)` 返回 `{group_key: keep_rel}`（仅 `decision='adopted'` 且 `override_keep_rel` 非空、仍属该组）；`ScanController.refresh_marks(with_groups=True)` 与 `_ai_dupkeep` 在 `find_duplicate_groups` 后调用 `apply_dupkeep_overrides(groups, overrides)`，把有效 `keep_rel` 赋给 `group.keep_override`，再 `build_marks`。组变化时 key 不匹配，自动失效。
- **v2.6 迁移**：v2.6 建 `decision_log` 后，把 `ai_cache` 中 `kind='dupkeep_decision'` 的行迁为 `ai_dupkeep_adopt/ignore` 决策记录：当前 `decision/override_keep_rel` 迁成最新一条（`adopted` 保存 `override`，`ignored` 记忽略），`history` 中此前状态只保留为 `before_json`，不逐条回放；迁移后删除旧 key（详见 §3.4）。

#### 1.3.3 诚实空值、换机引导与文案（Now-3）

- **诚实空值**：
  - UI 层 `CockpitDialog.set_rows` 判断 `status != "在线"` 时，三列显示 `—`；`last_checked` 空也显示 `—`。
  - 合计只累加 `status == "在线"` 的行；摘要同时给出在线/可统计数量；不把离线库算进曲目合计。
- **便携换机引导**：
  - 触发条件（全部满足）：当前处于便携配置（`portable_root()` 有效）+ `ai_config.json` 存在 `api_key_encrypted` 非空 + `dpapi.decrypt` 失败/为空 + `enabled=true`。
  - 行为：主窗口状态栏/日志面板显示一条**非阻塞**提示 `便携配置已加载，但本机无法解密其中的 AI 凭据，请重新填写 API Key`，并给按钮 `去填写` 直达 `AI 设置…`；同一配置指纹只提示一次（避免每次启动打扰）；不记录、不打印任何 key 或密文。
  - 用户选择「暂不」后本次会话不再弹；下次启动若仍解不开，再提示一次（但保持非阻塞）。
  - 若 AI 未启用 / key 字段为空，不提示。
- **查询范围文案**：
  - 菜单项可保持 `自然语言查询…`；输入框标题/确认框与结果摘要统一写：`当前扫描结果（仅已分析成功的曲目）`；结果为空时提示「可先扫描更多曲库，再试」；不改变查询行为。
  - 发布说明「已知问题」同步改写为肯定句描述范围。

### 1.4 技术设计

#### 1.4.1 模块变更清单

| 模块 | 变更 | 说明 |
|---|---|---|
| `core/dupkeep_decisions.py`（新增，Qt-free） | 保留项决策读写与协调 | `load_overrides`, `apply_overrides`, `resolve_keep_member`, `adopt_suggestion`, `ignore_suggestion`, `undo_suggestion`, `build_decision_payload`；管理 `history` 栈与 `marks_snapshot` 语义 |
| `core/marks.py` | 提取重复组标记 helper | `build_duplicate_marks(group, root)`（供 `build_marks` 与协调复用）；`reconcile_duplicate_group(db, group, root)` 只调用 DB 方法、不拼 SQL；不改变 `build_marks` 既有口径 |
| `core/library_db.py` | 新方法 + 清缓存保护 + 只读单曲 | `read_track(root, rel_path)`（只读 URI 读单行含 spectrum，不建库/不迁移）；`list_marks_by_group(group_key, kind='duplicate')`；`delete_mark_for_key(rel_path, kind, group_key)`；`restore_marks_snapshot(mark_rows)`；单事务组合方法 `apply_dupkeep_adopt` / `save_dupkeep_decision` / `undo_dupkeep_decision`（内部直接执行 SQL，不循环调用自带提交的方法）；`clear_ai_cache(include_decisions=False)` |
| `core/cockpit.py` | 可选只读辅助 | 不改健康卡数据结构；若需要 UI 判断「未扫描/读取失败/离线」直接用现有 `status` 字段；不需要新增 SQL |
| `widgets/cockpit_dialog.py` | 新信号与按钮 | `open_pending_requested(str)`、`open_track_requested(str, str)`；健康表与查歌表双击/激活；非在线显示「—」；摘要逻辑；按钮「打开待处理队列」 |
| `widgets/suggestion_review_dialog.py`（新增） | 建议复核 UI | 只发信号/返回决策，不直接写库、不碰文件系统；展示旧缓存不可采用态 |
| `widgets/result_table.py` | 定位接口 | `select_path(abs_path)`（QTableView 选中并滚动）；不改变表格模型 |
| `app_controllers.py` | 接线 | `on_cockpit` 记录 `pending_action`/`pending_track`，等模态 `exec()` 返回后再切换/打开；`_ai_dupkeep` 归一化建议并核对缓存版本/组 key；`_show_dupkeep_suggestions` 改为构造 `SuggestionReviewDialog`；`ScanController.refresh_marks` 应用 overrides |
| `main_window.py` | 便携提示 | 启动后检测便携 key 解密失败，状态栏/日志提示并可打开 AI 设置；不阻塞启动；不改 `CockpitDialog` 模态形态 |
| `core/ai_config.py` | 只读诊断辅助 | `key_status(cfg_or_path)` 返回 `ok / missing / undecryptable / no_portable` 之一（不暴露密文）；先检查原始 `api_key_encrypted` 是否有 `dpapi:` 前缀，再调 `dpapi.decrypt`（`decrypt` 对非 `dpapi:` 字符串原样返回）；测试用 |

#### 1.4.2 核心接口设计

```python
# core/dupkeep_decisions.py（示意签名，实现时按实际数据类调整）
DECISION_KIND = "dupkeep_decision"
DECISION_KEY_PREFIX = "dupkeep_decision:"

def decision_key(group_key: str) -> str: ...
def load_decision(db, group_key: str) -> dict | None: ...
def active_override(db, group_key: str) -> str: ...
def apply_overrides(db, groups: list) -> int: ...
def resolve_keep_member(group, keep_filename: str):
    """返回 (item_or_None, rel_path_or_None, error_or_'')；
    同名 >1 时返回 error（宁可不采纳，不猜）。"""

def adopt_suggestion(db, group, suggestion: dict, root: str) -> tuple[bool, str]: ...
def ignore_suggestion(db, group_key: str, suggestion: dict | None = None) -> tuple[bool, str]: ...
def undo_suggestion(db, group_key: str) -> tuple[bool, str]: ...
```

- `adopt_suggestion` 必须在一个逻辑步骤内完成：校验 → 生成决策 payload（含 `history` 追加与 `marks_snapshot`）→ 写决策 → 协调 marks；任何一步失败返回错误且不留半状态。**重要（审查 R-02）**：`LibraryDB` 现有的 `upsert_mark` / `set_mark_status` / `set_ai_cache` 各自 `with self.conn` 独立提交，不能在它们外面套 `with db.conn:` 实现事务；必须在 `LibraryDB` 内新增组合写入方法（`apply_dupkeep_adopt`、`save_dupkeep_decision`、`undo_dupkeep_decision`），方法内部用同一个连接/单个 `with self.conn:` 直接执行所需 SQL（读快照、删旧组 marks、写新 marks、写 `ai_cache`），不得循环调用自带提交的包装方法。上层 `dupkeep_decisions.py` 只调用组合方法，不直接碰连接或写 SQL；主线程执行。
- `reconcile_duplicate_group(db, group, root)` 在组合事务内部使用同一连接执行（SQL 仍集中在 `library_db.py`）：
  1. 计算 `keep_rel`（来自 `group.keep`，已含持久化 override）与 `clear_rels`（除 keep 外成员）；
  2. 列出该 `group_key` 现有 `duplicate` 标记；若新保留项此前有该组标记则删除；若旧组成员不在当前组中也删除（防 `group_key` 变化时 `upsert_mark` 不更新 key 的遗留）；
  3. 对 `clear_rels` 逐条：已有同组同 rel 的标记 → 仅更新 `severity/reason/suggestion`（保留 `status/decided_at/created`）；没有 → 插入新标记 `status='pending'`，`reason` 指向新保留项，`suggestion` 同现有格式；
  4. 返回删除/新增/刷新计数，写日志。
- `undo_suggestion`：若当前最后状态为 `adopted`（或 `history` 弹出前是 adopted）→ 原子恢复 `marks_snapshot`（先删该组现存 duplicate 标记，再按快照逐行插回原字段；SQL 由 `LibraryDB.restore_marks_snapshot` 在组合事务内执行）；若最后是 `ignored` → 不触碰 marks；两种都弹出 `history` 并恢复 `decision/override_keep_rel`。无快照但曾 adopted 的旧数据 → 拒绝并提示重新运行建议，不凭猜重建。
- `read_track(root, rel_path)`：类方法/独立辅助，使用 `_connect_readonly` 读取单行（含 `metrics`/`spectrum`）；不得调用 `LibraryDB(root).open()` 或 `get_track`（会建目录/迁移/写库）；不存在的库返回 `None`。
- 安全模式/只读库：状态库不可写时采用/忽略/撤销全部失败并给出可读提示；安全模式不影响「写状态库」（不是文件操作），但确认框仍明确文案。

#### 1.4.3 数据存储与兼容

- `SCHEMA_VERSION` 保持 5；`tracks`、`marks`、`journal`、`batches`、`ai_cache` 结构不变。
- 新增的 `ai_cache.kind='dupkeep_decision'` 是文本列新取值，不违反「只增不改」；旧版 v2.3.0 打开同一库时会把这类行当普通 AI 缓存（不影响旧功能；`clear_ai_cache` 会清掉，故版本说明要写明降级会丢决策）。
- `list_libraries`、`libraries.json`、`portable.json` 均不变。

#### 1.4.4 边界与失败模式

| 情况 | 行为 |
|---|---|
| 曲库离线/未扫描/读取失败时点下钻 | 弹出说明，不切换；摘要刷新 |
| 查歌目标不在当前结果表 | 从状态库缓存重建只读详情；不自动扫描；文件不在磁盘给提示 |
| 正在扫描时下钻 | 拒绝并提示「扫描中稍后再试」 |
| AI 建议 keep 文件名在组内同名多个 | 拒绝采用，提示手工处理 |
| 命中 v2.3.0 旧建议缓存（无 `group_key`/`rel_path`）或缓存结构损坏 | 不展示「采用」；提示重新运行建议；重算后覆盖缓存 |
| 组内原本有 `keep`/`ignored` 标记，采用后再撤销 | 按 `marks_snapshot` 原样恢复（含 `status`/`decided_at`/`created`），不把记忆重置为 `pending` |
| 采用后组发生变化（重扫发现新重复） | `group_key` 变，旧 override 不再应用；界面显示「已失效」；不自动迁移保留项 |
| 组合事务中任一步失败（如写 marks 失败） | 整个事务回滚：决策 payload 与 marks 均保持操作前状态；错误返回界面，不留半状态 |
| 采用/撤销时状态库只读或写失败 | 不改变任何状态；给出错误说明；日志记录 |
| 清空 AI 缓存 | 保留 `dupkeep_decision` 行；其他 AI 缓存照常清空（测试锁定） |
| 便携配置换机 DPAPI 解不开 | 非阻塞一次提示 + 直达设置；不打印/记录 key 或密文；AI 未启用不提示；非 `dpapi:` 前缀字段先按原字段检查再判定，不误报 |
| 离线库健康卡显示 | 三列「—」；摘要「可统计 Y 个库」；不参与曲目合计 |
| 自然语言查询当前扫描为空 | 结果摘要明确「当前扫描结果」；行为不变 |

#### 1.4.5 验收标准（可执行）

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常（新入口已登记）。
2. 新增 `tests/test_dupkeep_decisions.py` 覆盖：唯一映射/同名冲突；`group_key` 校验；采用写 override 并协调 marks；旧组 key 行清理与重建；忽略不改 keep 与 marks；撤销按 `marks_snapshot` 恢复原有 `keep/ignored/pending` 状态与 `decided_at`；多次采用/忽略后逐级撤销、`history` 为空拒绝；组变化失效；`clear_ai_cache` 保留决策；只读库失败；重复执行采用幂等；组合事务中途失败整体回滚（monkeypatch 注入一次写入异常，确认 payload 与 marks 均未变）；`read_track` 对不存在的库返回 `None` 且不创建目录。
3. `tests/test_cockpit_ui.py` 扩展：非在线三列显示「—」、合计只算在线、`open_pending_requested`、`open_track_requested`、双击离线行不触发切换、查歌目标本地化；mock `CockpitDialog.exec` 验证切换/打开动作发生在 `exec()` 返回之后（模态期间不调用 `set_folder`）。
4. `tests/test_ai_extra.py` / `test_ai_extra_ui.py` 扩展：`dupkeep` 缓存 payload 为 v2 且含 `group_key/members/rel_path`；v1 旧缓存不被当作可采纳建议；命中缓存后仍与当前组合法校验；同名冲突拒绝。
5. UI 冒烟：三个真实/夹具曲库（在线已扫描、未扫描、离线）+ 一个含重复组曲库走通「驾驶舱 → 待处理队列」「查歌 → 定位详情」「AI 建议 → 采用 → 待处理队列标记变化 → 撤销（原标记状态恢复）」三条主路径；扫描中下钻被拒绝。
6. 不变量核对：`git diff --stat` 不含 `core/analyzer.py`；`SCHEMA_VERSION` 仍为 5；`ENGINE_VERSION` 仍为 1；未产生文件移动/删除（决策路径测试中磁盘文件不变）；`begin_batch` 不被 `decide` 路径调用（不出现全库备份副作用）。
7. 发布说明写明：新增能力、schema 仍 5、换机需重填 key、自然语言查询仅当前扫描结果、旧版 v2.3.0 打开 v2.4 库不会触发重置但清 AI 缓存会丢决策。

### 1.5 分步实施计划

| 批次 | 内容 | 交付物 | 回退方式 |
|---|---|---|---|
| **v2.4-0** | 任务书与决策登记（D-01～D-05 拍板结果写入任务书；不写代码） | 本版任务书 | 文档回退 |
| **v2.4-1** | Now-3 小修：诚实空值、便携换机提示、查询范围文案；测试 | 独立 commit | 可单独 revert |
| **v2.4-2** | Now-1 驾驶舱下钻：新信号、模态结束后统一执行、查歌只读 `read_track`/只读详情；测试 | 独立 commit | 可单独 revert（不动数据库） |
| **v2.4-3** | Now-2 core：`dupkeep_decisions`（history/snapshot）、`marks` 协调、`LibraryDB` 单事务组合方法与只读 `read_track`、`clear_ai_cache` 保护；测试 | 独立 commit | 不触碰旧行为；可 revert |
| **v2.4-4** | Now-2 UI：`SuggestionReviewDialog` + 控制器接线 + 日志 + 巡检登记；测试 | 独立 commit | 可 revert 回旧 QMessageBox 展示 |
| **v2.4-5** | 收尾：`APP_VERSION=2.4.0`、设计文档更新、发布说明草稿、全量门禁、记忆回写 | 收尾 commit | 按发版流程 |

### 1.6 风险与回退

- **重复组标记协调出错**：只影响 marks 表，不影响音频；最坏情况重新扫描可重建标记（决策记忆可能需重做）。缓解：先写测试、单连接单事务、采用前保存 `marks_snapshot`、采用前二次确认；回退到 v2.3.0 仍可读库（决策键当普通缓存，但 v2.3.0 清 AI 缓存会清掉决策，需在降级说明中告知）。
- **旧建议缓存无法采用**：v2.3.0 缓存缺组身份与成员路径，v2.4 不以文件名猜；旧缓存降级为「请重新运行建议」，避免错误保留项。
- **同名文件歧义**：拒绝采用而不是猜；提示手工选择。
- **驾驶舱下钻清空当前结果**：既有 `set_folder` 行为，切换前确认/提示已包含在日志；不新增「保留旧结果」逻辑（避免引入跨库结果混用）。
- **不升 schema 的取舍**：`ai_cache` 被复用为决策存储，语义不够纯；v2.6 迁移到 `decision_log` 后清掉旧键。若 D-02 选择直接升 schema 6，则跳过这一过渡设计，并在 v2.4 就完成 `decision_log` 基础表。

---

## 2. v2.5.0 跨库版：跨库查询与跨库查重（只读发现 + 逐库处置）

### 2.1 目标与非目标

**目标（结果）**

1. **跨库自然语言查询**：用自然语言筛选条件（格式、真假、评分、DR、截止、时长、标签缺失等）一次查所有已登记**在线曲库**的已扫描曲目；结果带曲库名，可直接打开所在库/曲目。
2. **跨库重复候选**：只读扫描多个在线曲库的状态库，给出跨库重复候选组，按证据分层（内容哈希 / 内容签名 / 声纹 / 弱同名），默认只展示高置信候选；弱候选默认隐藏、不可直接处置。
3. **逐库处置入口**：对高置信候选，用户可选择某个成员，切到它**所属的曲库**，复用既有「预览 → 确认 → 移入 `_待清除/`（可撤销）」；**绝不跨库移动、绝不合并状态库**。
4. 明确显示查询/查重范围：`已扫描 N 个在线库 / M 首；离线 X；未扫描 Y；读取失败 Z`。

**明确不做**

- 不做跨库自动清理/批量一键全部隔离；不做跨库移动文件；不做跨库状态库合并；
- 不自动为全部曲目计算全文件 hash 或声纹（复用缓存；按需核实作为可选项，见 D-09）；
- 不改变单库重复检测与去重口径（`core/deduper.py` 现有行为不动）；
- 不升级 schema（仍为 5；跨库数据全部只读、临时结果在内存）；
- 不做便携加密（v3.0）；不引入非 OpenAI 兼容协议（v3.0）。

### 2.2 现状与差距（v2.3.0 代码事实）

| 能力 | 现状 | 差距 |
|---|---|---|
| 跨库查歌 | `core.cockpit.query_across_libraries(q)` 只做 `LibraryDB.read_search` 关键词子串（歌名/歌手/专辑/文件名），每个库 50 条 | 无结构化/NL 查询；不覆盖质量/评分/DR/时长等过滤 |
| 自然语言查询 | `ai_advisor.apply_natural_query(items, filters)` 只作用于当前 `mw._results` 的 `STATUS_DONE` | 不能跨库；过滤逻辑绑定 `ResultItem` 对象，无法直接用于只读 DB 行 |
| 单库重复检测 | `core.deduper.find_duplicate_groups(items)` 只在当前扫描结果内分组 | 不跨库；没有跨库候选/证据分层；状态库 `tracks` 含 `metrics`/`content_hash`/`fingerprint` 可复用但无跨库读取接口 |
| 跨库动作 | 驾驶舱「打开所选」只切曲库；没有逐库处置入口 | v2.5 增加「切到所属库 + 复用隔离区确认流」 |

### 2.3 用户流程与交互设计

#### 2.3.1 跨库自然语言查询

1. 打开「曲库驾驶舱」→ 在「跨库查歌」区域输入自然语言或点「AI 语义筛选…」（与关键词查歌并列；模式 clear）。
2. 确认框展示：`将只把查询句与字段说明发送给 AI（不发送曲目数据）；随后在 N 个在线曲库的已扫描曲目中本地筛选。` + 预算信息（单次文本，估算 token 很少）。
3. 后台 `_AIWorker` 调模型得到 `{"filters": {...}, "explain": "..."}`（沿用 `parse_query_reply`）；随后**本地**在只读 DB 中过滤（不联网）。
4. 结果区：
   - 摘要：`「查询句」→ AI 理解：…；命中 X 首（已搜索 N 个在线库 / M 首；离线 A；未扫描 B；读取失败 C）`。
   - 表格列沿用 `曲库 / 歌名 / 歌手 / 专辑 / 格式 / 判定 / 路径`；可加 `评分` 列（仅展示，不改变关键词查歌列宽逻辑可接受）。
   - 双击/回车 → 复用 v2.4 `open_track_requested` 打开所在库并定位/详情。
5. AI 未配置/失败/超预算：不执行本地查询，给出可读提示；关键词查歌始终可用（完全离线）。

#### 2.3.2 跨库重复候选

1. 驾驶舱内点「跨库查重…」打开 `CrossDupDialog`（独立对话框，不改驾驶舱既有布局/API，降低回归面）。
2. 对话框顶部：范围说明（在线已扫描库数量/曲目数），按钮 `扫描候选`、`取消`；扫描在后台 `QThreadPool` 执行，关闭/取消发 Event。
3. 结果用树表展示：
   - 组行：`组名（如 歌名 - 歌手）` + 证据徽标（`内容哈希一致` / `内容签名一致` / `声纹相似 93%` / `仅同名（弱）`）+ 成员数。
   - 成员行：`曲库 · 文件名 · 格式/评分 · 证据 · 路径`。
   - 底部按钮：`打开所在库`、`查看详情`、`在该库移入隔离区…`（仅高置信成员启用）、`关闭`。
4. 弱同名候选默认不展示；勾选 `显示弱同名候选（仅参考）` 后才显示，且**禁止**从弱候选发起隔离动作。
5. 逐库隔离流（审查 R-12）：
   - 只允许对**非 stale、非 weak、高置信**成员发起；按 `library_root` 分组，逐库弹预览确认：`将把以下 N 个文件移入 <曲库名>/_待清除/；不删除，可在该库撤销；其他曲库不受影响。`
   - 执行前置检查（任一不满足即拒绝并说明，不动文件）：① 未在扫描（`mw._scan_manager.is_running or mw.scan._enumerating`）；② 目标库目录在线、库文件可写（写探测/只读打开检查，失败即拒绝，避免移了文件却无法写 journal/还原清单）；③ 每个 `rel_path` 经 `Path.resolve()` 后仍在目标 `library_root.resolve()` 内（拒绝 `..`/越界路径，防坏库数据引导移动库外文件）；④ 源文件仍存在且磁盘 size/mtime 与扫描记录一致（stale 则拒绝并提示重扫）。
   - 执行顺序：先记录 pending 请求并**退出/关闭 `CrossDupDialog`**，再在控制器中 `mw.set_folder(target_root)`（会清空当前结果，确认文案已提示）→ `_run_quarantine(paths)`（复用 `build_quarantine_plan` / `execute_move_plan` / 还原清单 / journal；`_run_quarantine` 依赖 `mw._current_folder`，因此必须在切库之后调用）→ 刷新结果表/标记/`_refresh_restore_enabled` 与日志。
   - 安全模式：不移动文件，提示「安全模式开启，跨库查重不执行移动」；不写入任何库。
   - 同一批不跨库混合执行；每个库各自一个 journal batch 和 restore map；撤销在该库主界面的「撤销上一批」或 v2.6 回执中心完成。

### 2.4 技术设计

#### 2.4.1 查询过滤器抽离（不改变单库查询语义）

- 新增 `core/query_filters.py`（Qt-free，纯函数）：
  - `normalize_item(item) -> dict`：从 `ResultItem` 提取统一字段（字段名与 `metric_fields` 对齐）。
  - `normalize_track_row(row, root, library, *, include_library_in_keyword=False) -> dict`：从只读 `tracks` 行与 `metrics` JSON 提取同一字段；`filepath` 必须用 `os.path.join(root, rel_path)` 或 `str(Path(root) / rel_path)` 生成**绝对路径**（与旧 haystack 一致）；坏 `metrics` 跳过（不猜）。
  - `matches(track: dict, filters: dict) -> bool`：与现 `apply_natural_query` 逐条对齐（keyword/title/artist/album/format/is_fake/min_score/max_score/dr_min/dr_max/cutoff_min/cutoff_max/duration_min/duration_max/upscale_only/missing_tags），必须锁定以下旧语义（审查 R-08）：
    - `keyword` haystack = `filename, stem, filepath(绝对), title, artist, album, fmt`；单库不追加库名，跨库时仅在 `include_library_in_keyword=True` 下追加 `library` 名称（作为跨库新增范围，不破坏单库等价测试）；
    - `format` 为空时从文件名后缀兜底（旧逻辑）；
    - `upscale_only` / `missing_tags` 只在值为真时过滤（`missing_tags` 条件为 title 或 artist 为空）；
    - `is_fake` 按布尔筛选；`dr` 取 `metrics["dr"]`；`cutoff` 取 `metrics["cutoffs"]["-60dB"]`；`duration` 取 `metrics["meta"]["duration"]`（缺字段不命中数值区间）；
    - `limit` 默认 100、范围 clamp 到 1..500；`apply_natural_query` 入口仍只处理 `STATUS_DONE`；`insufficient` 不新增过滤条件（保持旧行为）。
  - `apply_filters(tracks, filters, limit=None) -> (hits, truncated)`：跨库时按在线库登记顺序过滤并累计，到上限停止并置 `truncated=True`；`limit` 参数只在显式传入时覆盖 filters 内的 limit；单库调用 `apply_natural_query` 时保持默认上限与截断表现。
- `core/ai_advisor.apply_natural_query(items, filters)` 改为调用 `query_filters`，保证现有测试全绿（行为等价，`STATUS_DONE` 过滤仍在入口做）。
- 字段来源：`tracks` 列 `is_fake/score/metrics`；`metrics` 内 `meta`（title/artist/album/duration/format/sample_rate/bit_depth）、`cutoffs["-60dB"]`、`dr`、`upscale_hint`、`insufficient`、`correlation`；`rel_path` 的 stem 与文件名；不额外写库。

#### 2.4.2 只读跨库数据接口

- `core/library_db.py` 新方法（SQL 只写在 `library_db.py`；全部走 `_connect_readonly`，不建目录、不迁移、不写库）：
  - `LibraryDB.read_tracks_for_query(root, limit=None) -> list[dict]`：只取查询所需列 `rel_path, is_fake, score, metrics`；不读 `spectrum/fingerprint/content_hash` 大字段；坏 JSON 行跳过并计数。
  - `LibraryDB.read_tracks_for_cross_dup(root) -> list[dict]`：取 `rel_path, size, mtime, is_fake, score, quick_hash, metrics, content_hash, hash_algo, hash_size, hash_mtime, fingerprint, fp_size, fp_mtime, fp_version`；**不读 `spectrum`**；供跨库查重校验缓存证据（见 2.4.3）。
  - 两方法都返回普通 dict 列表（不返回 `sqlite3.Row` 游标，避免连接关闭后悬空）；不存在的库返回空列表，损坏由上层 `read_health`/异常分类为 errors。
- 复用既有 `read_health`；删除/损坏/离线不抛异常，由上层分类。
- `core/cockpit.py` 新函数：
  - `list_query_targets(registry_path=None, extra_roots=None) -> (online, offline, unscanned, errors)`：按注册表 + 额外当前目录去重；`online` 同时要求目录存在且 `read_health().ok and has_db`；`unscanned` 目录存在但无 DB；`errors` 读取失败；`offline` 目录不存在。
  - `query_across_libraries_filtered(filters, registry_path=None, extra_roots=None) -> dict`：返回 `{filters, results, searched, offline, unscanned, errors, truncated}`；只读、无写操作。
- AI 翻译缓存：沿用 `query_cache_key(query)` 与当前库 `ai_cache`（如果当前目录有可用状态库）；若当前无状态库，则本次不缓存（不新建库）。**只缓存 filters/explain，不缓存逐首结果**，因此曲库变化后不需要失效结果。
- 线程：AI 请求在 `_AIWorker`；本地跨库过滤在单独的 `_CrossQueryWorker`（QThreadPool，只读连接在自己的线程内打开）；结果信号回主线程填表/日志；取消用 `threading.Event`。写库（仅缓存 filters）在主线程。

#### 2.4.3 跨库重复候选核心

- 新增 `core/cross_dupes.py`（Qt-free，纯读）：
  - 输入：`targets: list[{root, name}]`（在线可读库）；每个库通过只读连接 `read_tracks_for_cross_dup` 读缓存摘要；不修改任何库、不读 `spectrum`。
  - **证据有效性与新鲜度（审查 R-10）**：所有缓存证据必须校验版本/大小/mtime，不满足则不产出该证据；结果 UI 标注「基于上次扫描缓存」。
    - `hash`：两侧 `content_hash` 非空且相等；`hash_algo == manifest.HASH_ALGO`（当前 `"blake2b"`）；`hash_size == tracks.size`；`hash_mtime` 与 `tracks.mtime` 一致（容差 1e-6）。任一不满足不产 `hash` 证据。
    - `signature`：两侧 `metrics` 通过 `deduper._signature_valid` 等价保护（缺指标/退化不比较）；沿用 `deduper._same_signature` 常量：`duration ±0.3s`、`dr ±0.2`、`correlation ±0.01`、`cutoff -60dB ±50Hz`；**不要求同格式/同样大小**（不同编码正是签名要召回的）。UI 文案「内容签名一致（基于上次扫描）」。
    - `fingerprint`：`fp_version == fingerprint.FINGERPRINT_VERSION`、`fp_size == tracks.size`、`fp_mtime` 与 `tracks.mtime` 一致、`fingerprint` 非空；两侧均满足后 `pair_distance(...) <= MATCH_DISTANCE (0.30)` → 「声纹相似 N%（基于上次扫描缓存）」。**不新采集指纹**。
    - 新鲜度兜底：扫描候选前对涉及的曲目做一次 `os.stat`（或分组展示前按需校验）；磁盘 `size/mtime` 与 `tracks` 不一致 → 该成员 `stale=True`，不进入可处置高置信组（或整组降级到 `stale` 区并提示「文件已变化，请先重新扫描」），宁可不处置。
  - 候选生成（分块，避免 O(n²) 全量）：
    - 只比较**不同 `library_root`** 的成员；同库重复交给单库流程。
    - `hash`：按 `(hash_algo, content_hash)` 精确分桶（O(n)）→ 同桶跨库对产 `hash` 证据。
    - `signature`：**不得用 `size + quick_hash` 预筛**（不同码率/编码大小不同，会漏掉签名一致；审查 R-09）。沿用 `deduper` 的方式：按 `duration` 排序并维护 `±0.3s` 滑动窗口，只对窗口内跨库对做 `_same_signature` 比较；跳过同库对；设 `CROSS_SIG_PAIR_MAX` 候选对上限/时间预算并检查 `cancel_check`，超限置 `meta.partial=True`（不静默当完整结果）。
    - `fingerprint`：仅对通过版本/新鲜度校验的缓存指纹运行；复用 `fingerprint.candidate_pairs(fps, shards=8)`，但**先检查指纹缓存条数**：默认上限 `CROSS_FP_MAX = 10000`（常量可调），超过则跳过全量声纹比对并在 `meta.fp_skipped_reason` 说明（避免 3 库 × 1 万首时内存/耗时失控）；未超过时 `pair_distance` 仅对跨库对计算，支持进度与取消。
    - `weak_name`：按规范化 `title|artist`（缺标签用去质量后缀 stem，排除泛化名；可复用 `deduper._is_generic_stem` 等价规则）分桶，时长差 ≤ 5s 作为弱预筛 → 仅产出 `weak_name` 弱候选（默认不展示、不可处置、不进高置信并查集）。
  - 分组：用并查集把**跨库**高置信边（hash/signature/fingerprint）合并为 `CrossDupGroup`（组内 ≥2 个库；同库对不参与）；同一对多证据并存时 `members[].evidence` 记录证据标签；弱候选独立成组、`weak=True`。组数上限 200，超出置 `meta.truncated=True`。
  - 数据结构：
    ```python
    @dataclass
    class CrossDupMember:
        library_root: str; library: str; rel_path: str
        filename: str; format: str; size: int; mtime: float; score: float
        is_fake: bool; evidence: list[str]; stale: bool = False; detail_ref: dict = field(default_factory=dict)
    @dataclass
    class CrossDupGroup:
        label: str; members: list[CrossDupMember]
        evidence: list[str]  # 如 ["signature", "fingerprint:0.93"]
        weak: bool = False
    ```
  - 输出 `(groups, meta)`；`meta` 含 `libraries/tracks scanned`、`offline/errors/unscanned`、`candidate_pairs`、`fp_used`、`fp_skipped_reason`、`partial`、`truncated`、`elapsed_ms`、`cache_note`（「证据基于上次扫描缓存」）；用于 UI 摘要与性能验收，不写库。
- 跨库查重的「按需核实」（可选，D-09 拍板）：选中候选后可后台计算全文件 blake2b（复用 `manifest.py` 的 hash 逻辑与 `tracks` 缓存字段），写回**各自库**的 `content_hash` 四列（主线程写库）；不在扫描阶段自动全量计算。v2.5 最小实现只做缓存复用，不做按需核实，将其记为后续小批；设计保留接口 `verify_pair_hashes()`；核实前同样校验磁盘 size/mtime 与 tracks 一致，变更则要求重扫。

#### 2.4.4 逐库处置与边界

- `CrossDupDialog` 只发信号，不写文件；控制器 `on_cross_dup_quarantine(members: list[dict])`：
  1. 按 `library_root` 分组，只接受非弱、非 stale、高置信成员；校验 `rel_path` 解析后位于该库根内；
  2. 对当前库之外的目标先记录请求；**等 `CrossDupDialog.exec()`/模态返回关闭后**，执行 `set_folder(target_root)`；该动作会清空当前结果表，确认框已提示；
  3. `set_folder` 后通过 `_open_library()` 打开目标库并确认状态库可写；不可写则拒绝并提示，**不移动文件**（避免移动后无 journal/还原清单、无法撤销）；不新建空库来记账；
  4. 未在扫描时再调用既有 `_run_quarantine(paths)`；复用 `_begin/execute_move_plan/record_restore_map/_record/_end`、`_refresh_restore_enabled`，还原清单与 journal 只写目标库；
  5. 若某文件在磁盘已变化或不存在：stale/跳过并如实显示；`build_quarantine_plan` 跳过冲突项；不造新路径、不覆盖。
- 证据层级与按钮状态：`weak` 成员禁用隔离按钮；`stale` 成员禁用并显示「文件已变化，请重新扫描」；`fingerprint` 候选可处置但确认框显示「基于上次扫描的声纹相似度 N%」；`hash`/`signature` 正常可处置。
- 不提供「跨库一键全部隔离」；同一批不跨库混合执行；每个库独立 batch 与 restore map。
- 结果不持久化：关闭对话框即丢；不写跨库缓存文件，不合并 DB。可考虑把「打开所在库」与「在该库移入隔离区」分开：前者只切库/定位，后者才走隔离确认。

#### 2.4.5 验收标准（可执行）

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常（新增入口登记）。
2. 新增 `tests/test_cross_query.py`：
   - `query_filters` 与 `apply_natural_query` 对同一组 `ResultItem` 输出逐项一致（旧行为不变）；专项覆盖边界：keyword 命中的是绝对 `filepath` 子串、`format` 为空时由后缀兜底、`upscale_only`/`missing_tags` 为 `False` 时不过滤、`limit` 默认 100/上限 500、非 `STATUS_DONE` 不进入单库结果；
   - 跨库 NL 过滤 2 个临时曲库（1 在线、1 未扫描、1 离线、1 坏库）：命中/摘要/truncated 正确，**`unscanned` 与 `searched` 分开统计**；只读检查（库文件 mtime/字节不变、不创建新库）；跨库 keyword 可命中库名（单库等价不受影响）；
   - 发送给模型的消息只包含查询句与 schema（mock chat 断言不含曲目名/路径）；本地过滤在 worker 线程执行、取消事件生效、结果回主线程才填表。
3. 新增 `tests/test_cross_dupes.py`：
   - hash 一致、signature 一致、缓存声纹相似分别命中且证据标签正确；**signature 证据不依赖同 size/quick_hash**（构造不同 size 同签名样本必须命中）；同名不同内容不进高置信；同库对不出现；弱候选 `weak=True`；
   - 证据有效性：`fp_version` 不匹配、`fp_size/hash_size` 与 `size` 不符、`hash_algo` 不符、`mtime` 不一致的缓存不产生对应证据；磁盘 size/mtime 变化使成员 `stale=True`、被禁用处置；
   - 只读：所有临时库文件不变、不创建 `.soniccheck`；离线/坏库记录在 meta；指纹缓存条数超过上限时 `fp_skipped_reason` 有值且查询仍完成；`cancel_check` 提前取消能尽快返回 `partial=True`；同库对不比较、结果按上限 `truncated=True`；
   - 隔离动作（若拍板允许）：只移动目标库文件到该库 `_待清除/`，另一库文件不变；journal/batch 只在目标库 DB；弱候选/stale 候选/越界 `rel_path`/状态库不可写全部拒绝且不改文件；隔离后目标库可撤销。
4. UI 冒烟：驾驶舱→AI 语义筛选→结果激活；驾驶舱→跨库查重→扫描→切库隔离→该库「撤销上一批」可回滚。
5. 版本发布说明列明：只读查询范围、证据分层、哪些动作需逐库确认；schema 仍为 5；未自动计算全量 hash/声纹。

### 2.5 分步实施计划

| 批次 | 内容 | 交付物 |
|---|---|---|
| **v2.5-0** | 任务书与 D-06～D-09 拍板登记 | 任务书 |
| **v2.5-1** | `core/query_filters.py` 抽离 + 等价/边界测试；`ai_advisor.apply_natural_query` 委托 | 独立 commit |
| **v2.5-2** | `LibraryDB.read_tracks_for_query`/`read_tracks_for_cross_dup`、`cockpit` 目标分类（`unscanned` 独立）与 `query_across_libraries_filtered`、单测 | 独立 commit |
| **v2.5-3** | 驾驶舱 AI 语义筛选按钮/独立 `_CrossQueryWorker`/取消/结果展示/错误与空态；测试 | 独立 commit |
| **v2.5-4** | `core/cross_dupes.py` 只读候选、证据版本校验、分桶/窗口/指纹上限与取消 + 测试 | 独立 commit |
| **v2.5-5** | `CrossDupDialog` + 逐库隔离接线（含 stale/越界/可写/模态时序校验）+ 巡检登记 + UI 测试 | 独立 commit |
| **v2.5-6** | 收尾：版本号、设计文档（新增 `CROSS_LIBRARY.md` 或并入 `MULTI_LIBRARY.md`）、发布说明草稿、全量门禁 | 收尾 commit |

> 验收建议拆两段：M1 = v2.5-1～3（跨库自然语言查询）可先单独演示/交付；M2 = v2.5-4～5（跨库查重只读发现 + 逐库处置）若时间/稳定性不足，可单独评估是否作为 2.5.1 发布，避免拖住 M1。

### 2.6 风险与回退

- **跨库只读变成误写**：所有新增 DB 访问只走 `_connect_readonly` / 现有 `read_*`；测试断言库文件字节不变、mtime 不变；worker 只读连接不写。
- **缓存证据过期**：`tracks` 中 hash/指纹字段可能来自上次扫描或已被标签写回单独失效；严格校验 `hash_algo/hash_size/hash_mtime`、`fp_version/fp_size/fp_mtime`，磁盘 stat 与 tracks 不一致标 stale 并禁用处置；UI 明示「基于上次扫描缓存」。
- **性能与误报导致错删**：`metrics` JSON 解析、签名滑动窗口、声纹 `candidate_pairs`（3 库 × 1 万首可能超出内存预算）都要有上限、进度与取消；跨库候选仅作发现，弱/stale 禁止处置，高置信也要预览确认；隔离走既有一库一批的可撤销路径。宁漏勿错。
- **性能验收口径**：跨库 NL 查询 3 库 × 10k 夹具目标 ≤5s；跨库查重（不含全量声纹/全量 hash）目标 ≤10s；声纹全量比对默认受 `CROSS_FP_MAX` 限制且不纳入硬指标。均在开发机实测记录，不把「30k 首全功能 <10s」当无条件承诺；不达标可调整上限/分块，不改 schema。
- **切库清空当前结果**：逐库处置会清空主窗口当前结果（既有行为）；确认框明确提示，并在日志记录。
- **回退**：v2.5 全是新增对话框/入口与只读查询，可按 commit revert；不升 schema，回退到 v2.4 不影响现有库。

---

## 3. v2.6.0 回执版：统一决策账本与回执中心

### 3.1 目标与非目标

**目标（结果）**

1. 所有**人工决定**（待处理队列保留/忽略、AI 重复组建议采用/忽略/撤销）与**文件操作**都能在同一个「整理记录 / 回执中心」里按批次查看。
2. 每次决定/操作都有**可回看的回执**（做了什么、何时、哪个库、成功/跳过/失败、是否可撤销）；可导出 Markdown / CSV / HTML 回执。
3. 撤销不再只有「最近一批」：可选任意仍有可撤销条目的批次/条目，预览冲突与跳过原因；撤销后写反向回执，保持 append-only 审计链。
4. 新增 `decision_log` 表（`SCHEMA_VERSION = 6`），把 v2.4 存在 `ai_cache` 的重复组决策迁入正式账本；修正「清 AI 缓存可能影响决策」的临时设计。

**明确不做**

- 不做多步「整理任务单/自动化流水线」（v3.x 方向；v2.6 只做回执与撤销）；
- 不做跨库统一任务队列/自动执行；不做 AI 自动批复或自动撤销；
- 不改变任何文件操作计划/预览/确认/隔离区语义，不真删除、不覆盖；
- 不触碰 analyzer / ENGINE_VERSION；不改 `tracks` 表结构；`journal` 表结构不变（新增的是并列的 `decision_log` 表）。

### 3.2 现状与差距（v2.3.0 + v2.4 设计事实）

| 位置 | 现状 | 差距 |
|---|---|---|
| `marks` | 只存当前 `status/decided_at`；无历史、无撤销 | 决定不可回溯；误点「忽略」无法恢复之前状态 |
| `ai_cache` | v2.4 暂存 `dupkeep_decision:*`；`clear_ai_cache` 需特判保护 | 语义混杂、无统一审计、无批次概念 |
| `journal` / `batches` | 文件操作 append-only，可按批撤销；`change_report` 导出 | 只覆盖文件操作；不支持决定类条目；无统一 UI |
| `last_undoable_batch` | 只能撤销最近一个可逆批次 | 不能选任意历史批次；无预览总览 |
| 界面 | 日志面板文本 + 零散 QMessageBox | 没有「整理记录」窗口；无法按库/类型筛选或导出统一回执 |

### 3.3 用户流程与交互设计

#### 3.3.1 回执自动记录（无新增弹窗）

- **标记决定**：`MarksDialog` 返回 `keep/ignored` 后，控制器开一个 `decide` 批次（**不触发全库备份**，见下）并调用 `LibraryDB` 的组合方法 `apply_mark_decisions_with_log(batch_id, mark_ids, status)`：在**单连接单事务**内读取旧 status/decided_at、写入 `decision_log`（每条：mark id、rel_path、before/after status 等）、更新 `marks.status/decided_at`；任何一步失败整批回滚。批摘要「待处理队列：保留 N 条 / 忽略 M 条」。**不能**先循环调用 `record_decision`/`set_mark_status`（各自提交），再由控制器「保证同事务」（审查 R-02）；`core/decisions.py` 只负责生成批次/摘要与上层调用，SQL 在 `LibraryDB`。
- **批次备份开关（审查 R-01）**：`LibraryDB.begin_batch(kind, summary="", backup=True)` 新增显式 `backup` 参数；`decide` 批次传 `backup=False`（纯状态决策不复制整库），文件操作类批次保持默认 `backup=True`。`begin_batch` 的 `backup()` 调用与 `.bak` 行为测试锁定：文件操作仍备份，`decide` 不产生新备份文件/不改变 `.bak` mtime。
- **AI 重复组建议**：采用/忽略/撤销各开一个 `backup=False` 的 `decide` 批次，写 `decision_log`（`subject=group_key`，`before_json` 含原 `decision/override_keep_rel` 与该组 marks 快照，`after_json` 含新状态与摘要），同批次内通过 `LibraryDB` 单事务组合方法更新 override 与 marks；`dupkeep_decisions` 改为从 `decision_log` 读有效 override（见 §3.4）。
- **文件操作**：改名 / 标签改名 / 写标签 / 目录归整 / 隔离 / 还原 / 歌单 / 解锁 / 撤销 等继续写 journal + batches，行为不变；回执中心读 `batches` + `journal` + `decision_log`。
- **失败与跳过**：全部如实入账（`ok=0` / skipped 原因）；标记批量操作整批事务，失败则整批回滚并报错，不留半状态（不逐条半成功）。

#### 3.3.2 回执中心界面

- 入口：主窗口工具栏/菜单新增「整理记录…」（可放「整理 ▾」或日志面板右上角），打开 `ReceiptCenterDialog`（非模态或模态均可，建议模态 1100×680，复用主窗口）。
- 主表（按批次聚合，倒序）：
  - 列：`时间 / 批次号 / 类型 / 摘要 / 成功 / 跳过或失败 / 可撤销 / 状态`。
  - 类型：标签 / 去重 / 隔离 / 标签写回 / 目录归整 / 歌单 / 解锁 / 撤销 / 人工决定（`decide`）。
  - 筛选：按类型、按时间范围（近 7 天/30 天/全部）、按是否可撤销。**不设「按曲库」筛选**：现有 `batches` 无 library 列，回执中心只展示**当前打开曲库**的 DB 记录（窗口标题/页眉固定显示当前库名与根路径，避免暗示跨库合并）；跨库查看用驾驶舱切库。
- 选中批次 → 下方明细表：
  - 列：`序号 / 动作 / 对象（文件或决定）/ 结果 / 原因或跳过说明 / 是否已撤销`。
  - 文件条目来自 `journal`；决定条目来自 `decision_log`（含 before→after 摘要）。
- 底部按钮：`撤销所选…`（勾选了明细条目则撤销条目；未勾选则撤销整批）、`导出回执…`（`.md/.csv/.html`，复用扩展后的 `change_report`/`export_receipt`）、`刷新`、`关闭`。明细表首列提供勾选框（仅可撤销条目可勾选）。
- **撤销预览**（复用现有确认纪律）：
  - 展示将撤销的条目数、已跳过条目及原因（文件不在/原位置占用/原条已撤销/状态已变等），确认后执行。
  - 只允许撤销仍有可撤销条目的批次；已完全撤销的批次按钮禁用；支持「撤销的撤销 = 重做」（与 journal/decision_log 语义一致）。
  - 若被撤销批次之后还有更新的批次：提示「撤销不会自动回滚后续批次；将逐条按当前状态校验，冲突项跳过」，不跨批次自动连锁。
  - 撤销 `restore` 批次（无论整批还是条目级）时，只把本次实际成功撤销的条目补回还原清单，并刷新「还原清除」按钮状态。

### 3.4 技术设计

#### 3.4.1 Schema 6：`decision_log` 表

```sql
CREATE TABLE IF NOT EXISTS decision_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id    INTEGER NOT NULL DEFAULT 0,
    ts          TEXT    NOT NULL,
    kind        TEXT    NOT NULL,   -- mark_keep/mark_ignore/mark_pending/ai_dupkeep_adopt/ai_dupkeep_ignore/undo/redo
    subject     TEXT    NOT NULL,   -- 决定对象：mark id 或 group_key
    rel_path    TEXT    NOT NULL DEFAULT '',
    before_json TEXT    NOT NULL DEFAULT '{}',
    after_json  TEXT    NOT NULL DEFAULT '{}',
    undone      INTEGER NOT NULL DEFAULT 0,
    undo_of     INTEGER NOT NULL DEFAULT 0,
    note        TEXT    NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_decisions_batch ON decision_log(batch_id);
CREATE INDEX IF NOT EXISTS idx_decisions_subject ON decision_log(subject);
```

- `SCHEMA_VERSION = 6`；`_SCHEMA` 增加该表（`CREATE TABLE IF NOT EXISTS` + 索引）；`_migrate` 增加 5→6 分支（也在迁移函数内 `CREATE TABLE IF NOT EXISTS` 兜底，防 `_SCHEMA` 先执行但库只读/部分失败）：
  - **迁移前强制备份（审查 R-04）**：在 `LibraryDB` 打开并确认需从 5 升到 6 时，先调用 `backup()`（WAL checkpoint 后复制到 `.bak`），成功后再迁移；备份失败则中止迁移并报错，不建新表/不改 version。迁移本身在单事务内完成，失败回滚并保留 `.bak`；不得让不完整迁移流入 `_quarantine_and_rebuild`。
  - **旧决策迁移**：只处理 `ai_cache(kind='dupkeep_decision')`。读 payload（v2 或 v1）：`decision=adopted` → `kind='ai_dupkeep_adopt'`，`decision=ignored` → `kind='ai_dupkeep_ignore'`；`subject=group_key`；`after_json` 存 `{decision, override_keep_rel, keep_filename, ...}`；`before_json` 取 `history[-1]`（v1 取 `previous`）或 `{}`；v2 的 `marks_snapshot` 放入 `before_json.marks_snapshot` 供撤销恢复；`batch_id` 新建一个 `backup=False` 的 `decide` 批次（`started=decided_at` 或 `now`、`finished=now`、`summary='迁移 v2.4 重复组建议决策'`）；迁移后删除旧 `ai_cache` 决策键。payload 损坏/未知 decision → 不迁，保留原 key 并写日志，不阻塞打开。
  - 迁移幂等：重复打开不重复迁移；测试手写 v5 旧库（v2 与 v1 payload、损坏 payload）验证；验证迁移前存在 `.bak` 且可恢复。
- 保留 `ai_cache` 其他 kind（verdict/naming/brief/query/dupkeep 建议缓存）不变；`clear_ai_cache()` 恢复为清空全部 `ai_cache`（决策不再放这里）。
- `batches.kind` 新取值 `decide`；`change_report.BATCH_KIND_LABELS` 增加「人工决定」，`batch_stats`/`_detail_rows` 不能只读 journal（见 3.4.3）；不改 `batches` 列。
- `journal` 不变（不混入决定类条目）；回执层合并两种来源。**条目级撤销需要给 `journal` 增加可选过滤参数/API**（见 3.4.3），不改变既有整批撤销行为。

#### 3.4.2 新增 `core/decisions.py`（Qt-free）

| 函数 | 作用 |
|---|---|
| `record_decision(db, batch_id, kind, subject, rel_path='', before=None, after=None, note='') -> int` | 低层追加一条决定回执（只写 `decision_log`）；**不得**被上层循环调用拼「事务」 |
| `decision_entries(db, batch_id=None, subject=None) -> list[dict]` | 读回执（含 undone/undo_of） |
| `effective_dupkeep_override(db, group_key) -> str` | 查该组最新未撤销（`undone=0`）的 `ai_dupkeep_adopt`，返回 `after_json.override_keep_rel`；没有返回空串（`ai_dupkeep_ignore` 不改变 override；回退后自动暴露上一条 adopt） |
| `list_active_decisions(db, subject) -> list[dict]` | 该对象仍有效（未撤销）的决定，用于状态校验/迁移/审计 |
| `undo_decision_entry(db, undo_batch_id, entry_id) -> (ok, err)` | 校验当前状态与 `after_json` 一致 → 写反向 `undo` 行并把原行 `undone=1`；不一致跳过并说明。**撤销落库 + 对应 marks 恢复必须在 `LibraryDB` 的单事务组合方法内完成**（如 `restore_decision_with_marks`），不能分两次提交 |
| `redo_decision_entry(...)` | 撤销 `undo` 行 = 重做（写入新的反向记录，保持 append-only）；同样单事务 |
| `apply_mark_decisions_with_log(db, batch_id, mark_ids, status)` | `LibraryDB` 组合方法：读旧 status/decided_at → 写 `decision_log` → 更新 `marks`，单连接单事务；返回每条序号/影响数，供回执展示 |

- `core/decisions.py` 改为：
  - `load_overrides` 调 `effective_dupkeep_override`（v2.6 起不再读 `ai_cache` 决策键）；
  - `adopt_suggestion` / `ignore_suggestion` / `undo_suggestion` 开/使用 `backup=False` 的 `decide` 批次并写 `decision_log`；采用前把「旧 override + 该组完整 marks 快照」放 `before_json`，新 override/摘要放 `after_json`；忽略只记录决策前后与 `override_keep_rel`（不改 marks）；撤销采用时用 `before_json.marks_snapshot` 恢复原标记（无快照的 v1 迁移记录拒绝自动撤销并说明，不凭猜重建）；
  - 撤销采用 = `undo_decision_entry` + 恢复 `before_json.marks_snapshot` + 写反向记录；若组已变化/当前 override 或标记状态已被后续操作改变 → 跳过并说明；撤销后刷新结果表/标记/`_refresh_restore_enabled`（不涉及文件但 UI 要刷新）。
- 写库只在主线程；所有 SQL 封装在 `LibraryDB`（`append_decision`, `mark_decision_undone`, `list_decisions`, `get_decision`, `restore_marks_snapshot`, `apply_mark_decisions_with_log`, `apply_dupkeep_undo` 等）；`core/decisions.py` / `core/receipts.py` 不手写 SQL。

#### 3.4.3 回执聚合与撤销（`core/receipts.py`，新增，Qt-free）

- 数据结构：
  ```python
  @dataclass
  class ReceiptEntry:
      source: str          # "journal" | "decision"
      entry_id: int
      action: str          # journal action 或 decision kind
      label: str           # 中文标签
      target: str          # 文件路径（journal）或 subject/rel_path（decision）
      ok: bool
      reversible: bool
      undone: bool
      reason: str          # reason / note / error
      details: dict
  @dataclass
  class ReceiptBatch:
      batch_id: int; kind: str; started: str; finished: str
      summary: str; entries: list[ReceiptEntry]
      undoable_count: int; undone_count: int
  ```
- 函数：
  - `list_receipt_batches(db, limit=100, kind=None, undoable_only=False) -> list[ReceiptBatch]`：读 `batches`，对每个批次分别取 `journal` 与 `decision_log`，**自行聚合**成功/失败/可撤销/已撤销计数；空批次（无记录）照常展示并标注。不能只依赖 `change_report.batch_stats`（现有实现只读 journal，审查 R-12）。
  - `receipt_detail(db, batch_id) -> ReceiptBatch`。
  - `build_receipt_undo_plan(db, batch_id, entry_ids=None) -> (journal_plan, decision_plan, skipped)`：`entry_ids` 为空表示整批；每项 ReceiptEntry 带 `(source, entry_id)`，据此把 ID 分成 journal 集与 decision 集。journal 部分调用**扩展后的** `journal.build_undo_plan(db, batch_id, entry_ids=...)`；decision 部分逐条校验当前状态（mark status / 最新有效 adopt 的 override / 忽略记录是否最新）并生成计划；合并 skipped 与原因。
  - **`journal` 条目级 API（审查 R-13）**：为 `core/journal.py` 的 `build_undo_plan(db, batch_id, entry_ids=None)` 与 `execute_undo(db, batch_id, undo_batch_id, entry_ids=None)` 增加可选 `entry_ids` 过滤（只对选中的、仍可撤销的原条目生成/执行反向操作）；为空时行为与现在整批完全一致；现有 `test_journal_undo.py` 锁定整批行为不变。`undoable_entries` 可在 `LibraryDB` 增加可选过滤或在 Python 层筛选（SQL 仅 `library_db`）。
  - `execute_receipt_undo(db, batch_id, entry_ids=None) -> (ok, fail, skipped, undo_batch_id)`：新建 `undo` 批次（其中 `journal_plan` 非空时 `begin_batch("undo")` 备份；纯决定撤销用 `backup=False`）；journal 部分调用 `execute_undo(..., entry_ids=...)`；decision 部分调用单事务 `undo_decision_entry` / `apply_dupkeep_undo`；`undo` 行 `undo_of` 指向原条，保留「撤销的撤销=重做」。
  - **撤销副作用统一收口（审查 R-13）**：把现有 `on_undo_batch` 中「原批次 kind=='restore' 时，把本次成功撤销的条目补回还原清单 `record_restore_map(...)`」的逻辑抽成控制器共享函数（如 `_finish_undo_side_effects(db, original_batch, undo_batch_id)`），`on_undo_batch` 与 `execute_receipt_undo` 都调用；随后刷新 `_refresh_restore_enabled()`、结果表/标记、对话框数据。条目级撤销同样只把实际成功撤销的条目补回（从 undo batch 的 journal 行取 `ok` 且 `undo_of` 属于选中集，避免误补未选条目）。该逻辑不放进 `core/receipts.py`（core 不依赖 Qt/主窗口）。
  - `export_receipt(db, batch_id, out_path)`：`.md/.csv/.html`，不覆盖已有文件（`change_report` 的 `unique_path` 语义）；内容含批次摘要、文件条目、决定条目、失败/跳过/已撤销状态；CSV 继续走 `_esc_formula` 防公式注入。
- `core/change_report.py`：`BATCH_KIND_LABELS` 加 `"decide": "人工决定"`；`batch_stats` 与 `_detail_rows` 除 journal 外也读 `decision_log`（否则旧「导出变更报告」对 `decide` 批次显示为空）；`export_batch_report` 仍返回 `(rows, 实际路径)` 并自动防重名；若不想把决定明细混入旧文件报告，回执导出走 `core/receipts.export_receipt`，但 `batch_stats` 的计数必须把决定算入，测试锁定。

#### 3.4.4 UI 与控制器

- `widgets/receipt_center_dialog.py`（新增，纯视图）：
  - 主表、明细表、筛选、按钮；明细表支持勾选可撤销条目（不勾选 = 整批）；信号 `undo_requested(int batch_id, list entry_ids)`（空列表表示整批）、`export_requested(int batch_id, str path)`、`refresh_requested()`；方法 `set_batches(list)`、`set_detail(batch)`。
  - 窗口标题/页眉显示当前库名与根路径；不提供跨库数据混合视图。
- `app_controllers.FileOpsController`：
  - `on_receipts()` 打开对话框、接线（刷新/撤销/导出）；撤销前先调 `build_receipt_undo_plan` 展示跳过项与数量，确认后调 `execute_receipt_undo`，再走共享 `_finish_undo_side_effects`；
  - `on_marks` 改为开 `backup=False` 的 `decide` 批次并调用 `apply_mark_decisions_with_log` 单事务写回执+更新 marks；`decide_marks` 保留为底层兼容但不直接承担回执写入；
  - `on_undo_batch` 保留为主窗口「撤销上一批」，内部走共享撤销/副作用 helper（保留 restore 批次补回还原清单），可复用 `execute_receipt_undo` 逻辑；
  - `_ai_dupkeep` 的采用/忽略/撤销走 v2.6 `decisions`/`dupkeep_decisions` 接口，写 `decide` 批次与账本，取消走 v2.4 `ai_cache` 决策键。
- `main_window.py`：菜单/工具栏入口「整理记录…」；巡检登记 `on_receipts`；涉及导出文件选择框在巡检中 monkeypatch；新增的 `ReceiptCenterDialog`/`on_receipts` 按既有规则登记 `dev/audit_slots_dynamic.py` 与 `tests/test_slot_refs.py`。
- 无需新增线程：回执读取是本地 SQLite 小查询；导出走主线程（数据量小）或按现有 change_report 逻辑。

#### 3.4.5 边界与失败模式

| 情况 | 行为 |
|---|---|
| 旧 v5 库首次用 v2.6 打开 | 先 `backup()` 生成 `.bak` 成功后再迁移到 schema 6（单事务）；备份失败或迁移失败中止并报错、不更新 version；不把不完整迁移交给 `_quarantine_and_rebuild` |
| 旧版程序打开 schema 6 库 | 既有规则：`open()` 版本高 → `DatabaseError` → `_quarantine_and_rebuild()` 把 db/-wal/-shm 改名 `.corrupt-<ts>` 后建空库；原数据在改名目录但**状态/决策静默消失**。发布说明与迁移提示必须显著警告；建议升级后不要用旧版打开同一曲库，若误开可从 `.corrupt-*` 恢复备份 |
| v2.4 临时决策键迁移 | v2 payload 迁入 `decision_log`（当前状态为最新条目，`history[-1]` 进 `before_json`，`marks_snapshot` 保留）；v1 payload 仅当前状态，无快照则之后拒绝自动撤销采用；迁完删除旧 `ai_cache` 键；损坏 payload 不迁并记日志，不阻塞打开 |
| `decide` 批次备份 | `begin_batch("decide", backup=False)`：不复制整库；文件操作批次仍默认 `backup=True` |
| 撤销批次含文件 + 决定（理论不会混批） | 两者分别计划；冲突跳过；不互相阻塞 |
| 决定被后续操作改变（如用户又改了保留项） | 撤销校验 `after_json` 与当前状态不符 → 跳过并说明，不覆盖新状态 |
| 文件在撤销前被移动/占用 | 复用既有跳过规则，不覆盖不删除 |
| 批次未收尾（`finished` 为空） | 展示标「未收尾」；只对 `ok` 且可逆条目生成计划；不自动清理 |
| 导出路径已存在 | 自动加 `(n)` 序号，不覆盖；返回实际路径 |
| 状态库只读 | 打开回执中心只读展示可用；撤销/导出不写库（导出只写外部文件可选） |

#### 3.4.6 验收标准（可执行）

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常。
2. 新增 `tests/test_receipts.py`：
   - v5→v6 迁移：迁移前存在 `.bak`；含 v2.4 v2/v1 决策键与损坏 payload 的迁移、幂等；`SCHEMA_VERSION == 6`；`backup` 失败时不迁移/不改 version；迁移事务失败回滚。
   - `decide` 批次 `backup=False` 不改变 `.bak`；文件批次仍备份（测试锁定 R-01）。
   - `decision_log` append-only；撤销/重做链正确；状态被后续改变时跳过；`effective_dupkeep_override` 在 adopt A→adopt B→undo B 后回到 A，ignore 不改 override；撤销采用按快照恢复 marks。
   - 条目级撤销：仅选中条目执行/标记 undone，未选中条目不动；`restore` 批次条目级撤销只把本次成功撤销的条目补回 `restore_map`（整批行为保持旧测试）。
   - `list_receipt_batches` 合并 journal + decision 条目；筛选、可撤销计数正确；`change_report.BATCH_KIND_LABELS` 含 `decide` 且 `batch_stats` 计入 decision 条目。
   - 导出 `.md/.csv/.html` 不覆盖且实际路径返回；CSV 防公式注入沿用 `change_report`。
3. 修改 `tests/test_marks.py` / `test_dupkeep_decisions.py`：标记决定生成回执且 marks 更新与账本同事务（注入失败整批回滚）；撤销可恢复旧 status/decided_at；AI 采用/忽略走账本；`clear_ai_cache` 不再误删决策（因为已迁走）。
4. UI 冒烟：打开回执中心 → 选中最近一个改名批次撤销 → 文件回到原位；选中其中一个条目撤销 → 只影响该条；选中一个 AI 采用决策撤销 → 保留项恢复旧值、标记恢复；导出回执用浏览器可看（无外链）。
5. 不变量核对：`core/analyzer.py` 零改动；`tracks` 表结构未变；`journal` 表结构未变（API 增可选参数但旧调用行为不变）；`ENGINE_VERSION=1`；`SCHEMA_VERSION=6`；旧库迁移有备份；新增入口已登记动态巡检与 slot 静态审计。

### 3.5 分步实施计划

| 批次 | 内容 | 交付物 |
|---|---|---|
| **v2.6-0** | 任务书与 D-10～D-12 拍板登记；schema 6 设计评审 | 任务书 |
| **v2.6-1** | `decision_log` schema 6 + 迁移前备份/5→6 迁移 + `LibraryDB` 组合事务方法 + `core/decisions.py` + 迁移/备份/事务测试 | 独立 commit |
| **v2.6-2** | `begin_batch(backup=False)`；marks 决定与 dupkeep 决定迁到账本（单事务）；旧 ai_cache 决策迁移测试；`clear_ai_cache` 复原 | 独立 commit |
| **v2.6-3** | `journal` 条目级 API + `core/receipts.py` 聚合/撤销/导出 + `change_report` 扩展 + 撤销副作用共享 helper + 测试 | 独立 commit |
| **v2.6-4** | `ReceiptCenterDialog` + 控制器/菜单接线 + 巡检登记 + UI 测试 | 独立 commit |
| **v2.6-5** | 收尾：版本号、设计文档（`DATA_MODEL.md`/`ARCHITECTURE.md` 新增回执说明）、发布说明、全量门禁 | 收尾 commit |

### 3.6 风险与回退

- **schema 6 迁移**：迁移前强制 `backup()`（WAL checkpoint 后复制 `.bak`）；备份失败中止迁移；`_migrate` 幂等且单事务；不把半迁移交给坏库隔离重建。降级 v2.5 会被旧版 `open()` 隔离重建（数据移至 `.corrupt-*`，状态静默消失）——发布说明必须显著警告，建议保留 `.bak`。
- **账本与现有状态漂移**：撤销用 `after_json` 校验当前状态（mark 当前 status / 最新有效 adopt override），不一致即跳过；不强行回滚。采用撤销需要 `before_json.marks_snapshot`，缺失时拒绝并说明。
- **`decide` 批次误触发备份**：`begin_batch` 默认仍备份供文件操作使用，决策路径必须显式 `backup=False`；测试锁 `.bak` 不变。
- **条目级撤销范围扩大**：需要新增 `journal` 可选 `entry_ids` API 与共享撤销副作用 helper；若工期/风险不允许，D-11 可退回「批次级 + 条目仅可重做」的降级方案（在任务书登记），不勉强交付。
- **范围膨胀**：不把「多步任务单/自动化」塞进 v2.6（D-12）；只统一回执与撤销。
- **回退**：若 schema 6 无法及时稳定，可退回上一版（保留 `.bak`），但需告知用户升级后的库不能直接降级；开发上可按 commit 回退代码，数据库需还原备份。

---

## 4. v3.0.0 工作台版：可信、可携带的本地整理工作台

### 4.1 目标与非目标

**目标（结果）**

1. **统一工作台**：一个非模态窗口承载多库总览、跨库查歌/查重、待处理队列入口、AI 建议与整理记录面板，减少模态对话框来回切换；主窗口结果表/扫描链不变。
2. **便携凭据可携带**：开启便携模式后，用户可选用口令为 AI API Key 加密（跨机器 U 盘可用）；新机器输入口令即可解密，不把明文写入磁盘；不设口令时仍走 v2.4 重填引导。
3. **AI Provider 能力化**：保留 OpenAI 兼容协议为主，内置 Ollama 本地预设；显式声明模型是否支持图片；AI 请求确认框展示「将发送什么」的类别/数量/估算 token；AI 不可用不影响任何本地功能。
4. **性能与可访问性**：跨库查询/跨库查重有进度与取消；3 库 × 10k 首合成夹具在开发机上**查询目标 ≤5s、查重目标 ≤10s（不含全量声纹/全量 hash；以 `dev/bench_cross.py` 实测基线为准）**；超过目标需在基准报告说明或调整上限，不作为无条件承诺；所有新增窗口键盘可操作、对比度满足可读性。

**明确不做**

- 不做云同步、多用户、账号体系、跨平台（Windows 语义不变：DPAPI/路径/`os.startfile`）；
- 不做 AI 自动执行文件动作、自动整理/删除；不发送音频/PCM/密钥；
- 不重写判定引擎/主窗口结果表/扫描链；不合并多库 `library.db`；
- 不把 v2.5/v2.6 未完成的特性提前承诺进 v3.0。

### 4.2 三条工作流与模块设计

#### 4.2.1 工作台壳（Workspace）

- 新窗口 `widgets/workbench_window.py`（非模态 `QMainWindow` 或 `QDialog`，通过顶栏「工作台」打开；已打开则激活已有窗口，不重复创建）。
- 布局：
  - 左侧：曲库列表/健康摘要（复用 v2.4 健康卡数据与下钻动作）；
  - 中间：标签页 `总览` / `跨库查歌` / `跨库查重` / `整理记录`（对应 v2.3/v2.4/v2.5/v2.6 能力；面板拆分自既有对话框，控制器服务复用，不复制业务逻辑）；
  - 右侧（可折叠）：`待处理`/`AI 建议` 摘要与直达按钮（仍打开既有 `MarksDialog`/`SuggestionReviewDialog`，避免 v3.0 重写其交互）。
- 约束：面板只调用控制器/服务接口，不直接写文件/写库；切换曲库仍由 `MainWindow.set_folder` 控制。**现状注意（审查 R-17）**：`MainWindow` 当前只有 `update_hint_ready` 信号（`main_window.py:71`），没有 `folder_changed`；v3.0 需新增 `folder_changed = pyqtSignal(str)`，在 `set_folder` 真正切换完成后 emit（并保留 `set_folder` 既有清空/关闭库行为），工作台连接它刷新；同时工作台 `showEvent` 主动刷新一次兜底，避免漏信号。关闭工作台不影响主窗口。
- 实施上先抽取只读面板（health/search/cross-dup/receipts）为可复用 widget；原 `CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 保留为兼容入口或薄包装；测试覆盖「同一数据两处显示一致」与「新增信号不改变 `set_folder` 既有行为」。

#### 4.2.2 便携凭据保险箱（Portable Vault）

- 目标文件：`<active_config_dir>/credential_vault.json`（便携模式下即 `<曲库根>/.soniccheck/config/credential_vault.json`）。`ai_config.json` 结构与 DPAPI 行为保持兼容。
- **便携文件清单（审查 R-16）**：`core/user_paths.py:27` 的 `_PORTABLE_FILES` 目前只有 `("ai_config.json", "libraries.json", "settings.ini")`；v3.0 必须加入 `"credential_vault.json"`（源不存在时跳过不报错；目标已存在时沿用 `enable_portable` 的「不覆盖」语义，UI 提示先确认/手动处理）。`disable_portable` 仍只删本机指针，保留 U 盘 vault。
- 加密方案（推荐 D-13 选项 A）：
  - KDF：`hashlib.scrypt`（stdlib；`n=32768, r=8, p=1, dklen=32`，随机 16B salt）；**必须显式传 `maxmem=64*1024*1024`**（Python 3.11/OpenSSL 默认 32 MiB 上限会被 `128*n*r=33,554,432` 触发 `ValueError: memory limit exceeded`，v3.0-0 实测）；若环境不支持 scrypt（`ValueError`/`AttributeError`），提示并禁用保险箱（不降级明文）。
  - 加密：AES-256-GCM（`cryptography` 库 `AESGCM`，随机 12B nonce；AAD 绑定 `"soniccheck-vault-v1"`）；密文/标签/base64 存 JSON。
  - 文件不存口令、不存派生密钥；口令只用于解出内存中的 API key；进程退出丢弃。
- 流程：
  1. 便携模式 + 用户启用「用口令保护 AI 凭据」：输入口令两次 → 派生密钥 → 加密当前内存中的 API key → 写 `credential_vault.json`（保留本机 DPAPI 字段用于本机无口令启动）。
  2. 启动加载配置：`core/ai_config.load()` **保持纯读函数**——不弹任何 UI、不读口令、不导入 `cryptography`；只读 `ai_config.json` + 尝试 DPAPI 解密。新增 `core/ai_config.key_status(path_or_cfg)` 返回 `ok / missing / undecryptable / vault_locked / no_portable`（先检查原始 `api_key_encrypted` 是否以 `dpapi:` 开头；`dpapi.decrypt` 对非 `dpapi:` 字符串原样返回，不能把明文旧字段误判为解密失败）；有 vault 且 DPAPI 无可用 key 时返回 `vault_locked`。**口令解锁提示放控制器**（`on_ai`/启动引导）：非阻塞提示「AI 凭据已锁定，解锁后可用」+ 按钮打开口令输入小对话框；解锁成功后在**本次会话内存**持有 key（或派生密钥），不落盘、不写日志、不打印异常栈中的 key；退出/锁定清空。
  3. 口令错误：可重试 3 次或取消；不记录口令/密钥；不打印明文；失败按「未配置 AI」降级，其他功能照常。
  4. 保存新 key 且 vault 已启用：必须用会话口令（或重新输入口令）重加密 vault；没有口令时要求用户在设置中二选一（输入口令更新保险箱 / 明确确认关闭保险箱），不得留下过期 vault 导致下次解出旧 key。只有用户勾选「在本机记住」才写/刷新 DPAPI 密文字段。
  5. 关闭便携模式：只删本机指针，保留 U 盘配置与 vault（与现有语义一致）。
- 依赖与降级：`cryptography` 作为可选/新增运行依赖按 D-13 拍板；**只在 `core/portable_vault.py` 的 encrypt/decrypt 函数内部惰性导入**，模块 import 与未安装环境必须可用；未安装时「保险箱」按钮禁用并说明「未安装加密组件，改用换机重填」，绝不退化为明文。`requirements-freeze.txt` 记录实际安装版本；v3.0-0 评估 Windows 打包体积/许可证（**已完成：cryptography 51.0.1、Apache-2.0 OR BSD-3-Clause、PyInstaller 未压缩增量约 10.11 MiB，见 TASK_批10 §七**）。`core/portable_vault.py`（Qt-free）封装 `vault_status/encrypt_key/decrypt_key/change_password`，`core/ai_config.py` 只提供纯读/状态判定，`core/dpapi.py` 不变。
- 威胁边界（必须写入说明）：防 U 盘配置文件被随手读取；不防恶意软件/键盘记录/弱口令；忘记口令无法恢复（只能重填 API key 或重新设置）。

#### 4.2.3 AI Provider 能力与发送预览

- `core/ai_config.py`：配置升到 `config_version = 2`（读旧无版本文件自动按 v1 处理，缺省 `provider_type="openai_compatible"`, `capabilities={"vision": True}`）；字段：
  - `provider_type`: `"openai_compatible"` | `"ollama"`（预设 `http://127.0.0.1:11434/v1`，可不填 key）；
  - `capabilities.vision`: bool（用于 `verdict_image` 入口提前禁用/提示；不支持时置灰并 tooltip 说明，仍允许手动切回支持视觉的 provider）；
  - `config_version` 保存回写；旧版 v2.3.0 读新配置时忽略未知字段（向后兼容，测试锁定）。
- **Provider-aware `ready` 与鉴权（审查 R-16）**：现状 `AIConfig.ready` 要求 `api_key` 非空且 `ai_client.chat` 直接拒绝空 key（`ai_config.py:42-45`、`ai_client.py:24-49`），Ollama 预设必须调整：
  - `AIConfig.ready` / `core.ai_providers.is_ready(cfg)`：`openai_compatible` 需要 `enabled and base_url and api_key`；`ollama` 需要 `enabled and base_url`（key 可空）。`chat` 仅在 `api_key` 非空时附加 `Authorization: Bearer …`；`openai_compatible` 空 key 在请求前报 `AIError("请先填写 API Key")`，`ollama` 空 key 正常 POST `{base_url}/chat/completions`。
  - 远端 `base_url` 仍只允许 http/https；Ollama 默认本机地址；不在日志中打印请求头。
- `core/ai_client.py` 保持 `chat(cfg, messages, ...)` 与 `AIError` 语义不变；`core/ai_providers.py` 提供 `profile_from_config(cfg)`、`supports_vision(cfg)`、`is_ready(cfg)`；若未来加 Anthropic/Gemini 适配器，走同一 `chat` 抽象，不改变上层调用。
- **设置面板**：`widgets/settings_dialog.py` 现有 AI 区没有 provider/vision 字段；v3.0 增加 `Provider` 下拉（OpenAI 兼容 / Ollama 预设）、`模型`、`Base URL`、`API Key`（留空不改）、`测试连接`、`视觉能力` 勾选；`provider_type=ollama` 时 key 标「可选」，切换 provider 不自动清空已有 key。控制器保存时按 4.2.2 规则同步/关闭保险箱。
- **发送预览**：`core/ai_budget.py` 新增 `describe_payload(messages) -> dict`（文本条数、图片数、估算 token、是否含文件名/标签）与 `describe_payload_text(...)`；所有 AI 确认框统一附上：
  - 例：`将发送：查询句 1 条 + 字段说明（不含曲目数据）；约 180 token。不会发送：音频文件、本机绝对路径、API Key。`
  - 现有指标行含有文件名/标签，确认框如实写「指标行 N 条（含文件名、歌名/歌手标签与声学指标）」，不虚假承诺匿名化。
  - 多模态请求如实写「频谱 PNG N 张」；`describe_payload` 不得序列化 `cfg`/`Authorization` 头，测试断言预览文本不含 key。
- `ai_advisor` 调用形状保持不变，但入口/控制器必须先判断 `is_ready(cfg)`；新增入口或 provider 预设都要在巡检 monkeypatch 真实请求。

#### 4.2.4 性能与稳定性

- 无中央跨库索引（D-17 推荐方案 A）：跨库查询/查重按需只读打开各库状态库；读操作在 worker 线程，主线程更新 UI；为每库设置行数/耗时上限与取消检查；结果上限（200 组/500 命中）并明确提示截断。
- 不新增 `library.db` 表（仍 schema 6）；不把查询结果缓存到本地磁盘（只保留 AI filters 缓存）。
- 性能验收夹具：`dev/bench_cross.py`（**当前不存在，v3.0 新增**）生成 3 个合成 `library.db`（各 10k tracks，metrics 合理简化），分别记录「跨库 NL 查询」「跨库查重（默认不含全量声纹）」「启用声纹缓存但受 `CROSS_FP_MAX` 限制」的本机耗时与内存峰值；不设硬性 CI 时间阈值（机器差异），结果写基准报告并在回归时对比。不达标时优先调上限/分块/跳过声纹并明示，不以牺牲正确性换时间。
- 新增入口/信号/便携文件清单变更均纳入不变量检查：`MainWindow.folder_changed` 存在且 emit；`user_paths._PORTABLE_FILES` 含 `credential_vault.json`；`core/ai_config.load()` 不 import Qt、不弹框。

### 4.3 验收标准（可执行）

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常；`dev/bench_cross.py` 有可复现输出。
2. 新增 `tests/test_workbench_ui.py`（或并入 UI 套件）：工作台打开/复用、`MainWindow.set_folder` 触发 `folder_changed` 后刷新、`showEvent` 刷新兜底、面板数据与独立对话框一致、不重复创建窗口、关闭不影响主窗口；原 `CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 入口仍可用；新入口已登记巡检。
3. 新增 `tests/test_portable_vault.py`（若采用 D-13 A）：scrypt+AES-GCM 往返；错误口令失败；JSON 不含明文 key/口令；未安装 cryptography（模拟导入失败）时保险箱禁用、不写 vault、不落明文；旧 `ai_config.json` 无字段可加载；`enable_portable` 会复制 `credential_vault.json` 且不覆盖已有目标、无 vault 时不报错；`ai_config.load()` 无 Qt 导入/不弹框；`key_status` 对非 `dpapi:` 原始字段、DPAPI 失败、`vault_locked` 判定正确；控制器解锁后仅在内存持有 key、不写日志；保存新 key 时 vault 同步更新或明确关闭；关闭便携语义不变。
4. 新增 `tests/test_ai_provider.py`：旧配置默认兼容；`provider_type=ollama` 时 `ready` 不要求 key、`chat` 不带 `Authorization` 且仍 POST `/chat/completions`，OpenAI 兼容空 key 被拒绝；provider/vision 设置字段保存与回读；vision=false 时多模态入口行为；`describe_payload` 对文本/多模态消息计数正确且预览文本不泄露 key；旧版读取新配置不崩溃。
5. 不变量核对：`core/analyzer.py` 零改动；`SCHEMA_VERSION=6`；所有文件操作仍走既有预览/确认/journal；AI 仍不执行文件动作；`core/` 无 Qt、无新弹窗；`core/user_paths._PORTABLE_FILES` 含 vault；`MainWindow.folder_changed` 已接线；`dev/bench_cross.py` 生成可复现报告（含跳过声纹的 `fp_skipped_reason` 场景）。

### 4.4 分步实施计划

| 批次 | 内容 | 交付物 |
|---|---|---|
| **v3.0-0** | 任务书与 D-13～D-18 拍板；依赖引入评审（cryptography 许可证/打包体积） | ✅ 完成：D-13～D-18 按推荐 A（DEC-025）；cryptography 51.0.1（Apache-2.0 OR BSD-3-Clause）实测 PyInstaller 未压缩增量 10.11 MiB；任务书 TASK_批10 |
| **v3.0-1** | 只读面板抽离（health / cross search / cross dup / receipts widget 化）+ 回归测试 | ✅ 完成：`6b60d94`（测试 28/28） |
| **v3.0-2** | `MainWindow.folder_changed` 信号 + `WorkbenchWindow` 壳 + 入口 + 控制器接线 + 巡检登记 + UI 测试 | ✅ 完成：`e0c93b4`（测试 31/31） |
| **v3.0-3** | 便携凭据保险箱 core（惰性 cryptography）+ `_PORTABLE_FILES` 加入 vault + `ai_config.key_status`/控制器解锁/会话内存 key + 设置同步 + 测试（依赖拍板） | ✅ 完成：`2034d8b`（测试 54/54） |
| **v3.0-4** | AI Provider 能力字段/预设/`is_ready`/鉴权/发送预览 + `SettingsDialog` 扩展 + 测试 | ✅ 完成：`94b4ab6`（测试 37/37，门禁 37 套件 / 60 入口 / 30 类 357 方法） |
| **v3.0-5** | `dev/bench_cross.py` 基准与取消/上限打磨；文档与 UI 文案一致性 | ✅ 完成：`9b6fc96`（`tests/test_cross_polish.py` 15/15，门禁 38 套件 / 60 入口 / 31 类 362 方法；基准报告 `../reviews/bench_cross_v3.0-5.md`） |
| **v3.0-6** | 收尾：版本号、设计文档新增 `WORKBENCH.md`/`PORTABLE_VAULT.md`、发布说明、全量门禁 | ✅ 完成：`e6cef97` / `d3d4877`；`APP_VERSION=3.0.0`；`WORKBENCH.md`/`PORTABLE_VAULT.md`/`release_notes_v3.0.0.md`；门禁 38 套件 / 60 入口 / 31 类 362 方法；PyInstaller 打包（258 文件 / 469,026,101 bytes，含 cryptography `_rust.pyd` 与 `_cffi_backend`）+ `--scan` 冒烟退出码 0 + 冻结保险箱 `VAULT_FROZEN_OK` |
| **发版** | 正式 zip、tag `v3.0.0`、GitHub Release + AtomGit 国内镜像 Release/附件 | ✅ 完成：`9c09480` + 附注 tag `v3.0.0`（对象 `ae5b483`）；`dist/SonicCheck_v3.0.0_win64.zip` 175,824,687 bytes，SHA256 `55da8fec…f3b2d`；GitHub Release id `492893033`（asset id `921968513`）；AtomGit Release `latest` + attach id `473445`（直链 HTTP 200、Content-Length 175824687）；推 origin/GitHub，AtomGit synced |

### 4.5 风险与回退

- **工作台 UI 重构回归**：先抽只读面板再加壳，新增 `folder_changed` 信号但保持 `set_folder` 既有行为；保留旧对话框入口；每步 UI 冒烟；失败回退到 v2.6 形态不影响数据。
- **加密实现风险**：不自造密码学；只用已审计库原语（scrypt + AES-GCM）；`cryptography` 惰性导入且不强制安装；口令丢失不可恢复要明确告知；不把 key 写日志/崩溃日志（检查异常栈不含 key）；控制器会话内存 key 不落盘、不随工作台/日志导出。
- **便携 vault 复制与覆盖**：`_PORTABLE_FILES` 必须包含 `credential_vault.json`；`enable_portable` 目标已有 vault 不覆盖，需在 UI 说明；保存新 key 时同步重加密或明确关闭保险箱，防止陈旧密文。
- **Provider 配置兼容**：旧 `ai_config.json` 必须可直接加载；新字段写入不破坏旧版读取；关闭 AI 时全部功能离线可用；Ollama 空 key 只在 `provider_type=ollama` 放行，OpenAI 兼容仍强制 key。
- **范围过大**：v3.0 只做「工作台壳 + 凭据 + provider/发送预览 + 性能」四块；若单版本承压，建议拆为 v3.0（工作台 + provider/发送预览）与 v3.1（凭据保险箱），或至少让保险箱独立 commit 可 revert。多步任务单/自动化流水线另立版本。

---

## 5. 跨版本验证矩阵与收尾清单

### 5.1 每版必跑

```bash
python tests/run_all.py
python dev/audit_slots_dynamic.py
# 仅动 analyzer 时（本路线明确不改）：python dev/compare_new_vs_legacy.py
python dev/bench_cross.py            # v3.0 起；改动跨库查询/查重时
```

### 5.2 新增测试规划

| 版本 | 新增/扩展测试 | 重点 |
|---|---|---|
| v2.4 | `test_dupkeep_decisions.py`、`test_cockpit_ui.py` 扩展、`test_ai_extra*.py` 扩展 | 建议缓存 v2 与旧 v1 不可采纳；history/标记快照撤销；单事务回滚；只读 `read_track`；模态结束后再切库；离线显示「—」；换机提示；不移动文件 |
| v2.5 | `test_cross_query.py`、`test_cross_dupes.py`、`test_cockpit_ui.py` 扩展 | 过滤逐条等价与边界；只读不改库；证据版本/新鲜度；签名不靠 size 预筛；声纹上限/取消；弱/stale 禁止处置；逐库隔离只影响目标库、越界/只读库拒绝 |
| v2.6 | `test_receipts.py`、`test_marks.py` 扩展、`test_journal_undo.py` 扩展、`test_dupkeep_decisions.py` 扩展 | 迁移前 `.bak`、v5→v6 幂等/回滚、append-only、`decide` 不备份、整批/条目级撤销与 restore 批次补回还原清单、导出不覆盖、冲突跳过 |
| v3.0 | `test_workbench_ui.py`、`test_portable_vault.py`、`test_ai_provider.py`、`dev/bench_cross.py` | `folder_changed` 与窗口复用/一致性；vault 惰性依赖/便携复制/不落明文；`key_status` 与纯 `load()`；Ollama 空 key 鉴权；发送预览不含 key；性能基线 |

### 5.3 每版收尾（沿用既有纪律）

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常；新增入口已登记。
2. `pip freeze > requirements-freeze.txt`（若依赖变化）。
3. 打包 + 启动冒烟（沿用 `docs/ROADMAP.md §4.4`；显式 `C:/Program Files/Python311/python.exe`）。
4. 更新设计书（**只写已落地事实**）、`docs/INDEX.md`、`docs/release/release_notes_vX.Y.Z.md`（含迁移/降级警告：v2.6 schema 6 必须写明旧版打开高版本库会触发隔离重建、状态/账本看似消失但数据在 `.corrupt-*`，并给出恢复 `.bak` 的方法）、`project-memory`（按席位回写）。
5. 发版：草稿 Release 先行、tag 永不复用、CI 资产 `{tag}-ci` 独立命名；推送/tag/发版前等用户批准；Gitee 状态按 D-18 拍板。

---

## 6. 待拍板事项

所有需要你决定的问题、选项与推荐见 **[DECISIONS_v2.4-v3.0.md](DECISIONS_v2.4-v3.0.md)**。高优先级（开工前必须先定）：

- **D-01** v2.3.0 发版节奏；
- **D-02** v2.4 是否保持 schema=5；
- **D-03** 「采用 AI 重复组建议」的语义（设为保留项，不移动文件）；
- **D-06 / D-07 / D-08** v2.5 跨库查询范围、跨库处置边界、证据门槛；
- **D-10** v2.6 `decision_log`（schema 6）；
- **D-13** v3.0 便携凭据加密是否引入 `cryptography`（已拍板 A，2026-12-22，DEC-025；v3.0-0 依赖评审通过）。

其余决策可在对应版本开工前拍板，不阻塞当前 v2.4 设计。