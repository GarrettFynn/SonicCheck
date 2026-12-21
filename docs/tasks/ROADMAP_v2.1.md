# v2.1 路线图

> 状态：批 0 / 1 / 2 / 3 / 4 已完成；v2.1.0 与 v2.1.1（热修）已发布（GitHub Release；
> Gitee 发行版按用户拍板暂缓）。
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
| 发版 | v2.1 打包发布 | ✅ v2.1.0 已发布 | — | [TASK_发版_v2.1](TASK_发版_v2.1.md) |
| 发版 | v2.1.1 热修打包发布 | ✅ 已发布（2026-12-21，GitHub Release；Gitee 暂缓） | — | [TASK_发版_v2.1](TASK_发版_v2.1.md) |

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
- [x] **internal 分支** merge main 跟进（DEC-009 分支模型）——已同步至 `a209a63`

### 已挂账的候选（未排期，需拍板）

- [ ] **DRM 检测**（DEC-012 待拍板）：识别 `.m4p` / MP4 的 `enca`+`sinf` box，
      标记「受 DRM 保护，需官方 App 播放」。当前标记 `KIND_*` 枚举留了扩展位，
      挂入批 1 的标记体系即可，不需单开任务。
- [ ] **检测报告加「建议获取渠道」提示位**（DEC-012）：iTunes Store 买断 ALAC /
      国内数字专辑买断 FLAC。
- [ ] **AI 能力扩展**：重复组保留建议（本地规则已够，AI 增益中等）；
      自然语言查询（"把去年下载的假无损列出来"→ 转筛选条件）。
- [ ] **多模态灰区裁决**：疑难项附一张频谱 PNG 走多模态模型（按需，token 成本高）。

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

| 方向 | 说明 | 依赖 |
|---|---|---|
| 播放列表 / 标签写回 | 把整理结果写回文件标签（当前只改文件名） | 需评估误操作风险 |
| 多曲库视图 | 一次看多个介质的整理状态 | 状态库已随曲库走，UI 需重做 |
| 便携模式 | 状态库可选放 U 盘 | 需评估 SQLite 在可移动介质上的可靠性 |

## 五、纪律提醒（每个批次都适用）

1. 批式交付：独立 commit、独立可回退、批末全量测试绿；
2. 判定口径冻结：动 `core/analyzer.py` 必须附 `dev/compare_new_vs_legacy.py` diff=0
   并递增 `ENGINE_VERSION`；
3. 破坏性操作：预览 → 确认，源文件只读，输出不覆盖；
4. 新增用户入口：登记 `dev/audit_slots_dynamic.py` + `tests/test_slot_refs.py`
   的 `LOCAL_FILES`；
5. 涉及网络 / 写用户目录的新入口：巡检里 monkeypatch 成安全桩（P-024）。
