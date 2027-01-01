# BL-006「LLM 建议层接入 CLI `advise`」Step 0 设计稿 · 顾问席复审包（v2，已回填复审结论）

> **提交**：主脑席（执行层） → 顾问席（独立复审）｜**整理日期**：2027-01-01｜**状态**：已复审「有条件通过」；M-1~M-9 已落入任务书 v2；Step 1 待所有者拍板 6 个 Q + 回读核验后放行；Step 2 / Step 3 未放行；未修改任何代码，未运行测试，未提交 / 推送 / 发版
> **复审对象**：`docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md`（Step 0 设计稿 v2；blob `f96e58612f807aca9356bac941267b93af32ff33`，60541 bytes；v1 复审时 blob `88a95021e853f1adaf13c2c3d0ad62dfc4f4e421`）
> **基线**：`main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`（顾问席复审基线一致）；工作树未跟踪：`docs/skill/`、`ui-design-runs/` 及本包 / 任务书（本包自身未跟踪）
> 本包代码行号均按上述 HEAD 在 2027-01-01 只读实测，可直接回仓库核对

---

## 0. 一页速览（30 秒）

| 项 | 内容 |
|---|---|
| **审什么** | BL-006 Step 0 设计稿：① 现状矩阵（S1–S14）② CLI 契约（双 flag 授权 / 出站白名单 / `llm_advisory` 隔离 schema / 失败分层 / 预算 / 凭据）③ 6 个待拍板 Q ④ Step 1–3 分步计划与验收 |
| **复审结论** | **有条件通过**：6 个 Q 推荐方向均同意；M-1~M-9 必须修改项；仅条件放行 Step 1（core + 新测试）；Step 2 / Step 3 未放行；不授权提交 / 推送 / 发版 |
| **v2 状态** | M-1~M-9 已全部落入任务书 v2，本包同步回填；待所有者拍板 6 个 Q 并明确「放行 Step 1」；回读核验已做（见任务书 §11 / §12） |
| **核心方案** | `--llm` + `--allow-network` 双闸；默认关闭零配置 / 零凭据 / 零网络；出站业务载荷只发聚合计数 + 静态规则目录（含 `suggested_action`）；凭据仅 OpenAI 在 Authorization 头发往已配置端点，Ollama 不发，CLI 禁重定向；`llm_advisory` 独立字段；预检不可用 / 预算超限 → exit 21，运行期请求失败 → exit 0 + 规则结果保留 + `status="fallback"` + 显式 warnings；4 个 LLM 码（总数 29）；`CLI_SCHEMA_VERSION` 1.1→1.2 |
| **硬边界** | 不改 GUI / `core/ai_advisor.py` 既有行为 / `core/analyzer.py` / `ENGINE_VERSION=1` / `SCHEMA_VERSION=6`；LLM 层相对既有基线不新增写入；不自动重试；不把 LLM 建议并入 `advisory[]` |
| **本批不做** | MCP（BL-007）、写操作、流式 / 多轮 / 多模态 / 工具调用、自动重试、CLI 便携保险箱凭据 / 解锁、提交 / 推送 / 发版 |

---

## 1. 复审范围

| 在范围（请审） | 不在范围（不用看） |
|---|---|
| 现状矩阵是否与代码一致、可复核；契约有无内部矛盾 / 是否破兼容面；6 个 Q 的推荐口径；失败分层与错误码是否自洽；出站隐私白名单是否足够；预算 / 凭据边界是否可机器验收；Step 1–3 计划 / 停点 / 测试是否可执行 | Step 1–3 具体代码实现与代码质量；GUI AI 辅助改造；BL-007 MCP；发版与 tag / Release |

背景一句：BL-008 / v3.3.0 已发布并交付（`HEAD e8e9f80`）；按 `PLAN_v0.2_后续计划.md` 的下一主线是 **BL-006 LLM 建议层**（P3，规模 M），进入批次先落任务书并复审，通过前不进编码。

---

## 2. 与 PLAN / PRD 的衔接核对

| 来源 | 约束 / 条款 | 本稿落点 |
|---|---|---|
| PLAN §2 P3 | 默认关闭 + 显式 `--llm` + 联网授权 | 任务书 §5.1 双 flag `--llm` + `--allow-network`；保留 `validate_root → 组合校验`，非法目录 `E_PATH_*` 优先；合法目录单给任一 `E_BAD_ARGS`；spy 证明零读取 / 零网络 |
| PLAN §2 P3 | 复用既有 Provider / 凭据 | 任务书 §5.6：仅 `core.ai_config.load()`；不写凭据、不新增 Provider、不提供 CLI URL / Key 覆盖；OpenAI 仅 Authorization 头发往已配置端点；Ollama 不发 Authorization；CLI 禁重定向 |
| PLAN §2 P3 | 出站隐私与输出脱敏分开 | 任务书 §5.3 白名单（业务载荷 / 请求体+头 / 输出日志三层）与 §5.8 对照表：`--redact-paths` 只做输出后处理，不替代出站白名单 |
| PLAN §2 P3 | 限额可执行但不承诺硬费用上限 | 任务书 §5.7：`cfg.max_tokens` + 固定回复预留 1200 + 发前 `plan_messages_budget`；超限预检 exit 21；聚合载荷固定，默认 200k 不会形成无界请求；明确只是护栏 |
| PLAN §2 P3 | `llm_advisory` 隔离 | 任务书 §5.4：独立对象 `cli.advise.llm/1.0`；`advisory[]` / `summary` / ID / 排序 / 判定评分不变 |
| PLAN §2 P3 | 失败分可重试 / 不可重试且规则回退显式 | 任务书 §5.5 + Q-F1：4 个 LLM 错误码；预检 exit 21；运行期失败 exit 0 + 规则保留 + `status="fallback"` + warnings；运行期错误码只挂 `llm_advisory.error`，不触发进程 21 |
| PRD B-05 | 首期只做规则建议；LLM 后置且默认关闭 | 默认行为零变化；启用后 `llm_advisory` 不进入 `advisory[]` |
| PRD EX-11 | 启用 LLM 但其不可用 → `E_LLM_UNAVAILABLE`（21） | 预检不可用 / 预算超限走 21；已发请求后的运行期失败回退 exit 0（顾问席同意 Q-F1，HTTP 401 属运行期）；**PRD / AI_CLI 契约在 Step 2 同批先行修改（M-7）** |
| PRD AC-P2-3 | 每条 advisory 带 `rule_id / evidence / source` | 规则侧不改；LLM 建议在独立 schema 中带 `source:"llm"`，不混入规则 `advisory[]` |

---

## 3. 现状矩阵（as-built，S1–S14）

| # | 现状面 | 当前行为 | 代码依据（HEAD `e8e9f80`） |
|---|---|---|---|
| S1 | CLI `advise` 入口 | 纯规则建议；`base` 固定 `schema:"cli.advise/1.0"`、`policy.llm_enabled:false`、`llm_advisory:null`；`notes` 写明不读凭据 / 不联网 | `cli/commands/advise.py:191-302`（`base` 202-216；早返 220-223；`return` 301-302） |
| S2 | 规则建议 | 7 条规则 + 固定 `RULE_ORDER`；每条 `id/rule_id/severity/subject/title/evidence/suggested_action/confidence` + `source:"rule"`；`summary` + `unverified[]` | `advise.py:22-73`、`:243-297` |
| S3 | 参数 | 仅 `dir` + `--min-severity`（high/medium/low，默认 low）+ `--limit`（1~1000，默认 100）；`FORMAT_CHOICES["advise"]=("json","text")` | `cli/args.py:248-255`、`:51` |
| S4 | 全局选项 | `--format` / `--out` / `--pretty` / `--log-file` / `--quiet` / `--redact-paths`；命令前只接受共享全局选项，命令后同名选项覆盖 | `cli/args.py:64-95`、`:509-533` |
| S5 | 错误码 / 退出码 | 26 个错误码；`E_LLM_UNAVAILABLE=(21, True, ...)` 已注册未使用；`advise` 退出码 `[0,2,13,20]` | `cli/errors.py:18-55`（44 行）；`cli/commands/capabilities.py:85` |
| S6 | 协议 | `CLI_SCHEMA_VERSION="1.1"`；envelope 顶层 7 键；失败 `data:null`；`_fail` 不写 `--out`；`redact_paths` 只替换曲库根路径（`data` / `warnings` / `error.details`） | `cli/protocol.py:30`、`:37-58`、`:154-195`；`cli/app.py:230-270` |
| S7 | `capabilities` | 声明 params / output_schema / exit_codes / error_codes / conventions / safety；含 `no_telemetry`、`secrets_never_printed` 等 | `cli/commands/capabilities.py:85`、`:102-207` |
| S8 | AI 配置 | `core.ai_config.load()` 从 `active_config_dir()/ai_config.json` 读取（受 `SONICCHECK_CONFIG_DIR` 隔离）；`api_key` 经 DPAPI 解密（非 `dpapi:` 旧字段按明文）；解密失败返回空串；`save()` 才加密写盘 | `core/ai_config.py:79-110`、`:179-209`；`core/user_paths.py:31-77` |
| S9 | 便携保险箱 | `credential_vault.json` 需口令；CLI 无口令通道、不尝试解锁；`key_status()` 可只读判断 `vault_locked`；GUI 解锁只在 GUI 进程内存（`app_controllers.py:1090-1095`），CLI 读不到 | `core/ai_config.py:113-153`；`core/portable_vault.py`；`app_controllers.py:1090-1095`、`:2001-2007` |
| S10 | Provider 规则 | OpenAI 兼容需 `enabled+base_url+api_key`；Ollama 只需 `enabled+base_url` 且空 key 不发 Authorization；`is_valid_base_url` 只允许 http/https 带主机名 | `core/ai_providers.py:74-97`；`core/ai_client.py:36-55` |
| S11 | AI 客户端 | 标准库 urllib `POST {base_url}/chat/completions`；失败抛 `AIError`，HTTPError 文本含响应体前 300 字；无 `status_code` / `kind` 属性；POST 遇 301/302/303 时 urllib 会保留原请求头构造重定向请求（可能把 Authorization 带往别的主机） | `core/ai_client.py:21-88`（Authorization:53-55；HTTPError:65；URLError:73）、`extract_json`:91-116；`urllib/request.py:679-685` |
| S12 | 预算工具 | `estimate_messages` / `plan_messages_budget` / `describe_payload` 可复用；配置默认 `max_tokens=200_000`；`describe_payload._TAG_MARKERS` 含 `"title":`，不可作为无标签 oracle | `core/ai_budget.py:25-58`、`:110-118`、`:123-125`、`:154-173`；`core/ai_config.py:34` |
| S13 | GUI AI 辅助（既有全量能力） | `core/ai_advisor.py` 覆盖：整库顾问 `library_stats` / `build_brief_messages` / `parse_brief_reply`（返回 `{title,detail,priority}`，只送统计摘要）；命名建议 `build_naming_messages` / `parse_naming_reply`；重复组保留 `build_duplicate_messages` / `parse_duplicate_reply` / `duplicate_signature` / `dupkeep_cache_key`；自然语言查询 `build_query_messages` / `parse_query_reply` / `apply_natural_query` / `query_cache_key`；灰区裁决 `build_verdict_messages` / `parse_verdict_reply`；多模态 `build_multimodal_verdict_messages`；均只建议、不改判定评分、不阻塞主流程，带缓存键与批量预算 | `core/ai_advisor.py:30-67`、`:85-237`（灰区/命名）、`:239-295`（整库顾问）、`:303-440`（重复组保留）、`:442-558`（自然语言查询）、`:560+`（多模态）；`docs/design/AI_ASSIST.md` |
| S14 | 测试锚点 | phase2 断言 `llm_advisory=null` / `policy.llm_enabled=false` / 顶层键；protocol 断言 `advise` 退出码 `[0,2,13,20]`；frozen 测试硬编码 `schema_version=="1.1"`；`test_ai_core.py` 含整库顾问等既有 AI 测试 | `tests/test_ai_cli_phase2.py:459-545`、`:714-717`；`tests/test_ai_cli_protocol.py:231-235`、`:313-335`；`tests/test_ai_cli_frozen.py:174`；`tests/test_ai_core.py` |

**现状提示（v2 补全）**：

- `connect_readonly` 遇损坏库会自愈重建（`cli/library.py:57-102`），属既有只读命令边界；本批不改，只保证 **LLM 层相对既有基线不新增写入**（健康库字节 / mtime 不变；损坏库用两副本默认 vs LLM 比较，不要求损坏库绝对零写入）。
- `advise` 例行日志记录 `root` 绝对路径（`cli/commands/advise.py:298-300`）；Step 2 移除该例行日志中的绝对路径（`meta.out` 保留实际路径为既有显式例外）。
- 本批**只复用** `core.ai_client.chat` / `extract_json`、`core.ai_budget` 公共预算能力与既有配置读取；**不修改** `core/ai_advisor.py` 既有 GUI 解析器 / 提示词 / 缓存行为；CLI 专用解析器放新模块 `core/ai_advise.py`（原因：CLI 需要 `summary` / `related_rule_ids` / `usage` 白名单 / 严格类型与数值校验 / `evidence_scope` 等独立契约，直接改 `parse_brief_reply()` 会扩大 GUI 回归面）。`tests/test_ai_core.py` 的整库顾问等既有 AI 测试列为 Step 1 旧回归锚点。

---

## 4. 契约摘要（v2；详细 schema 见任务书 §5）

### 4.1 参数与授权

- `--llm`（flag，默认 false）：请求启用可选 LLM 建议层；不是联网授权。
- `--allow-network`（flag，默认 false）：显式授权向既有配置 Provider 发起出站 HTTP（本地 Ollama 也要求）。
- 顺序保留 `validate_root → 参数组合校验`：非法目录优先 `E_PATH_*`（13）；合法目录单给任一 → `E_BAD_ARGS`（exit 2），details 对称 `{param, requires, missing:true, network_sent:false, credentials_read:false}`；**未调用 `connect_readonly()`、未读配置、未解密凭据、未联网**。
- 都不给 → 完全保持现状（不读配置 / 凭据、不联网、`llm_advisory=null`）；都给才进入 LLM 流程。
- 不提供 CLI 的 `--base-url` / `--api-key` / `--provider` 覆盖参数。
- **零读取可证伪（M-5）**：默认关闭、两种单 flag、skip 路径用 spy / monkeypatch 断言 `core.ai_config.load()`、`dpapi.decrypt()` 未调用；两种单 flag 还不得调用 `connect_readonly()`。

### 4.2 失败分层（Q-F1，顾问席同意）

| 阶段 | 情形 | 退出码 / envelope | 规则结果 | `llm_advisory` |
|---|---|---|---|---|
| 预检（未发请求） | 未配置 / `enabled=false` / OpenAI 缺 key / 非法 base_url / 适用的保险箱锁（仅 OpenAI 且无其他可用 key） | 21，`ok:false`，`data:null`，`E_LLM_UNAVAILABLE`，`retryable=false`；`details.reason_code` + `fallback.hint` | 不随 envelope 返回（提示同时去掉 `--llm` 与 `--allow-network` 重跑） | 无（`data=null`） |
| 预检（未发请求） | 预算超限 | 21，`ok:false`，`data:null`，`E_LLM_BUDGET_EXCEEDED`，`retryable=false` | 同上 | 无 |
| 运行期（已发 1 次请求） | 结构化超时（`kind="timeout"`）/ 网络 / 408 / 425 / 429 / 5xx | 0，`ok:true`；`warnings` 显式回退 | **保留且与规则模式一致** | `status:"fallback"`，`error.code="E_LLM_TRANSIENT"`，`retryable:true` |
| 运行期 | HTTP 3xx（禁重定向，不跟随）/ 400 / 401 / 403 / 404 / 405 / 413 / 422 | 0，`ok:true`；`warnings` 显式回退 | 保留 | `status:"fallback"`，`error.code="E_LLM_UNAVAILABLE"`，`retryable:false` |
| 运行期 | 非法 JSON / 结构不符 / 类型错误 / NaN / Infinity / >5 条 / 0 条有效建议 | 0，`ok:true`；`warnings` 显式回退 | 保留 | `status:"fallback"`，`error.code="E_LLM_RESPONSE_INVALID"`，`retryable:true` |
| 跳过 | `NO_DATA`（无库或无曲目）/ `NO_RULE_FINDINGS`（有曲目但过滤后无候选） | 0，`ok:true` | 保留（空） | `status:"skipped"`，`reason_code` 对应；**不读配置、不调 `dpapi.decrypt`、不联网** |
| 成功 | 合法响应 | 0，`ok:true` | 保留 | `status:"ok"`，1~5 条 suggestions，独立 schema |

- **运行期错误码只出现在 `data.llm_advisory.error`，不触发 `ERROR_SPECS` 的进程 exit 21**；`E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID` 本批只出现在运行期子对象；HTTP 401 属运行期（只有实际响应才能证明凭据被拒）。
- CLI 边界必须 `except AIError` 并转安全结构，禁止原始 `AIError` 逃逸到 `cli/app.py:230-237` 未预期异常日志。

### 4.3 出站载荷（只发聚合；三层验收）

```json
{
  "kind": "soniccheck.advise_summary",
  "schema": "1.0",
  "scope": {"min_severity": "low", "limit": 100},
  "rule_summary": {"total": 12, "returned": 12,
                   "by_severity": {"high": 3, "medium": 5, "low": 4},
                   "by_rule": {"RULE_FAKE_LOSSLESS_REVIEW": 3}},
  "rules": [{"rule_id": "RULE_FAKE_LOSSLESS_REVIEW", "severity": "high",
             "title": "疑似假无损，建议人工复核", "count": 3,
             "suggested_action": "查看频谱与判定依据；确认后再考虑重命名 / 隔离（本命令不改文件）"}],
  "unverified_count": 2
}
```

- `rules[]` 仅当前 `policy.rule_ids` 中 `count>0` 的静态规则；按 `RULE_ORDER`；`suggested_action` 为静态常量（采纳顾问席可选建议）。
- **业务载荷**（提示词 / user JSON）：不含根路径 / 任意路径 / `rel_path` / `subject` / 文件名 / 歌名 / 歌手 / 专辑 / 歌词 / 标签 / 逐首 `evidence` / `unverified` 明细 / 音频 / 封面 / 频谱图 / API Key / 配置路径 / 主机名 / 服务端错误体。
- **HTTP 请求体与请求头**：API Key 不进入提示词 / 请求 JSON；OpenAI 兼容仅在 `Authorization: Bearer <key>` 头发往已配置端点；Ollama 不发 `Authorization`；**CLI 禁用重定向**（`chat(..., allow_redirects=False)`），3xx 不跟随、不二次出站。
- **输出 / 日志**：key 与原始响应体不出现在 stdout / stderr / `--log-file` / `--out` / `llm_advisory`；移除 `advise` 例行日志的 root 绝对路径。
- **验收 oracle（M-6）**：不使用 `describe_payload(...).has_tags == false`（`_TAG_MARKERS` 含 `"title":` 会误报）；改为**递归结构白名单 + 唯一 canary 值**，分别检查业务载荷、原始请求体、请求头、stdout / stderr / `--out`。

### 4.4 响应与输出隔离

- `llm_advisory.schema="cli.advise.llm/1.0"`、`source:"llm"`、`evidence_scope:"aggregate_only"`（ok / fallback / skipped 均有）；`status ∈ ok|fallback|skipped`。
- 成功：`provider_type` / `model`（skipped 可 null）/ `summary`(trim 后非空、≤200) / `suggestions`(1~5, `id=llm_001…`, `priority` 缺省 medium 且限 high|medium|low, `title` 非空 ≤60, `detail` str ≤200, `related_rule_ids` 仅本次出站 `rules[]` 中 `count>0`, `confidence` 有限数值非 bool 夹 0..1 缺省 0.5 并标注模型自报未校准) / `budget{calls:1, est_prompt_tokens, est_reply_tokens:1200, limit, within_limit}` / `usage`。
- 严格解析：`extract_json` → 顶层 dict；未知顶层字段忽略；**>5 条 suggestions 拒绝（`SCHEMA_INVALID`）不截断**；0 条 → `EMPTY_SUGGESTIONS`；NaN / Infinity / 非 str 类型拒绝，不用 `str(任意对象)` 兜底。
- `usage` 白名单：仅 `prompt_tokens` / `completion_tokens` / `total_tokens` 三个非负 int（非 bool）键；其他字段丢弃；非法值整体 `null`；不透传服务端字典。
- 顶层 `advisory[]` / `summary` / `unverified[]` 仍是规则结果；`policy` 启用时增 `llm_network_authorized` / `llm_status`（`ok|fallback_rule_only|skipped`）/ `llm_budget_limit`（`skipped` 时 `null`）/ `llm_max_reply_tokens`，默认关闭时 `policy` 不增键。

### 4.5 凭据、保险箱、日志与预算

- **便携保险箱（M-2）**：CLI 不提供口令输入、不尝试解锁；`vault_locked` 仅在 OpenAI 兼容且 `cfg.api_key` 为空（无其他可用 key）时阻断，`reason_code="PORTABLE_VAULT_LOCKED"`、`retryable=false`；**Ollama + 锁定保险箱不阻断，仍成功且无 Authorization**。删除「GUI 解锁后重试 CLI」暗示——GUI 解锁只在 GUI 进程内存；提示改为「本批 CLI 不支持便携保险箱凭据；请改用 CLI 可读取的 DPAPI／兼容配置，或改用 Ollama」。
- **结构化超时（M-3）**：`AIError` 增加可选 `status_code` / `kind`（`config|timeout|network|http|response`）/ `reason_code`；`TimeoutError` / `socket.timeout` / `URLError.reason` 超时按类型 / cause 分类为 `kind="timeout"`、`TIMEOUT`，不匹配文本；`str(AIError)` 文本保持兼容。
- **日志**：只记录阶段、状态、耗时、`reason_code`、`http_status`；不记请求体 / 响应体 / 异常全文 / cfg；错误只输出固定中文文案；不输出 `base_url` / 配置路径 / 密文 / key / Authorization。
- **预算（Q-B1）**：护栏 = `cfg.max_tokens`（默认 200k）；固定回复预留 1200，请求 `max_tokens=1200`；发前 `plan_messages_budget`；单次调用、不自动重试；超限预检 21；聚合载荷固定，默认 200k 不会形成无界请求；明确不承诺硬费用上限；不加 CLI 预算参数。
- **版本（Q-V1）**：`CLI_SCHEMA_VERSION` 1.1→1.2；`COMMAND_OUTPUT_SCHEMAS["advise"]` 保持 `cli.advise/1.0`；`llm_advisory.schema` 独立 `cli.advise.llm/1.0`；`COMMAND_EXIT_CODES["advise"]` 加 21；`capabilities.conventions.llm_advise` 写明失败分层语义，`safety` 增 `llm_opt_in_network` / `llm_never_writes`（注明仅 LLM 层不新增写入）/ `llm_no_verdict_effect`；错误码 26→29；目标 v3.4.0，Step 1–3 `APP_VERSION` 仍 3.3.0（发版批再改）；`ENGINE_VERSION=1` / `SCHEMA_VERSION=6` 不动。

---

## 5. 6 个 Q 与顾问席结论

| 编号 | 问题 | 推荐 | 顾问席 2027-01-01 结论 | 所有者 |
|---|---|---|---|---|
| **Q-F1** | LLM 失败时退 21 还是保留规则结果？ | 分层：预检不可用 / 预算超限 → exit 21（`ok:false`、`data:null`）；运行期失败 → exit 0 + 规则结果 + `fallback` + warnings | **同意分层**；HTTP 401 属运行期；`E_LLM_UNAVAILABLE.retryable=false` 可接受；运行期错误码不触发进程 21 | 待拍板 |
| **Q-A1** | 参数命名与双闸形态 | `--llm` + `--allow-network`；仅 `advise`；不提供 URL / Key 覆盖 | **同意**；补齐对称 `details`；保留 `validate_root → 组合校验`，非法目录 `E_PATH_*` 优先 | 待拍板 |
| **Q-P1** | 出站载荷范围 | 只发聚合计数 + 固定规则目录 | **同意**；区分业务载荷 / 请求体 / 请求头；OpenAI 在 Authorization 头发 key；Ollama 不发；禁重定向；可附静态 `suggested_action` | 待拍板 |
| **Q-E1** | 失败分类新增 3 码（总 29）并改 `E_LLM_UNAVAILABLE.retryable=false` | 4 个码全部 exit 21；`E_LLM_UNAVAILABLE` false、`BUDGET_EXCEEDED` false、`TRANSIENT` true、`RESPONSE_INVALID` true | **同意**；`TRANSIENT` / `RESPONSE_INVALID` 本批仅运行期 fallback 内出现、进程 exit 0；须在 capabilities 与文档写清 | 待拍板 |
| **Q-B1** | 限额落地 | 复用 `cfg.max_tokens` + 固定回复预留 1200 + 单次调用；不加 CLI 参数 | **同意**；固定聚合载荷 + 1200 上限使默认 200k 不无界；不承诺硬费用上限 | 待拍板 |
| **Q-V1** | 版本与协议 | 目标 v3.4.0；`CLI_SCHEMA_VERSION` 1.2；`cli.advise/1.0` 保持；`APP_VERSION` 发版批再改 | **同意**；`APP_VERSION` / `ENGINE_VERSION` / `SCHEMA_VERSION` 本批不动；`capabilities` 补失败分层语义 | 待拍板 |

**放行条件**：所有者对 6 个 Q 明确拍板 + M-1~M-9 落入任务书修订版并只读回读核验（已满足 v2）→ 条件放行 Step 1（仅 core + 新测试，`AIError` 文本与 GUI 默认调用兼容）；Step 2 / Step 3 分别在 Step 1 / Step 2 验收报告出来后重新申请；本轮不授权提交 / 推送 / 发版。

---

## 6. 分步计划（v2 已按复审更新；Step 1 待所有者放行，Step 2 / 3 未放行）

| 步骤 | 改动面 | 新增测试 | 旧行为回归 | 停点 |
|---|---|---|---|---|
| **Step 1（core）** | `core/ai_client.py`（`AIError` 可选 `status_code/kind/reason_code`；`kind="timeout"` 按类型/cause；`chat(..., allow_redirects: bool = True)` 默认兼容、CLI 传 False）；新增 `core/ai_advise.py`（载荷 / 严格解析含 usage 白名单与 related_rule_ids 限定 / 分类 / 预算 / 编排，Qt-free，不读文件不写）；不改 `core/ai_advisor.py` | `tests/test_bl006_step1.py`：载荷递归白名单；解析类型 / 截断 / >5 拒绝 / 0 条 EMPTY_SUGGESTIONS / NaN / Infinity / usage 白名单 / related_rule_ids 仅出站 count>0；`AIError` 结构化分类不匹配文本；预算超限不调 `chat_fn`；异常含 key 不泄漏 | `test_ai_provider.py` / `test_ai_core.py`（含整库顾问旧回归）/ `test_ai_extra.py` | Step 1 验收报告 → 等批准再进 Step 2 |
| **Step 2（CLI + 契约文档先行）** | `cli/args.py` / `errors.py` / `protocol.py` / `commands/advise.py`（接线 + 移除例行日志 root 绝对路径）/ `commands/capabilities.py`；**同批修改 `docs/tasks/PRD_v3.2.0_AI接入CLI.md`（EX-11 / B-05 / AC-BL006-1~9）与 `docs/design/AI_CLI.md` 新契约（M-7）**；新增 `tests/test_bl006_step2.py`；改 `test_ai_cli_protocol.py` advise 退出码 / 错误码计数 | 本地 mock HTTP + 隔离 `SONICCHECK_CONFIG_DIR` + spy：默认 / 单 flag / skip 零读取（`core.ai_config.load()`、`dpapi.decrypt()`；单 flag 不调 `connect_readonly()`）；非法目录 `E_PATH_*` 优先；对称 details；预检 21（含仅 OpenAI 保险箱锁 / Ollama 成功且无 Authorization）；预算超限 0 请求；成功载荷白名单 + canary + Authorization 头；运行期超时 / 429 / 503 / 401 / 400 / 302 双 trap（B 端点 0 请求）/ 非法 JSON / schema 失败，均 exit 0 回退且只请求 1 次；泄漏 + 日志无 root + `--redact-paths`；健康库只读；损坏库双副本相对基线；skip 原因区分；capabilities 1.2 与失败分层语义；旧回归 | phase1 / phase2 / phase2b / phase3 / protocol | **M-5~M-8 为硬验收门**；Step 2 验收报告 → 等批准再进 Step 3 |
| **Step 3（总验收 + 冻结包 + 状态回填）** | 只回填实际验收 / 冻结结果与状态：`docs/tasks/BACKLOG.md` / `PLAN` / `docs/handoff/INDEX.md`；`tests/test_bl006_step3.py`；重打冻结 CLI、更新 `test_ai_cli_frozen.py` 期望 1.2；release notes 草稿（不发布）；核对 Step 2 已改 PRD / AI_CLI 与实现一致 | 冻结 exe 对 mock 成功 / 预检 21 / **运行期 HTTP 500 + key/路径 canary fallback** / capabilities；全量 `tests/run_all.py`；`dev/audit_slots_dynamic.py` 60 入口；`test_ai_cli_frozen.py` | 全量套件；版本 / 文档一致性 | 总验收报告 → 所有者分别决定提交 / 推送 / 发版（发版 / tag 另批） |

**验收标准摘要（AC-BL006-1~9，详见任务书 §8）**：

- AC-BL006-1 默认关闭 + 零读取：spy 断言未调 `core.ai_config.load()` / `dpapi.decrypt()`、trap 0 请求；输出数据与旧版一致。
- AC-BL006-2 双闸：合法目录单给任一 → exit 2 `E_BAD_ARGS` 对称 details，且 `connect_readonly()` / 配置 / 凭据均未调用、0 网络；非法目录 → `E_PATH_*` 优先；`capabilities` 声明两 flag。
- AC-BL006-3 出站隐私 + 凭据分层 + 禁重定向：递归白名单 + canary 检查业务载荷 / 原始请求体 / 请求头；OpenAI 仅预期 Authorization 头；Ollama 无 Authorization；302 双 trap B 端点 0 请求；`usage` 已白名单化。
- AC-BL006-4 成功隔离（严格 schema）：独立 schema、`evidence_scope`、1~5 条、id 连续、`related_rule_ids` 仅出站 count>0；类型 / 截断 / >5 拒绝 / 0 条 / NaN / Infinity / `usage` 三键或 null；`advisory[]` 与无 LLM 时逐字段一致。
- AC-BL006-5 预检失败：未配置 / 禁用 / OpenAI 缺 key / 非法 URL / 适用保险箱锁（OpenAI）/ 预算超限 → exit 21、`ok:false`、`data:null`、`retryable=false`、`reason_code` + fallback hint、0 网络；Ollama + 锁定保险箱不在此失败集合。
- AC-BL006-6 运行期失败与回退：超时 / 429 / 503 → `E_LLM_TRANSIENT` true；401 / 400 / 302 → `E_LLM_UNAVAILABLE` false；解析失败 → `E_LLM_RESPONSE_INVALID` true；均 exit 0、规则保留、`fallback`、warnings 显式、不触发进程 21、只请求 1 次。
- AC-BL006-7 脱敏、日志与凭据：错误体含 key / 根路径时 stdout / stderr / `--log-file` / `--out` / `llm_advisory` 无 key、无原始响应体；例行日志无 root 绝对路径；`--redact-paths` 替换 `<ROOT>`，`meta.out` 保留路径为唯一例外。
- AC-BL006-8 协议 / 冻结 / 门禁：`cli_schema_version="1.2"`；`advise.exit_codes` 含 21；error_codes 29 含 4 个 LLM 码 + capabilities 新键且写明运行期错误只在 `llm_advisory.error`；全量测试 + 动态审计 + 冻结测试（含 HTTP 500 canary）全绿；`ENGINE_VERSION=1` / `SCHEMA_VERSION=6` 不变。
- AC-BL006-9 只读相对基线：健康库全部文件（含 `.soniccheck`）+ 配置目录字节 / mtime 不变（`--out` 除外）；损坏库两相同副本默认 vs LLM，LLM 模式不产生默认模式之外的新增差异；`llm_never_writes` 注明仅 LLM 层不新增写入。

---

## 7. 不变量（红线，v2）

- 规则 `advisory[]` 的 `rule_id / evidence / source=rule`、排序、编号、`summary`、`unverified[]` 不变；LLM 只新增独立字段，不参与判定 / 评分 / 去重 / 写计划；LLM `confidence` 为模型自报未校准，不与规则置信度混用。
- 默认关闭（及合法目录仅给 `--llm` 缺 `--allow-network`）零配置读取、零凭据解密、零数据库、零网络（spy 可证伪）；非法目录按 `validate_root` 先报 `E_PATH_*`。
- 出站业务载荷只发白名单聚合数据；API Key 不进入提示词 / 请求 JSON / 输出 / 日志；OpenAI 仅按既有协议在 Authorization 头发往已配置端点；Ollama 不发 Authorization；CLI 禁重定向、3xx 不二次出站；`--redact-paths` 不等于出站隐私。
- 日志不输出 root 绝对路径（`meta.out` 除外）、不记录请求体 / 响应体 / 异常全文 / cfg；CLI 边界必须捕获 `AIError`。
- 每次启用至多 1 次调用、不自动重试；预算在发请求前检查；不承诺硬费用上限。
- **只读口径 = LLM 层相对既有基线不新增写入**：不写配置 / 凭据 / 曲库 / 计划 / 音频（只沿用既有 `--out` 原子写与既有损坏库自愈，不改后者）；不隐式 `scan`。
- 不改 GUI、`core/ai_advisor.py` 既有行为、`core/analyzer.py`、`ENGINE_VERSION`、`SCHEMA_VERSION`、`APP_VERSION`（发版前）；不提交 / 推送 / 发版；不推 gitee；`docs/skill/`、`ui-design-runs/` 不入库。

---

## 8. 复审检查表（v1 提交时原表，保留作历史）

> 以下为 v1 提交时的 11 项检查表，原样保留；顾问席逐项结论见 §10。

1. **现状真实性**：S1–S14 的行号 / 行为是否与 `HEAD e8e9f80` 一致？有无漏掉现有 LLM 相关实现或测试锚点？
2. **双闸授权**：`--llm` + `--allow-network` 是否足以表达「显式启用 + 联网授权」？单给其一的 `E_BAD_ARGS` 时点是否足够早（读配置 / 读库 / 网络之前）？
3. **失败分层（Q-F1）**：预检 21 / 运行期 exit 0 回退是否与 PRD EX-11 及 PLAN「规则回退显式」兼容？`E_LLM_UNAVAILABLE` 改 `retryable=false` 是否可接受？要不要把「HTTP 401」也算预检？运行期回退是否应仍保持 exit 0？
4. **出站隐私（Q-P1）**：聚合白名单是否足够支撑 LLM 给出有用建议？是否漏了任何用户数据字段（如 `rules[].title` 为静态常量是否安全）？是否需要在请求前做 `describe_payload` 断言 `has_filename/has_tags=false`？
5. **输出隔离（§5.4）**：`llm_advisory` schema、字段上限、`related_rule_ids` 过滤、`policy` 启用时增键、默认关闭不增键是否自洽？`llm_advisory.schema` 用 `cli.advise.llm/1.0` 是否正确？
6. **错误码（Q-E1）**：4 个码 / 29 个总数 / 全部 21 是否合理？`E_LLM_RESPONSE_INVALID` 标 `retryable=true` 是否合适？是否应为 `E_LLM_BUDGET_EXCEEDED` 单列还是复用 `E_LLM_UNAVAILABLE`？
7. **凭据与保险箱**：CLI 不尝试解锁便携保险箱、`vault_locked` 归预检 21 是否可接受？不输出 `base_url` / 配置路径是否过严或合适？`AIError` 增加可选 `status_code/kind` 是否最小且不破 GUI？
8. **预算（Q-B1）**：用 `cfg.max_tokens` 200k 默认是否太宽？是否应加 `--llm-max-tokens` 或固定 8k 上限？「不承诺硬费用上限」表述是否到位？
9. **版本与兼容（Q-V1）**：`CLI_SCHEMA_VERSION` 1.1→1.2、`cli.advise/1.0` 保持、`APP_VERSION` 发版前不改是否合理？`capabilities` 新增键对旧测试的影响是否已列入 Step 2？
10. **步骤与停点**：Step 1 core → Step 2 CLI → Step 3 总验收 + 冻结包，测试分配、旧回归、独立停点是否可执行？是否需要更小的 Step 或额外门禁（例如凭据泄漏专项必须在 Step 2 阻断）？
11. **红线**：是否有任何地方越界（GUI / 判定 / 写文件 / 自动重试 / 提交推送发版 / 文档同步时点）？

---

## 9. 复审结论模板（历史格式）

```text
【总结论】通过 / 有条件通过 / 不通过

【对 6 个 Q 的结论】
- Q-F1：
- Q-A1：
- Q-P1：
- Q-E1：
- Q-B1：
- Q-V1：

【必须修改项】（编号、最小化、落点）
- M-1：
- ...

【可选建议】
- ...

【放行意见】
- 是否放行 Step 1：是 / 否（条件：...）
- 是否放行 Step 2 / Step 3：是 / 否（默认否）
- 提交 / 推送 / 发版授权：不授权 / 授权（范围）
```

---

## 10. 复审结论回填区

**回填时间**：2027-01-01｜**复审方式**：仅静态只读复审；未修改文件、未运行测试、未提交或推送。

### 10.1 总结论

**有条件通过。** 复审基线 `e8e9f802b7e185578a0487b28a03a4a53be99b9f`、任务书 v1 blob `88a95021e853f1adaf13c2c3d0ad62dfc4f4e421` 均核对一致。6 个 Q 的推荐方向都可采纳，但 v1 仍有凭据传输、保险箱判定、错误分类和验收证明方面缺口，不宜原样进入编码。

### 10.2 对 6 个 Q 的结论

- **Q-F1**：同意分层。预检未配置 / 禁用 / 缺 key / 非法 URL / 适用的保险箱锁定 / 预算超限：exit 21、`data:null`。请求已发出后的网络、HTTP、响应解析失败：exit 0、规则结果保留、显式 fallback。HTTP 401 不属于预检（只有实际响应才能证明凭据被拒；缺 key 才是预检）。`E_LLM_UNAVAILABLE.retryable=false` 可接受。
- **Q-A1**：同意 `--llm` + `--allow-network`；仅 `advise` 支持、不提供 URL / Key 覆盖；补齐对称 `details` 与错误优先级（保留 `validate_root → 组合校验` 时非法目录 `E_PATH_*` 优先）。
- **Q-P1**：同意聚合白名单；静态 `rules[].title` 可发；区分业务载荷 / 完整 HTTP 请求体 / 请求头；OpenAI 按现有实现在 Authorization 头发 key，Ollama 不发；改表述为「key 不进入提示词、请求 JSON、输出或日志」。
- **Q-E1**：同意 4 个码、总数 29、预算错误单列；`E_LLM_RESPONSE_INVALID.retryable=true` 可保留（人工稍后重试可能成功，不自动重试）；`E_LLM_TRANSIENT`、`E_LLM_RESPONSE_INVALID` 本批只出现在运行期 fallback 内，进程仍 exit 0，须在 capabilities 和文档写清。
- **Q-B1**：同意复用 `cfg.max_tokens` + 1200 回复预留；默认 200k 不会形成无界请求；无需新增 `--llm-max-tokens` 或固定 8k。
- **Q-V1**：同意 `CLI_SCHEMA_VERSION=1.2`、`cli.advise/1.0` 保持、独立 `cli.advise.llm/1.0`；`APP_VERSION`、`ENGINE_VERSION`、`SCHEMA_VERSION` 本批不动。

### 10.3 必须修改项 M-1~M-9（及 v2 落点）

| 编号 | 复审要求 | v2 落点 |
|---|---|---|
| M-1 | 修正凭据传输表述；CLI 阻断重定向（urllib POST 301/302/303 保留请求头）；3xx 非重试运行期失败；双 trap 验证 B 端点 0 请求 | 任务书 §2.1、§5.3、§5.6、§5.8、§5.9、§7 Step 1/2；本包 §3 S11 / §4.3 / §6 |
| M-2 | 保险箱预检按 Provider 限定（仅 OpenAI 且无其他 key）；Ollama + 锁定保险箱仍成功且无 Authorization；删除 GUI 解锁后重试 CLI 暗示 | 任务书 §5.2、§5.6、§7 Step 2 第 3/6 项、AC-5/6；本包 §3 S9 / §4.5 / §6 |
| M-3 | 结构化超时分类（`kind="timeout"` 按类型/cause 不匹配文本）；运行期错误码挂 `llm_advisory.error` 不触发 exit 21；CLI 边界兜住原始 `AIError` | 任务书 §5.5、§5.6、§5.9、§7 Step 1/2；本包 §4.2 / §4.5 |
| M-4 | `usage` 只保留三键非负 int 否则整体 null；`related_rule_ids` 仅出站 `rules[]` 中 `count>0`；明确类型 / >5 条拒绝 / NaN / Infinity；定义 `NO_DATA` / `NO_RULE_FINDINGS` | 任务书 §5.2、§5.4、AC-BL006-4；本包 §4.2 / §4.4 |
| M-5 | 双闸与零读取可证伪（对称 details、非法目录 `E_PATH_*` 优先、spy 断言 `core.ai_config.load()` / `dpapi.decrypt()` 不调用，单 flag 不调 `connect_readonly()`） | 任务书 §5.1、§5.2、§7 Step 2 第 1/2/11 项、AC-1/2；本包 §4.1 / §6 |
| M-6 | 禁用 `describe_payload.has_tags` oracle，改递归白名单 + 唯一 canary 分别查业务载荷 / 请求体 / 请求头 / stdout / stderr / `--out`；处理 `advise` 例行日志 root | 任务书 §5.3、§5.6、§5.8、AC-3/7；本包 §3 S12 / §4.3 |
| M-7 | PRD EX-11 / `AI_CLI.md` 新契约前移到 Step 2 同批先行修改 | 任务书 §3、§7 Step 2/3；本包 §2 / §6 |
| M-8 | 只读验收改为相对既有基线不新增写入（健康库字节/mtime；损坏库两相同副本默认 vs LLM 比较）；`llm_never_writes` 注明仅 LLM 层 | 任务书 §4 现状提示、§5.9、§7 Step 2 第 10 项、§9、AC-BL006-9；本包 §3 / §6 / §7 |
| M-9 | 补全 S13 与复用边界（整库顾问、命名、重复组、自然语言查询、多模态；只复用 `chat/extract_json/budget`；新建 `core/ai_advise.py` 不改 `parse_brief_reply()`；`test_ai_core.py` 为旧回归锚点） | 任务书 §4 S13 / 现状提示、§7 Step 1；本包 §3 S13 / §6 |

### 10.4 可选建议（已采纳 / 登记）

- 出站规则目录附带静态 `suggested_action`（v2 已采纳，任务书 §5.3）。
- `confidence` 文档化为「模型自报、未校准」，新增 `evidence_scope="aggregate_only"`（v2 已采纳，任务书 §5.4）。
- Step 3 冻结包增加 HTTP 500 + key/路径 canary fallback（v2 已登记，任务书 §7 Step 3）。
- 非本批另议：对非回环地址的 OpenAI 兼容 Provider 限制明文 HTTP（v2 已登记任务书 §2.2 / §10）。

### 10.5 顾问席放行意见原文摘要

- **是否放行 Step 1：是，但有条件。** 条件是所有者拍板上述 6 个 Q，M-1~M-9 落入任务书修订版并回读核验；Step 1 仅限 core + 新测试，`AIError` 文本和 GUI 默认调用行为保持兼容。M-5~M-8 作为后续 Step 2 的硬验收门，不得降为可选测试。
- **是否放行 Step 2 / Step 3：否。** 分别在 Step 1、Step 2 验收报告出来后重新申请。
- **提交 / 推送 / 发版授权：不授权。** 本轮仅授权只读复审，不含代码修改、提交、推送、tag、Release 或发版。

---

## 附录 A：给顾问席的提交提示词（v1 历史）

```text
请对 SonicCheck 的 BL-006「LLM 建议层接入 CLI advise」Step 0 设计稿做独立复审。

仓库：D:\Dev\SoundProject\SonicCheck
基线：main@e8e9f802b7e185578a0487b28a03a4a53be99b9f

请读：
1. docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md（§4–§7 重点）
2. docs/reviews/REVIEW_v3.4.0_BL-006_Step0_顾问席复审包.md
3. 对照代码：cli/commands/advise.py、cli/args.py、cli/errors.py、cli/protocol.py、cli/commands/capabilities.py、core/ai_client.py、core/ai_config.py、core/ai_providers.py、core/ai_budget.py

请只做只读复审，不改文件、不运行写操作、不提交 / 推送。按复审包 §9 的模板回复；重点裁定 Q-F1（预检 21 / 运行期回退 0 的分层）、Q-P1（聚合出站白名单）、Q-E1（4 个错误码 / retryable），以及是否放行 Step 1。
```

---

## 附录 B：材料索引（给能读仓库的评审方）

| 材料 | 路径 |
|---|---|
| 任务书 v2（现行） | `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md`（blob `f96e58612f807aca9356bac941267b93af32ff33`） |
| 本复审包 v2 | `docs/reviews/REVIEW_v3.4.0_BL-006_Step0_顾问席复审包.md` |
| 任务书 v1 历史 blob | `88a95021e853f1adaf13c2c3d0ad62dfc4f4e421` |
