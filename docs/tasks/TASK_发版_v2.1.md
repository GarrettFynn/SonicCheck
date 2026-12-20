# 任务书：v2.1 发版

> 状态：**待拍板**（发版节奏未定：v2.1 是否包含批 3）
> 相关决策：DEC-009（分支模型）、DEC-010（发版纪律）、P-004 / P-005 / P-006 / P-009
> ⚠️ 本任务含**不可逆操作**（tag 推送后永久锁死），每一步都要复核。

## 一、发版前必须拍板的事

| 问题 | 说明 |
|---|---|
| **v2.1 包含哪些批次？** | 批 0/1/2 已完成；批 3（传输闭环）是否进 v2.1 |
| **版本号** | 建议 `v2.1.0`（新增功能，向后兼容）。**tag 名永不复用**（DEC-010） |
| **发版渠道** | GitHub Release（主）+ Gitee（分卷）；codehub 只存代码不发包 |
| **打包方式** | CI 自动（v2.0.2 起双轨已调通）或本地打包 |

## 二、前置检查（**全绿才继续**）

```bash
# 1. 门禁
python tests/run_all.py                  # 全部套件绿
python dev/audit_slots_dynamic.py        # 全部用户入口无异常

# 2. 工作区干净
git status --short                       # 只应剩 docs/skill/（用户自放）
git log --oneline origin/main..HEAD      # 确认待推送的提交

# 3. 判定口径未被动过（若动过必须有比对报告）
git log --oneline -20 -- core/analyzer.py
#   若有改动 → 必须附 dev/compare_new_vs_legacy.py 全字段 diff=0 的输出

# 4. 版本号一致
grep -n "APP_VERSION" main_window.py     # 应为 "2.1.0"
```

**遗留缺陷检查**：`project-memory/tasks/current.md` 的「遗留缺陷」清单里，
未修的项要在 release notes 里如实写「已知问题」，不要藏。

## 三、版本号更新点

| 位置 | 说明 |
|---|---|
| `main_window.py` 的 `APP_VERSION` | **唯一权威源**——CI 从这里读版本号（P-004） |
| `docs/release/release_notes_v2.1.0.md` | 新建（模板见下） |
| `README.md` 的「当前版本」段 | 更新版本号与三条主线摘要 |
| `docs/INDEX.md` 的「当前状态」表 | 更新 |

## 四、release notes 模板

```markdown
# SonicCheck v2.1.0

## 新增
- **曲库状态库**：<曲库根>/.soniccheck/library.db —— 增量扫描、变更日志、按批次撤销、变更报告
- **统一标记与待处理队列**：重复 / 假无损 / 疑似升频 / 评分偏低统一标记，人工决定落库（决策记忆），标记 ≠ 删除
- **AI 辅助**：灰区音质裁决 / 文件名规范化 / 整库顾问（自带 API，只建议不执行）
- **声纹性能**：指纹落库复用、比对移出主线程、分片倒排降低内存

## 改进
- 二次扫描只分析新文件（缓存命中零 ffmpeg）
- ...

## 修复
- 声纹比对在主线程执行 + 大库内存约 300MB（v2.0.2 遗留）

## 已知问题
- （如实列出 project-memory/tasks/current.md 里的遗留缺陷）

## 升级说明
- 首次扫描会在曲库根创建 `.soniccheck/` 目录（状态库）
- 判定口径未变，历史结论可比
```

## 五、发布流程（**严格按序**）

### 步骤 1：本地打包验证（可选但推荐）

```bash
# 显式解释器，避免 PATH 里多 Python 打架（P-013）
"C:/Program Files/Python311/python.exe" -m PyInstaller SonicCheck.spec
# 产物 dist/SonicCheck/ → 冒烟：能启动、能扫描、ffmpeg 可用
```

### 步骤 2：提交版本号与物料

```bash
git add main_window.py README.md docs/release/release_notes_v2.1.0.md
git commit -m "chore: v2.1.0 版本号、发版物料与依赖快照"
```

### 步骤 3：推三远端（代码）

```bash
git push origin main     # codehub（最高可信全量库）
git push gitee main
git push github main
```

### 步骤 4：打 tag 并推送（⚠️ **不可逆**）

```bash
git tag v2.1.0
git push origin v2.1.0 && git push gitee v2.1.0 && git push github v2.1.0
```

> **tag 一旦推送永久锁死**（v1.2.0 教训：tag 名事故导致补发 v1.2.0+1）。
> 推送前**逐字复核 tag 名**与 `APP_VERSION` 一致。

### 步骤 5：GitHub Release（草稿先行，DEC-010）

1. 在 GitHub 建 **Draft** Release，tag 选 `v2.1.0`；
2. 填 release notes；
3. 上传资产：`SonicCheck_v2.1.0_win64.zip`；
4. **核对**：文件名、版本号、大小、能否解压运行；
5. 确认无误后 **Publish**（发布后资产不可替换）。

**CI 资产不要与正式发布撞车**：CI 产物独立命名 `{tag}-ci`、挂 `{tag}-ci` 草稿
（P-006）。

### 步骤 6：Gitee 发行版

- 免费版单附件上限 100MB → 大包拆 **90MB×2 分卷**（P-009）；
- 创建发行版必填 `target_commitish`；附件上传字段是**单数** `file`（官方文档写
  `files` 是错的）；
- API token 不是 git 密码，需现场索取。

### 步骤 7：internal 分支跟进（DEC-009）

```bash
git checkout internal
git merge main            # internal = main + 内部物料
git push origin internal  # 只推 codehub，绝不推 gitee / github
git checkout main
```

> 注意：`.git/info/exclude` 对全仓生效，在 internal 补交记忆文件需 `git add -f`。

## 六、验收标准

| 项 | 判据 |
|---|---|
| 代码 | 三远端 `main` 的 HEAD == 本地 HEAD；tag `v2.1.0` 在三远端可见 |
| Release | GitHub Release 已发布（非草稿），资产可下载 |
| 包可用 | 下载 zip → 解压 → 双击 exe → 能选文件夹扫描出结果 |
| 版本号 | 窗口标题显示 `v2.1.0` |
| 文档 | `README.md` / `docs/INDEX.md` / release notes 版本一致 |
| 记忆 | `project-memory/tasks/current.md` 已刷新；decisions 记录发版决策 |

## 七、回退与补救

| 情况 | 处理 |
|---|---|
| 发布后发现严重 bug | **不能改已发布的 tag**（不可变）→ 发 `v2.1.1` 热修（v2.0.0→v2.0.1 的先例） |
| tag 名打错 | 同样只能补发新版本号（v1.2.0+1 教训） |
| 资产传错 | Release 发布后不可替换 → 只能发新版本 |
| 代码推送有误 | `git push --force` **仅在 tag 推送前**可考虑；tag 推送后不要 force |

## 八、发版后

- 在 `project-memory/sessions/YYYY-MM-DD.md` 记一条发版流水；
- `project-memory/tasks/current.md` 刷新「当前阶段」；
- 若有遗留缺陷，转入下一版待办。
