# SonicCheck v3.4.0 BL-006 Step 3 总验收报告

- 日期：2027-01-01
- 仓库：`D:\Dev\SoundProject\SonicCheck`
- 基线：`main@e8e9f802b7e185578a0487b28a03a4a53be99b9f`（工作树含 Step 1–3 未提交改动；暂存区为空）
- 授权依据：所有者 2027-01-01「确认放行step 3」；范围仅任务书 `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md` §7 Step 3
- 当前状态：**Step 3 本地总验收完成，停在 Step 3 总验收停点**；未执行 `git add`、commit、push、tag、Release 或发版；`APP_VERSION` 仍 `3.3.0`

## 1. 交付物与关键指纹

| 类别 | 路径 | 变更 | blob（git hash-object） | 说明 |
|---|---|---|---|---|
| Step 3 新增测试 | `tests/test_bl006_step3.py` | 新增 | `0e682ce9b30cb41c4f4c12ef074d051b4bb9e1e4` | 仅测冻结 `SonicCheckCLI.exe`，26 项检查 |
| Step 3 冻结回归同步 | `tests/test_ai_cli_frozen.py` | 修改 1 行 | `208dfc41ce2d78cffae39bbaf19003c355602e34` | 第 174 行协议期望 `1.1`→`1.2` |
| Step 3 构建产物 | `dist/SonicCheckCLI/` | 重打 | 目录 113 文件 / 53,799,325 bytes | `SonicCheckCLI.exe` 5,736,784 bytes，SHA256 `AFB6E285C9B306DA12DE31A0102E32C49AF06BF0189A85CB38A7ADA1FA0B5EC0` |
| 设计契约 | `docs/design/AI_CLI.md` | Step 3 状态回填 | `95476aac35b5d249b1f77c69dd8772b7fa0801ca` | 仅状态 / 冻结 / 验证数字；Step 2 契约正文不改语义 |
| 任务书 | `docs/tasks/TASK_v3.4.0_BL-006_LLM建议层.md` | 头部 + §12 | `b8b275cbba0ecca8c60cd592b0f91cb9128c4671` | 追加放行 Step 3 与 Step 3 完成记录 |
| 总账 | `docs/tasks/BACKLOG.md` | 增量块 + 总览 + BL-006 行 | `e6a98480dc870e7da279437792ac467dd27594e4` | BL-006 改「已闭环 @v3.4.0（本地总验收通过，未提交 / 未推送 / 未发版）」 |
| 后续计划 | `docs/tasks/PLAN_v0.2_后续计划.md` | 头状态 / P3 / §6 | `ce32acd82c07590dbd204c5584da73929df25822` | 记录 Step 1–3 本地总验收与下一步 |
| 交接索引 | `docs/handoff/INDEX.md` | 追加续三十一 | `e53b6d528b928df2e9ffb6c53a9fae6329212af3` | BL-006 Step 1–3 实测与停点 |
| 发布说明草稿 | `docs/release/release_notes_v3.4.0.md` | 新建草稿 | `39b521f347fb26f452ea15538416d720cedcbbbf` | 明确「草稿 · 未发布」，未填下载链接 / 发布包 |
| 本报告 | `docs/reviews/ACCEPT_v3.4.0_BL-006_Step3_验收报告.md` | 新建 | — | 本文件 |

**Step 1 / Step 2 实现与关键测试保持原指纹（Step 3 未改）**：

- `core/ai_client.py` `28dc2bf26d22e4022ef989b40a2cd605d3777487`
- `core/ai_advise.py` `42601499f42527657e141ddce25190adc34fcd64`
- `cli/args.py` `fd956ec09bc77a67e6dcc004cde7b5dd6c06f536`
- `cli/errors.py` `9573febdd6a1e78adc41ad4e4bcff182135bf582`
- `cli/protocol.py` `aeab63eb448f616f171b3e17121eba3e0b621301`
- `cli/commands/advise.py` `e68d8f05c9562a1681f4750fc46cfc4539d9cc976`
- `cli/commands/capabilities.py` `fe723ca43dcbafda99e3683432bebc363fecb4db`
- `tests/test_bl006_step1.py` `1279a1e9598a02e3afe08e96b6d301195a2ca630`
- `tests/test_bl006_step2.py` `9060e4db4c5614eec9a06519a7ddc59c2a3e5e6d`
- `tests/test_ai_cli_protocol.py` `e4256c6863a183a02adb01323713e337848a5c9c`
- `tests/test_bl008_step1.py` `d2567e67a030b820ae268a3beeacd59b6da5c858`
- `docs/tasks/PRD_v3.2.0_AI接入CLI.md`（v1.6）`7da154fa29b4f30bf2b18f7fa56f611d7612300e`（本轮零改动）

写前快照：`C:\Users\Administrator\AppData\Local\DoubaoWork\User Data\Default\.doubaowork\agent_mode\workspace\.sessions\38462998032971522\agents\m_0cwrnfiQ7Z6\snapshots\bl006-step3-pre\`（含 `baseline.txt` 与 7 个改前副本）。

## 2. 实际验证结果

| 检查面 | 实际执行 / 证据 | 结果 |
|---|---|---|
| Step 3 冻结验收 | `tests/test_bl006_step3.py`：26 项检查，全部通过 | **26/26 通过** |
| 冻结旧回归 | `tests/test_ai_cli_frozen.py`（协议期望已同步 1.2）：51 项，全部通过 | **51/51 通过** |
| 全量门禁 | `tests/run_all.py`（Python 3.11）；日志末行 `✓ 全部 67 个测试套件通过`，退出码文件 `EXIT=0` | **67/67 套件通过，exit 0** |
| 动态审计 | `dev/audit_slots_dynamic.py`；日志末行 `✓ 动态巡检通过：60 个用户入口全部无异常` | **60/60 入口无异常，exit 0** |
| 冻结包重打 | `PyInstaller --noconfirm --clean SonicCheckCLI.spec`（Python 3.11.9 / PyInstaller 6.21.0）；`dist/SonicCheckCLI` 113 文件 / 53,799,325 bytes（51.31 MB）；exe 5,736,784 bytes；SHA256 `AFB6E285C9B306DA12DE31A0102E32C49AF06BF0189A85CB38A7ADA1FA0B5EC0`；不含 ffmpeg / ffprobe | **通过** |
| 冻结包版本面 | 隔离配置下执行 `SonicCheckCLI.exe version`：`app_version="3.3.0"`、`engine_version=1`、`schema_version=6`、`cli_schema_version="1.2"` | **通过** |
| 默认关闭旧契约 | 冻结包无 flag：exit 0、`llm_advisory=null`、`policy.llm_enabled=false`、0 请求、无 key | **通过** |
| 双 flag 单给 | 冻结包只给 `--llm` / 只给 `--allow-network` 各一次：exit 2 / `E_BAD_ARGS`，0 请求 | **通过** |
| 预检失败分层 | 冻结包预检 disabled → exit 21 / `E_LLM_UNAVAILABLE` / `LLM_DISABLED` / `data:null` / `retryable=false` / 0 请求；预算超限 → exit 21 / `E_LLM_BUDGET_EXCEEDED` / `BUDGET_EXCEEDED` / `within_limit=false` / 0 请求 | **通过** |
| 冻结成功路径与隐私 | 本地回环 mock + `--log-file` / `--out` / `--redact-paths`：exit 0、`llm_advisory.status="ok"`、2 条 suggestions、confidence 1.2 clamp 1.0、usage 仅三键、规则 advisory 与基线一致、单次 POST `/v1/chat/completions`、Authorization 带 key、出站原始 body 无 8 类 canary、user JSON 键严格白名单、rules 五键、`unverified_count=1`；stdout / stderr / `--out` / `--log-file` 无 key / raw / 根路径，`llm_advisory` 无 canary | **通过** |
| 冻结 HTTP 500 canary 回退 | 响应体植入 key / 根路径 / file / tag / evidence / unverified / raw canary：exit 0、规则结果保留、`llm_advisory.status="fallback"`、error 精确 `{code:"E_LLM_TRANSIENT",reason_code:"HTTP_500",message:"LLM 服务暂时不可用（HTTP 500）",retryable:true}`、warnings 含 `retryable=true` 与 `规则`、四通道无泄漏、`llm_advisory.error` / warnings 无 canary、`--out` 成功 envelope、无 Traceback | **通过** |
| 无库 skip | 冻结包无库：exit 0、`llm_advisory.status="skipped"`、`reason_code="NO_DATA"`、`policy.llm_status="skipped"`、0 请求 | **通过** |
| PRD / AI_CLI 与最终实现一致性 | `PRD_v3.2.0_AI接入CLI.md` v1.6 与 `docs/design/AI_CLI.md` Step 2 契约正文逐项对照：协议 1.2、双 flag 默认 false、4 个 LLM 错误码 / 29 码 / 均 exit 21、预检 21 / 运行期回退 0、出站白名单、禁重定向、日志无 root、capabilities 与 safety 声明一致；PRD 零改动，`AI_CLI.md` 仅回填 Step 3 状态 / 冻结 / 验证数字 | **一致** |
| 范围与 Git 卫生 | 暂存区空；`git diff --check` 无输出；`docs/skill/`、`ui-design-runs/` 仍为未跟踪且未纳入本轮；未修改 `core/analyzer.py`、`ENGINE_VERSION`、`SCHEMA_VERSION`、`APP_VERSION`、GUI、`core/ai_advisor.py` | **通过** |

说明：Step 1 `test_bl006_step1.py` 109/109 与 Step 2 `test_bl006_step2.py` 118/118 已在各自独立停点验收并经顾问席复核；Step 3 未修改其实现 / 测试文件，且两套件均包含在本次全量 67 套件通过范围内。Step 3 新测试 / 冻结回归 / 全量门禁 / 动态审计均为本次实际执行结果。

## 3. 不变量与未覆盖边界

- **不变量**：`APP_VERSION=3.3.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`；`CLI_SCHEMA_VERSION=1.2`；错误码 29 个（4 个 LLM 码退出码均 21）；`advise` 输出 schema `cli.advise/1.0`、LLM 子对象 `cli.advise.llm/1.0`。
- **联网边界**：所有成功 / 失败分类验证仅使用本地回环 mock HTTP，不证明真实外部 Provider 可用性；非回环明文 HTTP 传输凭据仍为后续单独评审项。
- **只读边界**：只读口径为「LLM 层相对既有基线不新增写入」；既有 `--out` 原子写与既有损坏库自愈不在本批修改范围。
- **环境临时文件**：`C:\Users\Administrator\AppData\Local\Temp\sc_bl006_step3_run_all.log`、`...\sc_bl006_step3_run_all.exit`、`...\sc_bl006_step3_audit_dynamic.log` 保留为验收证据；`...\sc_s3_cap_probe\`、`...\sc_s3_ver_cfg\` 等临时目录可后续清理。

## 4. 停点与待所有者决定

1. **本停点**：Step 3 本地总验收完成，未执行任何 Git 写操作或发布动作。
2. **提交 / 推送**（均未授权，须另行逐项批准）：如需提交，仅显式 `git add` 本批 BL-006 相关文件（不包括 `docs/skill/`、`ui-design-runs/`），不使用 `git add -A` / `git add .`；推送目标与镜像同步方式另行确认，不推 gitee。
3. **tag / Release / 发版**（均未授权，另批）：发版前需另行升 `APP_VERSION` / `_FALLBACK_APP_VERSION` 至 `3.4.0`、重打 GUI + CLI 双包、生成并校验 `SonicCheck_v3.4.0_win64.zip`、更新 `README.md` / `使用说明.txt`、将 `release_notes_v3.4.0.md` 从草稿定稿并完成解压冒烟、CI 与镜像同步。
4. **顾问席复核**：本报告可作为只读复核输入；Step 3 之后无下一步实施项（BL-007 另批立项）。

## 5. 结论

**Step 3 总验收通过。** 冻结包重打与实测、HTTP 500 + key / 路径 canary 冻结回退、全量 67 套件、60 入口动态审计、文档回填与 PRD / AI_CLI 一致性核对均已完成；无阻断项。当前停在总验收停点，等待所有者决定提交 / 推送 / tag / Release / 发版。
