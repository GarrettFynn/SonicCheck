# 任务书：批 8（v2.5.0）—— 跨库版：跨库查询与跨库查重（只读发现 + 逐库处置）

> 状态：**已完成并已随 v2.5.1 补档版发布（2026-12-22；GitHub Release id `492402851`；代码与 v2.5.0 完全相同，v2.5.0 因不可变发布漏传附件保留历史）**｜规模：**L（v2.5-0 ～ v2.5-6，M1 查询 + M2 查重）**
> 基线：main @ `4cd57e2`（v2.4.0 已发布；`APP_VERSION=2.4.0`、`SCHEMA_VERSION=5`、`ENGINE_VERSION=1`）
> 收尾后：`APP_VERSION=2.5.0`（补档版 `2.5.1` 仅升版本号）、`SCHEMA_VERSION=5`、`ENGINE_VERSION=1`；本地 main 提交链 `4cd57e2 → 8ffc0dc → 7ed0d2c → 19e7641 → 5db2631 → 860686b → d73a955 → 683e3b8 → e5ce8fc`，补档发版提交 `b42bbb7`（tag `v2.5.1`）已推 origin / github。
> 依赖文档：[ROADMAP_v2.4-v3.0.md](ROADMAP_v2.4-v3.0.md) §2、[DECISIONS_v2.4-v3.0.md](DECISIONS_v2.4-v3.0.md) D-06～D-09、[设计审查报告](../reviews/v2.4-v3.0-design-review.md)、[跨库设计](../design/CROSS_LIBRARY.md)、[发布说明（v2.5.1 补档版）](../release/release_notes_v2.5.1.md) / [v2.5.0 历史记录](../release/release_notes_v2.5.0.md)
> 开工依据：用户 2026-12-22 对「对 v2.5.0 跨库版的 D-06～D-09 拍板」批注「**按你推荐执行开发**」，即 D-06～D-09 全部按推荐项 A 执行（DEC-021）。

## 一、决策登记与开工门禁

| 编号 | 决策问题 | 拍板结果（2026-12-22） |
|---|---|---|
| D-06 | 跨库自然语言查询的范围 | **按 A 执行**：只查已登记在线曲库中「已扫描」曲目（只读各库 `library.db.tracks`）；摘要分开统计 searched / offline / unscanned / errors；查询过滤器与单库 `apply_natural_query` 逐条等价；仅发送查询句+字段说明 |
| D-07 | 跨库查重能否直接发起处置 | **按 A 执行**：只允许逐库处置（按库分组、逐一预览确认、模态关闭后切库并复用 `_run_quarantine`）；绝不跨库移动；弱/stale/越界/不可写/扫描中全部拒绝；安全模式不移动不写库 |
| D-08 | 跨库查重证据门槛与展示 | **按 A 执行**：分层标注 `hash > signature > fingerprint > weak_name`；高置信默认展示；弱同名默认隐藏、可勾选显示且禁止处置；证据严格校验算法/版本/size/mtime；磁盘变化标 stale 并禁止处置 |
| D-09 | 是否自动计算全文件 hash/声纹 | **按 A 执行**：默认只复用已有缓存，不自动全量计算；不纳入全量 hash/声纹；声纹全量比对受 `CROSS_FP_MAX` 上限与取消约束；按需核实保留后续小批 |

**开工门禁**：D-06～D-09 已回填；`docs/project-memory/product/decisions.md` 登记 DEC-021。开工。

## 二、目标与范围

v2.5.0 让用户「一次看多个库，只读跨库查与查重」：

1. **跨库自然语言查询（M1）**：驾驶舱「跨库查歌」区新增「AI 语义筛选…」；模型只把查询句翻译成 filters，本地在在线已扫描曲目中只读过滤；结果带曲库名，双击/回车切库定位或打开只读详情。
2. **跨库重复候选（M2）**：独立 `CrossDupDialog` 只读扫描在线曲库状态库，按 `hash / signature / fingerprint / weak_name` 分层展示；弱同名默认隐藏且禁处置；明示「证据基于上次扫描缓存」。
3. **逐库处置（M2）**：仅对高置信非 stale 成员开放；按所属库分组预览确认，关闭对话框后切到目标库并复用既有隔离区 `_待清除/` + journal + 还原清单；绝不跨库移动、绝不合并状态库。
4. 明确范围摘要：`已搜索 N 个在线库 / M 首；离线 X；未扫描 Y；读取失败 Z`。

**明确不做**：跨库自动清理/一键全部隔离；跨库移动文件；合并状态库；自动全量计算 hash/声纹；改变 `core/deduper.py` 单库去重口径；升级 schema（保持 5）；便携加密 / 非 OpenAI 协议（v3.0）。

## 三、硬红线

1. `core/analyzer.py` **零改动**；`ENGINE_VERSION=1`、`SCHEMA_VERSION=5`、`_SCHEMA` 与迁移不变。
2. `core/` 保持 Qt-free；新增 SQL 只写在 `core/library_db.py`；跨库查询/查重只走 `_connect_readonly`，不建目录、不写库；跨库查重不读 `spectrum`。
3. 写库只发生在：当前库 `ai_cache`（查询 filters 缓存，主线程且库已存在）、以及逐库隔离时复用既有 `_run_quarantine` 对**目标库**记账；不新建空库。
4. 文件安全：跨库查重处置只移目标库文件，弱候选/stale/越界/不可写/扫描中/安全模式全部拒绝且不改文件；每库独立 batch/restore map，可撤销。
5. 发送给模型的内容只能是查询句 + 字段说明（不发送曲目数据/路径）；AI 只建议不执行。
6. 每批独立 commit、独立可回退；批末全量测试绿；不推送/不打 tag/不发版。

## 四、分步实施

| 批次 | 内容 | 交付物 |
|---|---|---|
| v2.5-0 | 任务书与 D-06～D-09 拍板登记（本文件 + DEC-021） | 文档 commit |
| v2.5-1 | `core/query_filters.py` 抽离；`ai_advisor.apply_natural_query` 委托；等价/边界测试 | 独立 commit |
| v2.5-2 | `LibraryDB.read_tracks_for_query` / `read_tracks_for_cross_dup`；`cockpit.list_query_targets`（unscanned 独立）/ `query_across_libraries_filtered`；只读/坏库/离线测试 | 独立 commit |
| v2.5-3 | `CockpitDialog` AI 语义筛选按钮/信号；`_CrossQueryWorker` + `_AIWorker` 接线确认/缓存/取消/结果展示；测试 | 独立 commit |
| v2.5-4 | `core/cross_dupes.py` 只读候选、证据版本/新鲜度校验、hash 分桶、signature 滑动窗口、fingerprint 上限、weak 分组、取消与测试 | 独立 commit |
| v2.5-5 | `widgets/cross_dup_dialog.py`；`_open_cross_dup_dialog`/逐库隔离接线（stale/越界/可写/模态时序校验）；巡检登记与 UI 测试 | 独立 commit |
| v2.5-6 | 收尾：`APP_VERSION=2.5.0`、`CROSS_LIBRARY.md`、发布说明草稿、ROADMAP/handoff、全量门禁、记忆回写 | 收尾 commit |

## 五、关键设计约束（来自审查回写）

### 5.1 查询过滤器等价（D-06）
- `query_filters.matches` 与旧 `apply_natural_query` 逐条等价：keyword haystack = `filename, stem, filepath(绝对), title, artist, album, fmt`；单库不追加库名，跨库 `include_library_in_keyword=True` 追加曲库名；format 为空由文件名后缀兜底；`upscale_only`/`missing_tags` 仅 True 生效；`is_fake` 布尔比较；`dr/cutoff/duration` 从 metrics 取；`limit` 默认 100、clamp 1..500；单库入口仅 `STATUS_DONE`。
- `LibraryDB.read_tracks_for_query` 只取 `rel_path, is_fake, score, metrics`；坏 JSON 跳过；不读 `spectrum/fingerprint/content_hash`。
- 跨库过滤在独立 `_CrossQueryWorker`（QThreadPool）内用只读连接执行；取消用 `threading.Event`；结果回主线程填表。
- AI 翻译缓存沿用 `query_cache_key(query)` + 当前库 `ai_cache`；当前目录无常住状态库时不新建库、不缓存。

### 5.2 跨库只读目标分类（D-06）
- `list_query_targets` 返回 `(online, offline, unscanned, errors)`；未扫描（目录存在但无 DB）不再计入 `searched`。
- 旧 `query_across_libraries` 关键字查歌保持既有行为兼容，不改旧测试口径。

### 5.3 跨库重复候选（D-08 / D-09）
- `hash`：`content_hash` 非空、`hash_algo == blake2b`、`hash_size == size`、`hash_mtime ≈ mtime`；按 `(algo, hash)` 精确分桶，只取跨库对。
- `signature`：通过 `deduper._signature_valid` 等价保护，沿用 `_same_signature` 的 duration ±0.3s / DR ±0.2 / corr ±0.01 / cutoff ±50Hz；**不得按 size/quick_hash 预筛**；按时长排序 ±0.3s 滑动窗口，仅跨库比较；设 `CROSS_SIG_PAIR_MAX` 上限并检查取消，超限 `meta.partial=True`。
- `fingerprint`：校验 `fp_version == FINGERPRINT_VERSION`、`fp_size == size`、`fp_mtime ≈ mtime`、非空；有效缓存数超过 `CROSS_FP_MAX`（默认 10000）跳过全量比对并写 `meta.fp_skipped_reason`；复用 `fingerprint.candidate_pairs` + `pair_distance <= MATCH_DISTANCE`；仅跨库对；支持取消/进度。
- `weak_name`：规范化 `title|artist`（缺标签用去质量后缀 stem，排除泛化名），时长差 ≤5s 预筛；独立弱组 `weak=True`，不进高置信并查集，不可处置。
- 并查集仅合并跨库高置信边；组内成员标 stale = 磁盘 stat 缺失或 size/mtime 与 tracks 不一致；stale 禁止处置；组数上限 200 超出 `meta.truncated=True`。
- 只读、不读 spectrum、不自动计算 hash/指纹；`verify_pair_hashes()` 仅保留后续接口说明。

### 5.4 逐库处置（D-07）
- `CrossDupDialog` 只发信号不写文件；控制器在 `exec()` 返回后处理 pending 请求。
- 按 `library_root` 分组；校验高置信、非 weak、非 stale；`rel_path` resolve 后必须仍在目标 `library_root.resolve()` 内；目标库在线且状态库可写（文件/目录可写 + SQLite `BEGIN IMMEDIATE` 回滚探测）；扫描中拒绝。
- 安全模式：不移动文件、不写任何库，提示「安全模式开启，跨库查重不执行移动」。
- 逐库确认文案含「将把以下 N 个文件移入 <曲库名>/_待清除/；不删除，可在该库撤销；其他曲库不受影响」并提示切库会清空当前结果；确认后 `set_folder(target_root)` → `_open_library()` 再确认可用 → `_run_quarantine(paths)`；每库独立 batch/restore map；完成后 `_refresh_restore_enabled`。
- stale 提示「文件已变化，请重新扫描」并拒绝；越界/不可写全部拒绝且不改文件。

## 六、验收标准

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常（新增入口登记）。
2. `tests/test_cross_query.py`：等价/边界；2 在线 + 1 未扫描 + 1 离线 + 1 坏库摘要与只读；跨库 keyword 命中库名；AI 消息不含曲目数据；worker 线程与取消。
3. `tests/test_cross_dupes.py`：hash/signature/fingerprint 命中与标签；signature 不依赖 size/quick_hash；同名不同内容仅弱组；同库不比较；版本/大小/mtime 失效；stale；只读；坏库/离线；`fp_skipped_reason`；取消 `partial=True`；组数上限。
4. UI 冒烟（离屏）：驾驶舱 AI 语义筛选按钮/结果激活；CockpitDialog → CrossDupDialog 扫描/弱显隐；逐库隔离只移动目标库文件、另一库不变、目标库可撤销；弱/stale/越界/不可写全部拒绝。
5. 发布说明草稿列明只读范围、证据分层、逐库确认、schema=5、未自动计算全量 hash/声纹。

## 七、风险与回退

- 只读误写：新增 DB 访问只走 `_connect_readonly`；测试断言库文件字节/mtime 不变。
- 缓存过期：严格校验版本/大小/mtime；磁盘 stat 变化标 stale 禁用处置；UI 明示缓存来源。
- 性能与误报：滑动窗口/指纹上限/取消/组数上限；性能口径按 ROADMAP §2.6（默认查重 3 库×10k 合成夹具目标 ≤10s，全量声纹不纳入硬指标）；宁漏勿错。
- 切库清空结果：确认框明确提示；逐库独立记账。回退：按批 revert，不升 schema，不影响 v2.4 库。

## 八、落地记录（2026-12-22）

| 批次 | 提交 | 内容与结果 |
|---|---|---|
| v2.5-0 | `8ffc0dc` | 批 8 任务书、D-06～D-09 拍板 A 回填、ROADMAP 实施中、project-memory DEC-021 与 current 更新（记忆目录 exclude，未入 main commit） |
| v2.5-1 | `7ed0d2c` | `core/query_filters.py` 抽离，`ai_advisor.apply_natural_query` 委托；新建 `tests/test_cross_query.py` |
| v2.5-2 | `19e7641` | `LibraryDB.read_tracks_for_query` / `read_tracks_for_cross_dup`；`cockpit._collect_targets` / `classify_library_targets` / `list_query_targets` / `query_across_libraries_filtered`；只读/坏库/离线测试 |
| v2.5-3 | `5db2631` | `CockpitDialog` 新增 `ai_query_requested` + `btn_ai_query`；`_CrossQueryWorker`/`_CrossQuerySignals`、`_AIWorker` 异常兜底、`_cross_query_cache_db`、`_cockpit_ai_query`、`_start_cockpit_cross_filter`；`tests/test_cross_ui.py` 新建、`test_slot_refs.py` 登记 |
| v2.5-4 | `860686b` | `core/cross_dupes.py`（hash/signature/fingerprint/weak_name、stale、上限/取消、只读）与 `tests/test_cross_dupes.py`；最终 22/22，全量 31 套件绿 |
| v2.5-5 | `d73a955` | `widgets/cross_dup_dialog.py`；`CockpitDialog.cross_dup_requested` + `btn_cross_dup`；`_CrossDupWorker`/`_CrossDupSignals`、`_open_cross_dup_dialog`、`_cross_dup_target_writable`、`_apply_cross_dup_quarantine`；`test_cross_ui.py` 扩至 43/43；`test_slot_refs.py`/`audit_slots_dynamic.py` 登记；全量 31 套件绿，动态巡检 56 入口无异常，槽审计 28 类 287 方法通过 |
| v2.5-6 | 收尾提交 | `APP_VERSION=2.5.0`；新增 `docs/design/CROSS_LIBRARY.md`、`docs/release/release_notes_v2.5.0.md`；同步 ARCHITECTURE / MULTI_LIBRARY / AI_ASSIST / ROADMAP / DECISIONS / INDEX / README / handoff；本任务书归档至 `docs/tasks/archive/`；project-memory 回写 |

**验收核对**

- [x] `python tests/run_all.py`：31 套件全绿（`test_cross_query.py` 48 / `test_cross_dupes.py` 22 / `test_cross_ui.py` 43）
- [x] `python dev/audit_slots_dynamic.py`：56 个用户入口无异常
- [x] `python tests/test_slot_refs.py`：28 类 287 方法通过（登记 `_CrossDupWorker` / `_CrossDupSignals` / `CrossDupDialog`）
- [x] UI 冒烟（离屏）：驾驶舱 AI 语义筛选按钮/范围摘要/缓存与取消；`CrossDupDialog` 弱显隐/stale 禁用；逐库隔离只移动目标库文件、另一库不变、目标库可还原；弱/stale/越界/绝对路径/实时 stat/不可写/扫描中/安全模式均拒绝
- [x] 不变量：`core/analyzer.py` 零改动（`git diff --stat 4cd57e2 -- core/analyzer.py` 无输出）、`SCHEMA_VERSION=5`、`ENGINE_VERSION=1`；跨库扫描只读（测试断言状态库字节/mtime 不变）
- [x] 发送边界：AI 只发查询句 + 字段说明，不发送曲目数据/路径
- [x] 打包 / 推送 / 打 tag / GitHub 发布 / AtomGit 镜像与 Release 附件上传 —— 已完成（2026-12-22；v2.5.0 发布漏传附件后按 DEC-022 补发 v2.5.1；GitHub 与 AtomGit 均有 `SonicCheck_v2.5.1_win64.zip`）

**遗留与后续**

- 按需核实所选候选（`verify_pair_hashes` 仅预留接口）留作后续小批（D-09 选项 A 备注）；
- 下一版本候选 v2.6.0 回执版（D-10～D-12 待拍板）；v3.0.0 工作台版（D-13～D-18 待拍板）；
- GitHub 误建空草稿 v2.2.0 待用户网页删除（历史遗留，与本批无关）；
- v2.5.0 发版漏传附件事故记录见 DEC-022；已由 v2.5.1 补档版完成 GitHub 与 AtomGit 国内镜像发版。