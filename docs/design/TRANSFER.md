# 传输清单与介质校验（批 3）

> 一句话：整理完曲库 → 导出清单（JSON）→ 拷到目标介质 → 在介质上校验
> 「传没传坏」。清单自包含，校验不依赖源曲库。
> 代码位置：`core/manifest.py`（清单）、`core/verifier.py`（校验）。

## 一、为什么

批 0~2 解决了「整理」（鉴定 / 标记 / 去重 / 变更记录），但**传输这一公里没有
闭环**：整理完不知道该传哪些文件、传完不知道有没有传坏。状态库
（`.soniccheck/library.db`）随曲库走，但它是程序内部格式，不能当给用户看的
清单，也不能在目标介质上独立校验。

## 二、清单格式

自包含 JSON（没有源曲库、没有状态库也能用）：

```json
{
  "format_version": 1,
  "generated_at": "2026-12-21 10:30:00",
  "tool_version": "2.0.2",
  "root_name": "Music",
  "file_count": 1234,
  "total_bytes": 13209317376,
  "files": [
    {"path": "周杰伦/范特西/01 爱在西元前.flac", "size": 31457280,
     "hash": "blake2b:3f2a…", "verdict": "true", "score": 88.0,
     "format": "FLAC", "sample_rate": 44100, "bit_depth": 16, "marks": []}
  ]
}
```

要点：

- `path` **相对**、POSIX 分隔符 → 换盘符 / 换机器仍有效；
- `hash` 带算法前缀 → 换算法时不误判；
- `format_version` 不符 → **明确报错，不猜**（`ManifestError`）；
- `verdict` ∈ `true` / `fake` / `insufficient`；`marks` 是标记快照
  （kind / severity / reason / status），让「这批有什么问题」跟着介质走；
- 另出 CSV 副本（Excel 看），**校验只用 JSON**；
- 写出**绝不覆盖**已有文件（撞名加 `(n)` 序号），调用方以返回路径为准。

## 三、hash

- blake2b（标准库），**全文件**——批 0 的前 1MB `quick_hash` 只做二次确认用，
  校验必须覆盖全部字节；
- 缓存：`tracks.content_hash + hash_size + hash_mtime + hash_algo`
  （独立记 size/mtime：`tracks.mtime` 会被 `touch_track()` 刷新，不可用）；
- 命中判据 = size 一致 + mtime 一致（容差 1e-6）+ 算法一致；
- 耗时：100GB 曲库 SSD 顺序读约 200s → **必须后台线程 + 进度 + 可取消**。

## 四、线程纪律

后台线程**不写库**（写库只在主线程，与批 1c 声纹同一套路）：
主线程 `load_snapshot()` 读库 → 快照交给 worker 纯计算
（`collect_manifest()`）→ 主线程回写 hash 缓存（`set_content_hash`）→
主线程写清单文件。

## 五、校验

读清单 → 枚举目标目录（排除 `.soniccheck` / `_待清除` / `*_安全输出`）→
逐文件比对：

| 情况 | 判定 |
|---|---|
| 清单有、目标无 | 缺失 |
| 目标有、清单无 | 多余（**仅提示**，不算错误） |
| 大小不符 | 大小不符（不再算 hash） |
| 大小相符、hash 不符 | hash 不符 |

`ok` 只看缺失 / 大小不符 / hash 不符。**校验绝不修改、绝不删除目标目录里的
任何文件**（只读），报告里明确写「本次校验只读，未修改目标目录里的任何文件」。

## 六、入口

| 入口 | 位置 |
|---|---|
| GUI「传输清单 ▾ → 导出传输清单…」 | `app_controllers.py: on_export_manifest()` |
| GUI「传输清单 ▾ → 校验传输结果…」 | `app_controllers.py: on_verify()` |
| CLI `--export-manifest <目录> [--out 路径]` | `main.py: run_export_manifest()` |
| CLI `--verify <目录> --manifest <路径>` | `main.py: run_verify()` |

CLI 退出码：0 一致 / 3 没有可导出的文件 / 4 清单读不出来 / 5 存在不一致。

## 七、边界

- **不做传输本身**：用户自己拷（资源管理器 / robocopy）；
- 不做增量清单、不做清单签名、不做网络校验；
- 清单的文件集合 = 状态库里**已分析**的曲目（tracks 表）；未扫描的文件不进
  清单，校验时算「多余（仅提示）」（DEC-014）；
- `SCHEMA_VERSION` 5 的库**发版前不要推到生产曲库**——降级会走「库比程序新 →
  按坏库重建」，变更记录会丢。
