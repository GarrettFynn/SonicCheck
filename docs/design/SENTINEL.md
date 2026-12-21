# 新歌哨兵（v2.2.0 B）

> 一句话：**只读**监视下载目录的新增/变化音频，命中缓存零 ffmpeg，产出新歌摘要并
> 把新歌挂进待处理队列（`KIND_NEW_SONG`）；绝不自动重命名、移动、写标签或删除。
> 代码位置：`core/sentinel.py`、`core/marks.py`、`main.py`、`app_controllers.py`、
> `widgets/result_table.py`。

## 一、目标与非目标

**目标**

- 对监视目录做增量新歌检测（新增 / 变化），不重复提示已见文件；
- 复用状态库缓存判定（命中缓存零 ffmpeg），识别成本低；
- 新歌写入 `marks` 表统一待处理队列；提供 CLI 与 GUI 两种入口；
- 支持 dry-run：只扫描报告，不建目录、不写库、不写快照。

**非目标**

- 不自动扫描分析、不自动改文件状态/文件名/标签、不移动不删除；
- 不常驻系统服务；GUI 定时轮询仅在应用运行期间生效（5 分钟 QTimer）；
- 不新增数据库表/列（`SCHEMA_VERSION` 仍为 5，复用 `marks` 文本 kind）。

## 二、数据结构与接口

### `core/sentinel.py`（Qt-free）

| 类型 / 常量 | 说明 |
|---|---|
| `SNAPSHOT_NAME = "sentinel_snapshot.json"` | 快照文件名，位于 `<曲库根>/.soniccheck/` |
| `SNAPSHOT_VERSION = 1` | 快照格式版本 |
| `DEFAULT_ANALYZE_SECONDS = 30` | 缓存判定用默认分析时长（与 GUI 默认一致） |
| `SentinelConfig(watch_dirs, library_root="", analyze_seconds=30)` | 配置数据类 |
| `SentinelEntry(filepath, rel_path, filename, size, mtime, quick_hash, cached, change)` | 单条新歌；`change` 为 `new` / `changed` |
| `SentinelReport(new_songs, scanned, skipped_outside, skipped_dirs, enqueued, dry_run, snapshot_path)` | 报告；`new_count / changed_count / cache_hits` 属性 + `summary()` |

| 函数 | 作用 |
|---|---|
| `snapshot_path(root) -> Path` | `<root>/.soniccheck/sentinel_snapshot.json` |
| `run_sentinel(watch_dirs, library_root="", db=None, dry_run=False, analyze_seconds=30) -> SentinelReport` | 扫描、比对、命中缓存判定、非 dry-run 写 marks 与快照 |

### 快照格式

```json
{
  "version": 1,
  "seen": {
    "downloads/song.flac": {"size": 12345, "mtime": 1766300000.123456, "quick_hash": "..."}
  }
}
```

- 写入走临时文件 + `os.replace` 原子替换；
- 首次运行无快照时，用 `db.list_tracks()` 的结果作为已见基线（`quick_hash` 留空），
  避免把整库已有曲目误报成新歌；
- 监视目录中落在曲库根之外的路径计入 `skipped_outside`，不写快照、不入队。

## 三、数据流

```
GUI「整理 ▾ → 新歌哨兵：立即检查」/ 5 分钟 QTimer
  或 CLI: python main.py --sentinel <目录> [--sentinel-dry-run]
  → find_audio_files(watch_dirs)
  → to_rel(library_root, fp)（根外跳过）
  → 对比快照 seen[rel_path]（size + mtime，mtime 变则 quick_hash 二次确认）
        ├─ 无记录 → new；记录不同 → changed
        └─ 一致（含仅 mtime 变但 quick_hash 一致）→ 更新快照时间项，跳过
  → incremental.decide(fp, db.get_track(rel), ENGINE_VERSION, analyze_seconds)
        → cached = (decision == DECISION_REUSE)（命中不跑 ffmpeg）
  → SentinelReport.summary()
  → 非 dry-run：db.upsert_mark(rel, KIND_NEW_SONG, SEV_LOW, ...) + 原子写快照
  → GUI：日志摘要；有新歌则刷新标记列
```

## 四、入口

| 入口 | 行为 |
|---|---|
| CLI `--sentinel <目录>` | 以该目录为曲库根与监视目录运行；非 dry-run 写 marks 与快照，打印摘要 |
| CLI `--sentinel <目录> --sentinel-dry-run` | 只扫描打印；不创建 `.soniccheck/`、不写库不写快照 |
| GUI「整理 ▾ → 新歌哨兵：立即检查」 | 对当前曲库目录立即运行，日志摘要；有新歌刷新结果表标记 |
| GUI「整理 ▾ → 新歌哨兵：定时轮询开关（5 分钟）」 | 启停 `QTimer`，超时调用 `_sentinel_tick()` 执行检查 |

CLI 入口在 `main.py` 的 `cli_modes` 中登记，与 `--scan` / 其他模式互斥。

## 五、关键决策与约束

- **只读音频**：整个流程只做 `find_audio_files` / `os.stat` / `quick_hash` / 缓存判定，
  不打开写句柄、不改 mtime；`tests/test_sentinel.py` 断言音频字节与 mtime 零变化；
- **缓存口径复用**：直接调用 `core.incremental.decide`，与扫描链共享
  `ENGINE_VERSION` / `analyze_seconds` 缓存键口径；
- **标记类型复用**：`marks.kind` 是文本列，新增 `KIND_NEW_SONG = "new_song"`
  （标签「新歌」，severity low），不升 schema；
- **prune 保护**：`LibraryDB.prune_marks()` 只清「`tracks` 里没有且磁盘上也不存在」
  的标记，因此未扫描入库的新歌标记不会被扫描收尾误删；
- **变化判定**：size 不同→变化；size 相同 mtime 相同→未变；仅 mtime 不同时
  比较 `quick_hash`，一致则视为未变（下载器/同步工具改 mtime 不误报）。

## 六、边界与失败模式

| 情况 | 行为 |
|---|---|
| 无快照且无库 | 首次运行所有文件都算新歌（无法判断已见基线） |
| 曲库根为空且无 watch_dirs | `run_sentinel` 抛 `ValueError("缺少曲库根目录")` |
| 文件在曲库根之外 | 计入 `skipped_outside`，只提示数量，不入队不写快照 |
| 状态库不可用 | `db=None` 时仍可扫描并写快照，但 `cached=False` 且不入队 marks |
| 快照损坏 | 当作无快照，退回状态库基线（不抛错） |
| dry-run | 无任何写副作用（不建 `.soniccheck` / 不写 marks / 不写快照） |
| 文件删除 | 快照保留历史 `seen`（当前只做新增/变化检测，不做删除提示） |
| 标记已人工处理 | 重新检测同一文件不会重复变「新歌」（已更新快照 + 去重 key） |

## 七、改动指引

| 我要改… | 先看 / 注意 |
|---|---|
| 改监视配置语义 | `SentinelConfig` / `run_sentinel` 的 `watch_dirs` 与 `library_root` 解析 |
| 改检测判据 | `_same_as_prev` 与 mtime 容差（`MTIME_TOL=1e-6`） |
| 改队列写入 | `run_sentinel` 中 `db.upsert_mark` 调用与 `KIND_NEW_SONG` |
| 改轮询周期 | `app_controllers.FileOpsController.__init__` 的 `_sentinel_timer` 间隔 |
| 新增 CLI 选项 | `main.py` 的 `cli_modes` + `run_sentinel_cli` + 测试第 7 节 |

## 八、验证方式

```bash
& 'C:/Program Files/Python311/python.exe' tests/test_sentinel.py    # 20 项
& 'C:/Program Files/Python311/python.exe' tests/test_marks.py       # 32 项（含 prune 保护）
& 'C:/Program Files/Python311/python.exe' tests/run_all.py          # 27 套件全绿
& 'C:/Program Files/Python311/python.exe' dev/audit_slots_dynamic.py
```