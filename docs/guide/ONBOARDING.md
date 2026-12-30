# 接手须知（ONBOARDING）

> 读者：接手本项目开发的人或 AI。读完这份，你能独立跑起来、知道门禁在哪、
> 知道改哪里不会踩雷。**不需要通读全部文档**，需要时按 [INDEX.md](../INDEX.md) 查。
>
> ⚠️ **分支提示（2026-12-27 核对）**：`docs/INDEX.md`、`docs/project-memory/`（含 `dev/pitfalls.md`、`product/decisions.md`）与仓库根 `AGENTS.md` 只在本地 **`internal` 分支**（被 `.git/info/exclude` 排除，不在任何远端 main 上）；**main 工作区没有这些文件**，本文里指向它们的链接在 main 上打不开——可 `git switch internal` 或 `git show internal:<路径>` 查看（详见 [handoff/INDEX.md 第三节](../handoff/INDEX.md)）。遗留与候选事项见 [tasks/BACKLOG.md](../tasks/BACKLOG.md)。

## 一、项目是什么

**声鉴·曲库管家 SonicCheck** —— 面向 HiFi 爱好者的 Windows 桌面工具：
管理已下载的本地音乐，在传输到其他保存介质前做整理。

核心能力：

| 能力 | 说明 |
|---|---|
| 真假无损鉴定 | 频谱断崖 / -60dB 截止 / 24bit 但 DR<4 三规则 + 六维评分（**口径冻结**） |
| 曲库状态库 | `<曲库根>/.soniccheck/library.db`，增量扫描、变更日志、按批次撤销 |
| 重复与音质标记 | 六类标记（假无损 / 升频 / 低分 / 重复 / 新歌 / DRM 保护）统一进「待处理队列」，人工决定落库（决策记忆），标记 ≠ 删除 |
| 声纹去重 | chromaprint 指纹（落库复用）+ 后台比对 + 分片降内存 |
| 曲库管理 | 改名、标签改名、**标签写回（mutagen，写前备份可撤销）**、**目录归整**、**m3u8 歌单导出**、去重清除（隔离区可还原）、歌单导入、格式解锁、**新歌哨兵** |
| AI 辅助 | 灰区音质裁决 / 多模态频谱图裁决 / 文件名规范化 / 整库顾问 / 重复组保留建议 / 自然语言查询（**只建议不执行**，自带 API） |
| AI CLI | v3.2.0 Phase 0 + Phase 1 + Phase 2 + Phase 2B + **Phase 3** 已完成：机器优先命令行入口，**18 个命令**——只读 `capabilities` / `version` / `doctor` / `scan` / `query` / `report` / `duplicates` / `receipts` / `advise` / `verify` / `sentinel` / `export`（仅 `scan` 与 `sentinel --write` 写状态库，`export` 只写 `--out` 指定导出文件）；**受控写操作** `plan rename|organize|dedupe|tag-write` 四子命令全部实现（`dedupe` / `tag-write` 自 v3.2.2 合并补丁版起可用；v3.2.0 正式包内两子命令返回 `E_NOT_IMPLEMENTED`）；`--redact-paths` 脱敏曲库根路径；stdout 只有 JSON、`scan --format jsonl` 事件流、失败结构化、退出码约定 0/2/3/4/5/6/10–14/20/21/130；GUI 十一处写入口（Phase 3 五处 + v3.2.1 写回标签 / 去重清除 / 隔离区处置 + v3.2.2 还原清除 / 歌单复制 / 格式解锁产出）已切到同一服务层 / 加锁并共用写锁（11/11 全持锁）。设计书 [AI_CLI.md](../design/AI_CLI.md)、写服务设计书 [WRITE_SERVICE.md](../design/WRITE_SERVICE.md)（v1.7） |
| 多曲库 / 便携 | 工作台页（v3.1 单壳内，v3.0 起）多盘健康卡 + 跨库查歌 / 跨库查重 / 整理记录（旧「曲库驾驶舱」按钮已隐藏；便携模式开关在工作台健康卡，v3.1.1 起，兼容对话框内仍保留一份）；便携模式把设置 / AI 配置 / 多曲库注册表放进 `<曲库>/.soniccheck/config/`，随盘走 |
| 合规识别 | DRM 检测（`.m4p` / MP4 `enca`+`sinf`）只鉴定 + 标记 + 合规渠道提示，不解锁 |
| 导出 | CSV、HTML 证据报告、批次变更报告、m3u8 歌单 |

技术栈：Python 3.10+、PyQt6、numpy、mutagen、ffmpeg（内置）、SQLite（标准库）、PyInstaller。

## 二、跑起来

```bash
# 依赖
pip install -r requirements.txt          # PyQt6 + numpy + mutagen
# ffmpeg/ffprobe 放 resources/ffmpeg/ 或装进系统 PATH

# GUI
python main.py

# CLI 无头扫描（与 GUI 共用状态库缓存）
python main.py --scan D:\Music --out report.csv
python main.py --scan D:\Music --fresh     # 忽略缓存强制全量

# AI CLI（v3.2.0 Phase 0 + 1 + 2 + 2B + 3，机器优先、默认只读；stdout 只有 JSON 或 scan 的 JSONL 事件流，诊断走 stderr）
python -m cli capabilities
python -m cli version
python -m cli doctor --dir D:\Music
python -m cli scan D:\Music --seconds 5 --format json
python -m cli scan D:\Music --format jsonl
python -m cli query D:\Music --verdict fake_lossless --sort score_asc --limit 20
python -m cli report D:\Music --format md --out report.md --include-rows
python -m cli duplicates D:\Music --limit 20 --include-ignored
python -m cli receipts D:\Music --limit 20          # 单批次明细加 --batch-id <id>
python -m cli advise D:\Music --min-severity medium --redact-paths

# 受控写操作（Phase 3）：plan → show-plan 复核 → apply --confirm → undo（--dry-run 预览）
python -m cli plan rename D:\Music --policy quality --ttl-minutes 1440
python -m cli plans D:\Music --all
python -m cli show-plan D:\Music <plan_id>
python -m cli apply D:\Music <plan_id> --confirm --expect-digest <plan_digest>
python -m cli undo D:\Music <batch_id> --dry-run
python -m cli undo D:\Music <batch_id> --confirm
python -m cli plan organize D:\Music --template "{artist}/{album}/{track2}{title}"
python -m cli cancel-plan D:\Music <plan_id>

# 全量测试（提交前门禁）
python tests/run_all.py

# 用户入口动态巡检（改了 GUI / 控制器必跑）
python dev/audit_slots_dynamic.py
```

打包用显式解释器（PATH 里有多个 Python 会打架，P-013）：
`"C:/Program Files/Python311/python.exe" -m PyInstaller SonicCheck.spec`

AI CLI 冻结包：`"C:/Program Files/Python311/python.exe" -m PyInstaller SonicCheckCLI.spec`
（产物 `dist/SonicCheckCLI/SonicCheckCLI.exe`，合计约 51.2MB、**不带 ffmpeg**：Q8 起改为定位同包 GUI 的 `_internal/resources/ffmpeg/` 或 PATH；`.gitignore` 含 `*.spec`，spec 属本地打包脚本、不入库）

## 三、门禁与硬纪律（**不可协商**）

来自根 `AGENTS.md`（仅 `internal` 分支有该文件；以下纪律在 main 上同样生效），违反即回退：

1. **提交前 `python tests/run_all.py` 全绿**（当前 **61** 个套件；2026-12-27 核对，含 v3.1.1 新增 `tests/test_portable_entry_v311.py`、v3.2.0 Phase 0 的 `tests/test_ai_cli_protocol.py` / `tests/test_ai_cli_frozen.py`、Phase 1 的 `tests/test_ai_cli_phase1.py`、Phase 2 的 `tests/test_ai_cli_phase2.py`、Phase 2B 的 `tests/test_ai_cli_phase2b.py`、**Phase 3 的 `tests/test_ai_cli_phase3.py` / `test_write_ops_core.py` / `test_settings_reader.py` / `test_wlock.py` / `test_plan_store.py` / `test_gui_write_ops.py`** 与 BL-001 的 `tests/test_verdicts_core.py`；注意 BL-027 的偶发退出崩溃）。
2. **触碰 `core/analyzer.py` 判定口径**（假无损三规则 / 六维评分公式）必须附
   `dev/compare_new_vs_legacy.py` 全字段比对 **diff=0**。口径冻结，只增不改
   （DEC-001）。改口径还要递增 `core/analyzer.py` 的 `ENGINE_VERSION`
   ——缓存按它失效，不递增等于让旧结论冒充新口径。
3. **文件操作宁漏勿错**：破坏性操作走「预览 → 确认」；源文件只读；
   输出**绝不覆盖**已有文件（撞名加序号）；删除一律先进隔离区。
4. **发版纪律**：GitHub Release 草稿先行；版本 tag **永不复用**（v1.2.0 教训）；
   CI 资产独立命名 `{tag}-ci` 挂草稿。
5. **分层**：`core/` 保持 **Qt-free**（不 import PyQt6 / widgets / main_window）；
   `threads/` 只依赖 `core/` 与 `models/`。
6. **批式交付**：每个任务独立 commit、独立可回退，批末全量测试必须绿。

另外两条来自项目记忆（踩过才知道）：

- 静态引用审计（`tests/test_slot_refs.py`）只查「名字存不存在」，**拦不住语义错误**
  （同名函数互相覆盖、方法插进 `__init__` 致半初始化）。改了 GUI / 控制器，
  **必须跑动态巡检**。
- 巡检会真实调用每个用户入口；涉及外部副作用（网络请求）的新入口，
  要在巡检里 monkeypatch 成安全桩（见 P-024）。

## 四、代码地图

```
main.py                入口：GUI 与 CLI（--scan / --fresh）
main_window.py         主窗口：布局、信号接线、状态记忆、转发（APP_VERSION 在此）
cli_main.py            AI CLI 独立 console 入口（v3.2.0 Phase 0；等价 python -m cli）
cli/                   AI CLI（Qt-free，Phase 0 + 1 + 2 + 2B + 3）：app（注册与调度 + Context 脱敏）/ args（参数与命令表、plan 子命令）/ 
                       protocol（envelope、JSONL 行、原子写、输出通道、redact_paths）/ errors（26 个错误码与退出码）/ runtime（版本、计时、日志）/
                       library（路径校验、只读状态库与自愈、DRM 磁盘补齐、查重回执只读辅助、export 行读取）/
                       rows（行口径转换）/ dupdetect（库内重复组只读发现，复用 core.deduper）/
                       commands（capabilities、version、doctor、scan、query、report、duplicates、receipts、advise、verify、sentinel、export、
                       plan、plans、show_plan、apply、undo、cancel_plan、_write 写命令共用适配）
                       ——禁止 import PyQt6 / widgets / main_window / app_controllers，由 tests/test_ai_cli_protocol.py 审计
SonicCheckCLI.spec     AI CLI 冻结打包脚本（console=True、onedir、excludes tests、不带 ffmpeg；v3.2.0 起已入库 `a97a48e`）
app_controllers.py     业务控制器（最厚的一层）：
                       ScanController   扫描链 + 标记刷新
                       FileOpsController 文件操作链 + 撤销/报告 + 待处理队列 + AI
                       v3.2.0 Phase 3 Step 5：五处写入口（改名 / 归整 / 写标签 / 撤销上一批 / 回执撤销）切 core/write_ops.py 服务层，
                       经模块级 _GuiWriteLock（core/wlock.py 曲库写锁，与 CLI 同一把）串行化
                       v3.2.1 Step 5：三处写入口（写回标签 _organize_tag_write / 去重清除 _run_dedupe / 隔离区处置 _run_quarantine）
                       v3.2.2 Step 1：三处余量（on_restore / on_playlist / on_unlock 注入解锁对话框锁工厂）
                       也接入同一把曲库写锁（共十一处，11/11 全部持锁，无未加锁入口）
core/                  47 个模块，Qt-free
  analyzer.py            判定引擎（口径冻结区）+ ENGINE_VERSION
  verdicts.py            六态口径单一实现（StatusKind / kind_of / verdict_for / verdict_summary / verdict_note /
                         tone_for_item / score_value）+ 机器键 verdict_key / verdict_counts（v3.2.0 BL-001，Qt-free；
                         widgets/result_model.py 与 widgets/result_style.py 从这里再导出，GUI 导入路径不变）
  write_ops.py           v3.2.0 Phase 3 写操作服务层（DEP-02，Qt-free、不 import cli/）：计划构建/指纹校验/apply/undo 编排
  plan_store.py          计划文件存储 .soniccheck/ai/plans/<plan_id>.json（cli.plan/1.0、plan_digest、TTL、状态机）
  wlock.py               曲库写锁 .soniccheck/write.lock（msvcrt 非阻塞字节锁、LOCK_OFFSET=65536、probe_write_lock）
  settings_reader.py     无 Qt 读用户设置（safe_mode / marks 四来源；读不到 = 拒绝写）
  scanner.py             递归枚举（含 .m4p；排除 _待清除 / _安全输出 / .soniccheck）
  library_db.py          SQLite 状态库：tracks/journal/batches/marks/ai_cache/decision_log（含只读健康/查歌/跨库查重读取）
  incremental.py         增量判定（size+mtime → quick_hash 二次确认）
  journal.py             append-only 记账 + 按批次撤销
  marks.py               六类标记生成 + 决策记忆
  fingerprint.py         chromaprint 采集 + 分片倒排比对
  deduper.py             三路去重（标签/内容签名/声纹）+ 隔离区计划
  renamer.py             改名计划（支持 stem_fn）+ 统一执行器
  tag_writer.py          标签写回（mutagen）+ 写前备份 + 校验 + 恢复
  organizer.py           目录归整 + m3u8 歌单导出
  sentinel.py            新歌哨兵（只读增量检测 + 快照 + 新歌标记）
  drm.py                 DRM 合规识别（只鉴定不解锁）
  user_paths.py          配置目录 / 便携模式（指针、复制配置含 credential_vault.json、失效回退）
  portable_vault.py      v3.0 便携凭据保险箱（惰性 cryptography；scrypt + AES-256-GCM；缺组件禁用不降级）
  library_registry.py    多曲库注册表 libraries.json
  cockpit.py             多曲库健康卡聚合 + 跨库查歌（v3.0-5 流式/每库限额/进度/取消）
  cross_dupes.py         v2.5/v3.0-5 跨库重复候选只读发现（hash/signature/fp/weak_name + 限额/进度/取消）
  receipts.py            v2.6 回执聚合/撤销/导出
  dupkeep_decisions.py   重复保留决策：建议 v2 校验/采用忽略撤销/复核行（v2.4，Qt-free，不写 SQL）
  ai_advisor.py          灰区预筛 + 六项能力的请求/解析
  ai_providers.py        v3.0 Provider 预设/能力字段/is_ready
  spectrum_png.py        频谱概要 PNG 渲染（纯标准库，多模态裁决用）
  ai_client.py           OpenAI 兼容客户端（标准库 urllib；provider-aware 鉴权）
  ai_budget.py           token 估算（含图片）+ 预算护栏 + 发送预览
  ai_config.py / dpapi.py 配置与凭据加密
  change_report.py       批次变更报告（MD/CSV/HTML）
  其余：playlist / unlock / qqmusic_key / tag_renamer / html_report /
        csv_exporter / quality_marks / ffmpeg_locator / fsutil / update_check /
        manifest / verifier
models/result_item.py  ResultItem（分析结果 + 缓存键字段；含 STATUS_DRM）
threads/               scan_worker.py（QRunnable，命中缓存零 ffmpeg）
                       scan_manager.py（QThreadPool 调度 + 协作式取消）
widgets/               38 个 .py（顶层，含 __init__.py）+ theme/ 5 个 + ui_kit/ 11 个（2026-12-27 核对）：
                       Modern Dark 主题（theme/：tokens / qss / palette / icons）、ui_kit/（Card / StatCard / Badge /
                       ScoreBar / Sparkline / EmptyState / Toast / IconButton / SegmentedControl / motion）、
                       nav_rail（左导航）、action_registry / command_palette / shortcuts_dialog（动作注册表与命令面板）、
                       result_table / result_model / result_delegate / result_style（结果表与六态展示）、inspector_panel、
                       left_panel / log_panel / summary_bar / scan_settings_dialog、player_open（双击本地播放）；
                       v3.0 工作台：workbench_window（单壳嵌入）/ health_panel / cross_search_panel /
                       cross_dup_panel / receipt_panel；旧对话框：cockpit_dialog、cross_dup_dialog、
                       receipt_center_dialog、suggestion_review_dialog、tag_write_dialog、organize_dialog、
                       marks_dialog、settings_dialog、rename_dialog、compare_dialog 等
tests/                 **61** 套件（test_*.py，自动发现；2026-12-27 核对，含 v3.1.1 新增 test_portable_entry_v311.py、
                       v3.2.0 Phase 0 的 test_ai_cli_protocol.py / test_ai_cli_frozen.py、Phase 1 的
                       test_ai_cli_phase1.py、Phase 2 的 test_ai_cli_phase2.py、Phase 2B 的 test_ai_cli_phase2b.py、
                       Phase 3 的 test_ai_cli_phase3.py / test_write_ops_core.py / test_settings_reader.py /
                       test_wlock.py / test_plan_store.py / test_gui_write_ops.py，以及 BL-001 的 test_verdicts_core.py）
dev/                   基准、冒烟、审计脚本 + legacy/（旧版实现，供口径比对）
```

数据流（扫描）：

```
选文件夹 → scanner 枚举
   ├─ inspect_drm 命中 → STATUS_DRM 直接进结果表/标记（不调 analyzer/ffmpeg）
   └─ 普通音频 → ScanController._lookup_cache 查 tracks
        ├─ 命中 → ScanWorker 用缓存行重建 ResultItem（零 ffmpeg）
        └─ 未命中 → analyze_file → on_file_done → 写回 tracks
扫描结束 → refresh_marks（文件级标记，O(n)）→ 登记多曲库注册表
整理 ▾ → 写回标签 / 归整目录 / 导出 m3u8 / 新歌哨兵（立即检查或 5 分钟轮询）
左导航五项（总览 / 搜索 / 重复 / 回执）↔ 单壳页面栈 page_stack（v3.1）：扫描页 + 工作台页
工作台页（v3.0 WorkbenchWindow 嵌入单壳）→ 多盘健康卡（HealthPanel：打开/登记/移除/刷新）
   + 跨库查歌 / 跨库查重 / 整理记录 + 右侧快捷入口
  旧顶栏「曲库驾驶舱」按钮 v3.1 已隐藏（仅 `btn_cockpit` → 兼容的 CockpitDialog）；便携模式开关 v3.1.1 起在工作台健康卡（BL-026 已补，二次确认后调 `apply_portable_mode`），驾驶舱兼容对话框内仍保留一份
曲库切换器（顶栏）→ 最近曲库 + 选择文件夹（切库/打开）→ 打开「待处理队列」→ 顺带算重复组 → 人工处置 → 决定落库 / 移入隔离区（journal）
```

## 五、当前状态（2026-12-27 更新；已发布版本事实截至 2026-12-24）

- **当前版本（已发布）**：**v3.1.0（Modern Dark 改版）**（2026-12-24 GitHub Release id `494872861` 已 Publish，`published_at 2026-12-23T16:20:07Z`，
  资产 `SonicCheck_v3.1.0_win64.zip`，185,892,439 bytes，SHA256 `F725DBE1…5D327D`，asset id `929066694`；tag `v3.1.0` → `c24bdeb`；AtomGit 国内镜像 main/tag 已同步，Release 与同名附件已上架，attach id `479530`）：
  Modern Dark 单壳视觉改版 + 五项导航工作台 + 只读 Inspector + 命令面板/快捷键 + 双击本地播放；停止扫描、安全模式重命名预览、旧标记清理三项短复验修复；
  `APP_VERSION` = `3.1.0`、`SCHEMA_VERSION` = `6`、`ENGINE_VERSION` = `1`；发布说明见 [release/release_notes_v3.1.0.md](../release/release_notes_v3.1.0.md)
- **上一版本（已发布）**：**v3.0.0（工作台版）**（批 10；2026-12-22 GitHub Release id `492893033` 已 Publish，`published_at 2026-12-22T14:08:49Z`，
  资产 `SonicCheck_v3.0.0_win64.zip`，175,824,687 bytes，SHA256 `55da8fec0c4ba1d8bbcf3c5e7bb0953b02467d1b4da9849825d48f08984f3b2d`，asset id `921968513`；tag `v3.0.0` → `9c09480`；AtomGit 国内镜像 Release 与同名附件已上架，attach id `473445`）：
  非模态工作台 + 便携凭据保险箱（scrypt + AES-256-GCM，惰性 `cryptography`）+ AI Provider 能力化与发送预览 + 跨库查询/查重限额与进度打磨；
  `APP_VERSION` = `3.0.0`、`SCHEMA_VERSION` = `6`、`ENGINE_VERSION` = `1`；发布说明见 [release/release_notes_v3.0.0.md](../release/release_notes_v3.0.0.md)
- **更早版本（已发布）**：**v2.6.0（回执版）**（批 9；2026-12-22 GitHub Release id `492579653` 已 Publish，
  资产 `SonicCheck_v2.6.0_win64.zip`，170,615,223 bytes，SHA256 `d855a033…68f3de05`；tag `v2.6.0` → `0353919`；AtomGit 国内镜像 Release 与同名附件已上架）：
  统一决策账本 `decision_log`（schema 6）+「整理记录…」回执中心 + 批次/条目级撤销 + 回执导出 md/csv/html；
  `APP_VERSION` = `2.6.0`；发布说明见 [release/release_notes_v2.6.0.md](../release/release_notes_v2.6.0.md)
- **更早版本（已发布）**：**v2.5.1（跨库版·补档版）**（批 8；2026-12-22 GitHub Release id `492402851` 已 Publish，
  资产 `SonicCheck_v2.5.1_win64.zip`，171,955,067 bytes，SHA256 `a8153725…75ce1e51`；tag `v2.5.1` → `b42bbb7`）：
  跨库自然语言只读查询（驾驶舱 AI 语义筛选）+ 跨库重复候选分层只读发现 + 逐库确认隔离处置；
  `APP_VERSION` = `2.5.1`；代码与 v2.5.0 完全相同，仅升版本号补档（v2.5.0 的 GitHub Release id `492392184` 因不可变发布漏传附件无 zip，保留历史、tag 不复用）；
  发布说明见 [release/release_notes_v2.5.1.md](../release/release_notes_v2.5.1.md)
- **更早可用版本**：**v2.4.0**（「把发现接到决定」，批 7；含此前未单独发版的 v2.3.0 批 6 全部能力）——
  驾驶舱下钻到待处理队列/只读详情、AI 重复组保留建议复核闭环、诚实空值、便携换机凭据提示与查询范围文案；
  `APP_VERSION` = `2.4.0`；`main` 发布提交 `5f0d320`；GitHub Release id `491435373` 已 Publish
  （2026-12-21T15:41:52Z），资产 `SonicCheck_v2.4.0_win64.zip`（181,551,802 bytes，
  SHA256 `497b56f8…990fb1` 与本地一致）；发布说明见 [release/release_notes_v2.4.0.md](../release/release_notes_v2.4.0.md)
- **更早版本（已发布）**：**v2.2.0**（2026-12-21「把整理写进文件」，批 5）——A 标签写回（mutagen）+
  目录归整 + m3u8、B 新歌哨兵、D DRM 合规识别、小修包；GitHub Release 已 Publish（id `490961484`，
  资产 `SonicCheck_v2.2.0_win64.zip`，177,358,664 bytes）；Gitee 按拍板暂缓
- **更早版本**：**v2.1.1**（2026-12-21 热修）——清掉 v2.0.2 遗留 4 条缺陷，含 v2.1.0
  全部内容（批 0~3）；GitHub Release 已 Publish
- **已归档任务书**：批 8 → [tasks/archive/TASK_批8_v2.5跨库版.md](../tasks/archive/TASK_批8_v2.5跨库版.md)；
  批 7 → [tasks/archive/TASK_批7_v2.4闭环版.md](../tasks/archive/TASK_批7_v2.4闭环版.md)；
  批 6 → [tasks/archive/TASK_批6_v2.3多库与AI加餐.md](../tasks/archive/TASK_批6_v2.3多库与AI加餐.md)；
  批 5 → [tasks/archive/TASK_批5_v2.2整理闭环.md](../tasks/archive/TASK_批5_v2.2整理闭环.md)；
  批 4 → [tasks/archive/TASK_批4_缺陷清理.md](../tasks/archive/TASK_批4_缺陷清理.md)；
  批 3 → [tasks/archive/TASK_批3_传输闭环.md](../tasks/archive/TASK_批3_传输闭环.md)
- **在办批次（2026-12-27）**：**v3.1.1 小修复**——BL-026 便携模式入口（工作台健康卡）+ BL-009 主题对比度（`TEXT_MUTED #8A8FA1`、主按钮专用渐变 `BTN_PRIMARY_*`）；代码、测试与文档已落地并**本地提交**（`f4e8c4d` / `0601f1a`），**未推送、未发版**（发版需另行批准）。**v3.2.0 Phase 0（AI CLI 协议骨架）已完成**：`capabilities` / `version` / `doctor` + `cli_main.py` + `SonicCheckCLI.spec`，AC-P0-1~4 全过。**BL-001 / DEP-01（六态 Qt-free 抽取）已完成（2026-12-27）**：`core/verdicts.py` 单一实现 + 机器键 `verdict_key / verdict_counts`，`widgets/result_model.py` / `widgets/result_style.py` 改再导出，新套件 `tests/test_verdicts_core.py`（63 项）；as-built 见 [VERDICT_STATES.md](../design/VERDICT_STATES.md)。**v3.2.0 Phase 1（只读 `scan` / `query` / `report` + Q8~Q11 落地）已完成（2026-12-27，本地提交、未推送、未发版）**：`cli/library.py`、`cli/rows.py`、`cli/commands/scan.py` / `query.py` / `report.py` 新增，`cli/args.py` 与 `cli/app.py` 重写；`scan --format jsonl` 事件流、`report` json/md/html 共用同一份 doc；Q8 冻结 CLI 去掉 ffmpeg（364.0MB → **50.6MB**，**BL-028 关闭**）、Q9/Q10/Q11 退出码 13 / 130 / 6 实测；验收套件 `tests/test_ai_cli_phase1.py` 174/174、协议 132/132、冻结 19/19、全量门禁 **53/53**、动态巡检 60 入口无异常；as-built 见 [AI_CLI.md](../design/AI_CLI.md)，实施记录见 [TASK_AI_CLI_实施.md](../tasks/TASK_AI_CLI_实施.md)。**v3.2.0 Phase 2（只读 `duplicates` / `receipts` / `advise` + `--redact-paths` + `E_BATCH_NOT_FOUND`）已完成（2026-12-27，本地提交、未推送、未发版）**：`cli/dupdetect.py`、`cli/commands/duplicates.py` / `receipts.py` / `advise.py` 新增，`cli/args.py` / `errors.py` / `protocol.py` / `library.py` / `app.py` / `capabilities.py` 同步；验收套件 `tests/test_ai_cli_phase2.py` 87/87、协议 135/135、冻结 25/25（重新打包 **51.1MB**，不带 ffmpeg）、全量门禁 **54/54**、动态巡检 60 入口无异常；as-built 见 [AI_CLI.md](../design/AI_CLI.md)（Phase 0+1+2 合订），实施记录见 [TASK_AI_CLI_Phase2.md](../tasks/TASK_AI_CLI_Phase2.md)。**v3.2.0 Phase 2B（只读余项 `verify` / `sentinel` / `export`，`PLANNED` 清到只剩 Phase 3 六项）已完成（2026-12-27，本地提交 `21eb8ae`、未推送、未发版）**：`cli/commands/verify.py` / `sentinel.py` / `export.py` 新增，`cli/args.py` / `errors.py`（`E_NOTHING_TO_EXPORT`=3、`E_MANIFEST_INVALID`=13，退出码 5 首次落地 `E_VERIFY_MISMATCH`）/ `library.py`（`fetch_export_rows`）/ `commands/report.py`（`collect_report_rows`）/ `app.py` / `capabilities.py` 同步（十二命令，`writes_state_db` = `scan` / `sentinel`）；验收套件 `tests/test_ai_cli_phase2b.py` 86/86、协议 136/136、冻结 29/29（重新打包 **51.1MB**，不带 ffmpeg）、全量门禁 **55/55**、动态巡检 60 入口无异常；as-built 见 [AI_CLI.md](../design/AI_CLI.md)（Phase 0+1+2+2B 合订），实施记录见 [TASK_AI_CLI_Phase2B.md](../tasks/TASK_AI_CLI_Phase2B.md)。**v3.2.0 Phase 3（受控写操作，Step 0~6 全部完成，2026-12-27，本地提交、未推送、未发版）**：Step 1 三模块 `core/settings_reader.py` / `core/wlock.py` / `core/plan_store.py`；Step 2 服务层 `core/write_ops.py`（DEP-02）；Step 3 CLI 六命令 `plan rename|organize` / `plans` / `show-plan` / `apply --confirm` / `undo`（`--dry-run` 预览） / `cancel-plan`（`cli/commands/plan.py` / `plans.py` / `show_plan.py` / `apply.py` / `undo.py` / `cancel_plan.py` + 共用 `_write.py`，18 个命令、`PLANNED` 清空、26 个错误码、`plan dedupe|tag-write` 后置 BL-005）；Step 4 验收 `tests/test_ai_cli_phase3.py` 313/313 + 服务层单测 + 冻结 41/41（重新打包 **51.2MB / 113 文件**，不带 ffmpeg）；Step 5 GUI 五处写入口（改名 / 归整 / 写标签 / 撤销上一批 / 回执撤销）切服务层并加 `_GuiWriteLock`（`tests/test_gui_write_ops.py` 42/42）；Step 6 文档收尾——[AI_CLI.md](../design/AI_CLI.md) 升为含 Phase 3 的 as-built、本文件补 Phase 3、PRD 升 v1.3 回写 7 处偏差；全量门禁 **61/61** 全绿、动态巡检 60 入口无异常；BL-002 / BL-003 / BL-004 已闭环，as-built 见 [AI_CLI.md](../design/AI_CLI.md) 与 [WRITE_SERVICE.md](../design/WRITE_SERVICE.md)（v1.5）；实施记录见 [TASK_AI_CLI_Phase3.md](../tasks/TASK_AI_CLI_Phase3.md)。计划与排序见 [ROADMAP_v3.1.1-v3.2.0.md](../tasks/ROADMAP_v3.1.1-v3.2.0.md)（v0.15）；命令面与协议细节见 [TASK_AI_CLI接口.md](../tasks/TASK_AI_CLI接口.md) 计划书（§5.4 已按 as-built 回写）+ [PRD_v3.2.0_AI接入CLI.md](../tasks/PRD_v3.2.0_AI接入CLI.md)（v1.3）；交接见 [handoff/INDEX.md](../handoff/INDEX.md) 续十四。**v3.2.1 补丁批次（BL-027 + BL-005，Step 0~6 全部完成，2026-12-29，已推送 origin + github 并 AtomGit 同步，四端一致 `62692bc`、CI success，先不发版）**：BL-027 `tests/test_theme_p2d.py` 退出阶段偶发崩溃已修（`c983a9d`；同类 `test_theme_p2b.py` 也已修 `98b3add`）；BL-005 补齐 `plan dedupe` / `plan tag-write`（服务层 `38f3458` / CLI `c61fea0` / 验收 `e32085c` / GUI 三入口加锁 `98b3add`；细节见任务书 §10），GUI 写入口扩到八处；测试 `test_write_ops_core.py` 133/133、`test_gui_write_ops.py` 78/78、`test_ai_cli_phase3.py` 373/373、`test_ai_cli_protocol.py` 157/157、`test_ai_cli_frozen.py` 49/49、全量门禁 61/61、动态巡检 60 入口；文档 `WRITE_SERVICE.md` v1.6 / `AI_CLI.md` / `BACKLOG.md` / README / 使用说明 / handoff 续二十已回写；权威任务书 [TASK_v3.2.1_BL-027与BL-005.md](../tasks/TASK_v3.2.1_BL-027与BL-005.md)。**仍未批准 / 未做**：v3.2.1 发版（拍板先不发版；Step 4~6 已随 2026-12-29 推送 + AtomGit 同步收口）；BL-008 是否同期未定；Q-02 已知边界（其余 GUI 写入口不加锁）；`docs/skill/`、`ui-design-runs/` 未入库。遗留与候选统一登记在 [BACKLOG.md](../tasks/BACKLOG.md)（BL-027 仍挂，BL-028 已闭环，发版前对表）。**v3.2.2 合并补丁版（2026-12-30 发布：v3.2.1 + v3.2.2 合并为正式号 v3.2.2；Step 0~3 完成于 2026-12-29，2026-12-30 升版本号并重打包）**：Q-02 余量清零——`on_restore` / `on_playlist` / 格式解锁产出（`UnlockDialog` 注入 `lock_factory`）接入曲库写锁（GUI 写入口共十一处、11/11 全部持锁）；`docs/design/AI_CLI.md` / `WRITE_SERVICE.md` v1.7 / `PRD_v3.2.0_AI接入CLI.md` v1.4 / `BACKLOG.md` / handoff 续二十一已回写；关键修复：`_finish_undo_side_effects` 撤销 restore 批次回补清单方向修正为 `(dst, src)`，undo dedupe / 隔离区批次同步清理 `_待清除/.restore_map.json`；测试 `test_gui_write_ops.py` 90/90、`test_write_ops_core.py` 136/136、`test_ai_cli_phase3.py` 374/374、全量门禁 61/61、动态巡检 60 入口；权威任务书 [TASK_v3.2.2_收尾小批.md](../tasks/TASK_v3.2.2_收尾小批.md)。**2026-12-30 已收口**：v3.2.1 + v3.2.2 合并为 v3.2.2 正式补丁版（见 `TASK_v3.2.2_合并发版.md`）；推送 / AtomGit 同步已做。v3.1.0 现状设计书见 [UI_SHELL.md](../design/UI_SHELL.md) 与 [VERDICT_STATES.md](../design/VERDICT_STATES.md)；
  国内镜像为 AtomGit（`https://atomgit.com/probe427/SonicCheck`，v3.1.0 已上架；Gitee 弃用不再同步）

## 六、接手第一天的建议动作

1. 读根 `AGENTS.md`（门禁，**仅 `internal` 分支**）与本文件（全局观）；
2. 读 [design/ARCHITECTURE.md](../design/ARCHITECTURE.md)（分层与数据流）；再按需读 [design/UI_SHELL.md](../design/UI_SHELL.md)（v3.1 单壳/主题/动作注册表）与 [design/VERDICT_STATES.md](../design/VERDICT_STATES.md)（六态展示 vs 二态筛选/导出口径）；
3. 跑一遍 `python tests/run_all.py` 与 `python dev/audit_slots_dynamic.py`，
   确认基线全绿（不绿说明环境有问题，先别改代码）；
4. 读 [project-memory/dev/pitfalls.md](../project-memory/dev/pitfalls.md)（**仅 `internal` 分支**）
   ——踩过的坑（P-001~P-028），能省你半天；
5. 从 [tasks/ROADMAP_v2.1.md](../tasks/ROADMAP_v2.1.md) 查已完成批次与待批准事项，
   按任务书的「分步实施」与「验收标准」做；遗留与候选见 [tasks/BACKLOG.md](../tasks/BACKLOG.md)（发版前对表）。

## 七、常见坑速查

| 症状 | 先看 |
|---|---|
| GUI 启动即崩 / 点按钮闪退 | P-001（槽链引用）、P-023（方法插进 `__init__`） |
| 扫描结果与预期不符 | P-008（判定边界值）、DEC-001（口径冻结） |
| 缓存命中了却该重算 | P-019（mtime 精度）、`ENGINE_VERSION` 是否递增 |
| 标记/AI 结论存了但界面不显示 | P-021（路径未 `resolve`） |
| 测试概率性失败 | P-019（依赖文件系统时间戳粒度） |
| CI / 打包环境差异 | P-003、P-004、P-005 |
| 改动后巡检报参数数量不匹配 | P-020（同名函数被后导入覆盖） |

完整清单见 [project-memory/dev/pitfalls.md](../project-memory/dev/pitfalls.md)（仅 `internal` 分支）。
