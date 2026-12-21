# 标签写回 / 目录归整 / 歌单 m3u8（v2.2.0 A）

> 一句话：把整理结果**安全地写进文件**——批量写回标签与封面、按模板归整目录、
> 导出 m3u8 歌单；所有写操作走「预览 → 确认 → 写前备份 / 可撤销 → 写后校验」，绝不覆盖、绝不动音频流。
> 代码位置：`core/tag_writer.py`、`core/organizer.py`、`core/journal.py`、
> `core/renamer.py`、`widgets/tag_write_dialog.py`、`widgets/organize_dialog.py`、
> `widgets/result_table.py`、`app_controllers.py`。

## 一、目标与非目标

**目标**

- 给已有无损/有损文件批量写回 `title / artist / album / track / year / cover`；
- 按可配置模板把文件归整为「歌手/专辑/曲目-歌名」目录结构，同 stem `.lrc` 跟随；
- 从结果集导出标准 m3u8 歌单（优先相对路径），供其他播放器使用；
- 写标签与归整均进 journal，可按批次撤销；失败不污染原文件。

**非目标**

- 不做任何格式转码、重封装或音频流修改（mutagen 只改标签块）；
- 不支持写 WAV / APE / WMA / 裸 AAC（白名单外格式只读不写，直接跳过）；
- 不覆盖任何已存在文件；不自动删除任何文件；
- 不触碰判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与 schema（`SCHEMA_VERSION=5`）。

## 二、模块与接口

### 1. `core/tag_writer.py`（Qt-free）

| 常量 / 数据类型 | 含义 |
|---|---|
| `WRITABLE_EXTS = {'.flac', '.mp3', '.m4a', '.ogg', '.opus'}` | 可写格式白名单 |
| `TAG_FIELDS = ('title', 'artist', 'album', 'track', 'year')` | 可写文本字段；封面另走 `cover` |
| `TagEdit(filepath, title, artist, album, track, year, cover)` | 单条编辑指令（空白表示清空） |
| `TagSkip(filepath, filename, reason)` | 计划阶段跳过项 |
| `TagWriteOp(filepath, filename, old, new, cover_path, backup_path, post_sha256)` | 已校验的写入计划项 |

| 函数 | 作用 |
|---|---|
| `read_tags(path) -> dict` | 读当前标签与 `has_cover`（5 格式统一字段） |
| `build_write_plan(edits, root="") -> (plan, skipped)` | 校验格式/存在性/音轨号格式/是否有变化，生成计划与跳过原因 |
| `execute_write_plan(plan, backup_root) -> list` | 逐条备份 → 写临时副本 → 重新打开校验 → `os.replace` 原子替换 |
| `record_tag_writes(db, batch_id, results) -> (ok, fail)` | 把结果记入 journal（`action=tag_write`，含 `post_sha256`） |
| `default_backup_root(root, batch_id)` | `<曲库根>/.soniccheck/tag_backups/batch_<id>` |
| `refresh_track_cache(db, filepath, tags=None)` | 刷新 `tracks` 的 size/mtime/quick_hash 与 `metrics.meta` 标签字段，清空 `content_hash` 四列 |
| `restore_backup(original, backup)` / `parse_post_hash(reason)` | 撤销时从写前备份恢复；解析写入后 hash 防覆盖 |

**格式映射**

| 格式 | 写入方式 |
|---|---|
| FLAC | Vorbis comment；封面 `add_picture(Picture)` |
| MP3 | ID3：`TIT2 / TPE1 / TALB / TRCK / TDRC / APIC` |
| M4A | MP4 atom：`©nam / ©ART / ©alb / trkn / ©day / covr` |
| OGG / OPUS | Vorbis comment；封面 `metadata_block_picture = base64(Picture.write())` |

### 2. `core/organizer.py`（Qt-free）

| 常量 / 数据类型 | 含义 |
|---|---|
| `DEFAULT_TEMPLATE = "{artist}/{album}/{track2}{title}"` | 默认归整模板 |
| `TEMPLATE_FIELDS = ('artist', 'album', 'title', 'track', 'track2', 'year')` | 模板可用占位符 |
| `OrganizeItem(filepath, filename, fields)` | 归整候选（接受 `ResultItem` / `OrganizeItem` / `dict`） |
| `M3U8Result(path, count, skipped)` | m3u8 导出结果 |

| 函数 | 作用 |
|---|---|
| `validate_template(template) -> str` | 校验占位符，返回空串表示合法；非法抛 `ValueError` |
| `build_organize_plan(items, root, template="") -> (plan, skipped)` | 生成移动计划；缺歌手跳过、缺专辑用「未知专辑」、缺 title 用原 stem；`.lrc` 跟随 |
| `execute_organize_plan(plan) -> list` | 复用 `core.renamer.execute_plan` 执行并自动建父目录 |
| `export_m3u8(items, out_path, prefer_relative=True) -> M3U8Result` | 写出 `#EXTM3U` + `#EXTINF`，不覆盖已有文件 |
| `parse_m3u8(path) -> dict` | 自检/测试用解析器 |

**归整规则**

- `track2`：`track` 为纯数字或 `数字/总数` 时取数字部分补零两位，输出 `03-`；缺失为空串；
- 每段路径走 `sanitize_filename` 净化，目标 `resolve()` 后必须仍在曲库根内；
- 已在目标路径、目标已存在、计划内撞名、父路径撞已有文件 → **一律跳过不覆盖**；
- 同 stem 的 `.lrc` 通过 `companion_lrc` 跟随到新目录；歌词目标撞名时只跳过歌词、音频照常入计划。

**m3u8 规则**

- 文件头 `#EXTM3U`，每条 `#EXTINF:<秒数或-1>,<歌手 - 歌名>` + 路径行；
- 优先相对歌单文件目录的路径（统一 `/` 分隔），跨盘回退绝对路径；
- 只收磁盘上真实存在的音频；重复条目 / 不存在 / 非音频进 `skipped`；
- 输出路径撞名走 `unique_path` 自动加 `(1)`，**不覆盖**；无有效条目时不创建文件。

### 3. UI 与控制器（A3）

- `widgets/result_table.py`：新增信号 `organize_clicked(str)` 与「整理 ▾」菜单
  （写回标签… / 归整目录… / 导出歌单 m3u8… + 新歌哨兵两项见 SENTINEL.md）；
- `widgets/tag_write_dialog.py`：`TagWriteDialog` 7 列可编辑表（预填当前标签；
  空白=清空；不支持格式置灰且不参与补全；「从文件名补全」只填空单元格；
  「统一设置封面…」）；`TagWritePreviewDialog` 展示字段旧→新与跳过项；
- `widgets/organize_dialog.py`：`OrganizePreviewDialog` 展示相对目标路径与跳过项；
- `app_controllers.FileOpsController.on_organize(action)` 分发
  `tag_write` / `organize` / `m3u8` / `sentinel` / `sentinel_timer`；
  - 写标签：安全模式下拒绝（不改原件）；预览确认后执行、逐条日志、失败标红、
    写 journal、刷新缓存并同步内存结果与表格；
  - 归整：安全模式下拒绝移动；`QInputDialog` 输入模板 → 校验 → 预览 → 执行 →
    日志 → `_on_audio_renamed` → 记 `ACTION_ORGANIZE`；
  - m3u8：`QFileDialog.getSaveFileName`，默认 `SonicCheck歌单_%Y%m%d_%H%M.m3u8`。

## 三、数据流

```
结果表「整理 ▾」
  ├─ 写回标签：TagWriteDialog → build_write_plan → TagWritePreviewDialog
  │     → execute_write_plan（备份→临时副本→校验→原子替换）
  │     → record_tag_writes（journal tag_write + post_sha256）
  │     → refresh_track_cache（tracks 键/meta 更新 + content_hash 清空）
  │     → 表格/内存结果同步；撤销时 build_undo_plan 校验 post_sha256 后从备份恢复
  ├─ 归整目录：输入模板 → build_organize_plan → OrganizePreviewDialog
  │     → execute_organize_plan（renamer.execute_plan）→ journal organize
  │     → tracks 键同步（journal.sync_track_key）→ UI 同步；撤销按反向移动处理
  └─ 导出 m3u8：选保存路径 → export_m3u8 → 日志（含跳过项）
```

## 四、关键决策与约束

- **DEC-017**：标签写回选 mutagen（纯 Python，GPL-2.0-or-later 与项目 GPL-3.0 兼容；
  直接改元数据块、不重编码音频）；歌单 tag-only 候选同步收紧进 unmatched；
- **写前备份**：每次执行前按 `batch_<id>/<相对路径>` 备份原件到曲库 `.soniccheck/`；
- **失败安全**：先写同扩展名临时副本并重新打开校验字段/封面/时长/采样率/声道，
  通过后 `os.replace`；失败清理临时文件且原文件字节不变；
- **撤销防覆盖**：`journal.build_undo_plan` 对 `tag_write` 条目校验 `post_sha256`
  （写入后文件又被改动则跳过）与备份存在；撤销本身记 `reversible=False` 的恢复记录；
- **不升 schema**：`ACTION_TAG_WRITE` / `ACTION_ORGANIZE` 是 journal 文本列新取值，
  `SCHEMA_VERSION` 仍为 5。

## 五、边界与失败模式

| 情况 | 行为 |
|---|---|
| WAV / APE / WMA / 裸 AAC | 不参与写回，`build_write_plan` 进 skipped 并写明原因 |
| 标签无变化 | 跳过（不产生计划项） |
| 音轨号不是 `数字` 或 `数字/总数` | 跳过并写明原因 |
| 写入中途失败 / 校验不通过 | 原文件字节不变，临时文件清理 |
| 写后用户又改了文件 | 撤销时 hash 不匹配 → 跳过，不覆盖新内容 |
| 归整缺歌手 | 跳过；缺专辑 → 「未知专辑」；无 title → 用原文件名 stem |
| 归整目标撞名 / 越界 / 父路径是文件 | 跳过不覆盖，进 skipped |
| 仅一首有效歌曲缺失 | m3u8 跳过并记录；全部无效时不创建文件 |
| 安全模式 | 写标签与目录移动直接拒绝；m3u8 导出允许（只写出歌单文件，不动音频） |

## 六、改动指引

| 我要改… | 先看 / 注意 |
|---|---|
| 支持新可写格式 | `WRITABLE_EXTS` + `_open_audio` / `_write_tags` / `read_tags` 分支 + 往返测试 |
| 改标签字段 | `TAG_FIELDS` / `FIELD_LABELS` / 各格式映射 + `TagWriteDialog` 列 |
| 改归整模板占位符 | `TEMPLATE_FIELDS` + `validate_template` + `build_organize_plan` |
| 改 m3u8 输出格式 | `export_m3u8` / `parse_m3u8` + `tests/test_organizer.py` 第 7 节 |
| 改撤销语义 | `core/journal.py:build_undo_plan/execute_undo` + `tests/test_tag_writer.py` 第 4 节 |

## 七、验证方式

```bash
& 'C:/Program Files/Python311/python.exe' tests/test_tag_writer.py   # 31 项
& 'C:/Program Files/Python311/python.exe' tests/test_organizer.py    # 33 项
& 'C:/Program Files/Python311/python.exe' tests/test_journal_undo.py # 20 项
& 'C:/Program Files/Python311/python.exe' tests/test_v22_ui.py       # 22 项（含整理 UI/DRM）
& 'C:/Program Files/Python311/python.exe' tests/run_all.py           # 28 套件全绿
```