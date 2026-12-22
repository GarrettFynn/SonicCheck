# 多曲库 / 介质驾驶舱 / 便携模式（v2.3.0 C；v2.5 跨库扩展见 CROSS_LIBRARY.md）

> 一句话：把「一次只看一个库」变成**一次看所有盘**——曲库注册表、只读健康卡、
> 跨库查歌，以及随 U 盘走的便携配置目录；全程不碰音频文件，状态库只读统计。
> **v2.5.0 扩展**：驾驶舱新增「AI 语义筛选…」与「跨库查重…」入口，跨库查询过滤器/查重证据分层/
> 逐库隔离详见 [CROSS_LIBRARY.md](CROSS_LIBRARY.md)；本文件保留多曲库/驾驶舱/便携模式基线事实。
> **v3.0.0 扩展**：新增非模态工作台（[WORKBENCH.md](WORKBENCH.md)）；便携模式配置目录新增
> `credential_vault.json`（口令保护 AI Key，[PORTABLE_VAULT.md](PORTABLE_VAULT.md)）。
> 代码位置：`core/user_paths.py`、`core/library_registry.py`、`core/cockpit.py`、
> `core/library_db.py`（只读方法）、`core/portable_vault.py`、`widgets/workbench_window.py`、
> `widgets/cockpit_dialog.py`、`main_window.py`、`app_controllers.py`。

## 一、目标与非目标

**目标**

- 记录打开/扫描过的曲库（多盘注册表），在「曲库驾驶舱」里看每个盘的整理状态；
- 健康卡：曲目数 / 假无损数 / 待处理标记数 / 上次校验时间 / 在线状态；
- 跨库查歌：按歌名 / 歌手 / 专辑 / 文件名，在所有已登记曲库中查「这首歌在哪个盘」；
- 便携模式：把 QSettings（INI）/ AI 配置 / 多曲库注册表放进
  `<曲库根>/.soniccheck/config/`，拔盘换机仍可用；本机只留一个指针文件。

**非目标**

- 不合并多个曲库的状态库（一个曲库一个 `library.db`，永远如此）；
- 不在注册表里复制健康数据（实时只读各库的状态库，避免过期）；
- 不修改任何曲库的音频/状态库文件（只读连接；库不存在也不创建）；
- 不碰判定口径（`core/analyzer.py` 零改动、`ENGINE_VERSION=1`）与 schema
  （v2.6 起 `SCHEMA_VERSION=6`，注册表/便携配置/保险箱均为独立 JSON，不进 `library.db`）。

## 二、配置目录与便携模式（`core/user_paths.py`）

| 函数 / 常量 | 作用 |
|---|---|
| `base_config_dir()` | 本机配置目录：默认 `~/.soniccheck/`；设环境变量 `SONICCHECK_CONFIG_DIR` 可整体隔离（测试/巡检用） |
| `normalize_root(root)` | 曲库根规范化：尽量 `Path.resolve()`，失败退回 `normpath` |
| `portable_config_dir(root)` | `<曲库根>/.soniccheck/config/`（内部也调用 `normalize_root`，见 P-028） |
| `portable_root()` | 读本机指针 `~/.soniccheck/portable_root.txt`；校验曲库目录、`config/` 与 `portable.json` 均存在才生效，U 盘拔掉自动退回空串 |
| `active_config_dir()` | 当前生效配置目录：便携目录优先，否则本机目录 |
| `enable_portable(root)` | 启用便携：建 `<root>/.soniccheck/config/`；从当前生效目录复制 `ai_config.json` / `libraries.json` / `settings.ini` / `credential_vault.json`（v3.0；源缺跳过、目标已存在不覆盖；U 盘已有保险箱时说明提示）；写 `portable.json` marker，**最后**写本机指针（失败不留半启用状态） |
| `disable_portable()` | 关闭便携：只删本机指针，U 盘上的配置原样保留，可随时重开 |
| `config_location_label()` | 界面展示的配置位置说明 |

**便携配置目录结构**

```
<曲库根>/.soniccheck/config/
├── portable.json     # marker：{"version": 1, "root": "<规范化的曲库根>"}
├── settings.ini      # QSettings（IniFormat）
├── ai_config.json    # AI 配置（API key 仍走 DPAPI；可附加密钥/能力字段）
├── credential_vault.json  # v3.0 便携凭据保险箱（可选口令加密 AI Key；不存明文）
└── libraries.json    # 多曲库注册表
```

- 启动时 `MainWindow._initial_settings()`：若 `portable_root()` 有效，用该目录下
  `settings.ini` 的 `QSettings(IniFormat)`；否则默认 `QSettings()`；
- 切换时 `MainWindow.apply_portable_mode(root, enabled)`：调 `enable_portable` /
  `disable_portable`，把当前 `_settings.allKeys()` 全部复制到新 QSettings 并 `sync()`，
  替换 `self._settings`，日志记录说明；
- `core/ai_config.py` 的 `load/save` 未显式传 path 时动态走
  `active_config_dir()/ai_config.json`（保留 `CONFIG_PATH` 兼容旧导入）；
- `core/library_registry.py` 的 `registry_path()` 默认 `active_config_dir()/libraries.json`；
- 状态库本身早已随曲库走（`<曲库根>/.soniccheck/library.db`），便携模式补的是**配置**。

## 三、多曲库注册表（`core/library_registry.py`）

- 文件：`active_config_dir()/libraries.json`，`REGISTRY_VERSION = 1`；
- 结构：`{"version": 1, "libraries": [{"root","name","added_at","last_opened"}]}`；
- 路径 `normalize_root` 后用 `normcase + casefold` 去重；最近打开的在先；
- 读损坏/不存在/结构不对的 JSON → 返回空表，不抛错、不覆盖用户文件；
- 写入用 `.tmp` + `os.replace` 原子替换；写失败返回 `(False, 说明)`；
- `register_library` 空路径或目录不存在拒绝；`unregister_library` 只移登记，
  不碰曲库里的状态库与音频文件；`touch_library` 只刷新最近打开时间不新增条目。

## 四、健康卡与跨库查歌（`core/cockpit.py` + `core/library_db.py`）

### 只读数据库方法

| 方法 | 作用 |
|---|---|
| `LibraryDB._connect_readonly(db_file)` | 只读 URI 连接（`Path.resolve().as_uri() + "?mode=ro"`），不建库、不改文件 |
| `LibraryDB.read_health(root)` | 返回 `has_db / ok / tracks / fake / pending / last_checked / error`；库不存在返回 `has_db=False` 不创建；损坏返回 `ok=False, error` 不抛异常 |
| `LibraryDB.search_tracks(query, limit=50)` | 已打开库上的查歌 |
| `LibraryDB.read_search(root, query, limit=50)` | 只读打开指定曲库查歌；库不存在返回 `[]`；打不开抛 `sqlite3.Error` 由调用方捕获 |

查歌匹配 `rel_path` / `metrics.meta.title` / `artist` / `album`（不区分大小写子串），
优先用 SQLite JSON1 的 `json_extract`；极老库没有 JSON1 或 `metrics` 坏 JSON 时
退回 Python 过滤。SQL 只写在 `core/library_db.py`。

### 聚合接口

| 函数 | 作用 |
|---|---|
| `inspect_library(root, name, registered, current)` | 单库健康卡；状态取值 `在线 / 未扫描 / 读取失败 / 离线` |
| `collect_cockpit(registry_path, extra_roots, current_root)` | 已登记曲库 + 额外当前目录（未登记时标「xxx（当前）」）；在线且已扫描排前，离线/未扫描排后 |
| `query_across_libraries(query, registry_path, extra_roots, limit_per_library=50)` | 返回 `{query, results, searched, offline, errors}`；离线库记入 `offline`、损坏库记入 `errors`，不抛异常；每条结果带 `library` 与 `library_root` |

**不创建、不修改**：对不存在或不可访问的目录只标状态，绝不创建 `.soniccheck/`。

## 五、驾驶舱界面与接线

### `widgets/cockpit_dialog.py`

- `CockpitDialog`（纯视图，不碰文件系统）：
  - 健康表 7 列：`名称 / 路径 / 状态 / 曲目 / 假无损 / 待处理 / 上次校验`；
  - 按钮：`打开所选 / 打开待处理队列 / 登记当前曲库 / 移除所选 / 刷新 / 跨库查重… / 关闭`；
  - 便携复选框：「便携模式（配置随当前曲库走）」；
  - 跨库查歌输入框 + 「查歌」+「AI 语义筛选…」+ 结果表 7 列：`曲库 / 歌名 / 歌手 / 专辑 / 格式 / 判定 / 路径`；
  - 信号：`open_requested(str)`、`remove_requested(str)`、`refresh_requested()`、
    `register_requested()`、`portable_toggled(bool)`、`search_requested(str)`；
    v2.4 新增 `open_pending_requested(str)`、`open_track_requested(str, str)`；
    v2.5 新增 `ai_query_requested(str)`（AI 语义筛选）与 `cross_dup_requested()`（跨库查重）；
  - v2.4 新增按钮「打开待处理队列」，健康表/查歌表双击与回车激活；`selected_search_target()`
    返回 `(root, rel_path)`；模态期间只记录待执行请求，关闭后交控制器 `_apply_cockpit_request`；
  - v2.5 `set_search_notice` / 过滤结果摘要（`已搜索 N 个在线库 / M 首；离线 X；未扫描 Y；读取失败 Z`）；
    「跨库查重…」只记 pending，驾驶舱关闭后由控制器打开独立 `CrossDupDialog`；
  - 方法：`set_rows`、`update_state`、`set_search_results`、`set_search_notice`、`selected_root`、
    `selected_row`、`selected_search_target`。

### 主窗口与控制器

- `main_window.py`：顶栏「工作台」按钮 → `on_workbench`（v3.0 非模态工作台，见 [WORKBENCH.md](WORKBENCH.md)）、
  「曲库驾驶舱」按钮 → `on_cockpit`；`folder_changed = pyqtSignal(str)` 在 `set_folder` 真正切库完成后 emit；
  `_initial_settings` / `apply_portable_mode` 见第二节；
- `app_controllers.ScanController.on_scan_finished`：扫描成功且 `db` 可用且当前有文件夹时
  自动 `register_library`（失败静默，不挡扫描）；
- `app_controllers.FileOpsController.on_cockpit`：构造对话框并接线——
  - 刷新：`collect_cockpit(current_root=...)`；
  - 登记当前曲库：空目录提示，否则 `register_library`；
  - 移除所选：Yes/No 确认，只移登记，不删任何文件；
  - 打开所选：校验目录，`touch_library`，关闭对话框后 `set_folder(root)`；
  - **v2.4 下钻**：`on_cockpit` 在 `exec()` 内不切库，只把 `open_root/open_pending/open_track`
    记入 `pending` 并在 `accept()` 后调用 `_apply_cockpit_request(req)`：
    扫描中拒绝（提示先停止）；离线/损坏/未扫描分别给出可读提示；切库用 `set_folder(root)`；
    打开待处理 = 切库后调用待处理队列；查歌 = 切库 + `result_table.select_path(abs_path)`，
    不在当前结果表时用 `LibraryDB.read_track(root, rel)` 重建只读 `DetailDialog`，
    **不自动扫描**；切换前校验 `mw._library is db and mw._current_folder == db.root`；
  - **v2.4 诚实空值**：离线/未扫描/读取失败的统计数字显示 `—` 而非 `0`，摘要提示「可统计 N 库」；
  - 便携切换：未选目录警告并回弹复选框；成功则调用 `mw.apply_portable_mode`；
  - 查歌：`query_across_libraries(q, extra_roots=[当前目录])`，填结果表并在日志
    报告命中数 / 离线库 / 读取失败；
  - **v2.5 扩展**（详见 `CROSS_LIBRARY.md`）：`ai_query_requested` → `_cockpit_ai_query`
    （AI 只翻译 filters、主线程写当前库 `ai_cache`、`_CrossQueryWorker` 后台只读过滤）；
    `cross_dup_requested` → pending `cross_dup` → 驾驶舱关闭后 `_open_cross_dup_dialog`；
    逐库隔离只经 `_apply_cross_dup_quarantine` 在对话框关闭后执行。
- **v2.4 便携换机凭据提示**：`main_window._check_portable_ai_key()` 在启动后检查
  `ai_config.key_status()`；`undecryptable` 时显示非阻塞提示条
  （objectName `PortableKeyBar`，含「去填写」「稍后」），按 `key_fingerprint()` 记录在
  `base_config_dir()/portable_key_notice.json`，同一配置指纹每台机器只自动提示一次。

## 六、边界与失败模式

| 情况 | 行为 |
|---|---|
| 已登记曲库目录被拔盘 / 删除 | 健康卡标「离线」，不抛错；跨库查歌记入 `offline` |
| 曲库存在但未扫描 | 标「未扫描」，不创建状态库 |
| 状态库损坏 | 标「读取失败」，跨库查歌记入 `errors`，其他库照常 |
| 当前目录未登记 | 健康卡额外显示「xxx（当前）」，可点「登记当前曲库」 |
| 注册表 JSON 损坏 | 当空表处理，不覆盖文件，直到下次显式登记才重写 |
| 启用便携中途失败 | 指针最后写，失败不会进入半启用状态；已有目标配置不覆盖 |
| U 盘拔出 / 指针失效 | `portable_root()` 返回空串，自动退回本机配置 |
| 关闭便携 | 只删指针，U 盘配置文件保留 |
| 只读介质 / 不可写 | 状态库只读统计正常；需要写注册表/配置时返回失败说明，不影响主流程 |
| 驾驶舱下钻时正在扫描（v2.4） | 拒绝并提示先停止扫描，不切库、不打开对话框 |
| 查歌命中离线/未扫描库（v2.4） | 拒绝下钻并说明原因，不自动创建状态库、不自动扫描 |
| 便携配置换机后 key 解不开（v2.4） | 首次非阻塞提示条 + 「去填写」；同指纹本机只自动提示一次，日志不含 key/密文 |
| 便携模式配置了保险箱且本机无可用 key（v3.0） | `key_status()=="vault_locked"` → `VaultLockedBar` 非阻塞提示；点「解锁」最多 3 次口令，成功后仅会话内存持有；未装 `cryptography` 时按钮禁用并提示「未安装加密组件，改用换机重填」；详见 [PORTABLE_VAULT.md](PORTABLE_VAULT.md) |
| 跨库 AI 语义筛选无在线库 / 未配置 / 缓存命中（v2.5） | 无在线库不调 AI；未配置给提示；缓存命中不重新请求 AI，直接本地过滤；详见 `CROSS_LIBRARY.md` |
| 跨库查重弱/stale/越界/不可写/扫描中/安全模式（v2.5） | 全部拒绝且不改文件；弱同名默认隐藏且禁处置；详见 `CROSS_LIBRARY.md` |

## 七、验证方式

```bash
python tests/test_library_cockpit.py   # 37 项：便携开关/重启复制不覆盖/注册表/健康卡/损坏库/只读不改库/跨库查询
python tests/test_cockpit_ui.py        # 72 项：对话框/顶栏入口/便携 QSettings 迁移/自动登记/控制器接线 + v2.4 诚实空值/下钻信号/只读详情（offscreen）
python tests/test_cross_query.py       # 48 项：v2.5 过滤器等价/目标分类/AI 跨库查询/worker（offscreen 配合 test_cross_ui）
python tests/test_cross_dupes.py       # 22 项：v2.5 跨库重复候选证据分层/只读/stale/上限/取消
python tests/test_cross_ui.py          # 43 项：v2.5 驾驶舱 AI 筛选/跨库查重对话框/逐库隔离拒绝与还原（offscreen）
python tests/run_all.py                # 31 套件全绿
python dev/audit_slots_dynamic.py      # 56 个用户入口无异常（含 on_cockpit / 跨库查重入口）
```

## 八、相关决策

- DEC-013（状态库随曲库走，一个曲库一个库）
- DEC-017（C + E 排 v2.3.0）
- DEC-018（批 6 落地登记：只读健康卡、配置随曲库、本地完成待发版）
- DEC-019（v2.4 驾驶舱下钻 = 模态退出后统一执行；查歌切库 + 只读详情不自动扫描；便携换机提示每机一次）
- DEC-021（v2.5 跨库版：D-06～D-09 按推荐 A；跨库只读查询/查重只读发现 + 逐库处置；详见 `CROSS_LIBRARY.md`）