# 任务书：批 5（v2.2.0）—— 把整理写进文件（A + B + D + 小修包）

> 状态：**已完成（2026-12-21，本地 main；v2.2.0 待发版：未 push / 未打 tag / 未发 Release）**｜预计规模：L（A 4~6 天 + B 2~3 天 + D 1~2 天 + 小修包 1 天）
> 依赖：v2.1.1 已发布（2026-12-21）；DEC-001 冻结口径不变
> 前置拍板：用户 2026-12-21 确认 v2.2.0 范围 A+B+D+小修包；歌单口径选 B（收紧进 unmatched）；标签写回选 **mutagen**（见 DEC-017）
> 完成后产出：**v2.2.0**（C 多曲库/便携 + E AI 加餐排 v2.3.0，不在本批）

---

## 一、背景与目标

v2.1 给工具装上了记忆与传输闭环，但「整理」只走到文件名和歌单文件夹：
标签不能写回文件、目录不能按模板归整、歌单不能导出 m3u8；下载目录来了新歌要
手动选文件夹重扫；DRM 加密文件没有专门提示。本批把整理闭环补完：

1. **A「把整理写进文件」**：批量写回标签（title/artist/album/track/year/封面）、
   按模板归整目录（歌手/专辑/曲目-歌名）、歌单导出 m3u8；
2. **B「新歌哨兵」**：监听/轮询下载目录 → 增量扫描（命中缓存零 ffmpeg）→
   新歌摘要 + 入待处理队列；**绝不自动改文件**；
3. **D「合规识别包」**：DRM 检测（`.m4p` / MP4 `enca`+`sinf` box）→ 新标记
   「受 DRM 保护，需官方 App 播放」+ 检测报告「建议获取渠道」提示；
4. **小修包**：CLI stdout 失效兜底、歌单低置信收紧、`dev/compare_new_vs_legacy.py`
   合成样本、文档失真清理。

### 非目标

- 不做 C（多曲库/便携）与 E（AI 加餐）——排 v2.3.0；
- 不解锁/不绕过任何 DRM（DEC-012 红线，只鉴定与提示）；
- **不改 `core/analyzer.py` 判定口径**（ENGINE_VERSION 仍为 1，零改动）；
- 不改状态库 schema（`SCHEMA_VERSION` 仍为 5）；
- 新歌哨兵绝不自动重命名/移动/写标签/删除，只产出摘要与标记。

---

## 二、拍板记录（DEC-017）

| 决策 | 结论 | 依据 |
|---|---|---|
| v2.2.0 范围 | A + B + D + 小修包；C + E 排 v2.3.0 | 2026-12-21 用户确认「先把这个做出来」 |
| 歌单 tag-only 候选 | **B 收紧进 unmatched**：标签精确级也要求歌手可核验（标签歌手或文件名歌手） | 实测 200 首仅损失 1 条未核验条目；换取错配 0，符合「宁漏勿错」 |
| A 标签写回实现 | **mutagen**（纯 Python，GPL-2.0-or-later 与项目 GPL-3.0 兼容） | 不改音频流、字段/封面支持全；ffmpeg 重封装易丢未知标签帧、批量慢 |

---

## 三、分步实施（每步独立 commit，提交前 `run_all.py` 全绿）

### 5a 小修包（S）

- **CLI stdout 兜底**：`main.py` 的 CLI 输出在控制台失效时（`OSError 22`）不再
  弹 `Unhandled exception`；写入失败静默回落 `~/.soniccheck/soniccheck_cli.log`；
- **歌单口径 B**：`core/playlist.py` 标签精确级也校验歌手（`_artist_verified`），
  补/改测试（原先「候选没打歌手标签照旧命中」断言改为进 unmatched）；
- **compare 脚本合成样本**：`dev/compare_new_vs_legacy.py` 缺 `samples/` 时用
  ffmpeg 现场合成窄带/宽带样本，不再硬依赖本地样本；
- **文档失真清理**：PRD 当前阶段、handoff 过期条目等随收尾统一刷新。

### 5b A1：标签写回（mutagen）

- `requirements.txt` 加 `mutagen>=1.47`；新模块 `core/tag_writer.py`（Qt-free）：
  - 可写格式白名单：FLAC / MP3 / M4A / OGG / OPUS；WAV/APE/WMA/裸 AAC 只读不写；
  - 字段：title / artist / album / track / year / cover（内嵌封面）；
  - `read_tags(path)` 读当前值；`build_write_plan(items_or_edits)` 生成计划与跳过项；
  - 执行：写临时副本 → mutagen 写入 → 重新打开校验 → `os.replace` 原子替换；
    失败原文件不动、半截临时文件清理；
  - 写前备份到 `<曲库根>/.soniccheck/tag_backups/<批次>/<相对路径>`；
  - 记账：`journal` 新增 `ACTION_TAG_WRITE`，撤销时从备份恢复（先校验当前文件
    hash 等于写入后 hash，防止覆盖用户之后的新改动）；不可撤销情形写明原因；
  - 缓存联动：成功写入后同步刷新 `tracks` 的 size/mtime/quick_hash 与 `meta`
    标签字段，并清空 `content_hash` 四列（下次导出清单重算）；目录归整改路径
    沿用 `sync_track_key`。
- 测试 `tests/test_tag_writer.py`：FLAC/MP3/M4A/OGG 标签读写往返、封面、跳过不支持
  格式、失败不改原文件、撤销恢复、缓存刷新。

### 5c A2：目录归整 + 歌单 m3u8

- `core/organizer.py`：
  - 默认模板 `{artist}/{album}/{track2}{title}`（`track2` = `03-` 或空；
    `{artist}` 缺失跳过、`{album}` 缺失用「未知专辑」）；每段走
    `sanitize_filename`，校验目标仍在曲库根内；
  - 目标已存在/同名冲突一律跳过不覆盖；同 stem `.lrc` 跟随；复用
    `core.renamer.execute_plan` 与 journal（新增 `ACTION_ORGANIZE`，可撤销）；
  - `export_m3u8(items, out_path)`：`#EXTM3U` + `#EXTINF`，相对路径（优先）或
    绝对路径；不覆盖已有文件（`unique_path`）；只收已存在音频。
- UI 入口：结果表「整理 ▾」菜单（写回标签… / 归整目录… / 导出歌单 m3u8…），
  新增 `widgets/tag_write_dialog.py`（可编辑表格 + 从文件名补全）；写标签/归整
  均走「预览 → 确认 → 执行」，日志与撤销照常。
- 测试 `tests/test_organizer.py` + UI 冒烟登记。

### 5d B：新歌哨兵

- `core/sentinel.py`（Qt-free）：
  - 配置：监视目录列表 + 曲库根；对目录枚举音频（含缓存命中判定，命中零 ffmpeg），
    对比状态库/快照判定新增/变化文件；
  - 输出 `SentinelReport`：新歌清单（文件名/大小/是否命中缓存）、摘要文本；
  - 新歌写入 `marks` 表（新增 `KIND_NEW_SONG` / 标签「新歌」，挂待处理队列），
    绝不自动改文件；支持只扫描不落库的 dry-run；
  - 触发方式：GUI 入口（整理菜单或独立按钮「新歌哨兵」：立即检查 / 定时轮询
    QTimer）与 CLI `--sentinel <目录>`；不改已有扫描链的判定逻辑。
- 测试 `tests/test_sentinel.py`：新文件识别、已见文件不重复提示、命中缓存不调
  analyzer、绝不改文件（mtime/bytes 不变）、报告的入队统计。

### 5e D：DRM 合规识别包

- `core/drm.py`：`.m4p` 或 MP4/M4A ISO-BMFF 中 `stsd` 采样项为 `enca`/`drms`/`drmi`
  或含 `sinf` box → 判为受 DRM 保护；提供「建议获取渠道」文案（iTunes Store 买断
  ALAC / 国内数字专辑买断 FLAC，仅提示）；
- 扫描：`scanner` 纳入 `.m4p`；扫描/标记刷新时识别 DRM 文件（不进入 analyzer 判定），
  写入 `marks` 新增 `KIND_DRM`（标签「DRM 保护」，high），`prune_marks` 不误删
  磁盘上仍存在的 DRM 标记；
- 报告：HTML/CSV 报告增加「DRM / 建议获取渠道」提示位（不参与评分）；
- 测试 `tests/test_drm.py`：构造最小 MP4 box（`enca`+`sinf` vs 明文 `mp4a`）、
  `.m4p` 扩展名、标记同步/清理、报告提示。

### 5f 收尾

- 设计书：新增 `docs/design/TAG_ORGANIZE.md`（A）、`docs/design/SENTINEL.md`（B）、
  `docs/design/DRM_DETECT.md`（D）；更新 `ARCHITECTURE.md` / `DATA_MODEL.md` /
  `MARKS.md` / `docs/INDEX.md` / `ONBOARDING.md` / handoff 包；
- 版本号：`main_window.py APP_VERSION` → `2.2.0`、README 当前版本段、
  `docs/release/release_notes_v2.2.0.md` 草稿（发版另走发版流程，不在本批推送）；
- `dev/audit_slots_dynamic.py` 新增入口全部登记（P-024 安全桩：文件对话框/网络/
  外部配置全部 mock），`tests/test_slot_refs.py` LOCAL_FILES 同步；
- 记忆回写：DEC-017、`tasks/current.md`、`sessions/2026-12-21.md`（或当日文件）。

---

## 四、验收标准（可机器验证）

```bash
& 'C:/Program Files/Python311/python.exe' tests/run_all.py   # 全绿（预计 17 → 21+ 套件）
& 'C:/Program Files/Python311/python.exe' dev/audit_slots_dynamic.py  # 全入口无异常
```

**不变量（必须有测试断言）**

- `core/analyzer.py` 零改动，`ENGINE_VERSION == 1`；
- `SCHEMA_VERSION == 5`（不新增表/列；新标记 kind 复用 marks 表文本列）；
- 写标签/归整/导出不覆盖已有文件，写失败原文件字节不变；
- 新歌哨兵与 DRM 检测全程只读，不修改/不移动/不删除用户音频文件；
- 歌单 tag-only 候选无歌手依据 → unmatched；
- DRM 不涉及任何解密/解锁代码路径。

---

## 五、风险与回退

| 风险 | 缓解 |
|---|---|
| 写标签中途失败毁文件 | 临时副本 + 校验后原子替换；写前备份；失败原文件不动 |
| 写标签后缓存/指纹/传输 hash 不一致 | 同步刷新 tracks 键与 meta，清空 content_hash；测试断言 |
| 多格式标签差异（ID3/MP4/Ogg） | 逐格式往返测试；白名单外格式只读不写 |
| 目录归整撞名/越界 | 不覆盖、跳过并进 skipped；目标路径 resolve 校验在 root 内 |
| DRM 检测误报阻断扫描 | 只产生标记，不抛错、不阻塞其余文件；box 解析防御式读取 |
| 新歌哨兵自动改文件越界 | 设计为只读 + marks；测试断言文件零变化 |

每步独立 commit，可单独回退；不触碰判定口径与 schema，最坏回退全部提交即可。

---

## 六、依赖与前置

- v2.1.1 已发布；工作区除用户自放 `docs/skill/` 外干净；
- 新增运行依赖：`mutagen>=1.47`（已装入 Python 3.11 环境并写入 requirements.txt）；
- 不推送、不打 tag、不发 Release（发版等用户明确批准后另走 `TASK_发版` 流程）。