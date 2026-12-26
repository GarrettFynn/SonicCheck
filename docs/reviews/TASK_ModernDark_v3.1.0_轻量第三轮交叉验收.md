# SonicCheck Modern Dark v3.1.0 · 轻量第三轮交叉验收任务书

> 角色：第三轮独立验收员（建议换用未参与前两轮实现与审查的模型；只读、限时、按证据说话）
> 项目：`D:\Dev\SoundProject\SonicCheck`
> 分支/版本：`main`，HEAD `0798c81`（`fix(ui): 闭合第二轮交叉审查阻断项与同批 P2`），`APP_VERSION=3.1.0`；尚未 push、未打 tag、未发 Release
> 审查性质：**只读定向复核**，只判断“能否放行 / 是否有必须再修的回归”，不修改仓库代码

---

## 一、背景与本次目标

- 第一轮交叉审查后修复提交为 `9899859`；第二轮复审判定“有条件放行”，指出 R2-01～R2-06、R2-09 仍需修复，并披露 P3-04、P3-05。
- 本轮提交 `0798c81`（14 个文件，+261/−46）声称闭合上述问题，并已通过本地全量测试、slot 审计、5 轮 bench、截图重渲与临时冻结包冒烟。
- **本次第三轮只回答三个问题**：
  1. `0798c81` 是否真正闭合 R2-01、R2-02、R2-03、R2-04、R2-05、R2-06、R2-09，而不是只让测试变绿？
  2. 这些修复是否引入新的发版阻断项（P0/P1）或明显回归？
  3. 是否还有同批值得修、且可复现的 P2？其余 P3 只记录，不阻断发版。
- 限时：一轮 30–45 分钟。时间不够就停止扩展，如实报告已验/未验，不做开放式全仓挑刺。

---

## 二、审查范围

只审 `9899859..0798c81` 的改动及其直接调用面：

- `README.md`、`docs/release/release_notes_v3.1.0.md`
- `app_controllers.py`（`_EnumWorker`、`ScanController` 枚举/取消/停止汇总、`FileOpsController._show_query_results`）
- `main_window.py`（`_apply_safe_checked`、`on_scan_settings`）
- `widgets/inspector_panel.py`（对比表列宽/行高/路径行/滚动）
- `tests/test_theme_review_fixes.py`
- 8 张重渲的 `dev/*.png` 截图

**不重开旧战场**：P3-04（模型 `DisplayRole`/排序筛选/导出范围仍按二态 `is_fake`）、P3-05（`TEXT_MUTED` 与主按钮渐变对比度低于 4.5:1）、窄窗 ≤1000px 工具栏溢出、纯 DRM 汇总文案等已在发布说明披露，默认不阻断；除非发现新的错误证据足以升级为 P1/P2，否则一句带过。

---

## 三、硬约束与纪律

1. **只读零写**：不改、不格式化、不删除仓库中任何文件；不 `git add/commit/push`、不打 tag、不发 Release、不修改 `build/`、`dist/`、`SonicCheck.spec`。工作区已有大量未跟踪日志、历史任务书与原型，属于既有杂物，不要清理也不要提交。
2. 临时文件只写 `$env:TEMP\sc_review3_*`，结束后清理。
3. 不要在仓库内运行 `dev/render_screenshot.py`（会覆盖已跟踪 PNG）；需要重渲时把工作树复制到临时目录再跑，或只检查已提交截图。
4. 运行测试默认 `QT_QPA_PLATFORM=offscreen`，Python 固定用 `C:\Program Files\Python311\python.exe`。`tests/test_theme_review_fixes.py` 已设临时 INI 隔离；若另跑会读写真实 `QSettings` 的脚本或冻结 GUI，先备份/隔离 `HKCU\Software\SonicCheck`。
5. **不信任现成数字**：发布说明里的 48/48、47 套件、548 方法、bench 中位数只能当线索，必须复跑并记录退出码；若出现“打印通过但退出码非 0”，按不稳定/回归报告。
6. 只报可复现缺陷、约束偏离、回归风险、测试盲区与发布风险；不做纯风格偏好或大重构建议。每个问题附：级别、文件:行号或命令、复现步骤、期望 vs 实际、建议方向。

---

## 四、定向验收清单

> 逐项给 `PASS / PARTIAL / FAIL` + 自己复跑得到的证据；不要只引用测试名或提交说明。

### A. R2-01 发布物料一致性

- 全文检查 `README.md`：当前正式版仍为 v3.0.0；下载区不得再直接引导下载未发布的 `SonicCheck_v3.1.0_win64.zip`；同时检查其它章节、表格、AtomGit 镜像说明是否自相矛盾。
- 检查 `docs/release/release_notes_v3.1.0.md`：无「待回填」占位；无指向未跟踪任务书/原型的死链（任务书只可纯文本提及并说明未入库）；相对链接均被 `git ls-files` 跟踪。
- 核对发布说明里的实测数字与复跑结果：测试套件数、`test_theme_review_fixes.py` 通过数、slot_refs 类/方法数、bench 数字、P3 披露是否与当前 HEAD 一致。

### B. R2-02 / R2-03 枚举异常、取消与停止日志

- 用临时脚本或 monkeypatch 模拟 `find_audio_files` 抛 `OSError`：确认 `_enumerating`、`_enum_worker`、左栏 `_scanning`、开始/选择按钮、进度条、结果表错误态、日志、重新选择文件夹动作均正确复位；再从错误态改选正常目录并扫描，能恢复正常。
- 测竞态：清点未完成时停止再立刻重开；旧 worker 迟到成功/迟到异常；取消与异常同时发生；连续开始-停止-再开始；确认旧代次结果不覆盖新状态、不残留加载态/进度文本/按钮禁用，且 `_EnumWorker` 取消后不再 emit 有效结果。
- 检查停止时汇总日志：`cancelled`（PENDING/ANALYZING）只计入已取消，不计入失败；`STATUS_ERROR` 才计入失败；补看全部成功、全部取消、混合、含 DRM 等边界。
- 核对枚举开始/取消/异常时 `progress.reset()` 不会误清正在分析阶段的进度或引入新的显示回归。

### C. R2-04 Inspector 对比表

- 构造长路径、超长文件名、两文件同名不同目录、普通两文件等数据，在 1440×900、1280×800、窄 Inspector 下检查：
  - 全部指标行（含末行「文件路径」）完整可见，`visualRect.bottom <= viewport.bottom`，没有因为 `ScrollBarAsNeeded` 或横滚条出现而裁行/重叠；
  - 表头与普通单元格不被异常截断，指标列宽按最长标题计算，文件列宽封顶 240px；横向滚动条可见且为 `ScrollPerPixel`；
  - 「文件路径」单元格只显示文件名、tooltip 为完整路径；文件列表头 tooltip 仍为完整路径；
  - 若可行，用 `QT_SCALE_FACTOR=1.25/1.5` 或改大字体检查固定高度公式是否仍成立（不行就列入未验证，不要猜）。
- 同名不同目录时对比表可读性若下降，只作为 P3 改进建议记录，不阻断。

### D. R2-05 扫描设置撤销与信号

- 保存扫描设置改变安全模式（开/关两个方向）后点撤销：确认不出现二次 Toast/日志轰炸，`chk_safe`、`settings/safe`、安全模式标签、扫描摘要、恢复/安全输出相关按钮状态一致，信号未被永久阻断。
- 检查重复保存/撤销、只改线程/时长不改安全模式、格式解锁分支不写回不弹 Toast；检查 `_apply_safe_checked` 的 `announce` 语义与实际日志/Toast 是否吻合。

### E. R2-06 / R2-09 测试有效性与查询明细

- 复跑 `tests/test_theme_review_fixes.py`，记录实际项数与退出码；确认 QSettings 隔离确实指向临时 INI、finally 清理目录且不污染真实注册表。
- 抽查新断言是否真能抓住回归（时间允许时在临时副本做 1 个变异即可，例如改坏 QSS 图标 URL 或让枚举异常不再复位 UI，确认测试 rc≠0；不要改仓库）。
- 构造六种判定输入，核对自然语言查询明细全部走 `verdict_for` 六态，不再出现二态归类；核对是否还有同一路径上的明显二态残留（仅报证据）。

### F. 最小门禁复跑

```powershell
Set-Location "D:\Dev\SoundProject\SonicCheck"
git rev-parse --short HEAD
git diff --stat 9899859..0798c81
git diff --name-only 9899859..0798c81 -- core/ SonicCheck.spec resources/controls
$env:QT_QPA_PLATFORM='offscreen'
$py = "C:\Program Files\Python311\python.exe"
& $py tests/test_theme_review_fixes.py; Write-Output "review_fixes exit=$LASTEXITCODE"
& $py tests/test_slot_refs.py; Write-Output "slot_refs exit=$LASTEXITCODE"
& $py tests/run_all.py; Write-Output "run_all exit=$LASTEXITCODE"
& $py dev/bench_table.py; Write-Output "bench exit=$LASTEXITCODE"
```

- 受影响套件至少抽查 `test_theme_p2c.py`、`test_theme_p2d.py`、`test_theme_p3.py`、`test_v22_ui.py`。
- bench 跑 1–3 轮取中位/单轮即可，对比 P1 基线 `dev/_bench_after_p1.txt`（1.39 / 0.57 / 0.817 / 0.226 秒），四项不得慢于基线 +15%；与发布说明的 5 轮中位数对照是否可信。
- 本轮未改 `SonicCheck.spec`、`core/` 与 `resources/`，**不要求重新 PyInstaller 打包**；只静态确认改动未触碰打包相关文件，并抽查 `resources/controls/{check.svg,radio-dot.svg}` 存在、8 张已提交截图可读且对比表/主界面无明显异常。若你发现资源或打包风险的实证，再决定是否临时构建并说明理由。

---

## 五、输出格式（直接回复审查报告）

1. **总结论**：放行 / 有条件放行 / 不放行；一句话说明理由。
2. **R2 闭合核验表**：R2-01、R2-02、R2-03、R2-04、R2-05、R2-06、R2-09 逐项 `PASS/PARTIAL/FAIL` + 证据。
3. **门禁复跑结果**：HEAD、改动文件数、`review_fixes`、`slot_refs`、`run_all`（套件数与退出码）、受影响套件、bench（与基线/发布说明对照）、截图/静态检查。
4. **新发现问题**：按 P0 阻断 / P1 重要 / P2 一般 / P3 建议；每条含证据、复现、期望 vs 实际、建议方向。没有就写“无”。
5. **发布物料与未验证项**：README/release notes 结论；时间盒内没验的项目及原因。

---

## 六、启动指令（复制给第三轮模型）

> 请读取 `D:\Dev\SoundProject\SonicCheck\docs\reviews\TASK_ModernDark_v3.1.0_轻量第三轮交叉验收.md` 全文，执行 SonicCheck v3.1.0 的轻量第三轮交叉验收。先确认仓库 `main` 的 HEAD 为 `0798c81`；全程只读不修改仓库、不提交不推送、不打 tag、不发布，临时文件只写 `$env:TEMP\sc_review3_*`，不要运行会覆盖 `dev/*.png` 的截图脚本。只审 `9899859..0798c81` 的改动及直接调用面：按第四、五节清单逐项复核 R2-01～R2-06、R2-09，重点检查枚举异常/取消竞态、扫描设置撤销状态、Inspector 对比表裁行与 DPI 边界、README/release notes 数字一致性；复跑指定测试与 bench 并记录退出码。限时 30–45 分钟，不做全仓风格审查；只报有证据、可复现的问题，按“放行 / 有条件放行 / 不放行”输出简洁报告。