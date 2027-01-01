# TASK_BL-010-CLOSE：BL-010 收尾小批（Fynn PACT 首发验证收口）

> 状态：**v1.0，已执行并回填（2027-01-02；主脑席自验通过，待所有者确认）**（批准 = 在新对话粘贴 §9 启动指令，或所有者回复「开始」）
> 任务来源：所有者 2027-01-02「按你推荐来」，批准把三项收尾打包成一个「BL-010 收尾小批」交主脑席执行
> 基线（2027-01-02 顾问席只读实测）：`main` @ `ffa55fc55b152d7b465f9f1209bdcca856f600dc`；工作区仅 `docs/skill/`、`ui-design-runs/` 两个未跟踪目录（本任务书落盘后新增第三个未跟踪文件，属预期）。**执行第一步一律重新 `git rev-parse HEAD` + `git status --short` 锁定，不凭本文件写死状态**
> 角色分工：主脑席（执行对话）= 执行 + 自验；豆包办公原对话 = 顾问席（只读）；霏霏 = 所有者（拍板、授权）
> 性质：纯文档低风险批（代码零改动），按 Fynn PACT D02/D10 走精简流程；不设新的强制复核门，顾问席只读确认由所有者按需触发

---

## 1. 目标与非目标

### 目标（四项，全部是文档）

1. `docs/tasks/BACKLOG.md` BL-010 行（现第 104 行）：两处「已实现（本地验收通过，未提交）」更新为已提交 `ffa55fc` 口径。
2. `docs/tasks/TASK_BL-010_对比表路径消歧.md`：状态行（第 3 行）更新为已提交推送；§13.9 第一条遗留改为已完成；追加 §13.10 提交推送与收尾记录。**§1–§12 正文规格逐字不动。**
3. `docs/handoff/INDEX.md`：文末追加「续三十三」一节（格式照续三十二），登记 BL-010 完成与本收尾小批；旧内容逐字不动。
4. 主库《Fynn PACT 决策簿》：决策表追加 PDEC-0107 一行 + 修订记录追加一行（只追加，旧行逐字不动）；本任务书 §7 回填执行记录。

### 非目标（全部不做）

- 不改任何代码 / 测试 / 版本常量；不重打全量套件（纯文档批，目标套件快检即可）。
- 不打 tag、不发版、不推 gitee；`docs/skill/`、`ui-design-runs/` 永不入库、不修改。
- 不混入历史清账项：决策簿中央库正本 / 创作库副本同步、`第三方skill登记.md`、ZCode 副本——仍另开小授权。
- 不手动对主库执行任何 git 命令（主库有「全部项目自动备份」计划任务按既有节律自动 add -A + commit + push，写入即由其接管）。
- 不顺手改范围外任何文档（发现只登记）。

## 2. 白名单与禁区

**只允许改动以下 5 个文件（4 个在仓库、1 个在主库）：**

| 文件 | 允许的改法 |
|---|---|
| `docs/tasks/BACKLOG.md` | 仅第 104 行内两处替换（§3.1）；其余条目与顶部增量块不动 |
| `docs/tasks/TASK_BL-010_对比表路径消歧.md` | 仅第 3 行状态行、§13.9 第一条、追加 §13.10（§3.2）；§1–§12 不动 |
| `docs/handoff/INDEX.md` | 仅文末追加「续三十三」（§3.3）；旧行不动 |
| `D:\ObsidianVault\100 规则&配置\两库规则\Fynn PACT 决策簿.md` | 仅追加 PDEC-0107 行与修订记录行（§3.4）；旧行不动；不手动 git、不同步中央库 / 创作库 |
| `docs/tasks/TASK_BL-010-CLOSE_收尾小批.md`（本文件） | 仅 §7 回填 + 状态行回写；正文规格不动 |

**禁区**：上表之外的一切文件；任何 git 写命令（§8 授权点除外）；主库 `.obsidian`；DSH 任何目录。

## 3. 精确编辑规格（锚点均从源文件复制，替换用 replace-pairs.ps1，命中≠1 即停）

### 3.1 BACKLOG.md 第 104 行（两对替换，行数不变，仍 166 行）

- 旧串 1：`已实现（本地验收通过，未提交） |` → 新串 1：`已实现（已提交 ffa55fc，2027-01-02） |`
- 旧串 2：`**2027-01-02 已实现（本地验收通过，未提交）**` → 新串 2：`**2027-01-02 已实现（已提交 ffa55fc）**`
- 语义判据：替换后该行仍含 `BL-010`、`_display_paths`、`64/64`、`§13`；表格列数不变（7 列）。

### 3.2 BL-010 任务书（三处）

- 第 3 行整行替换：
  - 旧：`> 状态：**已实施 · 本地验收通过（2027-01-02，未提交）**（v1.0 规格未改；批准口径 = 所有者回复「开始」或在新对话粘贴 §12 启动指令）`
  - 新：`> 状态：**已实施 · 已提交推送（2027-01-02，ffa55fc，四端一致）**（v1.0 规格未改；批准口径 = 所有者回复「开始」或在新对话粘贴 §12 启动指令）`
- §13.9 第一条整行替换：
  - 旧：`- 待所有者专项授权：`git add`（仅显式 5 个白名单文件）/ 本地 commit / push（origin / GitHub 后再按惯例同步 AtomGit）/ 发版——本次指令均未授权，保持「未提交」状态。`
  - 新：`- 已完成（2027-01-02 所有者「批准」）：显式 add 5 文件 → commit `ffa55fc55b152d7b465f9f1209bdcca856f600dc`（父 `cc5fe1a3`）→ push origin（华为云 CodeHub）/ GitHub → AtomGit 镜像同步，四端 main 一致；tag / 发版仍未授权未做。收尾小批见 `TASK_BL-010-CLOSE_收尾小批.md`。`
- 文末追加 §13.10（锚点 = 现末行 `- 无新增遗留缺陷；O-1 仅登记，不新开改动；不预设第三批流程改造。`，替换为该行 + 空行 + 以下 6 行）：

```
### 13.10 提交推送与收尾记录（2027-01-02 回填）

- commit `ffa55fc55b152d7b465f9f1209bdcca856f600dc`（父 `cc5fe1a3dd7f6a7d1b015fca15a6108d66317b2a`），5 files changed, 449 insertions(+), 5 deletions(-)；提交信息原文见 git 记录。
- 四端 main 一致 `ffa55fc`：origin（华为云 CodeHub）/ GitHub / AtomGit / gitcode；gitee 弃用未推（仍 `798ed2a`）；未打 tag、未发版。
- 顾问席三次只读确认均通过：代码复核（通过，O-1 仅登记）、回填确认（确认通过）、提交推送确认（确认通过，O-2 指令措辞观察仅登记）。
- 收尾小批（TASK_BL-010-CLOSE）：BACKLOG / 本任务书「未提交」字样更新、handoff INDEX 续三十三、决策簿 PDEC-0107；历史清账项仍另开小授权。
```

### 3.3 handoff/INDEX.md 文末追加（旧行逐字不动）

在文件末尾追加（前置一个空行 + `---` + 空行，照续三十二的节间格式）：

```
## 续三十三、BL-010 对比表路径消歧完成与收尾小批（2027-01-02；ffa55fc 已提交推送，四端一致）

| 项 | 说明 |
|---|---|
| 触发 | 所有者选定 BL-010 为 Fynn PACT 第二批收尾后首发验证（决策簿 PDEC-0106）；任务书 `docs/tasks/TASK_BL-010_对比表路径消歧.md` v1.0；基线 `cc5fe1a3` |
| 实现与验收 | `widgets/inspector_panel.py` 新增模块级纯函数 `_display_paths` + 路径行接入；目标套件 54→64/64、全量 67 套件、动态审计 60 入口均 exit 0；顾问席独立复核通过（无必须修改项，O-1 空 filepath 边缘只登记）；文档回填后三态验收通过、首发六条全满足 |
| 提交与推送 | `ffa55fc55b152d7b465f9f1209bdcca856f600dc`（父 `cc5fe1a3`，5 files 449+/5−）；所有者「批准」commit + push；origin（华为云 CodeHub）/ GitHub / AtomGit / gitcode 四端 main 一致；gitee 弃用未推；未打 tag、未发版 |
| 收尾小批 | 所有者「按你推荐来」批准三项打包：BACKLOG / 任务书「未提交」字样改已提交 `ffa55fc`；本 INDEX 续三十三；决策簿 PDEC-0107 收尾补记；任务书 `docs/tasks/TASK_BL-010-CLOSE_收尾小批.md`；纯文档批，代码零改动 |
| 后续 | 下一真实开发任务直接按 Fynn PACT 执行（不预设第三批改造）；历史清账项（决策簿中央库 / 创作库同步、`第三方skill登记.md`、ZCode 副本）另开小授权；`docs/skill/`、`ui-design-runs/` 未入库 |
```

### 3.4 决策簿（只追加两行；写前先查自动备份任务下次触发时间）

文件：`D:\ObsidianVault\100 规则&配置\两库规则\Fynn PACT 决策簿.md`（现 168 行，末条 PDEC-0106）。

- 先跑 `Get-ScheduledTaskInfo` 查「全部项目自动备份」下次触发时间并记录；若触发在即（<2 分钟）等其跑完再写；不手动干预该任务、不手动 git。
- 决策表：锚点 = PDEC-0106 整行（从源文件复制），替换为该行 + 换行 + 以下新行（插在 PDEC-0106 之后、「用词说明」之前）：

```
| PDEC-0107 | 2027-01-02 | 「按你推荐来，给出任务书我发给pact开发迭代的主脑席来执行，给出启动提示词」 | BL-010 首发验证收口：SonicCheck BL-010 全流程闭环（commit ffa55fc 经所有者「批准」提交并推送 origin/GitHub/AtomGit/gitcode 四端一致，顾问席三次只读确认均通过；项目级记录见任务书 §13 与 handoff INDEX 续三十三，不入簿展开）；所有者批准把「未提交」字样更新、handoff INDEX 回填、决策簿收尾补记三项打包为「BL-010 收尾小批」，由主脑席按任务书执行；历史清账项（决策簿中央库/创作库同步、第三方skill登记.md、ZCode 副本）不混入，仍另开小授权；不预设第三批流程改造 | 现行 | 本簿；SonicCheck `docs/tasks/TASK_BL-010-CLOSE_收尾小批.md`；handoff INDEX 续三十三 |
```

- 修订记录表：锚点 = 现末行（「v1.0 第二批启用与首发验证批修订」整行，从源文件复制），替换为该行 + 换行 + 以下新行：

```
| v1.0 BL-010 首发验证收口批修订 | 2027-01-02 | 追加 PDEC-0107（BL-010 首发验证全流程闭环；所有者批准收尾小批三项打包执行；历史清账项仍另开小授权）；只追加，未改旧行；中央库正本与创作库副本未同步 |
```

- 判据：决策簿 168→170 行；`git diff`（主库工作区，只读查看）或快照比对证明**仅新增 2 行、旧行逐字未动**；中央库 / 创作库副本本批不同步。

### 3.5 本任务书 §7 回填 + 状态行回写（执行后）

## 4. 写前快照与回滚

- `python "<shufang-ops>\scripts\snapshot.py" --batch SonicCheck-BL-010-CLOSE <5 个文件绝对路径>`；主落点 `D:\Dev\backup-snapshots\2027-01-02\SonicCheck-BL-010-CLOSE\`，索引 `snapshot-index.json` 记逐件 SHA16；决策簿属主库域，脚本自动加云盘副落点。
- 回滚：按快照逐文件原样回贴；**不用** `git checkout / reset / stash`。回滚后目标套件快检确认仍 64/64。

## 5. 实施步骤（授权后连续执行）

1. 重新锁定 HEAD（应 `ffa55fc…`）与 status（应仅 2 个未跟踪目录 + 本任务书）；不符 → 停。
2. 5 文件写前快照（§4）。
3. 查「全部项目自动备份」下次触发时间并记录（§3.4）。
4. 按 §3.1→3.2→3.3→3.4 顺序编辑；每处替换走 replace-pairs.ps1 命中门；每份 md 写后回读 + check_md 五核。
5. 快检：`py -3.11 tests\test_theme_review_fixes.py`（应 64/64，exit 0）；`git diff --check`（exit 0）；`git status --short` 白名单核对（应 3 M + 本任务书等未跟踪，无白名单外）。
6. 本任务书 §7 回填 + 状态行回写 + 五核。
7. 停在汇报点：交小汇报包（完整 diff、五核输出、决策簿新增两行原文、快照索引与 SHA16、自动备份任务下次触发时间）给所有者；顾问席只读确认由所有者按需转发（非强制门）。
8. 所有者批准 commit → 显式 `git add` 4 个仓库文件（禁 -A / .）→ 一次提交（conventional 风格，如 `docs(bl-010): 收尾小批——提交状态回写、handoff 续三十三与决策簿 PDEC-0107`）→ 汇报新提交哈希。
9. 所有者批准 push → `git push origin main` + `git push github main` → AtomGit 镜像页「立即同步」（遇限流按既有惯例登记冷却，不密集重试）→ `git ls-remote` 核验四端一致 → 汇报后停下。

## 6. 验证与通过标准

| 项 | 标准 |
|---|---|
| 目标套件快检 | `py -3.11 tests\test_theme_review_fixes.py` 64/64，exit 0（代码零改动，不重打全量） |
| 空白检查 | `git diff --check` exit 0 |
| 五核 | 4 份仓库 md + 决策簿均 BOM=False / CR=0 / NUL=0，行数与 SHA16 登记 |
| 只追加核验 | 决策簿仅 +2 行、INDEX 仅文末追加、BL-010 任务书仅 §3.2 三处、BACKLOG 仅 104 行；旧行逐字未动（diff/快照比对） |
| 白名单 | 改动仅 §2 的 5 文件；`docs/skill/`、`ui-design-runs/` 未动未入库 |
| git 纪律 | 主库零手动 git；仓库 commit/push 分别待授权；未 tag、未发版、未推 gitee |

## 7. 执行与验收记录（已回填 2027-01-02）

- 执行时间：2027-01-02 03:02:10（CST；主脑席执行与自验，停在汇报点，未执行 commit / push）。
- 实际 HEAD：`main @ ffa55fc55b152d7b465f9f1209bdcca856f600dc`；工作区起点仅 `docs/skill/`、`ui-design-runs/` 与本任务书未跟踪，与基线一致。
- 写前快照：`D:\Dev\backup-snapshots\2027-01-02\SonicCheck-BL-010-CLOSE\snapshot-index.json`；逐件 SHA16：`docs/tasks/BACKLOG.md` `d5de7c4030d331b0`、`docs/tasks/TASK_BL-010_对比表路径消歧.md` `0a77f63570f7f9b1`、`docs/handoff/INDEX.md` `84a325990ebaba01`、`Fynn PACT 决策簿.md` `2afa18aa4827b29d`、本任务书 `a469ebbcd4e9811d`。
- 改后五核（均 BOM=False / CR=0 / NUL=0）与 SHA16：`docs/tasks/BACKLOG.md` 行 166 / `91f603716166398c`；`docs/tasks/TASK_BL-010_对比表路径消歧.md` 行 243 / `e152672a1870acec`；`docs/handoff/INDEX.md` 行 530 / `8f5fc73818840a6a`；`Fynn PACT 决策簿.md` 行 170 / `f7943aa8a21949b1`；本任务书行 185（SHA16 见小汇报包，自引用不回填自身哈希）。
- 目标套件快检：`py -3.11 tests\test_theme_review_fixes.py` → `64/64 通过`，exit 0；`git diff --check` exit 0（仅既有 core.autocrlf 的 LF→CRLF 提示）；`git status --short` = 3 个已修改白名单仓库文件 + 本任务书与两个未跟踪禁区目录，白名单外零改动。
- 决策簿新增两行原文：

```text
| PDEC-0107 | 2027-01-02 | 「按你推荐来，给出任务书我发给pact开发迭代的主脑席来执行，给出启动提示词」 | BL-010 首发验证收口：SonicCheck BL-010 全流程闭环（commit ffa55fc 经所有者「批准」提交并推送 origin/GitHub/AtomGit/gitcode 四端一致，顾问席三次只读确认均通过；项目级记录见任务书 §13 与 handoff INDEX 续三十三，不入簿展开）；所有者批准把「未提交」字样更新、handoff INDEX 回填、决策簿收尾补记三项打包为「BL-010 收尾小批」，由主脑席按任务书执行；历史清账项（决策簿中央库/创作库同步、第三方skill登记.md、ZCode 副本）不混入，仍另开小授权；不预设第三批流程改造 | 现行 | 本簿；SonicCheck `docs/tasks/TASK_BL-010-CLOSE_收尾小批.md`；handoff INDEX 续三十三 |
| v1.0 BL-010 首发验证收口批修订 | 2027-01-02 | 追加 PDEC-0107（BL-010 首发验证全流程闭环；所有者批准收尾小批三项打包执行；历史清账项仍另开小授权）；只追加，未改旧行；中央库正本与创作库副本未同步 |
```

- 自动备份任务：写入前现场查「全部项目自动备份」`NextRunTime=2027-01-02 03:15:00`（查询时 03:01:13，距触发 >2 分钟；写后 03:01:25 仍为 03:15:00、State=Ready）；本批未手动干预、未对主库执行任何 git 命令。
- commit 哈希与 push / AtomGit：均未授权、未执行（仓库改动保持待提交状态）；未打 tag、未发版、未推 gitee。
- 异常与处置：无异常；未命中 §10 任一停点。
- 三态结论：**通过**（主脑席执行 + 自验；按本任务书不设新的强制复核门，顾问席只读确认由所有者按需触发）。

## 8. 授权点

**粘贴 §9 启动指令（或回复「开始」）= 授权**：写前快照、§3 全部编辑、§6 验证、§7 回填、整理汇报包——连续执行不逐步请示。

**必须另行专项授权**：仓库 `git add / commit`；`push`（含 AtomGit 镜像同步）；tag / 发版 / 版本号；任何白名单外文件；历史清账项（决策簿中央库/创作库同步、`第三方skill登记.md`、ZCode 副本）。commit 与 push 可一句话合批（「批准提交并推送」），也可分别点头。

## 9. 新对话启动指令（所有者直接粘贴）

```text
你是 SonicCheck 项目 BL-010 收尾小批的主脑席（执行 + 自验），按 Fynn PACT 托管任务执行。我是所有者霏霏，最终决定权在我；豆包办公原对话担任顾问席（只读，按需确认，非强制门）。

第一步：完整读取任务书 D:\Dev\SoundProject\SonicCheck\docs\tasks\TASK_BL-010-CLOSE_收尾小批.md（v1.0，唯一契约），以及项目红线 D:\Dev\SoundProject\SonicCheck\docs\tasks\PLAN_v0.2_后续计划.md §5；写文件前完整读取 C:\Users\Administrator\AppData\Local\DoubaoWork\User Data\Default\.doubaowork\agent_mode\workspace\.user_skills\shufang-ops\SKILL.md 与 references\write-rules.md，Fynn PACT 条款读 C:\Users\Administrator\DoubaoWork\skills\devsop-core\SKILL.md。不凭记忆复刻。

我已批准该任务书，本条指令即为「开始」授权：按 §5 连续执行——锁定 HEAD（应 ffa55fc55b152d7b465f9f1209bdcca856f600dc）与状态 → 5 文件写前快照（D:\Dev\backup-snapshots\2027-01-02\SonicCheck-BL-010-CLOSE\）→ 查「全部项目自动备份」下次触发时间 → 按 §3 精确编辑（BACKLOG 104 行两处、BL-010 任务书三处、handoff INDEX 续三十三、决策簿 D:\ObsidianVault\100 规则&配置\两库规则\Fynn PACT 决策簿.md 追加 PDEC-0107 与修订行）→ 五核 + 目标套件快检 + 白名单核对 → §7 回填 → 停在汇报点交小汇报包。

边界：纯文档批，代码零改动；主库零手动 git（自动备份任务按既有节律接管）；仓库 commit / push（含 AtomGit 同步）/ tag / 发版 / 白名单外 / 历史清账项一律另行专项授权。命中 §5 停点或任何异常立即停并上报。

开工前先复述：当前 HEAD、基线核对结果、你理解的白名单与停点，然后直接开始，不必再等我确认。
```

（若希望新对话先复述、等你点头再动手：把最后一句改为「复述后停下等我说开始」。）

## 10. 异常停点（命中即停，上报所有者）

1. HEAD 或工作区与 §0 基线不符；
2. replace-pairs 命中≠1、五核任一 ✗、语义判据不符；
3. 决策簿 / INDEX / BL-010 任务书旧行被改动（只追加/指定处替换被破坏）；
4. 目标套件快检非 64/64 或 exit 非 0；
5. 需要改白名单外文件、代码或版本常量；
6. 自动备份任务与写入交错出现异常（不手动干预，停报）；
7. 需要 commit / push / 扩大授权。

停点动作：保留现场与证据，不自行绕过、不降级验证、不静默重跑。