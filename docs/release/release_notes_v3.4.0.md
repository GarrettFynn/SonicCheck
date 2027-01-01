# SonicCheck v3.4.0 发布说明（可选 LLM 建议层 / BL-006）

> 状态：**已发布（2027-01-01，v3.4.0）**。`APP_VERSION` / `_FALLBACK_APP_VERSION` 已升至 `3.4.0`；GUI 与 CLI 双包已重打，冻结 CLI 协议 `1.2`；全量 67 套件、60 入口动态审计、冻结测试与中文 + 空格路径解压冒烟均通过。正式发布包：`SonicCheck_v3.4.0_win64.zip`（204,904,453 bytes，SHA256 `A021CEDB43410177FD4133DE3ED2BA88CCD50FCBF1F0360D6EEAB2D9ED08B0A6`）。
>
> 本版主题：**BL-006 可选 LLM 建议层接入 CLI `advise`——默认关闭、双 flag 显式联网授权、规则建议保持确定性主结果**。
> 不变量：`core/analyzer.py` 零改动、判定口径未变（`ENGINE_VERSION=1`）；状态库 schema 未变（`SCHEMA_VERSION=6`）；CLI 命令数仍 18，错误码 26→**29**；`CLI_SCHEMA_VERSION` 由 `1.1` 升为 `1.2`；默认关闭路径旧契约不变；GUI 无新一轮界面改动。

---

## 🧩 变更总览

| 面 | 变更 |
|---|---|
| core · AI 客户端 | `core/ai_client.py` 向后兼容改造：`AIError` 增加可选元数据（`status_code` / `kind` / `reason_code`）；`chat(..., allow_redirects=True)` 默认保持旧行为；新增禁重定向处理器与结构化超时 / HTTP / 响应分类 |
| core · AI 建议 | 新增 Qt-free `core/ai_advise.py`：聚合出站载荷白名单、严格响应解析、`usage` 三键清洗、Provider 预检、预算护栏、单次调用编排、运行期安全回退 |
| CLI · `advise` | 新增 `--llm` 与 `--allow-network` 双 flag（默认均 false）：仅双 flag 同给才启用可选 LLM 建议层；单给任一 → 退出码 2 / `E_BAD_ARGS`；默认关闭零配置读取 / 零凭据解密 / 零网络 |
| CLI · 错误分层 | 新增 `E_LLM_BUDGET_EXCEEDED`、`E_LLM_TRANSIENT`、`E_LLM_RESPONSE_INVALID`，`E_LLM_UNAVAILABLE` 改 `retryable=false`（共 29 码，4 个 LLM 码退出码均 21）；预检 / 预算超限退出 21，运行期失败保留规则结果并退出 0 |
| CLI · 协议 | `CLI_SCHEMA_VERSION` `1.1` → **`1.2`**；`version` / `capabilities` / 所有 envelope 的 `schema_version` 与 `meta.cli_schema_version` 同步 1.2；`advise` 输出 schema 仍 `cli.advise/1.0`，LLM 子对象 `cli.advise.llm/1.0` |
| CLI · 能力与安全声明 | `capabilities.commands[advise]` 声明双 flag 与 `exit_codes=[0,2,13,20,21]`；`conventions.llm_advise` 写明启用条件、出站白名单、禁重定向、失败分层与凭据边界；`safety` 新增 `llm_opt_in_network` / `llm_never_writes` / `llm_never_writes_note` / `llm_no_verdict_effect` |
| 日志与脱敏 | `advise` 例行日志不再输出 root 绝对路径；不记录请求体 / 响应体 / 异常全文 / cfg；`--redact-paths` 下输出统一脱敏（`meta.out` 保留实际路径为既有唯一例外） |
| 测试 | 新增 `tests/test_bl006_step1.py`（109 项）、`tests/test_bl006_step2.py`（118 项）、`tests/test_bl006_step3.py`（26 项，只测冻结 CLI）；`tests/test_ai_cli_frozen.py` 协议期望同步 1.2（51 项）；全量 67 套件 |
| 文档 | `PRD_v3.2.0_AI接入CLI.md` 升 v1.6（B-05 / EX-11 / AC-P2-3 / AC-BL006-1~9）；`docs/design/AI_CLI.md` Step 2 契约与 Step 3 总验收回填；README / `使用说明.txt` / 任务书 / BACKLOG / PLAN / INDEX 同步 |

## 🛠 使用方式与行为

### 1. 默认仍是纯规则建议

- `advise <dir>` 不带 flag 时与旧版一致：`llm_advisory=null`、`policy.llm_enabled=false`、规则 `advisory[]` / `summary` / `unverified[]` 不变；**不读取 AI 配置 / 凭据、不联网**，`--redact-paths` 与旧输出字段保持兼容。
- 只给 `--llm` 或只给 `--allow-network`（合法曲库目录）：退出码 2 / `E_BAD_ARGS`；`error.details` 对称给出缺失参数、`network_sent=false`、`credentials_read=false`，且在连接数据库、读取 AI 配置之前拒绝。非法目录仍先报 `E_PATH_*`（13）。

### 2. 显式双 flag 启用可选 LLM 建议层

```powershell
# 先按既有 AI 设置配置 Provider / API Key（不在本批改动范围内）
python -m cli advise D:\Music --llm --allow-network
python -m cli advise D:\Music --llm --allow-network --redact-paths --out advice.json
```

- 启用后先做失败无关的规则计算，再判定跳过：无库 / 无数据 → `NO_DATA`，有行但规则建议为空 → `NO_RULE_FINDINGS`；两种情况都不读 AI 配置 / 凭据、0 网络，返回 `llm_advisory.status="skipped"`。
- 预检（未配置 / 禁用 / 缺 key / 非法 URL / OpenAI 兼容 + 锁定保险箱）与预算超限（`cfg.max_tokens` 低于本次请求所需）在发请求前拦截：退出码 21，对应 `E_LLM_UNAVAILABLE` / `E_LLM_BUDGET_EXCEEDED`（均 `retryable=false`），0 网络请求。
- 运行期只发起 **1 次** LLM 请求且 `allow_redirects=False`（不自动重试、不跟随 3xx）：
  - 成功：退出码 0，`llm_advisory.status="ok"`，`suggestions` 1~5 条、`source="llm"`、`evidence_scope="aggregate_only"`，不进入规则 `advisory[]`；
  - 超时 / 网络 / 408 / 425 / 429 / 5xx → `E_LLM_TRANSIENT`（`retryable=true`）；解析 / schema / 条数异常 → `E_LLM_RESPONSE_INVALID`（`retryable=true`）；3xx / 401 / 400 / 其他非暂时 4xx → `E_LLM_UNAVAILABLE`（`retryable=false`）。以上运行期失败统一保留规则结果、退出码 0，`llm_advisory.status="fallback"` 并附安全错误对象与 warning（含 `retryable` 与「规则」提示）；不触发进程 21。
- 预检强制 `chat(..., allow_redirects=False)`；每次 `advise` 至多 1 次 LLM 调用；预算护栏不承诺硬费用上限。

### 3. 出站隐私与只读边界

- 出站 user JSON 仅聚合白名单：`kind/schema/scope/rule_summary/rules/unverified_count`；`rule_summary` 为 CLI 当前 `summary`；`rules[]` 只含当前 `policy.rule_ids` 中 `count>0` 的规则目录五项；**不序列化 `advisory[]`、行明细、文件路径、标签、证据**，不依赖 `--redact-paths`。
- 响应严格解析：`suggestions` 数量、id 连续 `llm_001…`、`related_rule_ids` 限定出站规则、`priority` 三值、`confidence` 有限数值并 clamp 0~1、`summary/title/detail` 截断、`usage` 仅三键白名单或整体 `null`。
- API Key 不进入提示词 / 请求 JSON / 输出 / 日志；OpenAI 兼容仅按既有协议在 `Authorization` 头发往已配置端点，Ollama 不发 `Authorization`；CLI 边界捕获原始 `AIError`，未处理异常不逃逸到顶层日志。
- **只读口径 = LLM 层相对既有基线不新增写入**：不写配置 / 凭据 / 曲库 / 计划 / 音频；只沿用既有 `--out` 原子写与既有损坏库自愈（本批不改）；健康库前后全部文件（含 `.soniccheck`）与配置目录字节 / mtime 不变；损坏库双副本对比中 LLM 模式不产生默认模式之外的新增差异。

### 4. 协议与 `capabilities` 变化（CLI 1.2）

- `version` 返回 `cli_schema_version="1.2"`、`app_version="3.4.0"`、`engine_version=1`、`schema_version=6`。
- `capabilities.commands[advise]` 增加 `--llm` / `--allow-network` 声明（默认 false）与退出码 21；`error_codes` 共 29 个（含 4 个 LLM 码，全部退出码 21）。
- `capabilities.conventions.llm_advise` 声明：默认关闭、双 flag、出站白名单、禁重定向、预检 / 预算 exit 21 与运行期 fallback exit 0 的失败分层、`E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID` 只在 `llm_advisory.error`、`E_LLM_UNAVAILABLE` 可在预检顶层或运行期子对象出现、HTTP 401 属运行期、凭据边界、不承诺硬费用上限。
- `capabilities.safety` 新增 `llm_opt_in_network=true`、`llm_never_writes=true`（注：仅 LLM 层不新增写入；既有损坏库自愈不在本批修改）、`llm_no_verdict_effect=true`。

## 📦 下载与发布产物

- GitHub Release：[v3.4.0](https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.4.0)（已 Publish；id `506624224`，`published_at 2027-01-01T15:49:41Z`，Latest / Immutable；asset id `984506167`，state uploaded，size 204,904,453 bytes，digest `sha256:a021cedb43410177fd4133de3ed2ba88ccd50fcbf1f0360d6eeab2d9ed08b0a6` 一致；直链 HEAD HTTP 200 / Content-Length 204904453 / `application/octet-stream`；页面 200）
- GitHub 直链：https://github.com/GarrettFynn/SonicCheck/releases/download/v3.4.0/SonicCheck_v3.4.0_win64.zip
- AtomGit 国内镜像：https://atomgit.com/probe427/SonicCheck/releases （`main` = `fa0e806` 与 tag `v3.4.0` 已同步；Release 已上架 `release_status=latest`、target `fa0e806`，attach id `525323`，type=attach，size 204,904,453 bytes，digest 一致；直链 HEAD HTTP 200 / Content-Length 204904453 / `application/zip`；页面 200）
- AtomGit 直链：https://atomgit.com/probe427/SonicCheck/releases/download/v3.4.0/SonicCheck_v3.4.0_win64.zip
- 发布包：`dist/SonicCheck_v3.4.0_win64.zip` **204,904,453 bytes**，SHA256 `A021CEDB43410177FD4133DE3ED2BA88CCD50FCBF1F0360D6EEAB2D9ED08B0A6`；403 个文件 / 0 目录条目，顶层 `SonicCheck.exe` + `_internal/` + `SonicCheckCLI/`；`zipfile.testzip()` 通过。
- GUI 包：`dist/SonicCheck` 290 文件 / 469,391,060 bytes（447.65 MB），内置 ffmpeg / ffprobe；`SonicCheck.exe` 6,270,576 bytes / SHA256 `E820E7B1B344EA49F23C0382CAE2D75F3D215D329FEFA209F846DB261F27FC26`。
- CLI 包：`dist/SonicCheckCLI` 113 文件 / 53,799,326 bytes（51.31 MB），不带 ffmpeg / ffprobe；`SonicCheckCLI.exe` 5,736,785 bytes / SHA256 `27342E4D0287A3D9D5A4230B9BA770E2C3D99424EECC015A8F67F1D3972DBF3F`；`version` 报 `app_version=3.4.0` / `cli_schema_version=1.2` / `engine_version=1` / `schema_version=6`。

## ⚠ 兼容性提示

- **协议版本升版**：`schema_version` 由 `1.1` 升 `1.2`；对协议版本做精确断言的调用方 / 冻结测试需同步更新。除批准新增字段外，旧 `advise` 默认输出与旧 CLI 命令面语义不变。
- **`E_LLM_UNAVAILABLE` 重试语义调整**：`retryable` 由旧注册值改为 `false`；运行期 3xx + 非暂时 4xx（含 401/400）归入该码，但只在 `llm_advisory.error` 中并伴随进程退出 0（规则回退）。
- **新增错误码**：`E_LLM_BUDGET_EXCEEDED` / `E_LLM_TRANSIENT` / `E_LLM_RESPONSE_INVALID` 均退出码 21、retryable 分别为 `false` / `true` / `true`；错误码总数 26 → 29。
- **联网说明**：本批仅对本地回环 / mock HTTP 做了可用性与失败分类验证，**不证明真实外部 Provider 可用性**；非回环明文 HTTP 传输凭据仍属后续单独评审的限制项。
- **未改面**：GUI 交互界面、`core/ai_advisor.py` 既有 AI 辅助行为、`core/analyzer.py`、`ENGINE_VERSION`、`SCHEMA_VERSION` 均未变。

## ✅ 本地验收与发布记录（2027-01-01）

- **Step 1（core）**：`tests/test_bl006_step1.py` **109/109**，旧回归 `test_ai_provider.py` 37/37、`test_ai_core.py` 57/57、`test_ai_extra.py` 49/49；顾问席只读复核 D1 通过、D3 无保留项、D2 建议放行 Step 2。
- **Step 2（CLI + 契约）**：`tests/test_bl006_step2.py` **118/118**（本地 mock HTTP、真实双 trap 302 A=1 / B=0、零读取 spy、递归白名单 + canary、健康库只读、损坏库双副本相对基线）；旧 CLI 回归 `test_ai_cli_protocol.py` 158/158、`test_ai_cli_phase1.py` 174/174、`test_ai_cli_phase2.py` 87/87、`test_ai_cli_phase2b.py` 86/86、`test_ai_cli_phase3.py` 374/374、`test_bl008_step1.py` 61/61；顾问席独立复核 D1 通过、D3 无保留项、D2 建议放行 Step 3；M-5~M-8 硬门通过。
- **Step 3（总验收）**：`tests/test_bl006_step3.py` **26/26**（仅测冻结 exe：默认关闭 0 请求无 key；单 flag 两次均 exit 2 `E_BAD_ARGS` 0 请求；预检 disabled → exit 21 `E_LLM_UNAVAILABLE` / `LLM_DISABLED` 0 请求；预算超限 → exit 21 `E_LLM_BUDGET_EXCEEDED` / `BUDGET_EXCEEDED` / `within_limit=false` 0 请求；mock 成功 + `--log-file` / `--out` / `--redact-paths` → exit 0、2 条 suggestions、confidence 1.2 clamp 1.0、usage 仅三键、单次 POST、出站原始 body 无 8 类 canary、user JSON 白名单、四通道无 key / raw / 根路径；HTTP 500 + 响应体含 key / 路径 / file / tag / evidence / unverified / raw canary → exit 0、规则结果保留、`llm_advisory.status="fallback"`、error 精确 `E_LLM_TRANSIENT` / `HTTP_500`、四通道无泄漏、无 Traceback；无库 skip → `NO_DATA` / 0 请求）；`tests/test_ai_cli_frozen.py` 协议期望 1.1→1.2 后 **51/51**。
- **发版重打与全量门禁**：`APP_VERSION` / `_FALLBACK_APP_VERSION` 升 `3.4.0`；PyInstaller 重打 GUI + CLI；`tests/run_all.py` **67 个测试套件全部通过** exit 0；`dev/audit_slots_dynamic.py` **60 入口无异常** exit 0；冻结 `test_bl006_step3.py` 26/26、`test_ai_cli_frozen.py` 51/51。
- **解压冒烟（中文 + 空格路径）**：zip 解压到含中文与空格的目录；冻结 CLI `version` exit 0 报 `app_version=3.4.0` / `cli_schema_version=1.2` / `engine_version=1` / `schema_version=6`；`doctor --dir` exit 0、`ffmpeg=ok`、`ffprobe=ok`；`capabilities` exit 0 报 29 错误码 / 18 命令 / `advise` 双 flag 默认 false；GUI `SonicCheck.exe` 8 秒存活。
- **发布记录**：GitHub Release id `506624224` 已 Publish（`published_at 2027-01-01T15:49:41Z`，Latest / Immutable；asset id `984506167`，state uploaded，`SonicCheck_v3.4.0_win64.zip` 204,904,453 bytes / SHA256 一致；直链 HEAD HTTP 200 / Content-Length 204904453 / `application/octet-stream`；页面 200）。AtomGit 国内镜像 `main` = `fa0e806`、tag `v3.4.0` 已同步；Release 已上架（`release_status=latest`，target `fa0e806`，created_at `2027-01-01 23:48:24`，attach id `525323`，type=attach，size 204,904,453 bytes / digest 一致；直链 HEAD HTTP 200 / Content-Length 204904453 / `application/zip`；页面 200）。AtomGit Release 沿用本机已存 `gitcode.com` 凭据创建（HTTP 200），未新建临时令牌。GitHub Actions `tests` run `53160657643` completed / success、`build` run `53160685697` completed / success，自动创建的 `v3.4.0-ci` 草稿 id `506626736` 按惯例保留不发布不删除。

## ⚠️ 已知问题与边界

- **BL-007**：MCP 适配层未做；`connect_readonly` 遇坏库自愈（写 `.soniccheck`）的非严格只读边界仍在（BL-007 前须修）。
- **真实外部 Provider**：本批联网验证仅使用本地 mock / 回环端点，不能外推为真实外部 Provider 可用性证明；非回环明文 HTTP 传输凭据属后续单独评审项。
- **费用上限**：预算护栏只做单次调用前的 `max_tokens` / 固定小载荷检查，不承诺硬费用上限。
- **`llm_advisory` 语义边界**：LLM 建议不参与判定 / 评分 / 去重 / 写计划；`confidence` 为模型自报未校准数值，仅 clamp 到 0~1，不与规则置信度混用；`evidence_scope="aggregate_only"`。
- `docs/skill/`、`ui-design-runs/` 不入库；Gitee 继续弃用，不推送也不发布；CI `v3.4.0-ci` 草稿按惯例保留，不发布不删除。

## 📚 相关文档

- 任务书：[TASK_v3.4.0_BL-006_LLM建议层.md](../tasks/TASK_v3.4.0_BL-006_LLM建议层.md)
- 设计契约：[AI_CLI.md](../design/AI_CLI.md)（BL-006 可选 LLM 建议层 Step 2 as-built + §6 Step 3 总验收；已随 v3.4.0 发布）
- 需求与登记：[PRD_v3.2.0_AI接入CLI.md](../tasks/PRD_v3.2.0_AI接入CLI.md)（v1.6，B-05 / EX-11 / AC-BL006-1~9）、[PLAN_v0.2_后续计划.md](../tasks/PLAN_v0.2_后续计划.md)、[BACKLOG.md](../tasks/BACKLOG.md)（BL-006）、[INDEX.md](../handoff/INDEX.md)（续三十一 / 续三十二）
- 验收报告：[ACCEPT_v3.4.0_BL-006_Step1_验收报告.md](../reviews/ACCEPT_v3.4.0_BL-006_Step1_验收报告.md)、[ACCEPT_v3.4.0_BL-006_Step2_验收报告.md](../reviews/ACCEPT_v3.4.0_BL-006_Step2_验收报告.md)、[ACCEPT_v3.4.0_BL-006_Step3_验收报告.md](../reviews/ACCEPT_v3.4.0_BL-006_Step3_验收报告.md)
- 上一已发布版本：[release_notes_v3.3.0.md](release_notes_v3.3.0.md)
