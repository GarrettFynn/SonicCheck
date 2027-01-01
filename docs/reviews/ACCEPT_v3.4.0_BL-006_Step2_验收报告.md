# BL-006「LLM 建议层接入 CLI `advise`」Step 2（CLI 接入 + 契约文档 + mock HTTP）验收报告

> **阶段**：Step 2（CLI 接入 + 契约文档先行 + mock HTTP，独立停点）｜**日期**：2027-01-01｜**执行环境**：Windows，Python 3.11（`C:\Program Files\Python311\python.exe`），`QT_QPA_PLATFORM=offscreen` / `PYTHONIOENCODING=utf-8`
> **基线**：`main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`（未提交、未打 tag；暂存区为空）
> **授权依据**：顾问席 Step 1 复核 D1 通过、D2 建议放行 Step 2、D3 无保留项、D4 四项要求；所有者已确认「确认放行step2」。授权范围仅任务书 §7 Step 2：CLI 双 flag / 错误码 / 协议 1.2 / `advise` 与 `capabilities` 接线、移除例行日志 root 绝对路径、PRD 与 `AI_CLI.md` 契约同批先行、新增 `tests/test_bl006_step2.py`、更新协议测试、旧 CLI / 旧 golden 回归、M-5~M-8 硬验收门。不提交、不推送、不打 tag / Release、不改冻结包。
> **结论**：**Step 2 实现与本地自验完成，任务书 §7 Step 2 第 1~13 项与 M-5~M-8 硬门均已由本地测试覆盖并通过；真实双 trap 302 已纳入入库测试（B 端点 0 请求）；旧 CLI 与旧 golden 回归全绿。** 已通过顾问席独立复核（D1 通过、D3 无保留项；D2 建议放行 Step 3、待所有者确认生效；详见 §7）。停在 Step 2 独立停点，等待所有者确认是否放行 Step 3；未提交、未推送、未发版。

---

## 1. 产出清单（未提交）

| 文件 | 类型 | 字节 / 行数 | Git blob（`git hash-object`） | 说明 |
|---|---|---|---|---|
| `cli/args.py` | 修改 | 38728 B / 760 行 | `fd956ec09bc77a67e6dcc004cde7b5dd6c06f536` | `advise` 新增 `--llm` / `--allow-network` 两个 flag；brief 更新 |
| `cli/errors.py` | 修改 | 5465 B / 113 行 | `9573febdd6a1e78adc41ad4e4bcff182135bf582` | 错误码 26→29；4 个 LLM 码；退出码 21 含义更新 |
| `cli/protocol.py` | 修改 | 6573 B / 185 行 | `aeab63eb448f616f171b3e17121eba3e0b621301` | `CLI_SCHEMA_VERSION="1.2"`（docstring 同步） |
| `cli/commands/advise.py` | 修改 | 22644 B / 516 行 | `e68d8f05c9562a1681f4750fc46cfc4539dcc976` | 双闸 / 预检 / 预算 / skip / 编排 / 日志去 root / `except AIError` 边界 |
| `cli/commands/capabilities.py` | 修改 | 12924 B / 222 行 | `fe723ca43dcbafda99e3683432bebc363fecb4db` | `advise` 退出码含 21；`conventions.llm_advise`；`safety.llm_*` 三键与说明 |
| `docs/tasks/PRD_v3.2.0_AI接入CLI.md` | 修改 | 67770 B / 467 行 | `7da154fa29b4f30bf2b18f7fa56f611d7612300e` | B-05 / EX-11 / AC-P2-3 / AC-BL006-1~9 / 版本历史 v1.6（M-7 同批先行） |
| `docs/design/AI_CLI.md` | 修改 | 148726 B / 784 行 | `1522d5d28d116df473438ab4953e499fb94a4ca2` | 协议 1.2、`advise` 契约、BL-006 Step 2 as-built 节、验证命令与旧回归记录（M-7 同批先行） |
| `tests/test_ai_cli_protocol.py` | 修改 | 33084 B / 682 行 | `e4256c6863a183a02adb01323713e337848a5c9c` | 协议版本 1.2 期望（3 处）与 `advise` 退出码 / 29 错误码断言；158/158 |
| `tests/test_bl008_step1.py` | 修改 | 28634 B / 572 行 | `d2567e67a030b820ae268a3beeacd59b6da5c858` | **仅协议版本期望 1.1→1.2 随契约平移**（D4 旧 golden 回归）；未改逻辑；改前 blob `cf98af4f845c8b0a0d8ed363d10dd85a494e7d19`（= HEAD） |
| `tests/test_bl006_step2.py` | 新增 | 64860 B / 1386 行 | `9060e4db4c5614eec9a06519a7ddc59c2a3e5e6d` | Step 2 测试（脚本式 `check`），**118/118 通过** |
| `docs/reviews/ACCEPT_v3.4.0_BL-006_Step2_验收报告.md` | 新增 | 本文件 | — | Step 2 验收报告（自验） |
| `docs/reviews/FEEDBACK_v3.4.0_BL-006_Step1_给顾问席决策.md` | 回填 | 22185 B / 200 行 | `973d789ad57447c5589bc844d0e83d6ec3978265` | 回填所有者「确认放行step2」确认栏与状态 |
| `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md` | 头部注记 + §12 追加 3 行 | 64419 B / 450 行 | `214eb4dcf79b2e160a8fdfbaab146dcda90dbfc0` | 只记录所有者放行 Step 2、Step 2 完成状态与顾问席 Step 2 复核回填；不改 Step 0 设计结论（Step 2 回填前 blob `2ab70dd20abbb5c6adf22ae423f5518b8e0d122e`） |

- **Step 1 既有文件（本轮未改，仍在工作树）**：`core/ai_client.py` blob `28dc2bf26d22e4022ef989b40a2cd605d3777487`；`core/ai_advise.py` blob `42601499f42527657e141ddce25190adc34fcd64`；`tests/test_bl006_step1.py` blob `1279a1e9598a02e3afe08e96b6d301195a2ca630`；Step 1 验收报告 blob `7af3697149d38946fb3f0cb3f5d286b05e7decec`。
- **写前快照**：`C:\Users\Administrator\AppData\Local\DoubaoWork\User Data\Default\.doubaowork\agent_mode\workspace\.sessions\38462998032971522\agents\m_0cwrnfiQ7Z6\snapshots\bl006-step2-pre\`（含 8 个原计划修改文件的改前副本 + `baseline.txt`：`cli/args.py`、`cli/errors.py`、`cli/protocol.py`、`cli/commands/advise.py`、`cli/commands/capabilities.py`、PRD、`AI_CLI.md`、`tests/test_ai_cli_protocol.py`）。`tests/test_bl008_step1.py` 是测试运行后为满足 D4 旧 golden 回归才纳入的变动，改前版本即 HEAD blob `cf98af4f845c8b0a0d8ed363d10dd85a494e7d19`，可由 HEAD 恢复。
- **未改动**：`core/ai_client.py`、`core/ai_advise.py`、`core/ai_advisor.py`、`core/analyzer.py`、`core/ai_config.py`、`core/ai_budget.py`、`core/ai_providers.py`、`APP_VERSION`（仍 3.3.0）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`SonicCheckCLI.spec`、冻结包 `dist/SonicCheckCLI`（仍旧协议 1.1）、`tests/test_ai_cli_frozen.py`（仍期望旧冻结包 1.1）、GUI。工作树既有未跟踪项 `docs/skill/`、`ui-design-runs/` 未触碰、未入库。
- 未执行 `git add` / commit / push / tag / Release；`git diff --cached` 为空。

## 2. 实现摘要

### 2.1 CLI 接线与契约（Step 2 修改面）

- **`cli/args.py`**：`COMMAND_PARAMS["advise"]` 追加 `--llm` 与 `--allow-network`（`type:"flag"`，默认 `false`，附说明）；`COMMAND_BRIEFS["advise"]` 更新为默认纯规则 + 双 flag 可选 LLM 建议层；`capabilities` 从同一参数表自动透出两 flag。
- **`cli/errors.py`**：`ERROR_SPECS` 26→**29**；`E_LLM_UNAVAILABLE` 改为 `(21, False)`；新增 `E_LLM_BUDGET_EXCEEDED` `(21, False)`、`E_LLM_TRANSIENT` `(21, True)`、`E_LLM_RESPONSE_INVALID` `(21, True)`；`EXIT_CODE_MEANINGS[21]` 更新为「可选 LLM 层预检不可用 / 预算超限（运行期失败不触发 21，走规则回退）」。
- **`cli/protocol.py`**：`CLI_SCHEMA_VERSION = "1.2"`（docstring 同步）；`COMMAND_OUTPUT_SCHEMAS["advise"]` 仍 `cli.advise/1.0`，`llm_advisory.schema` 独立 `cli.advise.llm/1.0`。
- **`cli/commands/advise.py`**：
  - 顺序：`validate_root(ns.dir)` → `ctx.add_redact_root(root)` → 双 flag 组合校验（先于 `connect_readonly` / `ai_config.load`）；非法目录 `E_PATH_*`（13）优先；合法目录单给任一 → `E_BAD_ARGS`（2）且 `details` 对称五键 `{param, requires, missing:true, network_sent:false, credentials_read:false}`。
  - 默认无 flag：完全保持旧路径，不读配置 / 凭据、0 网络、`llm_advisory=null`、`policy` 仍仅旧三键、`notes` 仍旧三条文案；规则目录按 `RULE_ORDER` 仅在启用时构造。
  - 启用后 skip：`NO_DATA`（无库或 rows 为空，含 tracks 与磁盘 DRM 行）/ `NO_RULE_FINDINGS`（有行但过滤后 `summary.total == 0`）在 `ai_config.load()` 前直接走 `run_llm_advisory(None, {"skip_reason": ...})`，不读配置 / 凭据、0 网络；`policy.llm_status="skipped"`、`llm_budget_limit=null`。
  - 预检 / 预算：只读 `ai_config.load()` → provider 归一化 → provider 限定的 `vault_locked` 判定（仅 OpenAI 且 `api_key` 为空时查 `key_status()` 与活动配置目录旁 `ai_config.json`；Ollama 不受锁定保险箱影响）→ 聚合 context（`rule_summary=summary`、`rules=_llm_rule_catalog(by_rule)` 仅 `count>0` 且按 `RULE_ORDER`、`unverified_count`、`filters={min_severity,limit}`）→ `run_llm_advisory` 单次调用（`max_tokens=1200, temperature=0.2, allow_redirects=False`）。
  - 预检失败 / 预算超限：`_raise_llm_preflight` → `CliError` exit 21、`ok:false`、`data:null`，`details` 含 `reason_code/provider_type/model/fallback`（`mode:"rule_only", exit_code:0, hint, network_sent:false`），预算超限另附 `est_prompt_tokens/est_reply_tokens/limit/within_limit:false`；锁定保险箱提示含「Ollama（无需 key）」与「同时去掉 --llm 与 --allow-network」。
  - 运行期失败：`_finish_enabled` 保留规则结果，`llm_advisory.status="fallback"`，`ctx.warn` 固定文案 `retryable=true|false`，exit 0；`policy.llm_status="fallback_rule_only"`、`llm_budget_limit` 为实际预算整数；运行期错误码只出现在 `llm_advisory.error`，不触发进程 21。
  - 边界：`run_llm_advisory` 外再包 `except AIError` 安全网 → 固定安全文案 `E_LLM_UNAVAILABLE/UNKNOWN_ERROR`（exit 21，不落 `E_INTERNAL`、不把原始异常写入未预期异常日志）；例行 `ctx.log.info` 改为无路径计数（`advise: rows=...` / `advise: llm_status=...`），默认与启用日志均不输出 root 绝对路径。
- **`cli/commands/capabilities.py`**：`COMMAND_EXIT_CODES["advise"]=[0,2,13,20,21]`；`conventions["llm_advise"]` 写入默认关闭 / 双闸 / 聚合出站 / 禁重定向 / 预检与预算 exit 21 / 运行期 fallback exit 0 / 运行期错误码位置 / HTTP 401 属运行期 / 凭据边界 / 不承诺硬费用上限 / 既有损坏库自愈不在本批修改；`safety` 新增 `llm_opt_in_network: true`、`llm_never_writes: true`、`llm_never_writes_note`、`llm_no_verdict_effect: true`。
- **PRD（M-7 同批先行）**：`B-05` 注明 BL-006 默认关闭 / 双 flag / 独立 `llm_advisory`；`EX-11` 明确预检 / 预算 exit 21 与运行期回退 exit 0 的失败分层；`AC-P2-3` 补默认关闭与隔离；§9.2 新增 `AC-BL006-1~9`；版本历史追加 v1.6。
- **`AI_CLI.md`（M-7 同批先行）**：顶部协议 1.2；目录表更新 `cli/protocol.py` / `errors.py` / `capabilities.py` / `advise.py` / 新增 `core/ai_advise.py` / `core/ai_client.py` 行；`advise` 段落完整契约（双闸、默认 / 启用 policy 与 notes、skip、预检、预算、成功 / 回退 / 错误映射、只读基线、日志脱敏）；错误表 21 行与 29 码口径；不变量 16；边界表新增 3 行；已知遗留项；新增整节「BL-006 可选 LLM 建议层（v3.4.0）契约（Step 2 as-built）」；验证命令与旧回归记录；冻结包仍 1.1 注释。出站 payload 键已按 `core.ai_advise.build_messages` 实际输出写为 `scope:{min_severity,limit}`（`build_messages` 参数名为 `filters`），`confidence` 口径写为「缺省 0.5 / 非数值·bool·NaN·Infinity 拒绝 / 有限越界值 clamp 0..1」。

### 2.2 测试文件

- **`tests/test_bl006_step2.py`（新增，118 项）**：主夹具临时目录合成音频 → scan → 注入重复缓存与 canary（`BL006_ROOT_7c1a`、`TRACK_CANARY_82d1`、`TAG_CANARY_44b7`、`EVIDENCE_CANARY_9b2e`、`UNVERIFIED_CANARY_5c3d`、`sk-KEY_CANARY_7e4f6a21`、`RAW_RESP_CANARY_d3e9`）；本地 `ThreadingHTTPServer` mock 与同进程 spy；分 10 节：
  1. §1 默认无 flag：同进程 spy（patch `core.ai_config.load` / `core.dpapi.decrypt` 为 AssertionError 副作用）+ 与子进程输出比较，trap 0 请求，旧 policy / notes / null 保持。
  2. §2 单 flag：`--llm` 单独 / `--allow-network` 单独 → exit 2 `E_BAD_ARGS`，details 对称，spy 断言 `connect_readonly()` / `ai_config.load()` / `dpapi.decrypt()` 均未调用、0 请求；非法目录 + 单 flag → `E_PATH_*`（13）优先。
  3. §3 预检：无配置 / `enabled=false` / OpenAI 缺 key / 非法 URL / 便携锁定保险箱 → exit 21 `E_LLM_UNAVAILABLE`；预算超限 → exit 21 `E_LLM_BUDGET_EXCEEDED`；0 请求。
  4. §4 OpenAI 兼容成功：mock 捕获业务载荷 / 原始请求 body / headers；递归白名单、canary 不出现、仅 `Authorization` 头带预期 key、单次 POST、`llm_advisory` 成功结构、suggestions 校验 / 上限 / id / 排序 / confidence clamp、usage 三键、policy / notes、与无 LLM advisory 一致。
  5. §5 Ollama 成功：锁定保险箱 + 空 key 成功、无 `Authorization` 头、残留 key 不发 Authorization / 不进 body；仅 `--llm` 报 `E_BAD_ARGS`。
  6. §6 运行期失败：超时 / 503 / 429 → `E_LLM_TRANSIENT` true；401 / 400 → `E_LLM_UNAVAILABLE` false；**真实双 trap 302 → B 端点 0 请求、`E_LLM_UNAVAILABLE/HTTP_302/false`**；非法 JSON → `MALFORMED_JSON`；schema 非法 / >5 条 / 0 条 → `E_LLM_RESPONSE_INVALID`；全部 exit 0 + 规则保留 + `llm_advisory.status="fallback"` + warning + 只请求 1 次。
  7. §7 泄漏与脱敏：HTTP 500 响应体 / 异常含 key、根路径、原始响应 canary → stdout / stderr / `--out` / `--log-file` / `llm_advisory` 均不泄漏；默认与 `--redact-paths` 例行 stderr / 日志无 root 绝对路径；`--redact-paths` 下 `data.root="<ROOT>"`、根路径替换、`meta.out` 保留实际路径（唯一例外）；原始 `AIError` 边界安全网（exit 21、无异常原文逃逸）。
  8. §8 只读基线：健康库全部文件（含 `.soniccheck`）与配置目录字节 / mtime 不变；损坏库双副本分别默认与 LLM，比较后差异集合（归一化临时 `.corrupt-<ts>` 文件名）一致，LLM 未发请求（skip `NO_DATA`）、未改配置。
  9. §9 skip：未扫描 / 空库 `NO_DATA`；已扫描干净库 `NO_RULE_FINDINGS`；spy 断言 `ai_config.load()` / `dpapi.decrypt()` 未调用、0 请求、`policy.llm_status="skipped"` / `llm_budget_limit=null`。
  10. §10 capabilities / version：协议 1.2、advise 两 flag、exit_codes 含 21、错误码 29 总数与 4 个 LLM 码退出码 / retryable、`conventions.llm_advise`、`safety` 新键与说明、version 报 1.2。
- **`tests/test_ai_cli_protocol.py`**：3 处协议版本断言 1.1→1.2；`advise` 退出码期望 `[0,2,13,20,21]`；新增 29 码总数与 4 个 LLM 码退出码 / retryable 检查；158/158。
- **`tests/test_bl008_step1.py`**：仅将 21 处版本期望 / 快照归一化中的 1.1 改为 1.2（`capabilities` / `version` / `report` / 旧输出快照比较），未改测试逻辑与快照文件；61/61。

## 3. 验证结果（最终字节重跑）

| 套件 | 结果 |
|---|---|
| `tests/test_bl006_step2.py` | exit 0，**118/118 通过** |
| `tests/test_ai_cli_protocol.py` | exit 0，**158/158 通过** |
| `tests/test_ai_cli_phase1.py` | exit 0，**174/174 通过** |
| `tests/test_ai_cli_phase2.py` | exit 0，**87/87 通过** |
| `tests/test_ai_cli_phase2b.py` | exit 0，**86/86 通过** |
| `tests/test_ai_cli_phase3.py` | exit 0，**374/374 通过** |
| `tests/test_bl008_step1.py`（旧 golden） | exit 0，**61/61 通过** |
| `tests/test_bl006_step1.py` | exit 0，**109/109 通过** |
| `tests/test_ai_provider.py` | exit 0，**37/37 通过** |
| `tests/test_ai_core.py` | exit 0，**57/57 通过** |
| `tests/test_ai_extra.py` | exit 0，**49/49 通过** |

- 合计 11 个套件、**1310 项自报检查全部通过**（118+158+174+87+86+374+61+109+37+57+49）。
- 调试过程中修正的三处为测试自身期望 / 调用问题，不是实现缺陷：`--log-file` 作为全局选项须放在子命令前才能在启动时配置日志；`meta.out.path` 与临时目录 `str()` 存在短路径 / 长路径差异，比较用 `Path.resolve()`；损坏库临时文件名含 `_` 时间戳，归一化正则改为 `\.corrupt-[0-9_]+`。
- **未运行 / 未改**：`tests/test_ai_cli_frozen.py`（旧冻结包仍协议 1.1，Step 2 不动，Step 3 重打后更新期望 1.2）；`tests/run_all.py`、`dev/audit_slots_dynamic.py`（Step 3 门禁）；GUI 测试。符合 Step 2 范围。
- 运行环境：`QT_QPA_PLATFORM=offscreen`、`PYTHONIOENCODING=utf-8`；最终文件指纹与 `git status` 见 §1。

## 4. 任务书 Step 2 对照与硬门 M-5~M-8

| Step 2 条目 | 落点 / 证据 | 结果 |
|---|---|---|
| 1. 默认无 flag 零读取 + golden 一致 | `tests/test_bl006_step2.py` §1；spy load/decrypt 0 调用；trap 0 请求；policy / notes / null 不变 | ✅ |
| 2. 双闸单给 + details 对称 + 零 DB / 配置 / 凭据读取 + 非法目录优先 | §2；spy `connect_readonly` / `load` / `decrypt` 均 0；非法目录 `E_PATH_*` 优先 | ✅ |
| 3. 预检失败 21 + 0 网络 + Ollama 锁定保险箱成功 | §3、§5 | ✅ |
| 4. 预算超限 21、trap 0 请求 | §3 | ✅ |
| 5. OpenAI mock 成功 + 递归白名单 / canary / headers / raw body / usage / advisory 一致 | §4 | ✅ |
| 6. Ollama 成功无 Authorization、key 可空、仍需双 flag | §5 | ✅ |
| 7. 运行期失败分类（含真实双 trap 302）→ exit 0 回退 + warning + 单次调用 | §6 | ✅ |
| 8. 泄漏与脱敏：stdout / stderr / `--log-file` / `--out` / `llm_advisory`；`--redact-paths`；例行日志无 root；原始 AIError 边界 | §7 | ✅ |
| 9. 健康库只读（曲库含 `.soniccheck` + 配置目录字节 / mtime） | §8 | ✅ |
| 10. 损坏库双副本相对基线（M-8） | §8；归一化 `.corrupt-<ts>` 后差异集合一致；LLM 模式 skip 未发请求、未改配置 | ✅ |
| 11. 空库 / 干净库 skip（NO_DATA / NO_RULE_FINDINGS）+ spy 零读取 + 0 请求 | §9 | ✅ |
| 12. capabilities / version：协议 1.2、两 flag、21、29 码、conventions、safety 新键 | §10 | ✅ |
| 13. 旧回归：protocol / phase1 / phase2 / phase2b / phase3 全绿（附旧 golden `test_bl008_step1.py` 61/61） | §3 表 | ✅ |

| 硬门 | 证据 | 结论 |
|---|---|---|
| **M-5** 零读取可证伪 | 默认、单 flag、skip 的 `core.ai_config.load()` / `dpapi.decrypt()` spy 均未调用；单 flag 额外 spy `connect_readonly()` 未调用；非法目录优先；details 对称 | ✅ 覆盖（§1 / §2 / §9） |
| **M-6** 出站隐私 oracle / 日志闭合 | 业务载荷与原始请求 body 递归白名单 + 独立 canary（路径 / 文件名 / 标签 / 证据 / unverified / key）；headers 仅 OpenAI 有预期 Authorization、Ollama 无；stdout / stderr / `--out` / `--log-file` 无 key / 原始响应体 / root；`--redact-paths` `<ROOT>` 与 `meta.out` 唯一例外；日志脱敏 | ✅ 覆盖（§4 / §5 / §7） |
| **M-7** PRD 与 `AI_CLI.md` 契约同批先行 | PRD v1.6（B-05 / EX-11 / AC-P2-3 / AC-BL006-1~9）与 `AI_CLI.md` 1.2 契约 / as-built 节随代码同批修改（未留待 Step 3） | ✅ 覆盖（§1 / §2.1） |
| **M-8** 只读相对基线 | 健康库全文件 + 配置目录字节 / mtime 不变；损坏库双副本默认 vs LLM 差异集合一致，LLM 不新增写入；`capabilities.safety.llm_never_writes` 与 note 已声明 | ✅ 覆盖（§8、§10） |
| **D4-1** 真实双 trap 302 入库 | §6 起 A / B 双回环 trap，A 302 指向 B；断言 B 端点 0 请求、只请求 1 次、fallback `E_LLM_UNAVAILABLE/HTTP_302/false` | ✅ |
| **D4-2** 旧 golden / 旧 CLI 回归通过 | protocol 158、phase1 174、phase2 87、phase2b 86、phase3 374、bl008_step1 61 全绿；run_all / 动态审计 / 冻结包留 Step 3 | ✅ |

## 5. 边界与未完成项

- **已遵守**：未修改冻结包 `dist/SonicCheckCLI`、`SonicCheckCLI.spec`、`tests/test_ai_cli_frozen.py`、GUI、`core/ai_advisor.py`、`core/analyzer.py`、`APP_VERSION`（仍 3.3.0）、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`；未运行 `run_all.py` / 动态审计；未 `git add` / commit / push / tag / Release；未推 gitee。
- **超出原文件清单的一处改动**：`tests/test_bl008_step1.py`（仅协议版本期望 1.1→1.2）。原因：协议 1.2 契约变更后该旧 golden 测试必然按旧 1.1 断言失败；顾问席 D4 要求「默认关闭旧 golden、旧 CLI 回归必须通过」，故在 Step 2 同批平移期望值，未改测试逻辑 / 快照文件。请顾问席复核该改动是否接受。
- **Step 3 待做（未授权）**：重打 `dist/SonicCheckCLI`、更新 `tests/test_ai_cli_frozen.py` 期望 1.2 并加入冻结 HTTP 500 canary、`tests/test_bl006_step3.py`、`tests/run_all.py` 全量、`dev/audit_slots_dynamic.py` 60 入口、`BACKLOG` / `PLAN` / `handoff` / release notes 草稿回填、总验收报告。
- **未授权事项**：提交 / 推送 / tag / Release / 发版均未做；Step 3 未放行。

## 6. 停点与申请

1. 请顾问席独立复核 Step 2 产出（重点：`cli/commands/advise.py` 双闸 / 预检 / skip / 回退编排与日志去 root、`cli/errors.py` / `cli/protocol.py` / `capabilities.py` 契约、PRD 与 `AI_CLI.md` 同批一致性、`tests/test_bl006_step2.py` 与 M-5~M-8 覆盖、`tests/test_bl008_step1.py` 仅版本期望平移）。
2. 请所有者决定是否放行 **Step 3**（总验收 + 冻结包重打 + 全量门禁 + 状态回填，独立停点；提交 / 推送 / 发版仍另行授权）。
3. 在获得下一步授权前，停在 Step 2，不修改冻结包、不跑全量写操作、不提交、不推送、不发版。

## 7. 顾问席独立复核记录（2027-01-01）

**复核基线**：`D:\Dev\SoundProject\SonicCheck@e8e9f802b7e185578a0487b28a03a4a53be99b9f` 当前未提交工作树；报告列出的 13 个文件指纹均一致；Step 1 的 `ai_client.py` / `ai_advise.py` / `test_bl006_step1.py` 保持原指纹；复核后工作树范围与关键文件指纹未变、暂存区仍为空；顾问席未修改、提交或推送任何文件。

| 检查面 | 顾问席独立复核结论 |
|---|---|
| M-5 双闸与零读取 | `cli/commands/advise.py:274-304,320-322,387-395`：单 flag 在数据库连接前拒绝；无数据 / 无规则建议在读取 AI 配置前返回；spy 覆盖 `connect_readonly` / `ai_config.load` / `dpapi.decrypt` 通过 |
| M-6 隐私与脱敏 | `advise.py:45-91,397-472` 使用安全 details、固定错误文案和 raw `AIError` 边界；测试实际植入路径、标签、证据、key、错误体 canary，并检查请求体、headers、stdout、stderr、`--out` 通过 |
| 禁重定向与错误分层 | Step 2 套件真实执行双 trap：A 端点 1 次、B 端点 0 次；超时、429、503、401、400、302、非法 JSON 等均保持规则结果并回退通过 |
| M-7 契约先行 | PRD EX-11 / B-05 / AC-BL006-1~9 与 `AI_CLI.md` 已同批更新；协议 1.2、双 flag、4 个 LLM 错误码、29 码总数、失败分层及 safety 声明一致通过 |
| M-8 相对只读基线 | 健康库及配置目录字节 / mtime 不变；损坏库两个相同副本比较默认与 LLM 路径，LLM 未产生基线外新增差异通过 |
| 独立运行 | 重跑 Step 2 套件 **118 项检查、0 失败**；phase1 / 2 / 2b / 3、protocol、BL-008、BL-006 Step 1 七套回归均退出码 0 通过 |

| 决策项 | 顾问席结论 | 备注 |
|---|---|---|
| **D1 · Step 2 验收结论** | **通过** | CLI 接线、契约文档、默认关闭兼容、预检 / 运行期失败分层及 M-5~M-8 硬门均已落实，无阻断或先行返修的实现问题；`tests/test_bl008_step1.py` 仅三处协议期望 1.1→1.2 平移，属必要测试同步，不构成越界。本结论不代表冻结包、全量测试、动态审计或发版已通过 |
| **D2 · 是否放行 Step 3** | **建议放行，待所有者确认后生效** | 范围：新增 `test_bl006_step3.py`（冻结 CLI 成功 / 预检 21 / HTTP 500 + key / 路径 canary 回退 / capabilities / 默认关闭契约）；重打 `SonicCheckCLI` 冻结包并把 `test_ai_cli_frozen.py` 协议期望更新为 1.2；执行 `tests/run_all.py`、`dev/audit_slots_dynamic.py` 60 入口审计及冻结测试；按实际结果回填 BACKLOG / PLAN / `docs/handoff/INDEX.md` 并形成发布说明草稿；核对 Step 2 PRD / AI_CLI 与最终实现一致，完成后再次停在独立验收点 |
| **D3 · 保留项处理** | **无 Step 2 返修保留项，不需要先返修再放行** | Step 3 硬门（不得提前勾销）：冻结包必须重新构建并实测，不能用源码入口结果替代；HTTP 500 + key / 路径 canary 必须在冻结包上重验；全量套件、60 入口动态审计和冻结测试必须实际执行；文档状态只能按实际验收结果回填，未通过不得写成完成 |
| **D4 · 其他约束** | 已记录 | ① Step 3 仍不授权 `git add`、commit、push、tag、Release 或发版，须所有者另行逐项批准；② 本轮所有联网验证均使用本地 mock / 回环端点，不外推为真实外部 Provider 可用性证明；③ 复核后工作树范围及关键文件指纹未变，暂存区仍为空，顾问席未修改 / 提交 / 推送任何文件 |

**顾问席签字 / 日期**：独立顾问席（只读复核）｜2027-01-01　　**所有者确认 Step 3 / 日期**：____________________（待所有者确认）

