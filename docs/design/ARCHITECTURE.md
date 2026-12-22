# 架构总览

> 一句话：分层清晰、core 无 Qt、状态落 SQLite、破坏性操作一律「计划 → 预览 → 确认 → 执行」。
> 想知道某个功能怎么工作，先查这里的模块职责与数据流，再去对应设计书。

## 一、目标与非目标

**目标**

- 引擎（`core/`）可独立测试、可被 CLI 直接调用，不依赖 GUI；
- 状态可持久化：扫描结果、变更记录、人工决定、AI 结论都落库，跨会话可用；
- 所有写文件操作**可预览、可撤销、不覆盖**；
- 外部依赖（网络、ffmpeg、AI）失败时降级，不阻塞主流程。

**非目标**

- 不做跨平台（仅 Windows：`os.startfile`、DPAPI、8.3 短名等都是 Windows 语义）；
- 不做云同步 / 多用户；
- 不做真删除（文件只进隔离区，删除由用户手动完成）；
- 不绕过任何 DRM（见 `LEGAL_DISCLAIMER.md`）。

## 二、分层与依赖规则

```
        main_window.py            ← 布局、信号接线、状态记忆、转发
              │
   ┌──────────┴──────────┐
   │                     │
app_controllers.py     widgets/      ← 业务控制器 / 界面组件
   │                     │
   ├─────────┬───────────┤
   │         │           │
threads/   core/      models/        ← 调度 / 引擎 / 数据模型
             │
          sqlite3 / numpy / ffmpeg / urllib
```

**硬规则**

| 规则 | 违反后果 |
|---|---|
| `core/` 不 import PyQt6 / widgets / main_window | 引擎无法独立测试、CLI 起不来 |
| `threads/` 只依赖 `core/` 与 `models/` | 跨线程 UI 竞态 |
| `widgets/` 不直接写文件、不直接调引擎的写操作 | 破坏「预览→确认」纪律 |
| 跨线程 UI 动作一律 `pyqtSignal` 回主线程 | `QTimer.singleShot` 在普通线程永不派发（P-007） |
| 后台线程不写库（SQLite 连接不跨线程） | 写锁竞争；指纹/AI 结论由主线程落盘 |

## 三、模块职责

### 入口与窗口

| 文件 | 职责 |
|---|---|
| `main.py` | GUI 与 CLI 两条入口；CLI 不 import PyQt6；闪退日志钩子 |
| `main_window.py` | 三栏布局、信号接线、QSettings 状态记忆、方法转发、`APP_VERSION` |
| `app_controllers.py` | **最厚的一层**：`ScanController`（扫描链、标记刷新、采用覆盖应用）、`FileOpsController`（文件操作链、撤销、报告、待处理队列、AI 建议复核、回执中心 `on_receipts` / 共享撤销副作用 helper） |
| `widgets/suggestion_review_dialog.py` | AI 重复组保留建议复核对话框（纯视图：7 列表、采用/忽略/撤销信号；不写库、不碰文件系统；v2.4） |
| `widgets/cross_dup_dialog.py` | 跨库重复候选对话框（纯视图：7 列分组树、证据中文标签、弱同名默认隐藏且禁处置；只发扫描/取消/打开库/隔离信号；v2.5） |
| `widgets/receipt_center_dialog.py` | 回执中心对话框（纯视图：批次主表 + 明细勾选、类型/时间/仅可撤销筛选；发 `undo_requested`/`export_requested`/`refresh_requested`；v2.6） |
| `widgets/workbench_window.py` | 非模态工作台（v3.0：左健康卡 + 中四标签页 + 右侧可折叠快捷入口；纯视图只发信号，经控制器复用既有对话框与面板） |
| `widgets/health_panel.py` / `cross_search_panel.py` / `cross_dup_panel.py` / `receipt_panel.py` | v3.0-1 抽离的四个只读纯视图面板（健康卡 / 跨库查歌 / 跨库查重 / 整理记录）；旧对话框为兼容薄包装 |

### core/（42 个模块，不含 `__init__.py`）

| 分组 | 模块 | 职责 |
|---|---|---|
| 判定 | `analyzer` | 假无损三规则 + 六维评分（**冻结区**）；`ENGINE_VERSION` |
| 扫描 | `scanner` | 递归枚举（含 `.m4p`），排除 `_待清除` / `*_安全输出` / `.soniccheck` |
| | `sentinel` | 新歌哨兵：只读增量检测、缓存命中判定、新歌标记与快照（v2.2.0 B） |
| | `drm` | DRM 合规识别：`.m4p` / MP4 加密采样项，只鉴定不解锁（v2.2.0 D） |
| 状态库 | `library_db` | SQLite 状态表（含 `decision_log`）+ schema 6 迁移/强制备份 + 损坏自愈；只读健康卡与跨库查歌（v2.3.0 C） |
| | `incremental` | 缓存命中判定、quick_hash、ResultItem 往返 |
| | `journal` | append-only 记账、按批次/条目级撤销（v2.6 `entry_ids` 可选） |
| | `marks` | 六类标记生成、决策记忆、队列；重复组协调 helper（v2.4） |
| | `decisions` | 统一决策账本上层封装：记录/读取/effective override/标记决定批次（v2.6；Qt-free、不写 SQL） |
| | `dupkeep_decisions` | 重复保留决策：建议 v2 校验、采用/忽略/撤销改成读 `decision_log`、兼容 v2 视图（v2.4/v2.6；Qt-free、不写 SQL） |
| | `receipts` | 回执聚合（journal + decision_log）、批次/条目级撤销计划与执行、md/csv/html 导出（v2.6；Qt-free、不写 SQL） |
| 多曲库 / 便携（v2.3.0 C） | `user_paths` | 配置目录解析、`SONICCHECK_CONFIG_DIR` 隔离、便携模式启用/关闭与指针（v3.0 `_PORTABLE_FILES` 增 `credential_vault.json`） |
| | `portable_vault` | v3.0 便携凭据保险箱：惰性 `cryptography` AES-256-GCM + scrypt（显式 `maxmem=64MiB`）、JSON v1、`vault_status/encrypt_key/decrypt_key/change_password`；缺组件禁用不降级（见 [PORTABLE_VAULT.md](PORTABLE_VAULT.md)） |
| | `library_registry` | `libraries.json` 多曲库注册表（原子写、坏 JSON 当空表） |
| | `cockpit` | 健康卡聚合、跨库查歌、目标分类与跨库过滤（只读、离线/未扫描/损坏不抛错；v2.5 扩展） |
| | `query_filters` | 自然语言查询过滤器纯函数（keyword/格式/阈值/limit；单库与跨库共用等价口径，v2.5） |
| | `cross_dupes` | 跨库重复候选只读发现：hash/signature/fingerprint/weak_name 分层 + stale 校验 + 每库限额/进度/取消（v2.5/v3.0-5） |
| 去重 | `deduper` | 三路并查（标签 / 内容签名 / 声纹）、隔离区计划 |
| | `fingerprint` | chromaprint 采集、分片倒排比对 |
| 文件操作 | `renamer` | 改名计划（支持 `stem_fn`）+ 统一执行器 |
| | `tag_writer` | 标签写回（mutagen）+ 写前备份 + 写后校验 + 恢复（v2.2.0 A1） |
| | `organizer` | 目录归整 + m3u8 歌单导出（v2.2.0 A2） |
| | `tag_renamer` | 标签改名、文件名净化 |
| | `playlist` | 歌单解析与复制 |
| | `unlock` / `qqmusic_key` | 格式解锁、QQ 密钥（DPAPI） |
| AI | `ai_advisor` | 灰区预筛、指标行、六项能力的请求/解析（v2.3.0 E 新增三项） |
| | `spectrum_png` | 频谱概要 PNG 渲染（纯标准库 zlib/struct，多模态裁决用，v2.3.0 E） |
| | `ai_client` / `ai_budget` / `ai_config` / `ai_providers` / `dpapi` | 客户端（provider-aware 鉴权）、预算护栏（含图片 token）、配置 v2/密钥状态、Provider 预设与能力（v3.0-4）、凭据加密 |
| 导出 | `csv_exporter` / `html_report` / `change_report` | CSV、HTML 证据报告、批次变更报告（v2.6 计入 decision_log） |
| 杂项 | `quality_marks` / `ffmpeg_locator` / `fsutil` / `update_check` | 质量标记文本、ffmpeg 定位、歌词伴随、更新检查 |

### models/ 与 threads/

- `models/result_item.py`：`ResultItem` —— 一行的全部数据（判定 + `detail` 原始结果 +
  缓存键字段 `from_cache` / `file_size` / `file_mtime` / `quick_hash`）；
  状态含 `done` / `error` / `cancelled` / `drm`（`STATUS_DRM`）。
- `threads/scan_worker.py`：单文件 `QRunnable`；**命中缓存时零 ffmpeg**。
- `threads/scan_manager.py`：独立 `QThreadPool` 调度、协作式取消、进度结算。

## 四、关键数据流

### 扫描

```
选择文件夹
  → _EnumWorker（后台枚举，避免万级曲库卡 UI）
  → _on_files_enumerated：清空旧结果；先 inspect_drm 分区
       DRM → ResultItem(STATUS_DRM) 直接进结果表/内存（不进 analyzer、不调 ffmpeg）
       普通音频 → 灌入 pending 行
  → _lookup_cache：逐文件查 tracks + decide()
       命中 → 缓存行交给 ScanWorker，直接重建 ResultItem
       未命中 → ScanWorker 跑 analyze_file
  → on_file_done（主线程）：新结果 upsert_track
  → on_scan_finished：end_batch + refresh_marks（文件级标记，O(n)）
       + register_library（有状态库时自动登记多曲库注册表，失败静默；v2.3.0 C）

### 文件操作（改名 / 去重 / 隔离区）

```
_pick_scope（选范围）→ build_*_plan（生成计划，不动文件）
  → 对话框预览（含跳过项）→ 用户确认
  → execute_*_plan（逐条执行，单条失败不中断）
  → record_ops 落 journal（+ 缓存键同步）
  → UI 同步（表格行、汇总、还原按钮可用性）

# 整理闭环（v2.2.0 A）：结果表「整理 ▾」
  ├─ 写回标签：TagWriteDialog → build_write_plan → 预览 → execute_write_plan
  │    （备份到 .soniccheck/tag_backups/batch_<id>/ → 临时副本写入校验 → 原子替换）
  │    → record_tag_writes（journal tag_write，reason 带 post_sha256）
  │    → refresh_track_cache（更新 tracks 键/meta，清空 content_hash）
  ├─ 归整目录：输入模板 → build_organize_plan → 预览 → execute_organize_plan
  │    → journal organize（撤销走反向移动 + 缓存键同步）
  └─ 导出 m3u8：export_m3u8 → 不覆盖已有文件
```

### 撤销（v2.6 回执中心）

```
主窗口「撤销上一批」：last_undoable_batch → build_undo_plan（倒序，冲突跳过）
  → 确认 → begin_batch("undo") 备份 → execute_undo → 共享 _finish_undo_side_effects
回执中心「整理记录…」（on_receipts → ReceiptCenterDialog，仅当前库）：
  list_receipt_batches（batches + journal + decision_log 聚合）
  → 选中批次 set_detail；可勾选 ok/reversible/未撤销 条目（不勾选=整批）
  → build_receipt_undo_plan（journal 走 entry_ids；decision 走 decision_undo_check）
  → 预览确认（数量/跳过原因/不连锁后续批次）→ execute_receipt_undo
     ├─ journal_plan 非空：begin_batch("undo") 备份 + execute_undo(entry_ids=...)
     └─ 纯决定：begin_batch("undo", backup=False) + undo_decision_entry / redo_decision_entry
  → _finish_undo_side_effects（原批 restore 只补本次成功选中条目回 restore_map；刷新还原按钮）
  → 刷新结果表标记（db.list_marks 重建）与对话框；export_receipt 导出 .md/.csv/.html（撞名 (n)）
```

### 多曲库 / 驾驶舱（v2.3.0 C；v2.4 下钻）

```
扫描完成（有状态库）→ register_library → libraries.json（active_config_dir）
顶栏「曲库驾驶舱」→ CockpitDialog（纯视图）
  ├─ 刷新 → collect_cockpit → 各库只读 read_health → 健康卡表（离线/未扫描显示 —，v2.4）
  ├─ 登记当前 / 移除所选 / 打开所选 → library_registry / touch_library / set_folder
  ├─ 跨库查歌 → query_across_libraries → LibraryDB.read_search（只读 URI）
  ├─ AI 语义筛选（v2.5）→ 确认/预算 → _AIWorker 翻译 filters（只发查询句+字段说明）
  │    → 主线程写当前库 ai_cache → _CrossQueryWorker → query_across_libraries_filtered → 7 列展示
  ├─ 跨库查重…（v2.5）→ pending accept → _open_cross_dup_dialog → CrossDupDialog
  │    ├─ _CrossDupWorker → find_cross_duplicates（只读缓存分层证据）→ 分组树/弱同名隐藏
  │    └─ 选中高置信成员 → 关闭后 _apply_cross_dup_quarantine：逐库确认 → set_folder
  │         → _open_library → _run_quarantine（目标库 _待清除/，独立 batch/restore map）
  ├─ 打开待处理 / 激活健康行 → open_pending_requested / open_track_requested（v2.4）
  │    → 仅记 pending → accept() → exec() 返回后 _apply_cockpit_request：
  │      扫描中拒绝 / 离线提示 / set_folder / on_marks / select_path / read_track 只读详情
  ├─ 便携模式开关 → MainWindow.apply_portable_mode → enable/disable_portable
  │    + QSettings 在注册表 ↔ <曲库>/.soniccheck/config/settings.ini 间迁移
  └─ 启动后 _check_portable_ai_key → key_status/fingerprint → 非阻塞提示条（每机一次，v2.4）
```

### AI（v2.3.0 E 扩展；v2.4 建议复核闭环）

```
on_ai(action) → 读配置（未配置只提示）
  → 灰区预筛 / 范围选择 / 重复组分组 / 查询输入 → 缓存过滤 → 预算计划
  → 预览确认（超上限拒绝）→ _AIWorker 后台批量
  → 主线程解析 → 写 ai_cache → 展示（队列 AI 列 / 对话框 / 改名计划 / 查询清单）
  └─ dupkeep（v2.4；v2.6 迁账本）→ validate_suggestion(v2) → SuggestionReviewDialog（纯视图）
       → 采用二次确认 → adopt_suggestion → begin_batch("decide", backup=False)
       → LibraryDB 单事务替换 marks + 写 decision_log（ai_dupkeep_adopt/ignore；before 带 marks_snapshot）
       → 忽略 / 撤销（decision_log + 快照恢复 marks；无快照拒绝并说明）→ finally 按 list_marks 刷新主表
```

### 决策账本与回执（v2.6.0，详见 [RECEIPTS.md](RECEIPTS.md)）

```
标记决定：MarksDialog → on_marks → begin_batch("decide", backup=False)
  → apply_mark_decisions_batch（单事务写 decision_log + 更新 marks；失败整批回滚）
schema 5→6：open() → _upgrade_schema → backup(strict=True) → BEGIN IMMEDIATE 建表/迁移旧 dupkeep_decision/version
  → 失败 rollback 抛 MigrationError（非 DatabaseError，不隔离重建）；有效旧项归入 decide 批次并删旧键
回执中心：ReceiptCenterDialog 纯视图 → on_receipts 预览确认 → execute_receipt_undo → 共享 helper 刷新
```

### 工作台与便携凭据（v3.0.0，详见 [WORKBENCH.md](WORKBENCH.md) / [PORTABLE_VAULT.md](PORTABLE_VAULT.md)）

```
顶栏「工作台」→ FileOpsController.on_workbench → 非模态 WorkbenchWindow（已开则激活复用）
  左 HealthPanel / 中 四标签（总览 · 跨库查歌 · 跨库查重 · 整理记录）/ 右可折叠快捷入口
  只读刷新：collect_cockpit + 当前库 count_marks/count_ai_cache + list_receipt_batches（不新建库）
  信号 → 控制器 _workbench_* → 既有服务（_apply_cockpit_request / _execute_cross_search /
         _cockpit_ai_query / _begin_cross_dup_scan / _apply_receipt_undo / on_marks / on_ai("dupkeep")）
MainWindow.set_folder 真正切库后 folder_changed.emit → _on_workbench_folder_changed 刷新
便携凭据：enable_portable 复制 credential_vault.json（目标已存在不覆盖）
  key_status()=="vault_locked" → VaultLockedBar 非阻塞提示 → on_unlock_ai_vault（最多 3 次口令）
  → 会话内存 _vault_password/_vault_key；保存设置同步重加密或明确确认关闭；退出/关闭便携清空
```

## 五、线程模型

| 工作 | 在哪 | 取消方式 |
|---|---|---|
| 目录枚举 | `QThreadPool` 全局池（`_EnumWorker`） | 无（快） |
| 逐文件分析 | 独立 `QThreadPool`（`ScanManager`） | 置 `threading.Event`，worker 在阶段边界退出，ffmpeg 子进程被 kill |
| 声纹采集 | 全局池（`_FingerprintWorker`） | 置 Event |
| 声纹比对 | 全局池（`_MatchWorker`） | 置 Event + 进度对话框 |
| AI 请求 | 全局池（`_AIWorker`） | 置 Event |
| 写库 | **只在主线程** | — |

**铁律**：worker 只发信号，主线程做 UI 与写库；worker 需要读库时自己开独立只读连接。

## 六、配置与状态存储（三处，别搞混）

| 位置 | 存什么 | 谁管 |
|---|---|---|
| **QSettings**（Windows 注册表；便携模式为 `<曲库>/.soniccheck/config/settings.ini`） | 窗口几何、扫描参数、质量标记文本、最近文件夹、表格列宽 | `main_window.py` |
| **`<曲库根>/.soniccheck/library.db`** | 分析缓存、变更日志、批次、标记、决策账本 `decision_log`、AI 结论缓存；同目录另有 `tag_backups/`（写标签备份）、`sentinel_snapshot.json`（新歌已见快照）、便携模式下的 `config/`（v2.3.0 C） | `core/library_db.py`、`core/tag_writer.py`、`core/sentinel.py`、`core/user_paths.py` |
| **`~/.soniccheck/`** | AI 配置（key 走 DPAPI）、便携凭据保险箱 `credential_vault.json`（v3.0）、QQ 密钥库、崩溃日志、CLI 日志、多曲库注册表 `libraries.json`、便携指针 `portable_root.txt`、便携凭据提示指纹 `portable_key_notice.json`（v2.4；便携模式下 AI 配置/保险箱/注册表/设置迁到 `<曲库>/.../config/`） | `core/ai_config.py`、`core/portable_vault.py`、`core/library_registry.py`、`core/user_paths.py` 等 |

曲库状态库与便携配置**随曲库走**（换盘符 / 换机器仍有效）；`~/.soniccheck/` 是本机全局。
`SONICCHECK_CONFIG_DIR` 可整体替换本机配置目录（测试/巡检隔离）。

## 七、关键决策与约束

| 约束 | 出处 |
|---|---|
| 判定口径冻结（只增不改），改口径须 `ENGINE_VERSION` 递增 + 新旧全字段比对 diff=0 | DEC-001 |
| 标记 ≠ 删除；文件只进隔离区，可还原 | DEC-005、批 1 |
| DRM 只鉴定不解锁、只提示合规渠道；新歌哨兵只读不自动改文件 | DEC-012、DEC-017 |
| 写标签用 mutagen：写前备份、写后校验、撤销校验 `post_sha256`；目录归整不覆盖 | DEC-017 |
| AI 只建议不执行，不进判定不进评分 | DEC-013 |
| 多曲库只读统计、不合并状态库；便携模式只写配置目录与指针，不动音频 | DEC-018、[MULTI_LIBRARY.md](MULTI_LIBRARY.md) |
| v2.4 决策落点（历史）：`ai_cache(kind='dupkeep_decision')`、schema 5；采用 AI 保留建议只改保留项与待处理标记并协调 marks，不移动/删除/改名文件；决策路径不建文件备份 | DEC-019 |
| v2.6 决策账本 `decision_log`（schema 6）：人工决定与文件操作统一回执；`decide`/纯决定撤销 `backup=False`；批次+条目级撤销按当前状态校验、冲突跳过；不连锁后续批次；不做多步任务单 | DEC-023、[RECEIPTS.md](RECEIPTS.md) |
| v3.0 工作台非模态只读复用；便携凭据 scrypt+AES-GCM（`maxmem=64MiB`、惰性 `cryptography`、缺组件禁用不降级）；AI Provider/视觉能力与发送预览；跨库每库限额/进度/取消 | DEC-025、[WORKBENCH.md](WORKBENCH.md)、[PORTABLE_VAULT.md](PORTABLE_VAULT.md)、[CROSS_LIBRARY.md](CROSS_LIBRARY.md) |
| journal 只追加，撤销写反向记录（撤销的撤销 = 重做） | 批 0 |
| 缓存键绑 `ENGINE_VERSION` 与 `analyze_seconds`，参数变了必须重算 | 批 0 |
| 路径一律存相对曲库根（tracks）/ 绝对（journal）；跨层传路径统一 `resolve()` | 批 0、P-021 |

## 八、改动指引

| 我要改… | 先看 |
|---|---|
| 判定 / 评分 | `core/analyzer.py` + **必须**跑 `dev/compare_new_vs_legacy.py`；递增 `ENGINE_VERSION` |
| 扫描 / 缓存 | [STATE_LIBRARY.md](STATE_LIBRARY.md) |
| 表结构 | [DATA_MODEL.md](DATA_MODEL.md)（改完递增 `SCHEMA_VERSION` + 写 `_migrate`） |
| 标记 / 队列 / 隔离区 | [MARKS.md](MARKS.md) |
| 决策账本 / 回执中心 / 回执导出 | [RECEIPTS.md](RECEIPTS.md) + [DATA_MODEL.md](DATA_MODEL.md) |
| 标签写回 / 目录归整 / m3u8 | [TAG_ORGANIZE.md](TAG_ORGANIZE.md) |
| 新歌哨兵 | [SENTINEL.md](SENTINEL.md) |
| DRM 合规识别 | [DRM_DETECT.md](DRM_DETECT.md) |
| 多曲库 / 驾驶舱 / 便携模式 | [MULTI_LIBRARY.md](MULTI_LIBRARY.md) |
| 工作台窗口（v3.0） | [WORKBENCH.md](WORKBENCH.md) |
| 便携凭据保险箱（v3.0） | [PORTABLE_VAULT.md](PORTABLE_VAULT.md) |
| 跨库查询 / 查重（v2.5 / v3.0-5 限额） | [CROSS_LIBRARY.md](CROSS_LIBRARY.md) |
| 声纹 | [FINGERPRINT_CACHE.md](FINGERPRINT_CACHE.md) |
| AI | [AI_ASSIST.md](AI_ASSIST.md) |
| 表格 | `widgets/result_model.py`（Model/View）+ `dev/bench_table.py` 基准 |
| 新增用户入口 | `main_window.py` 接线 + `dev/audit_slots_dynamic.py` 登记 + `tests/test_slot_refs.py` 的 `LOCAL_FILES` 登记新类 |

## 九、验证方式

```bash
python tests/run_all.py              # 38 套件，必须全绿
python dev/audit_slots_dynamic.py    # 60 个用户入口，必须无异常
python tests/test_slot_refs.py       # 槽链静态审计（31 类 362 方法）
python dev/bench_cross.py            # 3×10k 跨库基准（报告 docs/reviews/bench_cross_v3.0-5.md）
python dev/compare_new_vs_legacy.py  # 仅在动判定口径时（缺 samples/ 时自动合成样本）
```

改动涉及性能时：`python dev/bench_table.py`（表格）、`python dev/bench_rc4.py`（解锁）。
