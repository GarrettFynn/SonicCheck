# AI 辅助：灰区裁决、命名建议、整库顾问（批 2）

> 一句话：本地规则先结案，**只有规则拿不准的灰区才送 AI**；AI 只给建议，
> 不执行、不进判定口径。
> 代码位置：`core/ai_advisor.py`、`core/ai_client.py`、`core/ai_budget.py`、
> `core/ai_config.py`、`core/dpapi.py`；接线在 `app_controllers.py`、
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
- 不把音频内容 / 完整频谱送给模型（只送结构化指标）。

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
| 命名建议 | `naming:{rel_path}:{stem}` | 文件名变了 → 重新问 |
| 整库顾问 | `brief:{统计摘要 JSON}` | 统计变了 → 重新问 |

**实测**：二次裁决全部命中缓存，**零请求**。

## 三、三项能力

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

## 四、预算护栏（先算后花）

`core/ai_budget.py`：

| 函数 | 作用 |
|---|---|
| `estimate_tokens(text)` | 粗估：ASCII 约 4 字符/token，中日韩约 0.7 token/字 |
| `plan_batches(count, batch_size)` | 切成批次 |
| `plan_verdict_budget(items, batch_size, limit, system_tokens=400)` | 灰区裁决预算计划 |
| `plan_text_budget(text, limit, reply_tokens=1200)` | 单次文本任务预算计划 |
| `BudgetPlan.describe()` | 「将调用 N 次，估算约 M token（提示 X + 回复 Y），上限 Z」 |

常量（**按实测校准**，P-025）：`ESTIMATE_PER_ITEM = 90`、`ESTIMATE_REPLY_PER_ITEM = 60`。

流程：**预算计划 → 弹窗确认 → 超上限直接拒绝**（可在 AI 设置里调高上限）。
估算宁可比实际略高（少送几条），但不能高出一个量级——早先按 150~250 token/条
估会让护栏高估 3 倍、无谓少送样本。

## 五、配置与凭据安全

`core/ai_config.py` + `core/dpapi.py`：

- 配置文件 `~/.soniccheck/ai_config.json`（core 层保持 Qt-free，不走 QSettings）；
- **API key 经 Windows DPAPI 加密**后存 `api_key_encrypted` 字段
  ——仅当前 Windows 用户可解，**绝不进注册表、绝不明文落盘**；
- 加密失败（DPAPI 不可用）→ `encrypt()` 返回 `None` → `save()` **不写 key 字段**
  并在返回说明里讲清楚，**绝不退化成明文**；
- 解密失败（换机器 / 换用户 / 损坏）→ 按「未配置」处理；
- `AIConfig.ready` = 已启用 + 有 key + 有 base_url。

协议：只做 OpenAI 兼容 `POST {base_url}/chat/completions`（`core/ai_client.chat`），
只用标准库 `urllib`——不引入 requests/httpx，打包体积与依赖面都不动。

## 六、线程、降级与巡检防护

```
on_ai(action)
  → action == "settings" → 打开设置面板
  → load_ai()；未 ready → 只提示，不阻塞
  → _open_library()；库不可用 → 提示「结论无处缓存」，跳过
  → 分派 verdict / naming / brief
        → 预筛 / 范围 / 缓存过滤 → 预算计划 → 确认弹窗 → 超限拒绝
        → _AIWorker（后台 QRunnable）批量调用
        → 主线程解析 → 写 ai_cache → 呈现
```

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

## 八、改动指引

| 我要改… | 注意 |
|---|---|
| 灰区判据 | `core/ai_advisor.is_grey` + 常量；改完看 `tests/test_ai_core.py` 第 5 节 |
| 提示词 | 系统提示词**固定**（利于 prompt caching）；改动要同步解析函数 |
| 新增 AI 能力 | 复用 `_AIWorker` + 预算计划 + 缓存键；**必须**「只建议不执行」 |
| 预算常量 | 按实测校准（P-025）；改完跑 `tests/test_ai_core.py` 第 4 节 |
| 换协议（非 OpenAI 兼容） | `core/ai_client.chat`；保持 `AIError` 语义不变 |
| 新增后台入口 | 巡检里登记 + monkeypatch 掉真实副作用（P-024） |

## 九、验证方式

```bash
python tests/test_ai_core.py     # 57 项，全程不发网络请求
python tests/run_all.py          # 14 套件
python dev/audit_slots_dynamic.py   # 40 入口（含 3 个 AI 入口，已屏蔽真实配置）
```

端到端（需 mock `app_controllers.chat`）：构造含明确样本与灰区样本的
`ResultItem` → `on_ai("verdict")` → 断言只请求灰区条数、`ai_cache` 有记录、
队列行带 `ai_note`；再跑一次应**零请求**。

## 十、相关决策

- DEC-013（AI 首批三项能力、只建议不执行、实施顺序）
- DEC-001（判定口径冻结 → AI 结论不得进入判定与评分）
- DEC-004 / DEC-005（命名建议走统一改名链、隔离区可还原）
