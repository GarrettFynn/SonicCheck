# 工作台窗口（v3.0.0 批 10）

> 一句话：一个**非模态**窗口把「多曲库总览 / 跨库查歌 / 跨库查重 / 整理记录」四个只读面板聚在一起，
> 右侧提供待处理与 AI 建议的直达入口；所有动作仍经控制器与既有对话框，工作台本身不写文件、不写状态库。
> 代码位置：`widgets/workbench_window.py`（壳）、`widgets/health_panel.py`、`widgets/cross_search_panel.py`、
> `widgets/cross_dup_panel.py`、`widgets/receipt_panel.py`（v3.0-1 抽离的纯视图面板）、
> `app_controllers.py`（`on_workbench` / `_workbench_*` 接线）、`main_window.py`（`folder_changed` 信号与顶栏入口）。
> 相关文档：[ARCHITECTURE.md](ARCHITECTURE.md)、[MULTI_LIBRARY.md](MULTI_LIBRARY.md)、
> [CROSS_LIBRARY.md](CROSS_LIBRARY.md)、[RECEIPTS.md](RECEIPTS.md)。

## 1. 目标与非目标（D-16）

**目标**

- 用非模态 `WorkbenchWindow` 统一承载 v2.3～v2.6 的只读整理视图，减少模态对话框来回切换；
- 复用既有控制器服务与 v3.0-1 抽离的只读面板，不复制业务逻辑；
- 主窗口、结果表与扫描链保持原样；切库仍由主窗口 `MainWindow.set_folder` 控制；
- 旧 `CockpitDialog` / `CrossDupDialog` / `ReceiptCenterDialog` 保留为兼容入口或薄包装。

**非目标**

- 不合并多个曲库的 `library.db`；不在工作台内切库/扫描/移动文件；
- 不重写 `MarksDialog` / `SuggestionReviewDialog` 的交互，只做直达入口；
- 不新增 `library.db` 表（仍 `SCHEMA_VERSION=6`）；不修改判定口径（`core/analyzer.py` 零改动）。

## 2. 窗口结构（`WorkbenchWindow`）

- 非模态 `QMainWindow`（`Qt.WindowType.Window`），默认 1320×820、最小 1040×640；
- 标题：`SonicCheck 工作台 — 跨库总览 / 查歌 / 查重 / 整理记录`；
- 顶部条：标题、当前曲库路径（可选中复制）、`刷新` 按钮、`收起侧栏 / 展开侧栏` 按钮；
- 三栏 `QSplitter`（默认宽度约 340 / 720 / 230，左右不折叠为 0）：
  1. **左侧**：`HealthPanel` —— 曲库健康卡表与下钻动作（打开所选、打开待处理队列、登记当前曲库、
     移除所选、刷新、切到跨库查重标签页）；
  2. **中间**：`QTabWidget` 四个标签页：

     | 标签页 | 面板 | 内容 |
     |---|---|---|
     | 总览 | `_build_overview_tab` | 当前曲库、健康摘要、待处理标记数、AI 保留建议缓存数（只读文本） |
     | 跨库查歌 | `CrossSearchPanel` | 关键词查歌 / AI 语义筛选（只读跨库查询，支持取消、每库限额与部分结果提示） |
     | 跨库查重 | `CrossDupPanel` | 跨库重复候选扫描/取消、阶段进度、结果分组树与逐库隔离入口 |
     | 整理记录 | `ReceiptPanel` | 当前曲库回执批次列表、批次明细、条目级/整批撤销与导出 |

  3. **右侧可折叠侧栏**（`WorkbenchSidePanel`，`set_right_collapsed` / `is_right_collapsed`）：
     待处理队列摘要与「打开待处理队列」、AI 建议缓存摘要与「打开 AI 建议复核」，
     底部注明「快捷入口复用既有对话框，只读面板不直接写库/改文件」。

- `set_health_rows` / `set_current_library` / `set_summary(health_summary, pending_count, ai_count, ai_ready)`
  由控制器喂数据；`set_summary` 只做展示，不计算业务口径；
- 控制器兼容转发方法：`set_search_notice`、`set_search_results`、`set_cross_dup_scanning`、
  `set_cross_dup_notice`、`set_cross_dup_progress`、`set_cross_dup_results`、
  `set_receipts_context`、`set_receipts`。

## 3. 信号与职责边界

`WorkbenchWindow` 只发信号，不访问文件系统、不写状态库：

| 信号 | 触发 | 控制器处理 |
|---|---|---|
| `refresh_requested()` | 顶栏刷新 / `HealthPanel.refresh_requested` / `showEvent` 兜底 | `_workbench_refresh` |
| `open_root_requested(str)` | 健康卡「打开所选」/ 查重结果「打开曲库」 | `_workbench_open_root` → `_apply_cockpit_request({"kind":"open_root"})` |
| `open_pending_requested(str)` | 健康卡「打开待处理队列」 | `_workbench_open_pending` |
| `register_requested()` | 健康卡「登记当前曲库」 | `_workbench_register`（`register_library`） |
| `remove_requested(str)` | 健康卡「移除所选」 | `_workbench_remove`（确认后 `unregister_library`，不删文件） |
| `search_requested(str)` | 跨库查歌关键词 | `_workbench_search` → `_execute_cross_search` |
| `ai_query_requested(str)` | 跨库 AI 语义筛选 | `_workbench_ai_query` → `_cockpit_ai_query` |
| `open_track_requested(str,str)` | 跨库查歌结果激活 | `_workbench_open_track`（只读定位/详情） |
| `cross_dup_scan_requested()` / `cross_dup_cancel_requested()` | 查重扫描/取消 | `_workbench_cross_dup_scan` / `_workbench_cross_dup_cancel` |
| `cross_dup_quarantine_requested(list)` | 查重结果逐库隔离 | `_workbench_quarantine` → `_apply_cross_dup_quarantine` |
| `receipts_undo_requested(int,list)` | 回执面板撤销 | `_workbench_receipts_undo` → `_apply_receipt_undo` |
| `receipts_export_requested(int,str)` | 回执面板导出 | `_workbench_receipts_export` → `_export_receipt_to` |
| `receipts_refresh_requested()` | 回执面板刷新 | `_workbench_refresh_receipts` |
| `pending_queue_requested()` | 右侧待处理队列按钮 | `_workbench_open_marks` → `on_marks()`（既有 `MarksDialog`） |
| `ai_suggestions_requested()` | 右侧 AI 建议复核按钮 | `_workbench_open_ai_suggestions` → `on_ai("dupkeep")`（既有流程/对话框） |
| `closed()` | `closeEvent` | `_workbench_on_closed`（取消在途只读任务，窗口隐藏，不影响主窗口） |

- 窗口 `showEvent` 会主动 `refresh_requested.emit()` 作为漏信号兜底；
- 主窗口 `closeEvent` 调 `ops.close_workbench()` 并联动关闭工作台；关闭工作台本身不退出主窗口。

## 4. 主窗口信号与入口

- `MainWindow.folder_changed = pyqtSignal(str)`：`set_folder(folder)` 在 `changed = folder != self._current_folder`
  时才发出（位于既有清空结果 / 关闭旧库逻辑之后）；`set_folder` 既有清空/关闭库行为不变；
- 控制器在初始化时把 `mw.folder_changed` 接到 `_on_workbench_folder_changed`，工作台隐藏时也同步刷新数据；
- 顶栏新增「工作台」按钮 `btn_workbench` → `on_workbench` → `FileOpsController.on_workbench`；
- `on_workbench` 首次创建 `WorkbenchWindow(mw)` 并连接全部信号，之后再次点击只 `show/raise_/activateWindow`
  并刷新，**不重复创建**；`_workbench_alive["open"]` 标记当前是否打开；
- 主窗口 `_restore_state` / 便携模式切换后的刷新逻辑只更新 AI 菜单状态，不改变主窗口扫描链。

## 5. 只读面板与旧对话框兼容

- v3.0-1 抽离的四个纯视图面板：
  - `HealthPanel`（健康卡表与动作信号）；
  - `CrossSearchPanel`（关键词查歌 / AI 语义筛选、结果表 7 列、截断与部分结果提示）；
  - `CrossDupPanel`（分组树 7 列、扫描/取消/打开库/隔离信号、`set_progress` 阶段进度、弱同名默认隐藏）；
  - `ReceiptPanel`（批次主表 + 明细、筛选、撤销/导出信号）。
- 面板只调用自身展示接口并发信号，不直接读写文件/状态库；
- 旧对话框作为薄包装保留：`CockpitDialog`、`CrossDupDialog`、`ReceiptCenterDialog` 仍由原入口创建，
  与工作台共用同一面板与同一控制器 helper，保证同一数据在两处显示一致；
- 面板不新增后台线程：跨库查重/查询任务由控制器 worker 执行，经 `_ProgressRelay`（queued 到主线程）
  或信号回主线程更新 UI。

## 6. 刷新与数据边界

`FileOpsController._workbench_refresh` 的数据来源全部只读：

1. `collect_cockpit(extra_roots=[cur], current_root=cur)` → `set_health_rows`；
2. `set_current_library(cur)`；
3. `_cross_query_cache_db(cur)`：仅当当前目录已有健康 `library.db` 时复用 `mw._open_library()`，
   **绝不新建库/目录**；读取 `count_marks("pending")` 与 `count_ai_cache("dupkeep")`（SQL 在 `core/library_db.py`）；
4. `set_summary(...)`：健康摘要取 `health_panel.summary_label.text()`，AI 可用性取 `_load_ai_cfg().ready`；
5. `set_receipts_context(库名, 根路径)` + `_workbench_refresh_receipts(silent=True)`：
   `list_receipt_batches(db, limit=200)`，无健康库时返回空表。

`limit` / 进度 / 取消的跨库接口细节见 [CROSS_LIBRARY.md](CROSS_LIBRARY.md) 与 v3.0-5 基准报告
`docs/reviews/bench_cross_v3.0-5.md`。

## 7. 失败模式

| 情况 | 行为 |
|---|---|
| 未选择当前曲库 | 总览/侧栏显示「未选择」；`_cross_query_cache_db` 返回 `None`，摘要计数为 `—`，不建库 |
| 当前目录无健康 `library.db` | 回执为空、待处理/AI 缓存计数为 `—`；其他只读跨库面板仍可用 |
| 健康卡/回执读取异常 | 控制器写日志并展示空列表，不弹崩溃、不影响主窗口 |
| 工作台打开时再次点「工作台」 | 激活已存在窗口并刷新，不重复创建 |
| 工作台关闭时有在途查重/AI 查询 | `_cancel_workbench_workers` 置取消标志，结果回主线程后按取消处理；主窗口继续工作 |
| 主窗口切库 | `folder_changed` 驱动工作台刷新；隐藏时也同步，避免旧数据 |
| 主窗口关闭 | 调 `close_workbench()`，取消任务并关闭工作台窗口 |

## 8. 验证

- `tests/test_workbench_ui.py`（31 项，offscreen）：三栏布局/四标签页/侧栏折叠、`showEvent` 兜底刷新、
  `folder_changed` 仅在真正切库 emit、`on_workbench` 打开/复用/关闭不影响主窗口、
  面板数据与独立对话框一致、控制器健康卡/查歌/AI 提示/查重/回执/快捷入口接线；
- `tests/test_readonly_panels.py`、`tests/test_cross_ui.py`、`tests/test_receipts_ui.py` 覆盖面板与旧对话框兼容；
- `dev/audit_slots_dynamic.py` 与 `tests/test_slot_refs.py` 登记工作台入口/类；全量门禁见
  `docs/tasks/TASK_批10_v3.0工作台版.md` 与 `docs/release/release_notes_v3.0.0.md`。