# 任务书：SonicCheck v3.2.0 发布（P0 Step 4–5：推送 + 发布 + 回填）

> 状态：**已完成（2026-12-27；待补项 2026-12-27 23:57 清零）**（用户 2026-12-27 已明确批准「推送并发布」；Step 4-1 → 5-5 已按顺序全部执行完毕，实际值见文末 §7 执行记录；AtomGit 二次同步已到位，2026-12-28 收口提交把「限流待补」表述改为已同步并把两个打包 spec 入库）
> 关联文档：`docs/release/release_notes_v3.2.0.md`（已发布）、`docs/tasks/ROADMAP_v3.1.1-v3.2.0.md` §1.8（v0.19）、`docs/handoff/INDEX.md` 续十六
> ⚠️ 本任务含**不可逆操作**：推送 tag、Publish GitHub Release（发布后不可变）。每一步先核对再动手；任何一项与基线不符就停下汇报，不要凭猜测重试。

---

## 0. 目标（一句话）

把已本地提交并打完包的 **v3.2.0** 推到 `origin` / `github`、打附注 tag `v3.2.0`、GitHub Release **草稿先行** → 上传 `SonicCheck_v3.2.0_win64.zip` → 用 API 核对大小 / SHA256 → **Publish** → AtomGit 镜像同步并上架同名附件 → 回填发布说明 / handoff / ROADMAP / BACKLOG / 任务书 → 提交并推送 → 核对三端一致。

**背景（已知事实，不必重新调研）**：v3.2.0 = AI 接入 CLI（`SonicCheckCLI` 18 命令、26 错误码、受控写操作闭环、GUI 五处写入口切服务层并共用写锁）+ 并入的 v3.1.1 两项（便携模式入口 BL-026、主题对比度 BL-009）。原 v3.1.1 **不单独发版**，不打 `v3.1.1` tag。v3.2.0 的 Step 1–3（版本号、README / 使用说明、发布说明草稿、门禁、重打包、冻结冒烟）已完成，本任务书只做 Step 4–5。

---

## 1. 环境与路径

| 项 | 值 |
|---|---|
| 机器 | Windows 本地 `GARRETTFYNN4070`（env `client:1044603:2477613887332906`），PowerShell 7 |
| 仓库 | `D:\Dev\SoundProject\SonicCheck` |
| Python | `C:\Program Files\Python311\python.exe` |
| 测试环境变量 | `$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'` |
| 远端 | `origin` = 华为云 CodeHub（代码）、`github` = `git@github.com:GarrettFynn/SonicCheck.git`（Release 主渠道）、`gitee` **弃用不推**（DEC-020） |
| GitHub 仓库 | `https://github.com/GarrettFynn/SonicCheck` |
| AtomGit 仓库 | `https://atomgit.com/probe427/SonicCheck`（同 `gitcode.com/probe427/SonicCheck`；GitHub → AtomGit Pull 镜像） |
| 禁入库 | `docs/skill/`、`ui-design-runs/`（未跟踪，**绝不 `git add -A`**） |
| 提交规范 | `git add` 显式列文件；message 写进 UTF-8 无 BOM 临时文件后 `git -C $root commit -F <文件>` |

---

## 2. 基线（开工前逐项核对，任何一项对不上 → 停下问用户）

| 项 | 期望值 | 核对方式 |
|---|---|---|
| 分支 / 工作区 | 当前分支 `main`，已跟踪文件无改动；`git status --short` 只出现 `?? docs/skill/`、`?? ui-design-runs/` | `git -C $root status --short -b` |
| 本地提交 | `HEAD` 主题为 `docs(v3.2.0): 添加发布任务书 TASK_v3.2.0_发布.md（Step 4-5 交接新会话执行）`；其下依次 `748e558` → `29d3d7b` → `8a980cd` → `5c984d5`（若执行时 HEAD 已在其上，只能是文档提交） | `git -C $root log --oneline -5` |
| 领先 origin/main | `0  30`（`git rev-list --left-right --count origin/main...main`） | 同左 |
| tag | 最新 `v3.1.0`；`git tag --list v3.2.0` 为空 | `git -C $root tag --list` |
| 版本号 | `main_window.py:72` `APP_VERSION = "3.2.0"`；`cli/runtime.py:24` `_FALLBACK_APP_VERSION = "3.2.0"` | `Select-String -Path main_window.py,cli\runtime.py -Pattern 'VERSION = "3\.2\.0"'` |
| 发布包 | `dist\SonicCheck_v3.2.0_win64.zip` 存在；**209,517,983 bytes**；SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5` | `Get-Item` / `Get-FileHash -Algorithm SHA256` |
| 发布包结构 | zip 顶层只有 `SonicCheck.exe`、`_internal/`、`SonicCheckCLI/`（`SonicCheckCLI/SonicCheckCLI.exe` + `SonicCheckCLI/_internal/`） | `[IO.Compression.ZipFile]::OpenRead(...)` 看顶层条目 |
| 发布说明 | `docs\release\release_notes_v3.2.0.md` 存在，状态行「草稿，未发版」；下载表已填 209,517,983 bytes 与 SHA256 | 打开前 40 行 |
| 远端是否有 v3.2.0 | GitHub：`gh api repos/GarrettFynn/SonicCheck/releases/tags/v3.2.0` 应 404；`gh release list -R GarrettFynn/SonicCheck` 无 v3.2.0 正式发布 | gh CLI 或 GitHub API |

> 若 zip 缺失或 SHA256 不符：**停止汇报**，不要自行重打包 / 重算 hash（资产已定稿，换包须用户重新批准）。

---

## 3. 红线和禁止事项

1. **不改代码、不改版本号、不重打包、不重打 zip**——当前 `dist\SonicCheck_v3.2.0_win64.zip` 就是定稿资产。
2. **tag `v3.2.0` 一旦推送不可删除重建**（DEC-010：tag 永不复用）；不推 `gitee`；不删任何既有 tag / Release。
3. **GitHub Release 必须草稿先行、核对附件后再 Publish**：Release 不可变，发布后不能补传 / 改正文（v2.5.0 曾因不可变发布漏传附件，只能升 2.5.1 补档）。
4. **不发布 CI 草稿**：推 tag 后 CI 会自动建 `v3.2.0-ci` 草稿（只含 GUI 的 `SonicCheck_v3.2.0_win64_CI.zip`），那是双轨对照产物，**不要动它、不要发布它**。CI 若因已知 BL-027（`test_theme_p2d.py` 退出阶段偶发崩溃）失败，与本任务无关，记录即可。
5. **不 `git add -A`**；`docs/skill/`、`ui-design-runs/` 不入库。
6. **凭据**：不打印、不落盘 token；遇到登录 / 2FA / 授权验证码用用户接管工具（`interaction_request_action`，标题简短说明要用户做什么）；临时令牌用完删除并确认失效。
7. 任何一步结果与预期不符（大小 / SHA256 / HTTP 状态码 / commit SHA）→ 停下如实汇报，不「再试一次碰碰运气」。

---

## 4. 分步执行（按顺序，每步带验收）

### Step 4-1 推送 main（origin + github）

```powershell
$root = 'D:\Dev\SoundProject\SonicCheck'
git -C $root push origin main
git -C $root push github main
git -C $root rev-list --left-right --count origin/main...main   # 期望 0  0
git -C $root ls-remote github refs/heads/main                  # 期望 SHA == 本地 main
git -C $root log --oneline -1
```

**验收**：两条 push 成功；`origin/main...main` 为 `0  0`；github main 与本地 main 同 SHA。

### Step 4-2 打附注 tag `v3.2.0` 并推送

```powershell
git -C $root tag -a v3.2.0 -m "SonicCheck v3.2.0 —— AI 接入 CLI：机器优先命令行入口与受控写操作"
git -C $root rev-parse "v3.2.0^{commit}"        # 期望 == main SHA
git -C $root push origin v3.2.0
git -C $root push github v3.2.0
git -C $root ls-remote origin "refs/tags/v3.2.0*"
git -C $root ls-remote github "refs/tags/v3.2.0*"
```

**验收**：`v3.2.0^{commit}` == main SHA；两边 `ls-remote` 都能看到 tag（附注 tag 有 `^{}` 行）。

> 推 github tag 后 `.github/workflows/build.yml` 会跑：下载 ffmpeg → `run_all.py` → PyInstaller GUI → 建 `v3.2.0-ci` 草稿挂 `SonicCheck_v3.2.0_win64_CI.zip`。**等它跑完看结果，但不要发布 / 删除该草稿**（可用 `gh run list -R GarrettFynn/SonicCheck -L 3` 看）。

### Step 5-1 GitHub Release 草稿（先备好正文）

**工具**：优先 GitHub CLI（`gh`，先 `gh auth status` 确认登录；未登录 / 无 `gh` 则用 GitHub API 或 GitHub 插件）。登录态不足时走设备码 / 用户接管，**不要**问用户要明文 token 写进命令历史。

**5-1a. 先改本地发布说明的状态行与下载区（草稿阶段就能确定的事实）**

编辑 `docs\release\release_notes_v3.2.0.md`：
- 顶部状态行「草稿，未发版……**待打包、冻结冒烟、门禁复跑、用户批准推送与发布后，回填『📥 下载』区并把本行改为『已发布』」→ 改为：**已发布**（v3.2.0，2026-12-27；GitHub Release id / 时间在 5-3 后补到本文件与 handoff）。
- 「📥 下载」区：
  - GitHub Release 一行改为：`[v3.2.0](https://github.com/GarrettFynn/SonicCheck/releases/tag/v3.2.0)`
  - AtomGit 一行**在 5-4 核验直链之后再写死**；建草稿时的正文里只保留一句「AtomGit 国内镜像：https://atomgit.com/probe427/SonicCheck/releases （同名附件）」，不要写未核验的 attach id / 直链实测结果。
- 正文中不要出现「草稿」「待发布」「待回填」字样（发布后不可改正文）。

**5-1b. 建草稿**

```powershell
gh release create v3.2.0 --draft `
  --title "SonicCheck v3.2.0 —— AI 接入 CLI：机器优先命令行入口与受控写操作" `
  --notes-file "D:\Dev\SoundProject\SonicCheck\docs\release\release_notes_v3.2.0.md" `
  -R GarrettFynn/SonicCheck
```

**验收**：`gh release list -R GarrettFynn/SonicCheck` 出现 `Draft` 状态的 `v3.2.0`；`gh api repos/GarrettFynn/SonicCheck/releases/tags/v3.2.0 --jq '{id,draft,tag_name,name}'` → `draft: true`；记下 **release id**。

### Step 5-2 上传正式资产到草稿并核对（不通过不 Publish）

```powershell
gh release upload v3.2.0 "D:\Dev\SoundProject\SonicCheck\dist\SonicCheck_v3.2.0_win64.zip" -R GarrettFynn/SonicCheck
gh api repos/GarrettFynn/SonicCheck/releases/tags/v3.2.0 --jq '{id,draft,assets:[.assets[]|{id,name,size,state,digest}]}'
```

**验收（必须逐项相符）**：
- `draft: true`
- 草稿里**恰好 1 个**资产：`name = SonicCheck_v3.2.0_win64.zip`
- `size = 209517983`
- `state = uploaded`
- `digest = sha256:b88e634dd3b9cbad26c405d436266ea0151b2e03328d60ea306bcc13e67302b5`（API 返回小写）
- 记下 **asset id**

**不符处理**：`draft=true` 时可用 `gh release delete-asset v3.2.0 SonicCheck_v3.2.0_win64.zip -R GarrettFynn/SonicCheck` 删掉重传；仍不符 → 停止汇报。**切勿在附件不对时 Publish**。

### Step 5-3 Publish（不可逆）

```powershell
gh release edit v3.2.0 --draft=false --latest -R GarrettFynn/SonicCheck
gh api repos/GarrettFynn/SonicCheck/releases/tags/v3.2.0 --jq '{id,draft,published_at,tag_name,immutable,assets:[.assets[]|{id,name,size,state,digest}]}'
gh release view v3.2.0 -R GarrettFynn/SonicCheck
curl.exe -sI -L "https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip" | Select-String -Pattern '^HTTP/|content-length|content-type'
```

**验收**：`draft=false`、`published_at` 非空、`immutable=true`（若 API 返回该字段）、`gh release view` 标 Latest；直链最终 `HTTP/2 200`、`content-length: 209517983`、`content-type` 为 zip / octet-stream。
若本次用了临时 GitHub 授权（device flow / 临时 token），**发布核验完成后撤销并确认旧令牌 401**（v3.1.0 同样做法）。

### Step 5-4 AtomGit 镜像同步与上架（手工）

1. 在 AtomGit 仓库 `https://atomgit.com/probe427/SonicCheck`（同 `gitcode.com/probe427/SonicCheck`）**手动触发 Pull 镜像同步**（按 v3.1.0 做法，见 `docs\handoff\INDEX.md`「国内镜像（AtomGit）」行）。
2. 同步完成后核对：

```powershell
git ls-remote https://atomgit.com/probe427/SonicCheck.git refs/heads/main "refs/tags/v3.2.0*"
```

期望：`main` == 本地 main SHA；能看到 `v3.2.0` tag。

3. 按 v3.1.0 同样做法用 AtomGit OpenAPI 创建并发布 v3.2.0 Release（`release_status=latest`、target = main commit、正文同 GitHub Release 正文），再上传同名附件 `SonicCheck_v3.2.0_win64.zip`（单附件上限 2GB，需手工上传；API 令牌命名 `soniccheck-v320-release-temp`，用完删除并确认 401）。记下 **attach id / Release 信息**。
4. 核验直链：

```powershell
curl.exe -sI "https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip" | Select-String -Pattern '^HTTP/|content-length|content-type'
```

期望：`HTTP 200`、`content-length: 209517983`、`content-type: application/zip`。

> 若 AtomGit 镜像同步或上架失败：**不回滚 GitHub 发布**；如实记录卡点与已完成事实，在文档里只写已核验的结果，剩余项标「待补」。

### Step 5-5 回填文档 → 提交 → 再推送

**只改记录事实的文档，不动任何代码 / 测试 / zip**：

1. `docs\release\release_notes_v3.2.0.md`：状态行补 Release id 与发布时间；「📥 下载」区补 GitHub Release 链接、Release id、asset id、AtomGit 直链实测结果与 attach id；「⚠️ 已知问题与边界」里正式发版 zip 行的「（Release id / asset id / AtomGit attach id 发布后回填）」→ 实际值。
2. `docs\handoff\INDEX.md`：
   - 顶部「四（续）」的「当前已发布版本」行更新为 **v3.2.0**（保留 v3.1.0 为「上一已发布」，写清 Release id / published_at / tag→commit / 资产 bytes+SHA256+asset id / AtomGit attach id / 直链实测）；
   - 「推送状态」行补 v3.2.0 的推送三端结果；
   - 续十五标题尾部加「已被续十六更新」；
   - 末尾追加「## 四（续十六）、v3.2.0 已发布状态（2026-12-27）」表（项：在办批次 / 提交 / GitHub Release / 国内镜像 / 推送状态 / 下一步）。
3. `docs\tasks\ROADMAP_v3.1.1-v3.2.0.md`：开头状态行改为「**v3.2.0 已发布（2026-12-27）**……v0.18」；§1.8 的 Step 4–5 标完成并补 Release id / asset id / attach id；变更记录追加 v0.18 行。
4. `docs\tasks\BACKLOG.md`：顶部追加一行「v3.2.0 已发布增量」；BL-009 / BL-026 状态 `已闭环 @v3.2.0（并入 v3.2.0，代码已落、未发版）` → `已闭环 @v3.2.0（已发布）`。
5. `docs\tasks\TASK_v3.2.0_发布.md`（本文件）：状态行改「已完成（2026-12-27）」，文末「执行记录」补实际值。
6. `README.md`：核对下载区与 AtomGit 直链已是 v3.2.0（Step 1 已写，正常不用改；如实际链接有变才改，改了要跑 `tests\test_theme_review_fixes.py`）。

**改完自检（纯文档也跑一次，快）**：

```powershell
$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONIOENCODING='utf-8'
& 'C:\Program Files\Python311\python.exe' tests\test_ai_cli_protocol.py     # 期望 156/156
& 'C:\Program Files\Python311\python.exe' tests\test_theme_review_fixes.py  # 期望 54/54
```

**提交与推送**：

```powershell
git -C $root add docs/release/release_notes_v3.2.0.md docs/handoff/INDEX.md docs/tasks/ROADMAP_v3.1.1-v3.2.0.md docs/tasks/BACKLOG.md docs/tasks/TASK_v3.2.0_发布.md README.md
git -C $root commit -F <utf8 无 BOM 的 message 文件>     # 建议主题：docs(v3.2.0): 发布记录回填（GitHub Release / AtomGit / handoff 续十六）
git -C $root push origin main
git -C $root push github main
```

然后再次在 AtomGit 触发 Pull 同步，核对 `git ls-remote https://atomgit.com/probe427/SonicCheck.git refs/heads/main` == 本地 main。

---

## 5. 交付回报（给用户，简洁分点）

- main 推送结果与 SHA（origin / github / atomgit 三端一致）
- tag `v3.2.0` → commit SHA（附注 tag 对象 SHA）
- GitHub Release：id / published_at / 标题 / 资产名 / bytes / SHA256 / asset id / 直链 HEAD 结果 / Latest 状态 / CI 草稿状态
- AtomGit：同步是否完成 / Release 状态 / attach id / 直链 HEAD 结果
- 回填提交 SHA 与推送结果
- 卡点与未完成项（如有，如实写，不要包装成已完成）
- **不要输出任何 token、凭据、Authorization 头**

---

## 6. 现成事实速查

| 项 | 值 |
|---|---|
| 发布包 | `D:\Dev\SoundProject\SonicCheck\dist\SonicCheck_v3.2.0_win64.zip` |
| 包大小 | 209,517,983 bytes（≈199.8 MiB） |
| SHA256 | `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5` |
| 包内顶层 | `SonicCheck.exe`、`_internal/`、`SonicCheckCLI/`（`SonicCheckCLI.exe` + `_internal/`） |
| 版本不变量 | `APP_VERSION=3.2.0`、`ENGINE_VERSION=1`、`SCHEMA_VERSION=6`、`core/analyzer.py` 零改动 |
| 上一已发布 | v3.1.0：GitHub Release id `494872861`，tag `v3.1.0` → `c24bdeb`，资产 185,892,439 bytes / SHA256 `F725DBE1…5D327D`，asset id `929066694`；AtomGit attach id `479530` |
| 发布说明 | `docs\release\release_notes_v3.2.0.md`（草稿） |
| 门禁现状 | `run_all.py` 60/61（唯一失败为已知 BL-027：`test_theme_p2d.py` 断言 22/22 全过后退出阶段崩溃，单跑 22/22 exit 0）；`test_ai_cli_frozen.py` 41/41；`dev/audit_slots_dynamic.py` 60 入口无异常 |
| 合并说明 | v3.1.1 并入 v3.2.0 一次发布，不打 `v3.1.1` tag |
| 冻结冒烟 | AC-P4-1 已通过：zip 解压到中文 + 空格路径、从 `C:\` 跑 `doctor --dir` / `scan` / `query` / `report` / `export` / `duplicates` / `sentinel` / `plan rename → show-plan → apply --confirm → undo --confirm` / 旧 `SonicCheck.exe --scan` 均正常 |

---

## 7. 执行记录（执行者填）

| 项 | 实际值 |
|---|---|
| 执行时间 | 2026-12-27 19:33–20:15（UTC+8） |
| 执行前 main SHA | `3aebf91331c44eb52c9983defa194b304993ce3a`（`3aebf91`；领先 origin/main 30 个提交） |
| main 推送后 | origin `3aebf91331c44eb52c9983defa194b304993ce3a` / github `3aebf91331c44eb52c9983defa194b304993ce3a` / atomgit `3aebf91331c44eb52c9983defa194b304993ce3a`（三端一致） |
| tag `v3.2.0` | 附注 tag 对象 `444d56be8b025de312e11392b04ce065af927768` / 指向 commit `3aebf91331c44eb52c9983defa194b304993ce3a`（origin / github / atomgit 均见 `refs/tags/v3.2.0` 与 `^{}` 行） |
| GitHub Release | id `499497430` / `published_at 2026-12-27T11:57:10Z` / 标题 `SonicCheck v3.2.0 —— AI 接入 CLI：机器优先命令行入口与受控写操作` / 资产 `SonicCheck_v3.2.0_win64.zip` 209,517,983 bytes、SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`、asset id `951995632`（state=uploaded、digest 一致）/ 直链 HEAD 302 → HTTP 200、Content-Length 209517983、Content-Type `application/octet-stream` / Latest、Immutable / 临时设备流令牌发布后已撤销（旧令牌 401） |
| CI 草稿 `v3.2.0-ci` | 未生成：推 tag 后 build（run 52102298094）与 tests（run 52102258581）均失败，失败套件 `test_ai_cli_protocol.py` 3 项（`SonicCheckCLI.spec` / `SonicCheck.spec` 因 `.gitignore` 的 `*.spec` 未入库、CI 检出缺文件）；2026-12-28 已修：`.gitignore` 放行 `!SonicCheck.spec` / `!SonicCheckCLI.spec`，两个打包 spec 随版本库保存 |
| AtomGit | 同步完成（`main` `3aebf91331c44eb52c9983defa194b304993ce3a`、tag `v3.2.0` → `444d56be8b025de312e11392b04ce065af927768` → commit `3aebf91331c44eb52c9983defa194b304993ce3a`）/ Release 已发布（`release_status=latest`，target `3aebf91331c44eb52c9983defa194b304993ce3a`）/ attach id `499677`（type=attach、209,517,983 bytes、digest `sha256:b88e634dd3b9cbad26c405d436266ea0151b2e03328d60ea306bcc13e67302b5` 一致）/ 直链 HTTP 200、Content-Length 209517983、`application/zip`；临时经典令牌 `soniccheck-v320-release-temp` 已删（旧令牌 401） |
| 回填提交 | `cebd7b8521e5402e897269c9929a2e484e47d7c1`（`docs(v3.2.0): 发布记录回填（GitHub Release / AtomGit / handoff 续十六）`）+ `73f69418f443533f6d0e9c628acfbc9bef3bf163`（AtomGit 限流勘误）均已推 origin / github；收口提交（2026-12-28：两个打包 spec 入库 + 「限流待补」表述收口 + 两份反馈入库）见 `git log` |
| 卡点 | ① 环境无 gh CLI、且 github.com 主站 DNS 指向不可达 IP（20.6.7.17），改用 `--resolve` 可用 IP 完成设备流授权并以 GitHub REST API 完成草稿 / 上传 / Publish / 核验（等效 `gh release` 流程），发布后撤销令牌并验证 401；② CI build / tests 失败（见上，`.gitignore` 的 `*.spec`），`v3.2.0-ci` 草稿未生成——2026-12-28 已修：`.gitignore` 放行两个打包 spec 入库；③ AtomGit 第二次 Pull 同步被平台限流「请勿频繁操作，请108分钟后再试」（冷却约 2 小时）——**已解决**：2026-12-27 23:57 手动「立即同步」成功，AtomGit `main` = `73f69418f443533f6d0e9c628acfbc9bef3bf163`，四端一致（收口提交推送后需再同步一次）；④ 其余步骤无卡点 |
