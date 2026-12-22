# 交接包（handoff）

> 这是什么：给**接手本项目开发的另一个 AI**（当前指定：MiniMax M3.1）的自包含交接材料。
> 目标：让接手方在**不依赖前任对话上下文**的前提下，能安全、高质量地继续开发。

## 一、怎么用

1. 把整个 `docs/` 目录带到新环境（`docs/handoff/` 是入口，其余是参考资料）；
2. 把 [启动指令.md](启动指令.md) 的内容**整段粘贴**给新模型作为第一条消息；
3. 新模型按 [M3.1_工作指导.md](M3.1_工作指导.md) 的「接手三步」开始。

## 二、文件清单与阅读顺序

| 顺序 | 文件 | 作用 | 必读 |
|---|---|---|---|
| 1 | [启动指令.md](启动指令.md) | 粘贴给模型的第一条消息 | —（是给模型的） |
| 2 | [M3.1_工作指导.md](M3.1_工作指导.md) | 怎么工作：红线、工作循环、何时停下来问 | ✅ |
| 3 | [项目开发指导.md](项目开发指导.md) | 本项目怎么开发：环境、分层、验证、排查 | ✅ |
| 4 | [任务书_批6.md](任务书_批6.md) | 批 6 任务简报（已并入 v2.4.0 发布）；权威任务书已归档 `../tasks/archive/TASK_批7_v2.4闭环版.md`、`../tasks/archive/TASK_批8_v2.5跨库版.md`（批 8 已随 v2.5.1 补档版发布） | 参考 |
| 5 | `../guide/ONBOARDING.md` | 项目全景与门禁（更完整版） | 推荐 |
| 6 | `../design/*.md` | 改代码前按需查的设计书（新增 `MULTI_LIBRARY.md`、`TAG_ORGANIZE.md` / `SENTINEL.md` / `DRM_DETECT.md`） | 按需 |

## 三、⚠️ 记忆文档不在 main 上（必须随交接单独提供）

`docs/INDEX.md` 与 `docs/project-memory/` 被 `.git/info/exclude` 排除，
**不在任何远端 main 分支上**（按 DEC-009 走 internal 非公开通道）。
而交接包与启动指令要求必读 `docs/project-memory/dev/pitfalls.md`（P-001~P-028）
与 `product/decisions.md`（决策依据）。

**交接时必须额外提供**（直接拷贝目录，不走 git）：

```
docs/INDEX.md
docs/project-memory/          ← 含 decisions / pitfalls / conventions / sessions
```

若只 clone main，新模型会**读不到这些文件**——启动指令里已写明「找不到就
停下来问」，不要让它瞎猜。

> 另注：`internal` 分支上的记忆文档**本地工作区已回写到 2026-12-22（含 v2.6.0 发版后状态、v3.0-0 拍板 DEC-025、v3.0-1 ～ v3.0-4 完成状态）**；
> 若两处不一致，以**本地工作区**版本为准。

## 四、与主文档体系的关系

- 本目录是**交接专用**，不重复维护内容：需要细节时一律指向 `docs/` 权威文档；
- 任务书的权威源是 `../tasks/archive/TASK_批8_v2.5跨库版.md`（批 8，已随 v2.5.1 补档版发布）、
  `../tasks/TASK_批9_v2.6回执版.md`（批 9，已随 v2.6.0 发布）、
  `../tasks/TASK_批10_v3.0工作台版.md`（批 10，v3.0-4 完成、v3.0-5 待开工）与
  `../tasks/archive/TASK_批7_v2.4闭环版.md`（批 7，已随 v2.4.0 发布）与
  `../tasks/archive/TASK_批6_v2.3多库与AI加餐.md`（批 6，已并入 v2.4.0 发布），
  本目录只放简报；批 5 → `../tasks/archive/TASK_批5_v2.2整理闭环.md`；
  批 4 → `../tasks/archive/TASK_批4_缺陷清理.md`；
  批 3 → `../tasks/archive/TASK_批3_传输闭环.md`；
- 设计书描述**当前代码事实**（截至 2026-12-22：已发布版本 v2.6.0 回执版；`APP_VERSION=2.6.0`、
  `SCHEMA_VERSION=6`、`ENGINE_VERSION=1`，tag `v2.6.0` → `0353919`）；
  代码变了以源码为准，文档可能滞后——**发现不一致时以代码为准，并顺手修文档**。

## 四（续）、交接时的项目状态（2026-12-22）

| 项 | 状态 |
|---|---|
| 当前已发布版本 | **v2.6.0（回执版）**（2026-12-22，GitHub Release id `492579653` 已 Publish，`published_at 2026-12-22T11:08:49Z`；tag `v2.6.0` → `0353919`；资产 `SonicCheck_v2.6.0_win64.zip`，170,615,223 bytes，SHA256 `d855a0338e1049751ac67a48d14e4d0d8a6b3f62b3f08b225ac0c24b68f3de05`，asset id `921147524`，API 核验 state=uploaded、大小/digest 一致）；上一版 **v2.5.1**（id `492402851`）；**v2.5.0** 的 GitHub Release id `492392184` 因不可变发布时漏传附件无 zip，保留作历史记录（tag `v2.5.0` 不复用）；**v2.4.0**（id `491435373`）为上一可用版 |
| 主线版本 | **v2.6.0（已发布）**（`main_window.py` `APP_VERSION=2.6.0`；`SCHEMA_VERSION=6`、`ENGINE_VERSION=1`、`core/analyzer.py` 零改动；开发提交 `c38742b`(v2.6-0)→`fa21dd4`(v2.6-1)→`0262655`(v2.6-2)→`9bb7646`(v2.6-3)→`0188f49`(v2.6-4)→`b9e2dbd`(v2.6-5 收尾)→`0353919`(发版物料，tag `v2.6.0`)） |
| 当前开发（v3.0.0） | **v3.0-4 完成（AI Provider 预设/能力字段/鉴权/发送预览 + 设置面板扩展）**：D-13～D-18 按推荐 A 拍板（DEC-025）；v3.0-1 四只读面板抽离 + 旧三对话框薄包装（`6b60d94`）；v3.0-2 工作台壳与控制器接线（`e0c93b4`）；v3.0-3 便携凭据保险箱 core/解锁/设置同步（`2034d8b`）；v3.0-4 新增 `core/ai_providers.py`、`ai_config` v2/provider/vision、provider-aware 鉴权（Ollama 不发 `Authorization`）、`describe_payload_text` 全部 7 个 AI 确认框发送预览、`SettingsDialog` Provider 预设/测试连接/视觉勾选、vision=false 多模态置灰并拒绝 + `tests/test_ai_provider.py` 37/37（`94b4ab6`）；任务书 `../tasks/TASK_批10_v3.0工作台版.md`；**v3.0-5 待开工（`dev/bench_cross.py` 基准与跨库容量/取消打磨）**；v3.0 提交仅本地（未 push） |
| 本版内容 | 批 9「回执版」：统一决策账本 `decision_log`（schema 6，5→6 迁移前强制 `.bak`、单事务、失败 `MigrationError`）；回执中心「整理记录…」；批次级 + 条目级撤销；回执导出 Markdown/CSV/HTML；明确不做多步任务单；落地事实见 `../design/RECEIPTS.md`、任务书 `../tasks/TASK_批9_v2.6回执版.md`；发布说明 `../release/release_notes_v2.6.0.md` |
| 推送状态 | main 与 tag `v2.6.0` 已推送 origin / GitHub；发版后文档状态同步提交随后推 origin / GitHub；`internal` 记忆分支只推 codehub（不推 GitHub）；发版动作已获用户明确批准 |
| GitHub Release（v2.6.0） | ✅ 已发布（id `492579653`，2026-12-22T11:08:49Z，Latest，Immutable；资产 `SonicCheck_v2.6.0_win64.zip` 170,615,223 bytes、SHA256 `d855a033…68f3de05`，asset id `921147524`，API 核验 state=uploaded、digest 一致）；上一版 v2.5.1 id `492402851`；v2.5.0 Release id `492392184` 无 zip 附件为不可变发布事故，保留历史；v2.5.0/v2.5.1/v2.6.0 CI 草稿独立保留；历史误建空草稿 v2.2.0（id `490957132`）已于 2026-12-22 网页端删除 |
| 国内镜像（AtomGit） | ✅ 仓库 `https://atomgit.com/probe427/SonicCheck`（同 `gitcode.com/probe427/SonicCheck`；公开；GitHub → AtomGit Pull 镜像）；v2.6.0 已同步：`git ls-remote` main `0353919`、tag `v2.6.0` → `0353919`；OpenAPI 创建 v2.6.0 Release（`release_status=latest`，target `0353919`，正文同发布说明）；已上传 `SonicCheck_v2.6.0_win64.zip`（attach id `472883`，170,615,223 bytes，type=attach，digest `sha256:d855a033…68f3de05`），直链 `https://atomgit.com/probe427/SonicCheck/releases/download/v2.6.0/SonicCheck_v2.6.0_win64.zip` 实测 HTTP 200、Content-Length 170615223、application/zip；OpenAPI 临时令牌 `soniccheck-v260-release-temp` 用完已删（API 返回 401）；单附件上限 2GB，今后 Release 附件仍需每次手工上传 |
| Gitee 发行版 | **弃用，不再同步**（2026-12-21 DEC-020：国内镜像改为 AtomGit；gitee 远端与历史欠账保留不动） |
| 下一个任务 | v3.0-4 已完成；下一步 **v3.0-5 `dev/bench_cross.py` 基准与跨库查询/查重进度、取消、上限打磨**，按 `../tasks/TASK_批10_v3.0工作台版.md` §5.5 执行；按需核实跨库候选 hash/声纹留待后续小批 |

代码事实以 `git log` 与源码为准。
