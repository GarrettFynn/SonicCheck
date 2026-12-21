# 任务书：批 6（v2.3.0）—— 多库驾驶舱 + AI 加餐（C + E）

> 状态：**本地已完成收尾（2026-12-21；未推送、未打 tag、未发版，待用户批准发版）**｜预计规模：L（C 3~4 天 + E 2~3 天）
> 依赖：v2.2.0 已发布（2026-12-21）；DEC-001 冻结口径不变；AI 只建议不执行（DEC-013）
> 范围拍板：用户 2026-12-21「开工」= 按 v2.3.0 候选 C + E 全部实施

---

## 一、背景与目标

v2.2.0 把整理写进了文件，但状态库仍是「一次只看一个库」；AI 也只会灰区裁决 /
命名建议 / 整库顾问三项。本批补上两块：

1. **C「多曲库 / 介质驾驶舱 + 便携模式」**
   - 多盘注册表：打开/扫描过的曲库登记到列表（不碰音频文件）；
   - 每库健康卡：曲目数 / 假无损数 / 待处理标记数 / 上次校验时间 / 在线状态；
   - 跨库查歌：按歌名 / 歌手 / 文件名 / 专辑在所有已登记曲库中查「这首歌在哪个盘」；
   - 便携模式：状态库本就在 `<曲库>/.soniccheck/library.db`；新增把**配置**
     （QSettings / AI 配置 / 曲库注册表）放进 `<曲库>/.soniccheck/config/`，
     拔盘换机仍可用；本机只留一个指针文件 `~/.soniccheck/portable_root.txt`。
2. **E「AI 加餐」**
   - 重复组保留建议：把重复组的紧凑技术指标送模型，给出「建议保留谁 + 理由 + 置信度」，
     **只展示建议**，不自动改 `keep_override`、不移动/删除任何文件；
   - 自然语言查询：模型只把自然语言翻译成结构化筛选条件（不送逐首数据），
     本地在扫描结果上过滤并展示命中清单；
   - 多模态灰区裁决（频谱 PNG）：把灰区样本的频谱概要渲染成 PNG（纯标准库，
     无新依赖），按 OpenAI 兼容 `image_url` data URL 形式随指标行送多模态模型，
     结论仍写进 `ai_cache`（复用 `verdict` 键，队列「AI 建议」列可见）。

### 非目标 / 红线

- **不改 `core/analyzer.py`**（`ENGINE_VERSION` 仍为 1，零改动）；
- **不改状态库 schema**（`SCHEMA_VERSION` 仍为 5；AI 新能力复用 `ai_cache` 的
  `kind` 文本列；多盘注册表是独立 JSON，不进 library.db）；
- AI 只建议不执行：不改判定口径、不自动去重/移动/删除/改名、不自动写标签；
- 便携模式只写 `<曲库>/.soniccheck/config/` 与指针文件，绝不改音频文件；
- 新增用户入口登记 `dev/audit_slots_dynamic.py`；网络/写用户目录的新入口在巡检里
  用安全桩（P-024）；
- 本批只做本地提交与自检，**不推送、不打 tag、不发版**（发版等用户批准另走流程）。

---

## 二、设计要点

### C 多曲库与便携

| 模块 | 职责 |
|---|---|
| `core/user_paths.py` | 配置目录解析：`base_config_dir()`（受 `SONICCHECK_CONFIG_DIR` 隔离）、`portable_root()`、`active_config_dir()`、`enable_portable(root)`（复制现有 ai_config/libraries 到 `<root>/.soniccheck/config/`，写 marker 与指针）、`disable_portable()` |
| `core/library_registry.py` | `libraries.json` 读写（默认 `active_config_dir()/libraries.json`）：登记/移除/去重/列表；坏 JSON 当空表不抛错 |
| `core/library_db.py` | 新增只读 `read_health(root)` 与 `search_tracks(query)`（SQL 仍只在本文件）；打不开/离线返回状态而非抛错 |
| `core/cockpit.py` | `collect_cockpit(extra_roots)` 健康卡聚合；`query_across_libraries(query)` 跨库查歌（跳过离线库并标注） |
| `widgets/cockpit_dialog.py` | 「介质驾驶舱」对话框：曲线库健康表 + 打开/登记/移除/刷新按钮 + 便携模式开关 + 跨库查歌输入与结果表 |
| `main_window.py` | 顶栏「驾驶舱」按钮；启动按 `portable_root()` 选 QSettings（INI）或默认注册表；`apply_portable_mode(root, enabled)` 切换配置对象并复制设置键 |
| `app_controllers.py` | `on_cockpit()` 对话框接线；扫描成功且有状态库时自动登记当前曲库（失败静默，不挡扫描） |

说明：
- 便携配置目录结构：`<曲库根>/.soniccheck/config/{portable.json, settings.ini, ai_config.json, libraries.json}`；
- 未登记但当前已选中的曲库也会出现在驾驶舱（标「当前」），可点「登记当前曲库」；
- 库不可写/离线：健康卡标「离线/未扫描/错误」，不创建目录、不抛异常；
- 便携模式下 `ai_config.load/save` 动态走 `active_config_dir()/ai_config.json`（不再固定在 home）。

### E AI 加餐

| 能力 | core（`ai_advisor.py` / `ai_budget.py` / `spectrum_png.py`） | 接线（`app_controllers.py` / `result_table.py`） |
|---|---|---|
| 重复组保留建议 | `build_duplicate_messages(groups)` / `parse_duplicate_reply()` / `dupkeep_cache_key(group)`；只传组名+成员技术行（~200 token/组） | AI 菜单 `dupkeep`：当前结果分组 → 缓存过滤 → 预算确认 → 后台请求 → 校验 keep 必须是组成员 → 写 `ai_cache(kind='dupkeep')` → 弹窗展示「仅建议」 |
| 自然语言查询 | `build_query_messages(query, hint)` / `parse_query_reply()` / `query_cache_key(query)` / `apply_natural_query(items, filters)`；只送查询句+字段说明，**不送逐首数据** | AI 菜单 `query`：输入查询 → 缓存/预算确认 → 后台请求 → 解析筛选条件 → 本地过滤当前结果 → 展示命中数与前 100 条清单 |
| 多模态灰区裁决 | `render_spectrum_png(spectrum_bytes, cliff_freq, cutoff_60db)`（`core/spectrum_png.py`，stdlib zlib/struct）；`build_multimodal_verdict_messages(item, why, png_bytes)`；`estimate_messages` 兼容 content 列表（图片约 800 token/张）；`plan_messages_budget` | AI 菜单 `verdict_image`：灰区且有频谱数据的样本 → 缓存过滤 → 生成 PNG 批次 → 预算确认（提示需支持图片输入的模型）→ 后台请求 → 复用 `parse_verdict_reply` → 写 `ai_cache` 同 verdict 键（payload 标 `multimodal: True`）→ 队列 AI 列可见 |

约束：
- 所有请求仍经 `_AIWorker` 后台线程 + `AI 配置`（key 走 DPAPI），未配置只提示不报错；
- 预算先算后花：超 `max_tokens` 直接拒绝，未确认不请求；
- 缓存键绑定输入版本；自然语言查询缓存键绑定规范化查询句；
- 模型回复结构不对抛 `AIError`，宁可整批失败不猜；
- 多模态模型不支持图片时 HTTP 错误经 `AIError` 记日志降级，其他功能照常。

---

## 三、分步实施（每步独立 commit，提交前 `tests/run_all.py` 全绿）

### 6a C1：多曲库 / 便携 core

- 新增 `core/user_paths.py`、`core/library_registry.py`、`core/cockpit.py`；
- `LibraryDB.read_health` / `LibraryDB.search_tracks`（只读连接，不建库）；
- `core/ai_config.py` 动态配置目录；`widgets/settings_dialog.py` 配置目录提示同步；
- 测试 `tests/test_library_cockpit.py`（注册表/健康卡/跨库查歌/离线/便携目录/ai_config 动态路径/只读不改库）。

### 6b C2：驾驶舱 UI + 便携模式

- `widgets/cockpit_dialog.py` + `MainWindow` 顶栏入口 + `FileOpsController.on_cockpit`；
- 扫描完成自动登记曲库（`db is not None` 时；失败静默）；
- `MainWindow.apply_portable_mode`（切换 QSettings INI、复制现有设置、更新 `_settings`）；
- 更新 `dev/audit_slots_dynamic.py`（新入口走取消语义，AI 保持未配置桩）与 `tests/test_slot_refs.py`；
- 测试 `tests/test_cockpit_ui.py`（对话框表格/信号/便携切换/MainWindow 顶栏按钮）。

### 6c E1：AI 核心扩展

- `core/spectrum_png.py`（纯标准库 PNG 编码 + 频谱绘制）；
- `core/ai_advisor.py` 增加重复组保留建议、自然语言查询、多模态消息构造与解析；
- `core/ai_budget.py` `estimate_messages` 支持图文 content 列表 + `plan_messages_budget`；
- 测试 `tests/test_ai_extra.py`（不联网：PNG 结构/尺寸/曲线差异、消息构造、解析容错、
  本地筛选、缓存键随输入变化、预算估算含图片 token）。

### 6d E2：AI 接线

- `widgets/result_table.py` AI 菜单新增三项（`verdict_image` / `dupkeep` / `query`）；
- `app_controllers.py` 导入与实现 `_ai_dupkeep` / `_ai_query` / `_ai_multimodal`
  及完成回调；`_show_query_results`；缓存读写；预算确认；审计新增入口；
- 测试 `tests/test_ai_extra_ui.py`（菜单项与信号键、控制器无网络桩下的缓存/解析/展示路径）。

### 6e 收尾

- `APP_VERSION` → `2.3.0`，README / release notes 草稿（不发布）；
- 设计书新增 `docs/design/MULTI_LIBRARY.md`；更新 `AI_ASSIST.md`、`DATA_MODEL.md`、
  `ARCHITECTURE.md`、`docs/INDEX.md`、`ONBOARDING.md`、handoff 包、ROADMAP；
- 批 6 任务书归档 `docs/tasks/archive/`；
- 回写 `docs/project-memory/`（sessions/2026-12-21.md 会话 14、tasks/current.md、decisions 若需）；
- 门禁：`tests/run_all.py` 全绿、`dev/audit_slots_dynamic.py` 全入口无异常、
  `git diff` 人工复核（analyzer 零改动、SCHEMA_VERSION=5）。

---

## 四、验收清单

- [x] 驾驶舱能看到多个已登记曲库的健康卡（曲目/假无损/待处理/上次校验/在线）；
- [x] 跨库查歌能返回「哪盘 + 路径 + 歌名/歌手/判定」，离线库不崩溃；
- [x] 便携模式开启后配置文件落在 `<曲库>/.soniccheck/config/`，关闭后回本机配置；
- [x] AI 菜单三项新能力齐全，全部走预算确认 + 缓存 + 后台线程；
- [x] 多模态裁决发送的是合法 PNG data URL；解析结果写缓存并在队列 AI 列可见；
- [x] 重复组保留建议绝不自动改保留项；自然语言查询不把逐首数据发给模型；
- [x] `core/analyzer.py` 无改动（`ENGINE_VERSION = 1`）；`SCHEMA_VERSION = 5`；
- [x] `tests/run_all.py` 全绿（27 套件）+ `dev/audit_slots_dynamic.py` 通过（51 入口）；
- [x] 文档/版本号/记忆同步；本地提交，不推送不发版。

---

## 五、落地记录（2026-12-21）

- **代码提交（本地 main）**：`6234472`（C1 core）→ `3cf9795`（C2 UI）→ `15a73b0`（E1 core）
  → `74a464a`（E2 接线）→ 收尾文档提交（`APP_VERSION=2.3.0`、设计书/导航/handoff/ROADMAP、
  任务书归档、发布说明草稿、记忆回写）。
- **测试**：`test_library_cockpit.py` 37 项、`test_cockpit_ui.py` 27 项、
  `test_ai_extra.py` 49 项、`test_ai_extra_ui.py` 23 项；`tests/run_all.py` 27 套件全绿；
  `dev/audit_slots_dynamic.py` 51 入口无异常；不变量 `ENGINE_VERSION=1`、`SCHEMA_VERSION=5`。
- **顺带修复**：`_ai_verdict` 写缓存时 `grey_reason` 误写入 `(item, why)` 元组的问题。
- **未做**：不推送、不打 tag、不打包、不发 Release（等待用户批准）；Gitee 继续暂缓。