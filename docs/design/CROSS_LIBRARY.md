# 跨库查询与跨库查重（v2.5.0，批 8；v3.0-5 容量与取消打磨）

> 状态：v2.5.1 发布后，v3.0-5 已完成容量/取消/进度打磨（2026-12-22，本地未发布）。
> 一句话：一次看多个库——**跨库自然语言只读查询**与**跨库重复候选只读发现 + 逐库处置**。
> 全程只读各库状态库；唯一写库发生在当前库 `ai_cache`（查询翻译缓存，主线程且库已存在）
> 与逐库隔离时复用既有 `_run_quarantine` 对**目标库**记账。一个曲库一个 `library.db`，永不合并。
> 代码位置：`core/query_filters.py`、`core/library_db.py`（只读方法）、`core/cockpit.py`、
> `core/cross_dupes.py`、`widgets/cockpit_dialog.py`、`widgets/cross_dup_dialog.py`、
> `app_controllers.py`。

## 一、目标、非目标与不变量

**目标**

- 驾驶舱「跨库查歌」新增「AI 语义筛选…」：模型只把查询句翻译成过滤条件，本地在在线已扫描曲库中只读过滤；
- 独立「跨库查重…」对话框：只读扫描在线曲库状态库缓存，按 `hash > signature > fingerprint > weak_name`
  分层展示跨库重复候选；弱同名默认隐藏、可勾选显示且禁止处置；明示「证据基于上次扫描缓存」；
- 对高置信非 stale 成员提供逐库隔离入口：按所属曲库分组、逐一预览确认，关闭对话框后切库并复用
  `_待清除/` + journal + 还原清单；绝不允许跨库移动。

**非目标（v2.5.0 不做）**

- 跨库自动清理 / 一键全部隔离；跨库移动文件；合并多库状态库；
- 自动全量计算全文件 hash / 声纹；按需核实按钮（`verify_pair_hashes()` 仅预留接口说明）；
- 升 schema（保持 `SCHEMA_VERSION=5`）、改判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）；
- 跨库写除目标库隔离记账之外的状态库（扫描与查询全程只读）。

**分层纪律**：`core/` 保持 Qt-free；新增 SQL 只写在 `core/library_db.py`；跨库读取一律经
`LibraryDB._connect_readonly`（SQLite URI `?mode=ro`），不建目录、不建空库、不写库。

## 二、查询过滤器等价层（`core/query_filters.py`）

- 从 `core.ai_advisor.apply_natural_query` 抽出的纯函数；旧入口改为委托，单库语义逐条等价：
  - `to_bool` / `to_number` / `normalize_item` / `normalize_track_row` / `resolve_limit` /
    `matches(track, filters)` / `apply_filters(tracks, filters, limit=None) -> (hits, truncated)`；
  - `keyword` haystack：`filename / stem / 绝对 filepath / title / artist / album / fmt`；
    单库不追加库名；跨库传 `include_library_in_keyword=True` 才把曲库名追加进 haystack；
  - `format` 为空时由文件后缀兜底；`upscale_only` / `missing_tags` 仅 `True` 生效；
    `is_fake` 做布尔比较；`dr / cutoff / duration` 从 `metrics` 提取；坏 `metrics` JSON 返回 None；
  - `limit` 默认 100、clamp 1..500；单库入口仅 `STATUS_DONE`。
- `normalize_track_row(row, root, library, include_library_in_keyword=False)` 生成统一 `track` dict，
  跨库结果附 `library_root / library / rel_path / path`。

## 三、只读查询接口（`core/library_db.py` + `core/cockpit.py`）

### 3.1 只读方法（SQL 只在 `library_db.py`）

| 方法 | 读取列 | 说明 |
|---|---|---|
| `LibraryDB.read_tracks_for_query(root, limit=None, with_stats=False)` | `rel_path, is_fake, score, metrics` | 坏 JSON 跳过并计数；不读 `spectrum / fingerprint / content_hash`；返回普通 dict |
| `LibraryDB.read_tracks_for_cross_dup(root, with_stats=False, limit=None)` | 15 列缓存（含内容 hash 四列、fingerprint 五列，不含 `spectrum`） | `metrics` 解析 dict、指纹 bytes；坏 JSON 跳过计数；可选 SQL 层 `limit`（v3.0-5）；不写库 |

### 3.2 目标分类与跨库过滤

- `classify_library_targets(targets) -> (online, offline, unscanned, errors)`：
  - `online`：目录存在且状态库可读（`status == 在线`），附 `root / name / tracks`；
  - `unscanned`：目录存在但无状态库（独立统计，不计入 `searched`）；
  - `offline`：目录不存在/离线；`errors`：状态库损坏/读取失败（附 `error`）。
- `list_query_targets(registry_path=None, extra_roots=None)`：注册表 + 额外当前目录去重后分类；
- `query_across_libraries_filtered(filters, registry_path=None, extra_roots=None, cancel_check=None, progress_cb=None, max_rows_per_lib=None, max_ms_per_lib=None)`
  返回 `{filters, results, searched, offline, unscanned, errors, truncated, total_tracks,
  skipped_bad_json, cancelled, partial, limit_notes, limit}`；只读、可取消；未扫描不算 `searched`；
  v3.0-5 起逐行流式过滤（不把全库曲目常驻内存），每库受 `QUERY_MAX_ROWS_PER_LIB=50000` 首 /
  `QUERY_MAX_MS_PER_LIB=10000` ms 上限保护，触发时置 `partial=True` 并在 `limit_notes` 明示
  具体曲库与原因；逐行取消检查；结果 `limit` 由 `resolve_limit` clamp 到 1..500；
- 旧 `query_across_libraries(query, ...)` 关键字查歌保持既有行为兼容，不改旧测试口径。

## 四、驾驶舱 AI 语义筛选（v2.5-3）

- `widgets/cockpit_dialog.py`：新增 `ai_query_requested = pyqtSignal(str)` 与按钮「AI 语义筛选…」；
  `set_search_notice(text)` 清表显示提示；`set_search_results` 兼容 filtered 结果，摘要为：
  `「q」→ AI 理解：explain 命中 X 首（已搜索 N 个在线库 / M 首；离线 X；未扫描 Y；读取失败 Z）`
  + 截断提示；tooltip 列离线/未扫描/坏库明细；旧关键字查歌摘要与 7 列结果表不变；
- `app_controllers.py`：
  - `_CrossQueryWorker(QRunnable)` + `_CrossQuerySignals`：独立线程调用 `query_across_libraries_filtered`，
    异常返回 `error` dict；取消用 `threading.Event`；结果回主线程填表；
  - `_AIWorker.run` 增补 `except Exception` 兜底（AIError 之外的异常也作为失败结果返回）；
  - `_cross_query_cache_db(cur)`：仅当当前 `library.db` 已存在且健康时复用 `mw._open_library()`，
    **绝不新建库/目录**；
  - `_cockpit_ai_query(dlg, query, cur, alive, state)` 流程：
    1. AI ready 校验（未配置提示「AI 未配置或未启用…」）；
    2. `list_query_targets` 范围校验（无在线已扫描库不调 AI）；
    3. 缓存命中 `query_cache_key(q)` → 当前库 `ai_cache` 直接本地过滤；
    4. 未命中：`build_query_messages(q)` + `plan_messages_budget`（预算超限拒绝）；
    5. `_confirm_ai` 确认框 info 含「只发送查询句与字段说明，不发送曲目数据」与范围统计；
    6. `_AIWorker` 后台调用 → `parse_query_reply` → 主线程 `db.set_ai_cache(key, "query", model,
       {filters, explain, query})` → `_start_cockpit_cross_filter`；
  - `on_cockpit` 创建 `alive` / `ai_state`，连接 `ai_query_requested`，`dlg.finished` 与 `exec()` 返回后
    均取消 worker；扫描结果/取消/失败经控制器写日志并更新 `CockpitDialog`。

## 五、跨库重复候选核心（`core/cross_dupes.py`）

**常量**：`CROSS_FP_MAX=10000`、`CROSS_SIG_PAIR_MAX=500000`、`CROSS_WEAK_PAIR_MAX=50000`、
`CROSS_GROUP_MAX=200`、`CROSS_LIB_ROWS_MAX=50000`、`CROSS_LIB_MS_MAX=15000`、
`CACHE_NOTE="证据基于上次扫描缓存"`、`EVIDENCE_ORDER`、`HIGH_EVIDENCE`。

**数据结构**：

- `CrossDupMember(library_root, library, rel_path, filename, format, size, mtime, score, is_fake,
  stale, evidence, detail)`：`.path`、`.to_dict(**extra)`；
- `CrossDupGroup(label, members, evidence, weak)`：`.libraries`、`.primary_evidence`；
- `evidence_kind(token)`、`evidence_rank(token)`、`is_high_confidence_evidence(evidence)`：仅含
  `hash / signature / fingerprint` 才算高置信，`weak_name` 不算。

**入口**：

`find_cross_duplicates(targets=None, registry_path=None, extra_roots=None, cancel_check=None,
progress_cb=None, max_fp=None, max_sig_pairs=None, max_groups=None,
max_rows_per_lib=None, max_ms_per_lib=None) -> (groups, meta)`

`progress_cb(stage, done, total)`：`stage` 为 `"read"`（逐库读取缓存）或 `"fp"`（声纹候选对进度）。
v3.0-5 起每库读取受 `CROSS_LIB_ROWS_MAX` 首 / `CROSS_LIB_MS_MAX` ms 保护（触发置
`meta.partial=True` 并写 `meta.limit_notes`），哈希/签名/声纹/弱同名循环均有取消检查，
分组成员/证据聚合改为按并查集根线性归并（避免 O(组×边)）。

**证据分层与校验（宁漏勿错）**：

1. **hash（最高）**：`content_hash` 非空 + `hash_algo == "blake2b"` + `hash_size == size` +
   `hash_mtime ≈ mtime`；按 `(algo, hash)` 精确分桶，只取跨库对；
2. **signature**：通过 `deduper._signature_valid` 等价保护；沿用 `_same_signature` 容差
   （`duration ±0.3s / DR ±0.2 / corr ±0.01 / cutoff ±50Hz`）；**不按 size/quick_hash 预筛**；
   按 duration 排序做 ±0.3s 滑动窗口，只比跨库对；设 `CROSS_SIG_PAIR_MAX` 上限与取消检查，
   超限置 `meta.partial=True`；
3. **fingerprint**：校验 `fp_version == FINGERPRINT_VERSION` + `fp_size == size` +
   `fp_mtime ≈ mtime` + 非空字节；有效缓存条数超过 `CROSS_FP_MAX` 时跳过全量比对并写
   `meta.fp_skipped_reason`；复用 `fingerprint.candidate_pairs` + `pair_distance <= MATCH_DISTANCE`，
   仅跨库对；证据 token 为 `fingerprint:{sim:.2f}`；
4. **weak_name（仅参考）**：规范化 `title|artist`（缺标签用 `strip_quality_suffix(stem)`，排除
   `deduper._is_generic_stem` 泛化名），时长差 ≤5s 预筛；独立弱并查集，`weak=True`，不进入高置信
   并查集、不可处置；受 `CROSS_WEAK_PAIR_MAX` 上限约束，超限 `meta.weak_truncated=True`。

**stale 与边界**：

- 磁盘 stat 缺失，或实时 `size/mtime` 与 `tracks` 记录不一致（`MTIME_TOL`）→ `member.stale=True`，
  `meta.stale_members` 计数；证据仍标缓存来源，但处置层必须拒绝；
- 并查集只合并跨库高置信边（同库不比较）；组数上限 `CROSS_GROUP_MAX`（可配），超出
  `meta.truncated=True`；取消或达到比较上限 `meta.partial=True` / `meta.cancelled`；
- `meta` 含 `libraries / tracks / online / offline / unscanned / errors / candidate_pairs /
  sig_pairs / fp_used / fp_skipped_reason / skipped_bad_json / stale_members / partial /
  truncated / weak_truncated / cancelled / limit_notes / cache_note / elapsed_ms`；
- `verify_pair_hashes(...)` 仅预留接口：返回 `([], {"implemented": False, "note": ...})`，
  **不自动计算全文件 hash / 声纹**；
- 组排序：高置信在前（按证据优先级 + 标签），弱候选在后；每组多证据并列展示。

## 六、跨库查重 UI 与逐库处置（v2.5-5）

### 6.1 `widgets/cross_dup_dialog.py`（纯视图）

- `CrossDupDialog(QDialog)`：独立对话框，不改 `CockpitDialog` 既有布局/API；自身不访问文件系统、
  不写库；信号：
  - `scan_requested()`、`cancel_scan_requested()`
  - `open_library_requested(str)`、`quarantine_requested(list)`（`[member dict]`）
- 顶部摘要 + 固定声明「证据基于上次扫描缓存（只读；弱同名仅参考，默认隐藏）」；
- `QTreeWidget` 7 列：`曲库 / 歌名 / 歌手 / 格式 / 时长 / 证据 / 路径`；组行 + 子成员行：
  - 证据中文映射：`hash → 哈希一致`、`signature → 内容签名一致`、
    `fingerprint:{sim} → 声纹相似 {sim:.2f}`、`weak_name → 同名弱候选（仅参考）`；
  - 组行显示全部最高证据（多证据并列）；成员 stale 在证据列标「文件已变化，请重新扫描」；
  - 弱同名组默认隐藏，勾选「显示弱同名候选（仅参考）」后显示；
- 按钮：`扫描候选 / 取消扫描 / 打开所在库 / 查看详情 / 在该库移入隔离区… / 关闭`；
  - 扫描中：扫描禁用、取消启用、打开/详情/隔离禁用（`set_scanning(bool)`）；
  - 仅选中**高置信、非 weak、非 stale** 的成员时隔离按钮启用；弱/stale/隐藏成员均禁用且不发信号；
- 视图方法：`set_results(groups, meta)`、`set_scanning(bool)`、`set_notice(text)`、
  `set_progress(text)`（v3.0-5，仅扫描中更新阶段进度）、`selected_member()`、
  `is_actionable(member)`；`evidence_label(token)` 等纯函数便于测试。

### 6.2 驾驶舱入口与后台扫描

- `CockpitDialog` 新增按钮「跨库查重…」与 `cross_dup_requested = pyqtSignal()`；
  `on_cockpit` 收到信号只记 `pending = {"kind": "cross_dup"}` 并 `accept()`；
  驾驶舱 `exec()` 返回后 `_apply_cockpit_request` 分派到 `_open_cross_dup_dialog()`；
- `_CrossDupWorker(QRunnable)` + `_CrossDupSignals`：后台调用 `find_cross_duplicates(extra_roots=[cur])`，
  结果 `(groups, meta)` 经信号回主线程；取消用 `threading.Event`；异常返回 `meta.error`；
  v3.0-5 起 `progress` 信号 `(done, total, stage)` 经 `_ProgressRelay` 排队回主线程，
  面板显示「读取在线曲库缓存 k/n」/「比对声纹缓存 k/n 对」；
- `_open_cross_dup_dialog()`：
  - 扫描进行中（`mw._scan_manager.is_running` 或 `mw.scan._enumerating`）直接拒绝并提示；
  - 对话框内「扫描候选」启动 worker；「取消扫描」置 Event；「扫描中」重复触发被忽略；
  - 收到结果：错误/取消给可读提示；成功 `dlg.set_results(groups, meta)` 并在日志写入分组/范围/只读声明；
  - 对话框 `accept()` 的 pending 请求（`open_library` / `quarantine`）一律在 `exec()` 返回后才处理
    （`open_library` 转 `_apply_cockpit_request({"kind": "open_root", ...})`；
    `quarantine` 转 `_apply_cross_dup_quarantine(members)`），模态期间不 `set_folder`；
  - `dlg.finished` 与 `exec()` 返回后均取消并停止 worker。

### 6.3 逐库隔离硬校验与执行（`_apply_cross_dup_quarantine`）

**拒绝路径（任一成员校验失败则整批拒绝，不改任何文件）**：

1. 安全模式开启：不移动、不写任何库，提示「安全模式开启，跨库查重不执行移动」；
2. 扫描进行中：拒绝并提示；
3. 成员必须：高置信证据（`is_high_confidence_evidence`）、非弱组（`group_weak` 假）、非 weak 证据；
4. 成员 `stale=True` → 拒绝并提示「文件已变化，请重新扫描」；
5. 目标曲库 `inspect_library(root).status == "在线"`（目录 + 状态库健康）；
6. `rel_path` 必须为相对路径（拒绝绝对路径/盘符），且 `(root.resolve() / rel_path).resolve()`
   必须仍在 `root.resolve()` 内（`relative_to` 校验）；符号链接拒绝；
7. 目标文件必须存在且为普通文件；`LibraryDB.read_track(root, rel)` 必须存在；
8. **再次实时 stat** 与 DB `tracks.size / mtime` 比对（`MTIME_TOL`）；不一致 → 拒绝并提示重新扫描；
9. **可写探测**（`_cross_dup_target_writable(root)`）：目标根目录、`.soniccheck`、`library.db`
   权限位与 `os.access(W_OK)` 均需可写，并用 SQLite `BEGIN IMMEDIATE` + `ROLLBACK` 探测；
   任一不通过整批拒绝且不移动任何文件。

**逐库确认与执行**：

- 按 `library_root.resolve()` 分组；确认框文案：
  `将把以下 N 个文件移入 <曲库名>/_待清除/；不删除，可在该库撤销；其他曲库不受影响。`
  + 文件清单 + 「确认后将切换到该曲库并清空当前界面结果；其他曲库的文件与状态库不会被改动。」
- 用户逐库确认后：`mw.set_folder(target_root)` → 校验 `mw._current_folder` 一致 →
  `mw._open_library()` 再确认状态库可用 → 复用既有 `_run_quarantine(paths)`（移入该库 `_待清除/`、
  写 journal batch、record_restore_map、清标记、清当前结果）；
- 每库独立 batch / restore map；完成后 `mw._refresh_restore_enabled()`；
- 不跨库移动：未选中的其他曲库文件与状态库不触碰；目标库可通过既有「还原清除」或「撤销上一批」回滚。

## 七、边界与失败模式

| 情况 | 行为 |
|---|---|
| 跨库查询存在离线/未扫描/坏库 | 不抛异常；摘要分开统计 `已搜索 N 个在线库 / M 首；离线 X；未扫描 Y；读取失败 Z`；tooltip 明细 |
| 跨库查询达到每库行数/耗时上限 | 返回部分结果 `partial=True`，`limit_notes` 写明曲库与上限，面板摘要与 tooltip 明示；取消时提示「跨库筛选已取消（只读，未改动任何文件）」 |
| 跨库查询命中超过 limit | 摘要明示「结果已达上限 N 首，已截断，仅显示前 M 首」（limit 默认 100、clamp 1..500） |
| 跨库查重达到每库行数/耗时上限 | 返回部分结果，`meta.partial=True`、`limit_notes` 说明，面板摘要明示具体原因 |
| 无在线已扫描曲库 | 不调用 AI，提示可读原因 |
| AI 未配置/超预算/解析失败/请求异常 | 提示可读错误并记日志，不执行跨库过滤 |
| 当前目录无常驻状态库 | AI 翻译不缓存（不新建库/目录） |
| 跨库查重缓存版本/大小/mtime 不符 | 不产生对应高置信证据（hash/fingerprint）；signature 走 deduper 退化保护 |
| 声纹缓存超过 `CROSS_FP_MAX` | 跳过全量声纹比对，`meta.fp_skipped_reason` 说明，其余证据照常 |
| 签名候选对超上限/取消 | 返回部分结果，`meta.partial=True`；取消为 `meta.cancelled=True` |
| 磁盘文件变化 | 成员 `stale=True`，UI 标「文件已变化，请重新扫描」且禁止处置；处置前实时 stat 再校验 |
| 弱同名 | 默认隐藏，可显示但禁止处置（UI 禁用 + 控制器拒绝） |
| 越界/绝对路径/符号链接 | 拒绝且不改文件 |
| 状态库不可写 / 只读介质 | 可写探测失败，拒绝且不移动文件 |
| 扫描进行中 | 打开跨库查重、扫描候选、隔离处置均拒绝并提示 |
| 安全模式开启 | 不移动文件、不写库，提示「安全模式开启，跨库查重不执行移动」 |
| 确认时取消 | 该库不移动并记日志；已处理的库仍按各自批次可撤销 |
| 隔离后切库提示 | 确认框明示「清空当前界面结果」；其他曲库完全不受影响 |

## 八、验证方式（门禁记录）

```bash
python tests/test_cross_query.py   # 48 项：过滤器等价/边界/目标分类/只读/worker 线程/取消
python tests/test_cross_dupes.py   # 22 项：hash/signature/fingerprint/weak/stale/上限/取消/坏库/只读
python tests/test_cross_ui.py      # 43 项：CockpitDialog AI 筛选与结果、CrossDupDialog 弱显隐/按钮、控制器扫描/逐库隔离/拒绝路径/还原
python tests/test_cross_polish.py  # 15 项：v3.0-5 每库行数/耗时上限、partial/limit_notes、进度信号、面板文案、只读
python tests/run_all.py            # 38 个测试套件全绿
python dev/audit_slots_dynamic.py  # 60 个用户入口无异常
python tests/test_slot_refs.py     # 槽链静态审计通过（31 类 362 方法；登记 _ProgressRelay）
python dev/bench_cross.py --out docs/reviews/bench_cross_v3.0-5.md
# 3×10k 合成库：查询约 3.45s；查重默认约 21.85s / 声纹超限约 22.99s；峰值 41–97 MiB；三场景全过
```

不变量校验：`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`、`core/analyzer.py` 零改动；
所有跨库扫描前后状态库字节/mtime 不变（测试断言只读）。基准数字因机器/磁盘而异，
夹具、判定口径与报告在 `docs/reviews/bench_cross_v3.0-5.md` 可复现对比。

## 九、相关决策与文档

- DEC-021（v2.5.0 开工拍板：D-06～D-09 按推荐 A 执行）；
- DEC-022（v2.5.0 不可变 Release 漏传附件 → 发布代码相同的 v2.5.1 补档版；tag 永不复用）；
- D-06 跨库 NL 查询范围 / D-07 逐库处置 / D-08 证据分层与展示 / D-09 复用缓存不自动计算；
- [MULTI_LIBRARY.md](MULTI_LIBRARY.md)（多曲库/驾驶舱/便携模式）、[AI_ASSIST.md](AI_ASSIST.md)
  （自然语言查询能力与隐私边界）、[ARCHITECTURE.md](ARCHITECTURE.md)（模块分层与数据流）。