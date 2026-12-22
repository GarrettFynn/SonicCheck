# 统一标记与待处理队列（批 1a / 1b；v2.2.0 扩展至六类）

> 一句话：把「重复 / 假无损 / 疑似升频 / 评分偏低 / 新歌 / DRM 保护」统一成标记，人工决定落库，
> **标记 ≠ 删除**——文件只有经人工确认才移入隔离区。
> 代码位置：`core/marks.py`、`core/deduper.build_quarantine_plan`、`core/sentinel.py`、`core/drm.py`、
> `widgets/marks_dialog.py`、`widgets/result_model.py`、`app_controllers.py`。

## 一、目标与非目标

**目标**

- 六类问题统一进一个「待处理队列」，用户不必在多个功能间来回找；
- **决策记忆**：人工判过「保留 / 忽略」的条目，重新扫描不再提示；
- 处置动作安全：移入隔离区可还原、可撤销，不真删；
- 标记列在结果表里一眼可见，可筛选、可排序。

**非目标**

- 不改判定口径、不改评分（标记只是提示，DEC-001）；
- 不做自动删除（哪怕 AI 建议删）；
- 不做跨曲库的标记合并。

## 二、六类标记

| kind | 中文 | 严重度 | 触发条件 |
|---|---|---|---|
| `fake_lossless` | 假无损 | high | `item.is_fake` |
| `upscale` | 疑似升频 | medium | `detail.upscale_hint` 非空 |
| `low_score` | 评分偏低 | low / medium | 评分 < 阈值（远低于阈值时升为 medium） |
| `duplicate` | 重复 | high | 去重分组里的**非保留项** |
| `new_song` | 新歌 | low | 新歌哨兵发现新增/变化文件（v2.2.0 B） |
| `drm_protected` | DRM 保护 | high | 扫描状态为 `STATUS_DRM`（`.m4p` / `enca`/`sinf`，v2.2.0 D） |

生成规则（`core/marks.build_marks`）：

- **DRM 分支最优先**：`status == STATUS_DRM` 的行直接生成 `drm_protected`（reason 为
  检测原因，suggestion 为合规获取渠道文案），**不进入** done/评分分支；
- **同一问题不报两次**：已判假无损的行**不再**叠加低分标记（`continue`）；
- **数据不足不标低分**：`detail.insufficient`（静音/过短）的行评分无意义，跳过；
- 低分阈值来自 QSettings `settings/low_score_threshold`（默认 `DEFAULT_LOW_SCORE = 60`）；
  阈值 −15 以下算「远低于」，严重度升为 medium；
- 重复标记的 `reason` 带保留项文件名与声纹来源（如「与『a.flac』重复（声纹相似 93%）」），
  `suggestion` 给出建议保留谁。

> `new_song` 不是 `build_marks` 从 ResultItem 生成的：由 `core/sentinel.run_sentinel`
> 直接 `db.upsert_mark(..., KIND_NEW_SONG, SEV_LOW, ...)` 写入（`group_key=""`）。
> DRM 标记同时会由 `refresh_marks` 根据扫描结果中的 DRM 行同步生成。

### 重复组标识

`group_key_of(rel_paths)` = 成员相对路径**排序后**的 blake2b（8 字节）：

- 成员不变 → 键不变 → 沿用旧决定；
- 成员变了（新增 / 移走一个重复）→ 键变 → 重新提示（情况变了就不该沿用旧决定）。

## 三、决策记忆

`LibraryDB.upsert_mark()` 的 `ON CONFLICT(rel_path, kind, group_key) DO UPDATE`
**只更新** `severity / reason / suggestion`，**绝不覆盖** `status` 与 `decided_at`。

`core/marks.sync_marks(db, marks)` 返回统计：

| 键 | 含义 |
|---|---|
| `new` | 新增（pending） |
| `refreshed` | 已有 pending，理由被刷新 |
| `kept_decided` | 已人工决定，**保留原状** |

状态取值：`pending`（待处理）/ `keep`（确认保留）/ `ignored`（先放着）。
两者都不再进队列；区别只在语义（`ignored` 保留记录以便日后回看）。

## 四、待处理队列（UI）

### 标记列

`widgets/result_model.py`：

- `COLUMNS` 第 6 列「标记」，显示类型标签（`假无损 · 重复`），无标记为空；
- 严重度着色（high 红 / medium 黄 / low 灰）；
- ToolTip 逐条给「【类型】理由 → 建议」，已处理的标 `（keep）` / `（ignored）`；
- `set_marks(rows)` **独立于行数据**刷新（扫描结果与标记是两条数据源）；
- 排序键 `_mark_sort_key`：有标记的在前，高危更靠前，再按待处理条数。

### 筛选

`ResultProxyModel.set_only_pending(True)`：只保留**含 pending 标记**的行。
由 `result_table.apply_filter("只看待处理")` 触发。

### 队列对话框

`widgets/marks_dialog.py`（`MarksDialog`）：

| 列 | 内容 |
|---|---|
| 严重度 / 类型 / 文件 / 理由 / 建议 | 标记本身 |
| **AI 建议** | 批 2 接入：有缓存结论才显示（倾向 + 置信度 + 理由） |

三种处置，产出 `MarksDecision`：

| 按钮 | 产出 | 效果 |
|---|---|---|
| 保留所选 | `keep: [mark_id]` | 落库 `status='keep'`，之后不再提示 |
| 忽略所选 | `ignored: [mark_id]` | 落库 `status='ignored'` |
| 移入隔离区… | `quarantine: [abs_path]` | **预览 → 确认**后由控制器执行 |

已处置的行立即从表格移除（视觉反馈），避免重复处置。

## 五、隔离区处置流

`app_controllers._run_quarantine(paths)`：

```
安全模式？ → 是：只从结果列表与表格移除，文件不动，**标记保留**（仍可再处理）
          → 否：
              build_quarantine_plan(paths, 曲库根, "待处理队列人工处置")
                → 音频 + 同 stem 的 .lrc 一并入计划，目标 _待清除/，撞名加 (n)
              execute_move_plan → 逐条移动，单条失败不中断
              record_restore_map(clear_dir, moved)     # 「还原清除」可用
              record_ops(db, batch_id, ACTION_MOVE)    # journal 可撤销
              dismiss_marks_of(db, cleared)            # 清掉被移走文件的标记
              从 _results 与表格移除行 + 刷新汇总
```

**与去重清除共用机制**：`core/deduper._plan_moves()` 是公共逻辑，两条来路进
同一个隔离区、同一份还原清单——所以「还原清除」与「撤销上一批」对它们一视同仁。

**文件不会被删除**：确认无误后由用户手动删除 `_待清除/` 目录。

## 六、标记的生成时机

| 时机 | 生成什么 | 成本 |
|---|---|---|
| 扫描结束（`on_scan_finished`） | 文件级标记（假无损 / 升频 / 低分 / DRM 保护） | O(n)，不拖慢扫描 |
| 新歌哨兵立即检查 / 5 分钟轮询 | `new_song` 标记（哨兵只读检测，不分析音频） | 一次目录枚举 + quick_hash |
| 打开「待处理队列」（`on_marks`） | 顺带算重复组（`find_duplicate_groups`，**不带声纹**） | O(n²) 签名比对，用户主动触发 |
| 「去重清除」完成 | 重复标记同样入库 | 已有流程 |
| 扫描刷新 / 待处理队列（v2.4） | `refresh_marks(with_groups=True)` 在 `find_duplicate_groups` 后先 `apply_overrides(db, groups)`（已采用保留项生效）再 `build_marks`；失败仅记日志 | 规则同上，不改变 `build_marks` 口径 |
| 待处理队列决定 / AI 保留建议（v2.6） | 队列保留/忽略走一个 `backup=False` 的 `decide` 批次 + `apply_mark_decisions_batch` 单事务写 `decision_log` 并更新 marks；AI `adopt_suggestion` 单事务替换该组重复标记 + 写 `ai_dupkeep_adopt`，撤销按账本快照恢复原 `status/created/decided_at` | 不移动/删除/改名任何文件；回执可在「整理记录…」查看/撤销 |

**为什么重复组不在扫描后自动算**：那要 O(n²) 签名比对，会拖慢每次扫描；
留到用户主动打开队列时按需计算（批 1c 已把声纹比对移出主线程）。

`refresh_marks(db, with_groups)` 同时调 `db.prune_marks()` 清孤儿标记：
`prune_marks()` 只删「`tracks` 中不存在**且**磁盘上也不存在」的 `rel_path` 标记
（v2.2.0 起保护尚未入库但文件仍在磁盘的新歌 / DRM 标记）。

**v2.4.0 重复组协调口径**：

- `build_duplicate_marks(group, root)` 被提取供 `build_marks` 与协调复用，生成口径不变；
- `reconcile_duplicate_group(db, group, root)`：`group_key=group_key_of(成员 rels)`，`scope_rels`
  为全部成员；按 `list_marks_by_group(group_key, "duplicate", scope_rels)` 读旧行，
  合并保留旧 `status/created/decided_at`，最后只调用 `replace_duplicate_marks`（单事务）；
  不在循环里调用提交型方法，不拼 SQL；
- 采用/忽略/撤销及快照规则见 [DATA_MODEL.md](DATA_MODEL.md) 的 `decision_log` 与
  [AI_ASSIST.md](AI_ASSIST.md) 能力五、[RECEIPTS.md](RECEIPTS.md)；v2.6 起决策存 `decision_log`；
  旧组 `marks` 残留按 `group_key OR rel_path IN scope_rels` 一并清理，撤销快照恢复人工
  `keep/ignored/pending` 与 `decided_at`。

## 七、边界与失败模式

| 情况 | 行为 |
|---|---|
| 状态库不可用 | `on_marks` 只提示，不阻塞 |
| 标记对应的文件已不在库且磁盘不存在 | `prune_marks()` 清理；文件仍在磁盘则保留（新歌/DRM 可能尚未入库） |
| 文件移入隔离区后撤销回来 | 标记**不会**自动恢复；下次扫描 / 打开队列时重新生成 |
| 同一文件多类标记 | 各自独立一行（队列里可能看到同一文件两行） |
| 安全模式下处置 | 文件不动，标记保留 |
| `enrich` 的路径 | **必须 `resolve()`**，否则标记匹配不到表格行（P-021） |

## 八、改动指引

| 我要改… | 注意 |
|---|---|
| 新增标记类型 | `core/marks.py` 的 `KIND_*` + `KIND_LABELS` + `build_marks` 分支 + 队列显示 |
| 改阈值 | QSettings `settings/low_score_threshold`（默认 60） |
| 改处置动作 | `MarksDecision` + `app_controllers.on_marks`（v2.6 起一个 `decide` 批次写 `decision_log` 回执；隔离仍走 journal） |
| 改标记列 | `widgets/result_model.py`（注意 `MARK_COL` 与 `dataChanged` 范围） |
| 新增隔离区来源 | 复用 `core/deduper._plan_moves`，不要另写一套 |

## 九、验证方式

```bash
python tests/test_marks.py    # 34 项：生成口径、组标识、决策记忆、清理、迁移、隔离区计划、决定回执
python tests/test_sentinel.py # 20 项：新歌标记入队 / prune 保护 / dry-run / CLI
python tests/test_drm.py      # 18 项：DRM 标记同步 / 清理 / 报告提示
python tests/test_dupkeep_decisions.py # 74 项：重复组标记协调 / 快照恢复 / 账本 / 旧组残留清理（v2.4/v2.6）
python tests/test_receipts.py # 63 项：decision_log / 回执中心核心 / 条目级撤销（v2.6）
python tests/run_all.py       # 33 套件
python dev/audit_slots_dynamic.py   # 57 入口（含 on_marks / on_receipts 入口）
```

端到端（需 ffmpeg）：扫描 → 队列处置（保留 / 忽略 / 隔离区）→ 撤销回原位，
确认标记状态、文件位置、journal 三者一致。

## 十、相关决策

- DEC-013（标记体系是 AI 灰区预筛的输入来源）
- DEC-004 / DEC-005（预览确认、隔离区可还原）
- DEC-012（DRM 检测已随 DEC-017 纳入 v2.2.0：只鉴定 + 标记 + 合规渠道提示，不解锁）
- DEC-017（v2.2.0 范围与实现拍板：mutagen、歌单口径 B、新歌哨兵只读）
- DEC-019（v2.4 采用 AI 保留建议 = 只改保留项与待处理标记并协调 marks，不动文件；撤销恢复原标记状态）
