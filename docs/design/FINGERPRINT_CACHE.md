# 声纹指纹：采集、缓存与分片比对（批 1c）

> 一句话：指纹采集一次落库复用，比对移出主线程，倒排分片把万首库的内存峰值
> 从约 300MB 降到约 110MB。
> 代码位置：`core/fingerprint.py`、`core/deduper.find_duplicate_groups`、
> `app_controllers._FingerprintWorker` / `_MatchWorker`。

## 一、目标与非目标

**目标**

- 解决 v2.0.2 遗留缺陷：**比对在主线程执行**（万首库卡死 UI）与**大库内存约 300MB**；
- 指纹采集一次、多次复用（去重、待处理队列都不用重跑 ffmpeg）；
- 比对口径不变（宁漏勿错，阈值不动）。

**非目标**

- 不改比对阈值（`SHARED_WORD_MIN` / `MATCH_DISTANCE` 等口径锁定，有回归用例）；
- 不做指纹的跨曲库共享。

## 二、指纹采集

`core/fingerprint.fingerprint_file(path, cancel_check)`：

```
ffmpeg -i <file> -f chromaprint -fp_format raw -
```

- **全长采集**（不截断）：滑移比对才能覆盖 live 前奏差异；
- 输出 uint32 小端字流，密度约 **0.125 秒/字**（240s ≈ 1917 字 ≈ 7.7KB）；
- 超时按文件大小缩放（约 30 倍速，下限 120s）；
- 取消：`cancel_check()` 为真时 kill 子进程；失败一律返回 `b''`（按无指纹降级）；
- **读完管道再判返回码**——进程已退出但管道可能仍有未读数据，否则退出竞态会
  静默截断指纹尾部（召回率随机下降）。

## 三、比对口径（**锁定，勿动**）

| 常量 | 值 | 含义 |
|---|---|---|
| `SHARED_WORD_MIN` | 8 | 候选门槛：两文件共享的**不同字**数下限 |
| `MATCH_DISTANCE` | 0.30 | 归一化汉明距离 ≤ 此值判「同一录音」 |
| `WORD_COMMON_CAP` | 50 | 单字出现在超过此数量文件 → 非信息字，剔除 |
| `SECONDS_PER_WORD` | 0.125 | 指纹密度，滑移范围据此换算 |
| `SLIDE_MARGIN_WORDS` | 64 | 滑移余量（约 8s，覆盖 live 前奏/结尾差异） |
| `FINGERPRINT_VERSION` | 1 | 采集口径版本，缓存失效判据 |

### 两阶段

1. **候选生成** `candidate_pairs(fingerprints, shards=8)`：
   全字倒排 + 整体排序找同字组（比 dict 倒排省内存）。
   - 短指纹（< 64 字 / 256 字节）不参与；
   - 超高频字（静音类）按 `WORD_COMMON_CAP` 剔除；
   - 语义是「共享**不同字**数」：静音等重复字在两首不同歌里也同形，
     按出现次数累计会误当共享证据。

2. **精算** `pair_distance(fp_a, fp_b, dur_a, dur_b)`：
   按时长差动态滑移，取最小归一化汉明距离；重叠 < 64 字视为不可信（返回 1.0）；
   命中（< 0.05）提前退出。

`fingerprint_matches(fingerprints, durations, progress_cb, cancel_check)`
串起两阶段，返回 `{path: {other: 相似度}}`（相似度 = 1 − 距离）。

## 四、分片降内存（批 1c 核心）

**问题**：原实现把**所有**指纹拼成一个大数组 + `argsort`，
万首库峰值约 `words(4N) + owner(4N) + order(8N)` ≈ **300MB**。

**做法**：按 `word % shards` 把字空间切开，逐片拼接排序：

```python
for s in range(shards):
    for i, p in enumerate(paths):
        w = words_of(fingerprints[p])      # frombuffer：零拷贝视图
        mask = (w % shards) == s
        ...                                # 只把属于本片的字拼进来
    order = np.argsort(all_words, kind='stable')
    ...                                    # 同字组 → pair_count 累加
```

**正确性**：同一个字必落同一分片 → 同字组完整 → **候选对不会漏**；
`pair_count` 跨片累加 → 共享字数统计不变。
**收益**：峰值内存降为约 **1/shards**（8 分片：~300MB → ~110MB）。

**测试**：`tests/test_fingerprint_cache.py` 断言 shards=2/3/8/16 的结果与
shards=1 **完全一致**，且共享字门槛、短指纹排除口径不变。

## 五、指纹缓存

`tracks` 表四列（见 [DATA_MODEL.md](DATA_MODEL.md)）：

| 列 | 作用 |
|---|---|
| `fingerprint` | BLOB，原始指纹 |
| `fp_size` / `fp_mtime` | 指纹对应**哪个文件版本**（独立记录，不复用 `tracks.mtime`） |
| `fp_version` | 采集口径版本 |

**为什么单独记 size/mtime**：`tracks.mtime` 会被 `touch_track()` 刷新
（哈希二次确认命中时），不能当指纹的版本判据。

复用判据（`_FingerprintWorker._cached`）：size 相等、mtime 差 < `1e-6`、
`fp_version` 相等 → 命中，**零 ffmpeg**。

**实测**：同一曲库第二次采集，ffmpeg 调用 **0 次**。

## 六、接线与线程

```
on_dedupe（启用声纹）
  → _FingerprintWorker(paths, cancel, db_path, root)     # 后台
      · 自己开只读 SQLite 连接（连接不跨线程）
      · 命中缓存 → 直接用；未命中 → fingerprint_file
      · 新指纹**不在后台写库**，随 done 信号返回（fps, fresh）
  → _on_fp_done（主线程）
      · 把 fresh 指纹 set_fingerprint 落盘
      · _start_match(fps)
  → _MatchWorker(fps, durations, cancel)                 # 后台，带进度与取消
  → _on_match_done(matches)（主线程）
      → _run_dedupe(None, fp_matches=matches)
          → find_duplicate_groups(items, fp_matches=...)  # 不再重复比对
```

`core/deduper.find_duplicate_groups(items, fingerprints=None, fp_matches=None)`：
传入 `fp_matches` 时**不再调用** `fingerprint_matches`——比对已在后台算完。

**为什么 worker 不写库**：两个连接在后台线程抢写会撞锁；写库一律回主线程。

## 七、边界与失败模式

| 情况 | 行为 |
|---|---|
| ffmpeg 无 chromaprint muxer | 采集返回空 → 按无指纹降级（`tests/test_fingerprint.py` 会跳过） |
| 采集失败 / 文件损坏 | 返回 `b''`，该文件不参与声纹路（其余两路照常） |
| 退化指纹（几乎全是同一个字，如合成静态音） | 不同字数 < 门槛 → **正确拒绝**（不是 bug） |
| 用户取消 | 置 Event；worker 在边界退出，主线程提示「未执行去重」 |
| 内存仍紧张 | 调大 `shards`（代价是每片要扫一遍全部指纹，时间换内存） |

## 八、改动指引

| 我要改… | 注意 |
|---|---|
| 比对阈值 | **不要动**（有回归用例锁定）；真要改须同步 `tests/test_fingerprint.py` |
| 采集口径（muxer / 参数） | 递增 `FINGERPRINT_VERSION`（否则旧缓存冒充新口径） |
| 分片数 | `candidate_pairs(shards=...)`；改完必须验证与 `shards=1` 结果一致 |
| 缓存判据 | `_FingerprintWorker._cached`；注意 mtime 精度 `1e-6` |
| 新增后台 worker | 参考 `_MatchWorker`：信号回主线程、协作式取消、进度对话框 |

## 九、验证方式

```bash
python tests/test_fingerprint.py          # 17 项：采集/距离/候选/完整比对（需 ffmpeg）
python tests/test_fingerprint_cache.py    # 15 项：分片一致性、缓存读写、fp_matches
```

端到端：扫描后连续跑两次「去重清除（启用声纹）」，第二次应显示
「缓存命中 N 首」且 ffmpeg 采集 0 次。

## 十、相关

- 遗留缺陷来源：`project-memory/tasks/current.md`（v2.0.2 审查批「未修记录在案」）
- 去重三路设计见 `core/deduper.py` 文件头注释
