# 任务书：v3.4.0 BL-006「LLM 建议层」接入 CLI `advise`（Step 0 只读设计稿 v2，按顾问席复审修订）

> 状态（Step 0 设计稿 v2 原文）：**Step 0 复审有条件通过（2027-01-01）；M-1~M-9 已落入本 v2；设计稿定稿时未修改任何代码，未提交、未推送、未发版；待所有者拍板 6 个 Q 并放行 Step 1**。
> 执行进展（2027-01-01，见 §12）：所有者已拍板 6 个 Q 并放行 Step 1；Step 1 已完成并自验通过，顾问席复核 D1 通过、D2 建议放行 Step 2、D3 无保留项；所有者确认放行 Step 2；Step 2（CLI 接入 + 契约文档 + mock HTTP / M-5~M-8）已完成并经顾问席独立复核 D1 通过、D3 无保留项、D2 建议放行 Step 3；所有者确认「放行 Step 3」；Step 3（冻结包重打 + `tests/test_bl006_step3.py` 26/26 + `test_ai_cli_frozen.py` 51/51 + 全量 67 套件全绿 + 动态审计 60 入口 + 文档回填）已完成本地总验收；随后所有者「批准执行」并选择**全套发版**，已完成本地发版准备、重打 GUI + CLI、组装与解压冒烟、提交 `fa0e806`、推送 origin / GitHub、附注 tag `v3.4.0`、GitHub Release `506624224`（已 Publish）、AtomGit 镜像同步与 Release（attach `525323`）；**v3.4.0 已发布，`APP_VERSION=3.4.0`**，发布说明 `docs/release/release_notes_v3.4.0.md` 已回填实际发布信息；后续回填文档已提交推送。
> 依据：`docs/tasks/PLAN_v0.2_后续计划.md` §2 P3 六条边界；`docs/tasks/PRD_v3.2.0_AI接入CLI.md` B-05 / EX-11 / AC-P2-3；`docs/tasks/BACKLOG.md` BL-006；`docs/design/AI_ASSIST.md`；`docs/design/AI_CLI.md`；**顾问席 Step 0 复审意见（2027-01-01，有条件通过；M-1~M-9）**。
> 基线：**执行前重新锁定 HEAD**（本稿记录时点 2027-01-01，`main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`，工作树仅有未跟踪 `docs/skill/`、`ui-design-runs/`）。本稿所有行号按该 HEAD 只读实测。
> 目标版本：**v3.4.0**（Q-V1 推荐）；`CLI_SCHEMA_VERSION` 1.1 → **1.2**；`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 不动。
> 版本：v1 = 复审对象（blob `88a95021e853f1adaf13c2c3d0ad62dfc4f4e421`）；**v2 = 按顾问席 M-1~M-9 修订后的现行稿（本文件）**。
> 关联复审包：`docs/reviews/REVIEW_v3.4.0_BL-006_Step0_顾问席复审包.md`。

---

## 1. 背景

BL-006 是 CLI 建议层从「纯规则」扩展到「规则 + 可选 LLM 建议」的批次。现有 `advise` 已稳定交付：7 条确定性规则、每条建议带 `rule_id / evidence / source=rule`、不读凭据、不联网、不改文件，`llm_advisory` 恒为 `null`（`cli/commands/advise.py:191-302`）。PRD B-05 明确首期只做规则建议、LLM 建议后置且默认关闭；EX-11 预留 `E_LLM_UNAVAILABLE`（退出码 21）。

PLAN §2 P3 给本批六条硬边界：

1. 默认关闭 + 显式 `--llm` + 联网授权；
2. 复用既有 Provider / 凭据；
3. 出站隐私与输出脱敏分开；
4. 限额可执行但不承诺硬费用上限；
5. `llm_advisory` 隔离；
6. 失败分可重试 / 不可重试且规则回退显式。

本任务书只做 Step 0 设计：把上述边界落成可机器验收的 CLI 契约、出站载荷白名单、凭据与错误处理、分步计划与门禁。

## 2. 目标与非目标

### 2.1 目标

1. `advise <dir>` 默认行为**完全不变**：不读 AI 配置 / 凭据、不发起网络、`policy.llm_enabled=false`、`llm_advisory=null`、`advisory[]` 不变。
2. 仅在同时传入 `--llm` 与 `--allow-network` 时，复用既有 `core.ai_config` / Provider 配置发起**至多 1 次**出站请求，生成隔离的 `llm_advisory`；CLI 显式阻断 HTTP 重定向。
3. 出站**业务载荷**只含聚合计数与固定规则元数据，不含绝对路径、相对路径、文件名、标签、逐首证据、音频；**凭据边界分层**：API Key 不进入提示词、请求 JSON、输出或日志；OpenAI 兼容 Provider 仅在 `Authorization` 头发往已配置端点（既有协议要求），Ollama 不发 `Authorization`；3xx 不跟随、不二次出站。
4. 规则建议始终是主结果：LLM 成功不混入 `advisory[]`，不改变六态判定 / 评分 / 规则排序 / 建议 ID；LLM 运行期失败时规则结果保留并显式标注回退；运行期错误码挂在 `llm_advisory.error`，不触发进程退出 21。
5. 失败有稳定的 `code`、`reason_code`、`retryable`；预检不可用走退出码 21，运行期失败走显式规则回退（Q-F1 已获顾问席同意）。
6. 写前有预算护栏（既有 `cfg.max_tokens` + 固定回复预留），不承诺硬费用上限；输出与日志绝不泄漏凭据、原始服务端错误体；CLI 边界捕获原始 `AIError`，禁止其文本进入未预期异常日志。
7. 协议与能力声明同步：`capabilities` 声明新参数、`advise` 退出码 21、新错误码、失败分层语义、`conventions.llm_advise` 与安全标志（注明「LLM 层不新增写入」）；`CLI_SCHEMA_VERSION` 升至 1.2。

### 2.2 非目标（本批明确不做）

- 不改 GUI（GUI 已有 AI 辅助与配置界面，本批不新增设置项、不改 GUI 行为）。
- 不做 MCP（BL-007）、不做写命令、不把 LLM 建议接进 `plan` / `apply` / 重命名 / 去重。
- 不做自动重试、流式输出、多轮对话、工具调用、多模态频谱图；不发送逐首数据。
- 不新增凭据存储、不在 CLI 提示保险箱口令、不自动解锁便携保险箱、不从命令行覆盖 `base_url` / API Key；本批 CLI 不支持便携保险箱凭据（GUI 解锁只作用于 GUI 进程内存）。
- 不改 `core/analyzer.py`、`ENGINE_VERSION`、`SCHEMA_VERSION`、六态判定与评分；不隐式触发 `scan`。
- 非本批另议：对非回环地址的 OpenAI 兼容 Provider 限制明文 HTTP，后续单独评审。
- 不提交、不推送、不发版；不推 gitee；`docs/skill/`、`ui-design-runs/` 永不入库。

## 3. 范围与步骤（本稿只产出 Step 0；Step 1–3 均未放行）

| 步骤 | 内容 | 产出 / 停点 |
|---|---|---|
| **Step 0（本稿）** | 只读勘察 + 契约定稿 + 复审包 | 本任务书 + 复审包；**停在顾问席复审 + 所有者拍板，不改代码** |
| **Step 1（core 层）** | `core/ai_client.py`：`AIError` 可选元数据（`status_code` / `kind` / `reason_code`，`kind` 含 `"timeout"`，按异常类型/cause 分类不匹配文本）；`chat()` 新增可选 `allow_redirects=True`（默认保持 GUI 现状，CLI 传 `False` 禁用重定向，3xx 抛结构化 `AIError`）；新增 Qt-free `core/ai_advise.py`：出站载荷构建、严格响应解析（含 `usage` 白名单 / `related_rule_ids` 限定 / 类型与 NaN/Infinity 校验）、失败分类、预算计划；新增 `tests/test_bl006_step1.py`（无网络，fake `chat`） | 只改 core + 测试；`AIError` 文本与 GUI 默认调用兼容；验收报告 → 等批准再进 Step 2 |
| **Step 2（CLI 接入 + 契约文档先行）** | `cli/args.py` 新参数与 brief；`cli/errors.py` 新错误码；`cli/protocol.py` 1.1→1.2；`cli/commands/advise.py` 接线 + 移除例行日志中的 root 绝对路径；`cli/commands/capabilities.py`；**同批修改 `docs/tasks/PRD_v3.2.0_AI接入CLI.md`（EX-11 失败分层、B-05 注记、新增 AC-BL006-1~9）与 `docs/design/AI_CLI.md` 新契约**；新增 `tests/test_bl006_step2.py`（本地 mock HTTP + 隔离配置目录 + spy 零读取断言）；更新 `tests/test_ai_cli_protocol.py` 中 advise 退出码 / 错误码计数断言；默认关闭 golden 对照 | CLI 行为可测且契约文档同步；**M-5~M-8 为 Step 2 硬验收门**；验收报告 → 等批准再进 Step 3 |
| **Step 3（总验收 + 冻结包 + 状态回填）** | 文档只回填实际验收 / 冻结结果与状态：`docs/tasks/BACKLOG.md` / `PLAN` / `docs/handoff/INDEX.md`；`tests/test_bl006_step3.py`（含冻结包 HTTP 500 + key/路径 canary）；全量 `tests/run_all.py`；`dev/audit_slots_dynamic.py`；重打冻结 CLI（`SonicCheckCLI.spec`）并更新 `tests/test_ai_cli_frozen.py` 期望 `1.2`；发布说明草稿（不 tag、不 Release） | 总验收报告 → 交所有者决定提交 / 推送 / 发版（每项单独授权） |

## 4. 现状矩阵（as-built，按 HEAD `e8e9f80` 只读实测）

| # | 现状面 | 当前行为 | 代码依据 |
|---|---|---|---|
| S1 | CLI `advise` 入口 | 纯规则建议；`run_advise(ctx, ns)` 只用 `validate_root` / `connect_readonly` / `fetch_track_rows` / `fetch_marks` / `discover_duplicates`；`base` 固定 `schema:"cli.advise/1.0"`、`filters:{min_severity,limit}`、`policy:{low_score_threshold, rule_ids, llm_enabled:false}`、`llm_advisory:null`；`notes` 写明纯规则 / 不读凭据 / 不联网 | `cli/commands/advise.py:191-302`（`base`:202-216；无库早返:220-223；最终返回:301-302） |
| S2 | CLI `advise` 规则建议 | 7 条规则、固定 `RULE_ORDER`；每条输出 `id/rule_id/severity/subject/title/evidence/suggested_action/confidence/source=rule`；`summary:{total,returned,by_severity,by_rule}`；`unverified[]` 收 `insufficient=true` 行；重复组 `decided` 跳过 | `advise.py:22-73`、`:243-297` |
| S3 | CLI `advise` 参数 | 仅位置 `dir` + `--min-severity`（high/medium/low，默认 low）+ `--limit`（1~1000，默认 100）；`FORMAT_CHOICES["advise"]=("json","text")`；无 `--llm` / 联网授权参数 | `cli/args.py:248-255`、`:51` |
| S4 | CLI 全局选项 | `--format` / `--out` / `--pretty` / `--log-file` / `--quiet` / `--redact-paths`；命令前只接受共享全局选项，命令后同名选项覆盖 | `cli/args.py:64-95`、`:509-533` |
| S5 | CLI 错误码 / 退出码 | 26 个错误码；`E_LLM_UNAVAILABLE = (21, True, "可选 LLM 层不可用（不影响只读命令）")` 已注册但未使用；`advise` 当前退出码 `[0, 2, 13, 20]` | `cli/errors.py:18-55`（第 44 行）；`cli/commands/capabilities.py:85` |
| S6 | CLI 协议封装 | `CLI_SCHEMA_VERSION="1.1"`；envelope 顶层 7 键；失败 `data=null`、`error={code,message,details,retryable}`；`_fail` 不写 `--out`；`redact_paths` 只做根路径字面替换，作用于 `data` / `warnings` / `error.details` | `cli/protocol.py:30`、`:37-58`、`:154-195`；`cli/app.py:230-270` |
| S7 | `capabilities` | 声明命令参数 / 输出 schema / 退出码 / 错误码表 / `conventions` / `safety`；安全标志含 `no_telemetry`、`secrets_never_printed` 等 | `cli/commands/capabilities.py:85`、`:102-207` |
| S8 | AI 配置读取 | `core.ai_config.load()` 从 `active_config_dir()/ai_config.json` 读取（本机 `~/.soniccheck/` 或便携 `<root>/.soniccheck/config/`，受 `SONICCHECK_CONFIG_DIR` 隔离）；`api_key` 经 DPAPI 解密，非 `dpapi:` 旧字段原样视作明文；`save()` 写 DPAPI，解密失败返回空串 | `core/ai_config.py:79-110`、`:179-209`；`core/user_paths.py:31-77` |
| S9 | 便携保险箱 | `credential_vault.json` 需口令解密，CLI 无口令输入通道、不尝试解锁；`key_status()` 可只读判断 `vault_locked`；GUI 解锁只叠加到 GUI 进程内存（`app_controllers.py:1090-1095`），CLI 进程读不到 | `core/ai_config.py:113-153`；`core/portable_vault.py`（defs）；`app_controllers.py:1090-1095`、`:2001-2007` |
| S10 | Provider 规则 | `openai_compatible` 需 `enabled + base_url + api_key`；`ollama` 只需 `enabled + base_url`，空 key 不发 Authorization；`is_valid_base_url` 仅允许 http/https 带主机名 | `core/ai_providers.py:74-97`；`core/ai_client.py:36-55` |
| S11 | AI HTTP 客户端 | 只用标准库 `urllib`，`POST {base_url}/chat/completions`；失败抛 `AIError`，HTTPError 文本含响应体前 300 字；无结构化 `status_code` / `kind` 属性 | `core/ai_client.py:21-88`；`extract_json`:91-116 |
| S12 | 预算工具 | `estimate_messages` / `plan_messages_budget` / `describe_payload` 可复用；`describe_payload` 不序列化 cfg 与 Authorization；配置默认 `max_tokens=200_000` 作为单次任务护栏 | `core/ai_budget.py:25-58`、`:110-118`、`:154-173`；`core/ai_config.py:34` |
| S13 | GUI AI 辅助（既有全量能力） | 现有 `core/ai_advisor.py` 覆盖：整库顾问 `library_stats` / `build_brief_messages` / `parse_brief_reply`（返回 `{title,detail,priority}`，`library_stats` 只送统计摘要）；命名建议 `build_naming_messages` / `parse_naming_reply`；重复组保留建议 `build_duplicate_messages` / `parse_duplicate_reply` / `duplicate_signature` / `dupkeep_cache_key`；自然语言查询 `build_query_messages` / `parse_query_reply` / `apply_natural_query` / `query_cache_key`；灰区裁决与多模态 `build_verdict_messages` / `parse_verdict_reply` / `build_multimodal_verdict_messages`；均为「只建议、不改判定评分、不阻塞主流程」，带缓存键与批量预算 | `core/ai_advisor.py:30-67`、`:85-237`（灰区/命名）、`:239-295`（整库顾问）、`:303-440`（重复组保留）、`:442-558`（自然语言查询）、`:560+`（多模态）；`docs/design/AI_ASSIST.md` |
| S14 | 测试与文档锚点 | Phase 2 测试断言 `llm_advisory=null`、`policy.llm_enabled=false`、`data` 键集合；协议测试断言 advise 退出码 `[0,2,13,20]`；冻结测试硬编码 `schema_version == "1.1"` | `tests/test_ai_cli_phase2.py:459-545`、`:714-717`；`tests/test_ai_cli_protocol.py:231-235`；`tests/test_ai_cli_frozen.py:174` |

**现状提示**：

- `connect_readonly` 遇损坏库会自愈重建（`cli/library.py:73-102`），属既有只读命令边界；本批不修改它，只保证 **LLM 层相对既有基线不新增任何写入**（不写配置、不写凭据、不写库、不写音频；只沿用既有 `--out` 原子写）。
- 既有 `core/ai_client.chat()` 使用 `urllib.request.urlopen()`，Python 3.11 在 POST 遇 301/302/303 时会保留原请求头构造重定向请求，存在把 `Authorization` 带到另一主机的风险（顾问席 M-1）；本批 CLI 必须禁用重定向（见 §5.6）。
- 既有 `advise` 例行日志会打印 `root` 绝对路径（`cli/commands/advise.py:298-300`）；本批 Step 2 移除该例行日志中的绝对路径（顾问席 M-6）。
- 本批**只复用** `core/ai_client.chat` / `extract_json`、`core/ai_budget` 公共预算能力与既有配置读取；**不修改** `core/ai_advisor.py` 既有 GUI 解析器 / 提示词 / 缓存行为；CLI 专用解析器落在新模块 `core/ai_advise.py`（原因：CLI 需要 `summary` / `related_rule_ids` / `usage` 白名单 / 类型与数值严格校验 / `evidence_scope` 等独立契约，直接改 `parse_brief_reply()` 会扩大 GUI 回归面）。`tests/test_ai_core.py` 中整库顾问等既有 AI 测试列为 Step 1 旧回归锚点。

## 5. 契约草案（v2，已按顾问席 M-1~M-9 修订；仍待所有者拍板）

### 5.1 参数与显式授权

在 `COMMAND_PARAMS["advise"]` 追加两个 flag（仅 `advise` 支持）：

| 参数 | 类型 | 默认 | 语义 |
|---|---|---|---|
| `--llm` | flag | `False` | 请求启用可选 LLM 建议层；不是联网授权 |
| `--allow-network` | flag | `False` | 显式授权本次命令向既有配置 Provider 发起出站 HTTP 请求 |

约束（**保留 `validate_root → 参数组合校验` 顺序**：非法目录优先报 `E_PATH_*`（13）；目录合法后、打开状态库 / 读取配置 / 网络之前完成组合校验）：

- 只给 `--llm` 不给 `--allow-network` → `E_BAD_ARGS`（退出码 2），`details = {"param":"--allow-network","requires":"--llm","missing":true,"network_sent":false,"credentials_read":false}`；不调用 `connect_readonly`、不读配置、不发请求。
- 只给 `--allow-network` 不给 `--llm` → `E_BAD_ARGS`（退出码 2），对称 `details = {"param":"--llm","requires":"--allow-network","missing":true,"network_sent":false,"credentials_read":false}`；不调用 `connect_readonly`、不读配置、不发请求。
- 两者都不给（默认）→ 维持现状：不读配置 / 凭据、不联网、`llm_advisory=null`、`policy.llm_enabled=false`；输出数据与旧版一致（仅协议版本等白名单变化）。
- 两者都给 → 进入 LLM 流程；对本地 Ollama 同样要求 `--allow-network`（任何 HTTP 调用都需授权）。
- 不新增 `--base-url` / `--api-key` / `--provider` 等覆盖参数：只能使用既有配置，避免命令行把凭据指向任意端点。
- **零读取必须是可证伪断言**（M-5）：默认关闭、两种单 flag、无数据 / 无命中的 skip 路径，用 spy / monkeypatch 断言 `core.ai_config.load()`、`dpapi.decrypt()` 未被调用；两种单 flag 还须断言 `connect_readonly()` 未被调用；默认关闭与 skip 允许 `connect_readonly()`（规则计算需要），但不得联网。

### 5.2 执行流程

```
validate_root                                  # 非法目录 → E_PATH_*（13）优先
→ 参数组合校验（5.1；非法目录之外的组合错误 → E_BAD_ARGS；未调 connect_readonly / 未读配置 / 未联网）
→ 现有规则建议计算（完全不变，得到 has_db / rows / summary / advisory / unverified）
→ 若未启用 --llm：按现状返回（llm_advisory=null）
→ 若启用：
   1) 跳过判定（不读配置、不调 dpapi.decrypt、不发请求）：
      · has_db=false 或 rows 为空（既无 tracks 也无 DRM 行）→ status="skipped", reason_code="NO_DATA"
      · rows 非空但 severity 过滤后 summary.total==0 → status="skipped", reason_code="NO_RULE_FINDINGS"
   2) 预检（只读）：core.ai_config.load() → provider 归一 → is_ready / is_valid_base_url
      · 仅 OpenAI 兼容且 cfg.api_key 为空时，才用 key_status() 判断 PORTABLE_VAULT_LOCKED / MISSING_API_KEY
      · Ollama 不因便携保险箱锁定而阻断，也不发 Authorization
      → 不可用：退出码 21（E_LLM_UNAVAILABLE，retryable=false），details 带 reason_code + 回退提示；不发请求
   3) 构建出站载荷（5.3）+ 预算检查（5.7）
      → 超限：退出码 21（E_LLM_BUDGET_EXCEEDED，retryable=false），不发请求
   4) 调用 core.ai_client.chat(cfg, messages, max_tokens=1200, temperature=0.2, allow_redirects=False)（至多 1 次，不自动重试）
      → 成功：严格解析 / 校验 / 截断（5.4）
      → 响应不可用 / 3xx / HTTP 4xx / 网络 / 超时：返回 exit 0 + 规则 advisory 不变 + llm_advisory.status="fallback" + 显式 warnings；按 5.5 标 retryable
   5) 组装 data：advisory / summary / unverified 仍为规则结果；llm_advisory 独立对象；policy 增补已启用字段
```

**失败行为分层（已获顾问席同意，Q-F1）**：

- **预检不可用 / 预算超限**：尚未发请求，命令行请求的 LLM 层不可用 → `ok:false`、退出码 21、`data:null`；`error.details` 固定给出 `fallback: {"mode":"rule_only","exit_code":0,"hint":"同时去掉 --llm 与 --allow-network 重新运行即可获取规则建议（不联网、不读凭据）","network_sent":false}`。这满足 PRD EX-11「启用 LLM 但其不可用 → 21，可关掉 LLM 重试」。
- **已发起请求后的运行期失败**（含 HTTP 401 / 3xx / 4xx / 5xx / 超时 / 解析失败）：规则结果已经完整可用，不让可选层失败阻断主结果 → `ok:true`、退出码 0、`advisory[]` 与规则 `summary` 原样保留、`llm_advisory.status="fallback"`、`warnings[]` 显式一句「LLM 调用失败（<code>/<reason_code>，retryable=<bool>），已回退到规则建议」；`policy.llm_status="fallback_rule_only"`。运行期错误码挂在 `data.llm_advisory.error`，**不触发进程退出 21**。这满足 PLAN「规则回退显式」与「规则建议始终可用」。
- 两种情况都不把 LLM 错误文本拼进规则 advisory；调用方依据 `code` / `retryable` / `status` 判断，不解析 message。

### 5.3 出站载荷（出站隐私单独约束，不依赖 `--redact-paths`）

**允许发送的白名单**（严格 JSON，不含任何自由文本用户数据）：

```json
{
  "kind": "soniccheck.advise_summary",
  "schema": "1.0",
  "scope": {"min_severity": "low", "limit": 100},
  "rule_summary": {
    "total": 12,
    "returned": 12,
    "by_severity": {"high": 3, "medium": 5, "low": 4},
    "by_rule": {"RULE_FAKE_LOSSLESS_REVIEW": 3, "RULE_LOW_SCORE_REVIEW": 4}
  },
  "rules": [
    {"rule_id": "RULE_FAKE_LOSSLESS_REVIEW", "severity": "high",
     "title": "疑似假无损，建议人工复核", "count": 3,
     "suggested_action": "查看频谱与判定依据；确认后再考虑重命名 / 隔离（本命令不改文件）"}
  ],
  "unverified_count": 2
}
```

- `rules[]` 只收当前 `policy.rule_ids` 中命中 `count>0` 的固定规则目录（`rule_id/severity/title/suggested_action` 全部来自代码静态常量），按 `RULE_ORDER` 排序；`suggested_action` 为采纳顾问席可选建议，提升聚合建议价值且不扩大用户数据面。
- `rule_summary` 直接复用当前 `summary` 的计数；`unverified_count` 为当前 `unverified` 长度。
- System prompt 为静态中文提示词（不拼接用户输入），要求只返回严格 JSON：`{"summary":"...","suggestions":[{"title":"...","detail":"...","priority":"high|medium|low","related_rule_ids":["RULE_..."],"confidence":0.0}]}`，最多 5 条，不得改变判定 / 评分 / 声称已执行写操作。
- **出站隐私三层分别验收（M-1 / M-6）**：
  1. **业务载荷**（user message 的 JSON）：只含上方白名单字段；不含曲库根 / 任意路径 / `rel_path` / `subject` / 文件名 / 歌名 / 歌手 / 专辑 / 歌词 / 标签 / 逐首 `evidence[]`（重复组证据含相对路径，故不出站）/ `unverified` 明细 / 音频 PCM / 封面 / 频谱图 / API Key / 配置路径 / 用户名 / 主机名 / 服务端错误体。
  2. **完整 HTTP 请求体与请求头**：请求体中的消息 JSON 同样不含上述用户数据；**API Key 不进入提示词 / 请求 JSON**；OpenAI 兼容按既有协议把 key 放在 `Authorization: Bearer <key>` 头且只发往已配置端点；Ollama 不发 `Authorization`；CLI 禁用 HTTP 重定向（`allow_redirects=False`），3xx 不跟随。
  3. **输出 / 日志**：key 与原始响应体不出现在 stdout / stderr / `--log-file` / `--out` / `llm_advisory`；例行 `advise` 日志移除 root 绝对路径（`meta.out` 保留实际路径属既有显式例外）。
- **验收 oracle（M-6）**：不得使用 `describe_payload(...).has_tags == false` 作为无标签证明——`core/ai_budget.py:123-125` 的 `_TAG_MARKERS` 含 `"title":`，静态提示词里的响应 schema 可能触发误报。改为**递归结构白名单 + 唯一 canary 值**：给根路径、文件名、歌名 / 歌手 / 专辑、标签、逐首证据、`unverified` 原因设置互不相同的 canary 字符串，分别断言业务载荷、原始 HTTP 请求体、请求头（除 OpenAI 的 Authorization 外）、stdout / stderr / `--out` 中不出现任何 canary；OpenAI 请求头仅出现预期 Authorization，Ollama 请求头无 Authorization。
- 出站载荷只由 `summary` / `unverified` 计数 / 静态规则表生成；**不把 `advisory[]` 或 `rows` 序列化后裁剪**，从源头避免漏字段。

### 5.4 `llm_advisory` 输出 schema（隔离字段）

默认关闭时保持 `null`。启用后为独立对象（不进入 `advisory[]`，不改变其 ID / 排序 / 计数）：

**`status="ok"`**

```json
{
  "schema": "cli.advise.llm/1.0",
  "status": "ok",
  "source": "llm",
  "evidence_scope": "aggregate_only",
  "provider_type": "openai_compatible",
  "model": "gpt-4o-mini",
  "summary": "不超过 200 字的整体建议",
  "suggestions": [
    {
      "id": "llm_001",
      "source": "llm",
      "priority": "high",
      "title": "不超过 60 字",
      "detail": "不超过 200 字",
      "related_rule_ids": ["RULE_FAKE_LOSSLESS_REVIEW"],
      "confidence": 0.8
    }
  ],
  "budget": {
    "calls": 1,
    "est_prompt_tokens": 420,
    "est_reply_tokens": 1200,
    "limit": 200000,
    "within_limit": true
  },
  "usage": {"prompt_tokens": 400, "completion_tokens": 180, "total_tokens": 580}
}
```

**`status="fallback"`**（运行期失败，exit 0 + 规则结果保留）

```json
{
  "schema": "cli.advise.llm/1.0",
  "status": "fallback",
  "source": "llm",
  "evidence_scope": "aggregate_only",
  "provider_type": "openai_compatible",
  "model": "gpt-4o-mini",
  "summary": "",
  "suggestions": [],
  "budget": {"calls": 1, "est_prompt_tokens": 420, "est_reply_tokens": 1200, "limit": 200000, "within_limit": true},
  "error": {
    "code": "E_LLM_TRANSIENT",
    "reason_code": "HTTP_503",
    "message": "LLM 服务暂时不可用（HTTP 503）",
    "retryable": true
  },
  "usage": null
}
```

**`status="skipped"`**（没有可分析数据 / 无规则命中；未读配置、未联网）

```json
{
  "schema": "cli.advise.llm/1.0",
  "status": "skipped",
  "source": "llm",
  "evidence_scope": "aggregate_only",
  "provider_type": null,
  "model": null,
  "reason_code": "NO_DATA",
  "summary": "",
  "suggestions": [],
  "budget": null,
  "usage": null
}
```

**解析与校验（严格，M-4 / M-9）**：

- 用 `core.ai_client.extract_json` 取出对象；非法 JSON / 顶层非 dict → `E_LLM_RESPONSE_INVALID`（`reason_code="MALFORMED_JSON"`）。
- 顶层忽略白名单以外的多余字段；`summary` **必须为字符串**（非 str → `SCHEMA_INVALID`），去首尾空白后必须非空（空串 → `SCHEMA_INVALID`），超过 200 字截断为 200。
- `suggestions` **必须为 list，长度 1~5**：0 条 → `EMPTY_SUGGESTIONS`；**超过 5 条 → 拒绝（`SCHEMA_INVALID`），不静默截断**。
- 每条 suggestion 必须为 dict，且：
  - `title`：必须为非空 str（非 str / 空串 → `SCHEMA_INVALID`），trim 后截断 60；
  - `detail`：必须为 str（非 str → `SCHEMA_INVALID`），允许空串，截断 200；
  - `priority`：缺省归 `medium`；若给出必须为 str 且属于 `high|medium|low`，否则 `SCHEMA_INVALID`；
  - `related_rule_ids`：可选；若给出必须为 list[str]（否则 `SCHEMA_INVALID`）；**只保留本次出站 `rules[]` 中 `count>0` 的 rule_id**，未知 ID 丢弃（不可放宽到全部 `policy.rule_ids`）；
  - `confidence`：可选；若给出必须为有限数值（int/float 且非 bool，`math.isfinite` 为真；NaN / Infinity / 字符串 / 布尔 → `SCHEMA_INVALID`）；夹到 0..1；缺省 0.5；文档标注「模型自报、未校准」，不与规则建议的确定性 confidence 混用。
- 所有有效 suggestion 按 `priority` 高→中→低稳定排序后赋 `id=llm_001…`，`source` 固定 `"llm"`；不使用 `str(任意对象)` 兜底。
- **`usage` 白名单化**：服务端 `usage` 非 dict → `null`；只保留 `prompt_tokens` / `completion_tokens` / `total_tokens` 三个键，键值必须为非负 int（非 bool）；出现非法值（负数 / 非 int / 非有限数值）→ 整体置 `null`；其他字段丢弃；未给出的键不补造；全部缺失 → `null`。**不得直接透传服务端字典**。
- `evidence_scope` 固定 `"aggregate_only"`（表示建议仅基于聚合计数、非逐首诊断）；`budget` 由 CLI 计算，不接受模型返回值。
- **跳过原因定义**：`NO_DATA` = 无库或无曲目（`has_db=false` 或 rows 为空，含 tracks 与磁盘 DRM 行）；`NO_RULE_FINDINGS` = 有曲目（rows 非空）但当前 `--min-severity` 过滤后无候选（`summary.total==0`）。
- **`policy` 在启用时新增字段**：`llm_enabled: true`、`llm_network_authorized: true`、`llm_status: "ok"|"fallback_rule_only"|"skipped"`、`llm_budget_limit: <int|null>`（`skipped` 未读配置时为 `null`，`ok` / `fallback_rule_only` 时为实际预算整数）、`llm_max_reply_tokens: 1200`。默认关闭时 `policy` 结构与旧版完全相同（不提前加新键）。
- 顶层 `summary` 仍只统计规则 `advisory`；不新增 `llm` 到规则 `summary`。`notes[]` 按启用与否更新文案（默认关闭仍明确「llm_advisory 恒为 null」；启用时说明「llm_advisory 仅建议、不参与判定评分、不改文件」）。

### 5.5 错误码 / 退出码 / 可重试分类

新增/调整 `cli/errors.py`（全部退出码 21；错误码总数 26 → 29）：

| code | exit | retryable | 触发 | 说明 |
|---|---|---|---|---|
| `E_LLM_UNAVAILABLE`（修改既有行） | 21 | **False** | 预检：未配置 / `enabled=false` / OpenAI 兼容缺 key / 非法 base_url / 适用的便携保险箱锁定；运行期 HTTP 3xx、400/401/403/404/405/413/422 等非暂时 4xx（`llm_advisory.error`） | 配置或请求被拒，重试同一命令通常无效；需改配置或同时去掉两个 LLM flag |
| `E_LLM_BUDGET_EXCEEDED`（新增） | 21 | False | 仅预检：发送前估算 `est_prompt + est_reply > limit` | 未发请求；details 给预算三元组与 `hint` |
| `E_LLM_TRANSIENT`（新增） | 21 | True | 仅运行期：结构化 `kind="timeout"` / 连接失败 / HTTP 408、425、429、5xx | 可稍后重试；不自动重试；进程仍 exit 0（回退） |
| `E_LLM_RESPONSE_INVALID`（新增） | 21 | True | 仅运行期：响应非 JSON / 类型或字段校验失败 / 超过 5 条 / 0 条有效建议 | 模型输出问题，人工稍后重试可能成功；不自动重试；进程仍 exit 0（回退） |

- **进程退出语义（M-3）**：运行期错误码只出现在 `data.llm_advisory.error`，**不会触发 `ERROR_SPECS` 的进程 exit 21**；本批 `E_LLM_TRANSIENT` 与 `E_LLM_RESPONSE_INVALID` 只出现在运行期 fallback（进程 exit 0）；`E_LLM_BUDGET_EXCEEDED` 只出现在预检（exit 21）；`E_LLM_UNAVAILABLE` 两处都可用（预检顶层 error=exit 21；运行期 3xx/4xx 在子对象=exit 0）。`HTTP 401` 属运行期（只有实际响应才能证明凭据被拒），缺 key 才是预检。`capabilities` 与 `AI_CLI.md` 必须写明该语义。
- 预检失败（`E_LLM_UNAVAILABLE` / `E_LLM_BUDGET_EXCEEDED`）→ **envelope `ok:false`、退出码 21、`data:null`**；`error.details`：
  `{"reason_code":"...", "provider_type":"...|null", "model":"...|null", "fallback":{"mode":"rule_only","exit_code":0,"hint":"同时去掉 --llm 与 --allow-network 重新运行即可获取规则建议（不联网、不读凭据）","network_sent":false}}`；预算超限另给 `est_prompt_tokens/est_reply_tokens/limit/within_limit:false`。
- 运行期失败（`E_LLM_TRANSIENT` / `E_LLM_UNAVAILABLE` 3xx/4xx / `E_LLM_RESPONSE_INVALID`）→ **envelope `ok:true`、退出码 0**；`llm_advisory.status="fallback"`、`llm_advisory.error={code,reason_code,message,retryable}`；`warnings[]` 追加显式回退说明；规则结果原样保留。
- `reason_code` 稳定机器值：`LLM_DISABLED` / `MISSING_API_KEY` / `PORTABLE_VAULT_LOCKED` / `INVALID_BASE_URL` / `BUDGET_EXCEEDED` / `TIMEOUT` / `NETWORK_ERROR` / `HTTP_<status>` / `MALFORMED_JSON` / `SCHEMA_INVALID` / `EMPTY_SUGGESTIONS`。
- 结构化超时（M-3）：`core.ai_client.chat()` 对 `TimeoutError`、`socket.timeout` 及 `URLError` 中 `exc.reason` 为超时类型的情况统一填 `AIError.kind="timeout"`、`reason_code="TIMEOUT"`，**按异常类型 / `__cause__` 分类，不匹配错误文本**；`core.ai_advise.classify_ai_error()` 仅依据 `kind` / `status_code` / `reason_code` 映射 `E_LLM_TRANSIENT`。
- 所有 `message` 只使用固定中文文案，不回显 `AIError` 原始文本（原文本可能含服务端响应体）；`details` 不含 Authorization / API Key / 响应体 / 配置路径。CLI 的 LLM 边界必须 `except AIError` 并转换为安全结构，**禁止原始 `AIError` 逃逸到 `cli/app.py:230-237` 的未预期异常日志**。
- `--redact-paths` 仍由 `cli.app` 对成功 `data` / `warnings` 与失败 `error.details` 做既有根路径替换，自然覆盖 `llm_advisory` 里的文本；`meta.out` 保留实际路径（既有约定）。

### 5.6 凭据与 Provider 复用（只读、零泄漏、禁重定向）

- 只在通过参数校验且需要调用 LLM 时调用 `core.ai_config.load()`；不调用 `save()` / `encrypt_key()` / `enable_portable()`；不创建目录、不写配置。
- Provider 只取既有配置：`openai_compatible`（`enabled + base_url + api_key`）或 `ollama`（`enabled + base_url`，空 key 不发 `Authorization`）；不新增 Provider 类型。
- **凭据传输分层（M-1）**：业务载荷（提示词 / 请求 JSON）不含 API Key；OpenAI 兼容 Provider 按既有协议仅在 `Authorization: Bearer <key>` 头发往已配置 `base_url`；Ollama 不发 `Authorization`；API Key 不进入输出 / 日志 / 错误。不得写成「绝不发送 API Key」的绝对表述。
- **禁止重定向（M-1）**：Python 3.11 的 `urllib` 在 POST 遇 301/302/303 时会保留原请求头构造重定向请求，可能把 `Authorization` 带到另一主机。`core.ai_client.chat()` 新增可选参数 `allow_redirects: bool = True`（默认保持 GUI 现状）；CLI 显式传 `allow_redirects=False`，通过自定义 `HTTPRedirectHandler` 拒绝跟随；3xx 作为运行期非重试失败（`llm_advisory.error.code="E_LLM_UNAVAILABLE"`、`retryable=false`、`reason_code="HTTP_<3xx>"`），不得二次出站。`OpenAI` 的 Authorization 只出现在首个（已配置）请求。
- **便携保险箱按 Provider 限定（M-2）**：CLI 不提供口令输入、不尝试解锁 `credential_vault.json`；GUI 解锁只叠加到 GUI 进程内存（`app_controllers.py:1090-1095`），CLI 进程读不到。`vault_locked` **仅在 OpenAI 兼容且 `cfg.api_key` 为空（无其他可用 key）时**阻断，`reason_code="PORTABLE_VAULT_LOCKED"`、`retryable=false`；提示「本批 CLI 不支持便携保险箱凭据；请改用 CLI 可读取的 DPAPI／兼容配置，或改用 Ollama（无需 key）；同时去掉 --llm 与 --allow-network 可获取规则建议」。**Ollama + 锁定保险箱不阻断，仍成功且不发 Authorization**。
- 错误对象只暴露 `provider_type` / `model`（非秘密）；不输出 `base_url`（可能含内网主机信息）、配置目录、密文、`api_key`、Authorization。
- 日志（stderr / `--log-file`）只记录阶段、状态、耗时、`reason_code`、`http_status`；不记录请求体原文、响应体原文、异常全文、cfg。**移除 `cli/commands/advise.py:298-300` 例行日志中的 `root` 绝对路径**（改为不输出路径或输出固定占位），`--redact-paths` 与否都不在 stderr 泄漏根路径；`meta.out` 保留实际路径是既有显式例外。
- 为支持分类，允许对 `core/ai_client.AIError` 做**向后兼容**的小改：构造器追加可选关键字 `status_code=None, kind=None, reason_code=None`；`chat()` 填 `kind="config"|"timeout"|"network"|"http"|"response"` 与 `status_code`；`str(AIError)` 文本保持原样，GUI 现有调用与测试不受影响。

### 5.7 预算与限额

- 复用配置 `cfg.max_tokens` 作为本次单次请求的 token 护栏（默认 200_000；非法值由 `ai_config.load` 忽略回默认）。
- 固定回复预留 `LLM_REPLY_TOKEN_RESERVE = 1200`，请求体传 `max_tokens=1200`（限制输出长度）；出站载荷为聚合摘要，估算用 `core.ai_budget.plan_messages_budget([messages], limit=cfg.max_tokens, reply_tokens=1200)`。
- `within_limit` 为 False 时不发请求，预检报 `E_LLM_BUDGET_EXCEEDED`（退出码 21），`details` 给 `est_prompt_tokens / est_reply_tokens / limit / within_limit:false`。
- 每次 `advise` 至多 1 次调用、不自动重试（`budget.calls=1`）。
- 文案与文档明确：**token 估算与 `max_tokens` 是执行护栏，不等于硬费用上限**；服务端计费口径 / tokenizer 差异 / 价格变动可能导致实际费用不同，SonicCheck 不承诺硬费用上限。
- 不在本批新增 CLI 预算参数（不加 `--llm-max-tokens`）；若要调整护栏，沿用既有 AI 配置的 `max_tokens`（Q-B1 待所有者拍板）。

### 5.8 输出脱敏与出站隐私分开

| 机制 | 作用点 | 保证 | 不负责 |
|---|---|---|---|
| 出站业务载荷白名单（5.3） | 发请求前 | 不含路径 / 文件名 / 标签 / 逐首证据 / 音频 / API Key；请求 JSON 结构固定；只含聚合计数与静态规则目录 | 不修改本地输出 |
| HTTP 头与重定向边界（5.6） | 发请求时 | OpenAI 兼容仅将 key 放 `Authorization` 头发往已配置端点；Ollama 不发 Authorization；CLI 禁重定向，3xx 不二次出站 | 不保证 Provider 侧不记录其自身日志 |
| `--redact-paths`（既有） | 生成输出后 | 把输出中曲库根路径替换为 `<ROOT>`（含 `llm_advisory` 文本、warnings、error.details） | 不是出站隐私控制，不能替代白名单 |
| 日志边界（M-6） | 全程 | 例行 `advise` 日志不输出 root 绝对路径；不记录请求体 / 响应体 / 异常全文 / cfg；`meta.out` 保留实际路径为既有显式例外 | 不修改其他命令既有日志 |
| 响应解析白名单（5.4） | 收响应后 | 只保留固定字段、严格类型 / 长度 / 数值校验、`usage` 白名单、过滤未知 rule_id；多余字段丢弃 | 不保证模型语义正确 |

### 5.9 兼容性与协议版本

- `CLI_SCHEMA_VERSION`：`1.1` → **`1.2`**（`cli/protocol.py:30`）；`COMMAND_OUTPUT_SCHEMAS["advise"]` 保持 `"cli.advise/1.0"`（新增字段均为可选，默认关闭输出不变）；`llm_advisory.schema` 独立 `"cli.advise.llm/1.0"`。
- `COMMAND_EXIT_CODES["advise"]`：`[0, 2, 13, 20]` → `[0, 2, 13, 20, 21]`。
- `COMMAND_BRIEFS["advise"]` 更新为包含默认关闭 / `--llm --allow-network` / `llm_advisory` 隔离的说明；`COMMAND_PARAMS["advise"]` 追加 `--llm`、`--allow-network`（`type:"flag"`，默认 false，附描述）。
- `capabilities.conventions` 新增 `llm_advise`（默认关闭、双 flag、聚合出站、规则回退、凭据不输出）并**写明失败分层语义**：预检不可用 / 预算超限 → 进程 exit 21；运行期失败 → 进程 exit 0 + `llm_advisory.status="fallback"`；本批 `E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID` 只出现在 `llm_advisory.error` 子对象，不触发进程 exit 21；`E_LLM_UNAVAILABLE` 预检顶层 / 运行期子对象两处可用，HTTP 401 属运行期。
- `capabilities.safety` 新增 `llm_opt_in_network: true`、`llm_never_writes: true`（说明「LLM 层不新增写入；既有损坏库自愈不在本批修改」）、`llm_no_verdict_effect: true`；`error_codes` 增 3 个新码；`exit_codes[21]` 含义扩为「可选 LLM 层预检不可用 / 预算超限」。
- `APP_VERSION` 本批不改（Step 1–3 保持 3.3.0）；发版批次再升 3.4.0 并同步 `cli/runtime.py::_FALLBACK_APP_VERSION`。`ENGINE_VERSION=1`、`SCHEMA_VERSION=6` 不动。
- 旧 CLI 默认行为回归：`tests/test_ai_cli_phase2.py` 的 `advise` 断言（顶层 8 键、`llm_advisory null`、`policy.llm_enabled false`、规则 ID / 排序 / summary / unverified）必须全绿；`tests/test_ai_cli_protocol.py` 仅改 advise 退出码与错误码数量期望，其余不破。

## 6. 待拍板 Q 表（顾问席已复审）

> **顾问席 2027-01-01 复审结论**：6 个 Q 的推荐方向均同意（Q-F1 分层、Q-A1 双 flag、Q-P1 聚合白名单、Q-E1 4 码 / 29 总数、Q-B1 复用 `cfg.max_tokens` + 1200、Q-V1 版本协议）；并给出 M-1~M-9（已落入本 v2）。**尚待所有者拍板 6 个 Q 并放行 Step 1**；未确认前不开始编码。
> 已吸收的复审限定：Q-F1 的 HTTP 401 归运行期而非预检；Q-P1 区分业务载荷 / 请求体 / 请求头（OpenAI 仅 Authorization 头发 key）；Q-E1 明确运行期错误码在 `llm_advisory.error`、不触发进程 exit 21；Q-A1 保留 `validate_root → 组合校验`，非法目录 `E_PATH_*` 优先。

| 编号 | 问题 | 推荐（顾问席同意方向） | 备选 / 影响 |
|---|---|---|---|
| **Q-F1** | LLM 失败时是退 21 还是保留规则结果？ | **分层**：预检不可用 / 预算超限 → 退出码 21（`ok:false`、`data:null`，PRD EX-11）；已发起请求后的运行期失败（含 HTTP 401 / 3xx / 4xx / 5xx / 超时 / 解析失败）→ 退出码 0 + 规则结果保留 + `llm_advisory.status="fallback"` + `warnings` 显式回退；**运行期错误码不触发进程 exit 21** | 全部退 21：实现简单但规则结果不返回；全部回退 0：偏离 PRD EX-11 且 `E_LLM_UNAVAILABLE` 失去触发点 |
| **Q-A1** | 参数命名与双闸形态 | `--llm` + `--allow-network` 两个 flag；保留 `validate_root → 组合校验`（非法目录 `E_PATH_*` 优先）；合法目录下单给任一 → `E_BAD_ARGS`（对称 details）；仅 `advise` 支持；不提供 URL / Key 覆盖参数 | 单一 `--llm` 视为授权：违反「显式 --llm + 联网授权」双边界；`--llm-consent-network` 过长 |
| **Q-P1** | 出站载荷范围 | **只发聚合计数 + 固定规则目录（含静态 suggested_action）**，不发任何路径 / 文件名 / 标签 / 逐首证据 / `unverified` 明细；凭据只在 OpenAI Authorization 头发往已配置端点，Ollama 不发；CLI 禁重定向 | 发送相对路径或逐首指标：有用但出站隐私面扩大，不符合最小化推荐 |
| **Q-E1** | 失败分类是否新增 3 个错误码（共 29）并改 `E_LLM_UNAVAILABLE` 为 `retryable=false` | 是：`E_LLM_UNAVAILABLE`（false，预检 / 运行期 3xx 与非暂时 4xx）、`E_LLM_BUDGET_EXCEEDED`（false，仅预检）、`E_LLM_TRANSIENT`（true，仅运行期）、`E_LLM_RESPONSE_INVALID`（true，仅运行期），全部退出码 21；运行期错误码只挂在 `data.llm_advisory.error`，进程 exit 0 | 只保留 1 个 `E_LLM_UNAVAILABLE`：无法稳定区分可重试 / 不可重试，且现有 `retryable=true` 对配置缺失是误导 |
| **Q-B1** | 限额如何落地 | 复用 `cfg.max_tokens`（默认 200k）+ 固定回复预留 1200 + 单次调用；超限预检报 21；不加 CLI 预算参数；明确不承诺硬费用上限 | 新增 `--llm-max-tokens`：可显式调低，但增加参数面；改用固定 8000：与既有配置不一致 |
| **Q-V1** | 版本与协议 | 目标 **v3.4.0**；`CLI_SCHEMA_VERSION` 1.1→1.2；`cli.advise/1.0` 与独立 `cli.advise.llm/1.0` 保持分层；`APP_VERSION` 发版批再改；`ENGINE_VERSION=1` / `SCHEMA_VERSION=6` 不动 | 保持 1.1：新增参数 / 错误码 / capabilities 变化无法在协议版本上区分 |

## 7. 分步计划、测试与独立停点

### Step 1（core 层，只改 core + 新测试）

- 文件：
  - `core/ai_client.py`：`AIError(message, *, status_code=None, kind=None, reason_code=None)`（文本不变，GUI 兼容）；`chat(..., allow_redirects: bool = True)` 默认保持 GUI 现状，CLI 传 `False` 通过自定义 `HTTPRedirectHandler` 拒绝重定向；`kind` 区分 `config` / `timeout` / `network` / `http` / `response`，`TimeoutError` / `socket.timeout` / `URLError.reason` 为超时类型时填 `kind="timeout"`、`reason_code="TIMEOUT"`（按类型 / cause，不匹配文本）；HTTPError 填 `status_code`。
  - 新增 `core/ai_advise.py`（Qt-free，不读文件 / 不写）：常量、`build_messages(rule_summary, rules, unverified_count, filters)`、`parse_reply(content, allowed_rule_ids)`（§5.4 严格校验 + `usage` 白名单 + `evidence_scope`）、`classify_ai_error(exc)`（仅依据 `kind/status_code/reason_code`）、`plan_budget(messages, cfg)`、`run_llm_advisory(cfg, context, chat_fn=...)` 纯函数编排。
  - **复用边界（M-9）**：只复用 `core.ai_client.chat` / `extract_json`、`core.ai_budget` 公共能力与既有配置读取；不修改 `core/ai_advisor.py` 的 GUI 提示词 / 解析器 / 缓存（整库顾问、命名、重复组保留、自然语言查询、多模态保持原样）；CLI 专用解析器放 `core/ai_advise.py`，不直接改 `parse_brief_reply()`。
- 测试 `tests/test_bl006_step1.py`（无网络，fake `chat`）：
  - 载荷构建：递归结构白名单；只含 §5.3 字段；`rules[]` 仅 `count>0`、按 `RULE_ORDER`、含静态 `suggested_action`；不含 canary 路径 / 文件名 / 标签 / 证据。
  - 解析：合法 JSON / ```json 围栏 / 前后解释文字；非 JSON、顶层非 dict、缺字段；`summary` 非 str / 空串 / 超长截断；`suggestions` 0 条 → `EMPTY_SUGGESTIONS`、>5 条 → `SCHEMA_INVALID`（拒绝不截断）；`title/detail/priority` 类型校验；`related_rule_ids` 只保留出站 `rules[]` 中 `count>0` 的 ID；`confidence` 的 NaN / Infinity / bool / 越界处理；`usage` 白名单（额外字段丢弃、非法值整体 `null`）；`evidence_scope="aggregate_only"`。
  - 分类：`AIError(kind="timeout")`、`kind="network"`、`kind="http"` + 3xx/4xx/5xx、`kind="response"` 的映射与 retryable 断言；用「文本含 timeout 但 kind=network」等用例证明不匹配文本。
  - 预算：`within_limit` 真 / 假；超限不调用 `chat_fn`；`calls=1`。
  - 凭据零泄漏：fake `chat_fn` 抛含 `test-key` 的 `AIError`，转换后的对象 / 文本不出现 `test-key`。
- 回归：`tests/test_ai_provider.py`、`tests/test_ai_core.py`（**含整库顾问等既有 AI 辅助测试**）、`tests/test_ai_extra.py` 全绿（`AIError` 构造与 `chat` 默认行为兼容）。

### Step 2（CLI 接入 + 契约文档先行 + mock HTTP，独立停点）

- 文件：`cli/args.py`、`cli/errors.py`、`cli/protocol.py`、`cli/commands/advise.py`（接线 + 移除例行日志 root 绝对路径）、`cli/commands/capabilities.py`；**同批修改 `docs/tasks/PRD_v3.2.0_AI接入CLI.md`（EX-11 失败分层、B-05 注记、新增 AC-BL006-1~9）与 `docs/design/AI_CLI.md` 新契约**；新增 `tests/test_bl006_step2.py`；更新 `tests/test_ai_cli_protocol.py` 中 `advise` 退出码 / 错误码数量断言。
- 硬门：**M-5（零读取可证伪）、M-6（出站隐私 oracle / 日志闭合）、M-7（PRD 契约同批先行）、M-8（只读相对基线）均为 Step 2 不可降级的验收门**。
- 测试（子进程 + `SONICCHECK_CONFIG_DIR` 隔离 + 本地 `ThreadingHTTPServer` + 进程内 spy）：
  1. 默认不带 flag：配置指向 trap server → 0 请求；spy 断言 `core.ai_config.load()` / `dpapi.decrypt()` 未被调用；`policy.llm_enabled=false`、`llm_advisory=null`；与 golden 数据一致（忽略 `generated_at` / `duration_ms`）。
  2. 双闸单给：`--llm` 单独 / `--allow-network` 单独 → exit 2 `E_BAD_ARGS`；`details` 对称（`param/requires/missing/network_sent/credentials_read`）；spy 断言 `connect_readonly()`、`core.ai_config.load()`、`dpapi.decrypt()` 均未调用；另测非法目录 + 单 flag → `E_PATH_*`（13）优先。
  3. 预检：未配置 / `enabled=false` / OpenAI 缺 key / 非法 base_url / OpenAI + 锁定保险箱 → exit 21 `E_LLM_UNAVAILABLE`（retryable=false、reason_code 正确、fallback hint 要求同时去掉两 flag、0 网络）。**Ollama + 锁定保险箱 → 成功（exit 0）且无 Authorization 头**。
  4. 预算超限 → exit 21 `E_LLM_BUDGET_EXCEEDED`，trap 0 请求。
  5. 成功（OpenAI 兼容 mock）：业务载荷递归白名单 + canary 断言；原始请求体不含 canary；请求头有预期 `Authorization`（且仅在首个已配置端点）；返回合法 JSON → exit 0、`llm_advisory.status="ok"`、`evidence_scope="aggregate_only"`、suggestions 校验 / 上限 / id 连续、`usage` 仅三键；`advisory[]` 与不带 `--llm` 完全一致；`policy.llm_enabled=true`、`llm_status="ok"`。
  6. Ollama 成功：无 Authorization 头、key 可空；仍要求 `--allow-network`；锁定保险箱不影响。
  7. 运行期失败分类：超时（cfg.timeout=1 + sleep）→ `E_LLM_TRANSIENT` / `reason_code="TIMEOUT"` / retryable=true；HTTP 503 / 429 → `E_LLM_TRANSIENT`；HTTP 401 / 400 → `E_LLM_UNAVAILABLE` retryable=false；**HTTP 302 + 双 trap server** → B 端点 0 请求，`E_LLM_UNAVAILABLE` retryable=false；非法 JSON / schema 失败 / >5 条 / 0 条 → `E_LLM_RESPONSE_INVALID` retryable=true；均为 exit 0 + 规则保留 + `llm_advisory.status="fallback"` + warnings 显式，且只请求 1 次。
  8. 泄漏测试：mock 返回 HTTP 500 且响应体 / 异常含 `test-key` 与根路径 → stdout / stderr / `--out` / `llm_advisory` 不出现 `test-key` 与原始响应体；`--redact-paths` 时根路径替换 `<ROOT>`；CLI 边界不把原始 `AIError` 抛到 `cli/app.py` 异常日志；**默认与 `--redact-paths` 下例行 stderr 均不出现 root 绝对路径**（`meta.out` 例外）。
  9. 健康库只读：LLM 前后曲库全部文件（含 `.soniccheck`）与配置目录字节 / mtime 不变（`--out` 除外）。
  10. 损坏库只读相对基线（M-8）：准备两个相同副本，分别运行默认模式与 LLM 模式，比较运行后目录差异集合；LLM 模式不得产生默认模式之外的新增差异（既有 `_heal_corrupt_db` 允许）。
  11. 空库 / 干净库 skip：`NO_DATA`（无库 / rows 为空）与 `NO_RULE_FINDINGS`（有行但过滤后无候选）区分；spy 断言 `core.ai_config.load()` / `dpapi.decrypt()` 未调用；trap 0 请求；`policy.llm_status="skipped"`、`llm_budget_limit=null`。
  12. `capabilities`：`advise` params 含两 flag、exit_codes 含 21、error_codes 含 4 个 LLM 码（29 总数）、`conventions.llm_advise` 写明失败分层语义、`safety` 新键存在且 `llm_never_writes` 注明仅 LLM 层；`version` / `capabilities` 报 `cli_schema_version="1.2"`。
  13. 旧回归：`tests/test_ai_cli_phase2.py`、`tests/test_ai_cli_protocol.py`（按新期望改后）、`tests/test_ai_cli_phase1.py`、`tests/test_ai_cli_phase2b.py`、`tests/test_ai_cli_phase3.py` 全绿。

### Step 3（总验收 + 冻结包 + 状态回填，独立停点）

- 新增 `tests/test_bl006_step3.py`：冻结 `SonicCheckCLI.exe` 对本地 mock 走 `advise --llm --allow-network` 成功 / 预检 21 / 运行期 HTTP 500 + key/路径 canary fallback（可选建议已采纳）/ `capabilities`；默认关闭旧契约；`cli_schema_version 1.2`；版本号仍 3.3.0（发版前）。
- 重打 `dist/SonicCheckCLI`（`C:\Program Files\Python311\python.exe -m PyInstaller --noconfirm --clean SonicCheckCLI.spec`），更新 `tests/test_ai_cli_frozen.py` 期望 `1.2`。
- 全量门禁：`tests/run_all.py` 全绿；`dev/audit_slots_dynamic.py` 60 入口无异常；`test_ai_cli_frozen.py` 全绿。
- 文档只回填实际验收 / 冻结结果与状态：`docs/tasks/BACKLOG.md` / `PLAN` / `docs/handoff/INDEX.md`、`docs/release/release_notes_v3.4.0.md` 草稿（不发布）；核对 Step 2 已改的 `AI_CLI.md` / `PRD` 与实际验收一致（不再把契约修订留到本步）。
- 停点：总验收报告 → 所有者决定是否提交 / 推送（分别授权）；发版 / tag / Release 另批。

## 8. 验收标准（拟加入 PRD §9）

| 编号 | 场景 | 操作 | 验收 |
|---|---|---|---|
| AC-BL006-1 | 默认关闭 + 零读取 | `advise <lib>`（不带新 flag） | spy 断言 `core.ai_config.load()` / `dpapi.decrypt()` 未调用、trap 0 请求；`llm_advisory=null`、`policy.llm_enabled=false`；`advisory[]` / `summary` / `unverified[]` 与旧版数据一致；旧参数错误行为不变 |
| AC-BL006-2 | 授权双闸 | 合法目录 `advise <lib> --llm` / `--allow-network` / 两者；非法目录 + 单 flag | 合法目录单给任一 → exit 2 `E_BAD_ARGS`，`details` 对称（`param/requires/missing`），且 `connect_readonly()` / `core.ai_config.load()` / `dpapi.decrypt()` 均未调用、0 网络；非法目录 → `E_PATH_*`（13）优先；两者同给才进入 LLM 流程；`capabilities` 声明两个 flag |
| AC-BL006-3 | 出站隐私 + 凭据分层 + 禁重定向 | 递归白名单 + canary；mock 捕获业务载荷 / 原始 body / headers；双 trap 302 | 业务载荷与请求体只含聚合计数 + 静态规则目录，无 any canary（路径 / 文件名 / 歌名歌手标签 / 证据 / unverified）；OpenAI 仅请求头有预期 Authorization（仅首个已配置端点）；Ollama 无 Authorization；302 不跟随、B 端点 0 请求；`usage` 已白名单化 |
| AC-BL006-4 | 成功与隔离（严格 schema） | mock 返回合法 / 边界 JSON | exit 0；`llm_advisory.schema="cli.advise.llm/1.0"`、`status="ok"`、`source="llm"`、`evidence_scope="aggregate_only"`、1~5 条 suggestions、`id=llm_001…`、`related_rule_ids` 仅来自出站 `rules[]` 中 `count>0` 的规则；`summary/title/detail/priority/confidence` 类型与截断符合 §5.4；>5 条 / 0 条 / NaN/Infinity 按约定拒绝；`usage` 仅三键或 null；`advisory[]` 与无 LLM 时逐字段一致；不进入 `advisory[]`；不改判定 / 评分 / 文件 |
| AC-BL006-5 | 预检失败 | 未配置 / 禁用 / OpenAI 缺 key / 非法 URL / 适用的保险箱锁（OpenAI）/ 预算超限 | exit 21（`E_LLM_UNAVAILABLE` 或 `E_LLM_BUDGET_EXCEEDED`），`ok:false`、`data:null`、`retryable=false`、`details.reason_code` + `fallback.hint` 齐全；0 网络调用；**Ollama + 锁定保险箱不在此失败集合** |
| AC-BL006-6 | 运行期失败与回退 | mock 超时 / 429 / 503 / 401 / 400 / 302 / 非法 JSON | exit 0、`ok:true`；规则 `advisory[]` 与成功规则模式一致；`llm_advisory.status="fallback"`、`llm_advisory.error.code/reason_code/retryable` 正确（401/302 为 `E_LLM_UNAVAILABLE` false，超时/429/503 为 `E_LLM_TRANSIENT` true，解析失败为 `E_LLM_RESPONSE_INVALID` true）；`warnings` 显式回退；不触发进程 21；只请求 1 次 |
| AC-BL006-7 | 脱敏、日志与凭据 | mock 错误体含 key / 根路径；默认与 `--redact-paths` | stdout / stderr / `--log-file` / `--out` / `llm_advisory` 无 key、无原始响应体；例行日志无 root 绝对路径；`--redact-paths` 时根路径替换 `<ROOT>`，`meta.out` 保留实际路径（唯一例外） |
| AC-BL006-8 | 协议 / 冻结 / 门禁 | `version`、`capabilities`、冻结包、全量测试 | `cli_schema_version="1.2"`；`advise.exit_codes` 含 21；error_codes 含 4 个 LLM 码（29 总数）+ capabilities 新键且写明运行期错误只在 `llm_advisory.error`；全量 `tests/run_all.py` 全绿、动态审计 60 入口、冻结测试通过（Step 3 重打后含 HTTP 500 canary）；`ENGINE_VERSION=1` / `SCHEMA_VERSION=6` 未变 |
| AC-BL006-9 | 只读相对基线 | 健康库；损坏库两个相同副本（默认 vs LLM） | 健康库前后全部文件（含 `.soniccheck`）+ 配置目录字节 / mtime 不变（`--out` 除外）；损坏库 LLM 模式不产生默认模式之外的新增差异；LLM 层不新增任何写入；`capabilities.safety.llm_never_writes` 注明仅 LLM 层 |

## 9. 不变量与红线

- 规则建议的确定性、`rule_id / evidence / source=rule`、排序、ID 连续性与 `summary` 口径不变；LLM 不参与六态判定、评分、去重保留项、写计划；LLM `confidence` 为模型自报未校准，不与规则置信度混用。
- 默认关闭时零配置读取、零凭据解密、零网络；只给 `--llm` 或缺 `--allow-network`（合法目录）时同样零配置 / 零凭据 / 零数据库 / 零网络。非法目录按 `validate_root` 先报 `E_PATH_*`。
- 出站业务载荷只发白名单聚合数据；API Key 不进入提示词 / 请求 JSON / 输出 / 日志；OpenAI 兼容仅按既有协议在 Authorization 头发往已配置端点，Ollama 不发 Authorization；CLI 禁重定向，3xx 不二次出站；`--redact-paths` 只做出站后的输出脱敏，不承担出站隐私。
- 日志不输出 root 绝对路径（`meta.out` 除外）、不记录请求体 / 响应体 / 异常全文 / cfg；CLI 边界必须捕获原始 `AIError`。
- 每次 `advise` 至多 1 次 LLM 调用、不自动重试；预算护栏在发请求前执行；文案不承诺硬费用上限。
- **只读口径 = LLM 层相对既有基线不新增写入**：不写配置 / 凭据 / 曲库 / 计划 / 音频；只沿用既有 `--out` 原子写与既有损坏库自愈（不改）；不隐式 `scan`。
- 不修改 GUI、`core/ai_advisor.py` 既有行为、`core/analyzer.py`、`ENGINE_VERSION`、`SCHEMA_VERSION`、`APP_VERSION`（发版前）；不提交、不推送、不发版（各自单独授权）。

## 10. 风险与回退

| 风险 | 缓解 | 触发回退条件 |
|---|---|---|
| LLM 输出被误当判定 | `llm_advisory` 独立字段 + `source=llm` + `evidence_scope=aggregate_only` + notes；不进入 `advisory[]`；AC-BL006-4 断言 | 出现 UI / 文档把 llm_advisory 当判定的表述 → 修文案 / 停用字段 |
| 出站泄漏曲库信息 / 凭据进请求 JSON | 聚合载荷白名单 + 递归白名单 + canary oracle；不序列化 `advisory[]` / rows；key 只在 OpenAI Authorization 头 | 测试发现 canary 出站或 key 进入提示词 / 请求 JSON / 输出 / 日志 → 阻断 Step 2 验收 |
| 重定向把 Authorization 带到别处 | CLI `allow_redirects=False`；3xx 运行期非重试；双 trap server 验证 B 端点 0 请求 | B 端点收到请求或 3xx 被跟随 → 阻断验收 |
| 便携保险箱误伤 Ollama / 解锁提示错误 | `vault_locked` 仅 OpenAI 且无其他 key 时预检阻断；删除 GUI 解锁后重试 CLI 的暗示；Ollama + 锁定保险箱成功测试 | Ollama 被保险箱阻断或提示误导 → 修预检逻辑 |
| 凭据经错误体 / 异常日志泄漏 | CLI 边界捕获 `AIError`，只用固定文案 + status；泄漏测试含响应体 canary | 任何输出 / 日志 / `--out` 出现 key 或响应体 → 阻断验收 |
| 例行日志泄漏 root | 移除 `advise.py:298-300` 日志中的 root 绝对路径；stderr 断言 | stderr 出现 root → 阻断验收 |
| 超时靠文本误判 | `AIError.kind="timeout"` 按类型 / cause 分类；不匹配文本测试 | 超时被分到 network / 其它 → 修分类 |
| 费用失控 | 单次调用 + `cfg.max_tokens` 预检 + `max_tokens=1200`；固定小载荷；明确不承诺硬上限 | 用户配置极小预算仍被发送 → 修预算门禁 |
| 损坏库自愈使「全文件不变」测试冲突 | 健康库字节不变 + 损坏库双副本相对基线（AC-BL006-9） | 测试仍要求损坏库零写入 → 改验收口径 |
| 默认模式回归 | 默认不读配置、不改规则数据；phase2 旧断言 + golden | 任一旧断言失败 → 回退 Step 2 改动 |
| 兼容性（`AIError` 构造 / 协议版本 / 文档先后） | 关键字可选参数、`chat` 默认 `allow_redirects=True`；协议 1.2；PRD / AI_CLI 在 Step 2 同批改；Step 3 重打冻结 | 旧测试大面积红或文档与实现不一致 → 缩小改动面 / 回退 Step 2 |
| 非回环明文 HTTP 传输凭据 | 本批非目标，后续单独评审限制非回环地址明文 HTTP | — |

## 11. 复审意见落地点（2027-01-01 顾问席 M-1~M-9 已落入 v2）

| 编号 | 顾问席要求 | v2 落点 |
|---|---|---|
| M-1 | 修正凭据传输表述；CLI 阻断重定向；双 trap 验证 | §2.1 / §2.1 非目标；§5.3 三层要求；§5.6 凭据分层 + `allow_redirects=False` + 3xx 运行期非重试；§5.8 表；§7 Step 1/2；AC-BL006-3/6 |
| M-2 | 按 Provider 限定保险箱预检；删除 GUI 解锁后重试 CLI 暗示；补 Ollama + 锁定保险箱测试 | §5.2 步骤 2；§5.6 保险箱段落；§7 Step 2 第 3/6 项；AC-BL006-5/6 |
| M-3 | 结构化超时分类；运行期错误码不触发 exit 21；CLI 边界捕获原始 AIError | §5.5 表 + 进程退出语义 + 结构化超时；§5.6 `AIError` 元数据；§5.9 `capabilities` 语义；§7 Step 1/2 |
| M-4 | `usage` 白名单；`related_rule_ids` 仅出站 `count>0`；严格类型 / 超 5 条 / NaN / Infinity；NO_DATA 与 NO_RULE_FINDINGS 定义 | §5.2 步骤 1；§5.4 解析与校验；AC-BL006-4 |
| M-5 | 双闸与零读取可证伪（spy 断言；对称 details；非法目录优先） | §5.1；§5.2 流程；§7 Step 2 第 1/2/11 项；AC-BL006-1/2 |
| M-6 | 更换出站隐私 oracle；日志闭合（移除 advise root 日志） | §5.3 验收 oracle；§5.6 日志；§5.8 表；§7 Step 2 第 5/8 项；AC-BL006-3/7 |
| M-7 | PRD / AI_CLI 契约修订前移到 Step 2 | §3 Step 2/3 行；§7 Step 2 文件 / Step 3；§5.9；§7 Step 2 文档同批 |
| M-8 | 只读验收改为相对既有基线不新增写入；llm_never_writes 注明范围 | §4 现状提示；§7 Step 2 第 10 项；§5.9 safety；§9；AC-BL006-9 |
| M-9 | 补全 S13；说明复用边界与为何新建 CLI 解析器；test_ai_core 回归锚点 | §4 S13 与现状提示；§7 Step 1 文件 / 回归；§2.2 非目标 |
| 可选建议 | 静态 `suggested_action`；confidence 自报未校准 + `evidence_scope`；冻结包 HTTP 500 canary；非回环明文 HTTP 后续另议 | §5.3 示例；§5.4；§7 Step 3；§2.2 / §10 |

## 12. 执行状态记录

| 时间 | 事件 | 证据 |
|---|---|---|
| 2027-01-01 | Step 0 只读勘察完成，产出任务书 v1 + 复审包 | 任务书 v1 blob `88a95021e853f1adaf13c2c3d0ad62dfc4f4e421`；未改代码、未提交、未推送 |
| 2027-01-01 | 顾问席复审：有条件通过（6 Q 推荐同意；M-1~M-9；仅静态只读，未跑测试） | 复审意见（见 §11 / 复审包 §10）；Step 1 条件放行，Step 2/3 未放行，不授权提交/推送/发版 |
| 2027-01-01 | 按 M-1~M-9 修订为任务书 v2 + 复审包回填；只读回读核验通过（§11 九项落点齐全、复审包 §10 九项齐全、任务书 v2 blob 与复审包引用一致） | 本文件；复审包 §10；未改代码、未提交、未推送 |
| 2027-01-01 | 所有者拍板：Q-F1 / Q-A1 / Q-P1 / Q-E1 / Q-B1 / Q-V1 全部「按推荐」，并明确「放行 Step 1」 | 授权范围仅 Step 1（core 层 + 新测试）；不改 CLI / PRD / 冻结包；不提交 / 推送 / 发版 |
| 2027-01-01 | Step 1 完成：向后兼容改造 `core/ai_client.py`、新增 `core/ai_advise.py` 与 `tests/test_bl006_step1.py`；新测试 109/109 通过，旧回归 `test_ai_provider.py` 37/37、`test_ai_core.py` 57/57、`test_ai_extra.py` 49/49 全绿；另做非入库本地回环 302 验证（A=1 / B=0） | 验收报告 `docs/reviews/ACCEPT_v3.4.0_BL-006_Step1_验收报告.md`；回填前本文件 blob `f96e58612f807aca9356bac941267b93af32ff33`；仅改 core + 新测试；未提交 / 推送 / 发版；待顾问席复核与所有者批准后再进 Step 2 |
| 2027-01-01 | 顾问席复核 Step 1：D1 通过（无返修阻断项）；独立重跑四套件 252/252，独立双回环 302 复测 `kind=http / status=302 / reason=HTTP_302`、A=1 / B=0；6 个文件 blob 与 Git 状态一致；D2 建议放行 Step 2（待所有者确认后生效）；D3 无保留项；D4 要求 Step 2 将真实双 trap 302 入库、默认关闭旧 golden 与旧 CLI 回归通过、Step 3 不放行、不授权提交 / 推送 / 发版 | 反馈单 `docs/reviews/FEEDBACK_v3.4.0_BL-006_Step1_给顾问席决策.md` 已回填；M-5~M-8 仍为 Step 2 不可降级硬门；本次复核未改仓库文件 |
| 2027-01-01 | 所有者确认放行 Step 2（「6 个 Q 全按推荐，放行 Step 1」→「确认放行step2」） | 授权范围仅任务书 §7 Step 2：CLI 双 flag / 错误码 / 协议 1.2 / `advise` 与 `capabilities` 接线、移除例行日志 root 路径、PRD 与 `AI_CLI.md` 契约同批、`tests/test_bl006_step2.py`、旧 CLI / 旧 golden 回归与 M-5~M-8 硬门；Step 3、提交、推送、tag、Release 仍不授权 |
| 2027-01-01 | Step 2 完成：`cli/args.py` / `cli/errors.py` / `cli/protocol.py`（1.2）/ `cli/commands/advise.py` / `cli/commands/capabilities.py`、PRD v1.6（B-05 / EX-11 / AC-P2-3 / AC-BL006-1~9）与 `AI_CLI.md` 契约、`tests/test_ai_cli_protocol.py`（158/158）、`tests/test_bl008_step1.py`（61/61，仅协议版本期望 1.1→1.2 平移）、新增 `tests/test_bl006_step2.py`（118/118）；旧 CLI 回归 phase1 174/174、phase2 87/87、phase2b 86/86、phase3 374/374；Step 1 core 四套件 109/37/57/49 仍全绿；真实双 trap 302 B=0 已入库；M-5~M-8 覆盖并通过 | 验收报告 `docs/reviews/ACCEPT_v3.4.0_BL-006_Step2_验收报告.md`；写前快照 `snapshots/bl006-step2-pre/`；未提交 / 推送 / 发版；停在 Step 2 独立停点待顾问席复核与所有者决定 Step 3 |
| 2027-01-01 | 顾问席复核 Step 2：D1 通过（无阻断 / 无先行返修项；认可 `tests/test_bl008_step1.py` 仅协议期望平移属必要测试同步）；独立重跑 Step 2 套件 118/118、0 失败，七套旧回归均 exit 0；M-5~M-8 独立复核通过；D2 建议放行 Step 3（待所有者确认后生效）；D3 无保留项，冻结包重打 / 冻结 HTTP 500 canary / run_all / 60 入口审计 / 文档回填为 Step 3 硬门；D4 Step 3 仍不授权 git add / commit / push / tag / Release / 发版，联网验证仅本地 mock / 回环 | 复核意见已回填 `docs/reviews/ACCEPT_v3.4.0_BL-006_Step2_验收报告.md` §7；本次复核未改仓库文件，工作树范围与关键文件指纹未变，暂存区为空 |
| 2027-01-01 | 所有者确认放行 Step 3（「确认放行step 3」） | 授权范围仅任务书 §7 Step 3：新增 `test_bl006_step3.py` 验证冻结 CLI 成功 / 预检 21 / HTTP 500 + key & 路径 canary 回退 / capabilities / 默认关闭；重打 `SonicCheckCLI` 冻结包并同步 `test_ai_cli_frozen.py` 协议 1.2；执行全量 `tests/run_all.py`、`dev/audit_slots_dynamic.py` 60 入口与冻结测试；回填 BACKLOG / PLAN / INDEX 与发布说明草稿；核对 PRD / AI_CLI；仍不授权 `git add` / commit / push / tag / Release / 发版 |
| 2027-01-01 | Step 3 完成：新增 `tests/test_bl006_step3.py` 26/26（冻结 exe 本地回环 mock：默认关闭 0 请求、单 flag 拒发、预检 disabled / 预算超限 exit 21 0 请求、mock 成功出站白名单与四通道无泄漏、HTTP 500 + key / 路径 canary 回退 exit 0、无库 NO_DATA skip）；`tests/test_ai_cli_frozen.py` 协议期望 1.1→1.2 后 51/51；`dist/SonicCheckCLI` 重打 113 文件 / 53,799,325 bytes / 51.31 MB（exe 5,736,784 bytes / SHA256 `AFB6E285C9B306DA12DE31A0102E32C49AF06BF0189A85CB38A7ADA1FA0B5EC0`，不带 ffmpeg / ffprobe，`version` 报 3.3.0 / 1.2 / engine 1 / schema 6）；全量 `tests/run_all.py` 67 套件全部通过 exit 0；`dev/audit_slots_dynamic.py` 60 入口无异常 exit 0；PRD v1.6 最终核对一致（零改动），`AI_CLI.md` 回填 Step 3 as-built；BACKLOG / PLAN / `docs/handoff/INDEX.md` 续三十一 / 新建 `docs/release/release_notes_v3.4.0.md` 草稿 / `docs/reviews/ACCEPT_v3.4.0_BL-006_Step3_验收报告.md` 已落 | 写前快照 `snapshots/bl006-step3-pre/`；未提交 / 未推送 / 未发版；停在 Step 3 总验收停点待所有者决定提交 / 推送 / tag / Release / 发版 |
| 2027-01-01 | 所有者「批准执行」并经范围澄清选择**全套发版**：本地发版准备、提交推送、附注 tag `v3.4.0`、GitHub Release、AtomGit 同步 / Release（不推 gitee）。发版准备：`APP_VERSION` / `_FALLBACK_APP_VERSION` 3.3.0→**3.4.0**；README / `使用说明.txt` / 发布说明 / `test_theme_review_fixes.py` / `test_bl006_step3.py` 同步；写前快照 `snapshots/bl006-v3.4.0-release-pre/`；定向测试 `test_theme_review_fixes.py` 54/54、`test_ai_cli_protocol.py` 158/158；PyInstaller 重打 GUI 290 文件 / 469,391,060 bytes（exe 6,270,576 bytes / SHA256 `E820E7B1B344EA49F23C0382CAE2D75F3D215D329FEFA209F846DB261F27FC26`，含 ffmpeg / ffprobe）；发版重打 CLI **113 文件 / 53,799,326 bytes** / 51.31 MB（exe **5,736,785 bytes** / SHA256 `27342E4D0287A3D9D5A4230B9BA770E2C3D99424EECC015A8F67F1D3972DBF3F`，`version` 报 3.4.0 / 1.2 / engine 1 / schema 6）；`tests/run_all.py` 67 套件全绿 exit 0；`dev/audit_slots_dynamic.py` 60 入口无异常 exit 0；发布包 `dist/SonicCheck_v3.4.0_win64.zip` 204,904,453 bytes / SHA256 `A021CEDB43410177FD4133DE3ED2BA88CCD50FCBF1F0360D6EEAB2D9ED08B0A6`（403 文件 / 0 目录，`testzip()` None）；中文 + 空格路径解压冒烟 `version` / `doctor --dir` / `capabilities` / GUI 8 秒存活全通过 | 发版提交 `fa0e8065672f7213f5f1c653140152f6adf44607`（`release(v3.4.0): BL-006 可选 LLM 建议层接入 CLI 并完成发版准备`，30 files changed，5217 insertions(+)，122 deletions(-)）；附注 tag `v3.4.0` 对象 `f6c457f327c396a67e6f2d0ecea475c752f81416` → `fa0e806`；推 origin + GitHub；GitHub Actions `tests` run `53160657643` success、`build` run `53160685697` success；`v3.4.0-ci` 草稿 id `506626736` 保留不发布不删除 |
| 2027-01-01 | 发布完成：GitHub Release id **`506624224`** 已 Publish（`published_at 2027-01-01T15:49:41Z`，Latest / Immutable；asset id **`984506167`**，state uploaded，size 204,904,453 bytes，digest `sha256:a021cedb43410177fd4133de3ed2ba88ccd50fcbf1f0360d6eeab2d9ed08b0a6`；直链 HEAD 200 / Content-Length 204904453 / `application/octet-stream`；页面 200）；AtomGit / gitcode 镜像同步 `main` = `fa0e806`、tag `v3.4.0` 可见；AtomGit Release 沿用已存 `gitcode.com` 凭据创建（HTTP 200，未新建临时令牌）：`release_status=latest`、target `fa0e806`、created_at `2027-01-01 23:48:24`、attach id **`525323`**（type=attach，size 204,904,453 bytes，digest 一致）、直链 HEAD 200 / Content-Length 204904453 / `application/zip`、页面 200 | 回填 `docs/release/release_notes_v3.4.0.md`、本文件头 + §12、`docs/tasks/BACKLOG.md`、`docs/tasks/PLAN_v0.2_后续计划.md`、`docs/design/AI_CLI.md`、`docs/handoff/INDEX.md` 续三十二；PRD v1.6 最终核对一致（零改动）；Gitee 未推；联网验证仅本地 mock / 回环，不代表真实外部 Provider 可用性 |

