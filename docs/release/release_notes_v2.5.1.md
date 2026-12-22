# SonicCheck v2.5.1 发布说明（补档版）

> 状态：**已发布（2026-12-22，GitHub Release 主发布；AtomGit 国内镜像代码/标签已同步、Release 与附件已上架）**。
> **补档说明**：v2.5.0 的 GitHub Release 在不可变发布模式下未附安装包，发布后附件与 tag 均不可修改；按「tag 永不复用」纪律，本版 **v2.5.1 为补档版**——代码与 v2.5.0 完全相同，仅版本号与发布物料更新；请下载下方 `SonicCheck_v2.5.1_win64.zip`。v2.5.0 的 GitHub Release 保留作历史记录（无 zip 附件）。
> 本版主题：**「跨库版」**——一次看多个库，**跨库自然语言只读查询** + **跨库重复候选只读发现与逐库处置**。
> **不变量**：判定口径未变（`core/analyzer.py` 零改动，`ENGINE_VERSION` 仍为 1），
> 状态库 schema 未变（`SCHEMA_VERSION` 仍为 5）；一个曲库一个 `library.db`，绝不合并；
> 跨库扫描/查询只读状态库，不自动计算全量 hash / 声纹。

---

## 🔎 跨库自然语言查询（M1，v2.5-1 ～ v2.5-3）

- **驾驶舱新增「AI 语义筛选…」**：在「跨库查歌」区输入自然语言查询句（如「两库里所有假无损且评分低于 60 的 FLAC」），
  模型只把查询句翻译成结构化过滤条件；**只发送查询句与字段说明，不发送曲目数据/路径**，经预算检查与确认后执行
- **本地只读过滤范围**：只查已登记在线曲库中「已扫描」的曲目（只读各库 `library.db.tracks`）；
  结果摘要分开统计：`已搜索 N 个在线库 / M 首；离线 X；未扫描 Y；读取失败 Z`，离线/未扫描/读取失败明细在 tooltip
- **过滤器等价**：从 `apply_natural_query` 抽离出 `core/query_filters.py`，单库与跨库共用同一套过滤语义
  （keyword / title / artist / album / format / is_fake / 评分 / DR / cutoff / 时长 / 升频 / 缺标签 / limit 1..500）；
  跨库 keyword 追加曲库名命中；单库入口行为保持逐条等价
- **后台只读执行**：`_CrossQueryWorker` 在独立线程调用 `query_across_libraries_filtered`，取消用 `threading.Event`，
  结果回主线程填表；未扫描曲库不再计入已搜索
- **AI 翻译缓存**：沿用 `query_cache_key(query)` + 当前库 `ai_cache(kind='query')`；仅当当前目录已有健康状态库时读写，
  **绝不为了缓存新建库/目录**；缓存命中时不再请求 AI；AI 未配置 / 超预算 / 解析失败 / 请求异常均给可读提示，不执行查询

## 🧬 跨库重复候选：分层证据只读发现（M2，v2.5-4）

- **证据分层**：`hash（哈希一致） > signature（内容签名一致） > fingerprint（声纹相似 N%） > weak_name（同名弱候选）`；
  高置信默认展示，弱同名默认隐藏
- **严格缓存校验**：
  - hash：`content_hash` 非空 + `hash_algo == blake2b` + `hash_size == size` + `hash_mtime ≈ mtime`，按 `(algo, hash)` 精确分桶，仅取跨库对；
  - signature：沿用单库去重的内容签名容差（时长 ±0.3s / DR ±0.2 / 相关度 ±0.01 / 截止 ±50Hz），
    **不按 size/quick_hash 预筛**，按时长滑动窗口只比跨库对，设候选对上限并支持取消；
  - fingerprint：校验 `fp_version / fp_size / fp_mtime / 非空`，有效缓存超过 `CROSS_FP_MAX`（默认 10000）时跳过全量声纹比对并在结果说明；
    证据带相似度数值；
  - weak_name：同名（缺标签用去质量后缀文件名）且时长差 ≤5s 才进入独立弱组，排除泛化名（如 `01`），**不进高置信组**
- **stale 保护**：磁盘 stat 缺失或 `size/mtime` 与上次扫描记录不一致的成员标 `stale`，界面显示「文件已变化，请重新扫描」并禁止处置
- **只读与边界**：只读各库状态库缓存、不读 `spectrum`、不自动计算全量 hash/声纹；离线/未扫描/坏库/坏 JSON 均单独计数不抛错；
  候选组数上限 200（超出提示截断）、取消/达到比较上限标部分结果

## 🗂️ 跨库查重对话框与逐库处置（M2，v2.5-5）

- **独立对话框** `CrossDupDialog`（纯视图，不访问文件系统、不写库）：
  - 组行 + 成员行 7 列：`曲库 / 歌名 / 歌手 / 格式 / 时长 / 证据 / 路径`；组行显示最高证据（多证据并列），成员行显示中文证据标签；
  - 顶部固定声明 **「证据基于上次扫描缓存」**；范围摘要列明在线库/曲目/离线/未扫描/读取失败；
  - 按钮：`扫描候选 / 取消扫描 / 打开所在库 / 查看详情 / 在该库移入隔离区… / 关闭`；
  - 复选「显示弱同名候选（仅参考）」默认不勾选；弱同名、stale、隐藏成员均禁用隔离按钮且不发请求；
  - 扫描在 `_CrossDupWorker` 后台线程执行，可取消；扫描中禁用打开/隔离
- **逐库确认，绝不跨库移动**：
  - 处置前硬校验：安全模式拒绝（不移动不写库）；扫描中拒绝；弱同名/非高置信拒绝；stale 拒绝；
    目标曲库须在线且状态库可写（目录/文件权限 + SQLite `BEGIN IMMEDIATE` 回滚探测）；
    成员 `rel_path` 必须为相对路径且 `resolve()` 后仍在目标曲库根内（拒绝绝对路径/越界/符号链接）；
    处置前再次实时 stat 与状态库 `size/mtime` 比对，不一致提示重新扫描
  - 按所属曲库分组，逐库弹出确认框：**「将把以下 N 个文件移入 <曲库名>/_待清除/；不删除，可在该库撤销；其他曲库不受影响。」**
    并提示确认后切换曲库会清空当前界面结果
  - 确认后才切换曲库 → `_open_library()` 再确认状态库可用 → 复用既有 `_run_quarantine` 移入**该库** `_待清除/` 并写 journal / 还原清单；
    每库独立 batch 与 restore map，可在该库「还原清除」或「撤销上一批」；其他曲库的文件与状态库完全不变
  - 驾驶舱「跨库查重…」与对话框的打开库/隔离请求均在模态 `exec()` 返回后处理，模态期间不切库

## 🧹 其他

- 设计文档：新增 `docs/design/CROSS_LIBRARY.md`，同步 `MULTI_LIBRARY.md` / `AI_ASSIST.md` / `ARCHITECTURE.md`；
- 新增/扩展测试：`tests/test_cross_query.py`（48 项）、`tests/test_cross_dupes.py`（22 项）、`tests/test_cross_ui.py`（43 项）；
  登记 `tests/test_slot_refs.py` 新类与 `dev/audit_slots_dynamic.py` 新入口；
- 门禁：`tests/run_all.py` **31 套件全绿**；`dev/audit_slots_dynamic.py` **56 入口无异常**；
  `test_slot_refs.py` 槽链静态审计通过（28 类 287 方法）；
  `SCHEMA_VERSION=5`、`ENGINE_VERSION=1`、`core/analyzer.py` 零改动；
- 任务书归档：`docs/tasks/archive/TASK_批8_v2.5跨库版.md`。

---

## 📦 升级说明

- 判定口径未变（`ENGINE_VERSION` 仍为 1），状态库 schema 仍为 5，无需迁移；
- 一个曲库一个 `<曲库根>/.soniccheck/library.db` 保持不变，跨库查询与查重不合并、不新建空库；
- 跨库查重默认复用上次扫描缓存中的 hash / 内容签名 / 声纹证据，**不会自动全量计算 hash / 声纹**；
  需要更新的证据请先在对应曲库重新扫描或采集声纹指纹；
- 逐库隔离只移动目标曲库的文件到该曲库 `_待清除/`，不删除；可在该库「还原清除」或「撤销上一批」；
- 本版不新增第三方运行依赖。

## ⚠️ 已知问题与边界（如实列出）

- 跨库查重结果**基于上次扫描缓存**：缓存版本/大小/mtime 不符时不产生对应证据；磁盘已变化的成员标 stale 并禁止处置；
- 声纹全量比对受 `CROSS_FP_MAX`（默认 10000 条缓存）限制，超过时跳过并在结果说明；本版不提供「按需核实所选候选」按钮
  （`verify_pair_hashes` 仅预留接口说明）；
- 内容签名候选对与弱同名候选对设上限，极端同质曲库可能只返回部分候选并提示；
- 跨库查重只查在线已扫描曲库；离线/未扫描/读取失败不参与并在摘要单独计数；
- 当前目录没有状态库时不缓存 AI 翻译结果（不新建库）；有状态库时缓存写在当前库 `ai_cache`；
- 弱同名仅表示歌名/文件名相同，内容未经验证，仅作参考且始终不可处置；
- 逐库隔离会切换到目标曲库并清空当前界面结果（确认框已明示）；每库分别确认、分别记账；
- 发版包装（PyInstaller zip）与本地冒烟已完成；GitHub Release 已发布并附 `SonicCheck_v2.5.1_win64.zip`；AtomGit 国内镜像代码/标签已同步，Release 已创建并上传同名同 SHA256 附件（附件 id `472170`，直链 HTTP 200、Content-Length 一致）。

## 📥 下载

| 文件 | 说明 |
|---|---|
| **SonicCheck_v2.5.1_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置（171,955,067 bytes；SHA256 `a8153725806aa19be5b22a5a4e576e58f0aafbae3b45bea51a6b02be75ce1e51`） |

> 完整更新历史见各版 `docs/release/release_notes_*.md`。