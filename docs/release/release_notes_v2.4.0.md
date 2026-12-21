# SonicCheck v2.4.0 发布说明（草稿）

> 状态：**草稿（本地完成，未推送 / 未打 tag / 未发布）**。发布前请按实际打包结果核对资产大小与 SHA256。
> 本版主题：**「把发现接到决定」**——驾驶舱下钻到待处理队列/曲目，AI 重复组保留建议可复核、采用、忽略、撤销。
> **不变量**：判定口径未变（`core/analyzer.py` 零改动，`ENGINE_VERSION` 仍为 1），
> 状态库 schema 未变（`SCHEMA_VERSION` 仍为 5）；AI 仍只建议不执行文件操作。
> 注：本版包含尚未单独发版的 v2.3.0「多库驾驶舱 + AI 加餐」全部能力；从 v2.2.0 升级的说明见下。

---

## 🧭 驾驶舱下钻（v2.4-2）

- 曲库驾驶舱健康表新增「打开待处理队列」：模态对话框只记录请求，关闭后再校验并切库，
  直接打开该库的待处理队列；扫描进行中明确拒绝，不静默切库
- 查歌结果双击/回车激活：切库并 `select_path` 定位曲目；若当前结果表没有该曲目，
  用 `LibraryDB.read_track()` 只读重建详情对话框（含频谱等完整记录），**不自动扫描、不创建状态库**
- 离线 / 未扫描 / 读取失败的下钻给出可读提示；模态期间 `set_folder` 零调用（退出后统一执行）
- 结果表 `select_path(abs_path)` 支持三种定位情况：命中当前结果、切库重建后定位、找不到提示

## 🤖 AI 重复组保留建议：复核 → 采用 → 撤销闭环（v2.4-3 / v2.4-4）

- **新复核对话框** `SuggestionReviewDialog`（纯视图，不写库、不碰文件系统）：
  7 列（组 / 成员 / AI 建议保留 / 置信度 / 理由 / 当前保留 / 状态），按钮「采用 / 忽略 / 撤销 / 关闭」；
  仅 `pending` 可忽略、`adopted` 可忽略/撤销，`conflict` / `legacy` / `stale` 禁用采用
- **采用**：二次确认（正文明确「只改保留项与待处理标记，不会移动、删除或改名任何文件。」）后，
  设为该组保留项并单事务协调重复标记；**忽略**只记人工忽略决策；**撤销**按 `history` 快照恢复
  采用前的 `keep/ignored/pending` 与 `decided_at`，最多保留 32 级
- **缓存 v2**：`dupkeep` 建议 payload 带 `version=2 / group_key / keep_rel / members[].rel_path / conflict`；
  旧 v1 缓存、损坏 JSON、组成员/组 key 不一致均判失效，不可采用，只触发重算并覆盖；取消确认时日志提示
  「检测到旧版/失效建议缓存，需重新运行建议」
- **同名冲突保护**：同组两个 `01.flac` 时 AI 仅回文件名无法唯一定位 → 行标「同名冲突，需手工处理」、
  `adoptable=False`、按钮禁用；绕过 UI 调 `adopt_suggestion` 也被拒且不写决策
- **决策存储**：`ai_cache(kind='dupkeep_decision')`（schema 仍 5），与建议缓存共用表但 `clear_ai_cache()`
  默认保留决策，仅 `include_decisions=True` 才全清；决策路径不调用 `begin_batch/backup/upsert_mark/
  set_mark_status/set_ai_cache`，单连接单事务写入，失败整体回滚，不产生批次与 `.bak`
- **扫描刷新**：`refresh_marks(with_groups=True)` 在重复组检测后先应用已采用 overrides 再生成标记，
  刷新理由时保留已有人工状态
- **控制器保护**：异步回调前校验曲库未切换，否则丢弃过期建议；复核期间组变化警告
  「重复组已变化，请重新运行建议」且不写库；关闭后按 `db.list_marks()` 刷新主表

## 🩹 诚实空值与可用性小修（v2.4-1）

- 驾驶舱离线 / 未扫描 / 读取失败时统计数字显示 `—`（不再显示误导性的 `0`），摘要显示「可统计 N 库」
- **便携换机 AI 凭据提示**：`ai_config.key_status()` 四态（`no_portable/missing/ok/undecryptable`）+
  指纹 `blake2b` 摘要；换机解不开 key 时主窗口显示非阻塞提示条与「去填写」，同一配置指纹在每台机器
  只自动提示一次；日志绝不输出 key 或密文
- 自然语言查询输入提示、预算确认、结果与 0 命中文案统一声明
  「当前扫描结果（仅已分析成功的曲目）」

## 🧹 其他

- 设计文档同步：`STATE_LIBRARY.md` / `DATA_MODEL.md` / `MARKS.md` / `AI_ASSIST.md` /
  `MULTI_LIBRARY.md` / `ARCHITECTURE.md`；新增 `docs/tasks/archive/TASK_批7_v2.4闭环版.md`
- 新增/扩展测试：`tests/test_dupkeep_decisions.py`（73 项）、`test_cockpit_ui.py`（72 项）、
  `test_ai_extra_ui.py`（57 项）、`test_ai_extra.py`（49 项）
- 门禁：`tests/run_all.py` **28 套件全绿**；`dev/audit_slots_dynamic.py` **54 入口无异常**；
  `test_slot_refs.py` 槽链静态审计通过（新增 `widgets/suggestion_review_dialog.py` 登记）；
  `python -c "from core.library_db import SCHEMA_VERSION; from core.analyzer import ENGINE_VERSION; assert (SCHEMA_VERSION, ENGINE_VERSION) == (5, 1)"` 通过；
  `git diff --stat 3516921 -- core/analyzer.py` 无输出

---

## 📦 升级说明

- 直接覆盖解压，原有 QSettings / AI 配置 / 曲库状态库沿用；
- 判定口径未变（`ENGINE_VERSION` 仍为 1），状态库 schema 仍为 5，无需迁移；
- **便携模式换机后需重新填写 AI key**：DPAPI 密文绑定当前 Windows 用户，换机解不开属预期，
  应用会给出一次非阻塞提示条，从「AI 设置…」重填即可；
- **自然语言查询仅作用于当前扫描结果**（只含 `STATUS_DONE` 已分析成功的曲目），不跨库查询；
- 本版不新增第三方运行依赖。

## ⚠️ 已知问题（如实列出）

- **降级到 v2.3.0 的风险**：同一状态库可正常打开（schema 5 无隔离重建），但 v2.3.0 不认识
  `dupkeep_decision` 决策行，会把它当普通 AI 缓存；在 v2.3.0 里执行「清空 AI 缓存」会**连同决策一起清掉**。
  降级前请先备份 `.soniccheck/library.db`，或避免在旧版清 AI 缓存
- 同名冲突的重复组只提示「需手工处理」，不自动猜保留项；需用户自行在待处理队列决定
- 重复组快照最多保留 32 级撤销，超过后最早的一级不可再撤销
- 多模态灰区裁决需要模型支持图片输入；不支持时该功能记日志降级，其他 AI 功能照常
- 驾驶舱下钻不自动扫描目标库；目标库未扫描/离线时只提示，需用户先扫描或重新连接介质
- 便携模式配置随曲库目录走，但 API key 密文不跨机可解；本版不做便携凭据加密方案
- Gitee 端发行版继续暂缓（v2.1.0 未补发、v2.1.1 / v2.2.0 / v2.3.0 / 本版暂缓，按既有拍板）
- 发版动作（push / tag / 打包 / GitHub Release）待用户另行批准；v2.3.0 的发布动作同样待批准

## 📥 下载（待发布时打包填写）

| 文件 | 说明 |
|---|---|
| **SonicCheck_v2.4.0_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置（181,551,802 bytes；SHA256 `497b56f8e54c2dc6256d3c7584f31696fd7fad193f2fcd76b11225090c990fb1`） |

> 完整更新历史见各版 `docs/release/release_notes_*.md`。