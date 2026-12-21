# 任务书：批 7（v2.4.0）—— 闭环版：把「发现」接到「决定」

> 状态：**已完成（2026-12-21 本地收尾；不推送/不打 tag/不发版）**｜规模：**M–L（4 个实现批 + 收尾）**
> 基线：本地 main @ `3516921`（v2.3.0 本地完成，未推送、未打 tag、未发版；`APP_VERSION=2.3.0`、`SCHEMA_VERSION=5`、`ENGINE_VERSION=1`）
> 依赖文档：[ROADMAP_v2.4-v3.0.md](ROADMAP_v2.4-v3.0.md) §1、[DECISIONS_v2.4-v3.0.md](DECISIONS_v2.4-v3.0.md) D-01～D-05、[设计审查报告](../reviews/v2.4-v3.0-design-review.md)
> 开工依据：用户 2026-12-21 批注「开始执行开发」，按任务书预写推荐选项 A 执行（DEC-019）；v2.3.0 的 push/tag/打包/Release 动作仍另行等用户批准，不随本任务书自动执行。

## 一、决策登记与开工门禁

| 编号 | 决策问题 | 本任务书预写（推荐 A） | 拍板结果（已填 2026-12-21） | 若改选 B/C 的调整 |
|---|---|---|---|---|
| D-01 | v2.3.0 发版节奏 | 先发 v2.3.0；Now-3 小修并入 v2.4.0（v2.4-1） | **按 A 执行**（Now-3 进 v2.4；v2.3.0 发版动作另行批准） | 选 B：先做 v2.4-1 并入 v2.3.0 重打包，v2.4-1 从本版删除；选 C：另出 v2.3.1，仍保留 v2.4-1 |
| D-02 | v2.4 数据落点 | 保 `SCHEMA_VERSION=5`；`ai_cache(kind='dupkeep_decision')` 暂存决策，v2.6 再迁账本 | **按 A 执行** | 选 B：v2.4-3 改为 schema 6 + `decision_log`，整套存储/迁移/测试需先重写设计，不能只替换表名；选 C 不采用 |
| D-03 | 「采用 AI 保留建议」含义 | 设为该组保留项并协调 marks；**不移动、不改名、不删除任何文件** | **按 A 执行** | 若选 B（文件操作）：涉及预览/确认/回滚，超出本任务书，必须先回设计评审再开工 |
| D-04 | 查歌结果激活后的定位方式 | 切库 + 若不在当前结果表则从状态库缓存重建只读详情；不自动扫描 | **按 A 执行** | 选 B（自动扫描）需新增工作线程/扫描态 UI，v2.4-2 需重写并增大范围 |
| D-05 | 便携换机 AI 凭据失效提示 | 首次非阻塞提示条 + 「去填写」；**同一配置指纹在每台机器只自动提示一次** | **按 A 执行** | 若要求「每次启动提示」：去掉本机指纹记录即可，其余 UI 不变 |

**开工门禁（v2.4-0 出口）**：上表 5 行已按推荐 A 回填；决策登记 `docs/project-memory/product/decisions.md` DEC-019。开工。

## 二、背景与目标

v2.3.0 已把「多曲库驾驶舱 + AI 建议」做出来，但发现与决定之间仍是断开的：

- 驾驶舱健康卡/查歌结果只能看，不能直接切库并打开待处理队列或定位曲目；
- AI 重复组建议只在消息框里展示，采用/忽略/撤销没有持久化，无法写回保留项与待处理标记；
- 离线/未扫描曲库在健康卡里显示 `0`，与「没有数据」混淆；便携配置换机后 AI 凭据静默失效；自然语言查询未说明作用范围。

**v2.4.0 完成后用户能做的三件事**：

1. 在驾驶舱双击健康库或点「打开待处理队列」，切库后直接进入该库待处理队列；双击查歌命中，切库并定位曲目/打开只读详情；离线/未扫描/扫描中明确拒绝，不静默切库。
2. 对 AI 重复组建议逐组「采用 / 忽略 / 撤销」：采用即设为该组保留项并协调 marks；撤销能恢复采用前的人工 `keep/ignored/pending` 状态；全程不移动/删除任何音频文件，不触发整库备份。
3. 驾驶舱诚实显示 `—` 与「可统计」数量；便携换机解不开 key 时获得一次非阻塞提示和直达设置入口；查询文案明确「当前扫描结果（仅已分析成功的曲目）」。

## 三、范围与红线

### 3.1 本版范围

| 批次 | 内容 |
|---|---|
| v2.4-0 | 任务书定稿、D-01～D-05 拍板登记（不改代码） |
| v2.4-1 | Now-3 小修：驾驶舱诚实空值/摘要、便携 key 状态诊断与提示、自然语言查询范围文案 |
| v2.4-2 | Now-1 驾驶舱下钻：CockpitDialog 新信号/激活/按钮；`on_cockpit` 模态结束后统一执行；查歌只读详情；`result_table.select_path` |
| v2.4-3 | Now-2 core：`core/dupkeep_decisions.py`、`core/marks.py` 重复组协调 helper、`LibraryDB` 组合事务方法与 `read_track`、`clear_ai_cache` 保护、`core/ai_config.key_status` |
| v2.4-4 | Now-2 UI：`SuggestionReviewDialog`、`_ai_dupkeep`/`_show_dupkeep_suggestions` 接线、缓存 v2 校验与旧缓存降级、扫描刷新应用 overrides、巡检登记 |
| v2.4-5 | 收尾：`APP_VERSION=2.4.0`、设计文档/发布说明草稿、`INDEX.md`、全量门禁、记忆回写、任务书归档 |

### 3.2 明确不做

- 不做跨库查询、跨库查重、跨库账本/回执（v2.5 / v2.6）；
- 不建 `decision_log` / 回执表，不升 `SCHEMA_VERSION`（保持 5）；
- 不做批量多组一次采用/忽略，不做文件移动、改名、删除（D-03 仍为「只改保留项与标记」）；
- 不把驾驶舱改成非模态工作台，不保留「切库前的扫描结果」；
- 不自动扫描查歌命中的曲库，不在 AI 请求返回后自动重算过期缓存；
- 不做便携凭据加密方案（v3.0），不新增第三方依赖。

### 3.3 硬红线（违反即返工）

1. `core/analyzer.py` **零改动**；不改判定口径；`ENGINE_VERSION=1`。
2. `SCHEMA_VERSION=5`；`_SCHEMA`、表结构、迁移逻辑不变；不新增表。
3. `core/` 保持 Qt-free；SQL 只写在 `core/library_db.py`；`core/dupkeep_decisions.py` / `core/marks.py` 不直接碰 `conn`、不执行 SQL。
4. 决策路径（采用/忽略/撤销/清缓存）**禁止调用** `LibraryDB.begin_batch()`、`backup()`、`upsert_mark()`、`set_mark_status()`、`set_ai_cache()` 等各自提交的方法；组合写入必须在 `LibraryDB` 内用**同一连接、单个 `with self.conn:`** 直接执行 SQL。
5. **本版不改 `begin_batch` 签名**。决策路径不产生批次、不产生 `.bak`；后续 v2.6 引入 `decide` 批次时再给 `begin_batch(kind, summary="", backup=True)` 加参数并对 `decide` 传 `backup=False`，见 §九。
6. 采用/忽略/撤销不得触碰音频文件、不得移动/删除/改名；磁盘文件 mtime/内容在测试中保持不变。
7. 不记录、不打印 `api_key` / 密文；日志只允许出现状态结论与指纹摘要（绝不出现密文片段）。
8. 每批独立 commit、独立可回退；不推送、不打 tag、不发版（发版另批并需用户批准）。

## 四、现状落点（动手前核对）

| 模块 | 现状事实 | 本版改点 |
|---|---|---|
| `widgets/cockpit_dialog.py` | 只有 `open_requested/remove_requested/refresh_requested/register_requested/portable_toggled/search_requested`；`set_rows` 把空值转 `0` 并全部累加；表未接双击 | 新信号、激活、诚实空值、摘要、按钮 |
| `app_controllers.py` | `on_cockpit` 在 `exec()` 模态循环内直接 `set_folder` / 打开其他模态；`on_open` 不校验在线状态；`_ai_dupkeep` 缓存只存 4 字段、`_show_dupkeep_suggestions` 用消息框 | 延后执行请求；缓存 v2 + 复核对话框接线 |
| `core/library_db.py` | `begin_batch` 无条件 `backup()`；`upsert_mark/set_mark_status/set_ai_cache` 各自 `with self.conn`；`clear_ai_cache` 全清；有 `_connect_readonly`、`get_track` | 组合事务方法、只读 `read_track`、清缓存保护 |
| `core/marks.py` / `core/deduper.py` | `build_marks` 循环内联生成 duplicate 标记；`DupGroup.keep_override` 已存在且改变 `keep/clear` | 抽 `build_duplicate_marks`；协调时保留旧状态 |
| `core/ai_advisor.py` | `dupkeep_cache_key` 由组标签+成员行决定；`parse_duplicate_reply` 返回文件名 keep | 不改解析口径；缓存 payload 升 v2 |
| `core/ai_config.py` / `core/dpapi.py` | `load()` 无法区分 key 缺失与 DPAPI 解不开；`decrypt()` 对非 `dpapi:` 原样返回 | 新增只读诊断 `key_status` / 指纹辅助 |
| `widgets/result_table.py` | 无按路径选行接口 | 新增 `select_path` |
| `main_window.py` | 无便携 key 提示条；`on_settings` 打开设置对话框 | 非阻塞提示条 + 去填写 |
| `tests/test_cockpit_ui.py` / `test_ai_extra*.py` | 旧断言含 `0`、模态内切库、消息框展示重复建议 | 按新行为更新并补回归 |

## 五、设计要点

### 5.1 数据模型与状态机

#### 5.1.1 建议缓存 v2（`ai_cache.kind='dupkeep'`）

`_ai_dupkeep` 写回的 payload 必须是 v2：

```json
{
  "version": 2,
  "group_key": "a1b2c3d4e5f60718",
  "label": "同名重复：歌名",
  "keep_filename": "01 歌.flac",
  "keep_rel": "华语/专辑/01 歌.flac",
  "members": [
    {"filename": "02 歌.flac", "rel_path": "华语/专辑/02 歌.flac", "score": 88.0}
  ],
  "confidence": 0.87,
  "reason": "无损 24bit/96kHz 且 DR 更高",
  "conflict": false
}
```

- `group_key` 必须用现有 `core.marks.group_key_of(rels)` 口径，`rels` 为该组全部成员相对曲库根的路径，排序口径与 `build_marks` 一致。
- `members` 覆盖组内全部成员；每项必须带 `rel_path`；`filename` 为显示文件名。`score` 缺省用 `0.0`。
- `keep_rel`：AI 只返回文件名时，若组内同名文件恰好 1 个 → 映射到该 `rel_path`、`conflict=false`；同名 >1 → `keep_rel=""` 且 `conflict=true`（可缓存但不可采用，不猜）；keep 不在组内 → 仍按旧行为忽略该组回复且不写缓存。
- 缓存命中校验（`core/dupkeep_decisions.py` 提供归一化/校验 helper，`_ai_dupkeep` 调用）：
  - `payload` 是 dict、`version == 2`、`group_key` 与当前组一致；
  - `members` 的 `rel_path` 集合与当前组集合完全一致，不能多也不能少；
  - 非冲突：`keep_filename` 非空且能在当前成员的 `filename` 中唯一匹配（或 `keep_rel` 在成员 `rel_path` 集合内且与文件名一致）；
  - 冲突（`conflict=true` 且 `keep_rel=""`）：`keep_filename` 必须仍匹配当前组内 ≥2 个同名成员，允许作为不可采用行展示而不重复计费；若当前组已不冲突或成员变化 → 视为失效缓存，进 `todo` 重算；
  - 任一条不满足 → 不作可采纳建议：v1/损坏/过期缓存记为旧缓存/失效，组进入 `todo` 重新请求，新回复以 v2 覆盖同一 `dupkeep:<digest>` key；若用户取消预算确认，则日志提示「检测到旧版/失效建议缓存，需重新运行建议」，界面不提供采用。
- `SuggestionReviewDialog` 仍支持 `adoptable=False` 的行（旧缓存/同名冲突/组变化），按钮禁用并显示对应提示。

#### 5.1.2 决策 payload v2（`ai_cache.key='dupkeep_decision:<group_key>'`，`kind='dupkeep_decision'`）

```json
{
  "version": 2,
  "decision": "adopted",
  "override_keep_rel": "华语/专辑/01 歌.flac",
  "keep_filename": "01 歌.flac",
  "history": [
    {
      "decision": "none",
      "override_keep_rel": "",
      "keep_filename": "",
      "marks_snapshot": [
        {
          "rel_path": "华语/专辑/02 歌.flac",
          "kind": "duplicate",
          "group_key": "a1b2c3d4e5f60718",
          "severity": "high",
          "reason": "与 01 歌.flac 重复",
          "suggestion": "",
          "status": "keep",
          "created": "2026-12-20 10:00:00",
          "decided_at": "2026-12-20 10:05:00"
        }
      ]
    }
  ],
  "marks_snapshot": [
    {
      "rel_path": "华语/专辑/02 歌.flac",
      "kind": "duplicate",
      "group_key": "a1b2c3d4e5f60718",
      "severity": "high",
      "reason": "与 01 歌.flac 重复",
      "suggestion": "",
      "status": "keep",
      "created": "2026-12-20 10:00:00",
      "decided_at": "2026-12-20 10:05:00"
    }
  ],
  "suggestion_key": "dupkeep:...",
  "model": "gpt-4o-mini",
  "confidence": 0.87,
  "reason": "无损 24bit/96kHz 且 DR 更高",
  "decided_at": "2026-12-21 20:00:00"
}
```

**对设计稿的细化（不改方向，必须实现）**：`history` 每项在 `decision/override_keep_rel` 之外同时携带 `keep_filename` 与 `marks_snapshot`（允许 `null`/`[]`）。只存顶层 `marks_snapshot` 无法支持「adopt A → adopt B → undo → undo」恢复到 A 的标记状态；每级历史项携带该状态对应的 marks 快照后，逐级撤销才能精确还原。顶层 `marks_snapshot` 与本次压入 history 的快照相同（即「最近一次操作前快照」），供展示/v2.6 迁移；忽略时保留顶层原值。快照行只保存 9 个字段（不含自增 `id`），顺序按 `id` 升序。

状态与转换：

| 操作 | 前置状态 | 变更 | marks | history |
|---|---|---|---|---|
| `adopt_suggestion` | `none` / `ignored` / `adopted`（不同 keep 或非幂等） | 设 `decision='adopted'`、`override_keep_rel=target`、`keep_filename`、建议元信息、`decided_at` | 先抓范围快照，再按新保留项协调该组 duplicate 标记 | 压入旧状态（含旧快照），上限 32 |
| `adopt_suggestion`（幂等） | `adopted` 且 `override_keep_rel==target` | 直接返回 `(True, "已是该组保留项，无需重复采用")`，**不写库、不压 history** | 不动 | 不动 |
| `ignore_suggestion` | 任意非 `ignored` | 只改 `decision='ignored'`；`override_keep_rel` 保持原值（无则 `""`）；更新建议元信息/`decided_at` | **不动**；顶层 `marks_snapshot` 保留原值 | 压入旧状态（含当前快照） |
| `ignore_suggestion`（幂等） | `ignored` | 直接返回成功，不重复压 history | 不动 | 不动 |
| `undo_suggestion` | `history` 非空；当前为 `ignored` | 弹出最后一项，恢复旧 `decision/override_keep_rel/keep_filename`；不触碰 marks | 不动 | 弹出一项 |
| `undo_suggestion` | `history` 非空；当前为 `adopted` | 弹出最后一项，恢复旧状态；要求被弹出项带 `marks_snapshot`，按快照原子恢复该组 duplicate 标记 | 恢复快照（含 `status/decided_at/created` 与原 `group_key` 行） | 弹出一项 |
| `undo_suggestion` | `history` 为空 | 返回 `(False, "没有可撤销的决策")` | 不动 | 不动 |
| 旧数据缺快照 | 当前 `adopted` 且 history 项无 `marks_snapshot` 键 | 返回 `(False, "缺少标记快照，拒绝撤销；请重新运行建议")`，不猜、不自动重建 | 不动 | 不动 |

- `decision` 允许值：`adopted` / `ignored` / `none`（完全撤销后回到 `none`）；`load_decision` 对 `version < 2`、字段非法、JSON 损坏的行返回 `None` 且**不删除**（留待 v2.6 迁移清理）。
- 撤销判定规则：以**撤销前**的 `decision` 决定是否恢复 marks；撤销 `ignored` 只回退状态，不碰 marks。恢复 marks 时先删除「`kind='duplicate'` 且（`group_key=当前组` 或 `rel_path` 在快照内）」的行，再按快照原字段插回（自增 `id` 不保留），这样旧 `group_key` 行也能还原。撤销后顶层 `marks_snapshot` 置为被弹出项的快照（`list` 或 `null`）。
- 组变化失效：`group_key` 由当前组成员重新计算；旧 key 的决策不会被新组读取。`active_override(db, group_key)` 仅当 `decision == 'adopted'` 且 `override_keep_rel` 非空才返回值；缓存/界面若拿旧组 key 查找，状态为「已失效」，不得套用到新组。

### 5.2 数据层 `core/library_db.py`

#### 5.2.1 只读与标记读取

```python
@classmethod
def read_track(cls, root: str, rel_path: str) -> dict | None: ...
def list_marks_by_group(self, group_key: str, kind: str = "duplicate",
                        rel_paths: list[str] | None = None) -> list[dict]: ...
def delete_mark_for_key(self, rel_path: str, kind: str, group_key: str) -> int: ...
def list_dupkeep_decisions(self) -> list[dict]: ...
```

- `read_track`：用 `_connect_readonly(db)` 的只读 URI 连接（不调用 `open()`/`get_track()`），查 `tracks` 单行并返回全部字段（含 `metrics` 原始值与 `spectrum` bytes）；库文件不存在、目录不存在、记录不存在 → `None`；SQLite 错误向上抛 `sqlite3.Error` 由控制器统一提示。**不得创建 `.soniccheck` 目录或任何文件**。
- `list_marks_by_group`：默认按 `group_key`；传 `rel_paths` 时条件为 `kind=? AND (group_key=? OR rel_path IN (...))`，用于抓同组成员的旧 key 遗留。
- `list_dupkeep_decisions`：只查 `kind='dupkeep_decision'`，返回 `[{key, model, payload, created}]`（`payload` 解析为 dict；损坏行跳过）。

#### 5.2.2 单连接单事务组合方法（核心约束）

```python
def replace_duplicate_marks(self, group_key: str, scope_rels: list[str],
                            mark_rows: list[dict]) -> dict: ...
def restore_marks_snapshot(self, mark_rows: list[dict], group_key: str = "",
                           scope_rels: list[str] | None = None) -> int: ...
def apply_dupkeep_adopt(self, key: str, model: str, payload: dict,
                        group_key: str, scope_rels: list[str],
                        mark_rows: list[dict]) -> None: ...
def save_dupkeep_decision(self, key: str, model: str, payload: dict) -> None: ...
def undo_dupkeep_decision(self, key: str, model: str, payload: dict,
                          restore_group_key: str = "",
                          mark_snapshot: list[dict] | None = None) -> None: ...
def clear_ai_cache(self, include_decisions: bool = False) -> int: ...
```

实现要求：

- 上述每个组合方法内部只有一个 `with self.conn:`，直接 `conn.execute` / `executemany`；禁止在方法内调用 `upsert_mark`、`set_mark_status`、`set_ai_cache`、`backup`、`begin_batch`。
- 私有 helper 以 `_..._conn(conn, ...)` 形式接收同一 `conn`，供组合方法共享；测试通过 monkeypatch `_upsert_ai_cache_conn` 注入异常验证事务回滚。
- 标记替换范围：删除 `kind='duplicate'` 且 `group_key=? OR rel_path IN (scope_rels)` 的行，再插入 `mark_rows`。`mark_rows` 每项字段：`rel_path, kind, severity, reason, group_key, suggestion, status, created, decided_at`；`created` 为空时由事务内用 `_now()` 填充；`status` 缺省 `pending`。`scope_rels` 由调用方（`dupkeep_decisions`）传：当前组全部成员相对路径 ∪ 旧决策当前/历史快照里出现过的 `rel_path`（用于清掉旧 key 行与曾被移除成员的遗留；DB 不自行推导）。
- `apply_dupkeep_adopt`：顺序为替换 marks → upsert `ai_cache` 决策行；任一失败整体回滚（marks 与 payload 均回到操作前）。`ai_cache` 写入沿用现有列：`key, kind='dupkeep_decision', model, payload(json), created`；upsert 更新 `model/payload/created`。
- `save_dupkeep_decision`：只 upsert 决策行（忽略 / 无需恢复 marks 的撤销），不碰 marks。
- `undo_dupkeep_decision`：upsert 决策行；若 `mark_snapshot is not None`，在同一事务内删除 `kind='duplicate'` 且 `group_key=restore_group_key OR rel_path IN (快照中的 rel_path)` 的行，再插入快照行（保留 `status/created/decided_at` 等原字段）。若 `mark_snapshot is None` 则不碰 marks。
- `restore_marks_snapshot` / `replace_duplicate_marks` 为公开包装，各自开单个事务；`core/marks.reconcile_duplicate_group` 只用 `replace_duplicate_marks`，不在循环里调用提交型方法。
- `clear_ai_cache(include_decisions=False)`：默认 `DELETE FROM ai_cache WHERE kind <> 'dupkeep_decision'`；`include_decisions=True` 才清全部；返回删除行数。`ai_cache.kind` 为 NOT NULL，无需处理 NULL。
- `begin_batch` 保持原签名与原行为；本版决策路径不调用它，也不产生批次/备份。

### 5.3 `core/dupkeep_decisions.py` 与 `core/marks.py`

#### 5.3.1 模块接口（Qt-free）

```python
DECISION_KIND = "dupkeep_decision"
DECISION_KEY_PREFIX = "dupkeep_decision:"

def decision_key(group_key: str) -> str: ...
def load_decision(db, group_key: str) -> dict | None: ...
def active_override(db, group_key: str) -> str: ...
def load_overrides(db) -> dict[str, str]: ...
def apply_overrides(db, groups: list) -> int: ...
def resolve_keep_member(group, root: str, suggestion: dict) -> tuple[object | None, str, str]: ...
def build_suggestion(group, root: str, keep_filename: str, confidence: float,
                     reason: str, cache_key: str = "", model: str = "") -> tuple[dict | None, str]: ...
def build_decision_payload(...) -> dict: ...
def adopt_suggestion(db, group, suggestion: dict, root: str) -> tuple[bool, str]: ...
def ignore_suggestion(db, group_key: str, suggestion: dict | None = None) -> tuple[bool, str]: ...
def undo_suggestion(db, group_key: str) -> tuple[bool, str]: ...
def build_review_rows(db, suggestions: list[dict], groups: list, root: str) -> list[dict]: ...
```

- `apply_overrides`：对每个 group 按当前成员重算 `group_key`，从 `load_overrides` 取 `keep_rel`；仅当 `keep_rel` 属于当前组成员时把对应 item 赋给 `group.keep_override`（随后 `group.keep/clear` 自动生效）；返回实际应用组数。组 key 不匹配的旧决策不应用。
- `apply_overrides` 接入点：`ScanController.refresh_marks(with_groups=True)` 在 `find_duplicate_groups` 之后、`build_marks` 之前；`_ai_dupkeep` 在建建议行/显示「当前保留」前对当前 groups 调用。
- `resolve_keep_member` 校验顺序：
  1. 组内 `filename` 出现次数 > 1 且无法由 `keep_rel` 唯一消歧 → 返回错误「同名冲突，需手工处理」；
  2. 有 `keep_rel`：必须在当前成员 `rel_path` 集合内，且若带 `keep_filename` 必须与对应 item 文件名一致；
  3. 无 `keep_rel` 时按 `keep_filename` 精确匹配：恰好 1 个 → 返回 item/rel；0 个 → 「建议保留项已不在当前重复组」；>1 个 → 同名冲突错误。
  返回 `(item_or_None, rel_or_"", error_or_"")`；绝不猜。
- `build_suggestion`：输入 AI 回复的 `keep_filename`；不在成员文件名内 → `(None, "keep 不在组成员内")`；同名 >1 → 返回 `(payload, "")`，payload 为 v2 且 `keep_rel=""`、`conflict=True`（可缓存，界面禁用采用）；唯一匹配 → `keep_rel` 填充、`conflict=False`。`_ai_dupkeep` 不再手写缓存字典。
- `build_decision_payload`：统一构造/更新 payload，负责 history 追加（含 `keep_filename`、`marks_snapshot` 与上限 32）、`marks_snapshot` 顶层字段、`decided_at` 计时；时间格式沿用 `_now()` 的 `%Y-%m-%d %H:%M:%S`。
- `adopt_suggestion` 流程（单逻辑步骤）：
  1. 校验 suggestion `version==2`、`group_key` 与当前 group 一致、成员集合匹配；`resolve_keep_member` 得 keep item/rel；
  2. 读旧决策（无/非法按 `none`）；若已 `adopted` 且 `override_keep_rel==keep_rel` → 幂等返回；
  3. 取 `scope_rels`=当前组全部成员 `rel_path` ∪ 旧决策（若存在）当前快照与 history 各项快照中出现的 `rel_path`，读 `existing = db.list_marks_by_group(group_key, "duplicate", scope_rels)`；
  4. 组临时/就地 `group.keep_override = keep_item`（已生效新保留项），调用 `core.marks.build_duplicate_marks(group, root)` 得新标记 specs；按 `rel_path` 只匹配**同 group_key** 的旧行：
     - 旧行存在 → 保留 `status/created/decided_at`，刷新 `severity/reason/suggestion`；
     - 不存在 → `status="pending"`，`created=""`（由 DB 事务填），`reason` 指向新保留项，`suggestion` 沿用现格式；
     - 新保留项若有旧 duplicate 标记 → 随整组替换自然删除；
     - 旧组成员不在当前组中的 duplicate 行（含旧 key）→ 只要出现在旧决策快照中，就随 `scope_rels` 删除，不复活；从未有过决策、现已消失成员的遗留不在本组可识别范围，交由常规 `prune_marks`/重扫清理。
  5. `build_decision_payload` 生成 v2 payload（旧状态压 history，history 项带当前范围快照；顶层 `marks_snapshot` 存本次操作前快照）；
  6. 调用 `db.apply_dupkeep_adopt(...)`；捕 `sqlite3.Error`/`Exception` 返回 `(False, "采用失败：…")`，不得返回成功或留半状态；
  7. 成功返回 `(True, "已采用：保留 <filename>，重复标记已更新（未移动任何文件）")`。
- `ignore_suggestion`：取当前决策；幂等判断；`scope_rels` 取 `suggestion["members"]` 的 `rel_path` 并并入旧决策快照中的 `rel_path`（取不到时用旧快照/当前组 marks），读取该范围 marks 做快照（最多 32 层 history）；只调用 `db.save_dupkeep_decision`；返回 `(True, "已忽略该组建议（未改动保留项与标记）")`。
- `undo_suggestion`：见 §5.1.2 状态表；成功后返回 `(True, "已撤销上一步决策")`。
- `build_review_rows`：把 suggestion + 当前 groups + 决策拼成对话框行（字段见 §5.5），纯内存计算；不能只信缓存里的 `keep_filename`，必须重新校验当前组。

#### 5.3.2 `core/marks.py`

- 提取 `build_duplicate_marks(group, root) -> list[Mark]`：原 `build_marks` 循环体原样搬入，`reason/suggestion/severity/group_key` 口径与 v2.3.0 完全一致；`build_marks` 改为调用它，输出顺序不变。
- `reconcile_duplicate_group(db, group, root) -> dict`：`group_key=group_key_of(成员 rels)`，`scope_rels` 全部成员；`existing=db.list_marks_by_group(group_key,"duplicate",scope_rels)`；生成保留旧 `status/created/decided_at` 的最终行；调用 `db.replace_duplicate_marks(group_key, scope_rels, final_rows)`；返回计数 `{"deleted": n, "inserted": n, "updated": n}`。不拼 SQL、不调用提交型 wrapper。
- 不改 `build_marks` 对非重复组标记、文件缺失/损坏标记、`enrich` 行为。

### 5.4 驾驶舱下钻（v2.4-2）

#### 5.4.1 `widgets/cockpit_dialog.py`

- 新信号：`open_pending_requested = pyqtSignal(str)`、`open_track_requested = pyqtSignal(str, str)`（曲库根、相对路径）。保留现有 6 个信号语义不变。
- 诚实空值：`_is_countable(r)` 定义为 `status == "在线" and bool(r.get("has_db")) and bool(r.get("ok"))`。`set_rows` 中非 countable 行的「曲目 / 假无损 / 待处理」三列统一 `—`；`last_checked` 为空时显示 `—`；摘要严格为：
  `曲库健康卡：共 {N} 个曲库（在线 {online} 个，可统计 {countable} 个；曲目合计 {total_tracks} 首）`
  其中 `online` 计 `status == "在线"`，`countable` 计 `_is_countable`，`total_tracks` 只累加 countable 行的 `tracks`；空列表也输出该格式（0 个）。
- 按钮：在底部按钮区加 `btn_open_pending = QPushButton("打开待处理队列")`，tooltip `切到所选曲库并打开待处理队列（不重新扫描）`；点击用当前选中行 root 发 `open_pending_requested`，无选中不动作。
- 激活：健康表双击 / 回车（`cellDoubleClicked` + 对表安装 `eventFilter` 捕获 `Key_Return/Key_Enter`）走同一处理函数，发 `open_pending_requested(root)`；查歌表同样激活，发 `open_track_requested(root, rel_path)`。
- `set_search_results` 在结果行保存 `library_root`（第 0 列 `UserRole`）与 `rel_path`（第 6 列 `UserRole`）；新增 `selected_search_target() -> tuple[str, str]` 供测试/激活使用；`rel_path` 为空的行不可激活。`selected_row()` 对非在线行 `tracks` 返回 `"—"`。
- 对话框仍是纯视图：不发数据库写入、不切库、不判在线状态；只发信号并在控制器要求时 `accept()`。

#### 5.4.2 `FileOpsController.on_cockpit` 模态时序

- 对话框内信号只记录请求并关闭对话框：
  - `open_requested(root)` → `pending = {"kind": "open_root", "root": root}` + `dlg.accept()`（原先控制器在回调里直接 `set_folder` 的逻辑删除）；
  - `open_pending_requested(root)` → `pending = {"kind": "open_pending", "root": root}` + `dlg.accept()`；
  - `open_track_requested(root, rel_path)` → `pending = {"kind": "open_track", "root": root, "rel_path": rel_path}` + `dlg.accept()`；
  - 登记/移除/刷新/便携切换/查歌仍在模态内即时执行（不动当前曲库）。
- `dlg.exec()` 返回后，若 `pending` 非空，调用新方法 `FileOpsController._apply_cockpit_request(req)`。**禁止**在 `exec()` 返回前调用 `set_folder`、`on_marks`、`DetailDialog`、`QMessageBox` 模态（`QMessageBox` 也不允许在模态循环里弹，统一推迟到之后；测试用 spy 断言模态期间未调用 `set_folder`）。
- `_apply_cockpit_request(req)` 校验与分发：
  1. 扫描中检查：`mw._scan_manager.is_running` 或 `getattr(mw.scan, "_enumerating", False)` 为真 → 日志 + `QMessageBox.information(mw, "驾驶舱", "扫描中，请稍后再试")`，不切库。
  2. 在线检查：`info = inspect_library(root)`；`info["status"] != "在线"` → 提示 `曲库当前不可用（{status}）：{root}`（附 `info.get("error") or ""` 若有），刷新必要摘要，不切库。**「打开所选」同样校验**，不再静默切离线库。
  3. 通过后 `touch_library(root)`（容错，不阻断）再 `mw.set_folder(root)`。
  4. `open_root`：切库后记日志结束。
  5. `open_pending`：切库后调用 `self.on_marks()`（其内部 `refresh_marks` 对空结果集只保留/刷新已有标记，不重新扫描）；日志记录「已切换并打开待处理队列」。
  6. `open_track`：切库后计算 `abs_path = to_abs(root, rel_path)`，在主结果表 `mw._results` 按 `normcase(resolve(path))` 找匹配：
     - 找到 → `mw.result_table.select_path(matched_key)`，日志「已定位曲目」，不打开详情；
     - 未找到 → 若 `not Path(abs_path).is_file()` → 提示「曲目已不在该库或记录缺失」并返回；否则 `row = LibraryDB.read_track(root, rel_path)`；`sqlite3.Error` 或 `row is None` → 同一提示并记录错误日志；成功 → `item = item_from_cache(str(Path(abs_path).resolve()), row)`，`DetailDialog(item, mw).exec()`（此时驾驶舱已关闭，属正常后续模态）；**不启动扫描、不修改 `mw._results`**。

#### 5.4.3 `widgets/result_table.py`

- 新增 `select_path(abs_path: str) -> bool`：
  - 在模型中按 `normcase(str(Path(p).resolve()))` 匹配行；找不到返回 `False`；
  - 先经 `QSortFilterProxyModel.mapFromSource` 取代理索引；若被筛选/搜索隐藏，清空搜索框并切到「全部」筛选、立即重应用过滤后再映射；仍不可见返回 `False`；
  - `selectionModel().select(proxy_index, ClearAndSelect | Rows)`，`scrollTo(proxy_index, PositionAtCenter)`，返回 `True`；
  - 不改变模型数据、不新增列。

### 5.5 建议复核 UI 与控制器接线（v2.4-4）

#### 5.5.1 `widgets/suggestion_review_dialog.py`（新增，纯视图）

- 构造入参：`rows: list[dict]`、`parent`；`set_rows(rows)` 可刷新（用于采用/忽略/撤销后不关闭对话框刷新状态）。
- 表格 7 列：`组`、`成员`、`AI 建议保留`、`置信度`、`理由`、`当前保留`、`状态`；单行选择；`QTableWidget` 禁止编辑。
- 底部按钮：`采用所选`、`忽略所选`、`撤销所选`、`关闭`；按钮状态随选中行变化：
  - 采用：仅 `row["adoptable"]` 为真且 `status_key != "adopted"`（若已 adopted 同 keep 可禁用）启用；
  - 忽略：仅有效当前组建议行（`status_key in ("pending","adopted","ignored")`）启用；
  - 撤销：仅 `row["can_undo"]` 为真启用。
- 信号：`adopt_requested = pyqtSignal(dict)`、`ignore_requested = pyqtSignal(dict)`、`undo_requested = pyqtSignal(str)`；点击时把当前选中行 dict / `group_key` 发出；对话框自身**不写库、不访问文件系统、不弹模态**。`关闭` 调 `reject()`。
- 行字段与状态文本（`build_review_rows` 产出，测试锁定）：
  - 字段：`group_key, label, members_text, keep_display, confidence, reason, current_keep, status, status_key, adoptable, can_undo`；
  - `members_text`：成员文件名用 ` / ` 连接；同名成员把其相对目录前缀一并显示以区分；
  - `keep_display`：`keep_filename`（同名冲突时追加 `（同名冲突）`）；
  - `status_key` → 状态文本：`pending→待决定`、`adopted→已采用`、`ignored→已忽略`、`stale→已失效（组已变化）`、`conflict→同名冲突，需手工处理`、`legacy→旧缓存（不可采用）`；
  - `current_keep`：决策 `adopted` 且 override 合法 → override 的文件名；否则当前组默认 `group.keep.filename`（`ignored` 仍显示保留的 override/默认）；`can_undo = bool(history)`。
- 空 rows 允许构造（显示空表），控制器不应打开空对话框。

#### 5.5.2 控制器 `_ai_dupkeep` / `_show_dupkeep_suggestions`

- `_ai_dupkeep`：
  1. 取当前 `mw._results` 中已完成项分组；`apply_overrides(db, groups)`；对每组算 `group_key`、`members`（含 rel_path）、读 `hit = db.get_ai_cache(dupkeep_cache_key(group))`；
  2. 命中校验通过 → 走缓存建议（日志「命中缓存」），校验失败/旧 v1 → 记为旧缓存/失效并加入 `todo` 重新请求（见 §5.1.1）；
  3. 对 `todo` 组请求预算确认；确认文案改为明确「仅发送组名+成员技术行；回复进入建议复核，采用前二次确认；不改任何文件、不自动改动保留项」或保留等价语义（更新旧 UI 断言）；
  4. 异步回调先检查 `mw._library is db and mw._current_folder == db.root`，否则记日志「曲库已切换，丢弃过期 AI 建议」并返回，不写库、不弹框；
  5. 解析回复：用 `build_suggestion` 生成 v2 建议；keep 不在成员内 → 记日志忽略且不写缓存；同名冲突仍缓存（`keep_rel=""`）供展示但不可采用；写缓存用 `db.set_ai_cache(key, "dupkeep", cfg.model, payload)`；
  6. 汇总 cached + new 建议，调用 `_show_dupkeep_suggestions(db, suggestions)`。
- `_show_dupkeep_suggestions(db, suggestions)`：
  1. 重算当前 groups（不能再持有过期 group 对象），用 `build_review_rows(db, suggestions, groups, db.root)` 生成行；若无可展示行，日志说明并返回；
  2. 创建 `SuggestionReviewDialog(rows, mw)`，连接三个信号；
  3. 信号处理（对话框仍模态打开，但只改当前库状态库，不切库；确认框可挂在 `mw` 上，不与驾驶舱切库混用）：
     - `adopt_requested(row)`：用当前 groups 按 `group_key` 找组；组不存在 → 警告「重复组已变化，请重新运行建议」并刷新行；找到 → `QMessageBox.question` 二次确认，正文必须包含「只改保留项与待处理标记，不会移动、删除或改名任何文件」；确认后 `adopt_suggestion(db, group, suggestion, db.root)`；失败 warning + 日志，成功日志；然后重读当前决策、刷新 `dialog.set_rows(build_review_rows(...))`；
     - `ignore_requested(row)`：同上校验组存在 → `ignore_suggestion(db, row["group_key"], suggestion)` → 刷新行；
     - `undo_requested(group_key)`：`undo_suggestion(db, group_key)` → 刷新行；失败显示可读原因；
  4. 模态关闭后：从 `db.list_marks()` 重新 `enrich` 刷新主结果表标记显示（不调用 `refresh_marks` 以免覆盖刚恢复的快照）；日志汇总；原 `QMessageBox` 展示逻辑删除。
- `SuggestionReviewDialog` 空/异常保护：无线程、无 `sleep`；所有 DB 操作捕获 `sqlite3.Error` 并转可读提示。

#### 5.5.3 扫描刷新与模块接线

- `ScanController.refresh_marks(with_groups=True)`：`groups = find_duplicate_groups(...)` 后先 `apply_overrides(db, groups)`，再 `build_marks(..., groups=groups)`；不得在无 groups 时误删已有决策标记。
- `_ai_dupkeep` 中展示的「当前保留」与建议复核一致，均基于当前 `groups` + 决策 override。
- `dev/audit_slots_dynamic.py` 登记新入口：`w._check_portable_ai_key()`、`w.ops._apply_cockpit_request({"kind":"open_root","root":str(d)})`、`w.ops._apply_cockpit_request({"kind":"open_track","root":str(d),"rel_path":"missing.flac"})`（放在 `on_scan_finished` 之后确保临时库已建）；`tests/test_slot_refs.py` 的 `LOCAL_FILES` 增加 `widgets/suggestion_review_dialog.py: {"SuggestionReviewDialog"}`。

### 5.6 v2.4-1 小修

#### 5.6.1 便携 key 诊断与提示

- `core/ai_config.py` 新增：
  - `key_status(cfg_or_path=None) -> str`：
    - `None`：先判 `portable_root()` 为空 → `"no_portable"`；否则检查 `active_config_dir() / "ai_config.json"` 原始 JSON；
    - `str/Path`：直接检查该文件原始 JSON（测试用）；
    - `AIConfig`：仅按 `api_key` 是否非空返回 `"ok"`/`"missing"`；
    - 文件缺失/不可读/JSON 非法/非 dict → `"missing"`；`api_key_encrypted` 为空或非字符串 → `"missing"`；原始字符串以 `dpapi:` 开头 → `dpapi.decrypt(raw)` 非空为 `"ok"`、为空/异常为 `"undecryptable"`；**非 `dpapi:` 前缀的非空字符串按旧明文可用 → `"ok"`**（不误报）。
  - `key_fingerprint(path=None) -> str`：返回 `blake2b(portable_root + "\n" + raw_encrypted, digest_size=8).hexdigest()`；无密文返回 `""`；只用于本机去重状态，不写日志、不展示。
- `main_window.py`：
  - 在 `_build_ui` 顶部区域（header 下方）插入默认隐藏的 `portable_key_bar`（`QFrame`，objectName `"PortableKeyBar"`）：提示 `QLabel("便携配置已加载，但本机无法解密其中的 AI 凭据，请重新填写 API Key")` + `QPushButton("去填写")` + `QPushButton("暂不")`。
  - `_check_portable_ai_key() -> bool`：全部满足才显示：`portable_root()` 非空、`key_status() == "undecryptable"`、`load_ai().enabled` 为真、指纹非空且不在本机状态文件中；显示时写状态文件并 `log_panel.log("便携配置已加载，但本机无法解密其中的 AI 凭据，请到「设置 → AI」重新填写 API Key")`；启动末尾用 `QTimer.singleShot(0, self._check_portable_ai_key)` 调一次（非阻塞，不弹窗）。
  - 去重状态文件：`base_config_dir() / "portable_key_notice.json"`（**本机**配置目录，不随便携目录走），内容 `{"fingerprints": [...]}`（新指纹追加，保留最近 20 个）；写失败静默忽略，不阻断启动；换一台机器本机状态为空会再次提示一次。
  - 「暂不」只隐藏提示条，不重置指纹（同配置本机不再自动提示）；「去填写」调用 `on_settings()`，返回后若 `key_status() == "ok"` 则隐藏提示条。任何日志不得出现 key/密文。
- 触发条件缺一不可；AI 未启用、key 字段为空、非便携模式均不提示。

#### 5.6.2 查询范围文案（不改行为）

- `_ai_query` 输入框提示：`输入筛选描述（作用范围：当前扫描结果，仅已分析成功的曲目；例如：周杰伦的假无损，评分 80 以上）：`
- 预算确认正文包含：`作用范围：当前扫描结果（仅已分析成功的曲目）`，其余预算/只发查询句文案保留。
- `_show_query_results`：`「{query}」在当前扫描结果命中 {len(hits)} 首（仅已分析成功的曲目）`；`len(hits)==0` 时追加 `\n当前没有命中；可先扫描更多曲库，再试。`；日志同样写「在当前扫描结果命中」。
- 不改变 `build_query_messages` / `parse_query_reply` / `apply_natural_query` 行为。

### 5.7 失败模式与提示

| 情况 | 必须行为 |
|---|---|
| 曲库离线/未扫描/读取失败时点下钻或「打开所选」 | 提示原因，不切换；不写库 |
| 扫描中下钻 | 拒绝并提示「扫描中，请稍后再试」 |
| 查歌目标不在当前结果表且文件缺失/状态库无此记录/读取异常 | 切库后提示「曲目已不在该库或记录缺失」，不开详情、不扫描 |
| AI 建议同名冲突/旧 v1 缓存/缓存损坏 | 不提供采用；提示重新运行/手工处理；不猜保留项 |
| 采用后组变化 | 旧 key 决策不再应用；界面「已失效」；不自动迁移 |
| 组合事务任一步失败 | 整体回滚（marks 与 payload 均保持操作前）；返回错误、记日志 |
| 状态库只读/写失败 | 采用/忽略/撤销失败并给出可读提示，状态不变 |
| `clear_ai_cache` | 默认保留 `dupkeep_decision` 行，其他 kind 照常清；`include_decisions=True` 才全清 |
| 旧数据缺 `marks_snapshot` 时撤销 adopted | 拒绝并提示重新运行建议，不重建猜测 |
| 便携配置 DPAPI 解不开 | 非阻塞提示一次 + 去填写；不打印 key/密文；未启用不提示 |
| 健康卡离线/未扫描 | 三列 `—`，不计入曲目合计，摘要展示「可统计」数 |

## 六、分步实施（每步独立 commit，提交前 `python tests/run_all.py` 全绿）

> 所有批次只在本地提交；不 push、不打 tag、不发版。每个 commit 提交前跑 `python tests/run_all.py`；每个批次结束检查 `git diff --stat` 不含 `core/analyzer.py`。

### v2.4-0：任务书与拍板登记（docs only）

- 交付：本任务书；回填 §一 的拍板结果与日期；同步 `docs/project-memory/product/decisions.md`（DEC-xxx，按 project-memory 技能登记）。
- 验收：D-01～D-05 五格均非「待拍板」；若选 B/C 已按 §一 调整范围。否则本批不通过，后续不得开工。

### v2.4-1：Now-3 小修（诚实空值 / 便携提示 / 查询文案）

改动文件：
- `widgets/cockpit_dialog.py`：`_is_countable`、三列 `—`、`last_checked`、摘要格式、`selected_row()` 返回值。
- `core/ai_config.py`：`key_status`、`key_fingerprint`。
- `main_window.py`：`portable_key_bar`、`_check_portable_ai_key`、启动 `singleShot` 调用。
- `app_controllers.py`：`_ai_query` / `_show_query_results` 文案。
- 测试：
  - `tests/test_cockpit_ui.py`：更新旧断言（摘要含「可统计 2 个」）；新增空列表摘要、离线行三列 `—`、`last_checked` 空为 `—`、`selected_row`；`key_status` 四态（不存在的便携/不存在文件/旧明文/`dpapi:` 用 monkeypatch `dpapi.decrypt` 返回空与非空）；`MainWindow._check_portable_ai_key` 在便携+启用+解不开时显示提示条并写本机指纹、二次调用不显示、非便携/未启用不显示、点击「暂不」隐藏、点击「去填写」调用 `on_settings`（mock）；日志不含伪 key/密文。
  - `tests/test_ai_extra_ui.py`：查询输入框/确认/结果/空结果文案断言更新。
- 验收：新增断言全绿；无 schema/核心判定改动。
- 建议 commit：`feat(v2.4-1): 驾驶舱诚实空值、便携AI凭据提示与查询范围文案`

### v2.4-2：Now-1 驾驶舱下钻（只读，不动数据库）

改动文件：
- `widgets/cockpit_dialog.py`：新信号、按钮「打开待处理队列」、健康表/查歌表双击+回车激活、查歌行保存 `rel_path`、`selected_search_target`。
- `app_controllers.py`：`on_cockpit` 改记录 `pending` 并 `accept()`；`exec()` 返回后调 `_apply_cockpit_request`；`on_open` 不再直接切库；扫描中/非在线拒绝；`open_pending` 调 `on_marks`；`open_track` 本地化/`read_track`/`DetailDialog`；日志。
- `widgets/result_table.py`：`select_path(abs_path)`（筛选隐藏时重置筛选后选中滚动）。
- 测试 `tests/test_cockpit_ui.py`：
  - 信号与按钮：`btn_open_pending.click()` 发 `open_pending_requested`；健康表双击/回车发同一信号；查歌表双击发 `open_track_requested(root, rel_path)`；无 rel_path 不发；`selected_search_target`。
  - 模态时序：mock `CockpitDialog.exec` 在函数内点「打开」/「打开待处理队列」/查歌双击，记录函数内 `mw._current_folder` 仍为旧值；`on_cockpit()` 返回后 `mw._current_folder` 变为目标库。
  - 拒绝路径：对离线/未扫描库（及「打开所选」）记录 `QMessageBox` 文案且 `folder` 不变；设置 `w.scan._enumerating=True` 时拒绝并提示扫描中；双击离线行不切换。
  - 查歌目标：当前结果中不存在 → monkeypatch `DetailDialog.exec` 捕获 item，`w._results` 保持空、不触发扫描、`LibraryDB.read_track` 被调用；文件缺失/记录缺失 → 提示且不调 `DetailDialog`；同一库已在结果表 → `select_path` 被调用/行选中。
  - `select_path`：普通/过滤隐藏/不存在三种情况。
- 验收：旧测试「模态内切库」断言按新时序更新；不产生任何写库行为；不改 `core/cockpit.py`。
- 建议 commit：`feat(v2.4-2): 驾驶舱下钻延后切库与只读查歌详情`

### v2.4-3：Now-2 core（决策、marks、事务、只读曲目）

改动文件：
- `core/library_db.py`：`read_track`、`list_marks_by_group`、`delete_mark_for_key`、`list_dupkeep_decisions`、`replace_duplicate_marks`、`restore_marks_snapshot`、`apply_dupkeep_adopt`、`save_dupkeep_decision`、`undo_dupkeep_decision`、`_..._conn` 私有 helpers、`clear_ai_cache(include_decisions=False)`；`begin_batch` 保持不变。
- `core/marks.py`：提取 `build_duplicate_marks`；新增 `reconcile_duplicate_group`；`build_marks` 口径不变。
- `core/dupkeep_decisions.py`（新增，Qt-free）：§5.3.1 全部接口。
- 测试 `tests/test_dupkeep_decisions.py`（新增，独立可运行）：
  1. 唯一映射/同名冲突/不在组成员 → `resolve_keep_member` / `build_suggestion` 返回与错误文案；
  2. `group_key` 校验：组变化后旧决策不生效、`apply_overrides` 不应用；
  3. 采用：写 override、新 keep 旧标记删除、其余成员标记刷新且保留 `status/created/decided_at`、新成员 `pending`、旧 `group_key` 行被清理；
  4. 忽略：不改 keep/override 与 marks，只改 `decision` 并压 history；
  5. 撤销：恢复 `keep/ignored/pending` 与 `decided_at/created`、旧 key 行原样恢复；`history` 为空拒绝；缺快照拒绝；
  6. 多次采用/忽略/撤销逐级回退（含 `adopt A → adopt B → undo → undo` 与 `adopt → ignore → undo → undo`）；
  7. 幂等：重复采用/忽略不新增 history、不重复写；
  8. 组合事务回滚：monkeypatch `LibraryDB._upsert_ai_cache_conn` 抛 `sqlite3.OperationalError`，采用失败后 payload 与 marks 与操作前逐字段一致；
  9. 只读库失败：`PRAGMA query_only=ON` 后采用/忽略/撤销失败、状态不变、返回可读错误；
  10. `clear_ai_cache` 默认保留决策、`include_decisions=True` 全清；
  11. `read_track`：不存在的库返回 `None` 且不创建 `.soniccheck`；已扫描库返回含 `spectrum` 的完整单行；SQLite 损坏抛 `sqlite3.Error`；
  12. 决策路径零副作用：monkeypatch `db.begin_batch`/`db.backup` 为抛错 spy；采用/忽略/撤销仍成功；`batches`/`journal` 无新增行、无新增 `.bak`；音频文件 mtime/内容不变；
  13. `build_duplicate_marks` 与旧 `build_marks` 对同一组输出字段一致（回归）。
- 兼容测试：`tests/test_marks.py`、`tests/test_library_db.py` 等已有套件全绿；`clear_ai_cache` 旧调用无参仍清其他缓存。
- 验收：`python tests/test_dupkeep_decisions.py` 全绿；`SCHEMA_VERSION==5`。
- 建议 commit：`feat(v2.4-3): 重复保留决策核心、单事务写入与只读单曲`

### v2.4-4：Now-2 UI（建议复核 + 控制器 + 刷新应用）

改动文件：
- `widgets/suggestion_review_dialog.py`（新增）：§5.5.1。
- `core/dupkeep_decisions.py`：补 `build_review_rows`（若 v2.4-3 未先放）。
- `app_controllers.py`：`ScanController.refresh_marks` 应用 overrides；`_ai_dupkeep` 缓存 v2/旧缓存降级/异步返回库切换保护；`_show_dupkeep_suggestions` 使用新对话框 + 确认 + 采用/忽略/撤销 + 关闭后刷新 marks；删除旧消息框展示。
- `dev/audit_slots_dynamic.py`、`tests/test_slot_refs.py`：登记新入口/新模块。
- 测试 `tests/test_ai_extra.py` / `tests/test_ai_extra_ui.py`：
  - 真实回复写出的 `dupkeep` 缓存 payload 为 v2，含 `group_key/keep_rel/members[].rel_path`；缓存命中不再请求模型；
  - 手工写入 v1 旧缓存（无 group_key/rel_path）→ 不被当作可采纳建议、触发重新请求、新结果覆盖为 v2；损坏 JSON 同样；
  - 缓存组 key/成员与当前组不一致 → 失效不采用；
  - 同名冲突：两个子目录同名成员，AI 返回 `01.flac` → 复核行 `status_key="conflict"`、`adoptable=False`；绕过 UI 调 `adopt_suggestion` 被拒且不写决策；
  - `SuggestionReviewDialog`：表头/7 列、按钮启用逻辑（采用对 conflict/legacy 禁用、撤销仅 history 非空启用）、点击发信号带正确 row/group_key、不交互数据库；
  - 控制器接线：mock `SuggestionReviewDialog.exec` 发出 `adopt_requested` + mock `QMessageBox.question` 返回 Yes → 决策落库、marks 更新、二次确认文案含「不会移动…文件」；再发 `undo_requested` 恢复原标记；组已变化时警告且不写库；
  - `ScanController.refresh_marks(with_groups=True)` 在采用后把 clear 成员的 duplicate 标记指向新 keep 且保留原状态。
- 验收：上述测试全绿；旧 `test_ai_extra_ui.py` 中消息框断言替换为新对话框断言；`python dev/audit_slots_dynamic.py` 无异常。
- 建议 commit：`feat(v2.4-4): 重复保留建议复核、采用忽略撤销与标记协调接线`

### v2.4-5：收尾（文档 / 版本 / 门禁 / 记忆）

- `main_window.py`：`APP_VERSION = "2.4.0"`；确认没有其他硬编码版本断言失败（同步测试）。
- 文档更新：
  - `docs/design/STATE_LIBRARY.md`（新 DB 方法、只读 `read_track`、`clear_ai_cache` 保护、单事务组合）；
  - `docs/design/DATA_MODEL.md`（`ai_cache` 新增 kind `dupkeep_decision` 及 payload v2；schema 仍 5）；
  - `docs/design/MARKS.md`（重复组快照/协调口径、旧状态保留）；
  - `docs/design/AI_ASSIST.md`（建议缓存 v2、旧 v1 不可采用、采用/忽略/撤销语义、不移动文件）；
  - `docs/design/MULTI_LIBRARY.md`（驾驶舱下钻、诚实空值、便携换机提示）；
  - `docs/design/ARCHITECTURE.md`（新增 `core/dupkeep_decisions.py`、`widgets/suggestion_review_dialog.py` 一行）；
  - `docs/release/release_notes_v2.4.0.md`（新增能力、schema 仍 5、换机需重填 key、NL 查询仅当前扫描结果、降级 v2.3.0 打开不重置但清 AI 缓存会丢决策）；
  - `docs/INDEX.md`（规划/当前状态行、本任务书归档指针）；
  - `README.md` 若含版本/功能清单则同步；
  - 按 project-memory 技能回写 `sessions/`、`tasks/current.md`、`decisions`（D-01～D-05 拍板登记）；本任务书移入 `docs/tasks/archive/`。
- 全量门禁：见 §七；记录结果到 §十 落地记录。

## 七、验收标准（可执行）

```bash
python tests/run_all.py
# 期望：28 个测试套件全绿（新增 tests/test_dupkeep_decisions.py）

python tests/test_dupkeep_decisions.py
# 期望：所有 check 通过、退出码 0

python tests/test_cockpit_ui.py
python tests/test_ai_extra.py
python tests/test_ai_extra_ui.py
# 期望：退出码 0

python dev/audit_slots_dynamic.py
# 期望：新增入口全部被执行，无异常/无失败

python -c "from core.library_db import SCHEMA_VERSION; from core.analyzer import ENGINE_VERSION; assert (SCHEMA_VERSION, ENGINE_VERSION) == (5, 1); print('invariants ok')"
# 期望：invariants ok

git diff --stat 3516921 -- core/analyzer.py
# 期望：无输出（analyzer 零改动）
```

验收清单（逐项勾选，全部满足才可收尾）：

- [x] D-01～D-05 已拍板并回填 §一 与 `product/decisions.md`。
- [x] `tests/test_dupkeep_decisions.py` 覆盖 §六 v2.4-3 所列 13 类场景并全绿。
- [x] `tests/test_cockpit_ui.py` 覆盖诚实空值、摘要、两个新信号、按钮/双击/回车、离线拒绝、扫描中拒绝、查歌只读详情、模态期间 `set_folder` 未被调用、`select_path` 三种情况。
- [x] `tests/test_ai_extra.py` / `test_ai_extra_ui.py` 覆盖缓存 v2 字段、v1 旧缓存拒绝、组 key/成员校验、同名冲突、复核对话框按钮状态/信号、控制器采用→撤销闭环。
- [x] 决策路径无 `begin_batch`/`backup`/`upsert_mark`/`set_mark_status`/`set_ai_cache` 调用；测试 spy 证明无批次新增、无 `.bak` 新增。
- [x] 单事务回滚测试通过：注入 `_upsert_ai_cache_conn` 异常后 payload 与 marks 均保持原状。
- [x] `read_track` 对不存在库返回 `None` 且不创建目录；已有库返回含 `spectrum` 的完整记录。
- [x] `clear_ai_cache()` 默认保留决策；`include_decisions=True` 才全清。
- [x] `SuggestionReviewDialog` 不写库、不碰文件系统；采用前二次确认文案含不移动/不改名/不删除。
- [x] 便携提示：四态 `key_status` 正确、同配置本机只提示一次、换机状态文件为空会提示、日志无 key/密文。
- [x] 查询输入/确认/结果/空结果文案均含「当前扫描结果（仅已分析成功的曲目）」。
- [x] UI 冒烟三条主路径在夹具库走通：① 驾驶舱（在线/未扫描/离线）→ 待处理队列；② 查歌 → 定位/只读详情；③ AI 建议 → 采用 → 待处理队列标记变化 → 撤销恢复原状态（含 `keep/ignored/pending` 与 `decided_at`）；扫描中下钻被拒绝。
- [x] 不变量：`core/analyzer.py` 零改动；`SCHEMA_VERSION=5`；`ENGINE_VERSION=1`；测试前后音频文件内容/mtime 不变；无文件移动/删除。
- [x] `APP_VERSION=2.4.0`；设计文档、发布说明草稿、`INDEX.md`、记忆文档已更新；任务书已移入 `docs/tasks/archive/`。
- [x] 未 push、未打 tag、未发版；发版动作单独等用户批准。

## 八、风险与回退

| 风险 | 影响 | 缓解 / 回退 |
|---|---|---|
| 组合事务中 marks 协调出错 | 只影响 `.soniccheck/library.db` 的 marks 表，不动音频；最坏重扫可重建标记但决策需重做 | 独立 v2.4-3 commit、单事务、先写测试、采用前窗口快照；revert v2.4-3/4 回 v2.3.0 行为 |
| 旧 v1 缓存被误当可采纳 | 可能写错保留项 | v2 校验 `group_key/members/keep_rel`，旧缓存只入 `todo` 重算；同名冲突禁用采用；测试锁定 |
| 模态时序遗漏 | 在 `exec()` 内切库导致主窗结果与对话框状态错乱 | 控制器只记录 `pending`，`exec()` 返回后统一 `_apply_cockpit_request`；mock exec 断言模态内 `set_folder` 零调用 |
| 撤销丢失人工状态 | `keep/ignored` 被重置为 `pending` | `history` 每级带 `marks_snapshot`，恢复含 `status/created/decided_at`；缺快照拒绝撤销 |
| 误删用户决策 | 「清空 AI 缓存」抹掉决策 | `clear_ai_cache(include_decisions=False)` 默认保护 + 测试；发布说明写明降级 v2.3.0 的缓存清理风险 |
| 旧组 marks 残留 | 队列出现幽灵待处理 | 按 `group_key OR rel_path IN scope_rels` 替换；测试覆盖旧 key 行清理与恢复 |
| 重复提示打扰 | 每次启动弹提示条 | 本机 `portable_key_notice.json` 按指纹只自动提示一次；换机重新提示；不阻塞启动 |
| 回退到 v2.3.0 | 同一库可打开、schema 5 无隔离重建；但 v2.3.0 会把决策行当普通缓存，清 AI 缓存会清掉决策 | 发版说明写明；如需回退先备份 `.soniccheck/library.db` |

## 九、依赖与后续接口约定

- **前置**：D-01 拍板并完成 v2.3.0 发版（push/tag/打包/Release）后开工 v2.4-1；若 D-01 选 B/C，按 §一 调整。
- **外部条件**：本机 Windows PowerShell + `C:/Program Files/Python311/python.exe`；测试使用临时目录与 `SONICCHECK_CONFIG_DIR` 隔离，不碰真实配置；无网络依赖。
- **留给 v2.6 的接口约定（本版不实现）**：
  - `begin_batch(kind, summary="", backup=True)` 将在 v2.6 增加 `backup` 参数；`decide` 类批次调用时传 `backup=False`，文件操作类批次保持默认备份；v2.4 不改其签名，决策路径不调用。
  - v2.6 建 `decision_log` 后，将 `ai_cache(kind='dupkeep_decision')` 行迁移为决策记录（当前态迁为最新一条，`history` 压成 `before_json`，不逐条回放），迁移后删除旧键并让 `clear_ai_cache()` 恢复全清；迁移前必须备份。
  - `SuggestionReviewDialog` 新增文件加入 `test_slot_refs.LOCAL_FILES`；`dev/audit_slots_dynamic.py` 保持覆盖新入口。
- **不改动**：`docs/tasks/ROADMAP_v2.4-v3.0.md` 与 `DECISIONS_v2.4-v3.0.md` 的 v2.5+ 章节；`docs/skill/` 用户自放目录不提交。

## 十、落地记录（实现时逐批填写）

| 批次 | commit | 门禁结果（run_all / audit） | 备注 |
|---|---|---|---|
| v2.4-0 | `c2ea280` | 仅文档/决策（未改代码） | 拍板回填、任务书定稿 |
| v2.4-1 | `edaec4d` | 27 套件（当时基线）全绿 | 诚实空值 / 便携凭据诊断与提示 / 查询范围文案 |
| v2.4-2 | `f664728` | `test_cockpit_ui.py` 72/72；27 套件全绿 | 模态退出后统一切库；查歌只读详情；`select_path` |
| v2.4-3 | `b590cd7` | `test_dupkeep_decisions.py` 73/73；28 套件全绿 | 决策 core / 单事务 / marks 协调 / `read_track` |
| v2.4-4 | `a58ad4b` | `test_ai_extra_ui.py` 57/57；28 套件全绿；audit 54 入口无异常；slot_refs 通过 | 复核对话框 / 缓存 v2 / 采用忽略撤销 / 巡检登记 |
| v2.4-5 | 收尾提交（本文件所在提交） | `tests/run_all.py` 28 套件全绿；`dev/audit_slots_dynamic.py` 54 入口无异常；`SCHEMA_VERSION=5`、`ENGINE_VERSION=1`；`git diff --stat 3516921 -- core/analyzer.py` 无输出 | 版本号 / 设计文档 / 发布说明草稿 / 记忆回写 / 归档 |

- UI 冒烟记录（日期 / 夹具库 / 三条路径结果 / 扫描中拒绝）：2026-12-21 自动化 offscreen 测试在临时夹具库走通——`test_cockpit_ui.py` 覆盖 ① 驾驶舱（在线/未扫描/离线，诚实空值/摘要）→ 模态结束后切库并调 `on_marks`、② 查歌 → `select_path`/`read_track` 只读详情、扫描中下钻被拒（提示「扫描中，请稍后再试」）、模态内 `set_folder` 零调用；`test_ai_extra_ui.py` 覆盖 ③ AI 建议 → 复核采用二次确认 → marks 指向新 keep（保留原人工状态）→ 撤销按快照恢复 `ignored` 与 `decided_at` 且音频文件内容/mtime 不变；另验证异步回调切库丢弃、组变化警告、同名冲突禁用与绕过拒绝。
- 遗留问题与后续（v2.5 / v2.6 待办）：v2.3.0 与 v2.4.0 的 push / tag / 打包 / GitHub Release 均待用户另行批准；Gitee 端继续暂缓；v2.6 再评估 `decision_log` 迁移与 `begin_batch(backup=False)`；v2.5 跨库账本/查重未开工（按 ROADMAP_v2.4-v3.0.md）。