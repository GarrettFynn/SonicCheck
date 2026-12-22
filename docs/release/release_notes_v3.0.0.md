# SonicCheck v3.0.0 发布说明（工作台版）

> 状态：**已发布（2026-12-22，GitHub Release 主发布；AtomGit 国内镜像代码/标签已同步，Release 与附件已上架）**。
> 本版主题：**「工作台版」**——可信、可携带的本地整理工作台。
> **不变量**：判定口径未变（`core/analyzer.py` 零改动，`ENGINE_VERSION=1`）；状态库 schema 未变
> （`SCHEMA_VERSION=6`，不新增业务表）；一个曲库一个 `library.db`，绝不合并；AI 仍只建议不执行，
> 不发送音频 / PCM / 密钥。**版本号升为 `APP_VERSION="3.0.0"`；新增运行依赖 `cryptography`（仅便携凭据保险箱使用，惰性导入）。**

---

## 🖥️ 非模态工作台（v3.0-1 / v3.0-2）

- **入口**：主窗口顶栏新增「工作台」按钮 → `WorkbenchWindow`（非模态，1320×820，最小 1040×640）；
  已打开时再次点击只激活已有窗口并刷新，**不重复创建**；关闭工作台不影响主窗口，主窗口关闭时联动关闭。
- **三栏布局**：
  - 左侧 `HealthPanel`：曲库健康卡与下钻动作（打开所选 / 打开待处理队列 / 登记当前曲库 / 移除所选 / 刷新）；
  - 中间 `QTabWidget` 四个标签页：`总览` / `跨库查歌` / `跨库查重` / `整理记录`；
  - 右侧可折叠快捷入口：待处理队列摘要 +「打开待处理队列」、AI 建议缓存摘要 +「打开 AI 建议复核」；
    快捷入口复用既有 `MarksDialog` 与 AI 重复组建议流程，不重写交互。
- **只读面板抽离**：`widgets/health_panel.py`、`cross_search_panel.py`、`cross_dup_panel.py`、`receipt_panel.py`
  为纯视图面板；旧 `CockpitDialog` / `CrossDupDialog` / `ReceiptCenterDialog` 保留为兼容薄包装，
  同一数据在工作台与独立对话框显示一致。
- **切库同步**：`MainWindow.folder_changed = pyqtSignal(str)` 在 `set_folder` 真正切库完成后 emit
  （既有清空结果 / 关闭旧库行为不变）；工作台连接该信号刷新，`showEvent` 再主动刷新一次兜底；
  工作台只读刷新只调用 `collect_cockpit`、当前库 `count_marks("pending")` / `count_ai_cache("dupkeep")`、
  `list_receipt_batches`，**绝不新建库/目录**。
- 设计文档：[docs/design/WORKBENCH.md](../design/WORKBENCH.md)。

## 🔐 便携凭据保险箱（v3.0-3）

- 便携模式下可在设置里勾选「用口令保护 AI 凭据（便携保险箱）」，将 AI API Key 加密写入
  `<active_config_dir>/credential_vault.json`（便携模式下即 `<曲库根>/.soniccheck/config/credential_vault.json`），随 U 盘走。
- **算法与格式**：口令 + `hashlib.scrypt(n=32768, r=8, p=1, dklen=32, maxmem=64MiB)` 派生密钥，
  AES-256-GCM 加密（`AAD="soniccheck-vault-v1"`，每次新 16B salt + 12B nonce，JSON version 1，原子替换写入）；
  文件只保存 salt / nonce / 密文，**不保存口令、派生密钥或明文 key**。
- **惰性依赖与降级**：`cryptography` 只在 `core/portable_vault.py` 加密/解密函数内部惰性导入；
  模块 import 与未安装环境正常；未安装或 `scrypt` 不可用时禁用保险箱并提示「未安装加密组件，改用换机重填」，
  **绝不退化为明文**。
- **便携复制**：`_PORTABLE_FILES` 加入 `credential_vault.json`；启用便携时源缺失跳过、目标已存在不覆盖，
  U 盘已有保险箱时提示先确认/手动处理；关闭便携仍只删本机指针，U 盘配置保留。
- **解锁流程**：启动或启用便携后若 `key_status()=="vault_locked"`，主窗口显示非阻塞 `VaultLockedBar`
  「AI 凭据已锁定，解锁后可用」；点「解锁」输入口令（最多重试 3 次，取消按未配置 AI 降级），
  成功后 key 仅保存在控制器内存（`_vault_password` / `_vault_key`），日志不记录口令/key/密文；
  退出程序或关闭便携时清空。旧 `PortableKeyBar`（DPAPI 解不开且无 vault 时每机一次「去填写」）保留。
- **设置同步**：保存新 key 且保险箱已启用时必须重加密；无会话口令时需重新输入或明确确认关闭保险箱并删除旧
  `credential_vault.json`，不留下过期密文；取消则「未保存 AI 设置」；「在本机记住」勾选决定是否写/刷新 DPAPI 字段。
- 依赖：`requirements.txt` 增 `cryptography>=42.0.0`；`requirements-freeze.txt` 记录 `cryptography==51.0.1`、
  `cffi==2.1.1`、`pycparser==3.12`（许可证均为宽松许可）。
- 威胁边界：防 U 盘配置文件被随手读取；不防恶意软件 / 键盘记录 / 弱口令；**忘记口令无法恢复**（只能重填 API Key 或重新设置）。
- 设计文档：[docs/design/PORTABLE_VAULT.md](../design/PORTABLE_VAULT.md)。

## 🤖 AI Provider 能力化与发送预览（v3.0-4）

- **Provider 预设**：`SettingsDialog` 新增 Provider 下拉（OpenAI 兼容 / Ollama 本地预设）、测试连接、
  「模型支持视觉」勾选与能力字段；切换 OpenAI 兼容 / Ollama 不清空已填 key；Ollama 预设
  `http://127.0.0.1:11434/v1` 与默认模型 `qwen2.5:7b`，API Key 标注「可选」。
- **配置 v2 兼容**：`CONFIG_VERSION=2`，新增 `provider_type`（`openai_compatible` / `ollama`）与
  `capabilities={"vision": True}`；旧无版本配置按 v1 加载并默认 OpenAI 兼容 + 视觉可用，保存回写 `config_version=2`；
  旧版程序读取新配置忽略未知字段（已有测试锁定）。
- **Provider-aware 鉴权**：`core/ai_providers.py` 提供 `provider_choices` / `normalize_provider_type` /
  `profile_from_config` / `supports_vision` / `is_ready`；OpenAI 兼容需 enabled+base_url+api_key，
  Ollama 只需 enabled+base_url；`core/ai_client.chat` 对 Ollama 空 key 正常 POST `/chat/completions` 且
  **即使有遗留远端 key 也不发送 `Authorization`**；仅允许 http/https。
- **视觉能力**：`vision=false` 时结果表多模态灰区裁决入口置灰并 tooltip 说明，控制器 `verdict_image` /
  `_ai_multimodal` 也拒绝，允许手动切回支持视觉的 Provider。
- **发送预览**：`core/ai_budget.describe_payload` / `describe_payload_text` 只统计文本/图片数量与估算 token、
  是否含文件名/标签，不序列化 `cfg` / `Authorization`，预览文本不含 key；全部 7 个 AI 确认框统一附
  「将发送：…；不会发送：音频文件、本机绝对路径、API Key」；多模态如实写「频谱 PNG N 张」，不虚假承诺匿名化。
- 跨库/语义查询发送边界不变（D-15）：只发送查询句 + 字段说明与输出 schema，过滤在本地对只读 DB 执行。

## ⚡ 跨库查询 / 查重限额、进度、取消与基准（v3.0-5）

- **跨库语义过滤**：`core/cockpit.query_across_libraries_filtered` 改为逐行流式过滤（不把全库曲目常驻内存），
  新增 `QUERY_MAX_ROWS_PER_LIB=50000` / `QUERY_MAX_MS_PER_LIB=10000`；触发时 `partial=True` 并在 `limit_notes`
  明示曲库与原因；逐行取消检查；结果 `limit` 仍由 `resolve_limit` 限制在 1..500；返回新增 `partial` / `limit_notes` / `limit`。
- **跨库查重**：`LibraryDB.read_tracks_for_cross_dup` 增 SQL 层 `limit`；`core/cross_dupes.find_cross_duplicates`
  每库最多 `CROSS_LIB_ROWS_MAX=50000` 首 / `CROSS_LIB_MS_MAX=15000` ms，超出时 `partial=True` + `limit_notes`；
  哈希分桶与弱同名循环补取消检查；`progress_cb(stage, done, total)` 支持 `read` / `fp` 阶段；
  高置信分组改为并查集按根聚合（原 O(组×边) 降为线性），文件存在检查改 `os.path.join` 降开销。
- **控制器与面板**：`_ProgressRelay` 将 worker 进度 queued 回主线程；面板显示「正在跨库本地筛选… k/n 个曲库」/
  「正在读取在线曲库缓存 k/n」/「正在比对声纹缓存 k/n 对」；取消时写可读提示；查歌结果摘要明示
  「结果已达上限 500 首，已截断」与「部分结果：…」；查重面板按 `limit_notes` / 已取消 / 比较上限分别展示。
- **基准**：新增 `dev/bench_cross.py`，3 个合成 `library.db` × 10,000 首，三场景本机实测
  （报告 [docs/reviews/bench_cross_v3.0-5.md](../reviews/bench_cross_v3.0-5.md)）：

  | 场景 | 耗时 | Python 峰值内存 | 结果 |
  |---|---:|---:|---|
  | 跨库语义过滤（limit=100） | 3449.8 ms | 41.23 MiB | 在线 3 库 / 30000 首，命中 100，按上限截断，`partial=False` |
  | 跨库查重（默认不含声纹） | 21851.7 ms | 94.42 MiB | 扫描 30000 首，200 组达上限截断，`fp_used=0` |
  | 跨库查重（写入 30000 条合法声纹缓存后） | 22993.9 ms | 96.92 MiB | 缓存 30000 > `CROSS_FP_MAX=10000`，明示跳过全量声纹比对 |

  主要耗时来自核对 3 万个文件存在性（本机 `os.stat` 约 0.3 ms/次）；按任务书该基准不设 CI 硬阈值，
  **如实记录**：本机查重耗时高于设计参考目标 10s（约 21.9s），未以牺牲正确性换时间。

## 🔄 兼容性与升级说明

- **状态库保持 schema 6**：v2.6.0 已迁移的曲库无需再迁移；本版不新增表/列。
  ⚠️ 仍不要用 ≤ v2.5.1 的旧版打开 schema 6 曲库（会被当高版本库隔离重建为 `.corrupt-<ts>`）。
- **新依赖**：`cryptography>=42.0.0`（实测 51.0.1；依赖 `cffi` / `pycparser`）。仅便携凭据保险箱使用；
  未安装/不可用时其他本地功能与 AI 功能（重填 key）照常，保险箱按钮禁用并提示。
- **AI 配置兼容**：旧 `ai_config.json`（无 `provider_type`/`capabilities`/`config_version`）可直接加载；
  v3.0 写出的配置带 `config_version=2`。旧版程序会忽略新字段。
- **便携配置**：`credential_vault.json` 是新增可选文件；旧版程序只读 `ai_config.json`，忽略该文件，不破坏旧配置。
- **工作台与旧入口**：`CockpitDialog` / `CrossDupDialog` / `ReceiptCenterDialog` 仍可用；主窗口结果表 / 扫描链未改。
- **回退**：代码可按批次 commit 回退；vault 文件与工作台 UI 回退不影响 `library.db`；已写入的 `credential_vault.json`
  在旧版中被忽略。

## 🧪 门禁、打包与冒烟（2026-12-22 收尾实测）

- **全量测试**：`python tests/run_all.py` **38 个套件全部通过**；`python dev/audit_slots_dynamic.py`
  **60 个用户入口无异常**；`python tests/test_slot_refs.py` **31 个类 362 个方法通过**；
  `core/analyzer.py` 零改动；`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`。
- **分批回归**：`tests/test_readonly_panels.py` 28/28、`tests/test_workbench_ui.py` 31/31、
  `tests/test_portable_vault.py` 54/54、`tests/test_ai_provider.py` 37/37、`tests/test_cross_polish.py` 15/15。
- **PyInstaller 打包**：`pyinstaller --noconfirm --clean SonicCheck.spec` 成功；`dist/SonicCheck/` 共 258 个文件、
  469,026,101 bytes（约 447.3 MiB）；`_internal` 已包含 `cryptography/hazmat/bindings/_rust.pyd`（10,275,328 bytes）、
  `_cffi_backend.cp311-win_amd64.pyd`（179,712 bytes）与 `cryptography-51.0.1.dist-info` 许可证/SBOM；
  归档中确认包含 `core.portable_vault`、`core.ai_providers`、`cryptography.hazmat.primitives.ciphers.aead`、
  `widgets.workbench_window`。
- **启动冒烟**：FFmpeg 合成 12 秒 FLAC → `dist/SonicCheck/SonicCheck.exe --scan <临时目录> --threads 1 --seconds 12 --out out.csv`
  退出码 **0**，CSV 表头 + 1 行结果正确（2 行）。
- **冻结版保险箱冒烟**：使用同环境 PyInstaller 冻结 `core.portable_vault`（惰性导入 `cryptography`），
  `encrypt_key` / `decrypt_key` 往返成功、JSON 不含明文 key/口令，输出 `VAULT_FROZEN_OK`、退出码 **0**；
  缺依赖/`scrypt` 不可用禁用降级由 `tests/test_portable_vault.py` 覆盖。
- **正式发版 zip**：`dist/SonicCheck_v3.0.0_win64.zip`，**175,824,687 bytes**，SHA256 `55da8fec0c4ba1d8bbcf3c5e7bb0953b02467d1b4da9849825d48f08984f3b2d`；
  包内 57 目录 / 258 文件 / 469,026,101 bytes，`7z t` 通过；同包体此前已完成 `--scan` 冒烟与冻结版保险箱冒烟。

## ⚠️ 已知问题与边界（如实列出）

- 跨库查重 3×10k 在本机约 21.9s（含 3 万次文件存在性检查），高于设计参考目标 10s；基准报告已如实记录，
  不设 CI 硬阈值，后续如需提速优先优化 stale 校验批量方式来减少 stat 次数。
- 保险箱忘记口令无法恢复；不防恶意软件、键盘记录、弱口令或内存抓取；口令仅本次会话内存持有，退出需重新解锁。
- 工作台只做只读聚合与入口复用，不在工作台内切库/扫描/移动文件；切库仍由主窗口控制。
- 跨库查重证据仍基于上次扫描缓存，不自动全量计算 hash/声纹；`verify_pair_hashes` 仍为预留接口（D-09 后续小批）。
- 不包含云同步、多用户、账号体系、跨平台、多步整理任务单/自动化流水线（明确不做）。
- GitHub Release 与 AtomGit 国内镜像 Release 均已上架同名同 SHA256 附件：GitHub Release id `492893033`，asset id `921968513`（state=uploaded，size/digest 一致）；AtomGit attach id `473445`（type=attach，size/digest 一致，直链 HTTP 200、Content-Length 175,824,687）；AtomGit 镜像 main `9c09480`、tag `v3.0.0` → `9c09480` 已核对。
- Gitee 继续弃用（DEC-020），不再推送或发布。

## 📥 下载

| 文件 | 说明 |
|---|---|
| **SonicCheck_v3.0.0_win64.zip** | Windows 10/11 64 位，解压即用，ffmpeg 已内置（175,824,687 bytes；SHA256 `55da8fec0c4ba1d8bbcf3c5e7bb0953b02467d1b4da9849825d48f08984f3b2d`） |

- GitHub Release：[https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.0.0](https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.0.0)
- AtomGit 国内镜像：[https://atomgit.com/probe427/SonicCheck/releases](https://atomgit.com/probe427/SonicCheck/releases)（附件直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.0.0/SonicCheck_v3.0.0_win64.zip`）

> 完整更新历史见各版 `docs/release/release_notes_*.md`；上一已发布版本 [v2.6.0 回执版](release_notes_v2.6.0.md)。

## 📚 相关文档

- 设计：[WORKBENCH.md](../design/WORKBENCH.md)、[PORTABLE_VAULT.md](../design/PORTABLE_VAULT.md)、
  [CROSS_LIBRARY.md](../design/CROSS_LIBRARY.md)、[ARCHITECTURE.md](../design/ARCHITECTURE.md)、
  [AI_ASSIST.md](../design/AI_ASSIST.md)、[MULTI_LIBRARY.md](../design/MULTI_LIBRARY.md)、[DATA_MODEL.md](../design/DATA_MODEL.md)
- 任务书：[TASK_批10_v3.0工作台版.md](../tasks/TASK_批10_v3.0工作台版.md)
- 基准报告：[bench_cross_v3.0-5.md](../reviews/bench_cross_v3.0-5.md)
- 上一已发布版本：[v2.6.0 回执版](release_notes_v2.6.0.md)