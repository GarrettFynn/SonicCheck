# SonicCheck Modern Dark 改版 · 独立交叉审查与验证任务书

> 角色：独立审查员（不参与前期实现，按本任务书自行取证、自行复跑，不照抄既有结论）
> 项目：`D:\Dev\SoundProject\SonicCheck`
> 分支/版本：`main`，HEAD `b32f089`（APP_VERSION 3.1.0，Modern Dark P0–P3 已完成、未推送、未打 tag、未发版）
> 审查性质：**只读审查 + 可执行验证**，产出问题清单与放行结论，不修改仓库代码

---

## 一、背景与起点

- 起点提交：`b14f8ac`（v3.0.0 已发布）。本次改版从 `b14f8ac` 到 `b32f089` 共 10 个本地提交。
- 阶段提交：
  - P0 `c64075e` 主题骨架
  - P1 `35004d7` 组件集/结果表 delegate/统计卡/只读 Inspector
  - P2a `b60489e` 壳层视觉收口
  - P2b-1 `91f3f06` 动作注册表/核心快捷键/Ctrl+K 命令面板
  - P2b-2 `1043e29` 单壳合壳（左导航 + 工作台嵌入 + 顶栏曲库切换器）
  - P2c-1 `f2af5f6` Inspector 接管只读详情/对比/结果
  - P2c-2 `c0c2fbe` Inspector 写动作入口（待处理队列/AI 建议复核预填）
  - P2d `e891e95` 顶栏入口收口、扫描设置弹层、旧入口兼容
  - P3 `4242acc` 快捷键/Toast 撤销/动效/设置页卡片重排/空加载错误三态
  - 版本号 `b32f089` v3.1.0 + 发布说明
- 任务书与原型为工作区未跟踪文件（不在 git 中，但本机可读）：
  - `docs/tasks/TASK_ModernDark界面改版.md`
  - `docs/design/prototypes/SonicCheck_四套视觉方向演示.html`（看 `#modern`）
- DEC-027 五项拍板在 internal 分支，用命令读取（工作区没有 `docs/project-memory/`）：
  - `git show internal:docs/project-memory/product/decisions.md`
- 环境：Windows，PowerShell 7；Python 路径固定为 `C:\Program Files\Python311\python.exe`（裸 `python` 无 PyQt6）。

---

## 二、硬约束（逐条核验，任何违反都算 P0）

1. 不改 `core/`、不改 `SonicCheck.spec`、不改 `core/analyzer.py` 判定口径（`ENGINE_VERSION=1`）。
2. 不改状态库 schema（`SCHEMA_VERSION=6`）。
3. 保持 PyQt6 Widgets + QSS，不换 GUI 框架。
4. 结果表保持 `QTableView + model`，禁止 per-row widget。
5. 保留 `main.load_stylesheet(app)` 的函数名与签名（`dev/render_screenshot.py`、`dev/render_m3_dialog.py` 依赖）。
6. QSS 只能内存渲染后 `setStyleSheet`，不得运行时写 `resources/`；`resources/style.qss` 旧备退仍保留。
7. `widgets/` 与根模块不得有内联 `setStyleSheet` 残留（主题模块 `widgets/theme/qss.py` 除外）。
8. 图标为线性 SVG、MIT、20–30 个，来源与许可证已登记。
9. 新增 widget 模块必须登记在 `tests/test_slot_refs.py` 的 `LOCAL_FILES`。
10. 不信任前序结论：每项都要给出你复跑得到的实际输出/证据。

---

## 三、必读材料（按顺序）

1. `docs/tasks/TASK_ModernDark界面改版.md` —— 重点看「设计要点」「交接须知（P0/P1 必读）」「分步实施 P0–P3」「验收标准」及 DEC-027。
2. `docs/design/prototypes/SonicCheck_四套视觉方向演示.html` 的 `#modern` 一套。
3. `git show internal:docs/project-memory/product/decisions.md`
4. `docs/release/release_notes_v3.1.0.md`（当前状态「待发布」）与 `docs/release/release_notes_v3.0.0.md` 中的发版/打包记录。
5. `git log --oneline b14f8ac..HEAD` 与关键 diff：`git diff b14f8ac..HEAD --stat`。
6. 必要源码：`main.py`、`main_window.py`、`widgets/theme/*`、`resources/theme/dark.qss.tpl`、`widgets/ui_kit/*`、`widgets/result_table.py`、`widgets/result_delegate.py`、`widgets/inspector_panel.py`、`widgets/settings_dialog.py`、`widgets/scan_settings_dialog.py`、`widgets/shortcuts_dialog.py`、`widgets/nav_rail.py`、`widgets/action_registry.py`、`widgets/command_palette.py`、`widgets/left_panel.py`。

---

## 四、审查纪律

- **只读零写**：不得修改、格式化、删除仓库中的任何文件；不得 `git add/commit/push`；不得打 tag；不得发 Release；不得修改 `build/`、`dist/` 或 `SonicCheck.spec`。
- 可以运行测试/截图/基准/临时打包；所有临时文件只写到 `$env:TEMP\`，结束后清理。
- 不得用「测试通过」代替真实行为验证：至少抽查关键 UI 行为的实际控件状态、可见性、焦点、几何尺寸或截图。
- 发现与任务书不符的代码事实时：先记录事实与证据，不自行改口径、不扩大范围。
- 区分「事实」「推断」「待确认」，所有问题必须附：严重级别、复现步骤/命令、期望 vs 实际、文件:行号或截图/输出证据、建议修复方向。
- 不对风格偏好泛泛而谈；只报可验证的缺陷、偏离任务书之处、回归风险、测试盲区与发布风险。

---

## 五、验证清单与命令

在 PowerShell 中先执行：

```powershell
Set-Location "D:\Dev\SoundProject\SonicCheck"
git status --short
git log --oneline b14f8ac..HEAD
```

### A. 静态与约束审计

```powershell
git diff --name-only b14f8ac..HEAD -- core/ SonicCheck.spec
git grep -n "setStyleSheet(" -- widgets/ *.py
git grep -n "def load_stylesheet" main.py
git grep -n "APP_VERSION\|SCHEMA_VERSION\|ENGINE_VERSION" -- main_window.py core/ | Select-Object -First 20
git log b14f8ac..HEAD --format="%h %s%n%b"
```

重点核验：

- `core/`、`SonicCheck.spec` 是否零改动；`APP_VERSION=3.1.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`。
- `setStyleSheet` 是否仅剩 `widgets/theme/qss.py`；主题模块之外是否还有内联样式。
- `main.load_stylesheet(app)` 签名是否仍被 `dev/render_screenshot.py`、`dev/render_m3_dialog.py` 正常导入。
- 结果表是否仍为 `QTableView + QAbstractTableModel`（或等价 model），无 per-row `setCellWidget`。
- 图标数量是否为 20–30；`resources/icons/ATTRIBUTION.md` 与 `LICENSE` 是否登记来源与 MIT。
- 新增 widget 模块是否都登记 `tests/test_slot_refs.py` 的 `LOCAL_FILES`。
- 每个阶段提交信息是否注明阶段与回退方式。

### B. 全量门禁复跑

```powershell
$env:QT_QPA_PLATFORM='offscreen'
& "C:\Program Files\Python311\python.exe" tests/run_all.py
& "C:\Program Files\Python311\python.exe" tests/test_slot_refs.py
& "C:\Program Files\Python311\python.exe" dev/bench_table.py
& "C:\Program Files\Python311\python.exe" dev/render_screenshot.py
```

核验：

- `run_all.py` 是否全绿；记录套件数与失败项。
- `test_slot_refs.py` 是否通过；记录类/方法数与是否覆盖新模块。
- 基准四项数据与 P1 基线（`dev/_bench_after_p1.txt`：1.39 / 0.57 / 0.817 / 0.226）对比，是否不慢于基线 15%；注意脚本内文字提示「验收 <0.3s」可能是旧标签，但门禁标准以任务书相对基线为准，如实记录。
- 截图是否全部重新生成；按任务书走查清单核对：
  - 四种判定态（真无损 / 疑似升频 / 假无损 / 有损转码）列表与 Inspector 颜色是否一致；
  - 空态 / 加载态 / 错误态各有截图，且操作入口可见；
  - 1440×900 与 1280×800 两档无截断、无重叠、无文字溢出；
  - 检查 `dev/p0_state_*`、`dev/m2_scan_screenshot*.png`、`dev/p2b2_*`、`dev/p2c1_*`、`dev/p2c2_*`、`dev/p2d_*`、`dev/p3_*` 等现成截图；必要时在 `$env:TEMP` 里另存对比截图。
- Token 对比度：正文/次要文字对底色 ≥4.5:1，语义色对卡片底 ≥3:1；从 `tests/test_theme_p3.py` 或 `widgets/theme/tokens.py` 复核数值。

### C. 功能与交互交叉抽查（不能只看测试文件）

自行编写临时脚本（放在 `$env:TEMP`、用 `QT_QPA_PLATFORM=offscreen`，不写仓库）或阅读实现后现场验证，至少覆盖：

1. **四态行为**：空态按钮 `选择文件夹…`、筛选无匹配 `清除筛选`、加载态 `停止扫描`、错误态 `重新选择文件夹` 的可见性、发射信号与实际槽函数；确认真实扫描开始时旧行是否清空、加载覆盖层是否只在该显示时出现。
2. **快捷键**：全局 `Ctrl+1..5`、`Ctrl+K` 命令面板、`Ctrl+N` 新建扫描、`Ctrl+/` 快捷键帮助；结果表聚焦时 `J/K/Enter`；搜索框获得焦点时 `J/K/Enter` 不被拦截；检查 `action_registry` 总数/面板可见数/contextual 动作与帮助页行是否一致。
3. **Toast**：扫描设置保存后可撤销；安全模式切换后可撤销；点击撤销后值恢复、Toast 隐藏/或后续提示是否合理；Toast 是否避开日志条和底部统计卡。
4. **设置与弹层**：`SettingsDialog` 五组 `SettingsCard` 字段对象与 `values()` 键未变、QSettings 键未变、滚动区在 1280×800 可操作；`ScanSettingsDialog` 的字段/返回值/格式解锁信号；旧隐藏控件仍保留兼容。
5. **Inspector**：只读详情/对比/结果切换；写动作入口预填当前选中行/组；无选中项时 Enter/按钮的降级提示；窄宽下空态文案折行不重叠。
6. **单壳与旧入口**：左导航五项切换；工作台页嵌入；顶栏曲库切换器；旧 `btn_cockpit`、`btn_receipts` 隐藏但对象/信号仍存在；旧三个对话框可导入。
7. **动效与无障碍**：`SONICCHECK_REDUCE_MOTION=1` / `=0` 行为；离屏平台默认关闭动效；焦点环在主要交互控件上可见；Tab 顺序是否有明显陷阱；对比度是否如测试所报。
8. **异常与边界**：非法路径 `set_folder` 错误态；缺少 ffmpeg/ffprobe 时的错误态与「查看使用指南」动作；反复扫描/停止、空目录、只有 DRM 文件等状态切换是否残留错误/加载覆盖层。

### D. 冻结版打包冒烟（不要覆盖现有 build/dist）

现有 `build/` 可能被旧进程/文件锁占用；先看是否有残留 `SonicCheck` 进程，但不要强删用户文件。使用临时目录：

```powershell
$dist = "$env:TEMP\sc_cross_dist"
$work = "$env:TEMP\sc_cross_build"
& "C:\Program Files\Python311\python.exe" -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work SonicCheck.spec
```

然后验证：

- 构建成功；`$dist\SonicCheck` 文件清单包含 `_internal\resources\theme\dark.qss.tpl` 与 26 枚图标；
- `SonicCheck.exe --scan <临时合成音频目录> --threads 2 --seconds 5 --out <临时CSV> --fresh` 退出码 0、CSV 行数正确（可用 `resources\ffmpeg\ffmpeg.exe` 生成 3 秒 FLAC/AAC 夹具）；
- 启动 GUI：进程存活、窗口标题为 `声鉴·曲库管家 SonicCheck v3.1.0`、截图确认 Modern Dark/QSS/图标生效；观察首次启动是否弹出既有「使用指南」以及关闭后的主界面状态；
- 不要上传、不要打 tag、不要发版；结束后删除临时文件并确认 `git status` 未新增仓库改动。

---

## 六、输出格式（直接回复审查报告）

1. **总结论**：通过 / 有条件通过 / 不通过；是否建议放行正式打包与发版。
2. **硬约束核验表**：逐条 PASS/FAIL + 证据命令输出。
3. **门禁数据表**：run_all、slot_refs、bench（含基线对比）、对比度、截图走查、冻结版冒烟。
4. **问题清单**（按 P0 阻断 / P1 重要 / P2 一般 / P3 建议排序）：
   - 编号、标题、级别、证据（文件:行号 / 命令 / 截图路径）、复现步骤、期望、实际、建议修复（不写代码补丁也可给方向）。
5. **改进建议（任务书范围内）**：只列有证据、值得做的改进；区分「必须修」与「可选优化」。
6. **发布物料检查**：确认 release notes / README 中的版本号、链接、占位符、未跟踪文件引用（尤其任务书链接是否会在 GitHub 断链）。
7. **未验证项与盲区**：如实列出你没能验证的项目及原因。

---

## 七、启动指令（给接手模型的一句话指令）

> 请读取 `D:\Dev\SoundProject\SonicCheck\docs\reviews\TASK_ModernDark交叉审查与验证.md` 全文，按任务书执行独立交叉审查与验证：只读不修改仓库、不提交不推送，自行复跑测试/截图/基准/冻结版冒烟，并输出符合第六节格式的审查报告。