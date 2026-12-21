# v2.1 路线图

> 状态：批 0 / 1 / 2 / 3 / 4 / 5 已完成；v2.1.0 与 v2.1.1（热修）已发布（GitHub Release；
> Gitee 发行版按用户拍板暂缓）；**v2.2.0（批 5）已发布**（2026-12-21，GitHub Release；Gitee 暂缓）；
> **v2.4.0（批 7，含批 6 / v2.3.0 全部能力）已发布**（2026-12-21，GitHub Release id `491435373`；Gitee 暂缓）。
> 最后更新：2026-12-21。

## 一、v2.1 的主题

**「给工具装上记忆」** —— v2.0.2 及以前每次运行都从零开始：没有曲库索引、
没有变更记录、没有标记状态。v2.1 补上三块地基：状态库、标记体系、AI 辅助，
并补齐「传输到其他保存介质前整理」场景的最后一公里（传输清单与校验）。

## 二、批次总览

| 批次 | 主题 | 状态 | 提交 | 设计书 |
|---|---|---|---|---|
| 批 0 | 曲库状态库 + 增量扫描 + 变更日志 + 按批次撤销 | ✅ 已推送 | `b2d7905` `845d1a5` | [STATE_LIBRARY](../design/STATE_LIBRARY.md) |
| 批 1a | 统一标记与决策记忆（core） | ✅ 已推送 | `896e065` | [MARKS](../design/MARKS.md) |
| 批 1b | 待处理队列接线（UI） | ✅ 已推送 | `a6ee285` | [MARKS](../design/MARKS.md) |
| 批 1c | 声纹落库 + 比对后台化 + 分片降内存 | ✅ 已推送 | `116b2de` | [FINGERPRINT_CACHE](../design/FINGERPRINT_CACHE.md) |
| 批 2a | AI 辅助 core 层 | ✅ 已提交 | `6b6e5c5` | [AI_ASSIST](../design/AI_ASSIST.md) |
| 批 2b | AI 助手接线（UI） | ✅ 已提交 | `33c062b` | [AI_ASSIST](../design/AI_ASSIST.md) |
| 批 3 | 传输清单导出 + 目标介质校验 | ✅ 已发布 v2.1.0 | `2b7c7bd` `154099a` `44b5563` `8ebb1ac` | [TRANSFER](../design/TRANSFER.md) |
| 批 4 | v2.0.2 遗留缺陷清理（4 条） | ✅ 已发布 v2.1.1 | `06f9443` `a514fdd` `5fb948a` `e7a4edf` `e6e3054` | [archive/TASK_批4_缺陷清理](archive/TASK_批4_缺陷清理.md) |
| 批 5 | v2.2.0 把整理写进文件：A 标签写回/归整/m3u8 + B 新歌哨兵 + D DRM 合规识别 + 小修包 | ✅ 已发布 v2.2.0（2026-12-21，GitHub Release） | `fecf402` `253455b` `3a2c3d5` `9427de6` `0a7bb2c` `a969497` `85a7110` `bd2816a` + 收尾提交 | [TAG_ORGANIZE](../design/TAG_ORGANIZE.md) / [SENTINEL](../design/SENTINEL.md) / [DRM_DETECT](../design/DRM_DETECT.md) |
| 批 6 | v2.3.0 多库驾驶舱 + AI 加餐：C 多曲库/便携 + E 重复组保留建议/自然语言查询/多模态灰区裁决 | ✅ 已并入 v2.4.0 发布（2026-12-21；不再单独发版） | `6234472` `3cf9795` `15a73b0` `74a464a` + 收尾提交 | [MULTI_LIBRARY](../design/MULTI_LIBRARY.md) / [AI_ASSIST](../design/AI_ASSIST.md) |
| 批 7 | v2.4.0 把发现接到决定：驾驶舱下钻 + AI 重复组保留建议复核闭环（采用/忽略/撤销）+ 诚实空值/便携凭据提示/查询范围文案 | ✅ 已发布 v2.4.0（2026-12-21，GitHub Release id `491435373`） | `c2ea280` `edaec4d` `f664728` `b590cd7` `a58ad4b` `4986ad8` `5f0d320` | [archive/TASK_批7_v2.4闭环版](archive/TASK_批7_v2.4闭环版.md) |
| 发版 | v2.1 打包发布 | ✅ v2.1.0 已发布 | — | [TASK_发版_v2.1](TASK_发版_v2.1.md) |
| 发版 | v2.1.1 热修打包发布 | ✅ 已发布（2026-12-21，GitHub Release；Gitee 暂缓） | — | [TASK_发版_v2.1](TASK_发版_v2.1.md) |
| 发版 | v2.2.0 打包发布 | ✅ 已发布（2026-12-21，GitHub Release id 490961484；tag `v2.2.0`；Gitee 暂缓） | — | [release_notes_v2.2.0](../release/release_notes_v2.2.0.md) |
| 发版 | v2.4.0 打包发布（含 v2.3.0 内容） | ✅ 已发布（2026-12-21，GitHub Release id `491435373`；tag `v2.4.0`；资产 `SonicCheck_v2.4.0_win64.zip`；Gitee 暂缓） | — | [release_notes_v2.4.0](../release/release_notes_v2.4.0.md) |

## 三、待办

### 近期（v2.1 内）

- [x] **推送批 2** 到三远端（origin / gitee / github）——已复核：三远端 main
      均为 55bfeaf
- [x] **批 3**：传输清单 + 校验（已发布 v2.1.0）→ 任务书已归档
      [archive/TASK_批3_传输闭环.md](archive/TASK_批3_传输闭环.md)
- [x] **批 4**：v2.0.2 遗留缺陷清理（4 条）→ 已随 v2.1.1 发布，任务书已归档
      [archive/TASK_批4_缺陷清理.md](archive/TASK_批4_缺陷清理.md)
- [x] **发版 v2.1**（v2.1.0 已发布，GitHub Release 已 Publish；Gitee 的 v2.1.0
      有意跳过，随 v2.1.1 一起发）→ [TASK_发版_v2.1.md](TASK_发版_v2.1.md)
- [x] **发版 v2.1.1**（热修已发布，2026-12-21，GitHub Release 已 Publish；
      Gitee 发行版按用户拍板**暂缓**——本轮「gitee 那一端先不管」）
- [x] **internal 分支** merge main 跟进（DEC-009 分支模型）——已同步至 2026-12-21（含 v2.4.0 发版记忆与 DEC-018/019）
- [x] **批 5（v2.2.0）**：A 标签写回/目录归整/m3u8 + B 新歌哨兵 + D DRM 合规识别 + 小修包
      → 已发布 v2.2.0（2026-12-21），任务书归档
      [archive/TASK_批5_v2.2整理闭环.md](archive/TASK_批5_v2.2整理闭环.md)
- [x] **发版 v2.2.0**：push / tag / zip / GitHub Release 已完成（2026-12-21；Gitee 本轮暂缓）
- [x] **批 6（v2.3.0）**：C 多曲库 / 介质驾驶舱 + 便携模式 + E AI 加餐（重复组保留建议 /
      自然语言查询 / 多模态灰区裁决）→ **已并入 v2.4.0 发布**（2026-12-21；任务书已归档
      [archive/TASK_批6_v2.3多库与AI加餐.md](archive/TASK_批6_v2.3多库与AI加餐.md)；不再单独发版）
- [x] **批 7（v2.4.0）与发版**：驾驶舱下钻 / AI 保留建议复核闭环 / 小修 → 已发布 v2.4.0
      （2026-12-21，GitHub Release id `491435373`；任务书归档
      [archive/TASK_批7_v2.4闭环版.md](archive/TASK_批7_v2.4闭环版.md)；Gitee 暂缓）

### 已挂账的候选（未排期，需拍板）

- [x] **DRM 检测 + 报告「建议获取渠道」提示位**（DEC-012 → 已随 DEC-017 在 v2.2.0 D 落地：
      只鉴定 + 标记「DRM 保护」+ 合规渠道提示，不解锁）
- [ ] **v2.5.0 跨库版**（跨库自然语言查询 / 跨库查重发现；D-06～D-09 待拍板，见
      [ROADMAP_v2.4-v3.0.md](ROADMAP_v2.4-v3.0.md)）
- [ ] **Gitee 端发行版与 gitee 远端同步**（v2.1.0 未补发、v2.1.1 / v2.2.0 / v2.3.0 / v2.4.0 暂缓，待拍板）

### 遗留缺陷（v2.0.2 审查批「未修记录在案」）

来自 `project-memory/tasks/current.md`：

- [x] 解锁临时文件在崩溃场景残留（批 4 D1，`5fb948a`）
- [x] M5 密钥导入的取消粒度（批 4 D4，`e7a4edf`）
- [x] L7 歌单包含匹配过松（批 4 D3，`a514fdd`）
- [x] L8 lrc 半改名（批 4 D2，`06f9443`）
- [x] `dev/gui_smoke_test.py` 失效（批 4 步骤 5 已删，`e6e3054`）

> **遗留缺陷清单已清零**（v2.1.1，2026-12-21）。
> 「声纹比对在主线程 + 大库内存约 300MB」已在批 1c 解决。

## 四、v2.1 之后的候选方向

| 方向 | 说明 | 依赖 | 状态 |
|---|---|---|---|
| 多曲库视图 / 介质驾驶舱 | 一次看多个介质的整理状态；跨库查歌 | 状态库已随曲库走，UI 需重做 | ✅ v2.3.0 批 6 已落地（[MULTI_LIBRARY](../design/MULTI_LIBRARY.md)） |
| 便携模式 | 配置（QSettings / AI 配置 / 多曲库注册表）随曲库走；状态库早已随曲库 | — | ✅ v2.3.0 批 6 已落地（[MULTI_LIBRARY](../design/MULTI_LIBRARY.md)） |
| AI 加餐（E） | 重复组保留建议 / 自然语言查询 / 多模态灰区裁决 | token 成本高，只建议不执行 | ✅ v2.3.0 批 6 已落地（[AI_ASSIST](../design/AI_ASSIST.md)） |

## 五、纪律提醒（每个批次都适用）

1. 批式交付：独立 commit、独立可回退、批末全量测试绿；
2. 判定口径冻结：动 `core/analyzer.py` 必须附 `dev/compare_new_vs_legacy.py` diff=0
   并递增 `ENGINE_VERSION`；
3. 破坏性操作：预览 → 确认，源文件只读，输出不覆盖；
4. 新增用户入口：登记 `dev/audit_slots_dynamic.py` + `tests/test_slot_refs.py`
   的 `LOCAL_FILES`；
5. 涉及网络 / 写用户目录的新入口：巡检里 monkeypatch 成安全桩（P-024）。
