# AI 辅助：灰区裁决、命名建议、整库顾问与 AI 加餐（批 2 + v2.3.0 E）

> 一句话：本地规则先结案，**只有规则拿不准的灰区才送 AI**；AI 只给建议，
> 不执行、不进判定口径。
> 代码位置：`core/ai_advisor.py`、`core/ai_client.py`、`core/ai_budget.py`、
> `core/ai_config.py`、`core/dpapi.py`、`core/spectrum_png.py`；接线在 `app_controllers.py`、
> `widgets/settings_dialog.py`、`widgets/result_table.py`、`widgets/marks_dialog.py`。

## 一、目标与非目标

**目标**

- **省 token**：这是功能存在的理由——工具把流程固化，用户不必每次写提示词；
- 用户**自带 API**（OpenAI 兼容端点，覆盖 DeepSeek / 通义 / Kimi / 本地 Ollama）；
- AI 结论可复用（缓存），同一文件不问第二次；
- 预算透明：先算后花，超上限拒绝。

**非目标（铁律）**

- **AI 只建议不执行**：结论写缓存，不改文件、不改判定、不改评分
  （定位等同 `upscale_hint`，DEC-001 冻结口径零改动）；
- 不做「让 AI 直接整理曲库」——那既贵又不可控；
- 不把音频内容 / PCM 送给模型：文本能力只送结构化指标；多模态灰区裁决只额外送
  由 256 点频谱概要渲染出的 PNG 图，不送音频本体。

## 二、省 token 的三道闸

### 闸一：本地灰区预筛（零 token）

`core/ai_advisor.is_grey(item) -> (是否灰区, 原因)`：

| 条件 | 结果 | 原因常量 |
|---|---|---|
| `detail.insufficient`（静音/过短） | **不送** | 数据不足，无有效指标 |
| `upscale_hint` 非空 | 送 | `GREY_UPSCALE` |
| 判假无损且截止 ≥ `18000` | 送 | `GREY_WEAK_FAKE`（高码率有损，痕迹弱） |
| 判假无损且截止 < `18000` | **不送** | 证据充分 |
| 未判假，截止 ∈ `[19000, 21000)` 且 `0 < DR < 8` | 送 | `GREY_BORDER` |
| 其余 | **不送** | 本地结论明确 |

**为什么是这些**：README 承认的已知局限正是「320kbps MP3 截止常在 20-20.5kHz、
断崖微弱」——那是 AI 该帮忙看的部分；明确的真/假无损本地已经够准。

`split_grey(items)` 返回 `(灰区列表, [(item, 原因)])`。
**实测**：4 个样本（2 明确 + 2 灰区）只请求 2 条。

### 闸二：紧凑指标行

`metric_line(item, idx)` —— 每首**一行**结构化指标：

```
#0 | 格式=FLAC 44100Hz/16bit 900kbps | 时长=3:02 | 截止-60dB=19800Hz |
断崖=无 | DR=9.5 | 相关=0.42 | 峰值=-2.1dB | 评分=73 | 本地判定=假无损 |
标签=歌名/歌手 | 文件名=xxx.flac
```

**实测约 50 token**（145 字符）——不送 PCM、不送整段频谱。

### 闸三：批量 + 缓存

- 一次请求送 `cfg.batch_size` 条（默认 25），**共享同一段系统提示词**
  （利于 prompt caching）；
- 结论写 `ai_cache`，键绑定输入版本：

| 能力 | 缓存键 | 输入变了 |
|---|---|---|
| 灰区裁决 | `verdict:{rel_path}:{size}:{int(mtime)}` | 文件变了 → 重新问 |
| 多模态灰区裁决（v2.3.0 E） | 复用 `verdict:...`（payload 标 `multimodal: True`） | 文件变了 → 重新问 |
| 命名建议 | `naming:{rel_path}:{stem}` | 文件名变了 → 重新问 |
| 整库顾问 | `brief:{统计摘要 JSON}` | 统计变了 → 重新问 |
| 重复组保留建议（v2.3.0 E） | `dupkeep:{组签名 blake2b-16}`（组标签+成员技术字段） | 成员或指标变了 → 重新问 |
| 自然语言查询（v2.3.0 E） | `query:{规范化查询句 blake2b-16}` | 查询句变了 → 重新问 |

**实测**：二次裁决全部命中缓存，**零请求**。

## 三、六项能力（批 2 三项 + v2.3.0 E 三项）

### 能力一：灰区音质裁决

- 请求：`build_verdict_messages(items, reasons)` → system（固定）+ user（指标行 + 灰区原因）；
- 要求模型只输出 JSON：
  `{"verdicts":[{"id":0,"verdict":"fake|true|uncertain","confidence":0.0-1.0,"reason":"≤60字"}]}`；
- 系统提示词写明引擎口径与判据提示，并强调「拿不准就给 uncertain，不要硬猜」；
- 解析 `parse_verdict_reply(content) -> {id: {verdict, confidence, reason}}`：
  - 非法 `verdict` → 降级 `uncertain`；非法置信度 → 0；置信度夹到 `[0,1]`；
  - 缺 `id` 的条目丢弃；`reason` 截断 120 字；
  - **解析不出任何结论 → 抛 `AIError`**（宁可整批失败也不猜）；
- 落库：`ai_cache`（`kind='verdict'`，payload 含 `grey_reason`）；
- 呈现：待处理队列的「AI 建议」列。

### 能力二：文件名规范化建议

- 请求：`build_naming_messages(items)` —— 每行「文件名 + 标签歌名 + 标签歌手」；
- 规则：格式「歌手 - 歌名」、保留原语言、feat. 统一、去多余括号与码率后缀；
- 解析 `parse_naming_reply` → `{id: {name, confidence}}`（空名丢弃）；
- **执行**：`app_controllers._apply_naming_suggestions` 把建议做成**改名计划**
  → `RenameDialog` 预览 → 确认后走**统一改名执行链**（`_run_rename_plan`）：
  - 用 `build_rename_plan(items, stem_fn=...)` 复用撞名 / 歌词跟随 / 跳过规则；
  - 建议名先 `sanitize_filename()`（AI 给的名字可能含 Windows 非法字符）；
  - 质量标记按本次判定重新加（`apply_mark`）；
  - journal 记账（`ACTION_RENAME`），可撤销。

> **改名永远只有一条执行路径**——AI 只是「建议名」的来源，安全性不打折。

### 能力三：整库整理顾问

- 请求：`build_brief_messages(stats)` —— **只送统计摘要**（`library_stats()`：
  总数、假无损数与占比、均分、P10/P50、格式分布、升频提示数、数据不足数、缺标签数），
  **不送逐首数据**；
- 解析 `parse_brief_reply` → `[{title, detail, priority}]`（空标题丢弃、优先级校验）；
- 呈现：`QMessageBox` + `setDetailedText`（按优先级排序的行动清单）；
- 缓存：统计摘要未变 → 直接用缓存，不重复请求。

### 能力四：多模态灰区裁决（v2.3.0 E，菜单 `verdict_image`）

- 范围：`split_grey(items)` 命中灰区且 `detail.spectrum` 非空的样本（无频谱的计数并跳过）；
- 渲染：`core/spectrum_png.py:render_spectrum_png(spectrum_bytes, cliff_freq, cutoff_60db)`——
  纯标准库 `zlib/struct` 编码 RGB PNG（512×256），深色背景、对数频率网格 20Hz–24kHz、
  纵轴 -100..0dB；黄线 `(255,205,40)` 为 -60dB 截止、红线 `(255,70,70)` 为断崖频率；
  空/坏字节串也返回合法 PNG；
- 请求：`build_multimodal_verdict_messages(item, why, png_bytes)`——system 为
  `_VERDICT_SYSTEM + 频谱图说明`；user content 为列表：
  指标文本行 + `{"type":"image_url","image_url":{"url":"data:image/png;base64,..."}}`；
- 解析复用 `parse_verdict_reply`；落库写 `ai_cache(kind='verdict')`，payload 标
  `"multimodal": True` 与 `grey_reason`（队列「AI 建议」列可见）；
- 需要支持图片输入的模型；模型不支持时 HTTP 错误经 `AIError` 记日志降级，其他功能照常。

### 能力五：重复组保留建议（v2.3.0 E，v2.4.0 复核闭环，菜单 `dupkeep`）

- 请求：`build_duplicate_messages(groups)`——每组「组标签 + 成员数」，每成员一行紧凑技术行
  （文件名/格式/采样率位深/截止/断崖/DR/相关/峰值/评分/本地判定）；
- 要求模型只输出 `{"groups":[{"id":0,"keep":"文件名","confidence":0.0-1.0,"reason":"≤60字"}]}`；
- 解析 `parse_duplicate_reply` → `{id: {keep, confidence, reason}}`（空 keep 跳过、
  无可解析条目抛 `AIError`）；控制器再校验 `keep` 必须 ∈ 该组成员文件名集合，
  否则忽略且不写缓存；
- 缓存键 `dupkeep_cache_key(group)` 基于 `duplicate_signature`（label + 成员技术字段）；
- **v2.4.0 建议缓存 v2**：payload 增 `version: 2`、`group_key`、`keep_rel`、
  `members: [{filename, rel_path}]`、`conflict`（另存 `cache_key/model` 便于决策留痕）；
  `validate_suggestion(payload, group, root)` 校验组 key/成员/保留项：v1 旧缓存、损坏 JSON、
  组成员或 key 不一致均判失效，**旧 v1 缓存不可采用**，只进入待重算 `todo` 并覆盖写新版；
  同名冲突（组内两个 `01.flac`，AI 只回文件名无法唯一定位）可缓存（`conflict=True, keep_rel=""`），
  但复核行 `adoptable=False`，绕过 UI 调 `adopt_suggestion` 也会被拒；
- **复核对话框 `widgets/suggestion_review_dialog.py`**（纯视图，不写库/不碰文件系统）：
  7 列「组 / 成员 / AI 建议保留 / 置信度 / 理由 / 当前保留 / 状态」，按钮「采用 / 忽略 / 撤销 / 关闭」；
  仅 `pending` 可忽略、`adopted` 可忽略/撤销，`conflict`/`legacy`/`stale` 禁用采用；
  `set_rows` 刷新，信号 `adopt_requested(dict)` / `ignore_requested(dict)` / `undo_requested(str)`；
- **采用 / 忽略 / 撤销语义（v2.4.0）**：采用前二次确认「只改保留项与待处理标记，不会移动、删除或改名
  任何文件」→ `adopt_suggestion` 设为该组保留项并单事务协调 marks；忽略只记人工忽略决策；
  撤销从 `history` 弹出上一级并恢复采用前 marks 快照（含 `keep/ignored/pending` 与 `decided_at`）；
  均不触发批次/整库备份，不移动/删除/改名文件。控制器复核期间组已变化时警告
  「重复组已变化，请重新运行建议」且不写库；关闭对话框后用 `db.list_marks()` 刷新主表（不重算扫描标记）。

### 能力六：自然语言查询（v2.3.0 E，菜单 `query`）

- 请求：`build_query_messages(query, hint)`——**只送查询句 + 字段说明，不送逐首数据**；
- 模型只把自然语言翻译成结构化筛选条件：
  `keyword / title / artist / album / format / is_fake / min_score / max_score /
  dr_min / dr_max / cutoff_min / cutoff_max / duration_min / duration_max /
  upscale_only / missing_tags / limit`；输出 `{"filters": {...}, "explain": "..."}`；
- 解析 `parse_query_reply` 做类型清洗与范围 clamp（score 0..100、DR 0..60、
  cutoff 0..24000、duration 0..86400、limit 1..500），未知字段丢弃；
- 本地过滤 `apply_natural_query(items, filters)`：仅 `STATUS_DONE`，大小写不敏感子串匹配；
  空/未知条件回全部 done；limit 默认 100 最大 500；
- 缓存键 `query_cache_key(query)` 绑定规范化查询句（strip、折叠空白、小写）；
- 呈现：`QMessageBox` 显示命中数、AI 理解说明与前 100 条清单；不改任何文件。

### 能力六扩展：跨库 AI 语义筛选（v2.5.0，驾驶舱）

- 入口：驾驶舱「AI 语义筛选…」→ `ai_query_requested(str)`；控制器 `_cockpit_ai_query` 复用
  `build_query_messages` / `parse_query_reply` / `plan_messages_budget` / `query_cache_key`；
- **发送边界不变**：只向模型发送查询句与字段说明，不发送曲目数据/路径；确认框明示
  「只发送查询句与字段说明，不发送曲目数据」；
- 范围：`list_query_targets` 只包含在线已扫描曲库；离线/未扫描/读取失败单独计数，不参与查询；
  无在线已扫描曲库时不调用 AI；
- 本地过滤：`core/query_filters.py`（与旧 `apply_natural_query` 等价，跨库 keyword 追加曲库名）；
  后台 `_CrossQueryWorker` 只读各库 `library.db`，取消用 `threading.Event`，结果回主线程填表；
- 缓存：仅当当前目录已有健康状态库时读取/写入当前库 `ai_cache(kind='query')`，**不新建库**；
- 详细设计见 [CROSS_LIBRARY.md](CROSS_LIBRARY.md)。

## 四、预算护栏（先算后花）

`core/ai_budget.py`：

| 函数 | 作用 |
|---|---|
| `estimate_tokens(text)` | 粗估：ASCII 约 4 字符/token，中日韩约 0.7 token/字 |
| `plan_batches(count, batch_size)` | 切成批次 |
| `plan_verdict_budget(items, batch_size, limit, system_tokens=400)` | 灰区裁决预算计划 |
| `plan_text_budget(text, limit, reply_tokens=1200)` | 单次文本任务预算计划 |
| `estimate_messages(messages)` | 估算整组 messages prompt token；兼容 content 列表（文本部分 `estimate_tokens+4`，每张图按 `ESTIMATE_IMAGE_TOKENS`） |
| `plan_messages_budget(batches, limit, reply_tokens=0)` | 按真实 messages（可含图片）逐批估算预算（v2.3.0 E） |
| `BudgetPlan.describe()` | 「将调用 N 次，估算约 M token（提示 X + 回复 Y），上限 Z」 |

常量（**按实测校准**，P-025）：`ESTIMATE_PER_ITEM = 90`、`ESTIMATE_REPLY_PER_ITEM = 60`、
`ESTIMATE_IMAGE_TOKENS = 800`（多模态图片粗估，护栏宁高勿低）。

流程：**预算计划 → 弹窗确认 → 超上限直接拒绝**（可在 AI 设置里调高上限）。
估算宁可比实际略高（少送几条），但不能高出一个量级——早先按 150~250 token/条
估会让护栏高估 3 倍、无谓少送样本。

## 五、配置与凭据安全

`core/ai_config.py` + `core/dpapi.py`：

- 配置文件默认 `~/.soniccheck/ai_config.json`（core 层保持 Qt-free，不走 QSettings）；
  便携模式下动态走 `<曲库根>/.soniccheck/config/ai_config.json`
  （`core/user_paths.active_config_dir()`，见 [MULTI_LIBRARY.md](MULTI_LIBRARY.md)）；
- **API key 经 Windows DPAPI 加密**后存 `api_key_encrypted` 字段
  ——仅当前 Windows 用户可解，**绝不进注册表、绝不明文落盘**；
- 加密失败（DPAPI 不可用）→ `encrypt()` 返回 `None` → `save()` **不写 key 字段**
  并在返回说明里讲清楚，**绝不退化成明文**；
- 解密失败（换机器 / 换用户 / 损坏）→ 按「未配置」处理；
- `AIConfig.ready` 为 provider-aware（v3.0-4 起惰性委托 `core.ai_providers.is_ready`：OpenAI 兼容需 enabled+base_url+key；Ollama 只需 enabled+base_url）。
- **v2.4.0 凭据诊断**：`key_status(cfg_or_path=None)` 五态
  `no_portable`（未启用便携）/`missing`（未填）/`ok`/`undecryptable`（便携换机解不开）/`vault_locked`
  （v3.0：同目录有 `credential_vault.json` 且 DPAPI 无可用 key；先判原始 `dpapi:` 前缀，旧明文不误判）；
  `key_fingerprint(path=None)` 为 `blake2b(portable_root()+"\n"+raw_encrypted, digest_size=8).hexdigest()`。
  主窗口 `MainWindow._check_portable_ai_key()` 对 `undecryptable` 显示非阻塞提示条
  「便携凭据在本机解不开，去填写」；按指纹记录在 `base_config_dir()/portable_key_notice.json`
  （保留最近 20 个），**同一配置指纹在每台机器只自动提示一次**；换机状态文件为空会重新提示；
  日志只记状态结论与指纹摘要，绝不输出 key/密文。
- **v3.0 配置 v2 / Provider / 保险箱**：
  - `CONFIG_VERSION=2`：新增 `provider_type`（`openai_compatible` / `ollama`，默认前者）与
    `capabilities={"vision": True}`；旧配置无版本/无字段按 v1 兼容加载，保存时回写 `config_version=2`；
    `core/ai_providers.py` 提供 `provider_choices` / `normalize_provider_type` / `profile_from_config` /
    `supports_vision` / `is_ready`（OpenAI 兼容需 enabled+base_url+key；Ollama 只需 enabled+base_url）；
  - `AIConfig.ready` 惰性委托 `ai_providers.is_ready`；`core/ai_client.chat` provider-aware：
    OpenAI 兼容空 key 请求前报「请先填写 API Key」，Ollama 空 key 可用且**绝不发送 `Authorization`**，仍只允许 http/https；
  - **发送预览**：`core/ai_budget.describe_payload(messages)` / `describe_payload_text(...)` 只输出文本条数、
    图片数、估算 token、是否含文件名/标签，不序列化 `cfg`/`Authorization`；全部 7 个 AI 确认框统一附
    「将发送：…；不会发送：音频文件、本机绝对路径、API Key」，多模态如实写「频谱 PNG N 张」；
  - `vision=false` 时 `ResultTable` 多模态入口置灰并写 tooltip，控制器 `verdict_image` / `_ai_multimodal` 也拒绝；
  - 便携凭据保险箱（口令 + scrypt + AES-256-GCM）与解锁流程见 [PORTABLE_VAULT.md](PORTABLE_VAULT.md)；
- **v3.0 发送边界（D-15）**：跨库/语义查询仍只发送查询句 + 字段说明与输出 schema，过滤在本地对只读 DB 执行；
  其他 AI 能力仍按既有边界（指标行/统计摘要/频谱 PNG），不虚假承诺匿名化。

协议：只做 OpenAI 兼容 `POST {base_url}/chat/completions`（`core/ai_client.chat`），
只用标准库 `urllib`——不引入 requests/httpx，打包体积与依赖面都不动。

## 六、线程、降级与巡检防护

```
on_ai(action)
  → action == "settings" → 打开设置面板
  → load_ai()；未 ready → 只提示，不阻塞
  → _open_library()；库不可用 → 提示「结论无处缓存」，跳过
  → 分派 verdict / verdict_image / naming / brief / dupkeep / query
        → 预筛 / 范围 / 缓存过滤 → 预算计划（plan_*_budget / plan_messages_budget）
        → 确认弹窗 → 超限拒绝
        → _AIWorker（后台 QRunnable）批量调用
        → 主线程解析 → 写 ai_cache → 呈现
```

- AI 菜单项顺序：灰区音质裁决、多模态灰区裁决（频谱图）、文件名规范化建议、整库整理顾问、
  分隔、重复组保留建议、自然语言查询…、分隔、AI 设置…；

- **网络请求绝不在主线程**（`_AIWorker`）；单批失败不影响其他批次；
- **降级**：AI 未配置 / 网络失败 / 回复无法解析 → 只写日志，工具照常可用；
- **巡检防护**：`dev/audit_slots_dynamic.py` 把 `load_ai` 换成未启用配置，
  **巡检绝不发真实请求、不烧真 token**（P-024）。

## 七、边界与失败模式

| 情况 | 行为 |
|---|---|
| 未配置 / 未启用 | 提示去「AI 助手 ▾ → AI 设置…」，不做任何事 |
| HTTP 错误 / 超时 / 网络错误 | 抛 `AIError`（带可读原因），该批失败，其余批继续 |
| 回复不是 JSON / 缺字段 / 结论为空 | 抛 `AIError`，整批失败不猜 |
| 模型给出非法 verdict | 降级 `uncertain` |
| 预算超限 | 拒绝执行并说明估算与上限 |
| 状态库不可用 | 跳过（结论无处缓存） |
| 模型返回「建议名」含非法字符 | `sanitize_filename()` 净化；净化后为空则跳过该条 |
| 多模态模型不支持图片输入 | HTTP 错误经 `AIError` 记日志提示，其他 AI 功能照常 |
| 重复组建议的 `keep` 不在成员文件名中 | 忽略该条且不写缓存（宁可不展示也不误指） |
| 重复组缓存为 v1 / 损坏 JSON / 组 key·成员不一致（v2.4） | 判失效不采用；进入 `todo` 重新请求并覆盖为 v2；取消确认时日志提示「检测到旧版/失效建议缓存，需重新运行建议」 |
| AI 返回同名冲突（v2.4） | `conflict=True, keep_rel=""` 可缓存；复核行 `status_key=conflict`、采用/忽略按钮禁用；绕过 UI 调 `adopt_suggestion` 被拒且不写决策 |
| 模态复核期间重复组已变化（v2.4） | 警告「重复组已变化，请重新运行建议」，不写决策；关闭后按状态库刷新主表 |
| 复核对话框打开期间切库/扫描（v2.4） | 异步回调先校验 `mw._library is db and mw._current_folder == db.root`，不符记「曲库已切换，丢弃过期 AI 建议」并返回 |
| 撤销 AI 保留建议而账本决策缺 `marks_snapshot`（v2.6） | 拒绝撤销并说明「缺少标记快照，拒绝撤销；请重新运行建议」，不改 marks/决策 |
| 灰区样本没有频谱数据 | 跳过并计数提示；全部没有则不发请求 |
| 自然语言查询无法解析/空查询 | 空查询直接返回；解析失败按 `AIError` 失败，不猜 |
| 二次请求同一重复组 / 同一查询句 | 命中 `ai_cache` 直接展示，不再请求 |

## 八、改动指引

| 我要改… | 注意 |
|---|---|
| 灰区判据 | `core/ai_advisor.is_grey` + 常量；改完看 `tests/test_ai_core.py` 第 5 节 |
| 提示词 | 系统提示词**固定**（利于 prompt caching）；改动要同步解析函数 |
| 新增 AI 能力 | 复用 `_AIWorker` + 预算计划 + 缓存键；**必须**「只建议不执行」 |
| 重复组保留建议（v2.4 起；v2.6 迁账本） | [MARKS.md](MARKS.md) / [DATA_MODEL.md](DATA_MODEL.md) / [RECEIPTS.md](RECEIPTS.md)；复核行 `build_review_rows`、`core/dupkeep_decisions.py` 与 `widgets/suggestion_review_dialog.py`；决策写 `decision_log`（`decide` 批次 `backup=False`），**不移动/删除/改名文件** |
| 多模态请求 | 图片走 `data:image/png;base64,...`；`estimate_messages` 必须识别 content 列表，否则预算护栏失效 |
| 预算常量 | 按实测校准（P-025）；改完跑 `tests/test_ai_core.py` 第 4 节与 `tests/test_ai_extra.py` |
| 换协议（非 OpenAI 兼容） | `core/ai_client.chat`；保持 `AIError` 语义不变 |
| 新增后台入口 | 巡检里登记 + monkeypatch 掉真实副作用（P-024） |

## 九、验证方式

```bash
python tests/test_ai_core.py       # 57 项，全程不发网络请求
python tests/test_ai_extra.py      # 49 项：频谱 PNG/保留建议/自然语言查询/多模态消息/预算（v2.3.0 E）
python tests/test_ai_extra_ui.py   # 57 项：菜单与控制器接线、缓存 v2/旧缓存拒绝/同名冲突/复核采用→撤销闭环（v2.4）
python tests/test_dupkeep_decisions.py # 74 项：决策核心、账本单事务、快照、只读（v2.4/v2.6）
python tests/test_receipts.py      # 63 项：回执聚合含 decision_log、AI 采用/撤销经回执（v2.6）
python tests/test_cross_query.py   # 48 项：v2.5 过滤器等价/只读查询接口/跨库 AI 语义筛选 worker
python tests/test_cross_ui.py      # 43 项：v2.5 驾驶舱 AI 语义筛选确认/缓存/结果展示 + 跨库查重逐库隔离
python tests/test_ai_provider.py   # 37 项：v3.0 Provider 预设/鉴权/vision/发送预览/旧配置兼容
python tests/test_portable_vault.py # 54 项：v3.0 保险箱与解锁/设置同步
python tests/run_all.py            # 38 套件
python dev/audit_slots_dynamic.py  # 60 入口（含 AI 入口、回执中心、跨库查重、工作台与便携凭据检查，已屏蔽真实配置与请求）
```

端到端（需 mock `app_controllers.chat`）：构造含明确样本与灰区样本的
`ResultItem` → `on_ai("verdict")` → 断言只请求灰区条数、`ai_cache` 有记录、
队列行带 `ai_note`；再跑一次应**零请求**。

## 十、相关决策

- DEC-013（AI 首批三项能力、只建议不执行、实施顺序）
- DEC-019（v2.4 采用/忽略/撤销 AI 保留建议，只改保留项与待处理标记并协调 marks，不移动/删除/改名文件）
- DEC-017（C + E 排 v2.3.0）
- DEC-018（v2.3.0 E 三项落地：重复组保留建议 / 自然语言查询 / 多模态灰区裁决）
- DEC-001（判定口径冻结 → AI 结论不得进入判定与评分）
- DEC-004 / DEC-005（命名建议走统一改名链、隔离区可还原）
- DEC-021（v2.5 跨库版：跨库 AI 语义筛选只发查询句+字段说明，本地只读过滤；缓存只写当前已有状态库）
- DEC-023（v2.6 回执版：AI 保留建议采用/忽略/撤销记录在 `decision_log`；`decide` 批次不备份；无快照拒绝撤销）
