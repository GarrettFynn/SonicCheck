# BL-006「LLM 建议层接入 CLI `advise`」Step 1（core 层）验收报告

> **阶段**：Step 1（core 层 + 新测试）｜**日期**：2027-01-01｜**执行环境**：Windows，Python 3.11（`C:\Program Files\Python311\python.exe`）
> **基线**：`main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`（工作树改动仅限本报告 §1；未提交、未打 tag）
> **授权依据**：所有者对 Q-F1 / Q-A1 / Q-P1 / Q-E1 / Q-B1 / Q-V1 全部拍板「按推荐」，并明确「放行 Step 1」；授权范围仅限 core 层 + 新测试，不改 CLI / PRD / 冻结包，不提交、不推送、不发版。
> **结论**：**Step 1 实现完成，Step 1 指定测试与旧回归全绿（4 个套件，合计 252 项自报检查全部通过）**。请顾问席独立复核；请所有者批准后再进入 Step 2。

---

## 1. 产出清单（未提交）

| 文件 | 类型 | 字节 / 行数 | Git blob（`git hash-object`） | 说明 |
|---|---|---|---|---|
| `core/ai_client.py` | 修改（+84 / -16 行） | 7909 B / 183 行 | `28dc2bf26d22e4022ef989b40a2cd605d3777487` | `AIError` 可选结构化元数据；`chat(..., allow_redirects=True)`；结构化失败分类 |
| `core/ai_advise.py` | 新增 | 19825 B / 501 行 | `42601499f42527657e141ddce25190adc34fcd64` | CLI 专用 LLM 建议层纯函数模块（Qt-free，不读文件 / 不写文件 / 不联网） |
| `tests/test_bl006_step1.py` | 新增 | 32556 B / 726 行 | `1279a1e9598a02e3afe08e96b6d301195a2ca630` | Step 1 无网络测试（`main()` + `check` 脚本式），109 项检查 |
| `docs/reviews/ACCEPT_v3.4.0_BL-006_Step1_验收报告.md` | 新增 | 本文件 | — | Step 1 验收报告 |
| `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md` | 仅头部执行进展注记 + §12 追加执行状态行 | 回填前 60541 B / blob `f96e58612f807aca9356bac941267b93af32ff33` | 回填后见仓库文件 | 不改 Step 0 设计结论；复审包仍引用 v2 复审时 blob |

- **写前快照**：`C:\Users\Administrator\AppData\Local\DoubaoWork\User Data\Default\.doubaowork\agent_mode\workspace\.sessions\38462998032971522\agents\m_0cwrnfiQ7Z6\snapshots\bl006-step1-pre\`（含改造前 `ai_client.py` 与 `baseline.txt`，记录基线 HEAD）。
- 未改动：`cli/`、`core/ai_advisor.py`、`core/analyzer.py`、`core/ai_config.py`、`core/ai_budget.py`、`docs/tasks/PRD_v3.2.0_AI接入CLI.md`、`docs/design/AI_CLI.md`、`SonicCheckCLI.spec`、冻结包与既有测试文件。
- 工作树原有未跟踪项 `docs/skill/`、`ui-design-runs/` 保持未动、未入库。

## 2. 实现摘要

### 2.1 `core/ai_client.py`（向后兼容改造）

- **`AIError`**：签名 `AIError(message, *, status_code=None, kind=None, reason_code=None)`；`str(AIError)` 文本口径不变；旧 `AIError("...")` 位置构造完全兼容，元数据默认 `None`。
- **禁重定向能力**：新增 `_NoRedirectHandler(urllib.request.HTTPRedirectHandler)`，`redirect_request()` 返回 `None`；`chat(cfg, messages, max_tokens=None, temperature=0.2, allow_redirects=True)` 默认仍走 `urllib.request.urlopen`（GUI 行为不变），`allow_redirects=False` 走 `build_opener(_NoRedirectHandler()).open(...)`，3xx 作为 `HTTPError` 被捕获为结构化 `AIError(kind="http", status_code=3xx, reason_code="HTTP_3xx")`。
- **结构化分类（不看文本）**：
  - 配置错误：`kind="config"`，`reason_code` 为 `MISSING_API_KEY` / `INVALID_BASE_URL`；旧文本「请先填写 API Key」「请先填写 Base URL」「Base URL 只支持 http/https」保持不变。
  - 超时：`TimeoutError` / `socket.timeout` / `URLError` 的 reason 或 cause 为超时类型（含 `OSError.errno == ETIMEDOUT`）→ `kind="timeout"`、`reason_code="TIMEOUT"`；由 `_is_timeout_reason()` 按异常类型 / `__cause__` / `__context__` 递归判定，不匹配错误文本。
  - 网络：其他 `URLError`、`OSError` 以及 `http.client.HTTPException` → `kind="network"`、`reason_code="NETWORK_ERROR"`。
  - HTTP：`HTTPError` → `kind="http"`、`status_code=exc.code`、`reason_code=f"HTTP_{code}"`；文本保持既有 `HTTP {code} {reason}：{detail[:300]}` 口径。
  - 响应：非 JSON → `kind="response"`、`reason_code="MALFORMED_JSON"`；缺 `choices/message` 或 `content` 非 `str` → `kind="response"`、`reason_code="SCHEMA_INVALID"`；`extract_json()` 失败同样带 `kind="response"` / `MALFORMED_JSON`（返回类型与旧行为一致）。

### 2.2 `core/ai_advise.py`（新增；纯函数编排）

**复用边界（M-9）**：只复用 `core.ai_client.chat` / `extract_json`、`core.ai_budget.plan_messages_budget`、`core.ai_config` 常量与 Provider 归一化、`core.ai_providers.is_valid_base_url`；不导入 / 不修改 `core/ai_advisor.py`（GUI 整库顾问、命名、重复组保留、自然语言查询、多模态保持原样）；不直接改 `parse_brief_reply()`。

- **常量**：`LLM_SCHEMA="cli.advise.llm/1.0"`、`PAYLOAD_KIND="soniccheck.advise_summary"`、`PAYLOAD_SCHEMA="1.0"`、`EVIDENCE_SCOPE="aggregate_only"`、`LLM_REPLY_TOKEN_RESERVE=1200`、`MAX_SUMMARY_CHARS=200`、`MAX_TITLE_CHARS=60`、`MAX_DETAIL_CHARS=200`、`MAX_SUGGESTIONS=5`、`DEFAULT_CONFIDENCE=0.5`、`PRIORITIES=("high","medium","low")`、4 个 LLM 错误码、`SKIP_NO_DATA` / `SKIP_NO_RULE_FINDINGS`、静态 `SYSTEM_PROMPT`。
- **`build_messages(rule_summary, rules, unverified_count=0, filters=None)`**：返回 `[system, user]`；user JSON 仅含白名单字段 `kind / schema / scope / rule_summary / rules / unverified_count`；`rule_summary` 仅 `total / returned / by_severity(high/medium/low) / by_rule(非负 int)`；`rules[]` 仅保留 `count > 0`，字段固定为 `rule_id / severity / title / count / suggested_action`，保持调用方传入顺序（由 Step 2 按 `RULE_ORDER` 传入）；`json.dumps(..., sort_keys=True)`；不序列化 `advisory[]` / rows / 证据 / 路径 / 标签 / 凭据。
- **`parse_reply(content, allowed_rule_ids)`**：`extract_json` 后必须为 `dict`（否则 `MALFORMED_JSON`）；`summary` 必须为非空 `str`，trim 后截断 200 字；`suggestions` 必须为 `list`，0 条 → `EMPTY_SUGGESTIONS`，>5 条 → `SCHEMA_INVALID`（拒绝不截断）；每项 `title` 非空 `str` 截断 60、`detail` 必须 `str`（允许空串）截断 200、`priority` 缺省 `medium` 且仅 `high|medium|low`、`related_rule_ids` 必须为 `list[str]`（非 `str` 报错；未知或未命中的 ID 丢弃、去重；仅限出站 `rules[]` 中 `count>0` 的规则）、`confidence` 缺省 `0.5`（`bool` / `NaN` / `Infinity` / 非数值报错；`int/float` 夹到 `0..1`）；按 `priority` 高→中→低稳定排序并赋 `id=llm_001…`、`source="llm"`；字段仅 `id / source / priority / title / detail / related_rule_ids / confidence`；返回 `{"summary", "suggestions"}`。
- **`sanitize_usage(usage)`**：仅保留 `prompt_tokens / completion_tokens / total_tokens` 三键的非负 `int`（排除 `bool`）；额外字段丢弃；任一非法值整体返回 `None`；部分键保留、不补造；非 `dict` / 空 `dict` → `None`。
- **`classify_ai_error(exc)`**：仅依据 `kind / status_code / reason_code` 映射；`timeout` → `E_LLM_TRANSIENT / TIMEOUT / retryable=true`；`network` → `E_LLM_TRANSIENT / NETWORK_ERROR / true`；`http` 408/425/429/5xx → `E_LLM_TRANSIENT / HTTP_x / true`；3xx → `E_LLM_UNAVAILABLE / HTTP_x / false`（message 明确「已拒绝跟随」）；其他 4xx → `E_LLM_UNAVAILABLE / HTTP_x / false`；`response` → `E_LLM_RESPONSE_INVALID / MALFORMED_JSON|SCHEMA_INVALID|EMPTY_SUGGESTIONS / true`；`config` → `E_LLM_UNAVAILABLE / reason / false`；无元数据兜底 `E_LLM_UNAVAILABLE / UNKNOWN_ERROR / false`；所有 message 为固定文案，不回显原始错误文本。
- **`preflight_check(cfg, vault_locked=False)`**：顺序为「未启用 → `LLM_DISABLED`」「空 / 非法 `base_url` → `INVALID_BASE_URL`」「OpenAI 兼容且 key 为空 → `vault_locked ? PORTABLE_VAULT_LOCKED : MISSING_API_KEY`」；Ollama 或 OpenAI 已有可用 key 时，`vault_locked=True` 不阻断；错误结构含 `provider_type / model / code / reason_code / message / retryable`。
- **`plan_budget(messages, cfg)` / `budget_dict(plan)`**：单次调用；`limit=cfg.max_tokens`（非法 / 非正数回退 `DEFAULT_MAX_TOKENS`），固定回复预留 `1200`；`budget_dict` 输出 `{calls:1, est_prompt_tokens, est_reply_tokens, limit, within_limit}`。
- **`run_llm_advisory(cfg, context, chat_fn=None)`**：返回 `{status, llm_advisory, error, policy_status}`；`context.skip_reason` 为 `NO_DATA` / `NO_RULE_FINDINGS` 时直接 `skipped`（不读 `cfg`、不调用 `chat_fn`）；预检失败返回 `preflight_error`；预算超限返回 `preflight_error`（`E_LLM_BUDGET_EXCEEDED / BUDGET_EXCEEDED`，附 `provider_type / model / budget`，不调用 `chat_fn`）；`chat_fn` 调用固定为单次 `max_tokens=1200, temperature=0.2, allow_redirects=False`；`AIError` / 响应非 `dict` / `content` 非 `str` / 解析失败均转为 `fallback`（保留规则结果语义，错误结构仅 4 键，`usage=None`）；成功时 `llm_advisory` 含 `schema / status="ok" / source="llm" / evidence_scope / provider_type / model / summary / suggestions / budget / usage`；`policy_status` 为 `ok` / `fallback_rule_only` / `skipped`。

### 2.3 `tests/test_bl006_step1.py`（新增）

无网络、fake `chat`，共 10 组 109 项检查：

1. `AIError` 元数据向后兼容 / 构造兼容；
2. `chat` 超时 / HTTP / 响应 / 配置分类（含「文本含 timeout 但非超时类型」反例）；
3. `allow_redirects` 默认兼容与 `False` 时自定义 opener / `redirect_request()` 返回 `None`；
4. 出站载荷白名单 + canary（业务载荷 / 提示词不含用户数据或凭据）；
5. `extract_json` 容错与 `parse_reply` 严格校验（含 0 条 / 6 条 / NaN / Infinity / bool / `related_rule_ids` 过滤 / 排序重编号）；
6. `sanitize_usage` 三键白名单；
7. `classify_ai_error` 结构化分类（不匹配文本、无元数据兜底不泄漏原文）；
8. `preflight_check`（按 Provider 限定保险箱：OpenAI / Ollama / 已有 key）；
9. 预算计划与超限不调用 `chat_fn`；
10. `run_llm_advisory` 编排：成功 / 运行期失败 / 非法响应 / skip（`NO_DATA`、`NO_RULE_FINDINGS`）/ Ollama + 锁定保险箱 / 预检失败。

## 3. 验证结果（最终字节重跑）

| 套件 | 命令 / 环境 | 结果 |
|---|---|---|
| `tests/test_bl006_step1.py` | `& 'C:\Program Files\Python311\python.exe' 'D:\Dev\SoundProject\SonicCheck\tests\test_bl006_step1.py'` | exit 0，**109/109 通过** |
| `tests/test_ai_provider.py` | 同上解释器，`QT_QPA_PLATFORM=offscreen` | exit 0，**37/37 通过** |
| `tests/test_ai_core.py` | 同上解释器，`QT_QPA_PLATFORM=offscreen` | exit 0，**全部 57 项通过** |
| `tests/test_ai_extra.py` | 同上解释器，`QT_QPA_PLATFORM=offscreen` | exit 0，**49/49 通过** |

- 合计自报检查 **252 项全部通过**。
- **补充本地回环验证（未入库）**：临时脚本在 `127.0.0.1` 起 A / B 两个 `ThreadingHTTPServer`，A 对 `chat(allow_redirects=False)` 返回 HTTP 302 指向 B；结果为 `AIError(kind=http, status=302, reason=HTTP_302)`，命中计数 `A=1 / B=0`，证明真实 `urllib` 路径下 3xx 不跟随、B 端点零请求。该脚本位于本次会话工作区 `verify_redirect.py`，不属于仓库测试；Step 2 仍按任务书用双 trap 做正式验收。
- 未运行 `tests/run_all.py` 与 `tests/test_ai_cli_*.py`：Step 1 授权范围仅 core + 新测试，CLI 未改动；全量与 CLI 回归属于 Step 2 / Step 3 门禁。

## 4. 任务书 Step 1 条目对照

| Step 1 要求 | 落点 / 证据 | 结果 |
|---|---|---|
| `AIError` 可选元数据、文本不变、GUI 兼容 | `core/ai_client.py`；`test_bl006_step1.py` 第 1 组；`test_ai_provider` / `test_ai_core` / `test_ai_extra` 全绿 | ✅ |
| `chat(..., allow_redirects)` 默认兼容、`False` 禁用重定向 | `core/ai_client.py`；第 3 组；补充 A→B 302 回环实测 | ✅ |
| `kind` 分类 `config/timeout/network/http/response`，按类型 / cause 不匹配文本 | `core/ai_client.py`；第 2、7 组 | ✅ |
| 出站载荷递归白名单，`rules[]` 仅 `count>0`、静态 `suggested_action`、无 canary | `build_messages`；第 4 组 | ✅ |
| 严格解析：合法 / 围栏 / 前后文字、0 条 / >5 条、类型 / 长度、`related_rule_ids` 仅出站命中、`confidence` NaN/Infinity/bool/越界 | `parse_reply`；第 5 组 | ✅ |
| `usage` 三键白名单，额外字段丢弃、非法值整体 `None` | `sanitize_usage`；第 6 组 | ✅ |
| `classify_ai_error` 映射、`retryable`、3xx/4xx/5xx、不匹配文本 | `classify_ai_error`；第 7 组 | ✅ |
| 凭据零泄漏：fake `chat_fn` 抛含 `test-key` 的 `AIError`，转换结果不含 `test-key` | 第 10 组（`sk-test-key-123` canary 断言）；错误 message 固定文案 | ✅ |
| 预检（未启用 / 非法 URL / 缺 key / 保险箱按 Provider） | `preflight_check`；第 8 组；Ollama + 锁定保险箱仍成功（第 10 组） | ✅ |
| 预算计划 `calls=1`、`reply=1200`、`limit=cfg.max_tokens`；超限不调用 `chat_fn` | `plan_budget` / `budget_dict` / `run_llm_advisory`；第 9 组 | ✅ |
| `run_llm_advisory` 成功 / 运行期 fallback / skip 编排与 `evidence_scope` | `run_llm_advisory`；第 10 组 | ✅ |
| 旧回归 `test_ai_provider.py` / `test_ai_core.py` / `test_ai_extra.py` 全绿 | §3 表，最终字节重跑通过 | ✅ |
| 仅改 core + 新测试；不改 `core/ai_advisor.py`；不提交 / 推送 / 发版 | §1 清单与 `git status --short`；无 `git add` / `commit` / `push` / tag | ✅ |

## 5. 边界与未完成项

- **已遵守**：仅动 `core/ai_client.py`（修改）与 `core/ai_advise.py`、`tests/test_bl006_step1.py`、本报告（新增），任务书仅 §12 追加状态；未改 CLI、PRD、`AI_CLI.md`、冻结包、GUI、`core/ai_advisor.py`、`core/analyzer.py`、版本常量；未提交、未推送、未发版。
- **Step 2 未开始（待授权）**：双 flag 接入、`cli/errors.py`、`cli/protocol.py` 1.2、`cli/commands/advise.py` 接线与移除例行日志 root 路径、`capabilities`、PRD / `AI_CLI.md` 契约同批先行、`tests/test_bl006_step2.py`、M-5~M-8 硬验收门（零读取 spy、出站隐私与日志闭合、文档同批、只读相对基线）、旧 CLI 回归等，均未动。
- **Step 3 未开始**：总验收、冻结包重打、`BACKLOG` / `PLAN` / `handoff` 状态回填、全量 `run_all.py`、`audit_slots_dynamic.py`、`test_ai_cli_frozen.py` 期望改 `1.2`、发布说明草稿等。
- **未授权事项**：`git add` / commit / push、发版 / tag / Release 均未做，等待所有者另行专项授权。

## 6. 停点与申请

1. 请顾问席独立复核本 Step 1 产出（重点：`core/ai_client.py` 兼容性与结构化分类、`core/ai_advise.py` 白名单 / 严格解析 / 错误分类、`tests/test_bl006_step1.py` 覆盖与负例）。
2. 请所有者批准后放行 **Step 2**（CLI 接入 + 契约文档先行 + mock HTTP；M-5~M-8 为不可降级硬门）；若复核发现需返修，先按意见修订并重跑本报告 §3 全部四个套件。
3. 在获得下一步授权前，停在 Step 1，不改 CLI / PRD / 冻结包，不提交、不推送、不发版。
