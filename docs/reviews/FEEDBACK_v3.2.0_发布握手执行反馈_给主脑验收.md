# SonicCheck v3.2.0 发布握手执行反馈（给主脑验收）

> 对应任务书：`docs/tasks/TASK_v3.2.0_发布.md`（P0 Step 4-1 → 5-5）
> 执行时间：2026-12-27 19:33–20:20（UTC+8）
> 执行环境：Windows 本机 `GARRETTFYNN4070`（env `client:1044603:2477613887332906`），PowerShell 7；仓库 `D:\Dev\SoundProject\SonicCheck`
> 执行前基线：`main = 3aebf91`（领先 origin/main 30 个提交）；无 `v3.2.0` tag；工作区只有未跟踪 `docs/skill/`、`ui-design-runs/`
> **一句话结论：Step 4-1 → 5-4 全部通过并已核验；Step 5-5 文档回填完成并已推 origin / github。遗留 1 项待补：AtomGit 第二次 Pull 同步被平台限流，AtomGit `main` 暂停在 `3aebf91`（tag / Release / 附件不受影响）。另如实记录 1 项与本任务无关的 CI 失败（`v3.2.0-ci` 草稿未生成）。**

---

## 一、验收速览（关键 ID）

| 项 | 值 |
|---|---|
| main（推送前 → 推送后） | `3aebf91` → origin / github `3aebf91`；回填提交后 origin / github 现为 `73f69418f443533f6d0e9c628acfbc9bef3bf163` |
| AtomGit main | **`3aebf91`**（回填提交未镜像过去，见 §六-1 待补） |
| tag `v3.2.0` | 附注 tag 对象 `444d56be8b025de312e11392b04ce065af927768` → commit `3aebf91331c44eb52c9983defa194b304993ce3a`（origin / github / atomgit 三端一致） |
| GitHub Release | id **`499497430`**；`published_at 2026-12-27T11:57:10Z`；标题「SonicCheck v3.2.0 —— AI 接入 CLI：机器优先命令行入口与受控写操作」；Latest、Immutable |
| GitHub 资产 | `SonicCheck_v3.2.0_win64.zip`，**209,517,983 bytes**，SHA256 `B88E634DD3B9CBAD26C405D436266EA0151B2E03328D60EA306BCC13E67302B5`，asset id **`951995632`**，state=uploaded，digest 一致 |
| GitHub 直链 | 302 → HTTP 200，content-length `209517983`，content-type `application/octet-stream` |
| AtomGit Release | `release_status=latest`，target `3aebf91331c44eb52c9983defa194b304993ce3a`；附件 attach id **`499677`**（type=attach，209,517,983 bytes，digest 一致） |
| AtomGit 直链 | HTTP 200，content-length `209517983`，content-type `application/zip` |
| 回填提交 | `cebd7b8521e5402e897269c9929a2e484e47d7c1`（发布记录回填）+ `73f69418f443533f6d0e9c628acfbc9bef3bf163`（AtomGit 限流勘误），均已推 origin / github |

---

## 二、按任务书逐项执行结果

| 步骤 | 结果 | 核验证据 |
|---|---|---|
| **Step 4-1** 推送 main（origin + github） | ✅ | `git push origin main`、`git push github main` 成功；`git rev-list --left-right --count origin/main...main` → `0 0`；`ls-remote` origin / github 均为 `3aebf91331c44eb52c9983defa194b304993ce3a` |
| **Step 4-2** 打并推附注 tag `v3.2.0` | ✅ | tag 对象 `444d56be8b025de312e11392b04ce065af927768` → commit `3aebf913…`；origin / github `ls-remote refs/tags/v3.2.0` 与 `^{}` 行均一致；tag 未删除重建 |
| **Step 5-1** GitHub Release 先建草稿 | ✅ | 草稿（draft=true）先行；标题按任务书；正文用改过状态行的 `docs/release/release_notes_v3.2.0.md`（状态行已改「已发布」，全文无「草稿 / 待发布 / 待回填」字样）；发布后回读全文再无上述字样 |
| **Step 5-2** 上传 zip 并用 API 核对 | ✅ | 上传后 `GET /releases/assets/{id}`：id `951995632`，size `209517983`，digest `sha256:b88e634dd3b9cbad26c405d436266ea0151b2e03328d60ea306bcc13e67302b5`，state `uploaded`，content_type `application/zip` —— 全部一致后才进 5-3 |
| **Step 5-3** Publish（`--latest`）并核验直链 | ✅ | PATCH draft=false 返回 200，`published_at 2026-12-27T11:57:10Z`；`GET /releases/latest` → id `499497430`（确认 Latest）；`GET /releases/tags/v3.2.0` → `immutable=true`，assets 仅 1 个附件；直链 `https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip` HEAD：302 → HTTP 200，content-length `209517983`，content-type `application/octet-stream` |
| **Step 5-4** AtomGit 同步 + 上架 | ✅（首次同步与上架完成） | ① 仓库镜像 → Pull →「立即同步」：`main` 到 `3aebf913…`，tag `v3.2.0` 到 `444d56b` → `3aebf91`（`ls-remote` 核验）；② 临时经典令牌（仅「项目 读写 / Repository 读写」，其余权限全禁）创建 Release：`release_status=latest`，`target_commitish=3aebf913…`；③ 上传同名附件：attach id `499677`，type=attach，size `209517983`，digest 一致；④ 直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip` HEAD：HTTP 200，content-length `209517983`，content-type `application/zip`；⑤ 临时令牌已删除并确认旧令牌 401 |
| **Step 5-5** 文档回填 + 最终提交推送 | ✅（1 处待补） | 回填 5 个文件（见 §七），自检 `test_ai_cli_protocol.py` 156/156、`test_theme_review_fixes.py` 54/54 均 exit 0；提交 `cebd7b8`、`73f6941` 已推 origin + github；**AtomGit 第二次 Pull 同步被限流 → 待补**（见 §六-1） |

---

## 三、基线核对（任务书 §2，9 项全部一致后才开工）

| 项 | 结果 |
|---|---|
| 分支 / 工作区 | `main`，已跟踪文件无改动；`git status --short` 仅 `?? docs/skill/`、`?? ui-design-runs/` ✅ |
| 本地提交 | HEAD 主题 `docs(v3.2.0): 添加发布任务书 TASK_v3.2.0_发布.md（Step 4-5 交接新会话执行）`，其下依次 `748e558` → `29d3d7b` → `8a980cd` → `5c984d5` ✅ |
| 领先 origin/main | `0  30` ✅ |
| tag | 最新 `v3.1.0`；`v3.2.0` 不存在 ✅ |
| 版本号 | `main_window.py`、`cli/runtime.py` 均为 `3.2.0` ✅ |
| 发布包 | `dist\SonicCheck_v3.2.0_win64.zip`，209,517,983 bytes，SHA256 `B88E634D…67302B5` ✅（**未重打包、未换包**） |
| 发布包结构 | 顶层只有 `SonicCheck.exe`、`_internal/`、`SonicCheckCLI/` ✅ |
| 发布说明 | `docs/release/release_notes_v3.2.0.md` 存在，状态行「草稿，未发版」，下载表已填字节数与 SHA256 ✅ |
| 远端是否有 v3.2.0 | GitHub 上无 v3.2.0 release；AtomGit 无 v3.2.0 release ✅ |

---

## 四、红线遵守情况

- **Gitee 未推、未发**（全程未触碰）。
- **未删任何既有 tag / Release**；`v3.2.0` 附注 tag / Release 一次成型，没有重建。
- **CI 的 `v3.2.0-ci` 草稿**：本次推 tag 后 CI 失败，**草稿本身未生成**，未发布也未删除（见 §六-2）。
- **凭据**：全程未打印、未落盘任何 token；GitHub 设备流临时令牌发布后撤销并验证旧令牌 401；AtomGit 临时经典令牌已删并验证 401；剪贴板已清空、临时文件已清。
- **不改代码、不改版本号、不重打包**；`docs/skill/`、`ui-design-runs/` 始终未入库；`git add` 均显式列文件。

---

## 五、偏离与替代（唯一一处：GitHub 操作通道）

- **环境事实**：本机没有 `gh` CLI；且 `github.com` 主站 DNS 解析到不可达 IP（`20.6.7.17`），直连超时。
- **替代做法**：对 `github.com` / `api.github.com` 用 `--resolve` 指向可达 IP 完成 **设备流 OAuth 授权**；随后用 **GitHub REST API 等效完成** `gh release create --draft`（5-1）、`gh release upload`（5-2）、`gh release edit --draft=false --latest`（5-3）与全部回读核验。流程与顺序、核对点完全按任务书，**未跳过草稿先行与资产核对**。
- 发布后立刻撤销该临时令牌（DELETE 应用 token → 204），旧令牌访问 `/user` → 401。

---

## 六、卡点与未决项（请主脑裁决）

### 1. AtomGit 第二次 Pull 同步被平台限流 —— **唯一待补项**
- 回填提交 `cebd7b8`、`73f6941` 推 origin / github 后，回 AtomGit「仓库镜像 → Pull → 立即同步」准备再次同步，页面提示 **「请勿频繁操作，请108分钟后再试」**（约 20:14 触发，冷却约至 **22:02**）。
- 现状：AtomGit `main` 仍为 `3aebf91`（第一次同步时的值）；**tag `v3.2.0` → `444d56b` → `3aebf91`、Release（latest）与附件（attach id 499677）均已核验，不受影响**。
- 文档已**如实标注**「限流待补」（`handoff/INDEX.md`、`ROADMAP`、任务书 §7），没有写「三端一致」。
- 收口办法：22:02 后在 AtomGit「项目设置 → 仓库镜像 → Pull → 立即同步 → 确定」，核对 `git ls-remote https://atomgit.com/probe427/SonicCheck.git refs/heads/main` == `73f69418f443533f6d0e9c628acfbc9bef3bf163`，再把文档里的「待补」改成已同步（需一个小 docs 提交）。

### 2. 推 tag 后 CI 失败（与本次发布无关，只记录未修）
- GitHub Actions：`build`（run `52102298094`）与 `tests`（run `52102258581`）均失败。
- 直接原因：`.gitignore` 的 `*.spec` 规则使 `SonicCheck.spec`、`SonicCheckCLI.spec` **未入库**，CI 检出后缺文件，`test_ai_cli_protocol.py` 3 项失败。
- 结果：任务书提到的 `v3.2.0-ci` 草稿**未生成**。未修改任何 CI/代码。

### 3. 无其他卡点
- 基线 9 项一致；Step 4-1 → 5-4 一次通过；发布包 SHA256、asset size/digest、直链 content-length 均与定稿值一致。

---

## 七、文档回填清单

| 文件 | 改动 | 提交 |
|---|---|---|
| `docs/release/release_notes_v3.2.0.md` | 状态行补 Release id / published_at / attach id；下载区补 id、asset id、直链实测；「已知边界」补 ids | `cebd7b8` |
| `docs/handoff/INDEX.md` | 「当前已发布版本」切 v3.2.0（v3.1.0 记「上一已发布」）；「推送状态」补三端结果；续十五标题标「已被续十六更新」；末尾追加「四（续十六）v3.2.0 已发布状态」表（在办批次 / 提交 / GitHub Release / 国内镜像 / 推送状态 / 下一步） | `cebd7b8`；限流表述由 `73f6941` 修正 |
| `docs/tasks/ROADMAP_v3.1.1-v3.2.0.md` | 开头状态行改「**v3.2.0 已发布（2026-12-27）**…v0.18」；§1.8 Step 4–5 标完成并补 id；变更记录追加 v0.18 | `cebd7b8`；限流表述由 `73f6941` 修正 |
| `docs/tasks/BACKLOG.md` | 顶部追加「v3.2.0 已发布增量（2026-12-27）」；**BL-009 / BL-026** 状态改 `已闭环 @v3.2.0（已发布）` | `cebd7b8` |
| `docs/tasks/TASK_v3.2.0_发布.md` | 状态行改「已完成（2026-12-27）」；§7 执行记录逐项填实际值；卡点补 ③ AtomGit 限流待补 | `cebd7b8`；`73f6941` 补正 |
| `README.md` | 无需改动（核对已是 v3.2.0 下载表与 AtomGit 国内镜像链接） | — |

> 注：`docs/reviews/FEEDBACK_v3.2.0_发布握手执行反馈_给主脑验收.md`（本文件）为未跟踪文件，**未提交 git**，待验收后再决定是否入库。

---

## 八、请主脑验收 / 裁决的问题

1. **是否认可 v3.2.0 发布主链闭环**：GitHub Release（id `499497430`，asset `951995632`）、AtomGit Release（attach `499677`）、tag `v3.2.0`、文档回填（`cebd7b8` + `73f6941`）均按任务书核验通过；仅剩 AtomGit 回填提交镜像待冷却后补同步。
2. **AtomGit 待补的收口方式**是否认可：22:02 冷却结束后再点一次「立即同步」→ 核对 `ls-remote main == 73f6941` → 小 docs 提交把「限流待补」改为已同步并推 origin / github（仍受同一限流影响的是 AtomGit 该小提交本身，预计届时可再同步）。
3. **CI 的 `*.spec` 未入库问题**（导致 `test_ai_cli_protocol.py` CI 3 项失败、`v3.2.0-ci` 草稿未生成）是否单独立项修复（例如：`.gitignore` 放行两个 spec 或 CI 改为构建时生成）。
4. **下一步做什么**（供主脑排期参考）：BL-008（二态→六态契约迁移）、BL-027（`test_theme_p2d.py` 偶发退出崩溃）、BL-022（internal 分支记忆回写）、BL-005（`plan dedupe` / `plan tag-write` 后置）；以及上面的 CI 修复是否插队。

---

## 附录：复核入口（只读）

- 本地：`git -C D:\Dev\SoundProject\SonicCheck log --oneline -3` → `73f6941` / `cebd7b8` / `3aebf91`；`git status --short -b` → 仅 `?? docs/skill/`、`?? ui-design-runs/`
- 三端 main：`git ls-remote origin refs/heads/main`、`git ls-remote github refs/heads/main`（均 `73f6941…`）；`git ls-remote https://atomgit.com/probe427/SonicCheck.git refs/heads/main`（`3aebf91…`，待补）
- tag：`git ls-remote … refs/tags/v3.2.0*` → `444d56be8b025de312e11392b04ce065af927768` / `3aebf913…`
- GitHub API：`GET https://api.github.com/repos/GarrettFynn/SonicCheck/releases/tags/v3.2.0`；`GET …/releases/latest`（id `499497430`）
- GitHub 直链：`https://github.com/GarrettFynn/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip`
- AtomGit 直链：`https://atomgit.com/probe427/SonicCheck/releases/download/v3.2.0/SonicCheck_v3.2.0_win64.zip`
- 任务书执行记录：`docs/tasks/TASK_v3.2.0_发布.md` §7；交接表：`docs/handoff/INDEX.md` 四（续十六）