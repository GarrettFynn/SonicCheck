# 文档分类与命名规范

> 目的：让任何人（包括接手任务的 AI）能在 30 秒内判断「这份文档该放哪、
> 该叫什么、什么时候更新」。规范本身要轻——**能用一句话说清的，不写两段**。

## 一、目录职责

```
docs/
├── INDEX.md               总入口（导航，不放内容）
├── guide/                 上手指南与规范（怎么做事）
├── design/                设计书（代码现在是怎么工作的）
├── tasks/                 任务书（要做什么）
├── reference/             技术专题（某个模块的深入说明）
├── release/               发版说明（做过什么，历史）
├── project-memory/        长期记忆（为什么这么做、踩过什么坑）
├── ROADMAP.md             历史基线任务书（已完成，不移动）
├── QMC_解锁技术说明.md     技术专题（被多处引用，不移动）
└── skill/                 用户自放，非本项目文档
```

### 判定树：这份文档放哪？

1. **它在讲「怎么做事」**（流程、门禁、规范、接手须知）→ `guide/`
2. **它在讲「代码现在怎么工作」**（架构、表结构、算法、模块职责）→ `design/`
3. **它在讲「要做什么」**（待办批次、验收标准、发版步骤）→ `tasks/`
4. **它在讲「为什么这么做」**（拍板、依据、踩坑）→ `project-memory/`
5. **它是某模块的深入专题**（解锁算法、判定口径）→ `reference/`
6. **它是发版产物**（release notes）→ `release/`

判不准时问一句：**「半年后的我，会在哪里找它？」**

## 二、命名规范

| 目录 | 命名 | 例子 |
|---|---|---|
| `guide/` | `UPPER_SNAKE.md` | `ONBOARDING.md`、`DOCS_CONVENTION.md` |
| `design/` | `UPPER_SNAKE.md` | `STATE_LIBRARY.md`、`AI_ASSIST.md` |
| `tasks/` | `TASK_中文任务名.md` / `ROADMAP_vX.Y.md` / `PRD_vX.Y_主题.md` / 固定名 `BACKLOG.md`（需求池，单文件，不按版本另起） | `TASK_批3_传输闭环.md`、`PRD_v3.2.0_AI接入CLI.md`、`BACKLOG.md` |
| `reference/` | 中文或英文专题名 | `判定口径与评分.md` |
| `release/` | `release_notes_vX.Y.Z.md` | `release_notes_v2.0.2.md` |
| `project-memory/` | 契约命名，**不可改** | `product/decisions.md` |

规则：

- 文件名用**名词短语**，不用动词（`STATE_LIBRARY.md` ✓，`HOW_TO_BUILD_DB.md` ✗）；
- 版本号只在发版产物与路线图里出现（`ROADMAP_v2.1.md`）；
- 中文文件名允许（任务书常用），但**避免空格**——命令行里要加引号；
- 不写 `README.md`（`INDEX.md` 承担入口职责，`.md` 层级已有总入口）。

## 三、每类文档的必备结构

### 设计书（`design/`）

```markdown
# 标题
> 一句话：这份设计解决什么问题（读者 5 秒能判断要不要读）

## 目标与非目标        ← 明确不做什么，比做什么更重要
## 数据结构 / 接口      ← 表结构、函数签名、关键常量（代码级准确）
## 数据流              ← 谁调谁、数据怎么走
## 关键决策与约束       ← 为什么这么设计（指向 decisions.md 的 DEC-xxx）
## 边界与失败模式       ← 什么情况会失败、怎么降级
## 改动指引            ← 要改这个功能，先看哪些文件
## 验证方式            ← 怎么证明它是对的
```

**硬要求**：设计书描述**当前代码事实**，不是理想设计。代码改了必须同步更新；
过期设计书比没有更糟——接手的人会照着错的东西改。

### 任务书（`tasks/`）

```markdown
# 任务名（批次）
> 状态：待开工 / 进行中 / 已完成｜预计规模：S/M/L

## 背景与目标          ← 为什么做、做完之后用户能干什么
## 范围                ← 做什么
## 明确不做            ← 防止范围蔓延
## 设计要点            ← 关键约束（引用 design/ 文档）
## 分步实施            ← 可独立提交的小步，每步有产出
## 验收标准            ← 可机器验证的判据（命令 + 期望输出）
## 风险与回退          ← 怎么回退、失败了会怎样
## 依赖                ← 前置批次、需要的外部条件
```

**硬要求**：验收标准必须可执行——写「`python tests/run_all.py` 全绿」，
不要写「测试通过」。

### 指南（`guide/`）

结构自由，但**必须能让人照着做**：命令可直接复制、路径必须真实存在。

## 四、更新时机

| 事件 | 要动哪些文档 |
|---|---|
| 新增 / 修改 core 模块 | 对应 `design/` 文档；跨模块则更新 `ARCHITECTURE.md` |
| 改了数据表（SCHEMA_VERSION 递增） | `design/DATA_MODEL.md` |
| 拍板了一个方向 | `project-memory/product/decisions.md`（即时，DEC-xxx） |
| 踩了一个坑 | `project-memory/dev/pitfalls.md`（即时，P-xxx，带证据） |
| 完成一个批次 | 任务书移入 `tasks/archive/`；`project-memory/tasks/current.md` 刷新 |
| 发版 | `release/release_notes_vX.Y.Z.md`；更新 `tasks/BACKLOG.md`（已完成条目移归档区、新遗留登记编号） |
| 目录结构调整 | 本文件 + `INDEX.md` |

## 五、禁止事项

- **不要移动** `ROADMAP.md` 与 `QMC_解锁技术说明.md`——README、decisions、
  代码注释里有多处引用，移动即断链；
- **不要改** `project-memory/` 的契约节名（`tasks/current.md` 首屏四行、
  「按角色读取路径」三节等）——那是跨会话协作的接口；
- 不要在 `docs/` 根目录堆新文件——根目录只留总入口与历史基线；
- 不要写「未来计划」到设计书里——计划放 `tasks/`，设计书只写现状；
- 不要建 `docs/` 下的 `README.md`——用 `INDEX.md`（或该目录的第一个文件做索引）。
