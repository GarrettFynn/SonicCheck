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
| 4 | [任务书_批6.md](任务书_批6.md) | 批 6 任务简报（**本地已完成，待发版**；权威任务书已归档 `../tasks/archive/`）；批 7 权威任务书见 `../tasks/archive/TASK_批7_v2.4闭环版.md` | 参考 |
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

> 另注：`internal` 分支上的记忆文档**已同步到 2026-12-21（含批 6/7 收尾、v2.4.0 发版、DEC-018/019、P-028）**；
> 若两处不一致，以**本地工作区**版本为准。

## 四、与主文档体系的关系

- 本目录是**交接专用**，不重复维护内容：需要细节时一律指向 `docs/` 权威文档；
- 任务书的权威源是 `../tasks/archive/TASK_批7_v2.4闭环版.md`（批 7，已随 v2.4.0 发布）与
  `../tasks/archive/TASK_批6_v2.3多库与AI加餐.md`（批 6，已并入 v2.4.0 发布），
  本目录只放简报；批 5 → `../tasks/archive/TASK_批5_v2.2整理闭环.md`；
  批 4 → `../tasks/archive/TASK_批4_缺陷清理.md`；
  批 3 → `../tasks/archive/TASK_批3_传输闭环.md`；
- 设计书描述**当前代码事实**（截至 2026-12-21，v2.4.0 已发布，`APP_VERSION=2.4.0`）；
  代码变了以源码为准，文档可能滞后——**发现不一致时以代码为准，并顺手修文档**。

## 四、交接时的项目状态

| 项 | 状态 |
|---|---|
| 当前已发布版本 | **v2.4.0**（2026-12-21 GitHub Release id `491435373` 已 Publish，资产 `SonicCheck_v2.4.0_win64.zip`，181,551,802 bytes，SHA256 `497b56f8…990fb1` 与本地一致；CI `v2.4.0-ci` 草稿独立保留）；**v2.2.0**（id `490961484`，资产 177,358,664 bytes）为上一版 |
| 主线版本 | **v2.4.0**（`main_window.py` 的 `APP_VERSION` = `2.4.0`；`main` 发布提交 `5f0d320`） |
| 本版内容 | 批 7「把发现接到决定」：驾驶舱下钻 / AI 重复组保留复核采用忽略撤销 / 诚实空值 / 便携凭据提示 / 查询范围文案；含此前未单独发版的 v2.3.0 批 6 全部能力 |
| 推送状态 | origin / github 的 `main` 与 tag `v2.4.0` 已同步（`5f0d320`，tag object `313bf86`）；gitee 按拍板暂缓（远端 main 停在 `798ed2a`） |
| GitHub Release（v2.4.0） | ✅ 已发布（id `491435373`，2026-12-21T15:41:52Z；资产 digest `sha256:497b56f8…990fb1` 与本地一致；`v2.4.0-ci` 草稿独立保留） |
| 国内镜像（AtomGit） | ✅ 代码已镜像：`https://atomgit.com/probe427/SonicCheck`（同 `gitcode.com/probe427/SonicCheck`；公开；GitHub → AtomGit Pull 镜像自动同步分支/标签/提交）；v2.4.0 Release 已上架，附件 `SonicCheck_v2.4.0_win64.zip` 181,551,802 bytes，下载 `https://atomgit.com/probe427/SonicCheck/releases/download/v2.4.0/SonicCheck_v2.4.0_win64.zip` |
| Gitee 发行版 | **弃用，不再同步**（2026-12-21 DEC-020：国内镜像改为 AtomGit；gitee 远端与历史欠账保留不动） |
| 下一个任务 | 无在办批次；下一步候选 v2.5.0 跨库版（D-06～D-09 待拍板，见 `../tasks/ROADMAP_v2.4-v3.0.md`）；Gitee 待后续拍板 |

代码事实以 `git log` 与源码为准。
