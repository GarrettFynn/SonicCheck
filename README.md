# 声鉴·曲库管家 SonicCheck（原 AudioQuality Scanner）

面向 HiFi 爱好者的 Windows 桌面工具：批量鉴定本地音乐是"真无损"还是"假无损"，声纹去重、规范命名、按歌单整理，并生成可分享的频谱证据报告。

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/PyQt6-6.6+-green.svg)](https://www.riverbankcomputing.com/software/pyqt/)

> **当前正式发布版本 v3.4.0（可选 LLM 建议层接入 CLI）**。近期版本的主线：
> - **v3.4.0 可选 LLM 建议层（BL-006）**：`advise` 保持默认纯规则、不联网；新增 `--llm --allow-network` 双 flag 显式启用可选 LLM 建议层（默认关闭、零配置 / 凭据读取；单给任一 `E_BAD_ARGS` 2）；AI CLI 协议升至 **`1.2`**，新增 `llm_advisory` 独立字段（`cli.advise.llm/1.0`）与 3 个 LLM 错误码共 **29 码**（4 个 LLM 码退出码均 21；预检 / 预算超限 exit 21，运行期失败保留规则结果并退出 0 回退）；出站仅聚合白名单、单次调用禁重定向、日志无根路径；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变；下载 `SonicCheck_v3.4.0_win64.zip`。
> - **v3.3.0 六态契约迁移（BL-008）**：保留旧聚合 / 旧导出兼容面，同时新增六态精确口径——GUI 结果表筛选改双轨（两侧聚合「真无损侧（含疑似升频）」「假无损侧（含有损转码）」+ 4 个精确项「严格真无损」「疑似升频」「假无损（狭义）」「有损转码」），顶栏双卡改名「严格真无损」/「假无损侧」并直接显示口径；AI CLI 协议升至 **`1.1`**（`query` / `plan` 新增 `--verdict-group true_side|fake_side`，`report` 新增 `verdict_group_counts`，`export --format csv` 新增 `--verdict-csv legacy|six`，`capabilities.conventions.verdict_groups`）；CSV 默认 `legacy` 旧 17 列 / 旧行集合逐字节不变，`six` 追加 `verdict_key` / `verdict_label` / `verdict_group` 3 列（20 列）；HTML 保留旧 6 张汇总卡 / `fake-row` / `err-row` / 证据卡标题，追加六态汇总区 `#verdict-six-summary` 与明细 `data-verdict`；**行为修正（M-1）**：导出范围的「严格真无损」按严格六态判定，不再混入 DRM / 失败 / 过渡态；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变；下载 `SonicCheck_v3.3.0_win64.zip`。
> - **v3.2.2 合并补丁版**：v3.2.1 与 v3.2.2 原为内部批次名，合并为一次正式补丁发布（不单独发布 v3.2.1）——`plan dedupe` / `plan tag-write` 补齐（`plan` 四子命令全部实现）；GUI 写回标签 / 去重清除 / 隔离区处置三处写入口切到写操作服务层，还原清除 / 歌单复制 / 格式解锁产出接入同一把曲库写锁（GUI 共 **11 处**写入口全部持锁）；`undo` 撤销 dedupe / 隔离区批次后同步清理 `_待清除/.restore_map.json` 对应条目；修 `tests/test_theme_p2d.py` 退出阶段偶发崩溃（BL-027）；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变；下载 `SonicCheck_v3.2.2_win64.zip`。
> - **v3.2.0 AI 接入 CLI**：新增机器优先的命令行入口 **`SonicCheckCLI.exe`**（解压后在 `SonicCheckCLI\` 子目录，18 个命令）——stdout 只有 JSON（统一 envelope，`schema_version "1.0"`，`scan` 可切 JSONL 事件流），失败必结构化，26 个错误码与 14 档退出码；只读面 `capabilities` / `version` / `doctor` / `scan` / `query` / `report` / `duplicates` / `receipts` / `advise` / `verify` / `sentinel` / `export` 默认零写入，全局 `--redact-paths` 把输出与报告正文里的曲库根路径替换为 `<ROOT>`；**受控写面** `plan rename|organize` → `show-plan` → `apply --confirm` → `undo`（`plans` / `cancel-plan`），全程取曲库写锁、整库 `.bak`、按 journal 可撤销，`plan dedupe` / `plan tag-write` 为已规划未实现；底层抽出四个 Qt-free 服务层模块 `core/write_ops.py` / `plan_store.py` / `wlock.py` / `settings_reader.py`，GUI 五处写入口（智能重命名 / 标签改名 / 归整目录 / 写回标签 / 回执撤销）切到同一服务层并共用同一把写锁；同时包含两项用户可见小修——工作台健康卡补回**便携模式开关**、弱提示文字与主按钮白字**对比度达标**；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变；下载 `SonicCheck_v3.2.0_win64.zip`（内含 `SonicCheckCLI\` 子目录）。
> - **v3.1.0 Modern Dark 改版**：PyQt6 Widgets + QSS 全套 Modern Dark 视觉换皮并合为单壳——左导航五项（扫描鉴定 / 总览 / 跨库查歌 / 跨库查重 / 整理记录）+ `QStackedWidget` 工作台页；`widgets/ui_kit/` 组件集、结果表 delegate、统计卡、只读 Inspector（详情 / 对比 / 结果 / 处置入口预填）；动作注册表 21 项、Ctrl+K 命令面板、Ctrl+N / Ctrl+/ / J / K / Enter 快捷键与快捷键帮助页；可撤销 Toast、加载 / 空 / 错误三态与操作入口、设置页分组卡片重排、Windows 动效开关；左栏扫描设置弹层与摘要，旧内联样式清零；双击结果行调用系统默认播放器；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变；下载 `SonicCheck_v3.1.0_win64.zip`。
> - **v3.0.0 工作台版**：**非模态工作台**——顶栏「工作台」打开（已开则复用），左健康卡 + 中四标签页（总览 / 跨库查歌 / 跨库查重 / 整理记录）+ 右侧可折叠待处理/AI 建议快捷入口，旧驾驶舱/查重/回执对话框保留兼容；面板只读，切库仍由主窗口控制；**便携凭据保险箱**——便携模式下可用口令 + scrypt + AES-256-GCM 加密 AI API Key，跨机器解锁后仅本次会话内存持有，明文不落盘，未装加密组件时禁用保险箱、绝不降级明文；**AI Provider 能力化**——OpenAI 兼容 + Ollama 本地预设、`capabilities.vision` 视觉能力开关、全部 AI 确认框附「将发送什么」预览；**跨库查询/查重限额与进度/取消打磨** + `dev/bench_cross.py` 3×10k 基准；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变；下载 `SonicCheck_v3.0.0_win64.zip`。
> - **v2.6.0 回执版**：**统一决策账本 `decision_log`（schema 6）**——待处理队列保留/忽略与 AI 重复组采用/忽略/撤销都记入 append-only 账本，`decide`/纯决定批次不备份；**「整理记录…」回执中心**——按批次查看文件操作与人工决定回执，可按类型/时间/仅可撤销筛选、勾选条目；**批次级 + 条目级撤销**（按当前状态校验、冲突跳过、不连锁后续批次）；**回执导出** Markdown / CSV / HTML（撞名不覆盖、CSV 防公式）；5→6 迁移前强制 `.bak` 备份；⚠️ 升级后不要用旧版打开同一曲库（会被隔离重建改名 `.corrupt-<ts>`）；下载 `SonicCheck_v2.6.0_win64.zip`。
> - **v2.5.1 跨库版（补档版）**：v2.5.0 因 GitHub 不可变 Release 发布时漏传附件，代码相同仅升版本号补档；下载 `SonicCheck_v2.5.1_win64.zip`。
> - **v2.5.0 跨库版**：**跨库自然语言只读查询**（驾驶舱「AI 语义筛选…」：模型只翻译过滤条件、只发送查询句+字段说明、本地只读在线已扫描曲库；摘要分开统计离线/未扫描/读取失败；后台线程可取消）；**跨库重复候选只读发现**（独立「跨库查重…」对话框：`hash > signature > fingerprint > weak_name` 分层证据、严格缓存版本/大小/mtime 校验、弱同名默认隐藏且禁处置、stale 标记「文件已变化，请重新扫描」、明示证据基于上次扫描缓存、不自动全量计算 hash/声纹）；**逐库确认隔离处置**（按所属曲库分组逐一确认，仅移动目标库文件到该库 `_待清除/` 可还原，其他曲库不受影响；弱/stale/越界/绝对路径/符号链接/不可写/扫描中/安全模式全部拒绝）；判定口径与 schema 5 不变。
> - **v2.4.0 发现接到决定**：**驾驶舱下钻**（健康表「打开待处理队列」/查歌结果激活 → 模态退出后切库、定位曲目或只读重建详情，不自动扫描；扫描中明确拒绝）；**AI 重复组保留建议复核闭环**（独立复核对话框逐组「采用 / 忽略 / 撤销」，采用仅改保留项与待处理标记并协调 marks，不移动/删除/改名任何文件；撤销恢复人工 `keep/ignored/pending` 快照；建议缓存升级 v2，旧 v1 缓存不可采用、同名冲突禁采用）；**诚实空值**（离线/未扫描显示 `—`）、**便携换机 AI 凭据提示**（解不开时每机一次非阻塞提示条）、自然语言查询作用范围文案统一为「当前扫描结果（仅已分析成功的曲目）」。
> - **v2.3.0 多库与 AI 加餐**：**多曲库 / 介质驾驶舱**（顶栏「曲库驾驶舱」——已登记曲库健康卡：曲目/假无损/待处理/上次校验/在线状态；跨库查歌；**便携模式**把设置 / AI 配置 / 多曲库注册表放进 `<曲库>/.soniccheck/config/`，随盘走）；**AI 加餐**（重复组保留建议、自然语言查询、多模态灰区裁决——把频谱概要渲染为 PNG 随指标送多模态模型；全部只建议不执行、走预算确认与缓存）。
> - **v2.2.0 整理闭环**：**标签写回**（mutagen 写 title/artist/album/track/year/封面，写前备份、写后校验、可撤销）；**目录归整**（默认 `歌手/专辑/曲目-歌名`，.lrc 跟随）；**m3u8 歌单导出**；**新歌哨兵**（只读检测下载目录新增/变化音频，入待处理队列，绝不自动改文件）；**DRM 合规识别**（只鉴定 `.m4p` / `enca`+`sinf`、标记「DRM 保护」、报告给合规获取渠道提示，不解锁）；小修包（CLI 输出容错、歌单 tag-only 候选收紧校验歌手、compare 合成样本）。
> - **v2.1.1 缺陷清理**：清掉 v2.0.2 遗留 4 条缺陷——lrc 半改名（带 `_真无损` 等质量标记的音频改名时歌词不再掉队）、歌单「包含」匹配过松（歌手校验 + 词边界，歧义宁可不配）、解锁临时文件崩溃残留（开跑前只清自己前缀）、密钥导入取消粒度（点取消一首之内立刻停，已取密钥照常落盘）。
> - **v2.1 给工具装上记忆**：**曲库状态库**（增量扫描 + 变更日志 + 按批次撤销）；**统一标记与待处理队列**（决策记忆，标记 ≠ 删除）；**AI 辅助**（灰区裁决 / 命名建议 / 整库顾问，自带 API、只建议不执行）；**传输清单与介质校验**（导出清单 → 拷到硬盘 → 只读校验「传没传坏」）。
> - **v2.0** 架构升级：结果表格迁移 Model/View——**扫描进行中即可排序/筛选**，2 万行插入约 1 秒、排序底层 4ms；主窗口拆分业务控制器；推送版本 tag 自动 CI 打包；启动时静默检查新版本。
> - **v1.4 引擎能力**：**声纹指纹去重**（chromaprint，识别改名/不同音质/live 变体）；**疑似升频提示**；**CLI 无头模式**（`--scan` 批量鉴定不打开窗口）。
> - **v1.3 可视化**：**频谱图**（详情/对比对话框，断崖与截止线直接标注）；**HTML 证据报告**（每首假无损一张内嵌频谱的"证据卡"，可直接发送）；统一设置面板；表格搜索与状态记忆。
>
> 完整更新历史见各版 `docs/release/release_notes_*.md`。

---

## 目录

- [快速开始](#快速开始)
- [使用指南](#使用指南)
- [真假无损判断原理](#真假无损判断原理)
- [人工二次判断指南](#人工二次判断指南)
- [AI CLI（SonicCheckCLI）](#ai-clisoniccheckcli)
- [CLI 无头模式](#cli-无头模式)
- [技术栈](#技术栈)
- [算法来源与致谢](#算法来源与致谢)
- [目录结构](#目录结构)
- [里程碑](#里程碑)
- [贡献](#贡献)
- [免责声明](#免责声明)
- [许可证](#许可证)

---

## 快速开始

### 方式一：绿色版（推荐）

从 [GitHub Releases](https://github.com/GarrettFynn/SonicCheck/releases) 或国内镜像 [AtomGit Releases](https://atomgit.com/probe427/SonicCheck/releases) 下载当前正式版 `SonicCheck_v3.4.0_win64.zip`，**解压即用**——ffmpeg 已内置，目标机器无需安装 Python。包内同时带 GUI（`SonicCheck.exe`）与 AI CLI（`SonicCheckCLI\SonicCheckCLI.exe`）。

国内镜像直链：[SonicCheck_v3.4.0_win64.zip](https://atomgit.com/probe427/SonicCheck/releases/download/v3.4.0/SonicCheck_v3.4.0_win64.zip)（代码与标签由 AtomGit Pull 镜像同步 GitHub；发行包附件同名同 SHA256，单个附件上限 2GB）

### 方式二：源码运行

```bash
git clone https://github.com/GarrettFynn/SonicCheck.git
cd SonicCheck
pip install -r requirements.txt
python main.py
```

运行需要 ffmpeg/ffprobe：放 `resources/ffmpeg/` 下（打包前），或装入系统 PATH。

### 方式三：命令行批量鉴定（不打开窗口）

```bash
SonicCheck.exe --scan D:\Music --out report.html
# 可选：--threads 8 --seconds 30 --out report.csv
```

> 面向 AI 助手与脚本的机器优先入口（JSON 输出、受控写操作）见下文 [AI CLI（SonicCheckCLI）](#ai-clisoniccheckcli)。

---

## 使用指南

### 1. 扫描曲库

把音乐文件夹**拖进窗口**（或点"选择文件夹"）→ 点**开始扫描**。程序递归扫描子文件夹，逐首解码分析（默认 8 线程、每首分析前 30 秒，均可在左栏或"设置"调整）。

- 扫描**进行中**就能排序、搜索、筛选结果（v2.0 起不再冻结）
- 随时点**停止**，协作式取消不残留临时文件；未扫完的行标记"已取消"
- 左栏"最近 ▾"下拉可快速切回扫过的文件夹

结果表六列：文件名 / 评分 / 截止(-60dB) / DR(dB) / 状态 / 标记（状态为六态标签：真无损 / 疑似升频 / 假无损 / 有损转码 / 失败 / DRM 保护）。

### 2. 看懂结果

- **状态列**：鼠标悬停显示判定原因（如"频谱在 15800Hz 处断崖式截断"）与疑似升频提示
- **双击任意行**：用系统默认播放器打开本地音频文件（只读，不改动文件）；详情与**频谱曲线**在右侧 Inspector 查看，旧版详情窗口保留「旧版详情窗口（兼容）」入口（见[人工二次判断](#人工二次判断指南)）
- **搜索框**：按文件名/路径/标签歌名/歌手实时过滤，可与"只看真/假无损"叠加；右键菜单支持"只看此歌手/此格式"一键筛选
- **同名对比**：左侧选组、右侧"指标 × 文件"对比表；恰好两首时下方叠加双频谱曲线

### 3. 生成证据报告

点**导出报告(HTML)**：单文件自包含报告（汇总卡片 + 明细表 + 每首假无损的"证据卡"——判定原因 + 内嵌频谱图），无外链、断网可看、可直接发微信/QQ。**导出CSV** 则输出全列数据（UTF-8-BOM，Excel 直接打开），含"疑似升频"列。

### 4. 曲库管理

| 功能 | 入口 | 说明 |
|---|---|---|
| **智能重命名** | 一键重命名 | 按判定加 `_真无损`/`_假无损` 后缀（可在设置自定义标记文本与前/后缀位置），自动剥旧标记防套娃；同 stem 的 .lrc 跟随改名 |
| **标签改名** | 标签改名 | 按 ID3/Vorbis 标签规范化为 `歌名-歌手` 或 `歌手-歌名` |
| **同名对比 / 去重清除** | 去重清除 | 三路识别重复：标签 / 内容签名（时长+DR+相关度+截止频率）/ **声纹指纹**（勾选"启用声纹比对"，可发现改名、不同音质、live 变体，组标注相似度）。被清除项移入 `_待清除/`（可"还原清除"一键移回），确认无误后手动删除 |
| **歌单导入** | 歌单导入 | `.md/.csv/.txt` 歌单、手动粘贴、或**网易云链接零登录解析**；匹配的文件复制到以歌单名命名的新文件夹，未匹配清单自动写入剪贴板 |
| **整理（写回标签 / 归整目录 / 导出歌单）** | 结果表「整理 ▾」 | **写回标签…**：批量写 title/artist/album/track/year/封面（FLAC/MP3/M4A/OGG/OPUS，写前备份、写后校验、可撤销；安全模式下不改原件）；**归整目录…**：按模板（默认 `{artist}/{album}/{track2}{title}`）移动并跟随 `.lrc`，撞名跳过不覆盖；**导出歌单 m3u8…**：优先相对路径、不覆盖已有文件 |
| **新歌哨兵** | 整理 ▾ / CLI `--sentinel` | 只读检查下载目录，识别新增/变化音频（命中缓存零 ffmpeg），入待处理队列「新歌」标记；绝不自动改文件；GUI 支持立即检查与 5 分钟定时轮询 |
| **DRM 识别** | 扫描自动识别 | `.m4p` 或 MP4 `enca`/`drms`/`drmi`/`sinf` → 状态「DRM 保护」，不参与评分与失败计数；标记高危并在 CSV/HTML 报告给出合规获取渠道提示（**只鉴定不解锁**） |
| **多曲库驾驶舱 / 便携模式 / 工作台** | 顶栏「工作台」「曲库驾驶舱」 | **v3.0 工作台**：非模态窗口聚合曲库健康卡、跨库查歌、跨库查重、整理记录四个只读面板，右侧直达待处理队列与 AI 建议复核；已开则复用，关闭不影响主窗口；**v3.0 便携凭据保险箱**：便携模式下可选口令加密 AI API Key（`credential_vault.json`，随 U 盘走；换机输入口令解锁，仅本次会话内存持有；未装加密组件禁用并提示换机重填）；**v2.3 驾驶舱 / 便携**：已登记曲库健康卡（曲目/假无损/待处理/上次校验/在线状态，离线/未扫描显示 `—`）；跨库查歌（歌名/歌手/专辑/文件名）与下钻，查歌结果行双击/回车用系统默认播放器播放，新增「在曲库中定位」按钮保留下钻；便携模式把设置、AI 配置、多曲库注册表放进 `<曲库>/.soniccheck/config/`；**v2.5 跨库版**：驾驶舱「AI 语义筛选…」跨库自然语言只读查询与「跨库查重…」（分层证据只读发现、弱同名默认隐藏、逐库确认移入目标库 `_待清除/` 可还原，绝不跨库移动；v3.0 增加每库限额、阶段进度与取消） |
| **AI 助手（6 项）** | 结果表「AI 助手 ▾」/ 设置 AI 配置 | 灰区音质裁决 / 多模态灰区裁决（频谱 PNG）/ 文件名规范化建议 / 整库整理顾问 / 重复组保留建议 / 自然语言查询；**只建议不执行文件操作**，先算预算再确认，结论进缓存；**v3.0 Provider 能力化**：OpenAI 兼容 + Ollama 本地预设、模型支持视觉勾选、测试连接；所有 AI 确认框附「将发送什么」类别/数量/估算 token 预览（不发送音频/PCM/密钥）；重复组建议进入**复核对话框**可「采用 / 忽略 / 撤销」（采用只改保留项与待处理标记，不移动/删除/改名文件；旧缓存失效重算、同名冲突禁采用）；自然语言查询只作用于当前扫描结果（仅已分析成功的曲目）；**v2.5**：驾驶舱「AI 语义筛选…」支持跨库只读过滤，只向模型发送查询句与字段说明、不发送曲目数据/路径，缓存只写当前已有状态库 |
| **格式解锁** | 格式解锁… | 网易云 `.ncm`、QQ 音乐 `.mflac/.mgg/.qmc*` 等解锁为标准格式。源文件只读；NCM 自动提取标签与封面；QQ 新版 musicex 文件点"导入 QQ 音乐密钥"（从运行中的客户端提取登录态换密钥，本机缓存不上传），解锁后可联网补齐标签与封面。注意 QQ STag 文件密钥不在文件内无法离线解锁；请仅转换你合法获得的文件 |

### 5. 安全模式与设置

勾选左栏**安全模式**：所有写操作（重命名/去重/歌单）变为复制到 `<文件夹名>_安全输出/`，原文件零改动——首次使用建议开启。

右上角**设置**统一管理：线程数、每首分析时长、默认安全模式、质量标记文本与位置、检查更新开关；与左栏双向同步。

### 6. 更新检查

启动 3 秒后后台查询 GitHub Latest（8 秒超时，失败静默），有新版时在日志与状态栏提示，仅提示不自动下载；设置里可关闭。

---

## 真假无损判断原理

### 什么是"假无损"

把 MP3/AAC 等有损文件直接改名/封装成 FLAC/WAV，就是假无损——文件变大了，但音质损失已经不可逆地发生。有损编码器基于心理声学模型，会**砍掉人耳不敏感的高频**（通常 16kHz 以上）：这段频谱在编码时被丢弃，转成"无损"容器也不会回来。频谱上的这种**硬截断**是有损出身无法抹除的指纹。

### 程序怎么判：三条假无损规则

每个文件先统一转码为 48kHz/32bit PCM（修复不同容器的测量偏差），取前 30 秒做 FFT 频谱分析与时域统计，然后：

1. **频谱断崖**：在 15kHz–0.95×Nyquist 区间内，若相邻频窗落差 >30dB 且断崖后 50 个频点的平均能量 <-70dB，视为断崖；断崖频率 <20kHz 时判假无损——这是有损编码最直接的证据
2. **-60dB 截止频率 <16kHz**：能量衰减到 -60dB 的最高频率点过低，说明高频内容物理性缺失
3. **24bit 但 DR <4**：位深标记 24bit 却几乎没有动态范围，典型"有损源升频重采样再标 24bit"的造假特征

三条任一命中即判**假无损**，全部未命中判**真无损**。命中原因会写入状态列提示与报告证据卡。

### 六维评分（0-100，量化质量）

| 维度 | 满分 | 评分标准 |
|---|---|---|
| 位深 | 15 | ≥24bit 得 15；≥16bit 得 10；其余 5 |
| 采样率 | 10 | ≥96kHz 得 10；≥48kHz 得 8；其余 5 |
| -60dB 截止 | 25 | ≥20kHz 得 25；≥18k 得 20；≥16k 得 15；≥12k 得 10；其余 5 |
| 动态范围 DR | 25 | ≥12dB 得 25；≥8 得 20；≥5 得 15；≥3 得 10；其余 5 |
| 立体声相关 | 15 | (1-|相关度|)×15——单声道伪装立体声/过度相关会失分 |
| 峰值电平 | 10 | 峰值在 -3~-1dB 最优得 8（适当响度）；过响得 3（疑似削波）；较低得 10 |

假无损总分再 **-20**。评分是"质量量化"，判定是"真伪结论"，两者独立——**评分高不代表一定是真无损**（320kbps MP3 也可能拿高分），请以下方频谱判读为准。

### 已知局限（诚实声明）

- **高码率有损（≥256kbps）痕迹较弱**：320kbps MP3 的截止常在 20kHz 以上、断崖不明显，自动判定可能漏检——这正是需要[人工二次判断](#人工二次判断指南)的原因
- **老录音/黑胶转制天然高频少**，可能被误判为假无损——看频谱形态（自然渐变衰减 vs 硬直线截断）可区分
- 疑似升频提示（96kHz 采样但截止 <20kHz 等）**仅供参考**，不参与判定与评分

---

## 人工二次判断指南

程序给出初判后，最有说服力的复核方式是**亲眼看频谱**。v1.3 起这不需要任何外部工具。

### 第一步：看频谱图（选中结果行 → 右侧 Inspector，或旧版详情窗口）

右侧 Inspector 详情或旧版详情窗口底部的频谱曲线，横轴是对数频率（1k/10k 网格线），纵轴 0～-100dB：

- **真无损（CD 来源）**：频谱能量自然延伸到 20kHz 以上，高频段呈**渐变、毛刺状衰减**——那是乐器泛音与录音底噪的自然形态
- **假无损（有损出身）**：频谱在某频率**戛然而止**，形成一条垂直的"悬崖"，断崖之上只剩编码噪声的零星毛刺。程序会用**红色虚线**标出断崖位置，**黄色实线**标出 -60dB 截止——两线重合并靠近 16-19kHz，基本可以锤证

### 第二步：对照截止频率经验表

不同码率的有损编码，截止频率大致如下（编码器不同略有浮动）：

| 来源 | 典型截止频率 | 断崖可见度 |
|---|---|---|
| 128kbps MP3/AAC | ~16kHz | 极明显，必被抓 |
| 192kbps MP3/AAC | ~17-18kHz | 明显 |
| 256kbps MP3/AAC | ~19kHz | 可见 |
| 320kbps MP3 | ~20-20.5kHz | 微弱，**最难判**，需结合 DR 与试听 |
| CD 无损 (44.1k/16bit) | 自然延伸至 21-22kHz | 无断崖，自然衰减 |
| 老录音/黑胶转制 | 可能天然只有 15-18kHz | **有衰减但形态渐变**，易误判 |

### 第三步：对比同曲不同版本

"同名对比"里选恰好两首的组，下方叠加双频谱（青/橙双色）：同内容不同音质的曲线在低中频几乎重合、高频段分道扬镳——截止位置低的那条就是有损出身。

### 第四步：导出证据留存

"导出报告(HTML)"的证据卡把判定原因与频谱固化成单文件，方便存档或向资源发布者举证。

### 判读口诀

> **一看断崖有无，二看截止高低，三看衰减形态（硬截断=假，渐变=真），四查 DR 与位深匹配（24bit 但 DR<4 必有诈），高码率存疑时信频谱形态、别只信分数。**

---

## AI CLI（SonicCheckCLI）

v3.2.0 起，发布包内多了一个面向 AI 助手与脚本的机器优先命令行入口 **`SonicCheckCLI.exe`**：解压后在 `SonicCheckCLI\` 子目录（与 `SonicCheck.exe` 同级）；源码运行等价于 `python -m cli`。它**不打开窗口**，**stdout 只有 JSON**（统一 envelope，`schema_version "1.2"`；`--format text` 出可读文本，`scan` 可切 `jsonl` 事件流），**失败必结构化**，**默认只读**，写操作一律「先生成计划、看清再确认、可撤销」。

`SonicCheckCLI` 包本身**不带 ffmpeg**（约 51MB）：它会到发布包根目录（与 `SonicCheck.exe` 同级）的 `_internal/resources/ffmpeg/` 或系统 PATH 找；找不到返回 `E_FFMPEG_MISSING`（退出码 13），`doctor` 会列出全部候选路径。旧的无头参数 `--scan` / `--sentinel` 仍然保留，见下一节。

### 18 个命令

| 命令 | 作用 | 写业务文件 / 写状态库 |
|---|---|---|
| `capabilities` | 机器可读能力清单（18 命令、全局参数、错误码 / 退出码表、写策略） | 只读 |
| `version` | 版本（应用 / 引擎 / schema） | 只读 |
| `doctor [--dir <dir>]` | 环境体检：ffmpeg / 配置目录 / 便携 / 曲库根 / 权限 / 状态库 / 写锁 / AI 配置（`--dir` 可选） | 只读 |
| `scan <dir>` | 扫描分析（`--threads 1..16` 默认 8、`--seconds 5..120` 默认 30、`--fresh` 忽略缓存） | 不改音频；写分析缓存 + 批次 |
| `query <dir>` | 按六态 `--verdict` / 两侧聚合 `--verdict-group true_side\|fake_side`（与 `--verdict` 互斥）/ 评分 `--min-score` `--max-score` / 标记 `--mark` / 关键字 `--search` 过滤排序分页（`--limit` 默认 100） | 只读 |
| `report <dir>` | 证据报告（`--format json|md|html`，`md` / `html` 需配 `--out`） | 只写 `--out` |
| `duplicates <dir>` | 重复候选分层证据（hash / signature / fingerprint / weak_name） | 只读 |
| `receipts <dir>` | 整理记录（批次 / 明细 / 可撤销状态） | 只读 |
| `advise <dir>` | 规则建议 + 可选 LLM 建议层（默认关闭；仅 `--llm --allow-network` 双 flag 显式启用） | 只读（LLM 层不新增写入） |
| `verify <dir> --manifest <p>` | 按传输清单校验目标介质 | 目标目录零修改 |
| `sentinel <dir>` | 新歌哨兵（默认 dry-run，`--write` 才写状态库） | 仅 `--write` 写库 |
| `export <dir> --out <p>` | 导出 `csv` / `html` / `md` / `json`（`--out` 必填）；CSV 可用 `--verdict-csv legacy\|six`（默认 legacy，six 追加三列） | 只写 `--out` |
| `plan rename <dir>` / `plan organize <dir>` / `plan dedupe <dir>` / `plan tag-write <dir> --edits-json <file>` | 生成重命名 / 归整 / 去重清除 / 标签写回计划（不改音乐文件） | 只写计划文件 |
| `plans <dir>` | 列出计划 | 只读 |
| `show-plan <dir> <plan_id>` | 查看计划明细 | 只读 |
| `apply <dir> <plan_id> --confirm` | 执行计划（取写锁、整库 `.bak`、按 journal 可撤销） | 写文件 + 写库 |
| `undo <dir> <batch_id> [--dry-run] [--confirm]` | 撤销批次（`--dry-run` 只读预览，`--entry` 可指定条目） | 写文件 + 写库 |
| `cancel-plan <dir> <plan_id>` | 取消计划（计划文件保留，仍可 `show-plan`） | 只写计划文件 |

> **v3.3.0 六态契约迁移（当前正式版；BL-008）**：AI CLI 协议 `1.1`——`query` / `plan rename|organize|dedupe` 支持 `--verdict-group true_side|fake_side`（两侧聚合仅含 `done` 四态，不含 DRM / error / 过渡态），`report` 新增 `verdict_group_counts`，`capabilities.conventions` 新增 `verdict_groups`；`export --format csv` 新增 `--verdict-csv legacy|six`（默认 legacy 旧 17 列逐字节不变；six 追加 `verdict_key` / `verdict_label` / `verdict_group` 共 20 列）；非 CSV 格式显式传 `--verdict-csv` 报 `E_BAD_ARGS`。GUI 导出范围改严格六态谓词（M-1：旧「仅真无损」`not is_fake` 会混入 DRM / 失败 / 过渡态，现「严格真无损」有意排除）。旧 `--verdict` 六态精确、旧 CSV 默认、旧 HTML 6 卡 / `fake-row` / 证据卡标题、`verdict_counts` 等兼容面保留。
> **v3.4.0 可选 LLM 建议层（当前正式版；BL-006）**：AI CLI 协议升至 **`1.2`**；`advise` 默认仍为纯规则（`llm_advisory=null`、`policy.llm_enabled=false`、不读配置 / 凭据、不联网）；仅 `--llm --allow-network` 双 flag 同给启用可选 LLM 建议层（单给任一 `E_BAD_ARGS` 2，且在连接数据库 / 读配置前拒绝）；`llm_advisory` 独立字段 `cli.advise.llm/1.0`（`ok` / `fallback` / `skipped`）；新增 `E_LLM_BUDGET_EXCEEDED` / `E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID`，`E_LLM_UNAVAILABLE` 改 `retryable=false`（共 **29** 个错误码，4 个 LLM 码退出码均 21）；预检 / 预算超限 exit 21，运行期超时 / 429 / 5xx / 401 / 400 / 302 / 非法响应保留规则结果并 exit 0 回退且 warning 标 `retryable`；出站仅聚合白名单（无路径 / 标签 / 证据明细）、单次调用禁重定向、日志无 root 绝对路径、`--redact-paths` 脱敏；`capabilities` 新增 `conventions.llm_advise` 与 `safety.llm_*`；判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与状态库 schema 6 不变。详见 `docs/reviews/ACCEPT_v3.4.0_BL-006_Step3_验收报告.md`。
>
> **v3.2.2 合并补丁版（v3.2.1 与 v3.2.2 原为内部批次名，合并为一次正式补丁发布，不单独发布 v3.2.1）**：`plan` 的四个二级子命令全部实现——`plan dedupe`（与 `duplicates` 同源；非保留项移入 `<曲库>/_待清除/`，只移动不删除；可 `apply --confirm` → `undo`）与 `plan tag-write --edits-json <文件>`（逐文件字段映射 `{文件路径: {字段: 值}}`，字段仅 `title / artist / album / track / year / cover`；省略字段保持原值、`""` 清空；原地改写前先备份，可撤销）；两者在安全模式下拒绝生成计划；GUI 写回标签 / 去重清除 / 隔离区处置切到同一服务层与写锁，GUI 剩余三处写入口（还原清除 / 歌单复制 / 格式解锁产出）也接入同一把曲库写锁（GUI 共 **11 处**写入口，全部持锁）；`undo` 撤销 dedupe / 隔离区批次后同步清理 `_待清除/.restore_map.json` 对应条目（全空删除清单）；另修 `tests/test_theme_p2d.py` 退出阶段偶发崩溃（BL-027）。v3.2.0 正式包内不含 `plan dedupe` / `plan tag-write`（调用返回 `E_NOT_IMPLEMENTED`），升级到 v3.2.2 后可用。

全局参数：`--format`（按命令白名单，json / text / jsonl / md / html / csv）、`--pretty`、`--out <path>`（**只在成功时**原子写，失败不写文件）、`--log-file <path>`、`--quiet`（不抑制 ERROR）、`--redact-paths`（把输出与报告 / 导出正文里的曲库根路径替换为 `<ROOT>`）、`--version`、`-h/--help`。全局参数可放在子命令前后；未知选项一律 `E_BAD_ARGS`。

### 用法示例

```bat
REM 体检：先看 ffmpeg、状态库、写锁是否被占用
SonicCheckCLI.exe doctor --dir D:\Music

REM 只读：扫描 → 查询 → 导出 HTML 报告
SonicCheckCLI.exe scan D:\Music --threads 8 --seconds 30
SonicCheckCLI.exe query D:\Music --verdict fake_lossless --min-score 60 --limit 20
SonicCheckCLI.exe report D:\Music --format html --out D:\report.html

REM 受控写操作：计划 → 看清明细 → 确认执行 → 可撤销
SonicCheckCLI.exe plan rename D:\Music --policy quality
SonicCheckCLI.exe show-plan D:\Music <plan_id>
SonicCheckCLI.exe apply D:\Music <plan_id> --confirm
SonicCheckCLI.exe undo D:\Music <batch_id> --confirm

REM 可选 LLM 建议层（默认关闭；需双 flag 显式联网授权，先按既有 AI 设置配置 Provider / Key）
SonicCheckCLI.exe advise D:\Music --llm --allow-network --redact-paths
```

- 写命令会先取曲库写锁 `<曲库>/.soniccheck/write.lock`，与 GUI 写入口**同一把锁**（GUI 共 **11 处**写入口全部持锁：改名 / 归整 / 写标签 / 撤销上一批 / 回执撤销 / 写回标签 / 去重清除 / 隔离区处置 / 还原清除 / 歌单复制 / 格式解锁产出，v3.2.2 起无未加锁入口）；锁被占用返回 `E_LIB_LOCKED`（退出码 14，`retryable=true`）。
- 设置里开启安全模式（或命令行 `--safe-mode on`）：`apply` 的 rename 改为复制到安全输出目录（`reversible:false`），organize / dedupe / tag-write 与 undo 执行会被拒绝（`E_STATE_CONFLICT`）。
- 计划带 TTL（默认 1440 分钟），过期 / 已取消 / 已执行分别返回不同错误码；`--expect-digest` 可防计划被篡改。

### 退出码

| 退出码 | 含义 |
|---:|---|
| 0 | 成功 |
| 2 | 参数错误（`E_BAD_ARGS`）/ 已规划未实现（`E_NOT_IMPLEMENTED`，v3.2.1 起无命令到达，仅保留注册） |
| 3 | 目录中没有音频 / 没有可导出结果（`E_NO_AUDIO` / `E_NOTHING_TO_EXPORT`） |
| 4 | 全部分析失败（`E_ALL_FAILED`） |
| 5 | 传输校验不一致（`E_VERIFY_MISMATCH`，差异明细在 `error.details`） |
| 6 | 部分失败（`E_PARTIAL_FAILED`：`scan` / `apply` / `undo` 部分条目失败；成功条目已落库，失败清单见 `error.details`） |
| 10 | 计划 / 回执批次不存在、已过期或已取消（`E_PLAN_NOT_FOUND` / `E_PLAN_EXPIRED` / `E_PLAN_CANCELLED` / `E_BATCH_NOT_FOUND`） |
| 11 | 缺 `--confirm` 或确认不匹配（`E_CONFIRM_REQUIRED` / `E_CONFIRM_MISMATCH`） |
| 12 | 状态冲突（`E_STATE_CONFLICT`：计划指纹冲突、计划已执行或已作废、安全模式拒绝等） |
| 13 | 路径 / 权限 / 环境缺失 / 计划损坏（含 `E_FFMPEG_MISSING`、`E_PLAN_INVALID`、`E_PATH_NOT_WRITABLE` 等） |
| 14 | 曲库 / 状态库被占用（`E_LIB_LOCKED`，`retryable=true`） |
| 20 | 内部错误（`E_INTERNAL`，traceback 只落 stderr） |
| 21 | 可选 LLM 层不可用 / 预算超限 / 响应无效（4 个 LLM 错误码均注册退出码 21；仅预检 / 预算超限走顶层 exit 21，运行期失败保留规则结果并 exit 0 回退） |
| 130 | 被用户中断（`E_INTERRUPTED`，已完成条目已落库，重跑复用缓存） |

失败时 stdout 仍是一个完整的 error envelope（`ok:false`、`data:null`、`error.code` / `error.message` / `error.details` / `error.retryable`），完整 29 个错误码见 `capabilities` 输出或 [`docs/design/AI_CLI.md`](docs/design/AI_CLI.md)；接入步骤见 [`docs/guide/ONBOARDING.md`](docs/guide/ONBOARDING.md)。

---

## CLI 无头模式

```text
用法: SonicCheck.exe --scan <目录> [--threads N] [--seconds N] [--out 路径]
      SonicCheck.exe --sentinel <目录> [--sentinel-dry-run]

  --scan     要扫描的音乐文件夹（必填）
  --threads  并行线程数（默认 8，与 GUI 一致）
  --seconds  每首分析秒数（默认 30，与 GUI 一致）
  --out      输出文件：.csv 或 .html（默认 ./SonicCheck报告_时间戳.csv）

  --sentinel            只读检查目录的新增/变化音频，写「新歌」待处理标记与快照
  --sentinel-dry-run    只打印检查结果，不写库、不写快照、不创建 .soniccheck
```

不创建任何窗口；NAS/定时任务场景可直接脚本化调用。默认参数与 GUI 严格一致，同一目录产出相同判定。

---

## 技术栈

| 组件 | 用途 | 许可证 |
|---|---|---|
| Python 3.10+ | 运行时 | PSF License |
| PyQt6 ≥ 6.6 | GUI 框架（Model/View 表格） | GPL v3 |
| numpy ≥ 1.26 | FFT 与向量化数值计算 | BSD 3-Clause |
| mutagen ≥ 1.47 | 音频标签读写（标签写回 A1） | GPL-2.0-or-later |
| ffmpeg/ffprobe（full 9.0.2 + essentials 8.1） | 音频解码、转码、元数据、声纹指纹 | LGPL/GPL（见其发布页） |
| PyInstaller | 打包（构建时使用） | 特殊例外条款 |

---

## 算法来源与致谢

- **判定口径**：频谱断崖作为有损编码痕迹，源自 Hydrogenaudio 论坛社区共识与 What.CD 时代的检测实践；截止频率阈值与 DR 容差经真实曲库样本校准。判定/评分代码自 v1.0 起口径冻结，历次版本仅做附加扩展，保证跨版本结论可比。
- **DR 计算**：参考 DR Meter（3 秒块 RMS 取最响 5 块均值的相反数）。
- **声纹指纹**：chromaprint（AcoustID 项目）经 ffmpeg 内置 muxer 采集；比对算法（全字倒排 + 汉明距离滑移）为本项目实现。
- **解锁算法**：逐字节对照 unlock-music CLI v0.2.12 参考实现；QQ 密钥内存扫描移植自 qmdec（MIT）。
- **ffmpeg**：gyan.dev 构建（full + essentials）。

---

## 目录结构

```
SonicCheck/
├── main.py              # 入口（GUI + 旧 CLI 无头模式 --scan / --sentinel）
├── main_window.py       # 主窗口（布局、信号接线、状态记忆、转发）
├── app_controllers.py   # 业务控制器（扫描链 / 文件操作链）
├── cli/                 # AI CLI（v3.2.0 起；v3.4.0 协议 1.2）：envelope 协议、18 命令、通道隔离（Qt-free，python -m cli）
├── widgets/             # 左栏 / 结果表格(Model/View) / 进度 / 汇总 / 日志 / 对话框
├── core/                # 分析引擎、扫描、去重、声纹、歌单、解锁、报告、写操作服务层（write_ops / plan_store / wlock / settings_reader）
├── models/              # ResultItem 数据模型
├── threads/             # ScanWorker / ScanManager（QThreadPool 调度）
├── resources/           # style.qss / icon / ffmpeg（打包前放入）
├── tests/               # 测试套件（python tests/run_all.py 一键运行）
├── dev/                 # 里程碑测试与性能基准脚本
├── docs/                # 技术说明 / 发布说明
├── build.bat            # 一键打包（PyInstaller）
├── BUILDING.md          # 打包说明
└── LICENSE              # GPL v3
```

---

## 里程碑

- [x] M1-M5（v1.0/v1.1）：界面、分析引擎、重命名导出、错误打磨、二期功能批、格式解锁（详见 docs/release）
- [x] M6（v1.1.1）：测试入库、GitHub Actions CI、去重误报加固（宁漏勿错）
- [x] M7（v1.2.0）：表格批量渲染、并行解锁、QQ 密钥安全、后台化与熔断、歌单三修
- [x] M8（v1.3.0）：频谱可视化、HTML 证据报告、统一设置面板、搜索与状态记忆
- [x] M9（v1.4.0）：声纹指纹去重、疑似升频提示、CLI 无头模式
- [x] M10（v2.0.0）：Model/View 表格（扫描中可排序）、控制器拆分、CI 自动打包、更新检查
- [x] M11（v2.2.0）：标签写回（mutagen）+ 目录归整 + m3u8 导出、新歌哨兵、DRM 合规识别
- [x] M12（v2.3.0）：多曲库 / 介质驾驶舱 + 便携模式；AI 加餐（重复组保留建议 / 自然语言查询 / 多模态灰区裁决）
- [x] M13（v2.4.0）：驾驶舱下钻（待处理队列 / 只读详情）；AI 保留建议复核闭环（采用 / 忽略 / 撤销，只改保留项与标记）；诚实空值与便携凭据提示；查询范围文案
- [x] M14（v2.5.1 补档版）：跨库自然语言只读查询（驾驶舱 AI 语义筛选）；跨库重复候选分层发现（hash / signature / fingerprint / weak_name，弱同名默认隐藏禁处置）；逐库确认隔离处置（目标库 `_待清除/` 可还原，其他库不受影响）
- [x] M15（v2.6.0 回执版）：统一决策账本 `decision_log`（schema 6）；回执中心「整理记录…」；批次级 + 条目级撤销；回执导出 Markdown / CSV / HTML
- [x] M16（v3.0.0 工作台版）：非模态工作台（多盘健康卡 / 跨库查歌 / 跨库查重 / 整理记录 + 快捷入口）；便携凭据保险箱（scrypt + AES-256-GCM）；AI Provider 能力化与发送预览；跨库查询/查重限额与进度
- [x] M17（v3.1.0 Modern Dark 改版）：Modern Dark 主题与 `widgets/ui_kit/` 组件集；单壳五项左导航 + 只读 Inspector（详情/对比/结果/处置预填）；动作注册表 21 项 / Ctrl+K 命令面板 / 快捷键帮助；结果表徽章与统计卡、加载/空/错误三态；双击结果行调用系统默认播放器（只读）；判定口径与状态库 schema 不变
- [x] M18（v3.2.0 AI 接入 CLI）：`SonicCheckCLI` 18 命令（只读 12 + 受控写 6），JSON envelope / 26 错误码 / 14 档退出码 / `--redact-paths`；`plan → show-plan → apply --confirm → undo` 写操作闭环（写锁 + `.bak` + journal 可撤销）；四个 Qt-free 服务层模块，GUI 五处写入口共用同一服务层与写锁；含便携模式入口补回与主题对比度达标（已随 **v3.2.2** 合并补丁版发布：`plan dedupe` / `plan tag-write` 补齐，GUI 写入口扩到十一处并全部持锁，undo dedupe 清 restore_map）
- [x] M19（v3.3.0 六态契约迁移）：双轨六态契约（两侧聚合 + 4 精确项 + 共享排序）；GUI 筛选 / 顶栏双卡 / 自然语言查询 / 导出范围同步；AI CLI 协议 1.1（`--verdict-group` / `verdict_group_counts` / `--verdict-csv` / `conventions.verdict_groups`）；CSV legacy / six 双模式；HTML 追加六态汇总区与明细 `data-verdict`；保持旧聚合与旧导出兼容面
- [x] M20（v3.4.0 可选 LLM 建议层）：`core/ai_client.py` 向后兼容禁重定向改造 + Qt-free `core/ai_advise.py`（聚合白名单 / 严格解析 / 预检 / 预算 / 单次编排）；`advise` 双 flag `--llm --allow-network`（默认关闭零读取零网络）、`llm_advisory` 隔离、4 个 LLM 错误码共 29 码、协议 1.2；日志无 root 路径；`capabilities` 安全声明；Step 1–3 总验收、冻结包重打与全量 67 套件验证

---

## 贡献

欢迎 Issue 和 PR（业余项目，响应可能不及时但会逐一查看）。提交 PR 前请注意：

- 判定口径（`core/analyzer.py` 的规则与评分公式）修改必须附带新旧实现的全字段比对验证（`dev/compare_new_vs_legacy.py`）
- 新增功能请补充 `tests/` 测试；改动表格相关代码请跑 `dev/bench_table.py` 基准
- 代码风格与现有文件保持一致

---

## 免责声明

本软件按"原样"提供，不提供任何明示或暗示的担保。分析结果基于频谱特征与统计指标，**仅供参考**，最终判断请结合频谱人工复核（见上文指南）与试听。格式解锁功能仅用于转换你**已合法获得（已购买/已下载）**的文件的本地格式互操作，请勿用于侵犯版权或违反平台服务条款的用途。对于因使用本软件导致的任何数据丢失或文件损坏，作者不承担责任；建议在安全模式下首次使用，或先备份重要数据。

---

## 许可证

**本项目以 GNU General Public License v3.0（GPL v3）发布。**

> 由于本项目使用了 PyQt6（GPL v3 许可证），根据 GPL 的传染性条款，本项目必须以相同许可证发布。你可以自由使用、修改、分发本软件，但必须遵守 GPL v3 的要求。如果你 Fork 后希望闭源商用，需要将 PyQt6 替换为许可证兼容的框架（如 PySide6/LGPL），或购买 Riverbank Computing 的 PyQt6 商业许可证。

完整许可证文本见仓库根目录 [`LICENSE`](LICENSE) 文件。

---

> **祝你的曲库里，没有假无损。** 🎧
