# SonicCheck v3.1.0 发布说明（Modern Dark 改版）

> 状态：**已发布**（v3.1.0，2026-12-24；P0–P3 本地验收、独立交叉审查、审查修复与发布前短复验均已完成）。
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

- 新增 `widgets/ui_kit/`：`Card`、`Badge`、`IconButton`、`SegmentedControl`、`EmptyState`、`Toast`、`StatCard`、`ScoreBar`、`Sparkline` 与 `motion` 动效工具；搜索框沿用普通 `QLineEdit`（对象名 `SearchEdit`）。
- 结果表引入 delegate 绘制判定徽章/标记，新增统计卡与只读 Inspector 面板。
- `tests/test_theme_p1.py` 覆盖组件与结果表行为。

## 🪟 P2 单壳与导航

- **P2a 壳层视觉收口**：顶栏分级、左栏卡片、日志默认折叠、工具栏单排与「更多」菜单。
- **P2b-1 动作注册表**：全局动作统一登记、快捷键与 `Ctrl+K` 命令面板、隐藏日志抽屉切换。
- **P2b-2 单壳合壳**：新增 `widgets/nav_rail.py`（固定宽 148，五项：扫描鉴定 / 总览 / 跨库查歌 / 跨库查重 / 整理记录）；`MainWindow` 左导航 + `QStackedWidget`（扫描页 / 工作台页），`WorkbenchWindow` 改为可嵌入 `QWidget`；顶栏曲库切换器。嵌入后隐藏内层重复标签栏，由左导航统一切换。
- **P2c-1 / P2c-2 Inspector**：只读详情 / 对比 / 结果模式；详情页「处置入口」接入待处理队列与 AI 建议复核，预选当前行/组。
- **P2d 入口收口**：顶栏旧入口退役；左栏扫描设置摘要与 `ScanSettingsDialog`（线程数 / 分析时长 / 安全模式 / 格式解锁），保存后 Toast 可撤销；旧控件与对话框保留隐藏兼容。点「格式解锁…」只进入解锁流程，不保存弹层内未确认参数。

## ✨ P3 打磨

- **快捷键与帮助**：动作注册表扩展至 21 项；新增 `Ctrl+N` 新建扫描、`Ctrl+/` 快捷键帮助（`widgets/shortcuts_dialog.py`）；结果表聚焦时 `J / K` 移动选中行、`Enter` 展开并聚焦 Inspector 详情，输入框内不拦截按键；帮助页直接读取动作注册表，不再重复硬编码上下文键。
- **本地播放**：扫描结果表与跨库查歌结果行双击（查歌表回车同效）调用系统默认播放器打开实际本地文件，右键菜单提供「用本地播放器播放」；只读动作，不改文件、不写状态库/账本；缺失文件或调用失败在主窗口走 Toast / 对话框提示。旧版详情窗口继续保留在 Inspector「旧版详情窗口（兼容）」入口；跨库查歌新增「在曲库中定位」按钮保留原下钻。
- **Toast 与动效**：Toast 支持操作按钮（撤销）、避开状态栏 / 汇总统计卡 / 日志条并随日志抽屉展开重定位，纯提示不拦截鼠标；`widgets/ui_kit/motion.py` 支持 Windows「显示动画」系统设置、`SONICCHECK_REDUCE_MOTION` 环境变量覆盖、离屏平台自动关闭。
- **三态覆盖层**：`widgets/result_table.py` 新增 `set_view_state`，统一空态（选择文件夹…）、筛选无匹配（清除筛选）、加载态（正在扫描曲库… / 停止扫描）、错误态（无法打开文件夹 / 重新选择文件夹；缺少 ffmpeg/ffprobe 时提示查看使用指南）；筛选无匹配优先于过期的错误态，真实加载态保持最高优先级。
- **设置页重排**：`widgets/settings_dialog.py` 改为 `QScrollArea + SettingsCard` 两列卡片网格；字段对象、`values()` 键结构与 QSettings 键不变。
- 修复窄面板 `EmptyState` 提示文字折行溢出（Inspector 右栏不再重叠）。

## 🔧 交叉审查修复（发布前）

- **列宽与按钮（P1-01）**：结果表文件名列保底 220px，其余列按固定紧凑宽分配，不足时允许横向滚动；左栏「选择文件夹」独占整行、最近文件夹移到栏目标题行；工具栏按钮最小宽度按 `sizeHint` 锁定并保持单排不截断。
- **判定口径统一（P1-02 / P2-05）**：Inspector 详情判定行、Inspector 对比表、`CompareDialog` 判定行全部复用 `verdict_for(item)` 六态；底部统计卡改名「真无损」并只计严格真无损；扫描过程日志与结束汇总日志按六态明细计数。
- **清点阶段取消与异常恢复（P1-03）**：枚举 worker 增加协作取消标志与代次校验；清点阶段点击「停止扫描」立即恢复按钮/加载态，迟到枚举结果直接丢弃；`find_audio_files` 抛异常时同样回主线程复位 UI 并显示「无法读取文件夹」错误态。
- **状态与交互（P2-03 / P2-04 / P2-06 / P2-07）**：搜索无匹配不再被过期错误态覆盖；扫描设置里点格式解锁不保存未确认参数，保存/撤销安全模式时阻断 `toggled` 信号避免二次 Toast 与状态回弹；空目录重扫先清旧行/结果/汇总并给出明确空态；Inspector 对比表按真实行高定高、列宽封顶、路径行仅显示文件名并把全路径放入 tooltip，横向滚动改为像素级并给文件表头补完整路径 tooltip。
- **视觉修复（P2-01 / P2-02）**：QCheckBox / QRadioButton 使用运行时绝对路径 SVG 资源绘制白色勾号与圆点（兼容冻结 `_internal` 与任意工作目录）；Toast 计入状态栏、统计卡与日志高度并监听日志面板尺寸变化重定位。
- **发布物料（P1-04）**：发布说明移除未跟踪任务书死链、修正组件名与验收数据并披露已知边界；发布前验收阶段 README 按待发布合同保持 v3.0.0 为当前正式版本，正式发布时已切换为 v3.1.0。
- **顺带清理（P3-01～P3-03 / P3-06）**：快捷键帮助去重；嵌入工作台隐藏内层 tabBar；健康表「（当前）/（未登记）」后缀去重；基准脚本打印阈值与断言一致并补充回填/搜索断言。
- **第二轮复审补丁（R2-01～R2-06 / R2-09）**：修复 README 下载区冲突、枚举异常分支、停止日志重复计失败、Inspector 对比表裁行、扫描设置撤销回弹、自然语言查询明细二态归类，并收紧 P2-01 图标像素与 P2-07 末行可见性测试断言。
- **第三轮轻量交叉验收补丁（R3 P2-A / P2-B / P2-C）**：重扫枚举异常时先清空旧行/结果/汇总并禁用导出、重命名、还原等动作，避免旧数据留在错误覆盖层下；左栏手动切换安全模式后的撤销改走静默状态同步，不再弹反向 Toast；`test_rename_flow.py` 收尾显式销毁 Qt 窗口并等待线程池，消除退出阶段偶发 `0xC0000005`；`run_all.py` 为子进程隔离 `SONICCHECK_CONFIG_DIR`，避免测试写入真实曲库注册表；README 使用指南同步为六列结果表与六态状态标签。

## ✅ 验收记录

- **全量测试**：`tests/run_all.py` 48 个套件全绿且整体退出码 0；`tests/test_play_local.py` 14/14（本地播放路径校验/系统调用/失败 Toast/旧详情兼容/跨库查歌路径回退）；`tests/test_marks.py` 36/36（含失效标记清理）；`tests/test_rename_flow.py` 6/6（含安全模式预览提示）；`tests/test_theme_p3.py` 46/46；`tests/test_theme_review_fixes.py` 54/54（覆盖 P1-01～P1-04、P2-01～P2-07、P3-01～P3-03、停止态进度/汇总与三轮复审补丁）；`tests/test_slot_refs.py` 50 个类 548 个方法通过。
- **发布前短复验**：空目录提示、停止扫描（`已停止 (x/y)` 与 `已停止，未全扫`）、安全模式重命名预览、同路径重扫清理旧标记、真实双击调用本地播放器均通过；冻结包在 100% 缩放下完成真机人工复验，125%/150% 为 offscreen `QT_SCALE_FACTOR` 自动化复验。
- **Token 对比度**：正文对卡片底 15.03:1、次要文字（`TEXT_SECONDARY`）7.11:1，均 ≥4.5:1；语义色 `ok` 9.67:1 / `warn` 11.13:1 / `bad` 6.72:1，均 ≥3:1。
- **列表性能**：`dev/bench_table.py` 2 万行——本机 5 轮中位：插入 0.86s（较 P1 基线 -38.1%）、回填 0.31s（-45.6%）、评分排序 0.434s（-46.9%）、搜索过滤 0.127s（-43.8%），均在 P1 基线 +15% 容差内；第二轮独立交叉审查 6 轮中位（插入 0.91s、回填 0.33s、排序 0.454s、搜索 0.1365s）亦全部快于基线。
- **截图走查**：1440×900 与 1280×800 两档主界面；空态 / 加载态 / 错误态、四种判定态、Toast、快捷键帮助页、设置页、扫描设置弹层与 Inspector 对比/结果；修复后重渲染核对文件名列、工具栏按钮、Toast 定位、勾选框/单选钮与对比表头。
- **本地打包冒烟**：`pyinstaller --noconfirm --clean SonicCheck.spec` 成功；冻结版 GUI 启动正常、Modern Dark 生效；冻结版 `--scan` 合成音频退出码 0、CSV 正常产出；首次启动自动弹出既有「使用指南」对话框。

## ⚠️ 已知问题与边界

- 本版只改 UI/UX，不改判定口径、扫描逻辑与数据结构；旧兼容入口仍保留隐藏对象，未删除。
- 第一至第三轮独立交叉审查指出的阻断项及同批 P2 问题已修复并补回归测试；仍保留的已知边界：
  - 结果模型 `DisplayRole` / 排序筛选与旧控制器筛选仍沿用二态 `is_fake` 契约；导出 CSV/报告的「仅真无损/仅假无损」范围也按 `is_fake` 归类（疑似升频暂归入「仅真无损」侧）。屏幕绘制、Inspector 详情/对比、汇总卡、扫描结束日志与自然语言查询明细已统一六态 `verdict_for`，模型字段迁移留待后续版本评估。
  - `TEXT_MUTED` 对卡片底约 3.76:1；主按钮 13px 白字对 accent 渐变全段约 3.17–3.69:1，低于普通文字 4.5:1 标准（`TEXT_SECONDARY` 对卡片底 7.11:1），留待后续主题对比度体系统一打磨。
  - Inspector 对比表「文件路径」行仅显示文件名、完整路径放在 tooltip；同组两文件同名不同目录时需悬停区分，后续可对重名列回退显示父目录短路径。
  - 原生 125%/150% DPI 缩放（当前仅 offscreen `QT_SCALE_FACTOR` 复验）、万级以上真实音频慢盘长压测、屏幕阅读器、超长路径与非管理员权限场景未纳入自动化验收，留待后续版本持续验证。
- 正式发版 zip：`SonicCheck_v3.1.0_win64.zip`（185,892,439 bytes，SHA256 `F725DBE18AB50713F38AB046052FAE70401483E312786C11AECD7C2BAE5D327D`），GitHub Release 与 AtomGit 国内镜像附件同名同 SHA256，以各自 v3.1.0 发布页为准。
- Gitee 继续弃用（DEC-020），不推送也不发布。

## 📥 下载

| 文件 | 说明 |
|---|---|
| **SonicCheck_v3.1.0_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置；185,892,439 bytes，SHA256 `F725DBE18AB50713F38AB046052FAE70401483E312786C11AECD7C2BAE5D327D` |

- GitHub Release：[v3.1.0](https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.1.0)
- AtomGit 国内镜像：https://atomgit.com/probe427/SonicCheck/releases （`main` 与 tag `v3.1.0` 已同步；v3.1.0 Release 与同名附件已上架，attach id `479530`；直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.1.0/SonicCheck_v3.1.0_win64.zip` 实测 HTTP 200、Content-Length 185892439、`application/zip`）

> 完整更新历史见各版 `docs/release/release_notes_*.md`；上一已发布版本 [v3.0.0 工作台版](release_notes_v3.0.0.md)。

## 📚 相关文档

- 设计：[ARCHITECTURE.md](../design/ARCHITECTURE.md)、[WORKBENCH.md](../design/WORKBENCH.md)、[DATA_MODEL.md](../design/DATA_MODEL.md)
- 任务书：`docs/tasks/TASK_ModernDark界面改版.md`（仅工作区本地文件，未纳入版本库）
- 上一已发布版本：[v3.0.0 工作台版](release_notes_v3.0.0.md)