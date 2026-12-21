# 任务书：批 3 —— 传输清单导出与目标介质校验

> 状态：**已提交（2026-12-21）**｜预计规模：M（core 层 S + UI 接线 M）
> 依赖：批 0（状态库）✅、批 1（标记）✅
> 相关设计：[DATA_MODEL](../../design/DATA_MODEL.md)、[STATE_LIBRARY](../../design/STATE_LIBRARY.md)、[TRANSFER](../../design/TRANSFER.md)
> 实施结果见文末「八、实施结果」

## 一、背景与目标

### 背景

用户的核心场景是「**传输到其他保存介质前整理**」。批 0~2 解决了「整理」
（鉴定、标记、去重、变更记录），但**传输这一公里没有闭环**：

- 整理完不知道该传哪些文件、传完不知道有没有传坏；
- 状态库（`.soniccheck/library.db`）随曲库走，但它是**程序内部格式**，
  不能当成给用户看的清单，也不能在目标介质上独立校验；
- 目前没有任何手段发现「传输过程中文件损坏 / 漏传 / 传错版本」。

### 目标

1. **导出传输清单（manifest）**：整理完成后，一键生成自包含清单
   （相对路径 / 大小 / 内容 hash / 判定 / 评分 / 格式 / 标记状态）；
2. **目标介质校验**：清单随介质走，到目标位置后逐文件比对，
   报告「缺失 / 多余 / 大小不符 / hash 不符」；
3. 校验**不依赖源曲库**（只带介质 + 清单也能验）。

### 做完之后用户能干什么

```
整理曲库 → 导出清单 → 拷贝到移动硬盘 → 在硬盘上点「校验」
       → 看到「全部一致（1234 个文件，12.3 GB）」或「3 个文件不一致」
```

## 二、范围

### 做

- `core/manifest.py`：清单生成 / 读写（含内容 hash 计算）
- `core/verifier.py`：目标目录校验 + 报告
- `tracks` 表加内容 hash 列（`SCHEMA_VERSION` 4 → 5）
- UI：两个入口（「导出传输清单」「校验传输结果」）+ 校验报告展示
- CLI：`--export-manifest` / `--verify`（可选，便于脚本化）
- 测试：`tests/test_manifest.py`、`tests/test_verifier.py`

### 明确不做

- **不做传输本身**（不集成拷贝功能）——用户用自己的方式拷（资源管理器 / robocopy）；
- 不做增量清单（每次导出全量；清单本身很小）；
- 不做清单签名 / 防篡改（清单是自用工具，不是安全凭证）；
- 不做跨版本清单兼容（清单带 `format_version`，版本不符明确报错，不猜）；
- 不做网络校验（只做本地文件系统比对）。

## 三、设计要点

### 清单格式

**自包含 JSON**（必须能在没有源曲库、没有状态库的环境下使用）：

```json
{
  "format_version": 1,
  "generated_at": "2026-12-21 10:30:00",
  "tool_version": "2.1.0",
  "root_name": "Music",
  "file_count": 1234,
  "total_bytes": 13209317376,
  "files": [
    {
      "path": "周杰伦/范特西/01 爱在西元前.flac",
      "size": 31457280,
      "hash": "blake2b:3f2a…",
      "verdict": "true",
      "score": 88.0,
      "format": "FLAC",
      "sample_rate": 44100,
      "bit_depth": 16,
      "marks": []
    }
  ]
}
```

要点：

- `path` **必须相对**（POSIX 分隔符）——目标介质挂到别的盘符 / 别的机器仍有效；
- `hash` 带算法前缀（`blake2b:`），换算法时不误判；
- `verdict` / `score` / `marks` 是**整理结果快照**，让清单同时是一份「这批是什么」的凭证；
- 同时导出 CSV（方便 Excel 看），但**校验只用 JSON**。

### 内容 hash

- 用 **blake2b**（标准库 `hashlib`，比 sha256 快，足够做完整性校验）；
- **全文件 hash**（不是批 0 的前 1MB `quick_hash`）——校验必须覆盖全部字节；
- 耗时：100GB 曲库、SSD 顺序读约 500MB/s → 约 200s。**必须后台线程 + 进度 + 可取消**；
- 缓存：`tracks.content_hash` + `hash_size` + `hash_mtime`（与指纹同理，
  **独立记 size/mtime**，因为 `tracks.mtime` 会被 `touch_track` 刷新）；
- 导出时优先用缓存，未命中才现算并回写。

### 校验流程

```
读清单（format_version 不符 → 明确报错）
  → 枚举目标目录（排除 .soniccheck / _待清除 / *_安全输出）
  → 逐文件比对：
       清单有、目标无           → 缺失
       目标有、清单无           → 多余（仅提示，不算错误）
       大小不符                 → 大小不符（不必再算 hash）
       大小相符 → 算 hash 比对  → 一致 / hash 不符
  → 报告（统计 + 明细）+ 可导出报告文件
```

**不做的事**：校验**绝不修改、绝不删除**目标目录里的任何文件（只读）。

### 与现有能力的关系

| 现有 | 批 3 怎么用 |
|---|---|
| `tracks` 表（判定 / 评分 / 格式） | 清单的数据源 |
| `core/incremental` 的缓存判定思路 | hash 缓存复用同一套 size+mtime 判据 |
| `core/journal` | 导出 / 校验**不写 journal**（它们不改文件） |
| 标记（`marks` 表） | 清单里带标记快照，让「这批有什么问题」跟着介质走 |

## 四、分步实施（每步独立可提交）

### 步骤 1：core 层 —— hash 缓存与清单生成

- `library_db.py`：`SCHEMA_VERSION` → 5；`_SCHEMA` 的 `tracks` 加
  `content_hash` / `hash_size` / `hash_mtime` / `hash_algo`；`_migrate` 加
  `from_version < 5` 分支（`ALTER TABLE ADD COLUMN`，幂等）；
  新增 `get_content_hash(rel)` / `set_content_hash(rel, hash, size, mtime, algo)`；
- `core/manifest.py`：
  - `file_hash(path, cancel_check=None) -> str`（`blake2b:` 前缀）
  - `build_manifest(db, root, progress_cb=None, cancel_check=None) -> dict`
  - `write_manifest(manifest, out_path) -> str`（**撞名不覆盖**，返回实际路径）
  - `read_manifest(path) -> dict`（校验 `format_version`）
- 测试：`tests/test_manifest.py`（hash 正确性、清单结构、撞名不覆盖、
  版本不符报错、缓存复用）
- **验收**：`python tests/run_all.py` 全绿；`tests/test_manifest.py` 覆盖
  「同内容同 hash / 改一字节 hash 变 / 清单可被 `read_manifest` 读回」。

### 步骤 2：core 层 —— 校验器

- `core/verifier.py`：
  - `verify(manifest, target_root, progress_cb=None, cancel_check=None) -> dict`
    返回 `{ok, missing, extra, size_mismatch, hash_mismatch, checked, total_bytes}`
  - `format_report(result) -> str`（人类可读）
- 测试：`tests/test_verifier.py`：
  - 全部一致 → `ok=True`
  - 删一个文件 → `missing` 有它
  - 改一个字节（同大小）→ `hash_mismatch`
  - 改大小 → `size_mismatch`
  - 加一个文件 → `extra`
  - **校验前后目标目录文件零变化**（断言文件内容与 mtime 未变）
- **验收**：`python tests/run_all.py` 全绿。

### 步骤 3：UI 接线

- `app_controllers.py`：
  - `on_export_manifest()`：范围选择（全部 / 仅无标记 / 仅选中）→ 预算无关，
    但**要提示耗时**（"将计算 N 个文件的完整 hash，预计约 X 秒"）→ 后台
    `_ManifestWorker` → 完成后写文件（默认 `<曲库根>/.soniccheck/manifest.json`，
    可另存）→ 日志给出实际路径
  - `on_verify()`：选清单文件 + 选目标目录 → 后台 `_VerifyWorker` → 报告对话框
    （统计 + 明细 + 「导出报告」）
- `widgets/result_table.py`：第二排加「传输清单 ▾」下拉（导出清单 / 校验传输结果），
  **注意按钮数量**——现在第二排已有 9 个控件，新增请用下拉菜单；
- `main_window.py`：信号接线 + 转发；
- `dev/audit_slots_dynamic.py`：登记两个新入口（**导出/校验不改文件，巡检安全**；
  但要 monkeypatch 文件选择对话框，避免往用户目录写测试清单）；
- `tests/test_slot_refs.py`：登记新增的 worker / signals 类。
- **验收**：`run_all.py` 全绿 + 动态巡检无异常 + 端到端冒烟
  （导出 → 拷贝到临时目录 → 校验通过 → 改一个字节 → 校验报不一致）。

### 步骤 4（可选）：CLI

- `main.py`：`--export-manifest <目录> [--out 路径]`、`--verify <目录> --manifest <路径>`；
- 与 GUI 同源（都走 `core/manifest.py` / `core/verifier.py`）；
- 退出码：`0` 一致 / `5` 有不一致 / `3` 无文件 / `4` 清单读取失败。
- **验收**：CLI 与 GUI 对同一目录给出相同结论。

## 五、验收标准（可机器验证）

```bash
# 1. 门禁
python tests/run_all.py                  # 全绿（当前 14 → 预计 16 套件）
python dev/audit_slots_dynamic.py        # 全部入口无异常

# 2. 端到端（脚本化）
python main.py --scan <测试目录> --fresh
python main.py --export-manifest <测试目录> --out manifest.json
python main.py --verify <拷贝目录> --manifest manifest.json   # 退出码 0
# 改动拷贝目录里任一文件的一个字节 → 退出码 5，报告列出该文件

# 3. 不变量（必须有测试断言）
#    - 校验前后目标目录文件零变化（只读）
#    - 清单写出撞名不覆盖已有文件
#    - format_version 不符时明确报错，不猜
```

## 六、风险与回退

| 风险 | 缓解 |
|---|---|
| 全量 hash 耗时长（100GB 约 200s） | 后台线程 + 进度 + 可取消；hash 缓存（size+mtime 命中即复用） |
| 清单与实际不一致（导出后文件又变了） | 清单带 `generated_at`；校验会如实报不一致（这是**期望行为**，不是 bug） |
| `SCHEMA_VERSION` 递增引入迁移风险 | 迁移只加列（`ALTER TABLE ADD COLUMN` 幂等）；补 v4→v5 迁移测试 |
| 目标介质是只读 / 不可访问 | 校验只读，出错只报告不崩 |
| 大库内存（清单本身） | 清单是文本；生成时**流式写**或至少不把全部 hash 结果留在内存（万首约几 MB，可接受） |
| 用户误以为校验会修文件 | 报告里明确写「校验只读，未修改任何文件」 |

**回退**：批 3 每步独立 commit；UI 层可单独回退（core 层留着无害）；
`SCHEMA_VERSION` 5 → 4 的降级会走「库比程序新 → 按坏库重建」路径
（数据可重算，但变更记录会丢）——**所以发版前不要推送 v5 库到生产曲库**。

## 七、依赖与前置

- 批 0 状态库 ✅（清单的数据源、hash 缓存的落点）
- 批 1 标记 ✅（清单带标记快照）
- **不需要** AI、不需要网络
- 需要：确认 v2.1 发版节奏（若批 3 进 v2.1，需在发版前完成；否则批 3 顺延 v2.2）


## 八、实施结果（2026-12-21）

### 改动清单

| 文件 | 做了什么 |
|---|---|
| `core/library_db.py` | SCHEMA_VERSION 4→5；tracks 加 content_hash/hash_size/hash_mtime/hash_algo；_migrate 加 from_version<5 分支；get/set_content_hash、list_content_hashes、list_tracks_detail |
| `core/manifest.py`（新） | file_hash（全文件 blake2b）/ load_snapshot / collect_manifest / build_manifest / write_manifest(+CSV) / read_manifest（版本不符明确报错）/ manifest_summary |
| `core/verifier.py`（新） | verify（只读）/ format_summary / format_report |
| `core/scanner.py` | `_excluded` → 公开 `is_excluded_dirname`（扫描与校验共用排除口径） |
| `core/fsutil.py` | `unique_path()`：撞名加 (n) 序号，绝不覆盖 |
| `widgets/result_table.py` | 第二排「传输清单 ▾」下拉（导出 / 校验），信号 manifest_clicked(str) |
| `app_controllers.py` | _ManifestWorker / _VerifyWorker 后台线程；on_export_manifest / on_verify / 范围选择 / 耗时提示 / 校验报告导出 |
| `main_window.py` | 信号接线 + on_manifest 转发 |
| `main.py` | CLI：--export-manifest / --verify（退出码 0/3/4/5）；--fresh 改为「只管读不管写」（重算结果照样落库） |
| `dev/audit_slots_dynamic.py` | 登记 2 个新入口 + mock QFileDialog.getOpenFileName |
| `tests/test_slot_refs.py` | 登记 4 个新类 |
| `tests/test_manifest.py`（新） | 27 项 |
| `tests/test_verifier.py`（新） | 20 项 |

### 验收结果

- `python tests/run_all.py` → **16 套件全绿**（原 14）；
- `python dev/audit_slots_dynamic.py` → **42 入口无异常**（原 40）；
- CLI 端到端：scan → export-manifest → verify 一致（rc=0）；改一字节 → rc=5
  且报告点名该文件；删文件 → rc=5；清单读不出来 → rc=4；重复导出撞名 →
  `manifest (1).json`（原文件未被覆盖）；
- GUI 端到端（offscreen）：范围选择 → 耗时确认 → 后台算 hash → 主线程回写
  hash 缓存 → 清单落盘 → 选清单 + 目标目录 → 后台校验 → 报告对话框 → 导出报告；
- 校验前后目标目录文件内容与 mtime **零变化**（有测试断言）。

### 实现取舍（登记为 DEC-014）

- 清单的文件集合 = 状态库里**已分析**的曲目（tracks 表），不是「曲库目录下
  所有文件」：清单要带判定 / 评分 / 格式 / 标记快照，数据源就是 tracks；未
  扫描的文件不进清单，校验时算「多余（仅提示）」。
- hash 缓存只写 tracks 里已有的行（不为 hash 单独建行，与声纹指纹同一套路）。
- 「多余」= 目标上有、清单里没有（封面 / 歌词等）→ 仅提示，不影响 ok 结论。
