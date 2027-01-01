# 单壳界面设计（Modern Dark，v3.1.0 现状）

> 一句话：v3.1.0 落地后的主窗口「单壳」长什么样——左导航 + 两个页面栈、Modern Dark token/主题、ui_kit 组件、结果表与 Inspector、动作注册表/命令面板/快捷键、Toast 与三态覆盖层，全部按当前代码写实（as-built）。
>
> 来源基线：`main_window.py`、`widgets/`（v3.1.0 发布后，tag `v3.1.0` → `c24bdeb`，`APP_VERSION = "3.1.0"`）。过程稿 `docs/tasks/TASK_ModernDark界面改版.md` 只作背景，本文以代码与 `docs/release/release_notes_v3.1.0.md` 为准。
>
> **v3.1.1 增量（已落代码、尚未发版）**：BL-026 便携模式在工作台健康卡有了可见入口（见 §3）；BL-009 弱提示文字与主按钮白字对比度已达标（见 §5、§边界与失败模式）。两项的防回退门禁分别在 `tests/test_portable_entry_v311.py` 与 `tests/test_theme_p0.py` §2b。

## 目标与非目标

**目标（现状已成立）**

- 一个主窗口壳完成「扫描鉴定 + 总览 / 跨库查歌 / 跨库查重 / 整理记录」全部一级页面切换，左侧 `NavRail` 五项导航，页面本体由 `QStackedWidget` 承载。
- 视觉单源：所有颜色 / 间距 / 圆角 / 字体 / 动效来自 `widgets/theme/tokens.py`，QSS 模板只在内存渲染；窗口代码不写内联 `setStyleSheet`（v3.1.0 已清零 8 处）。
- 交互单源：高频动作统一登记在 `ActionRegistry`；`Ctrl+K` 命令面板与快捷键帮助页都从它读取；`J / K / Enter` 仅在结果表聚焦时生效。
- 结果不弹模态：选中结果行后右侧 `InspectorPanel` 就地展示详情 / 对比 / 只读结果；旧对话框保留兼容入口但不挡主流程。
- 状态可见：结果表内置空 / 加载 / 错误 / 筛选无匹配覆盖层；`Toast` 支持「撤销」按钮并自动避让底部状态区。

**非目标（现状明确没有做的，动代码前别假定有）**

- 不换 GUI 框架：仍是 PyQt6 Widgets + QSS，结果表仍是 `QTableView + model + delegate`，没有 per-row widget。
- 不做多主题 / 主题切换：只有 Modern Dark 一套；旧 `resources/style.qss` 保留但不加载。
- 不重写 `app_controllers.py` 的信号接线：新 UI 回调多数转调既有按钮 `click()` 或既有信号。
- 不改判定口径、扫描逻辑、状态库 schema：v3.1.0 不动 `core/analyzer.py`（`ENGINE_VERSION=1`）、`SCHEMA_VERSION=6`。
- 二态 `is_fake` 契约未迁移（模型筛选、导出范围仍是二态）：见 `docs/design/VERDICT_STATES.md`。
- 未做无障碍全量：屏幕阅读器、原生 125%/150% DPI、超长路径、非管理员权限、万级慢盘长压测均不在自动验收范围。
- 不删旧入口：`btn_cockpit`、结果表旧按钮、旧对话框等仍以隐藏对象存在，供兼容调用与旧测试复用。

## 数据结构 / 接口

### 1. 主窗口骨架（`main_window.py`）

```
MainWindow(QMainWindow)
├─ HeaderBar：icon + 「SonicCheck」+ 版本号 | LibrarySwitcher（最近曲库 ▾）
│             …stretch… | CommandTrigger（搜索/命令 Ctrl+K）| 工作台 | 设置
├─ PortableKeyBar / VaultLockedBar（便携凭据异常时的非阻塞提示条，默认隐藏）
└─ body_wrap（QHBoxLayout）
   ├─ NavRail（固定宽 148）
   └─ ShellPageStack（QStackedWidget，objectName=ShellPageStack）
      ├─ ScanPage（objectName=ScanPage）
      │   ├─ LeftPanel（固定宽 220）
      │   └─ 右区竖排：ResultTable（工具栏 + splitter[表格 | Inspector]）
      │              / ProgressWidget / SummaryBar（四张 StatCard）
      └─ WorkbenchPage（objectName=WorkbenchPage）— 懒挂载 WorkbenchWindow
          └─ WorkbenchWindow：HealthPanel | QTabWidget（总览/跨库查歌/跨库查重/整理记录）| 快捷入口侧栏
├─ LogPanel（默认折叠）
├─ statusBar
└─ Toast（浮层，底部避让 statusBar + LogPanel + SummaryBar）
```

关键常量与入口：

| 项 | 值 / 位置 |
|---|---|
| `APP_VERSION` | `"3.1.0"`（`main_window.py:72`，顶栏 `VersionLabel` 同步） |
| `NAV_WORKBENCH_KEYS` | `("overview", "search", "dupes", "receipts")`（`main_window.py:78`） |
| 初始化顺序 | `MainWindow.__init__`：`_build_ui()` → `_connect_signals()` → `_setup_actions()` → 末尾把 `_ready_for_toast` 置 `True` |
| `mount_workbench(workbench)` | 把 `WorkbenchWindow` 塞进 `WorkbenchPage` 布局并接 `tabs.currentChanged`；重复挂载安全 |
| `activate_workbench_page(tab_index=None)` | 切到 `WorkbenchPage`，可选切到指定工作台标签并同步左导航高亮 |
| `_show_scan_page()` / `_open_workbench_tab(tab_index, nav_key)` | 左导航 / 快捷键 / 命令面板共用的切页入口 |
| `on_scan_settings()` | 扫描设置弹层的保存 + 撤销（详见 §数据流） |

### 2. 左导航（`widgets/nav_rail.py`）

- `NAV_ITEMS`：`("scan","扫描鉴定","wave")`、`("overview","总览","grid")`、`("search","跨库查歌","search")`、`("dupes","跨库查重","stack")`、`("receipts","整理记录","note")`；`NAV_WIDTH = 148`。
- 信号 `navigate_requested(str)` 只发页面键，不创建页面、不碰控制器；按钮 objectName 为 `Nav_{key}_Button`、`class="navItem"`，可勾选；底部脚注「Ctrl+K 搜索命令」。
- `set_active(key)` 同步勾选态与图标着色（选中 `accent_text`，其余 `text_secondary`）；当前项由 `MainWindow` 与 `WorkbenchWindow.tabs.currentChanged` 双向同步。

### 3. 工作台嵌入（`widgets/workbench_window.py`）

- 构造时若 `parent` 有可调用的 `mount_workbench`：置 `_embedded = True`，隐藏内层 `tabs.tabBar()`（一级切换交给左导航），回调主窗口挂载；否则仍可独立顶层窗口（1320×820，最小 1040×640）。
- 三栏：左 `HealthPanel`；中 `QTabWidget` 四页「总览 / 跨库查歌 / 跨库查重 / 整理记录」；右 `WorkbenchSidePanel`（`210–280` 宽，可折叠，快捷入口：待处理队列 / AI 建议复核）。
- 只读页面：不访问文件系统、不写状态库，动作全部通过信号（`receipts_undo_requested`、`receipts_export_requested`、`receipts_refresh_requested` 等）交回控制器。
- **便携模式入口（v3.1.1 BL-026）**：工作台创建健康卡时显式传 `HealthPanel(left, show_portable=True)`，健康卡底部多一行「便携模式（配置随当前曲库走）」复选框 + `#PortableStatus` 状态说明（objectName 走 QSS，不用内联样式）。信号链：`HealthPanel.portable_toggled(bool)` → `WorkbenchWindow.portable_toggled` → 控制器 `_workbench_portable_toggled`：启用要求已选当前曲库（否则提示并复位），启用 / 关闭都弹二次确认（默认「否」），确认后仍调 `MainWindow.apply_portable_mode`，取消或失败由 `_workbench_refresh()` 复位勾选态；`set_portable_state(enabled, bound_root)` 用 `blockSignals` 同步状态，不回发信号。
- `HealthPanel` 默认 `show_portable=False`（不建控件）：`CockpitDialog` 内嵌健康卡时仍用它自带的页脚 `chk_portable`，不会出现两个便携开关；旧测试的无参构造行为不变。

### 4. 动作注册表与命令面板

`widgets/action_registry.py`（纯 Python，无 Qt 依赖）：

```python
@dataclass(frozen=True)
class ActionSpec:
    id: str; title: str; section: str
    shortcut: str = ""
    callback: Optional[Callable[[], None]] = None
    enabled_when: Optional[Callable[[], bool]] = None
    keywords: Tuple[str, ...] = ()
    disabled_hint: str = "当前不可用"
    show_in_palette: bool = True
    contextual: bool = False   # 上下文快捷键不建全局 QShortcut
```

- `is_enabled()`：`enabled_when` 抛异常按不可用处理；`matches(query)`：空格分词后每个词都要命中标题 / 分组 / ID / 快捷键 / 关键词（不区分大小写）；`execute()`：仅启用且有回调才执行并返回 `True`。
- `ActionRegistry`：`register`（空 id/title/section 或重复 ID 抛 `ValueError`）、`get`、`all`、`palette_actions`、`search`、`shortcut_actions`、`execute`。
- `MainWindow._setup_actions()` 登记 **21 项**，回调只转调既有按钮 `click()` 或切页方法：

| 分组 | 动作（id：标题 / 快捷键） |
|---|---|
| 页面（5） | `nav_scan` 扫描鉴定 Ctrl+1；`nav_overview` 总览 Ctrl+2；`nav_search` 跨库查歌 Ctrl+3；`nav_dupes` 跨库查重 Ctrl+4；`nav_receipts` 整理记录 Ctrl+5 |
| 文件（2） | `select_folder` 选择文件夹 Ctrl+O；`new_scan` 新建扫描 Ctrl+N |
| 扫描（2） | `start_scan` 开始扫描 F5；`stop_scan` 停止扫描 Shift+F5 |
| 结果（2） | `export_report` 导出报告(HTML) Ctrl+E；`open_pending` 待处理队列 Ctrl+Shift+M |
| 视图（8） | `focus_search` 搜索曲目 Ctrl+F；`next_track` J（contextual）；`prev_track` K（contextual）；`open_inspector` Enter（contextual）；`toggle_log` 切换日志 Ctrl+`；`open_workbench` 打开工作台 Ctrl+Shift+W；`open_settings` 打开设置 Ctrl+,；`open_command_palette` 打开命令面板 Ctrl+K（`show_in_palette=False`） |
| 帮助（2） | `open_guide` 使用指南 F1；`shortcut_help` 快捷键帮助 Ctrl+/ |

- 全局 `QShortcut`：为 `shortcut_actions()` 中非 `contextual` 且序列非空的条目创建，`WindowShortcut` 上下文，触发 `MainWindow.execute_action(id)`。`execute_action` 在动作被禁用时用 `statusBar().showMessage(spec.disabled_hint, 3000)` 提示并返回 `False`。
- 上下文键：`MainWindow.eventFilter` 监听 `result_table.table` 的按键（无修饰键）：`J` → `_move_table_selection(1)`，`K` → `_move_table_selection(-1)`（按 proxy 顺序移动选中行，同步 Inspector），`Enter` → `_focus_inspector()`（展开 Inspector 到 ≥300px 并聚焦详情，无选中行时状态栏提示）。输入框内的按键不会被拦截。
- `widgets/command_palette.py`：`CommandPalette(registry, parent)`，`Ctrl+K` 打开；实时过滤、↑↓ 选择、Enter 执行、Esc 关闭、禁用原因提示、关闭后恢复焦点；每次绘制/执行前实时判定启用态；只读注册表，不碰控制器。
- `widgets/shortcuts_dialog.py`：`shortcut_rows(registry)` 从注册表列出快捷键（含结果表上下文键与 Esc），`ShortcutsDialog(registry)` 只读展示。

### 5. 主题 token 与渲染（`widgets/theme/`）

- `tokens.py` 纯数据、无 Qt 依赖，是唯一颜色来源：

| 组 | 关键值 |
|---|---|
| 表面 | `BG_BASE #0B0C0F`、`BG_SIDEBAR #0E0F13`、`BG_CARD #111318`、`BG_INSET #0D0F13`、`BG_RAISED #13151A`、`BG_HOVER #1A1D24`、`BG_ACTIVE #1D2028`、`BG_SELECTED #222533`、`ACCENT_SOFT #23243F` |
| 线条 / 文字 | `LINE_BORDER #262932`、`LINE_BORDER_STRONG #343846`、`LINE_DIVIDER #1D2028`；`TEXT_PRIMARY #E6E7EA`、`TEXT_SECONDARY #9CA0AB`、`TEXT_MUTED #8A8FA1`（v3.1.1 BL-009，原 `#6B7080`）、`TEXT_DISABLED #555A69` |
| 强调 | `ACCENT_START #8B6CFF` → `ACCENT_END #4C8EFF`（+ hover / pressed / `ACCENT_TEXT #A99BFF`）；只用于边框、进度条、选中描边等**无白字**场景 |
| 主按钮专用渐变（v3.1.1 BL-009） | `BTN_PRIMARY_START #6F52E0` → `BTN_PRIMARY_END #3570E0`；hover `#7858E4` → `#3871E2`；pressed `#5F4BCE` → `#2A62D0`。白字对六个色值 4.54–6.21:1，全部 ≥ 4.5:1；`#StartButton` 与 `#btn_adopt` 用这一组 |
| 语义 | `SEM_OK #34D399`、`SEM_WARN #FBBF24`、`SEM_BAD #F87171`、`SEM_INFO #4C8EFF` + 各自 soft 底/边框 |
| 间距 / 圆角 | `SPACING {xs:4, sm:8, md:12, lg:16, xl:24}`；`RADIUS {card:12, control:8, small:6, pill:999}` |
| 字体 / 动效 / 图标 | 正文 13px / 次要 12px / 小 11px / 标题 15px / H1 20px；`MOTION_FAST="120ms"`、`MOTION_NORMAL="180ms"`；`ICON_SIZE=16` |
| 频谱 | `SPECTRUM_BG/CURVE/CURVE2/GRID/TEXT/CLIFF/CUTOFF` |

- `qss.py`：`render_qss()` 用 `string.Template` 把 `TOKENS` 注入 `resources/theme/dark.qss.tpl`；`apply_theme(app)` 调 `app.setStyleSheet(...)`；模板路径兼容冻结包（`sys._MEIPASS`）；**不往 `resources/` 写渲染产物**。`main.load_stylesheet(app)` 保留原名与签名，内部转调 `apply_theme(app)`。
- `icons.py`：读取 `resources/icons/*.svg`，把 `currentColor` 替换为 token 颜色后离屏渲染 pixmap 并缓存；`icon(name, token="text_secondary", size=16)`；来源与许可证登记见 `resources/icons/ATTRIBUTION.md`。
- `palette.py`：`color(token)` 返回 `QColor`（自定义绘制控件：频谱、delegate、qss 以外的地方都用它）；`semantic(name)`、`build_palette()`。
- 约定：窗口 / 对话框里不写内联 `setStyleSheet`，样式通过 `class` / `objectName` / 动态属性交给 QSS（例如 `Card`、`StatCard`、`SettingsCard`、`SidebarCard`、`toolbarPrimary`、`ghost`、`InspectorMeta`、`NavSection`）。

### 6. `widgets/ui_kit/` 组件集

| 组件 | 公开接口 / 约定 |
|---|---|
| `Card` | 基础卡片容器：标题 / 副标题 / 图标头部；`class="Card"`，无内联样式 |
| `StatCard` | 标题 + 大数字 + 说明 + 图标；`set_value(v, caption)`、`set_accent(bool)`；用于 `SummaryBar` |
| `Badge` | 圆角药丸徽章，`BADGE_TONES = ("ok","warn","bad","info","neutral","accent")`；样式走 `QLabel[badge="true"][tone=...]` |
| `ScoreBar` | 评分条（QPainter 手绘）；导出 `paint_score_bar`、`tone_for_score`、`tone_color`，delegate 复用 |
| `Sparkline` | 迷你频谱；`paint_sparkline` / `normalize_points`；数据来自 256 点频谱概要（`core.analyzer.decode_spectrum_summary`） |
| `EmptyState` | 空 / 加载 / 错误态占位：图标 + 标题 + 说明 + 可选操作入口；`set_state(...)`、信号 `action_clicked` |
| `Toast` | 轻量浮层：tone ∈ info/ok/warn/bad；`show_message(text, tone, duration, action_text=..., action_callback=...)`；可由 `bottom_inset_provider` / `reposition_widgets` 避开底部控件；不拦截鼠标 |
| `IconButton` | 线性图标 + 固定方形点击区（默认 28，图标 16） |
| `SegmentedControl` | 互斥分段按钮组（Inspector 的「详情/对比/结果」、筛选控件） |
| `motion` | `animations_enabled()` / `fade_in()`：120–180ms 淡入；尊重 Windows「显示动画」系统设置、`SONICCHECK_REDUCE_MOTION=1/0` 环境变量覆盖、离屏平台自动关闭 |

### 7. 结果表（`widgets/result_table.py` + `result_model.py` + `result_delegate.py`）

- 工具栏（单排）：`FilterCombo`（`全部` / `只看真无损` / `只看假无损` / `只看待处理`）+ `SearchEdit`（300ms 防抖，文件名/歌名/歌手子串，与筛选叠加）+ 可见按钮「导出报告」「待处理队列」「整理 ▾」「传输清单 ▾」「AI 助手 ▾」「更多 ▾」。
- 隐藏兼容按钮（对象与信号保留，经「更多 ▾」菜单触达）：`btn_export`（导出CSV）、`btn_rename`（一键重命名）、`btn_compare`、`btn_dedupe`、`btn_restore`、`btn_tag_rename`、`btn_playlist`、`btn_undo_batch`、`btn_change_report`；`btn_receipts`（整理记录…）在 P2d 已从菜单退场、对象保留。工具按钮 `class="toolbar"`，最小宽度按 `sizeHint` 锁定；「导出报告」`class="toolbarPrimary"`。
- 表格：`QTableView`（objectName `ResultTableView`，`class="resultTable"`）挂 `ResultTableModel` + `ResultProxyModel`；6 列 `COLUMNS = ("文件名","评分","截止(-60dB)","DR(dB)","状态","标记")`；`ResultItemDelegate`：`ROW_HEIGHT = 48`、`COL_WIDTHS = {0:380, 1:102, 2:102, 3:84, 4:100, 5:124}`；文件名列保底 `FILE_COL_MIN = 220`，其余固定宽、不足横向滚动（像素级）；表头固定高 36；整行选择 + 多选；无编辑；排序由表头指示器驱动 model 物理排序（`proxy.setSortRole(-1)`，不触发 proxy 逐行 `lessThan`）。
- delegate 只绘制不建控件、不读盘：`_paint_file`（文件名 + 副标题 + sparkline，数据取模型 `SPECTRUM_ROLE` 缓存）、`_paint_score`、`_paint_cutoff`、`_paint_dr`、`_paint_verdict`（徽章文字来自 `result_style.verdict_for(item)`）、`_paint_marks`；hover 行高亮。
- 右侧 Inspector：`QSplitter`（`ResultSplitter`，横向，`setChildrenCollapsible(False)`），`set_side_panel(widget, width=260)`；表格 stretch=1、侧栏 stretch=0。
- 覆盖层 `EmptyState` 是 `table.viewport()` 子控件；`set_view_state(mode="auto", title="", hint="", icon_name="wave", action_text="", action="")`，`mode ∈ auto/empty/loading/error`。判定优先级（`_sync_empty_overlay`）：**加载态 > 筛选无匹配 > 错误态 > 空态 > 默认空态**；有行时不更新几何/文案（2 万行热路径不逐行回调）。`_on_empty_action`：`clear_filter` 直接清空搜索与筛选；其余发 `state_action_clicked(action)` 交 `MainWindow._on_table_state_action`（`choose_folder` / `stop_scan` / `guide`）。
- 对外 API 与信号保持 v2.x 时代名字：`add_row` / `update_row_by_path` / `rename_row_path` / `clear_rows` / `mark_unfinished_cancelled` / `selected_paths` / `remove_rows_by_paths` / `apply_filter` / `select_path` / `set_marks` / `set_actions_enabled` / `set_restore_enabled` / `save_header_state` / `restore_header_state`；信号 `play_requested(filepath)`、`state_action_clicked(action)`、`export_clicked`、`report_clicked`、`marks_clicked`、`ai_clicked(str)`、`manifest_clicked(str)`、`organize_clicked(str)` 等。
- 双击行 / 右键「用本地播放器播放」→ `play_requested(filepath)` → `MainWindow.on_play_track` → 控制器 `on_play_track(filepath, parent)` → `widgets/player_open.open_local_track(filepath)`（`QDesktopServices.openUrl`，只读，不动文件/账本/状态库）；失败时主窗口 Toast（非主窗口 parent 时 `QMessageBox`）。

### 8. Inspector（`widgets/inspector_panel.py`）

- `InspectorPanel(QFrame)`，`class="Card"`，宽 224–320（默认 260）；顶部 `SegmentedControl(["详情","对比","结果"])`，**只有存在可展示内容时才显示**，三个按钮分别按 `_item` / `_compare_groups` / `_result_payload` 是否为空启用。
- `QStackedWidget` 四页：`empty_state`（「选择一首曲目」）→ 详情滚动页 → 对比滚动页 → 结果滚动页。
- 详情：`ScoreRing` 判定环、判定行（复用 `result_style.verdict_for(item)`）、频谱与指标证据、元数据、操作卡（「加入待处理」`marks_requested(filepath)`、「AI 建议复核」`suggestion_review_requested(filepath)`、兼容链接「旧版详情窗口」`legacy_detail_requested(filepath)`）。
- 对比：`METRIC_ROWS`（来自 `compare_dialog`）只读指标表；「文件路径」行默认只显示文件名，同组内同名 ≥2 列时按 `inspector_panel._display_paths` 显示最短可区分父目录短路径（自下而上最少 k 级父目录 + 文件名，`/` 连接、不含盘符/根锚点，父目录同名继续向上取，完整路径完全相同时回退只显示文件名；BL-010），完整路径始终放 tooltip；列宽按内容封顶（≤240），行高按内容，双文件且都有频谱数据时展示叠加频谱；`legacy_compare_requested` 留给旧 `CompareDialog`。
- 结果：`show_result(title, text, details="", ...)` 只读结果页（整库顾问 / 自然语言查询 / 传输校验等），可选底部动作按钮。
- 同步入口：`MainWindow._wire_inspector()` 监听表格 `currentRowChanged` / `selectionChanged`、model `dataChanged` / `modelReset`，调 `set_item` / `clear_selection`；`focus_detail()` 供 `Enter` 快捷键聚焦。

### 9. 左栏、设置、日志与 Toast

- `LeftPanel`（固定宽 220）：三块 ——「来源」卡（`btn_select`「选择文件夹」独占行、「最近 ▾」在标题行、拖放区 `DropArea`、`folder_label`）、「扫描设置」卡（`lbl_scan_summary` 摘要 + `btn_scan_settings`「调整扫描设置…」）、主操作（`btn_start`「开始扫描」、`btn_stop`「停止」、`btn_guide`「使用指南」）。隐藏兼容控件：`spin_threads`、`spin_seconds`、`chk_safe`、`btn_unlock`、`safe_label`（控制器与测试仍读写）。`scan_summary_text()` 返回 `"{N} 线程 · {N} 秒 · 安全模式开/关"`。
- `ScanSettingsDialog(values, parent)`（纯视图）：线程数（1–16）/ 每首分析时长（5–120 秒）/ 安全模式 + 「格式解锁…」入口；`values()` 返回 dict；`want_unlock` 标记仅解锁不保存。`MainWindow.on_scan_settings()`：确认后写回隐藏控件与 QSettings 键（`settings/threads`、`settings/seconds`、`settings/safe`，安全模式走 `_apply_safe_checked(..., announce=True)` 阻断 `toggled` 防双 Toast/回弹）→ 写日志 → `Toast(tone="ok", action_text="撤销")`，撤销恢复旧值且不播报。
- `SettingsDialog(values, parent)`：`QScrollArea + QGridLayout` 两列卡片网格，`QGroupBox` 均 `class="SettingsCard"`：扫描 / 质量标记 / AI 辅助 / 凭据保险箱 / 高级；字段对象、`values()` 键与 QSettings 键不变（最小 680×560，默认 820×720）。
- `LogPanel`：默认折叠（只显示「▸ 日志」+ 最后一条预览 + 清空按钮）；`toggle()` 展开「▾ 日志」正文（`QTextEdit`，`maximumHeight=150`、`maximumBlockCount=5000`）；`occupied_height()` 供 Toast 避让；`log()` 做 HTML 转义，`log_error()` 用 `SEM_BAD`；`Ctrl+/` 命令 `toggle_log` 同入口。
- `MainWindow.toast = Toast(self, bottom_inset_provider=..., reposition_widgets=(log_panel, summary_bar, status_bar))`，底部避让高度 = 状态栏 + 日志占用 + 汇总卡占用 + `SPACE_SM`；`_show_toast(text, tone="info", action_text="", action_callback=None)` 默认 2600ms。安全模式勾选撤销只在 `_ready_for_toast=True` 后弹 Toast（避免初始化回弹）。
- `SummaryBar`：四张 `StatCard`「总曲目 / 疑似假无损 / 真无损 / 平均评分」；`update_stats(total, fake_count, avg_score, true_count=None, status_text="已扫描完成")` 签名兼容旧调用，隐藏 `label` 保留旧文案；「真无损」只计严格真无损（`true_count` 由调用方传）。
- `ProgressWidget`、`health_panel.py`、`cross_search_panel.py`、`cross_dup_panel.py`、`receipt_panel.py` 等面板保持原职责，只做 Modern Dark 换肤。

## 数据流

1. **导航**：`NavRail.navigate_requested(key)` → `MainWindow._on_nav_requested`：
   - `scan` → `_show_scan_page()` → `page_stack` 切到 `ScanPage`，导航高亮 `scan`。
   - `overview/search/dupes/receipts` → `_open_workbench_tab(tab_index, key)` → `on_workbench()`（控制器懒创建 `WorkbenchWindow`，其构造检测到 `mount_workbench` 即自动嵌入并隐藏内层 tabBar）→ `activate_workbench_page(tab_index)` → `tabs.setCurrentIndex` + 导航高亮。
   - 用户直接点工作台内标签 → `tabs.currentChanged` → `_on_workbench_tab_changed` → `_sync_workbench_nav` 同步左侧高亮。
2. **快捷键 / 命令面板**：`QShortcut` → `execute_action(id)`；`Ctrl+K` → `CommandPalette.open_palette()` → `registry.search(query)` → `ActionSpec.execute()`；被禁用时状态栏显示 `disabled_hint`。结果表聚焦时 `J/K/Enter` 由 `MainWindow.eventFilter` 直接处理（不走 `QShortcut`）。
3. **结果 → Inspector**：控制器 `add_row` / `update_row_by_path` 更新 `ResultTableModel`；表格选中变化或 `dataChanged` → `MainWindow._on_inspector_*` / `_sync_inspector` → `InspectorPanel.set_item(item)`；Inspector 信号回控制器（`open_detail_legacy` / `open_compare_legacy` / `open_marks_for_item` / `open_suggestion_review_for_item`）。
4. **扫描状态 → 三态覆盖层**：`LeftPanel.scanning_changed(bool)` → `MainWindow._on_scanning_changed`：开始扫描 → `set_view_state("loading", …, action="stop_scan")`；结束且当前为 loading → `set_view_state("auto")`。缺少 ffmpeg/ffprobe → `set_view_state("error", …, action="guide")`；覆盖层按钮 → `state_action_clicked` → `_on_table_state_action`（`choose_folder` / `stop_scan` / `guide`）。
5. **扫描设置**：`btn_scan_settings` → `MainWindow.on_scan_settings()` → `ScanSettingsDialog.exec()`；`want_unlock` 为真只调 `on_unlock()` 保存；取消无副作用；确定后写隐藏控件（QSettings 联动）→ 日志 → Toast 撤销闭包恢复旧三元组。
6. **主题渲染**：`main.load_stylesheet(app)` → `widgets.theme.apply_theme(app)` → `render_qss(TOKENS, dark.qss.tpl)` → `app.setStyleSheet`；自绘控件用 `widgets.theme.color(token)`；图标用 `widgets.theme.icon(name, token, size)`。
7. **本地播放**：结果表双击 / 右键（跨库查歌结果行回车同效）→ `play_requested(filepath)` → `MainWindow.on_play_track` → `ops.on_play_track(filepath, parent=self)` → `open_local_track` → 系统默认播放器；成功写普通日志，失败写错误日志 + Toast（跨库查歌面板内弹 `QMessageBox`）。

## 关键决策与约束

- **单壳而非双窗口**（DEC-027 / D-UI-1～D-UI-5，记录在 internal 分支 `docs/project-memory/product/decisions.md`，main 工作区没有这些文件）：工作台从独立窗口改为 `WorkbenchWindow` 可嵌入 `QWidget`；无宿主时仍可独立运行，保证旧测试与截图脚本不破。左导航的五个 key 是壳层唯一一级入口；新增一级页面必须同时改 `NAV_ITEMS`、`NAV_WORKBENCH_KEYS`、动作注册表与 `WorkbenchWindow.tabs` 顺序。
- **动作注册表单源**：新增快捷键只登记 `ActionSpec`，不要另写 `QShortcut`（上下文键设 `contextual=True` 并走 `eventFilter`），命令面板与 `Ctrl+/` 帮助页自动同步。
- **主题 token 单源**：改色只改 `tokens.py` 与 `resources/theme/dark.qss.tpl`；不要在控件里写死颜色或样式表。自定义绘制必须用 `widgets.theme.color(token)`，保证深浅一致。
- **不动控制器接线**：UI 重构通过既有按钮 `click()` / 既有信号转接（`ActionRegistry` 回调就是这个模式）；新增 UI 状态只能加视图层连接（如 `_wire_inspector`），不得改 `app_controllers.py` 的对外语义。
- **结果表性能护栏**：2 万行基准（`dev/bench_table.py`）是验收基线；delegate 不得读盘 / 建控件 / 解码频谱；空态覆盖层只在 `rowCount == 0` 时做几何与文案更新；过滤 300ms 防抖；排序走 model 物理排序。
- **只读优先**：Inspector、本地播放、工作台页都是只读；任何写盘动作仍走既有确认流程（`MarksDialog`、`CompareDialog MODE_DEDUPE` 写确认、重命名对话框等），本设计书不改变写操作的安全边界。
- **兼容入口保留**：`btn_cockpit` 隐藏、旧结果表按钮隐藏、`DetailDialog` / `CompareDialog` / `MarksDialog` / `ReceiptCenterDialog` / `SuggestionReviewDialog` 保留；`main.load_stylesheet(app)` 与 `resources/style.qss` 保留不删。删它们属于单独的清理任务，需同步测试与任务书。

## 边界与失败模式

- **对比度（v3.1.1 BL-009 已修）**：`TEXT_MUTED` 现为 `#8A8FA1`——对卡片 5.77:1、内嵌 5.96:1、窗口底 6.08:1、选中行 4.73:1；主按钮白字改用 `BTN_PRIMARY_*` 专用渐变，base / hover / pressed 六个色值白字 4.54–6.21:1。防回退门禁在 `tests/test_theme_p0.py` §2b（四个表面 + 六个按钮色值全部 ≥ 4.5:1，且模板中白字按钮块必须引用 `$btn_primary_start`）。仍需注意：`TEXT_MUTED` 低于 `TEXT_SECONDARY`（7.11:1），只作弱提示 / 占位符，不要承载必要信息；全局 accent 渐变上放白字会掉回 3.17–3.69:1，新增白字按钮必须走 `BTN_PRIMARY_*`。
- **二态契约缺口**：结果模型 `DisplayRole` / 排序筛选 / 旧控制器筛选与导出范围仍按 `is_fake` 二态；疑似升频在「只看真无损」侧。屏幕绘制、Inspector 判定行与对比表、汇总卡「真无损」、扫描结束日志、自然语言查询明细已用六态 `verdict_for`。详见 `docs/design/VERDICT_STATES.md`。
- **Inspector 对比表路径行**（BL-010 已消歧）：同组文件名唯一时只显文件名；同名 ≥2 列时显示最短可区分父目录短路径（`/` 连接、不含盘符/根锚点；仅大小写不同按不同名处理）；完整路径始终在 tooltip。极端情形：完整路径完全相同 → 回退只显文件名（无从区分也无须区分）；`filepath` 为空串 → 显示「—」（沿既有「—」回退约定）。
- **缩放与长路径**：原生 125%/150% DPI 只做过 offscreen `QT_SCALE_FACTOR` 自动复验；超长路径、屏幕阅读器、非管理员权限、万级真实音频慢盘长压测均未纳入自动验收。
- **窄面板折行**：`EmptyState` 在 Inspector 窄栏的提示文字折行已修（P3 末），改文案后仍需在 224px 宽度下目视确认。
- **Toast 定位**：依赖 `bottom_inset_provider` 与 `reposition_widgets`；若底部新增占位控件（状态栏 / 日志 / 汇总卡之外），必须把它加进 `reposition_widgets` 并在 provider 里计入高度，否则 Toast 会被盖住或盖住内容。
- **QSS 失效路径**：QSS 模板资源若在冻结包缺失会直接抛错（无静默回退）；`resources/theme/dark.qss.tpl` 与 `resources/icons/*.svg` 必须进 `SonicCheck.spec`。旧 `resources/style.qss` 不是自动回退。
- **嵌入失败**：`_open_workbench_tab` 在工作台未创建成功时回到扫描页，不会抛异常；`mount_workbench` 重复挂载时先断开旧 `currentChanged`。
- **状态栏提示会覆盖**：`execute_action` 的禁用提示是 3 秒状态栏消息，可能与其它提示互相覆盖，不承载关键信息。
- **构建与验证时间**：列表性能数据来自本机 5 轮中位（见 release notes v3.1.0），不同机器需要重测；不要拿旧数字当新回归门槛。

## 改动指引

| 要改的东西 | 先看 / 要改的文件 |
|---|---|
| 加 / 改一级页面 | `widgets/nav_rail.py`（`NAV_ITEMS`）→ `main_window.py`（`NAV_WORKBENCH_KEYS`、`_on_nav_requested`、`_setup_actions` 的页面动作）→ `widgets/workbench_window.py`（`tabs.addTab`） |
| 加 / 改动作、快捷键 | `main_window.py::_setup_actions`（只加 `ActionSpec`）；帮助页 / 命令面板自动跟随；测试看 `tests/test_theme_p3.py`、`tests/test_theme_review_fixes.py` |
| 加 / 改组件 | `widgets/ui_kit/`（新文件 + `__init__.py` 导出）→ `resources/theme/dark.qss.tpl` 补 `[class=...]` 规则；测试 `tests/test_theme_p1.py` |
| 改配色 / 间距 / 圆角 | `widgets/theme/tokens.py` + `resources/theme/dark.qss.tpl`；自绘处用 `color(token)`；`tests/test_theme_p1.py` / `test_theme_p3.py` |
| 改结果表列 / 绘制 | `widgets/result_model.py`（`COLUMNS`、`kind_of`、角色）→ `widgets/result_delegate.py`（`ROW_HEIGHT`、`COL_WIDTHS`、`_paint_*`）→ `widgets/result_table.py`（`_apply_column_widths`、`set_view_state`）；跑 `dev/bench_table.py` 与 `tests/test_theme_p1.py`、`tests/test_theme_p3.py`、`tests/test_theme_review_fixes.py` |
| 改 Inspector | `widgets/inspector_panel.py`；`main_window.py::_wire_inspector`；`tests/test_theme_p1.py` / `test_theme_review_fixes.py` |
| 改扫描设置 / 设置页 | `widgets/left_panel.py`、`widgets/scan_settings_dialog.py`、`widgets/settings_dialog.py`、`main_window.py::on_scan_settings` / `_apply_safe_checked`；QSettings 键 `settings/*` 不可改名（已有用户数据） |
| 改 Toast / 动效 | `widgets/ui_kit/toast.py`、`widgets/ui_kit/motion.py`、`main_window.py::_build_ui`（避让参数）；环境变量 `SONICCHECK_REDUCE_MOTION` |
| 改工作台 | `widgets/workbench_window.py` 及 `health_panel.py` / `cross_search_panel.py` / `cross_dup_panel.py` / `receipt_panel.py`；嵌入契约看 `mount_workbench` |
| 改工作台/扫描播放 | `widgets/player_open.py`、`app_controllers.py::on_play_track`、`tests/test_play_local.py` |

约定：设计书只写「代码现在怎么工作」，新计划写 `docs/tasks/TASK_*.md`；改完 UI 要回写本文件对应小节（与 `docs/guide/DOCS_CONVENTION.md` 一致）。

## 验证方式

- 全量测试：`python tests/run_all.py`（49 个套件；v3.1.0 发布时 48 个全绿，v3.1.1 新增 `tests/test_portable_entry_v311.py` 后 49/49 全绿、退出码 0）。
- 主题 / 组件 / 外壳回归：`tests/test_theme_p0.py`（含 BL-009 对比度防回退 §2b）、`tests/test_theme_p1.py`、`tests/test_theme_p3.py`、`tests/test_theme_review_fixes.py`、`tests/test_play_local.py`、`tests/test_readonly_panels.py`。
- 便携入口回归：`tests/test_portable_entry_v311.py`（健康卡 `show_portable` 两种构造、信号屏蔽、工作台转发、控制器取消 / 未选曲库 / 失败 / 真实启用与关闭、设置页保险箱可用性、驾驶舱兼容入口不变）。
- 列表性能：`python dev/bench_table.py`（2 万行：插入 / 回填 / 排序 / 搜索过滤，对照 v3.1.0 发布前基线）。
- 截图走查：`dev/render_screenshot.py` 等离屏脚本（1440×900 与 1280×800；空态 / 加载态 / 错误态 / 四种判定态 / Toast / 快捷键帮助 / 设置页 / 扫描设置弹层 / Inspector 对比与结果）；发布截图素材在 `docs/release/livepage-v3.1.0/images/`。
- 打包冒烟：`pyinstaller --noconfirm --clean SonicCheck.spec`；冻结版启动看 Modern Dark 生效，`--scan` 合成音频退出码 0 且 CSV 正常产出。
- 手工复核（验证改动的底线）：五种导航切换 + 工作台内标签联动高亮；`Ctrl+K` 搜索执行；`J/K/Enter` 只在结果表聚焦时生效；空文件夹 / 筛选无匹配 / 扫描中 / 缺 ffmpeg 四种覆盖层；扫描设置保存后 Toast 撤销；双击结果行调用系统播放器；安全模式切换只有一次 Toast、无回弹。