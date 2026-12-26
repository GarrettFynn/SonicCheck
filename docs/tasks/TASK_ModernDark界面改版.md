# Modern Dark 界面改版（UI/UX）

> 状态：已完成并随 v3.1.0 发布（2026-12-24；D-UI-1～D-UI-5 已拍板，见 DEC-027）｜规模：L（分 4 个阶段落地）
> 注：本文是**开工时的过程稿**，其中的「现状盘点」「预计路径」保留当时面貌不追改；落地后的 as-built 见 `../design/UI_SHELL.md`、`../design/VERDICT_STATES.md`，发布事实见 `../release/release_notes_v3.1.0.md`。
> 一句话：把 SonicCheck 从「工具面板式深色 QSS」换成 Modern Dark Product（Linear / Raycast 那一路）的视觉与交互语言，**先换皮、再换组件、最后才动信息架构**，全程不动 `core/`、判定口径与控制器接线。

---

## 背景与目标

### 现状盘点（代码事实，2026-12-22）

| 事实 | 证据 |
|---|---|
| 全局只有一份 QSS，227 行 / 4.5 KB，VS Code Dark+ 口味（`#1E1E1E` / `#007ACC`） | `resources/style.qss`；`main.py:504-508` 加载 |
| 主题靠 `objectName` + **内联 `setStyleSheet` 混用**，无 token、无状态属性；内联共 **8 处** | `workbench_window.py` ×5（70/115/137/155/176）、`tag_write_dialog.py` ×2、`organize_dialog.py` ×1 |
| 主窗口是「左控制 + 右表格 + 底部日志」的工具面板布局 | `main_window.py:163-201`（HeaderBar / PortableKeyBar / VaultLockedBar / LeftPanel / ResultTable / ProgressWidget / SummaryBar / LogPanel） |
| 左栏把「来源 + 扫描参数 + 开始/停止 + 使用指南」全塞进 220px 固定宽 | `widgets/left_panel.py:13,66-130` |
| 结果表是 `QTableView` + model（6 列：文件名/评分/截止/DR/状态/标记），状态色只靠 `ForegroundRole` | `widgets/result_model.py:24,35-38,146` |
| 工作台是**另一个窗口、另一套壳**：三栏 + `QTabWidget`（总览/查歌/查重/整理记录），面板内容基本是 `QLabel` 文本 + `QPushButton` | `widgets/workbench_window.py:58-179` |
| 详情、对比、标记、建议复核、回执中心等走 **12+ 个模态对话框** | `widgets/*_dialog.py`（detail / compare / marks / suggestion_review / receipt_center / cockpit / playlist / tag_write / organize / rename / unlock / settings / guide …） |
| 汇总栏只有一行文字，不可下钻；日志面板常驻 160px | `widgets/summary_bar.py:18-25`；`widgets/log_panel.py:35` |
| 空态只有一句「尚未开始扫描」，无加载态 / 错误态设计 | `widgets/summary_bar.py:28-29` |
| UI 层共 28 个模块 5,022 行（`widgets/*.py`，不含 `__init__.py`）；控制器单文件 193.7 KB | `widgets/`、`app_controllers.py` |
| 已有护栏：38 个测试（含 7 个 UI/面板测试：6 个 `*_ui.py` + `test_readonly_panels.py`）、槽链静态审计、离屏截图、表格基准 | `tests/run_all.py`、`tests/test_slot_refs.py`、`dev/render_screenshot.py`、`dev/bench_table.py` |
| 依赖只有 `PyQt6>=6.6.0`（+ numpy / mutagen / cryptography） | `requirements.txt` |

### 现状问题（按 UI / UX 分）

**UI**
1. 颜色没有语义分层：底、卡片、边框、强调全是同一批灰，异常态不突出。
2. 判定结果只靠「状态」列的文字颜色表达，扫一眼看不出「这 780 首假无损在哪」。
3. 间距、圆角、字号各写各的；两个窗口两套壳，视觉不统一。
4. 图标缺失，按钮全是文字，密度高但无层级。

**UX**
5. 看证据要点开模态对话框 → 上下文断裂、无法边看列表边核对。
6. 汇总数字不可点，无法从「假无损 780」直接下钻到那 780 首。
7. 导航与控制参数混在左栏；跨库能力藏在另一个窗口里。
8. 无全局快捷键 / 命令面板，高频操作靠鼠标点。
9. 日志常驻占位，是开发者视角而非用户视角。

### 目标

做完之后，用户能：
- 在**一个窗口**里完成「总览 → 扫描鉴定 → 跨库查重 → 整理记录 → AI 助手」的全部动线；
- 选中任意一行，**右侧 Inspector 直接给出证据**（频谱、截断点、DR、编码、元数据、AI 建议）并就地执行动作，不再弹模态；
- 用 `Ctrl+K` 命令面板与一套快捷键完成绝大多数操作；
- 判定色、层级、密度符合 Modern Dark Product：近黑分层、单一强调、语义色只给判定用。

---

## 范围

### 做什么

1. **P0 主题骨架**：token 单源 + 生成的 `dark.qss` + 清除内联样式 + 统一间距/圆角/字体 + 图标体系。
2. **P1 组件与列表升级**：判定徽章、分数条、行内频谱 sparkline、统计卡、Inspector（只读）、Toast、空态/加载态。
3. **P2 信息架构**：单壳导航、曲库切换器、Inspector 接管详情与动作、日志改抽屉、命令面板。
4. **P3 打磨**：动效、错误态、快捷键全覆盖、设置页重排、无障碍（对比度 / 焦点环）。

### 明确不做

- **不动** `core/`、不动 Schema、不动 Engine v1 判定口径与评分算法。
- **不换 GUI 框架**：不引入 QML / Tauri / Rust 原生 UI（结论见「设计要点 · 技术选型」）。
- **不重写** `app_controllers.py` 的信号接线，P2 只新增不改造既有槽。
- **不做多主题 / 主题切换**，只做 Modern Dark 一套；旧 `style.qss` 保留不删。
- **不引入第三方 UI 库**（qt-material、QFluentWidgets 等），组件自建，保证可控与可维护。
- 不做移动端 / 触屏适配。

---

## 设计要点

### 目标形态（单壳）

```
┌──────────────────────────────────────────────────────────────────────┐
│ ◆ SonicCheck   [主曲库 D:\Music ▾]              ⌘K 搜索 / 命令    ⚙  │
├───────────┬──────────────────────────────────────┬───────────────────┤
│ 总览       │ 扫描鉴定                  [导出][新建扫描] │ Inspector          │
│ 扫描鉴定 ● │ ┌─────┐┌─────┐┌─────┐┌─────┐          │ 01 夜曲 (Live).flac │
│ 跨库查重   │ │总曲目││假无损││待处理││重复组│          │ 判定环 42 · 假无损   │
│ 整理记录   │ └─────┘└─────┘└─────┘└─────┘          │ 频谱 + 截断线       │
│ AI 助手    │ 过滤器：全部 / 假无损 / 疑似升频 …      │ 证据条目 ×4         │
│           │ ┌──────────────────────────────────┐   │ AI 建议             │
│ ─────────  │ │ 行：徽章 · 分数条 · 频谱 · 置信度 │   │ [加入待处理][忽略]    │
│ 曲库       │ └──────────────────────────────────┘   │                     │
│ ● 主曲库   │                                        │                     │
│ ● 移动硬盘 │                                        │                     │
│ ○ NAS     │                                        │                     │
├───────────┴──────────────────────────────────────┴───────────────────┤
│ 状态栏：Engine v1 · Schema v6 · 扫描进度 / ETA · 提示           Ctrl+` 日志 │
└──────────────────────────────────────────────────────────────────────┘
```

### 五条设计原则

1. **近黑分层**：靠 1px 边框与表面明度差分层，不靠阴影。
2. **单一强调**：靛紫→亮蓝只用于主按钮、选中态、AI；其余一律中性。
3. **语义色只给判定**：绿 / 琥珀 / 红只在判定、置信度、证据异常处出现。
4. **上下文不中断**：详情进 Inspector，不弹模态；危险动作才二次确认。
5. **键盘优先**：每个高频动作都有快捷键，且都能在命令面板里搜到。

### 设计 Token（沿用演示页已验证色值）

| 组 | Token | 值 |
|---|---|---|
| 表面 | 底 / 侧栏 / 卡片 / 内嵌 | `#0B0C0F` / `#0E0F13` / `#111318` / `#0D0F13` |
| 线条 | 边框 / 分隔 / 选中 | `rgba(255,255,255,.065–.09)` / `.055` / `.075` |
| 文字 | 主 / 次 / 弱 | `#E6E7EA` / `#9CA0AB` / `#6B7080` |
| 强调 | 靛紫 → 亮蓝 | `#8B6CFF` → `#4C8EFF` |
| 语义 | 通过 / 存疑 / 异常 | `#34D399` / `#FBBF24` / `#F87171` |
| 圆角 | 卡片 / 控件 / 徽章 | `12px` / `8px` / `999px` |
| 间距 | 基数 | `4px`（4 / 8 / 12 / 16 / 24） |
| 字号 | 正文 / 次要 / 标题 / 数字 | `13px` / `12px` / `15–20px` / 等宽或 tabular |
| 动效 | 快 / 常规 | `120ms` / `180ms`，仅浮层与状态切换 |

### 技术选型（为什么不换框架）

- **保持 PyQt6 Widgets + QSS**。理由：控制器单文件 193.7 KB、38 套测试、既有打包链路与离屏截图工具全部围绕它；换 QML 要重写全部视图并引入新的调试与打包成本；Tauri 意味着双运行时与 Python sidecar 通信，收益仅在视觉，而视觉在 QSS + 自绘下已经够用。
- 换语言**不自动提升审美**；这一轮的价值在设计语言与信息架构，不在运行时。

### Qt / QSS 能力边界与解法

| 想要的效果 | QSS 能不能 | 解法 |
|---|---|---|
| 分层卡片 | 能（背景 + 边框） | 1px 边框 + 表面明度差，**不用阴影** |
| 浮层投影 | 不能 | `QGraphicsDropShadowEffect`，仅菜单 / 对话框 / Toast |
| 渐变强调 | 能 | `qlineargradient` |
| 毛玻璃 / 模糊 | 不能 | 放弃，用半透明纯色 |
| 状态色联动 | 能 | **动态属性**：`[verdict="ok｜warn｜bad"]`、`[state="loading｜empty｜error"]` |
| 布局自适应 | 无 flex/grid | `QBoxLayout` + 4px 基数 margin/spacing 统一 |

### 主题单源（关键约束）

- 新增 `widgets/theme/tokens.py`（纯数据）+ `resources/theme/dark.qss.tpl`；启动时由 token 渲染成 QSS。
- **禁止内联 `setStyleSheet`**：新增代码一律 `setObjectName` / `setProperty`。P0 必须清掉既有内联（`workbench_window.py` 等），否则控件级样式会盖掉应用级主题。
- 状态一律走动态属性，改状态只 `setProperty` + `style().unpolish/polish`，不重写样式字符串。

### 列表性能红线

- 24,860 行必须继续用 `QTableView` + `ResultTableModel` + `QSortFilterProxyModel`，**不得改成 per-row widget**。
- 徽章、分数条、sparkline 用 `QStyledItemDelegate` + `QPainter` 绘制；delegate 内**禁止**创建 `QWidget`、禁止 I/O、禁止重计算（频谱数据从 model 的 role 取，缓存到 model 侧）。
- 改完必须跑 `dev/bench_table.py` 与改版前基线对比。

### 图标与字体

- 图标：线性图标一套（建议 Phosphor / Lucide，MIT），以 SVG 资源 + `QtSvg` 渲染；需拍板是否允许第三方资源入库。
- 字体：正文 `Segoe UI Variable` / `Microsoft YaHei UI` 混排；数字用等宽或 tabular（`Bahnschrift` / `Consolas`），避免分数列抖动。

### 交互语言

- **命令面板 `Ctrl+K`**：跳视图、搜曲目、触发动作（导出报告、切换曲库、打开设置、开始/停止扫描）。
- **快捷键（建议）**：

| 键 | 动作 |
|---|---|
| `Ctrl+K` | 命令面板 |
| `Ctrl+1..5` | 总览 / 扫描鉴定 / 跨库查重 / 整理记录 / AI 助手 |
| `↑ ↓` / `J K` | 移动选中行（Inspector 同步） |
| `Enter` | 展开 Inspector 详情 |
| `Ctrl+F` | 过滤当前列表 |
| `Esc` | 关闭浮层 / 取消 |
| `Ctrl+\`` | 日志抽屉 |
| `Ctrl+N` | 新建扫描 |

- **反馈**：动作后 Toast（含「撤销」入口，复用既有回执撤销）；长任务在状态栏显示进度与 ETA，可取消。
- **危险动作**（隔离、删除、覆盖写标签）保留二次确认，确认框只问「影响范围 + 可撤销性」。

### 交接须知（P0 / P1 必读，2026-12-22 复核补入）

1. **主题加载入口不能改名**：`main.load_stylesheet(app)` 是既有入口，被 `dev/render_screenshot.py:18,30` 与 `dev/render_m3_dialog.py:20,31` 导入。换主题加载方式时必须保留该函数名与签名，否则这两个离屏截图工具（正是验收工具）直接 ImportError。
2. **打包不用改 spec，但 QSS 只能内存渲染**：`SonicCheck.spec` 用 `datas=[('resources', 'resources')]` 整目录打包，新增 `resources/theme/`、`resources/icons/` 自动进包；**禁止**运行时往 `resources/` 写文件（冻结目录只读），QSS 一律内存渲染后 `setStyleSheet`。
3. **频谱数据链路已存在，别另造**：`ResultItem` **顶层没有 spectrum 字段**，bytes 在 `item.detail['spectrum']`（`core/analyzer.py` 的 `compute_spectrum_summary()`，256 点 float32），解码用 `core.analyzer.decode_spectrum_summary`、频率网格用 `spectrum_grid`；`widgets/spectrum_view.py` 已实现绘制（阶梯折线 + 断崖/截止标注），`detail_dialog.py:77` / `compare_dialog.py:155-160` 是现有取数范例。P1 的行内 sparkline 与 Inspector 频谱复用这套解码与网格；**旧结果可能没有 `spectrum` 键，必须有占位/降级**；解码结果缓存到 model 侧，delegate 内不重复解码。
4. **`spectrum_view.py:21-26` 有 6 个硬编码 `QColor`**（`#4EC9B0` / `#CE9178` / `#3C3C3C` / `#808080` / `#F44747` / `#D7BA7D`），与内联 `setStyleSheet` 属同类问题，P0/P1 必须改为读 token，否则频谱图会与新主题脱色。
5. **10 处 `box.exec()` 全部是 `QMessageBox`，但不全是危险确认**（逐处核对）：
   - 只读结果展示 3 处 → 归入 D-UI-2 第一类，应并入 Inspector：`app_controllers.py:3697` 整库整理顾问、`4183` 自然语言查询结果、`4409` 传输校验结果；
   - 范围/选项选择 3 处 → 保留：`795` `_pick_scope`、`2656` 去重声纹选项、`4226` 导出范围；
   - 确认类 4 处 → 永久保留，只改文案：`2876` 还原清除、`3031` 撤销变更、`3418` AI 预算确认、`4271` 完整 hash 计算。
6. **主窗口确实没有菜单栏**（`menuBar` / `addMenu` / `setMenuBar` 全库零命中），命令面板与快捷键是全新地基，无历史冲突。

---

## 分步实施

### P0 主题骨架（不改任何交互）

- 产出：`widgets/theme/tokens.py`、`resources/theme/dark.qss.tpl`、渲染函数；清除内联样式；统一 margin/spacing/圆角/字体；图标资源与 `QIcon` 封装；`main.py` 改走新主题加载。
- 覆盖：`MainWindow`、`WorkbenchWindow`、全部对话框。
- 风险：内联样式清除会改变既有外观，可能撞到 UI 测试断言 → 先补断言再改。
- 提交：单独一次提交，可整体 revert。

### P1 组件与列表升级（不改信息架构）

- 产出：`widgets/ui_kit/`：`Card` / `StatCard` / `Badge` / `ScoreBar` / `Sparkline` / `EmptyState` / `Toast` / `IconButton` / `SegmentedControl`；结果表 `QStyledItemDelegate`（判定徽章、分数条、sparkline、置信度）；`SummaryBar` 升级为统计卡；`HealthPanel` / 各只读面板改卡片化。
- Inspector **只读版**（P1 只展示，不带动作）。
- 风险：delegate 性能、列宽与表头状态（`save_header_state` 兼容性）。

### P2 信息架构与导航

- 产出：单壳（左导航 + 顶栏 + 主区 + Inspector + 状态栏）；曲库切换器；扫描参数收进「扫描设置」弹层；日志改抽屉；Inspector 接管 `detail_dialog` / `compare_dialog` 的展示职责并逐步接管 `marks` / `suggestion_review` 的动作；命令面板。
- 做法：**先合壳、后搬功能**——先把 `MainWindow` 与 `WorkbenchWindow` 的视图装进同一壳（控制器不动），再逐个把模态对话框迁成 Inspector 面板。
- 风险：最高。必须先补 UI 回归测试与槽链登记，再动壳。

### P3 打磨

- 产出：空态 / 加载态 / 错误态三件套；动效（120–180ms，尊重「减少动态效果」）；快捷键全覆盖与快捷键帮助页；设置页分组重排；对比度与焦点环校验。

---

## 验收标准

每阶段都必须满足：

1. `python tests/run_all.py` 全绿。
2. `python tests/test_slot_refs.py` 通过；**新增 widget 模块必须登记进 `LOCAL_FILES`**，否则槽链审计会漏检。
3. `python dev/render_screenshot.py` 产出截图，按走查清单逐项核对：
   - 无内联样式残留（`Grep "setStyleSheet"` 在 `widgets/` 下为 0 处，除主题模块）；
   - 四种判定态（真无损 / 疑似升频 / 假无损 / 有损转码）在列表与 Inspector 中颜色一致；
   - 空态、加载态、错误态各有一张截图；
   - 1440×900 与 1280×800 两档分辨率不出现截断或重叠。
4. `python dev/bench_table.py` 与改版前基线对比，滚动与排序不得慢于基线 15%（先记录基线再改）。
5. Token 表对比度校验：正文 / 次要文字对底色 ≥ 4.5:1，语义色对卡片底 ≥ 3:1。
6. 打包冒烟按既有发版流程执行（见 `docs/release/release_notes_v3.0.0.md`），产物可启动、可扫描。
7. 每阶段单独提交，提交信息注明阶段与回退方式。

---

## 风险与回退

| 风险 | 缓解 | 回退 |
|---|---|---|
| QSS 覆盖顺序导致「改了没生效」 | P0 先清内联，再上主题 | 保留旧 `resources/style.qss`，改加载入口即可切回 |
| 表格 delegate 拖慢大曲库 | delegate 只绘制、不计算；频谱数据缓存在 model | 单文件 revert delegate |
| 动壳碰坏控制器接线 | P2 前先补 UI 回归测试 + 槽链登记；只加不改 | P2 独立提交，可 revert 到 P1 |
| 视觉改完「好看但更难用」 | 每阶段跑真实扫描截图走查；Inspector 先只读再给动作 | 阶段内回退 |
| 第三方图标 / 字体授权 | 只用 MIT / OFL，登记来源 | 换内置绘制图标 |

---

## 依赖

- 前置：视觉方向已拍板为 **Modern Dark Product**（本任务书据此编写）；演示页 `docs/design/prototypes/SonicCheck_四套视觉方向演示.html` 作为视觉基准。
- D-UI-1～D-UI-5 已于 2026-12-22 拍板（DEC-027），见下。

### 已拍板（2026-12-22，登记为 DEC-027）

| 编号 | 决定 | 依据 |
|---|---|---|
| D-UI-1 | 合并为单壳，但**复用壳**而非重写壳；放 P2，P0/P1 只统一皮肤 | 工作台仅在 `app_controllers.py:1367-1402` 懒创建并接线，`main_window.py` 零引用；成本在视图层与 6 个 UI 测试 |
| D-UI-2 | 分三类：只读类并入 Inspector；带写动作的流程保留对话框但由 Inspector 发起并预填选中行；危险确认永久保留，只改文案 | 现状约 19 处 `dialog.exec()` + 10 处 `box.exec()`；真正伤体验的是「只读查看也要打断」 |
| D-UI-3 | 做，但先建动作注册表，P2 再上 `Ctrl+K`；时间紧则只做注册表 + 10 个核心快捷键 | 全库 `QShortcut / QKeySequence / setShortcut` 零命中，主窗口无菜单栏，零历史冲突 |
| D-UI-4 | 图标允许（线性 SVG，MIT，20–30 个，登记来源与许可证）；**字体不引入** | 本机 Qt 6.11.0 + `QtSvg` / `QtSvgWidgets` 可用，无需新依赖；字体文件会涨体积，离屏渲染已靠 `msyh.ttc` 兜底 |
| D-UI-5 | 不留运行时主题开关，只保留旧 `resources/style.qss` 备退 | `widgets/settings_dialog.py` 主题/外观零命中，开关属新增功能；回退靠每阶段独立提交 + `git revert` |

开工前置：D-UI-4、D-UI-5 需在 P0 前确认（已确认）；D-UI-1～D-UI-3 在 P2 开工前复核即可。
