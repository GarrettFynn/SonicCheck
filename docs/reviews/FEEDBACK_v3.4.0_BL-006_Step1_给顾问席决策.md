# BL-006「LLM 建议层接入 CLI `advise`」Step 1 完成反馈 · 顾问席复核与决策单

> **提交**：主脑席（执行层） → 顾问席（独立复核 / 决策）｜**日期**：2027-01-01
> **状态**：Step 1 已实现并自验通过；**顾问席已于 2027-01-01 复核：D1 通过、D2 建议放行 Step 2（待所有者确认后生效）、D3 无保留项**；所有者已确认放行 Step 2（2027-01-01「确认放行step2」），Step 2 已另行实施并停在独立停点（见 `ACCEPT_v3.4.0_BL-006_Step2_验收报告.md`）；Step 3 尚未放行，未提交、未推送、未发版。
> **基线**：`main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`；工作树已跟踪文件仅 `core/ai_client.py` 一处修改（+84 / -16 行）。
> **关联文档**：
> - 任务书：`docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md`（Step 0 设计稿 v2 复审时 blob `f96e58612f807aca9356bac941267b93af32ff33`；Step 1 验收回填后、**顾问席复核对象** blob `7eefdc40f51524bd5a4383e1672f0cd8913caf4d`，61471 B；顾问席复核结论回填后 blob `2ab70dd20abbb5c6adf22ae423f5518b8e0d122e`，62174 B，仅头部执行进展与 §12 状态记录变化）
> - 复审包：`docs/reviews/REVIEW_v3.4.0_BL-006_Step0_顾问席复审包.md`（未改动，blob `3f72c70abc4a7e2f728d2987bc15269fd6c61259`）
> - 自验报告：`docs/reviews/ACCEPT_v3.4.0_BL-006_Step1_验收报告.md`（blob `7af3697149d38946fb3f0cb3f5d286b05e7decec`）

---

## 0. 一页速览（请求顾问席决策）

| 项 | 内容 |
|---|---|
| **本轮授权** | 所有者对 Q-F1 / Q-A1 / Q-P1 / Q-E1 / Q-B1 / Q-V1 全部拍板「按推荐」，并明确「放行 Step 1」。授权范围仅 Step 1（core 层 + 新测试），不改 CLI / PRD / 冻结包，不提交 / 推送 / 发版。 |
| **已交付** | ① `core/ai_client.py` 向后兼容改造；② 新增 `core/ai_advise.py`（Qt-free 纯函数建议层）；③ 新增 `tests/test_bl006_step1.py`；④ Step 1 验收报告；⑤ 任务书头部注记与 §12 状态回填。 |
| **自验结果** | Step 1 新测试 **109/109**；旧回归 `test_ai_provider.py` **37/37**、`test_ai_core.py` **57/57**、`test_ai_extra.py` **49/49**；四套件合计 **252/252** 通过，均在最终字节重跑。另做本地回环 302 实测：`AIError(kind=http, status=302, reason=HTTP_302)`，A 端点命中 1 次、B 端点 **0 次**。 |
| **明确未做** | 未改 `cli/`、`core/ai_advisor.py`、`core/analyzer.py`、PRD、`docs/design/AI_CLI.md`、冻结包与版本常量；未跑 `run_all.py` / CLI 套件；未提交、未推送、未发版；M-5~M-8（Step 2 硬验收门）均未开始、不得视为已通过。 |
| **请顾问席决策** | **D1**：Step 1 是否通过（通过 / 有条件通过 / 不通过）；**D2**：是否放行 Step 2（仅 CLI 接入 + 契约文档先行 + mock HTTP；独立停点，Step 3 另行申请）；**D3**：若对 Step 1 有保留，是先返修再放行，还是带入 Step 2 并设为硬门。 |
| **执行层建议** | Step 1 通过；放行 Step 2，同时坚持 M-5~M-8 为不可降级硬验收门；Step 3、提交 / 推送 / 发版继续不授权。 |

---

## 1. 本轮授权与停点

### 1.1 所有者已拍板的 6 个 Q（均按推荐）

| Q | 拍板结论（推荐口径） | Step 1 落点 | Step 2 待落点（提醒） |
|---|---|---|---|
| **Q-F1** | 失败分层：预检不可用 / 预算超限 → exit 21、`data:null`；已发请求后的运行期失败 → exit 0 + 规则结果 + `llm_advisory.status="fallback"` + warnings；HTTP 401 属运行期 | `run_llm_advisory` 返回 `preflight_error` / `fallback` 两态；`classify_ai_error` 将 401 归 `E_LLM_UNAVAILABLE`、retryable=false；超时 / 408 / 425 / 429 / 5xx 归 `E_LLM_TRANSIENT`、retryable=true | CLI 退出码映射、`fallback.hint`、warnings 输出 |
| **Q-A1** | `--llm` + `--allow-network` 双 flag；保留 `validate_root → 组合校验`（非法目录 `E_PATH_*` 优先）；合法目录单给任一 → `E_BAD_ARGS`，details 对称 | 不在 Step 1 范围（未改 `cli/`） | `cli/args.py` 接线与对称 details、零读取 spy |
| **Q-P1** | 聚合白名单（业务载荷 / 请求体 / 请求头三层）；OpenAI 仅 `Authorization` 头发往已配置端点，Ollama 不发；CLI 禁重定向 | `build_messages` 白名单；`run_llm_advisory` 调 `chat(..., allow_redirects=False)`；`AIError` 固定错误文案不回显原文；302 本地回环实测 B 端点 0 请求 | 本地 mock HTTP 捕获业务载荷 / 原始 body / headers；双 trap 302 正式门 |
| **Q-E1** | 4 个 LLM 错误码、总数 29；`E_LLM_UNAVAILABLE` retryable=false；`E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID` 仅运行期 fallback 内出现、进程 exit 0 | `core/ai_advise.py` 定义 4 个错误码常量与分类结果；`core/ai_client.py` 抛结构化 `AIError` | `cli/errors.py` 新增 4 码（总数 29）与退出码 21；`capabilities` 声明 |
| **Q-B1** | 复用 `cfg.max_tokens`（默认 200k）+ 固定回复预留 1200；单次调用；不加 CLI 预算参数 | `plan_budget` / `budget_dict`：`calls=1`、`limit=cfg.max_tokens`（非法回退 `DEFAULT_MAX_TOKENS`）、`est_reply_tokens=1200`；超限不调用 `chat_fn` | CLI 预检走预算超限 → exit 21 `E_LLM_BUDGET_EXCEEDED`、0 网络 |
| **Q-V1** | `CLI_SCHEMA_VERSION=1.2`、`cli.advise/1.0` 保持、独立 `cli.advise.llm/1.0`；`APP_VERSION` / `ENGINE_VERSION` / `SCHEMA_VERSION` 本批不动 | `core/ai_advise.py` 常量 `LLM_SCHEMA="cli.advise.llm/1.0"`、`EVIDENCE_SCOPE="aggregate_only"`；未改版本常量 | `cli/protocol.py` 1.1→1.2、`capabilities`、`cli/commands/advise.py` 输出接入 |

### 1.2 停点

- 当前授权止于 **Step 1（core 层 + 新测试）**；Step 2 / Step 3 尚未放行。
- 未执行 `git add` / commit / push / tag / Release；HEAD 仍为 `e8e9f802b7e185578a0487b28a03a4a53be99b9f`。
- 写前快照保存在 `C:\Users\Administrator\AppData\Local\DoubaoWork\User Data\Default\.doubaowork\agent_mode\workspace\.sessions\38462998032971522\agents\m_0cwrnfiQ7Z6\snapshots\bl006-step1-pre\`（改造前 `ai_client.py` + `baseline.txt`）。

---

## 2. 产出清单与可核对指纹

| 文件 | 变更 | 字节 / 行数 | blob（`git hash-object`） |
|---|---|---|---|
| `core/ai_client.py` | 修改（+84 / -16 行） | 7909 B / 183 行 | `28dc2bf26d22e4022ef989b40a2cd605d3777487` |
| `core/ai_advise.py` | 新增 | 19825 B / 501 行 | `42601499f42527657e141ddce25190adc34fcd64` |
| `tests/test_bl006_step1.py` | 新增 | 32556 B / 726 行 | `1279a1e9598a02e3afe08e96b6d301195a2ca630` |
| `docs/reviews/ACCEPT_v3.4.0_BL-006_Step1_验收报告.md` | 新增 | 15360 B | `7af3697149d38946fb3f0cb3f5d286b05e7decec` |
| `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md` | 头部执行进展注记 + §12 追加执行状态行（含顾问席复核记录） | 62174 B | `2ab70dd20abbb5c6adf22ae423f5518b8e0d122e`（顾问席复核对象为 `7eefdc40f51524bd5a4383e1672f0cd8913caf4d`，61471 B；Step 0 v2 原文 `f96e58612f807aca9356bac941267b93af32ff33`） |
| `docs/reviews/REVIEW_v3.4.0_BL-006_Step0_顾问席复审包.md` | 未改动 | 38760 B | `3f72c70abc4a7e2f728d2987bc15269fd6c61259` |

> 工作树说明：`git status --short` 仅显示 `M core/ai_client.py` 一处已跟踪文件修改；`core/ai_advise.py`、`tests/test_bl006_step1.py`、本反馈文档、Step 1 验收报告、任务书、复审包为未跟踪；`docs/skill/`、`ui-design-runs/` 为既有未跟踪项，本轮未触碰、永不入库。

---

## 3. 实现要点与任务书 Step 1 对照

| Step 1 要求 | 实现落点 / 自验证据 | 状态 |
|---|---|---|
| `AIError(message, *, status_code=None, kind=None, reason_code=None)`；文本不变、GUI 兼容 | `core/ai_client.py` 的 `AIError` 构造与元数据；`test_bl006_step1.py` 第 1 组；旧 AI 套件全绿 | ✅ |
| `chat(..., allow_redirects=True)` 默认兼容；`False` 禁用重定向，3xx 抛结构化 `AIError` | `core/ai_client.py` 的 `_NoRedirectHandler` 与 `chat` 分支；第 3 组测默认 `urlopen` 与自定义 opener；最终字节本地回环 302：A=1 / B=0 | ✅ |
| 结构化异常分类：`config / timeout / network / http / response`，超时按类型 / cause 不匹配文本 | `core/ai_client.py` 的 `_is_timeout_reason` 与 `chat` 分类分支；第 2、7 组含「文本含 timeout 但 kind=network」反例 | ✅ |
| `build_messages`：聚合白名单，`rules[]` 仅 `count>0`、固定字段与静态 `suggested_action`，无用户数据 / 凭据 canary | `core/ai_advise.py:79-153`；第 4 组递归白名单 + canary | ✅ |
| `parse_reply`：严格类型 / 长度 / 0 条→`EMPTY_SUGGESTIONS` / >5 条→`SCHEMA_INVALID`（拒绝不截断）/ `related_rule_ids` 仅出站命中 / `confidence` NaN·Infinity·bool·越界校验 / 按优先级稳定排序并 `llm_001…` 编号 | `core/ai_advise.py:161-271`；第 5 组（21 项检查） | ✅ |
| `sanitize_usage`：三键白名单、额外字段丢弃、非法值整体 `None`、部分键保留不补造 | `core/ai_advise.py:274-288`；第 6 组 | ✅ |
| `classify_ai_error`：仅依据 `kind / status_code / reason_code`；超时 / 网络 / 408·425·429·5xx / 3xx / 其他 4xx / response / config / 无元数据兜底；固定安全文案 | `core/ai_advise.py:297-333`；第 7 组（27 项检查） | ✅ |
| `preflight_check`：未启用 → `LLM_DISABLED`；非法 URL → `INVALID_BASE_URL`；OpenAI 缺 key → `MISSING_API_KEY`，锁定保险箱 → `PORTABLE_VAULT_LOCKED`；Ollama 或已有可用 key 不受锁定阻断 | `core/ai_advise.py:336-362`；第 8 组、第 10 组（Ollama + 锁定保险箱编排成功） | ✅ |
| `plan_budget` / `budget_dict`：`cfg.max_tokens`（非法回退默认）+ 固定回复 1200；`calls=1`；超限不调用 `chat_fn` | `core/ai_advise.py:365-382`；第 9 组 | ✅ |
| `run_llm_advisory`：skip 在读取 `cfg` 之前；预检 / 预算错误不调用 `chat_fn`；单次调用 `max_tokens=1200, temperature=0.2, allow_redirects=False`；运行期异常 / 非法响应转 `fallback`；成功输出 `schema / status="ok" / source="llm" / evidence_scope / budget / usage`；`policy_status` 三态 | `core/ai_advise.py:385-501`；第 10 组 | ✅ |
| 凭据零泄漏：fake `chat_fn` 抛含 `test-key` 的 `AIError`，转换结果不出现 `test-key` | 第 10 组 `sk-test-key-123` canary + `_fallback_result` 仅保留 4 键；`classify_ai_error` 不拼接原文 | ✅（core 层）；CLI 全输出 / 日志断言归 Step 2 |
| 复用边界（M-9）：不修改 `core/ai_advisor.py`；新 CLI 解析器放 `core/ai_advise.py`；旧 `parse_brief_reply` 不动 | 未改 `core/ai_advisor.py`；`test_ai_core.py` 57/57 通过 | ✅ |
| 旧回归 `test_ai_provider.py` / `test_ai_core.py` / `test_ai_extra.py` 全绿 | 见 §4 | ✅ |

> 补充实现细节：`core/ai_client.py` 在 `OSError` 之外将 `http.client.HTTPException` 也归为 `kind="network"` / `NETWORK_ERROR`，避免响应读取阶段异常以非 `AIError` 逃逸；不改变既有文本口径与默认调用行为。

---

## 4. 验证记录（最终字节重跑）

| 套件 | 命令 / 环境 | 结果 |
|---|---|---|
| `tests/test_bl006_step1.py` | `& 'C:\Program Files\Python311\python.exe' 'D:\Dev\SoundProject\SonicCheck\tests\test_bl006_step1.py'` | exit 0，**结果: 109/109 通过** |
| `tests/test_ai_provider.py` | 同上解释器，`QT_QPA_PLATFORM=offscreen` | exit 0，**结果: 37/37 通过** |
| `tests/test_ai_core.py` | 同上解释器，`QT_QPA_PLATFORM=offscreen` | exit 0，**✓ 全部 57 项通过** |
| `tests/test_ai_extra.py` | 同上解释器，`QT_QPA_PLATFORM=offscreen` | exit 0，**结果: 49/49 通过** |

- 合计自报检查 **252 项全部通过**（109 + 37 + 57 + 49）。
- **本地回环 302 验证（非入库）**：临时脚本（会话工作区 `verify_redirect.py`）在 `127.0.0.1` 起 A / B 两个 `ThreadingHTTPServer`，A 对 `chat(allow_redirects=False)` 返回 302 指向 B；最终字节重跑结果：`AIError(kind=http, status=302, reason=HTTP_302)`，命中 `{'a': 1, 'b': 0}`。证明真实 `urllib` 路径下不跟随重定向且目标端点零请求；Step 2 仍按任务书用双 trap 做正式验收。
- 未运行 `tests/run_all.py` 与 `tests/test_ai_cli_*.py`：Step 1 范围仅 core + 新测试，CLI 未改动；全量与 CLI 回归属于 Step 2 / Step 3 门禁。

---

## 5. 对 Step 0 复审意见（M-1~M-9）的承接状态

| 编号 | 顾问席要求（摘要） | Step 1 已落部分 | 尚未做 / 归属 |
|---|---|---|---|
| **M-1** | 凭据分层；CLI 阻断 3xx；双 trap 验证 B 端点 0 请求 | `AIError` HTTP 元数据 + `allow_redirects=False` 无重定向 opener；本地 A→B 302 回环 B=0 | 本地 mock HTTP 捕获 headers / 双 trap 正式门 → **Step 2** |
| **M-2** | 按 Provider 限定保险箱预检；Ollama 不受影响；删除 GUI 解锁后重试暗示 | `preflight_check` 按 Provider 判定；Ollama + 锁定保险箱编排成功（第 8、10 组） | CLI exit 21 路径与 `fallback.hint` → **Step 2** |
| **M-3** | 结构化超时分类；运行期码不触发 exit 21；CLI 边界捕获原始 `AIError` | 按类型 / cause 的超时分类；`classify_ai_error` 映射与固定文案；`run_llm_advisory` 返回 `preflight_error` / `fallback` | `cli/app.py` 边界捕获原始 `AIError`、退出码 21/0 与日志闭合 → **Step 2** |
| **M-4** | `usage` 白名单；`related_rule_ids` 仅出站 `count>0`；>5 条 / NaN / Infinity 拒绝；`NO_DATA` / `NO_RULE_FINDINGS` | `sanitize_usage`、`parse_reply`、`build_messages`、skip 常量与跳过逻辑全落 | CLI 输出 / warnings / policy 字段接线 → **Step 2** |
| **M-5** | 双闸零读取 spy 断言（`core.ai_config.load()` / `dpapi.decrypt()` 未调用；单 flag 不调 `connect_readonly()`） | 未开始 | **Step 2 硬验收门（不可降级）** |
| **M-6** | 禁用 `describe_payload.has_tags` oracle；递归白名单 + 唯一 canary；移除 `advise` 例行日志 root 路径 | 仅 core 白名单与固定文案；无日志改动 | **Step 2 硬验收门（不可降级）** |
| **M-7** | PRD EX-11 + `AI_CLI.md` 契约在 Step 2 同批先行 | 未开始 | **Step 2 硬验收门（不可降级）** |
| **M-8** | 只读改为相对既有基线不新增写入（健康库字节 / mtime；损坏库双副本默认 vs LLM），新增 AC-BL006-9 | 未开始 | **Step 2 硬验收门（不可降级）** |
| **M-9** | 复用边界；新建 `core/ai_advise.py`；`tests/test_ai_core.py` 作旧回归锚点 | `core/ai_advisor.py` 未改；新模块仅复用 `ai_client` / `ai_budget` / `ai_config` / `ai_providers`；`test_ai_core.py` 57/57 通过 | 无（已完成） |

> **请顾问席注意**：M-5~M-8 在 Step 1 中完全没有实施，不属于 Step 1 自验范围；如果放行 Step 2，建议在决策中再次写明「M-5~M-8 为 Step 2 不可降级硬门」。

---

## 6. 边界核对（明确未发生）

- 未修改：`cli/`、`core/ai_advisor.py`、`core/analyzer.py`、`core/ai_config.py`、`core/ai_budget.py`、`core/ai_providers.py`、`docs/tasks/PRD_v3.2.0_AI接入CLI.md`、`docs/design/AI_CLI.md`、`SonicCheck.spec`、`SonicCheckCLI.spec`、既有测试文件、冻结包。
- 未修改版本常量：`APP_VERSION` 仍 3.3.0、`CLI_SCHEMA_VERSION` 仍 1.1、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`（CLI 1.2 属 Step 2）。
- 未执行 `git add` / commit / push / tag / Release；未推 gitee；未改 `docs/skill/`、`ui-design-runs/`。
- 本反馈文档自身及 `ACCEPT_v3.4.0_BL-006_Step1_验收报告.md` 为未跟踪文件，未入库。

---

## 7. 请顾问席决策的事项

请顾问席在独立复核后，对以下决策项给出明确结论（可直接在本文件回填或另行回复）：

### D1 · Step 1 验收结论

- [ ] **通过**：Step 1 core 层实现与验证满足任务书要求，可作为进入 Step 2 的前置。
- [ ] **有条件通过**：Step 1 基本通过，但须附带条件（请列出条件与验收方式，例如补充测试 / 修订实现 / 文档更正）。
- [ ] **不通过**：存在阻断项，须先返修 Step 1（请列出返修项与复验要求）。

> 建议同时确认是否认可：`core/ai_client.py` 的 `AIError` 元数据与 `allow_redirects=True` 默认值保持 GUI / 旧代码向后兼容；`core/ai_advise.py` 的载荷白名单、严格解析、错误分类、预检、预算与编排边界满足 Step 1 契约。

### D2 · 是否放行 Step 2

- [ ] **放行 Step 2**：范围仅限任务书 §7 Step 2（`cli/args.py`、`cli/errors.py`、`cli/protocol.py` 1.1→1.2、`cli/commands/advise.py` 接线并移除例行日志 root 路径、`cli/commands/capabilities.py`、PRD / `AI_CLI.md` 契约同批先行、`tests/test_bl006_step2.py`、旧 CLI 回归；**M-5~M-8 为不可降级硬验收门**）；Step 2 完成出验收报告后再申请 Step 3。
- [ ] **暂不放行**（请写明原因 / 前置条件）。

### D3 · 对 Step 1 的保留项如何处理（如有）

- [ ] 无保留项。
- [ ] **先返修再放行 Step 2**：返修项另列。
- [ ] **带入 Step 2 但设为硬门**：允许开始 Step 2，但下列保留项必须在 Step 2 验收中闭环（请列明）。

### D4 · 其他要求 / 决策备注

（请填写需要写入 Step 2 任务约束、验收门或禁止事项的内容。）

> **本次不请求的授权（避免混淆）**：
> - 不请求放行 Step 3；
> - 不请求 `git add` / commit / push / tag / Release / 发版；
> - 不请求修改冻结包或提前改 `CLI_SCHEMA_VERSION`。
>
> **若同意放行，可用的简洁回复口径**：
> 「Step 1 通过；放行 Step 2（仅限 CLI 接入 + 契约文档先行 + mock HTTP；M-5~M-8 硬验收门不得降级；Step 3、提交、推送、发版另行申请）。」

### 决策回填区（顾问席 2027-01-01 已回填；所有者确认待填）

**顾问席复核基线**：`main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`；反馈所列 6 个 blob 逐项一致；复核前后 `core/ai_client.py` 是唯一有已跟踪修改的文件，暂存区为空；顾问席独立重跑四套件 **252/252**，独立起双回环端点复测 302 得 `kind=http / status=302 / reason=HTTP_302`、A=1、B=0；复核后文件指纹与 Git 状态未变。

| 项 | 顾问席结论 | 条件 / 备注 | 日期 |
|---|---|---|---|
| D1 · Step 1 验收结论 | **通过** | 无先返修阻断项；认可 `AIError` 可选元数据与 `allow_redirects=True` 默认值保持旧代码 / GUI 兼容；认可 `core/ai_advise.py` 的聚合载荷、严格解析、错误分类、Provider 预检、预算与跳过 / 回退编排；真实 `urllib` 禁重定向已由顾问席独立复核。**仅覆盖 Step 1 core + 新测试，不外推 CLI 接入、M-5~M-8、全量回归或冻结包** | 2027-01-01 |
| D2 · Step 2 是否放行 | **顾问席建议放行，待所有者确认后生效** | 范围仅限任务书 §7 Step 2：CLI 双 flag、错误码、协议 1.2、`advise` 与 `capabilities` 接线；移除 `advise` 例行日志 root 绝对路径；PRD EX-11 / B-05 / AC-BL006-1~9 与 `AI_CLI.md` 契约同批先行；新增本地 mock HTTP、隔离配置、零读取 spy 与相关回归测试。Step 2 完成后必须停在独立停点，提交验收报告再申请 Step 3 | 2027-01-01 |
| D3 · 保留项处理 | **无 Step 1 返修保留项，不需要先返修再放行** | M-5~M-8 明确排入 Step 2 且继续作为不可降级硬验收门：M-5 零配置读取 / 零凭据解密 spy 与单 flag 零数据库读取；M-6 业务载荷 / 原始 body / headers / stdout / stderr / `--out` 的递归白名单与独立 canary、日志无 root / key / 原始响应体；M-7 PRD 与 AI_CLI 契约 Step 2 同批先行、不得后补；M-8 健康库绝对无新增差异、损坏库双副本证明 LLM 相对既有自愈基线不新增写入。M-1~M-4 的 CLI 接线、退出码、warnings、headers 和正式双 trap 验收仍归 Step 2，不能因 core 通过而划掉 | 2027-01-01 |
| D4 · 其他要求 | 已记录 4 项 | ① Step 2 必须把真实双 trap 302 纳入入库测试，顾问席独立复测不能替代正式回归；② 默认关闭旧 golden 与旧 CLI 回归必须通过，`run_all.py`、动态审计和冻结包仍归 Step 3；③ Step 3 不放行，提交 / 推送 / tag / Release / 发版均不授权；④ 顾问席本次复核未修改仓库文件、未暂存 / 提交 / 推送 | 2027-01-01 |

**顾问席签字 / 日期**：独立顾问席（只读复核）｜2027-01-01　　**所有者确认 / 日期**：确认放行 Step 2（2027-01-01，原话「确认放行step2」）｜2027-01-01

---

## 8. 复核复现命令（只读，可在本机直接跑）

```powershell
Set-Location 'D:\Dev\SoundProject\SonicCheck'
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONIOENCODING='utf-8'
$py='C:\Program Files\Python311\python.exe'

& $py 'tests\test_bl006_step1.py'   # 期望 exit 0：结果: 109/109 通过
& $py 'tests\test_ai_provider.py'   # 期望 exit 0：结果: 37/37 通过
& $py 'tests\test_ai_core.py'       # 期望 exit 0：✓ 全部 57 项通过
& $py 'tests\test_ai_extra.py'      # 期望 exit 0：结果: 49/49 通过

git diff -- core/ai_client.py      # 只有这一处已跟踪文件修改
git status --short                 # 核对未跟踪项与未提交状态
git rev-parse HEAD                 # 期望 e8e9f802b7e185578a0487b28a03a4a53be99b9f
```

**代码审查入口（建议按顺序）**：

1. `core/ai_client.py`：`AIError` 构造与元数据（24-36 行）、`_NoRedirectHandler`（39-43 行）、`_is_timeout_reason`（46-58 行）、`chat` 分类分支（61-153 行）。
2. `core/ai_advise.py`：常量与静态提示词（25-58 行）、`build_messages`（113-153 行）、`parse_reply`（161-271 行）、`sanitize_usage`（274-288 行）、`classify_ai_error`（297-333 行）、`preflight_check`（336-362 行）、`plan_budget` / `budget_dict`（365-382 行）、`run_llm_advisory`（421-501 行）。
3. `tests/test_bl006_step1.py`：10 组覆盖对照验收报告 §2.3。

> 本文件仅为 Step 1 反馈与决策请求，不改变任务书 Step 0 设计结论；顾问席结论回填后，由所有者决定是否据此放行 Step 2。
