# SonicCheck v3.1.0 发布说明（Modern Dark 改版）

> 状态：**待发布**（P0–P3 本地验收与打包冒烟已完成；推送、打 tag、GitHub Release 与 AtomGit 镜像待批准）。
> 本版主题：**Modern Dark 界面改版**——PyQt6 Widgets + QSS 换皮 + 单壳信息架构。
> **不变量**：判定口径未变（`core/analyzer.py` 零改动，`ENGINE_VERSION=1`）；状态库 schema 未变（`SCHEMA_VERSION=6`）；
> 不换 GUI 框架，结果表仍为 `QTableView + model`，无 per-row widget；`main.load_stylesheet(app)` 名称与签名保留；
> QSS 仅内存渲染，不写 `resources/`；`SonicCheck.spec` 未改；旧窗口与控制器兼容入口保留。
> 本版 `APP_VERSION = "3.1.0"`（窗口标题与顶栏版本号同步）。

---

## 🎨 P0 主题骨架

- 新增 `widgets/theme/tokens.py`（纯数据 token）与 `resources/theme/dark.qss.tpl`（渲染函数内存注入 `setStyleSheet`）。
- 清除 8 处内联 `setStyleSheet`（`workbench_window.py` ×5、`tag_write_dialog.py` ×2、`organize_dialog.py` ×1）。
- `widgets/spectrum_view.py` 6 个硬编码 `QColor` 改为读取 token。
- 统一间距 / 圆角 / 字体；线性 SVG 图标体系（MIT，20–30 个，来源与许可证登记）。
- `main.py` 改走新主题加载，保留 `load_stylesheet(app)` 入口。

## 🧩 P1 组件与列表升级

- 新增 `widgets/ui_kit/`：`Card`、`Badge`、`IconButton`、`SegmentedControl`、`EmptyState`、`Toast`、`StatCard`、`SearchBox` 等。
- 结果表引入 delegate 绘制判定徽章/标记，新增统计卡与只读 Inspector 面板。
- `tests/test_theme_p1.py` 覆盖组件与结果表行为。

## 🪟 P2 单壳与导航

- **P2a 壳层视觉收口**：顶栏分级、左栏卡片、日志默认折叠、工具栏单排与「更多」菜单。
- **P2b-1 动作注册表**：全局动作统一登记、快捷键与 `Ctrl+K` 命令面板、隐藏日志抽屉切换。
- **P2b-2 单壳合壳**：新增 `widgets/nav_rail.py`（固定宽 148，五项：扫描鉴定 / 总览 / 跨库查歌 / 跨库查重 / 整理记录）；`MainWindow` 左导航 + `QStackedWidget`（扫描页 / 工作台页），`WorkbenchWindow` 改为可嵌入 `QWidget`；顶栏曲库切换器。
- **P2c-1 / P2c-2 Inspector**：只读详情 / 对比 / 结果模式；详情页「处置入口」接入待处理队列与 AI 建议复核，预选当前行/组。
- **P2d 入口收口**：顶栏旧入口退役；左栏扫描设置摘要与 `ScanSettingsDialog`（线程数 / 分析时长 / 安全模式 / 格式解锁），保存后 Toast 可撤销；旧控件与对话框保留隐藏兼容。

## ✨ P3 打磨

- **快捷键与帮助**：动作注册表扩展至 21 项；新增 `Ctrl+N` 新建扫描、`Ctrl+/` 快捷键帮助（`widgets/shortcuts_dialog.py`）；结果表聚焦时 `J / K` 移动选中行、`Enter` 展开并聚焦 Inspector 详情，输入框内不拦截按键。
- **Toast 与动效**：Toast 支持操作按钮（撤销）、底部避让日志条与淡入；`widgets/ui_kit/motion.py` 支持 Windows「显示动画」系统设置、`SONICCHECK_REDUCE_MOTION` 环境变量覆盖、离屏平台自动关闭。
- **三态覆盖层**：`widgets/result_table.py` 新增 `set_view_state`，统一空态（选择文件夹…）、筛选无匹配（清除筛选）、加载态（正在扫描曲库… / 停止扫描）、错误态（无法打开文件夹 / 重新选择文件夹；缺少 ffmpeg/ffprobe 时提示查看使用指南）。
- **设置页重排**：`widgets/settings_dialog.py` 改为 `QScrollArea + SettingsCard` 两列卡片网格；字段对象、`values()` 键结构与 QSettings 键不变。
- 修复窄面板 `EmptyState` 提示文字折行溢出（Inspector 右栏不再重叠）。

## ✅ 验收记录

- **全量测试**：`tests/run_all.py` 46 个套件全绿；`tests/test_theme_p3.py` 46/46；`tests/test_slot_refs.py` 50 个类 544 个方法通过（新增 `widgets/ui_kit/motion.py`、`widgets/shortcuts_dialog.py` 已登记）。
- **Token 对比度**：正文对卡片底 15.03:1、次要文字 7.11:1，均 ≥4.5:1；语义色 `ok` 9.67:1 / `warn` 11.13:1 / `bad` 6.72:1，均 ≥3:1。
- **列表性能**：`dev/bench_table.py` 2 万行——插入 1.02s、回填 0.32s、评分排序 0.458s、搜索过滤 0.133s，不慢于 P1 基线。
- **截图走查**：1440×900 与 1280×800 两档主界面；空态 / 加载态 / 错误态、四种判定态、Toast、快捷键帮助页、设置页、扫描设置弹层与 Inspector 对比/结果；顶栏无截断或重叠。
- **本地打包冒烟**：`pyinstaller --noconfirm --clean SonicCheck.spec` 成功；冻结版 GUI 启动正常、Modern Dark 生效；冻结版 `--scan` 合成音频退出码 0、CSV 正常产出；首次启动自动弹出既有「使用指南」对话框。

## ⚠️ 已知问题与边界

- 本版只改 UI/UX，不改判定口径、扫描逻辑与数据结构；旧兼容入口仍保留隐藏对象，未删除。
- 正式发版 zip（`SonicCheck_v3.1.0_win64.zip`）与 SHA256 待发布打包后补录；当前仅完成本地临时目录打包冒烟。
- Gitee 继续弃用（DEC-020），不再推送或发布。

## 📥 下载（发布后生效）

| 文件 | 说明 |
|---|---|
| **SonicCheck_v3.1.0_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置（待打包上传） |

- GitHub Release：待打 tag `v3.1.0` 后发布
- AtomGit 国内镜像：待 GitHub 发布后同步

> 完整更新历史见各版 `docs/release/release_notes_*.md`；上一已发布版本 [v3.0.0 工作台版](release_notes_v3.0.0.md)。

## 📚 相关文档

- 设计：[ARCHITECTURE.md](../design/ARCHITECTURE.md)、[WORKBENCH.md](../design/WORKBENCH.md)、[DATA_MODEL.md](../design/DATA_MODEL.md)
- 任务书：[TASK_ModernDark界面改版.md](../tasks/TASK_ModernDark界面改版.md)（工作区本地文件）
- 上一已发布版本：[v3.0.0 工作台版](release_notes_v3.0.0.md)