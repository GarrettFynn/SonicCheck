# 任务书：批 10（v3.0.0）—— 工作台版：可信、可携带的本地整理工作台

> 状态：**已发布（2026-12-22，v3.0-0～v3.0-6 完成并推送，tag `v3.0.0` → `9c09480`；GitHub Release id `492893033` 已发布；AtomGit 国内镜像 Release/附件已上架）**｜规模：**XL（v3.0-0 ～ v3.0-6）**
> 基线：main @ `b43e96a`（v2.6.0 已发布；`APP_VERSION=2.6.0`、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`）
> 收尾目标：`APP_VERSION=3.0.0`、`SCHEMA_VERSION=6`（不新增业务表）、`ENGINE_VERSION=1`
> 依赖文档：[ROADMAP_v2.4-v3.0.md](ROADMAP_v2.4-v3.0.md) §4、[DECISIONS_v2.4-v3.0.md](DECISIONS_v2.4-v3.0.md) D-13～D-18、[设计审查报告](../reviews/v2.4-v3.0-design-review.md)
> 开工依据：用户 2026-12-22「**按推荐 A 拍板 D-13～D-18，开始 v3.0-0**」，即 D-13～D-18 全部按推荐项 A 执行（项目记忆 DEC-025）。

## 一、决策登记与开工门禁

| 编号 | 决策问题 | 拍板结果（2026-12-22，均按 A） |
|---|---|---|
| D-13 | 便携凭据加密方案 | **按 A 执行**：口令 + `hashlib.scrypt` + AES-256-GCM（`cryptography` 的 `AESGCM`）；仅 `core/portable_vault.py` 的 encrypt/decrypt 内部惰性导入；未安装加密组件时禁用保险箱并退回换机重填，绝不退化为明文；`credential_vault.json` 加入 `_PORTABLE_FILES` 且目标已存在不覆盖 |
| D-14 | AI Provider 支持范围 | **按 A 执行**：保持 OpenAI 兼容为主 + Ollama 本地预设；`config_version=2`，新增 `provider_type`、`capabilities.vision`；provider-aware `ready`/鉴权（Ollama 空 key 可用且不带 `Authorization`）；确认框统一附发送预览 |
| D-15 | 跨库/语义查询可给模型发送什么数据 | **按 A 执行**：只发送查询句 + 字段说明与输出 schema；过滤在本地对只读 DB 执行；其他 AI 能力仍按既有边界（指标行/统计摘要/频谱 PNG），发送预览如实披露「含文件名/标签/频谱 PNG N 张」，不虚假承诺匿名化 |
| D-16 | v3.0「工作台」改造范围 | **按 A 执行**：新增非模态 `WorkbenchWindow`，复用现有控制器/对话框；主窗口/结果表/扫描链不动；`MainWindow` 新增 `folder_changed = pyqtSignal(str)`，`set_folder` 生效后 emit，`showEvent` 主动刷新兜底；旧 `CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 保留为兼容入口或薄包装 |
| D-17 | 是否建立本地跨库索引缓存 | **按 A 执行**：不建中央索引；按需只读打开各库 `library.db`，worker 线程 + 每库行数/耗时上限 + 取消检查；结果上限 200 组 / 500 命中并明示截断；新增 `dev/bench_cross.py`（3 库 × 10k tracks，记录耗时与内存峰值，不设 CI 硬阈值） |
| D-18 | Gitee 发行版/远端同步策略 | **按 A 执行**：继续暂缓；结合 DEC-020 现行执行口径为 **Gitee 弃用**（不推 Gitee、不发 Gitee 发行版），国内镜像继续走 AtomGit |

**开工门禁**：D-13～D-18 已回填 DECISIONS 与 `docs/project-memory/product/decisions.md`（DEC-025）；cryptography 许可证/打包体积评审完成（见 §七）；开工。

## 二、目标与范围

v3.0.0 让 SonicCheck 成为「可信、可携带的本地整理工作台」：

1. **统一工作台**：一个非模态窗口承载多库总览、跨库查歌、跨库查重、整理记录四个只读面板，右侧提供待处理/AI 建议摘要与直达按钮；减少模态对话框来回切换，主窗口结果表/扫描链不变。
2. **便携凭据可携带**：开启便携模式后，可选口令为 AI API Key 加密（跨机器 U 盘可用）；新机器输入口令解密，明文不落盘；不设口令仍走 v2.4 换机重填引导。
3. **AI Provider 能力化**：OpenAI 兼容为主 + Ollama 本地预设；显式 `capabilities.vision`；所有 AI 确认框展示「将发送什么」的类别/数量/估算 token；AI 不可用不影响任何本地功能。
4. **性能与可访问性**：跨库查询/查重有进度与取消；3 库 × 10k 首合成夹具在开发机**参考目标**：查询 ≤5s、查重 ≤10s（不含全量声纹/全量 hash，以 `dev/bench_cross.py` 实测基线为准，不作为无条件承诺）；新增窗口键盘可操作、对比度满足可读性。

**明确不做**：云同步、多用户、账号体系、跨平台（Windows 语义不变：DPAPI/路径/`os.startfile`）；AI 自动执行文件动作/自动整理/删除；发送音频/PCM/密钥给模型；重写判定引擎/主窗口结果表/扫描链；合并多库 `library.db`；多步整理任务单/自动化流水线（另立版本）；不把 v2.5/v2.6 未完成的特性提前承诺进 v3.0（D-09 按需核实 hash/声纹仍留后续小批）。

## 三、硬红线

1. `core/analyzer.py` 零改动；`ENGINE_VERSION=1`；`SCHEMA_VERSION=6`，不新增 `library.db` 业务表；`tracks`/`journal`/`decision_log` 表结构不变。
2. `core/` 保持 Qt-free；所有 SQL 只写在 `core/library_db.py`；面板只调用控制器/服务接口，不直接写文件/写库。
3. `cryptography` 只在 `core/portable_vault.py` 的 encrypt/decrypt 函数内部惰性导入；模块 import 与未安装环境必须可用；未安装/不可用时禁用保险箱并提示「未安装加密组件，改用换机重填」，**绝不退化为明文**；`core/ai_config.py` 不导入 `cryptography`、不导入 Qt、不弹框。
4. `hashlib.scrypt` 参数按 D-13：`n=32768, r=8, p=1, dklen=32`，**必须显式传 `maxmem`（至少 64 MiB）**——Python 3.11/OpenSSL 默认 32 MiB 上限会被 `128*n*r=33,554,432` 触发 `ValueError: memory limit exceeded`；scrypt 不可用（`ValueError`/`AttributeError`）时禁用保险箱并提示，不降级。
5. 凭据安全：`credential_vault.json` 不存口令、不存派生密钥、不存明文 key；解锁后的 key 仅在控制器本次会话内存持有，不落盘、不写日志、不打印包含 key 的异常栈；退出/锁定清空。
6. AI 安全：不发送音频/PCM/密钥；发送预览不得序列化 `cfg`/`Authorization` 头、预览文本不得含 key；新增 AI 入口/Provider 预设巡检时必须 monkeypatch 屏蔽真实请求；AI 仍不执行任何文件动作。
7. 工作台保留旧入口：`CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 入口仍可用；`MainWindow.set_folder` 既有清空/关闭库行为不变，只新增 `folder_changed` 通知；关闭工作台不影响主窗口。
8. 每批独立 commit、独立可回退；批末相关测试绿；**不推送 / 不打 tag / 不发版**（发版须用户另行批准）。

## 四、分步实施

| 批次 | 内容 | 交付物 |
|---|---|---|
| v3.0-0 | 任务书与 D-13～D-18 拍板登记；cryptography 许可证/打包体积评审（本文件 + DEC-025 + DECISIONS/ROADMAP） | 文档 commit |
| v3.0-1 | 只读面板抽离（health / cross search / cross dup / receipts widget 化）+ 回归测试；旧对话框保留为兼容入口/薄包装 | 独立 commit |
| v3.0-2 | `MainWindow.folder_changed` 信号 + `WorkbenchWindow` 壳 + 顶栏入口 + 控制器接线 + 巡检/静态 slot 登记 + UI 测试 | 独立 commit |
| v3.0-3 | 便携凭据保险箱 core（惰性 cryptography）+ `_PORTABLE_FILES` 加入 vault + `ai_config.key_status`/控制器解锁/会话内存 key + 设置同步 + 测试；`requirements.txt`/`requirements-freeze.txt` 记录依赖 | 独立 commit |
| v3.0-4 | AI Provider 能力字段/预设/`is_ready`/鉴权/`describe_payload` + `SettingsDialog` 扩展 + 确认框发送预览 + 测试 | 独立 commit |
| v3.0-5 | `dev/bench_cross.py` 基准与跨库查询/查重的进度/取消/上限打磨；文档与 UI 文案一致性 | 独立 commit |
| v3.0-6 | 收尾：版本号、设计文档新增 `WORKBENCH.md`/`PORTABLE_VAULT.md`、发布说明、全量门禁、记忆回写 | 收尾 commit |

> 拆分预案（非当前决定）：若 v3.0-3 发现 cryptography 打包/体量异常或单版本承压，可经用户另行拍板把凭据保险箱拆为 v3.1（至少独立 commit 可 revert），其余批次照常；当前按 D-13 A 作为 v3.0.0 完整范围推进。

## 五、关键设计约束

### 5.1 工作台壳（D-16）

- 新窗口 `widgets/workbench_window.py`（非模态 `QMainWindow` 或 `QDialog`，通过顶栏「工作台」打开；已打开则激活已有窗口，不重复创建）。
- 布局：
  - 左侧：曲库列表/健康摘要（复用 v2.4 健康卡数据与下钻动作）；
  - 中间：标签页 `总览` / `跨库查歌` / `跨库查重` / `整理记录`（对应 v2.3/v2.4/v2.5/v2.6 能力；面板拆分自既有对话框，控制器服务复用，不复制业务逻辑）；
  - 右侧（可折叠）：`待处理`/`AI 建议` 摘要与直达按钮（仍打开既有 `MarksDialog`/`SuggestionReviewDialog`，不重写其交互）。
- 信号：`MainWindow.folder_changed = pyqtSignal(str)`；在 `set_folder` 真正切换完成后 emit（保留既有清空/关闭库行为）；工作台连接该信号刷新，并在 `showEvent` 主动刷新一次兜底，避免漏信号。
- 面板一致性：同一数据在独立对话框与工作台显示一致；面板只读，不直接写文件/写库；切换曲库仍由 `MainWindow.set_folder` 控制。
- 先做 v3.0-1 只读面板抽离，再做 v3.0-2 壳与接线；新菜单/入口登记 `dev/audit_slots_dynamic.py` 与 `tests/test_slot_refs.py`。
- 旧 `CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 保留为兼容入口/薄包装，关闭工作台不影响主窗口；所有新增窗口键盘可操作。

### 5.2 便携凭据保险箱（D-13）

- 目标文件：`<active_config_dir>/credential_vault.json`（便携模式下即 `<曲库根>/.soniccheck/config/credential_vault.json`）；`ai_config.json` 结构与 DPAPI 行为保持兼容。
- **便携文件清单**：`core/user_paths.py` 的 `_PORTABLE_FILES` 加入 `"credential_vault.json"`；源不存在时跳过不报错；目标已存在时沿用 `enable_portable` 的「不覆盖」语义并在 UI 提示先确认/手动处理；`disable_portable` 仍只删本机指针，保留 U 盘 vault。
- `core/portable_vault.py`（Qt-free）封装 `vault_status / encrypt_key / decrypt_key / change_password`（及可用 `crypto_available` 内部辅助）；建议 JSON 结构（字段名以实现与测试锁定为准）：

```json
{
  "version": 1,
  "kdf": "scrypt",
  "kdf_params": {"n": 32768, "r": 8, "p": 1, "dklen": 32, "salt": "<base64 16B>"},
  "cipher": "aes-256-gcm",
  "aad": "soniccheck-vault-v1",
  "nonce": "<base64 12B>",
  "ciphertext": "<base64 AESGCM 密文+16B tag>"
}
```

- KDF：`hashlib.scrypt(password.encode("utf-8"), salt=salt16, n=32768, r=8, p=1, dklen=32, maxmem=64*1024*1024)`；随机 16B salt。
- 加密：`from cryptography.hazmat.primitives.ciphers.aead import AESGCM`；`AESGCM(key).encrypt(nonce12, key_utf8, AAD)`；随机 12B nonce；AAD 固定 `"soniccheck-vault-v1"`；密文含 tag 整体 base64 存入 `ciphertext`（或按标签拆分存储，测试锁定同一格式）。每次写/改口令使用新 salt + 新 nonce。
- 文件不存口令、不存派生密钥、不存明文 key；口令只用于解出内存中的 API key；进程退出丢弃。
- 流程：
  1. 便携模式 + 用户启用「用口令保护 AI 凭据」：输入口令两次 → 派生密钥 → 加密当前内存中的 API key → 写 `credential_vault.json`（保留本机 DPAPI 字段用于本机无口令启动）。
  2. 启动加载配置：`core/ai_config.load()` 保持纯读——不弹任何 UI、不读口令、不导入 `cryptography`；只读 `ai_config.json` + 尝试 DPAPI 解密。`core/ai_config.key_status(path_or_cfg)` 返回 `ok / missing / undecryptable / vault_locked / no_portable`（先检查原始 `api_key_encrypted` 是否以 `dpapi:` 开头；`dpapi.decrypt` 对非 `dpapi:` 字符串原样返回，不能把明文旧字段误判为解密失败）；有 vault 且 DPAPI 无可用 key 时返回 `vault_locked`。口令解锁提示放控制器：非阻塞提示「AI 凭据已锁定，解锁后可用」+ 按钮打开口令输入小对话框；解锁成功后在本次会话内存持有 key（或派生密钥），不落盘、不写日志。
  3. 口令错误可重试 3 次或取消；不记录口令/密钥/明文；失败按「未配置 AI」降级，其他功能照常。
  4. 保存新 key 且 vault 已启用：必须用会话口令（或重新输入口令）重加密 vault；没有口令时要求用户二选一（输入口令更新保险箱 / 明确确认关闭保险箱），不得留下过期 vault 导致下次解出旧 key。只有用户勾选「在本机记住」才写/刷新 DPAPI 密文字段。
  5. 关闭便携模式：只删本机指针，保留 U 盘配置与 vault（与现有语义一致）。
- 依赖与降级：`cryptography` 仅在 `core/portable_vault.py` encrypt/decrypt 内部惰性导入；未安装/导入失败时保险箱按钮禁用并说明「未安装加密组件，改用换机重填」；`requirements.txt` 增加 `cryptography>=42.0.0`（实测 51.0.1；实际解析版本写入 `requirements-freeze.txt`）；`SonicCheck.spec` 打包验证包含 `cryptography`/`cffi`。
- 威胁边界（写入设计文档/发行说明）：防 U 盘配置文件被随手读取；不防恶意软件/键盘记录/弱口令；忘记口令无法恢复（只能重填 API key 或重新设置）。

### 5.3 AI Provider 能力与发送预览（D-14/D-15）

- `core/ai_config.py`：配置升到 `config_version = 2`（读旧无版本文件自动按 v1 处理，缺省 `provider_type="openai_compatible"`, `capabilities={"vision": True}`）；字段：
  - `provider_type`: `"openai_compatible"` | `"ollama"`（预设 `http://127.0.0.1:11434/v1`，可不填 key）；
  - `capabilities.vision`: bool（用于 `verdict_image` 入口提前禁用/提示；不支持时置灰并 tooltip 说明，仍允许手动切回支持视觉的 provider）；
  - `config_version` 保存回写；旧版 v2.3.0 读新配置时忽略未知字段（向后兼容，测试锁定）。
- **Provider-aware `ready` 与鉴权**：
  - `AIConfig.ready` / `core.ai_providers.is_ready(cfg)`：`openai_compatible` 需要 `enabled and base_url and api_key`；`ollama` 需要 `enabled and base_url`（key 可空）。
  - `core/ai_client.chat` 仅在 `api_key` 非空时附加 `Authorization: Bearer …`；`openai_compatible` 空 key 在请求前报 `AIError("请先填写 API Key")`；`ollama` 空 key 正常 POST `{base_url}/chat/completions`。
  - 远端 `base_url` 仍只允许 http/https；Ollama 默认本机地址；不在日志中打印请求头。
- `core/ai_client.py` 保持 `chat(cfg, messages, ...)` 与 `AIError` 语义不变；`core/ai_providers.py` 提供 `profile_from_config(cfg)`、`supports_vision(cfg)`、`is_ready(cfg)`。
- **设置面板**：`widgets/settings_dialog.py` 增加 Provider 下拉（OpenAI 兼容 / Ollama 预设）、模型、Base URL、API Key（留空不改）、测试连接、视觉能力勾选；`provider_type=ollama` 时 key 标「可选」，切换 provider 不自动清空已有 key；控制器保存时按 5.2 规则同步/关闭保险箱。
- **发送预览**：`core/ai_budget.py` 新增 `describe_payload(messages) -> dict`（文本条数、图片数、估算 token、是否含文件名/标签）与 `describe_payload_text(...)`；所有 AI 确认框统一附上：
  - 例：`将发送：查询句 1 条 + 字段说明（不含曲目数据）；约 180 token。不会发送：音频文件、本机绝对路径、API Key。`
  - 现有指标行含有文件名/标签，确认框如实写「指标行 N 条（含文件名、歌名/歌手标签与声学指标）」，不虚假承诺匿名化。
  - 多模态请求如实写「频谱 PNG N 张」；`describe_payload` 不得序列化 `cfg`/`Authorization` 头，测试断言预览文本不含 key。
- `ai_advisor` 调用形状保持不变，但入口/控制器必须先判断 `is_ready(cfg)`；新增入口/Provider 预设都要在巡检 monkeypatch 真实请求。

### 5.4 性能与稳定性（D-17）

- 无中央跨库索引：跨库查询/查重按需只读打开各库状态库；读操作在 worker 线程，主线程更新 UI；为每库设置行数/耗时上限与取消检查；结果上限（200 组 / 500 命中）并明确提示截断。
- 不新增 `library.db` 表（仍 schema 6）；不把查询结果缓存到本地磁盘（只保留 AI filters 缓存）。
- `dev/bench_cross.py` 生成 3 个合成 `library.db`（各 10k tracks，metrics 合理简化），记录「跨库 NL 查询」「跨库查重（默认不含全量声纹）」「启用声纹缓存但受 `CROSS_FP_MAX` 限制」的本机耗时与内存峰值；不设硬性 CI 时间阈值，结果写基准报告并在回归时对比。不达标时优先调上限/分块/跳过声纹并明示，不以牺牲正确性换时间。
- 新增入口/信号/便携文件清单变更均纳入不变量检查：`MainWindow.folder_changed` 存在且 emit；`user_paths._PORTABLE_FILES` 含 `credential_vault.json`；`core/ai_config.load()` 不 import Qt、不弹框。

## 六、验收标准

1. `python tests/run_all.py` 全绿；`python dev/audit_slots_dynamic.py` 无异常；`python tests/test_slot_refs.py` 通过；`dev/bench_cross.py` 有可复现输出。
2. `tests/test_workbench_ui.py`（或并入 UI 套件）：工作台打开/复用、`MainWindow.set_folder` 触发 `folder_changed` 后刷新、`showEvent` 刷新兜底、面板数据与独立对话框一致、不重复创建窗口、关闭不影响主窗口；原 `CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 入口仍可用；新入口已登记巡检。
3. `tests/test_portable_vault.py`：scrypt+AES-GCM 往返；错误口令失败；JSON 不含明文 key/口令；未安装 cryptography（模拟导入失败）时保险箱禁用、不写 vault、不落明文；旧 `ai_config.json` 无字段可加载；`enable_portable` 会复制 `credential_vault.json` 且不覆盖已有目标、无 vault 时不报错；`ai_config.load()` 无 Qt 导入/不弹框；`key_status` 对非 `dpapi:` 原始字段、DPAPI 失败、`vault_locked` 判定正确；控制器解锁后仅在内存持有 key、不写日志；保存新 key 时 vault 同步更新或明确关闭；关闭便携语义不变。
4. `tests/test_ai_provider.py`：旧配置默认兼容；`provider_type=ollama` 时 `ready` 不要求 key、`chat` 不带 `Authorization` 且仍 POST `/chat/completions`，OpenAI 兼容空 key 被拒绝；provider/vision 设置字段保存与回读；vision=false 时多模态入口行为；`describe_payload` 对文本/多模态消息计数正确且预览文本不泄露 key；旧版读取新配置不崩溃。
5. 不变量核对：`core/analyzer.py` 零改动；`SCHEMA_VERSION=6`；所有文件操作仍走既有预览/确认/journal；AI 仍不执行文件动作；`core/` 无 Qt、无新弹窗；`core/user_paths._PORTABLE_FILES` 含 vault；`MainWindow.folder_changed` 已接线；`dev/bench_cross.py` 生成可复现报告（含跳过声纹的 `fp_skipped_reason` 场景）。
6. 全量门禁与打包：按 §5.3 收尾纪律执行 `pip freeze > requirements-freeze.txt`（依赖变化时）、PyInstaller 打包与启动冒烟；打包产物必须确认包含 `cryptography`（且 `cffi` 可用），保险箱在打包版可用，卸载/缺依赖时禁用提示而非崩溃。

## 七、v3.0-0 依赖评审：cryptography（2026-12-22 实测）

**结论：D-13 方案 A 可执行，批准引入 `cryptography` 作为运行依赖；保留惰性导入与无依赖降级路径。**

| 项目 | 实测/结论 |
|---|---|
| 运行环境 | Windows 10.0.26300，Python 3.11.9，PyInstaller 6.21.0（hooks-contrib 2026.6） |
| 实测版本 | 当前开发机已安装 `cryptography 51.0.1`（依赖 `cffi>=2.0.0`；当前 cffi 2.1.1 / pycparser 3.12 已存在） |
| 许可证 | `cryptography` 元数据 `License-Expression: Apache-2.0 OR BSD-3-Clause`（wheel 内含 LICENSE / LICENSE.APACHE / LICENSE.BSD）；`cffi` 为 `MIT-0`；`pycparser` 为 `BSD-3-Clause`。均宽松许可、无 copyleft，符合随应用分发；保留 dist-info 许可证文件 |
| 下载包 | `cryptography-51.0.1-cp311-abi3-win_amd64.whl` = **3,968,981 bytes（3.79 MiB）** |
| 安装占用 | `cryptography` 200 文件 **11,467,900 bytes**，其中 `_rust.pyd` 10,275,328 bytes；`cffi` 53 文件 1,147,631 bytes；`pycparser` 21 文件 571,076 bytes |
| PyInstaller 增量 | 用同环境最小 onedir 夹具对比（crypto 版只新增 `AESGCM` 导入）：文件数 55→67，总大小 18,340,571→29,008,653 bytes；**扣除 exe 自身差异后新增 10,605,985 bytes（10.11 MiB，未压缩）**；新增文件为 `cryptography\\hazmat\\bindings\\_rust.pyd`、`_cffi_backend.cp311-win_amd64.pyd`、cryptography dist-info 许可证/SBOM 等。相对 v2.6.0 的 170.6 MB zip 属可接受增量，最终以 v3.0-3 打包实测为准 |
| scrypt 实测 | Python 3.11/OpenSSL 下 `hashlib.scrypt(n=32768, r=8, p=1, dklen=32)` **不传 `maxmem` 会抛 `ValueError: memory limit exceeded`**（默认上限 32 MiB，而 `128*n*r=33,554,432`）；显式 `maxmem=64*1024*1024` 实测通过，派生 32B 用时约 83 ms（当前开发机）。**实现必须传 `maxmem=64*1024*1024`**；运行环境不支持 scrypt 时禁用保险箱并提示，不降级 |
| 依赖策略 | `requirements.txt` 增加 `cryptography>=42.0.0`（实测 51.0.1）；`requirements-freeze.txt` 记录实际解析版本与 cffi/pycparser；`SonicCheck.spec` 打包前确认 PyInstaller 自动收集 cryptography/cffi（必要时显式 hiddenimports，并保留惰性导入）；未安装时 `core/portable_vault.py` 可正常 import，保险箱按钮禁用并提示 |

## 八、风险与回退

- **工作台 UI 重构回归**：先抽只读面板再加壳，新增 `folder_changed` 信号但不改变 `set_folder` 既有行为；保留旧对话框入口；每步 UI 冒烟；失败回退到 v2.6 形态不影响数据。
- **加密实现风险**：不自造密码学；只用已审计库原语（scrypt + AES-GCM）；`cryptography` 惰性导入且不强制安装；口令丢失不可恢复要明确告知；不把 key 写日志/崩溃日志（检查异常栈不含 key）；控制器会话内存 key 不落盘、不随工作台/日志导出；`maxmem` 显式设置测试锁定。
- **便携 vault 复制与覆盖**：`_PORTABLE_FILES` 必须包含 `credential_vault.json`；`enable_portable` 目标已有 vault 不覆盖，UI 说明；保存新 key 时同步重加密或明确关闭保险箱，防止陈旧密文。
- **Provider 配置兼容**：旧 `ai_config.json` 必须可直接加载；新字段写入不破坏旧版读取；关闭 AI 时全部功能离线可用；Ollama 空 key 只在 `provider_type=ollama` 放行，OpenAI 兼容仍强制 key。
- **范围过大**：v3.0 只做「工作台壳 + 凭据 + provider/发送预览 + 性能」四块；若单版本承压，可按 §四拆分预案经用户拍板把保险箱独立为 v3.1 或至少独立 commit 可 revert。
- **回退**：开发上按 commit 回退；vault 文件与 UI 回退不影响 `library.db`；已写入的 `credential_vault.json` 在旧版中会被忽略（旧版只读 `ai_config.json`），不会破坏旧配置。

## 九、落地记录

| 批次 | 提交 | 落地与验证 |
|---|---|---|
| v3.0-0 | 本提交 | 新建本任务书；DECISIONS D-13～D-18 按推荐 A 拍板（DEC-025）；ROADMAP / handoff / INDEX / project-memory 登记；cryptography 51.0.1 许可证（Apache-2.0 OR BSD-3-Clause）+ PyInstaller 增量 10.11 MiB 实测，记录 scrypt `maxmem=64MiB` 必需的实现约束 |
| v3.0-1 | 本提交 | 新增 `widgets/health_panel.py` / `cross_search_panel.py` / `cross_dup_panel.py` / `receipt_panel.py` 四个纯视图面板；`CockpitDialog` / `CrossDupDialog` / `ReceiptCenterDialog` 改为薄包装并保留旧信号/属性/入口；新增 `tests/test_readonly_panels.py` 28/28；门禁 34 套件全绿、动态巡检 57 入口无异常、槽链静态审计通过；`core/analyzer.py` 零改动、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1` |
| v3.0-2 | 本提交 | 新增非模态 `widgets/workbench_window.py`（`WorkbenchWindow`：顶栏刷新/侧栏折叠、`QSplitter` 左健康卡 + 中四标签页 + 右可折叠快捷入口、`showEvent` 兜底刷新、`closeEvent` 发 `closed`）；`MainWindow` 新增 `folder_changed = pyqtSignal(str)`、顶栏「工作台」按钮与 `on_workbench()`、关闭时联动关闭工作台；`app_controllers.py` 新增 `on_workbench` / `_workbench_*` 接线并抽取跨库查歌/查重/回执导出撤销共享 helper，复用既有 `MarksDialog`/`SuggestionReviewDialog`；`core/library_db.py` 新增只读 `count_ai_cache(kind)`（schema 不变，SQL 仍集中 core）；`tests/test_slot_refs.py` 与 `dev/audit_slots_dynamic.py` 登记新窗口/入口；新增 `tests/test_workbench_ui.py` 31/31；全量门禁 35 套件全绿、动态巡检 58 入口无异常、槽链静态审计 30 类 341 方法通过；`core/analyzer.py` 零改动、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`、`APP_VERSION=2.6.0`（收尾才升 3.0.0） |
| v3.0-3 | 本提交 | 新增 `core/portable_vault.py`（惰性导入 `cryptography` AES-256-GCM + `hashlib.scrypt(n=32768,r=8,p=1,dklen=32,maxmem=64MiB)`，JSON v1 schema，`crypto_available/vault_status/encrypt_key/decrypt_key/change_password`；未安装或 scrypt 不可用返回可读提示且绝不写文件/明文）；`core/user_paths.py` `_PORTABLE_FILES` 加入 `credential_vault.json`（源缺跳过、目标已存在不覆盖并提示先确认/手动处理）；`core/ai_config.py` `key_status` 增 `vault_locked`（先判原始 `dpapi:` 前缀，旧明文不误判）、`save(..., remember_local=True)` 支持不写/不刷新 DPAPI 字段；`main_window.py` 增非阻塞解锁提示条与入口，关闭主窗口/关闭便携清空会话；`app_controllers.py` 增口令解锁（最多重试 3 次/取消降级）、会话内存口令+key（不落盘/不写日志）、AI 配置叠加载荷、保存新 key 时同步重加密 vault 或明确确认关闭保险箱；`widgets/settings_dialog.py` 增保险箱/本机记住控件与不可用禁用提示；`requirements.txt`/`requirements-freeze.txt` 记录 `cryptography>=42.0.0` / `cryptography==51.0.1`+`cffi`+`pycparser`；`dev/audit_slots_dynamic.py` 登记解锁入口；新增 `tests/test_portable_vault.py` 54/54；全量门禁 36 套件全绿、动态巡检 59 入口无异常、槽链静态审计 30 类 354 方法通过；`core/analyzer.py` 零改动、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`、`APP_VERSION=2.6.0` |
| v3.0-4 | `94b4ab6` | 新增 `core/ai_providers.py`（Provider 标签/预设、`provider_choices/normalize_provider_type/profile_from_config/supports_vision/is_valid_base_url/is_ready`，Qt-free 无网络）；`core/ai_config.py` 新增 `CONFIG_VERSION=2`、`provider_type`、`capabilities`（默认 `{"vision": True}`）、`config_version`，旧配置按 v1 兼容并归一化回写，`ready` 惰性导入 `ai_providers.is_ready`；`core/ai_client.py` 鉴权 provider-aware（OpenAI 兼容空 key 报「请先填写 API Key」，Ollama 空 key 可用且即使有遗留远端 key 也不发 `Authorization`，只允许 http/https）；`core/ai_budget.py` 新增 `describe_payload`/`describe_payload_text`（仅输出类别/数量/估算 token，不序列化 `cfg`/`Authorization`、预览不含 key）；`widgets/settings_dialog.py` 增 Provider 下拉/端点与模型预设/测试连接/视觉能力勾选与 `set_test_connection`；`widgets/result_table.py` 增 `set_ai_vision_enabled` 置灰多模态入口与提示；`app_controllers.py` 增 `_test_ai_connection`、全部 7 个 AI 确认框附发送预览、保存后刷新菜单、`verdict_image`/`_ai_multimodal` 在 vision=false 时拒绝；`main_window.py` 新增 `refresh_ai_menu_state`；`dev/audit_slots_dynamic.py` 新增 Provider 预设/测试连接/vision 置灰巡检入口；新增 `tests/test_ai_provider.py` 37/37；全量门禁 37 套件全绿、动态巡检 60 入口无异常、槽链静态审计 30 类 357 方法通过；`core/analyzer.py` 零改动、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`、`APP_VERSION=2.6.0`（收尾才升 3.0.0） |
| v3.0-5 | `9b6fc96` | `core/library_db.py` `read_tracks_for_cross_dup` 增 SQL 层 `limit`；`core/cockpit.py` 新增 `QUERY_MAX_ROWS_PER_LIB=50000` / `QUERY_MAX_MS_PER_LIB=10000`，`query_across_libraries_filtered` 改逐行流式过滤（不常驻全量记录），每库行数/耗时上限触发时置 `partial` 并写 `limit_notes`，逐行取消检查、结果 `limit` 1..500、进度回调；`core/cross_dupes.py` 新增 `CROSS_LIB_ROWS_MAX=50000` / `CROSS_LIB_MS_MAX=15000`，每库读取行数/耗时上限、`partial`/`limit_notes`、哈希/弱同名循环取消检查、`progress_cb(stage, done, total)`（read/fp）、并查集分组成员/证据聚合由 O(组×边) 降为线性；`app_controllers.py` 新增 `_ProgressRelay`（queued 主线程进度）与 `_CrossQuerySignals.progress(int,int,str)` / `_CrossDupSignals.progress(int,int,str)`，过滤取消写入可读提示、查重扫描/声纹比对显示阶段进度、日志追加部分结果原因；`widgets/cross_search_panel.py` 摘要含「上限 500 首/已截断/部分结果」与 tooltip 明细；`widgets/cross_dup_panel.py` / `cross_dup_dialog.py` / `workbench_window.py` 增 `set_progress` 与 `limit_notes` 部分结果文案；新增 `dev/bench_cross.py`（3×10k 合成 library.db，查询/默认查重/声纹超限三场景，Markdown 报告 `docs/reviews/bench_cross_v3.0-5.md`：查询约 3.45s、查重约 21.85s/22.99s、峰值 41–97 MiB，三场景全过）；新增 `tests/test_cross_polish.py` 15/15；`tests/test_slot_refs.py` 登记 `_ProgressRelay`；全量门禁 38 套件全绿、动态巡检 60 入口无异常、槽链静态审计 31 类 362 方法通过；`core/analyzer.py` 零改动、`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`、`APP_VERSION=2.6.0`（收尾才升 3.0.0） |
| v3.0-6 | `e6cef97` / `d3d4877` | `main_window.py` `APP_VERSION="3.0.0"`；新增 `docs/design/WORKBENCH.md`（三栏布局/信号表/控制器接线/刷新边界/失败模式）与 `docs/design/PORTABLE_VAULT.md`（JSON v1/scrypt+AES-GCM/API/key_status 五态/解锁与设置同步/威胁边界）；新增 `docs/release/release_notes_v3.0.0.md`；同步 `ARCHITECTURE.md`（core 42 模块、工作台/保险箱数据流、门禁数字 38/60/31/362）、`MULTI_LIBRARY.md`（`credential_vault.json`/工作台入口）、`AI_ASSIST.md`（Provider v2/发送预览/五态）、`DATA_MODEL.md`（config v2 + vault 文件）、`README.md`、ROADMAP、ONBOARDING、handoff/任务书；全量门禁 `tests/run_all.py` 38 套件全绿、`dev/audit_slots_dynamic.py` 60 入口无异常、`tests/test_slot_refs.py` 31 类 362 方法通过；PyInstaller `SonicCheck.spec` 打包成功（`dist/SonicCheck/` 258 文件 469,026,101 bytes；含 `cryptography/hazmat/bindings/_rust.pyd` 10,275,328 bytes、`_cffi_backend.cp311-win_amd64.pyd` 179,712 bytes、`cryptography-51.0.1.dist-info`；归档含 `core.portable_vault` / `core.ai_providers` / `cryptography.hazmat.primitives.ciphers.aead` / `widgets.workbench_window`）；打包版 `--scan` 12 秒 FLAC 冒烟退出码 0、CSV 2 行正确；冻结版保险箱 `core.portable_vault` encrypt/decrypt 往返 `VAULT_FROZEN_OK` 退出码 0；发版前未 push / 未打 tag / 未发版 |
| 发版 | `9c09480`（附注 tag `v3.0.0`，对象 `ae5b483`） | 发版物料提交；`dist/SonicCheck_v3.0.0_win64.zip` 175,824,687 bytes，SHA256 `55da8fec0c4ba1d8bbcf3c5e7bb0953b02467d1b4da9849825d48f08984f3b2d`，`7z t` 通过；推送 origin/GitHub；GitHub Release id `492893033`（2026-12-22T14:08:49Z，Latest，Immutable；asset id `921968513`，state=uploaded，size/digest 一致）；AtomGit Pull 镜像 main `9c09480`/tag `v3.0.0` 同步，OpenAPI Release（`release_status=latest`，target `9c09480`）与附件（attach id `473445`，175,824,687 bytes，直链 HTTP 200、Content-Length 175824687）已上架；AtomGit 临时令牌与 GitHub CLI OAuth 临时授权均已撤销并验证 401 |

**关键不变量复核**：`core/analyzer.py` 零改动（v3.0-0/v3.0-1/v3.0-2/v3.0-3/v3.0-4/v3.0-5/v3.0-6 均未触碰）；`SCHEMA_VERSION=6`；`ENGINE_VERSION=1`；`APP_VERSION=3.0.0`（v3.0-6 收尾生效）；面板只读、只发信号不写文件/库；`MainWindow.set_folder` 既有清空/关闭库行为不变，仅新增 `folder_changed` 通知；旧 `CockpitDialog`/`CrossDupDialog`/`ReceiptCenterDialog` 入口保留；保险箱只存 salt/nonce/密文，口令与 key 仅会话内存、绝不写日志/明文，`cryptography` 只在 `core/portable_vault.py` encrypt/decrypt 内部惰性导入且缺组件禁用不降级；AI 鉴权 provider-aware，Ollama 绝不发送 `Authorization`，所有 AI 确认框附发送预览且预览不含 key/不序列化 `cfg`/`Authorization`，vision=false 时多模态入口置灰并拒绝；跨库查询/查重每库行数与耗时上限触发时明示部分结果、不静默截断；已推送 / 已打 tag `v3.0.0` / 已发布（GitHub 主发布 + AtomGit 国内镜像 Release/附件已上架）。