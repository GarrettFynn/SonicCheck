# SonicCheck Modern Dark v3.1.0 · 修复后独立交叉测试与改进验证任务书（第二轮）

> 角色：独立复审员（未参与本轮修复；不照抄前序结论与修复提交说明，自行取证、自行复跑）
> 项目：`D:\Dev\SoundProject\SonicCheck`
> 分支/版本：`main`，HEAD `9899859`（`fix(ui): 修复 Modern Dark 交叉审查 P1/P2/P3 阻断项`），`APP_VERSION=3.1.0`，尚未推送、未打 tag、未发 Release
> 审查性质：**只读审查 + 独立交叉测试 + 可执行验证**；目标是判断是否还有发版阻断项、回归风险与值得进一步改进的问题，不修改仓库代码

---

## 一、背景与本次目标

- v3.1.0 Modern Dark 改版从 `b14f8ac`（v3.0.0）起步，第一轮独立交叉审查给出「有条件通过，不建议按当时 HEAD 发版」，列出 P1-01～P1-04、P2-01～P2-07、P3-01～P3-06。
- 随后本地提交 `9899859`（33 个文件变更，+782/−91）集中修复上述问题；P3-04、P3-05 未修，约定仅在发布说明「已知问题与边界」披露；P3-06 已顺手修复。
- **本次第二轮复审的目标**：
  1. 逐项核验 `9899859` 是否真正闭合 P1/P2/P3 问题，而不是只让新增测试变绿；
  2. 检查修复是否引入回归、过度适配测试、状态残留、资源/冻结包隐患或文档自相矛盾；
  3. 围绕「还有没有需要进一步改进的地方」给出证据充分的结论：哪些**发版前必须修**，哪些**可留到后续版本**。
- 当前发布状态：`README.md` 将 v3.0.0 写为当前正式版本、v3.1.0 写为待发布（安装包尚未发布）；`docs/release/release_notes_v3.1.0.md` 为「待发布」。不要默认这些文案已经全篇一致，需全文核对。

---

## 二、硬约束与审查纪律

1. **只读零写**：不得修改、格式化、删除仓库内任何文件；不得 `git add/commit/push`、打 tag、发 Release、上传附件；不得改 `build/`、`dist/`、`SonicCheck.spec`。
2. 仅允许在 `$env:TEMP\sc_review2_*` 下创建临时脚本、截图、合成音频、打包产物；结束后清理。
3. **不要直接在仓库里运行 `dev/render_screenshot.py`**：该脚本固定把产物写到仓库 `dev/`，会覆盖已跟踪 PNG。需要重渲染时，把工作树复制到临时目录再运行，或只检查现有已提交截图；仓库内不得产生新的修改。
4. 测试默认隔离 `QSettings`；若启动冻结版 GUI，先注意它会读写 `HKCU\Software\SonicCheck`，不要破坏用户既有配置（必要时先导出备份、结束后还原）。
5. **不信任前序结论**：`tests/test_theme_review_fixes.py` 的 39 条检查、发布说明里的数字、修复提交说明，全部只能作为线索；每项结论都要给出你复跑得到的行为证据。
6. 区分「事实」「推断」「待确认」；只报可验证的缺陷、偏离约束、回归风险、测试盲区和发布风险，不做无证据的主观风格挑刺。
7. 若发现新问题，必须附：级别、复现步骤/命令、期望 vs 实际、文件:行号或截图/输出证据、建议修复方向和是否阻断发版。

### 不变量（相对 `b14f8ac` 逐条核验）

- `core/` 与 `SonicCheck.spec` 零改动；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`APP_VERSION=3.1.0`。
- 仍为 PyQt6 Widgets + QSS；结果表仍为 `QTableView + model`，无 per-row widget。
- `main.load_stylesheet(app)` 名称与签名保留；QSS 仅内存渲染，不写 `resources/`；`resources/style.qss` 保留。
- `widgets/` 与根模块无内联 `setStyleSheet` 残留（主题模块 `widgets/theme/qss.py` 除外）。
- `resources/theme/` 只允许存在模板 `dark.qss.tpl`（P0 门禁要求）；控件 SVG 已放到 `resources/controls/`，不要误以为在 `resources/theme/controls/`。
- `resources/icons/` 线性图标 20–30 枚，来源与 MIT 许可登记仍在；新增控件 SVG 的用途/来源是否清楚可单独作为改进建议评估。

---

## 三、必读材料

1. 当前提交与变更：`git log --oneline b14f8ac..HEAD`、`git show --stat 9899859`、`git show 9899859 --`。
2. 发布材料：`README.md`（**全文**）、`docs/release/release_notes_v3.1.0.md`、`docs/release/release_notes_v3.0.0.md`、`docs/design/ARCHITECTURE.md`、`docs/design/WORKBENCH.md`、`docs/design/DATA_MODEL.md`。
3. 回归测试：`tests/test_theme_review_fixes.py`、`tests/test_theme_p0.py`、`tests/test_theme_p1.py`、`tests/test_theme_p2a.py`、`tests/test_theme_p2b2.py`、`tests/test_theme_p2c.py`、`tests/test_theme_p2d.py`、`tests/test_theme_p3.py`、`tests/test_slot_refs.py`、`tests/run_all.py`。
4. 关键源码：`main_window.py`、`app_controllers.py`、`widgets/result_table.py`、`widgets/result_model.py`、`widgets/result_style.py`、`widgets/left_panel.py`、`widgets/inspector_panel.py`、`widgets/compare_dialog.py`、`widgets/summary_bar.py`、`widgets/theme/qss.py`、`resources/theme/dark.qss.tpl`、`resources/controls/*.svg`、`widgets/ui_kit/toast.py`、`widgets/shortcuts_dialog.py`、`widgets/workbench_window.py`、`widgets/health_panel.py`、`dev/bench_table.py`。
5. 上一轮任务书（仅作背景，HEAD 与版本已过时，不要照抄）：`docs/reviews/TASK_ModernDark交叉审查与验证.md`（本地未跟踪文件）。
6. 如需 DEC-027 等背景：`git show internal:docs/project-memory/product/decisions.md`（工作区可能没有该目录）。

---

## 四、修复闭合核验清单（逐项独立验证）

> 每一项都要给出 `PASS / PARTIAL / FAIL` + 实际复现证据；不要只引用 `tests/test_theme_review_fixes.py` 的断言。

### P1

- **P1-01 列宽与按钮布局**：在 1280×800 与 1440×900 下实际构造主窗口，检查结果表文件名列是否 ≥220px、总列宽不足时是否有横向滚动、窗口继续缩窄/加宽是否动态重算；检查工具栏 6 个可见按钮是否按 `sizeHint` 保持最小宽度且单排不截断；检查左栏「选择文件夹」按钮是否独占整行且不被截断、「最近」是否移到来源标题行。顺带检查是否引入布局抖动或性能回退。
- **P1-02 六态判定同源**：用能产生 `真无损 / 疑似升频 / 假无损 / 有损转码 / 失败 / DRM` 的数据，逐项核对 Inspector 详情、Inspector 对比表、`CompareDialog` 判定行是否都走 `verdict_for(item)[0]`，列表徽章与 Inspector 是否一致，`有损转码` 不再被显示成 `假无损`。
- **P1-03 清点阶段取消**：构造慢枚举（monkeypatch 文件枚举或用临时 gate），在清点未完成时触发停止扫描，验证 UI 是否立刻恢复、状态是否复位、迟到枚举结果是否被丢弃；连续「开始→停止→再开始」是否会被旧枚举结果污染；正常枚举完成与异常分支是否仍工作。注意核查 `_EnumWorker` 的 `threading.Event`/代次逻辑是否存在竞态、线程清理或状态残留。
- **P1-04 发布物料**：全文检查 README 与 release notes：
  - 不出现未跟踪任务书死链（任务书只能以纯文本路径出现并说明未入库）；
  - 不出现不存在的 `SearchBox` 组件说法（搜索框为 `QLineEdit`，objectName `SearchEdit`）；
  - 不出现「待回填」等占位；
  - 不只检查 README 第 9 行，还要检查全文（尤其下载章节）是否仍把尚未发布的 v3.1.0 写成可直接下载；
  - release notes 中测试套件数、`39/39`、slot_refs 类/方法数、性能数字必须与你复跑结果一致；
  - 相对链接指向的文档是否已纳入 git（`git ls-files` 核验）。

### P2

- **P2-01 勾选框/单选钮**：核对 `resources/controls/check.svg`、`radio-dot.svg` 为白勾/白点；核对 `render_qss()` 生成的是运行时绝对路径（正常模式与 `sys._MEIPASS` 冻结模式、任意 CWD 下都指向实际存在的文件）；实际渲染 QCheckBox/QRadioButton 并像素验证选中态有白色符号、未选中态外观不坏、禁用态可接受；检查路径含空格/中文时 QSS `url("...")` 能否加载。
- **P2-02 Toast 避让与透明性**：在 1440×900 与 1280×800、日志折叠/展开、切换窗口尺寸/显示隐藏后，检查 Toast 是否避开状态栏、汇总统计卡和日志条；纯提示 Toast 是否鼠标穿透，带「撤销」的 Toast 是否可点击且点击回滚；检查 eventFilter 安装/卸载与重复调用是否安全、是否有递归重定位或对象销毁后回调风险。
- **P2-03 覆盖层优先级**：验证 `loading > 筛选无匹配 > error > empty > 默认` 的优先级；重点构造「先错误态，再输入无匹配搜索词」「加载中同时筛选无匹配」「清空筛选」等序列，确认过期错误态不会覆盖筛选结果、加载态不会被筛掉。
- **P2-04 格式解锁**：在 `ScanSettingsDialog` 修改参数后点格式解锁，确认不写回左栏控件、不写 QSettings、不弹保存 Toast、只进入既有 `on_unlock`；取消分支不改变参数；正常保存仍写回且 Toast 可撤销。
- **P2-05 汇总/日志六态口径**：核对统计卡标题与数值是否只计严格「真无损」；核对单曲日志与扫描完成汇总日志是否按六态分别计数（真无损、疑似升频、假无损、有损转码、失败/DRM），不要混淆假无损与有损转码，不要漏掉零项/全部失败等边界；兼容旧 `update_stats(total, fake, avg)` 调用是否仍合理。
- **P2-06 空目录重扫**：先扫描有数据的目录，再选择空目录或把目录清空后重扫，确认旧行、`_results`、进度、汇总全部清空并显示「没有找到音频文件」空态与「重新选择文件夹」入口；随后再扫描有效目录能否恢复正常。
- **P2-07 Inspector 对比表头**：窄 Inspector（约 260px）下对比表是否按内容铺开、支持横向滚动、文件列头完整显示且有完整路径 tooltip；高度是否给横向滚动条预留空间；窗口/面板变宽变窄后是否正常。

### P3 与顺带修复

- **P3-01**：快捷键帮助是否不再重复硬编码 `J/K/Enter`，行数与动作注册表一致，实际快捷键行为未被删掉。
- **P3-02**：嵌入单壳时内层 `tabBar` 是否隐藏，独立 `WorkbenchWindow` 兼容模式仍保留标签栏。
- **P3-03**：健康表「（当前）」「（未登记）」后缀是否只出现一次。
- **P3-06**：`dev/bench_table.py` 打印阈值与断言一致，回填/搜索断言确实执行。
- **P3-04 / P3-05 处置判断**：确认结果模型 `DisplayRole`/排序筛选/旧控制器仍是二态 `is_fake`，以及 `TEXT_MUTED`/白字对 accent 渐变对比度低于 4.5:1 的事实与影响范围；判断它们作为「已披露后续优化」是否可接受，还是应升级为发版前必修。

---

## 五、回归与「进一步改进」检查

### A. 静态与约束审计

```powershell
Set-Location "D:\Dev\SoundProject\SonicCheck"
git status --short
git log --oneline b14f8ac..HEAD
git diff --name-only b14f8ac..HEAD -- core/ SonicCheck.spec
git grep -n "setStyleSheet(" -- widgets/ *.py
git grep -n "def load_stylesheet" main.py
git grep -n "APP_VERSION\|ENGINE_VERSION\|SCHEMA_VERSION" -- main_window.py core/library_db.py core/analyzer.py
git ls-files docs/release docs/design resources/controls
```

同时检查 `9899859` 的 diff 是否有：硬编码几何/像素、重复状态分支、未清理旧引用、仅测试环境生效的补丁、资源路径假设、测试断言过拟合实现细节等。

### B. 全量门禁复跑（逐套件看退出码，不只看 stdout 文案）

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$py = "C:\Program Files\Python311\python.exe"
& $py tests/run_all.py; Write-Output "run_all exit=$LASTEXITCODE"
& $py tests/test_slot_refs.py; Write-Output "slot_refs exit=$LASTEXITCODE"
& $py tests/test_theme_review_fixes.py; Write-Output "review_fixes exit=$LASTEXITCODE"
& $py dev/bench_table.py; Write-Output "bench exit=$LASTEXITCODE"
```

- 记录实际套件数、slot_refs 类/方法数、bench 四项数据；建议 bench 至少跑 3–5 轮记录中位数，并与 P1 基线（`dev/_bench_after_p1.txt`：1.39 / 0.57 / 0.817 / 0.226 秒）比较，四项均应不超过基线 +15%。
- 特别注意：如果某测试最后打印「N/N 通过」但退出码非 0（例如 Qt 退出清理崩溃），必须单独报告为不稳定/回归风险，不要只看通过文案。
- 检查现有截图 `dev/m2_scan_screenshot*.png`、`dev/p0_state_*.png`、`dev/p2b2_*`、`dev/p2c1_*`、`dev/p2c2_*`、`dev/p2d_*`、`dev/p3_*`；如需重新渲染，复制工作树到 `$env:TEMP\sc_review2_copy` 后在那里运行，避免污染仓库。
- 可另写临时脚本（放 `$env:TEMP`）做对抗性验证：快速连续开始/停止、空目录/仅 DRM 目录/损坏文件、长文件名/深层路径、筛选与错误/加载交叠、Toast 在日志展开时重定位、QSS 在中文/空格路径下加载等。

### C. 冻结版打包冒烟（不要写入仓库 build/dist）

```powershell
$dist = "$env:TEMP\sc_review2_dist"
$work = "$env:TEMP\sc_review2_build"
& "C:\Program Files\Python311\python.exe" -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work SonicCheck.spec
```

验证：

- 构建成功，且 `_internal\resources\theme\dark.qss.tpl`、`_internal\resources\controls\check.svg`、`radio-dot.svg` 存在（注意不是旧的 `resources\theme\controls`）；
- 从与仓库无关的工作目录启动冻结版，确认 QSS 中控件图标路径指向 `_MEIPASS` 下真实文件；
- 冻结版 `--scan <临时合成音频目录> --threads 2 --seconds 5 --out <临时CSV> --fresh` 退出码 0、CSV 行数正确；
- 冻结版 GUI（可 `QT_QPA_PLATFORM=offscreen`）启动后进程存活，注意首次启动使用指南弹窗与 QSettings 隔离/还原；
- 不生成正式 `SonicCheck_v3.1.0_win64.zip`、不上传、不发布。

### D. 进一步改进审查维度（只列有证据的建议）

- **真实可用性**：键盘焦点环、Tab 顺序、屏幕阅读器/无障碍名称、高 DPI（125%/150%）、触控板/鼠标操作、超长路径、窄窗口。
- **状态一致性**：结果表模型二态与六态展示的残留偏差（P3-04）、Inspector 选中清理后按钮状态、Toast 与状态变化竞态、重复扫描/停止后的残留状态。
- **测试有效性**：新增 39 条检查是否真的能抓住回归（可尝试手动还原某处修复验证测试会失败，或指出漏测分支）；是否存在只在 offscreen 成立、像素阈值脆弱、忽略退出码的测试。
- **发布物料一致性**：README 全文、release notes、下载入口、未跟踪文件引用、测试数字与实跑数字。
- **架构与维护性**：重复判定逻辑、跨模块耦合、资源路径与打包约定是否有更稳妥做法。

---

## 六、输出格式（直接回复审查报告）

1. **总结论**：建议放行发版 / 有条件放行 / 不建议放行；明确列出是否仍有发版阻断项，以及「必须修」与「后续版本可优化」的边界。
2. **修复闭合核验表**：按 P1-01～P1-04、P2-01～P2-07、P3-01～P3-03、P3-06 逐项列 `PASS/PARTIAL/FAIL`、复现方式、实际结果、证据。P3-04/P3-05 单列处置建议。
3. **门禁实测数据表**：run_all 套件数与退出码、review_fixes、slot_refs、bench（含基线与中位数）、截图走查、冻结包冒烟、资源/版本常量核验。
4. **新发现问题清单**（按 P0 阻断 / P1 重要 / P2 一般 / P3 建议）：
   - 编号、标题、级别、文件:行号/命令/截图证据、复现步骤、期望 vs 实际、影响面、建议修复方向。
5. **进一步改进建议**：区分「发版前必须修」「建议同批小修」「可放到后续版本」；每条给依据与验证方式。
6. **发布物料检查**：版本号、链接、占位符、未跟踪文件引用、下载区表述、实跑数字一致性。
7. **未验证项与盲区**：如实列出未覆盖的环境/场景与原因。

---

## 七、启动指令（复制给接手模型）

> 请读取 `D:\Dev\SoundProject\SonicCheck\docs\reviews\TASK_ModernDark_v3.1.0_复审与验证.md` 全文，按任务书执行 SonicCheck v3.1.0（HEAD `9899859`）的第二轮独立交叉测试与改进验证。全程只读不修改仓库、不提交不推送、不打 tag、不发布；所有临时文件和临时打包只写 `$env:TEMP\sc_review2_*`，不要直接运行会覆盖 `dev/*.png` 的截图脚本。请逐项独立核验 P1-01～P1-04、P2-01～P2-07、P3-01～P3-03、P3-06 是否真正闭合，复跑全量测试/slot_refs/bench/截图检查/冻结版冒烟，重点寻找修复引入的回归与仍值得改进之处，并按第六节格式输出包含总结论、闭合核验表、门禁数据、问题清单与优先级建议的审查报告。