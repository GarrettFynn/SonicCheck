# DRM 合规识别包（v2.2.0 D）

> 一句话：**只鉴定、不解锁**——识别受 DRM 保护的音频文件（`.m4p` / MP4 采样项
> `enca`/`drms`/`drmi` 或 `sinf` box），标为「DRM 保护」、写高危标记，并在报告中给出
> 合规获取渠道提示；不进入音质分析/评分，不含任何解密或绕过路径。
> 代码位置：`core/drm.py`、`core/scanner.py`、`core/marks.py`、`models/result_item.py`、
> `widgets/result_model.py`、`core/csv_exporter.py`、`core/html_report.py`、
> `app_controllers.py`、`main.py`。

## 一、目标与非目标

**目标**

- 扫描/CLI 枚举时识别受 DRM 保护文件，不把它们交给 ffmpeg/analyzer 误判为失败或假无损；
- 结果表状态显示「DRM 保护」，详情给出原因与建议获取渠道；
- `marks` 生成 `KIND_DRM`（high，「DRM 保护」）；CSV/HTML 报告增加提示位；
- 检测防御式读取：损坏文件、非 MP4 不抛错、不阻塞扫描其余文件。

**非目标**

- **不提供任何解密、解密密钥获取、格式绕过或移除 DRM 的功能/代码路径**；
- 不修改受保护文件，不自动下载替代文件；
- 不参与评分、不产生综合分、不计入失败数；
- 不触碰判定口径（`core/analyzer.py` 未改，`ENGINE_VERSION=1`）与 schema（仍为 5）。

## 二、模块与接口

### 1. `core/drm.py`（Qt-free）

| 常量 / 类型 | 说明 |
|---|---|
| `DRM_EXTS = {'.m4p'}` | 扩展名直接判定的受保护音频后缀 |
| `_INSPECT_EXTS = {'.m4p', '.m4a', '.mp4', '.m4b', '.m4v'}` | 需要检查 MP4 box 的后缀 |
| `DRM_CHANNEL_HINT` / `channel_hint()` | 合规获取渠道文案（仅提示，本软件不解锁/不绕过 DRM） |
| `DrmInfo(is_drm, reason, ext)` | 检测结果 |

| 函数 | 作用 |
|---|---|
| `inspect_drm(path) -> DrmInfo` | `.m4p` 直接判定；其他读 ISO-BMFF box 链，命中加密采样项/`sinf` 返回 DRM |
| `is_drm_file(path) -> bool` | 便捷布尔包装 |
| `item_is_drm(item) -> bool` | 判断 `ResultItem` 是否 DRM 状态 |

**检测逻辑**

1. 扩展名 `.m4p` → 直接 `is_drm=True`，原因「.m4p 扩展名（受保护音频）」；
2. 其余 MP4 家族后缀解析 ISO-BMFF box：沿 `moov → trak → mdia → minf → stbl`
   递归，解析 `stsd`（version/flags + entry_count + sample entries）；
3. 采样项类型为 `enca` / `drms` / `drmi`，或采样项 payload 内存在结构合法的 `sinf`
   box → `is_drm=True`，原因写明命中项；
4. 读取全程边界检查、异常吞掉返回未检出（不抛错）。

**合规获取渠道文案**：iTunes Store 购买无 DRM 的 ALAC 买断音频（用官方客户端/授权设备播放）；
或国内数字音乐平台购买数字专辑，下载平台提供的 FLAC 无损文件。文案明确标注
「仅提示，本软件不解锁/不绕过 DRM」。

### 2. 扫描与模型接线

- `core/scanner.py`：`ENUM_EXTS = AUDIO_EXTS | DRM_EXTS`，`find_audio_files` 纳入 `.m4p`；
  `core/analyzer.AUDIO_EXTS` 不改；
- `models/result_item.py`：新增 `STATUS_DRM = "drm"`；
- `widgets/result_model.py`：`StatusKind.DRM`、状态文本「DRM 保护」、颜色
  `COLOR_DRM=#D7BA7D`、`kind_of` 映射、状态 tooltip 显示原因 + 渠道提示；
- `app_controllers.ScanController._on_files_enumerated`：枚举后先逐文件 `inspect_drm`
  分区——DRM 文件直接构造 `ResultItem(status=STATUS_DRM, error_message=reason,
  detail={drm_reason, drm_hint, meta})` 进结果表与内存列表，不交给 `scan_manager`；
  仅当普通可分析文件为空时，直接走 `on_scan_finished(False)`；日志拆分 DRM 数与失败数；
  `on_show_detail` 对 DRM 行用信息对话框展示原因 + 渠道提示。

### 3. 标记与报告

- `core/marks.py`：`KIND_DRM = "drm_protected"`（标签「DRM 保护」）；
  `build_marks` 开头对 `STATUS_DRM` 行生成 `Mark(kind=KIND_DRM, severity=high,
  reason=..., suggestion=channel_hint())`，不进入 done/评分分支；
  `refresh_marks` 基于当前结果同步生成；`prune_marks` 保留磁盘仍存在的 DRM 标记；
- `core/csv_exporter.py`：`CSV_COLUMNS` 末尾新增 `DRM/建议获取渠道`；DRM 行仅填
  文件名/格式/编码=`DRM`/完整路径/该列（`DRM 保护：<原因>；<渠道文案>`），评分等留空；
- `core/html_report.py`：汇总卡新增「DRM 保护」数量（`err` 扣掉 DRM）；明细表显示
  「DRM 保护」；新增「DRM 保护 / 建议获取渠道」章节（列出文件+原因+渠道文案；
  无 DRM 也保留提示位）；DRM 行不加 `err-row`；
- `main.py:run_cli`：枚举后分区 `files` / `drm_entries`，打印 DRM 清单与渠道提示；
  仅 DRM 目录退出码 0（不误报空目录 3 / 失败 4）；导出前将 DRM 条目以
  `_Shim(status=STATUS_DRM, ...)` 追加进报告导出项。

## 三、数据流

```
find_audio_files(root)（含 .m4p）
  → inspect_drm(fp) 分区
      ├─ DRM → ResultItem(STATUS_DRM) → 结果表/内存结果 → 不调 analyzer/ffmpeg
      │        → build_marks → KIND_DRM high（建议渠道）→ sync_marks 落库
      │        → CSV / HTML 报告 DRM 提示位
      └─ 普通音频 → ScanManager 原扫描链（缓存 / analyze_file）不变
```

## 四、关键决策与约束

- **DEC-012 / DEC-017**：DRM 检测挂入统一标记体系，只鉴定 + 标记 + 合规渠道提示；
- **零解密**：新模块只有只读 box 解析与文案，不存在解密/密钥/绕过接口；
- **只读**：检测只读文件字节，不修改/移动/删除音频；
- **不升 schema**：`KIND_DRM` 写入既有 `marks.kind` 文本列；
- **判定口径零改动**：`core/analyzer.py` 未触碰，`ENGINE_VERSION == 1`。

## 五、边界与失败模式

| 情况 | 行为 |
|---|---|
| `.m4p` 扩展名，内容不是 MP4 | 仍判 DRM（扩展名事实），只读不改 |
| `.m4a`/`.mp4` 加密采样项 `enca`/`drms`/`drmi` | 判 DRM，原因写采样项类型 |
| 明文 `mp4a`、无 `sinf` | 不判 DRM，正常进入扫描分析 |
| 损坏/截断/非 MP4 的 `.m4a` | 防御式返回未检出，不抛错 |
| 目录只有 DRM 文件 | 扫描正常结束、日志显示 DRM 数量；CLI 退出码 0 并导出提示行 |
| 同目录普通音频 + DRM | 普通音频照常分析评分，DRM 单独计数与标记 |
| 文件被删除 | `prune_marks` 在磁盘文件不存在后才清理对应标记 |
| DRM 行评分/导出 | 不参与评分；CSV/HTML 输出提示行但评分列留空 |

## 六、改动指引

| 我要改… | 先看 / 注意 |
|---|---|
| 扩展检测采样项类型 | `core/drm.py:_scan_stsd` / `_contains_sinf_box` + 构造最小 box 测试 |
| 改合规渠道文案 | `DRM_CHANNEL_HINT` / `channel_hint()`（必须保留「不解锁」声明） |
| 改报告列/章节 | `core/csv_exporter.py` / `core/html_report.py` + `tests/test_drm.py` 第 4 节 |
| 改扫描分区 | `app_controllers.ScanController._on_files_enumerated` / `on_scan_finished` |
| 改 CLI 行为 | `main.py:run_cli` 的 `drm_entries` 与 `_Shim` |

## 七、验证方式

```bash
& 'C:/Program Files/Python311/python.exe' tests/test_drm.py      # 18 项
& 'C:/Program Files/Python311/python.exe' tests/test_v22_ui.py   # 22 项（含 DRM 扫描接线）
& 'C:/Program Files/Python311/python.exe' tests/run_all.py       # 27 套件全绿
& 'C:/Program Files/Python311/python.exe' dev/audit_slots_dynamic.py
```