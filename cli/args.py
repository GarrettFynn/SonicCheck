#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""参数解析与范围校验（Phase 0 协议骨架 → Phase 1 命令面扩展）。

argparse 默认出错会直接 ``exit(2)`` 并把 usage 打到 stderr；这里改成抛
``CliError('E_BAD_ARGS')``，由 ``cli.app`` 统一输出 envelope（stdout 仍是 JSON），
满足 PRD EX-01「失败显式化、不静默」。

调用形态（Phase 1 起）::

    soniccheck-cli [全局选项] <命令> <位置参数 / 命令选项>

- 命令之前的选项必须是全局选项，未知选项直接 ``E_BAD_ARGS``；
- 命令之后的参数交给该命令的解析器（它也接受全局选项，如 ``--format`` /
  ``--out`` / ``--pretty`` / ``--quiet`` / ``--log-file``，后写的覆盖先写的）；
- ``--format`` 的合法取值按命令区分（见 ``FORMAT_CHOICES``）：
  ``scan`` 额外支持 ``jsonl`` 事件流，``report`` 用 ``json`` / ``md`` / ``html``；
- 每个命令的参数表 ``COMMAND_PARAMS`` 同时是解析器与 ``capabilities`` 的唯一来源；
- Phase 3 起 ``plan`` 带二级子命令（``plan rename`` / ``plan organize``；
  v3.2.1 BL-005 起补 ``plan dedupe`` / ``plan tag-write``）：
  参数表在 ``COMMAND_PARAMS["plan.<子命令>"]``。
"""

import argparse
from typing import Dict, List, Tuple

from cli.errors import CliError
from core import marks as _marks
from core.organizer import DEFAULT_TEMPLATE
from core.verdicts import ALL_VERDICT_KEYS, VERDICT_GROUPS

# query --mark 的合法取值：与核心标记模块同一份常量（单一来源）
MARK_KINDS: Tuple[str, ...] = (
    _marks.KIND_FAKE, _marks.KIND_UPSCALE, _marks.KIND_LOW_SCORE,
    _marks.KIND_DUPLICATE, _marks.KIND_NEW_SONG, _marks.KIND_DRM,
)

PROG = "soniccheck-cli"

# 子命令的 --format 白名单（默认命令为空串）
FORMAT_CHOICES: Dict[str, Tuple[str, ...]] = {
    "": ("json", "text"),
    "capabilities": ("json", "text"),
    "version": ("json", "text"),
    "doctor": ("json", "text"),
    "scan": ("json", "text", "jsonl"),
    "query": ("json", "text"),
    "report": ("json", "md", "html"),
    "duplicates": ("json", "text"),
    "receipts": ("json", "text"),
    "advise": ("json", "text"),
    "verify": ("json", "text"),
    "sentinel": ("json", "text"),
    "export": ("csv", "html", "md", "json"),
    # Phase 3 受控写命令：一律 json / text（写结果只落 envelope，计划与回执走文件）
    "plan": ("json", "text"),
    "plans": ("json", "text"),
    "show-plan": ("json", "text"),
    "apply": ("json", "text"),
    "undo": ("json", "text"),
    "cancel-plan": ("json", "text"),
}

# 供 capabilities 输出的全局参数表（与 build_global_parser 保持一致）
GLOBAL_OPTIONS: List[dict] = [
    {"name": "--format", "type": "string", "default": "json",
     "choices": ["json", "text", "jsonl"],
     "description": "输出格式：json（默认）/ text（人类可读）；"
                    "jsonl 仅 scan 支持事件流；report 额外支持 md / html"
                    "（md / html 必须配合 --out 写文件）；"
                    "export 取 csv / html / md / json（必须配合 --out 指定导出文件）"},
    {"name": "--pretty", "type": "flag", "default": False,
     "description": "美化 JSON（只影响缩进，不改变字段；jsonl 事件流恒为单行）"},
    {"name": "--out", "type": "path", "default": "",
     "description": "输出文件：普通命令写入完整 envelope JSON（stdout 仍返回 envelope，"
                    "meta.out 给出绝对路径 / 字节数 / sha256，原子写）；"
                    "report 写入报告正文（随 --format 为 json / md / html）；"
                    "scan --format jsonl 不支持 --out"},
    {"name": "--log-file", "type": "path", "default": "",
     "description": "诊断日志额外落文件（stderr 之外）"},
    {"name": "--quiet", "type": "flag", "default": False,
     "description": "抑制 stderr 进度与 INFO，不抑制错误"},
    {"name": "--redact-paths", "type": "flag", "default": False,
     "description": "隐私脱敏：把输出里的曲库根路径替换为 <ROOT>"
                    "（data / warnings / error.details / report 正文 / jsonl 事件；"
                    "meta.out 保留实际文件路径以便定位文件）"},
    {"name": "--version", "type": "flag", "default": False,
     "description": "等同 version 命令"},
    {"name": "-h/--help", "type": "flag", "default": False,
     "description": "输出 help envelope（JSON）"},
]

# 在命令之后也接受的全局选项（写后覆盖写前）
_SHARED_GLOBAL_OPTIONS = ("--format", "--out", "--pretty", "--log-file",
                          "--quiet", "--redact-paths")

IMPLEMENTED = ("capabilities", "version", "doctor", "scan", "query", "report",
               "duplicates", "receipts", "advise",
               "verify", "sentinel", "export",
               "plan", "plans", "show-plan", "apply", "undo", "cancel-plan")

#: 各已实现命令所属阶段（capabilities.commands[].phase）
COMMAND_PHASES: Dict[str, int] = {
    "capabilities": 0, "version": 0, "doctor": 0,
    "scan": 1, "query": 1, "report": 1,
    "duplicates": 2, "receipts": 2, "advise": 2,
    "verify": 2, "sentinel": 2, "export": 2,
    "plan": 3, "plans": 3, "show-plan": 3,
    "apply": 3, "undo": 3, "cancel-plan": 3,
}

#: 各命令的输出 schema 标识（cli_schema_version 1.0 内稳定）
COMMAND_OUTPUT_SCHEMAS: Dict[str, str] = {
    "capabilities": "cli.capabilities/1.0",
    "version": "cli.version/1.0",
    "doctor": "cli.doctor/1.0",
    "scan": "cli.scan/1.0",
    "query": "cli.query/1.0",
    "report": "cli.report/1.0",
    "duplicates": "cli.duplicates/1.0",
    "receipts": "cli.receipts/1.0",
    "advise": "cli.advise/1.0",
    "verify": "cli.verify/1.0",
    "sentinel": "cli.sentinel/1.0",
    "export": "cli.export/1.0",
    "plan": "cli.plan/1.0",
    "plans": "cli.plans/1.0",
    "show-plan": "cli.show-plan/1.0",
    "apply": "cli.apply/1.0",
    "undo": "cli.undo/1.0",
    "cancel-plan": "cli.cancel-plan/1.0",
}

COMMAND_BRIEFS: Dict[str, str] = {
    "capabilities": "能力发现：命令、参数范围、schema 标识、退出码与错误码、安全红线",
    "version": "返回 app / engine / schema / cli_schema 四个版本号",
    "doctor": "环境与曲库体检（只读，不写任何业务数据）",
    "scan": "只读扫描音频目录并输出结构化结果（复用 / 写入 .soniccheck 分析缓存，"
            "不改音频文件；--format jsonl 为事件流）",
    "query": "查询已扫描结果，按六态 / 评分 / 标记 / 搜索过滤并分页（只读）",
    "report": "生成确定性报告（汇总、六态分布、失败 / DRM、重点条目；"
              "json / md / html）",
    "duplicates": "只读列出库内重复组与证据（标签 / 内容签名 / 声纹 / 哈希线索），"
                  "不改任何文件",
    "receipts": "只读查看历史操作批次回执与可撤销状态（--batch-id 查看单批次明细）",
    "advise": "按扫描结果生成带证据的规则建议（advisory[]；默认纯规则不改文件；"
              "仅 --llm + --allow-network 同给才启用可选 LLM 建议层，"
              "llm_advisory 独立隔离）",
    "verify": "拿传输清单逐文件校验目标目录，输出结构化差异（只读；不一致退出码 5）",
    "sentinel": "新歌哨兵：默认 dry-run 只读检查新增 / 变化文件；--write 才写「新歌」标记与快照",
    "export": "把已扫描结果导出到指定文件（csv / html / md / json；--out 必填、原子写）",
    "plan": "生成写操作计划（plan rename / organize / dedupe / tag-write），"
            "只写 .soniccheck/ai/plans/ 计划文件",
    "plans": "列出未过期未执行的计划摘要（--all 连同终态一起列；只读）",
    "show-plan": "查看单个计划的参数、状态与影响清单（只读；items 给相对路径）",
    "apply": "校验计划后执行写操作（必须 --confirm；指纹冲突 / 锁占用零写入）",
    "undo": "按回执批次撤销（--dry-run 只读预览；执行需 --confirm）",
    "cancel-plan": "把未执行计划置为 cancelled（文件保留，审计链不丢）",
}

_DIR_PARAM = {
    "name": "dir", "type": "path", "positional": True, "required": True,
    "description": "曲库根目录（绝对路径或相对当前目录；拒绝含 .. 的路径）",
}

# 子命令参数表：既是解析器的来源，也是 capabilities 的来源
COMMAND_PARAMS: Dict[str, List[dict]] = {
    "capabilities": [],
    "version": [],
    "doctor": [
        {"name": "--dir", "type": "path", "required": False, "default": "",
         "description": "曲库根目录；省略时只做环境检查并给 warning，"
                        "不跳过任何已声明检查项之外的静默通过"},
    ],
    "scan": [
        dict(_DIR_PARAM),
        {"name": "--threads", "type": "int", "min": 1, "max": 16, "default": 8,
         "description": "并行分析线程数 1~16（默认 8，与 GUI 一致）"},
        {"name": "--seconds", "type": "int", "min": 5, "max": 120, "default": 30,
         "description": "每首分析前 N 秒 5~120（默认 30，与 GUI 一致）"},
        {"name": "--fresh", "type": "flag", "default": False,
         "description": "忽略状态库缓存强制全量重新分析（结果仍写回缓存）"},
    ],
    "query": [
        dict(_DIR_PARAM),
        {"name": "--verdict", "type": "multi", "choices": list(ALL_VERDICT_KEYS),
         "default": [],
         "description": "按六态机器键过滤，可重复或逗号分隔：true_lossless / "
                        "suspected_upscale / fake_lossless / lossy_transcode / "
                        "error / drm（另含过渡态 analyzing / pending / cancelled "
                        "与 unknown）"},
        {"name": "--verdict-group", "type": "choice",
         "choices": list(VERDICT_GROUPS), "default": "",
         "description": "按两侧聚合过滤（与 --verdict 互斥，不得同给）："
                        "true_side = true_lossless + suspected_upscale；"
                        "fake_side = fake_lossless + lossy_transcode；"
                        "error / drm / 过渡态 / unknown 不属于任一组"},
        {"name": "--min-score", "type": "float", "min": 0, "max": 100,
         "default": None,
         "description": "最低评分（0~100，含端点）；未完成 / 数据不足（无评分）的行被排除"},
        {"name": "--max-score", "type": "float", "min": 0, "max": 100,
         "default": None,
         "description": "最高评分（0~100，含端点）；未完成 / 数据不足（无评分）的行被排除"},
        {"name": "--mark", "type": "choice", "choices": list(MARK_KINDS),
         "default": "",
         "description": "只返回带指定标记的记录：fake_lossless / upscale / "
                        "low_score / duplicate / new_song / drm_protected"},
        {"name": "--search", "type": "string", "default": "",
         "description": "按相对路径 / 文件名子串过滤（不区分大小写）"},
        {"name": "--sort", "type": "choice",
         "choices": ["path", "name", "score_desc", "score_asc"], "default": "path",
         "description": "排序：path（默认）/ name / score_desc / score_asc（无评分的行排最后）"},
        {"name": "--limit", "type": "int", "min": 1, "max": 10000, "default": 100,
         "description": "每页最多返回行数 1~10000（默认 100）"},
        {"name": "--offset", "type": "int", "min": 0, "max": 1000000000,
         "default": 0,
         "description": "跳过前 N 条（翻页，默认 0）"},
    ],
    "report": [
        dict(_DIR_PARAM),
        {"name": "--format", "type": "choice", "choices": ["json", "md", "html"],
         "default": "json", "shared_global": True,
         "description": "报告格式：json（直接进 envelope.data）；"
                        "md / html 必须配合 --out 写文件（stdout 仍是 envelope JSON）"},
        {"name": "--include-rows", "type": "flag", "default": False,
         "description": "报告里附全部明细行（默认只给重点条目）"},
        {"name": "--top", "type": "int", "min": 0, "max": 1000, "default": 10,
         "description": "重点条目 / 失败 / DRM 各列前 N 条（0 表示不列，默认 10）"},
    ],
    "duplicates": [
        dict(_DIR_PARAM),
        {"name": "--min-score", "type": "float", "min": 0, "max": 100,
         "default": None,
         "description": "只保留「建议保留项」评分 ≥ N 的重复组（0~100，含端点）；"
                        "保留项无评分（未完成 / 数据不足）的组被排除"},
        {"name": "--limit", "type": "int", "min": 1, "max": 1000, "default": 50,
         "description": "最多返回重复组数 1~1000（默认 50）"},
        {"name": "--include-ignored", "type": "flag", "default": False,
         "description": "同时返回已人工处理（marks 状态 keep / ignored）的重复组；"
                        "默认只列待处理或未建标记的组"},
    ],
    "receipts": [
        dict(_DIR_PARAM),
        {"name": "--limit", "type": "int", "min": 1, "max": 500, "default": 20,
         "description": "列表模式返回的批次数 1~500（默认 20，按批次 id 倒序）"},
        {"name": "--batch-id", "type": "int", "min": 1, "max": 2147483647,
         "default": None,
         "description": "查看单个批次的回执明细与逐条可撤销状态；不存在报 E_BATCH_NOT_FOUND（10）"},
    ],
    "advise": [
        dict(_DIR_PARAM),
        {"name": "--min-severity", "type": "choice",
         "choices": ["high", "medium", "low"], "default": "low",
         "description": "最低严重度阈值：high 只给高优先 / medium 含中 / low 含全部（默认 low）"},
        {"name": "--limit", "type": "int", "min": 1, "max": 1000, "default": 100,
         "description": "最多返回建议条数 1~1000（默认 100；total 仍给出过滤后的总数）"},
        {"name": "--llm", "type": "flag", "default": False,
         "description": "请求启用可选 LLM 建议层（默认关闭；必须同时给 --allow-network；"
                        "本参数不是联网授权，不改写规则建议）"},
        {"name": "--allow-network", "type": "flag", "default": False,
         "description": "显式授权本次 advise 向既有配置 Provider 发起出站 HTTP 请求"
                        "（必须同时给 --llm；本地 Ollama 同样需要授权；不新增 URL / Key 覆盖）"},
    ],
    "verify": [
        dict(_DIR_PARAM),
        {"name": "--manifest", "type": "path", "required": True, "default": "",
         "description": "传输清单 JSON 路径（manifest.json，由 --export-manifest 或清单导出生成）；"
                        "读取失败 / 非 JSON / 版本不符报 E_MANIFEST_INVALID（13）"},
        {"name": "--limit", "type": "int", "min": 1, "max": 10000, "default": 200,
         "description": "每类差异（缺失 / 多余 / 大小不符 / hash 不符）最多列出的条数 "
                        "1~10000（默认 200；counts 始终给全量）"},
    ],
    "sentinel": [
        dict(_DIR_PARAM),
        {"name": "--write", "type": "flag", "default": False,
         "description": "显式写模式：把新歌写进待处理队列（marks 表新歌标记）并更新哨兵快照；"
                        "默认 dry-run 只读，不写库、不写快照、不改音频"},
        {"name": "--seconds", "type": "int", "min": 5, "max": 120, "default": 30,
         "description": "判断缓存是否命中时的分析时长设置 5~120（默认 30，与哨兵默认一致）"},
    ],
    "export": [
        dict(_DIR_PARAM),
        {"name": "--format", "type": "choice", "choices": ["json", "md", "html", "csv"],
         "default": "json", "shared_global": True,
         "description": "导出文件格式：json（默认，报告文档含全量明细）/ md / html（含频谱证据卡）/ csv；"
                        "必须配合 --out 指定导出文件路径（命令原子写，stdout 仍是 envelope JSON）"},
        {"name": "--verdict-csv", "type": "choice", "choices": ["legacy", "six"],
         "default": "legacy",
         "description": "CSV 判定列模式（仅 --format csv 可用；默认 legacy）："
                        "legacy = 旧 17 列 + 旧行集合（done + DRM）；"
                        "six = 旧 17 列后追加 verdict_key / verdict_label / verdict_group，"
                        "并纳入当前内存中的 error 行；非 CSV 格式显式传值报 E_BAD_ARGS"},
    ],
}


# ---------------------------------------------------------------- Phase 3 写命令参数表
# 计划文件与 journal 都在具体曲库内，所以六个写命令一律带 <dir> 位置参数
# （与只读命令同惯例；见 docs/design/WRITE_SERVICE.md §4 偏差 1）。

_PLAN_ID_PARAM = {
    "name": "plan_id", "type": "string", "positional": True, "required": True,
    "metavar": "PLAN_ID",
    "description": "计划 id（pln_<14 位时间>_<8 位 hex>；用 plans / show-plan 获取）",
}

_SAFE_MODE_PARAM = {
    "name": "--safe-mode", "type": "choice", "choices": ["auto", "on", "off"],
    "default": "auto",
    "description": "安全模式：auto 按用户设置 / on 强制（rename 复制到 "
                   "<曲库父>/<曲库名>_安全输出，源文件零改动、不可自动撤销；"
                   "organize / dedupe / tag-write 与 undo 执行直接拒绝）/ "
                   "off 强制按原路径执行",
}

#: plan 的范围参数（替代语义未定义的 --select；见设计书 §4 偏差 6）
_PLAN_RANGE_PARAMS: List[dict] = [
    {"name": "--verdict", "type": "multi", "choices": list(ALL_VERDICT_KEYS),
     "default": [],
     "description": "只把六态为这些机器键的行纳入计划（可重复或逗号分隔，"
                    "与 query 同口径）；默认全部"},
    {"name": "--verdict-group", "type": "choice",
     "choices": list(VERDICT_GROUPS), "default": "",
     "description": "只把 verdict 属于该聚合组的行纳入计划（与 --verdict 互斥，"
                    "不得同给）：true_side = true_lossless + suspected_upscale；"
                    "fake_side = fake_lossless + lossy_transcode；"
                    "error / drm / 过渡态 / unknown 不属于任一组"},
    {"name": "--rel-path", "type": "string_list", "default": [],
     "description": "只纳入指定相对路径（可重复）：精确匹配或目录前缀"
                    "（如 Album A 或 Album A/01.flac）；默认全部"},
    {"name": "--search", "type": "string", "default": "",
     "description": "按相对路径 / 文件名子串过滤（不区分大小写，与 query 同口径）"},
    {"name": "--ttl-minutes", "type": "int", "min": 5, "max": 10080,
     "default": 1440,
     "description": "计划有效期 5~10080 分钟（默认 1440 = 24 小时）；"
                    "过期计划不可 apply / cancel（E_PLAN_EXPIRED=10）"},
]

#: 二级子命令（仅 plan）：解析器按 ``plan.<子命令>`` 的参数表建，capabilities 输出 subcommands
COMMAND_SUBCOMMANDS: Dict[str, Tuple[str, ...]] = {
    "plan": ("rename", "organize", "dedupe", "tag-write"),
}

#: 已规划未实现的二级子命令：调用它们返回 E_NOT_IMPLEMENTED。
#: v3.2.1（BL-005）落地后已清空；空表保留，capabilities 的 planned_subcommands 仍输出 {}。
PLANNED_SUBCOMMANDS: Dict[str, Tuple[str, ...]] = {}

SUBCOMMAND_BRIEFS: Dict[str, Dict[str, str]] = {
    "plan": {
        "rename": "按命名策略生成重命名计划（只写计划文件）",
        "organize": "按目录模板生成归整计划（只写计划文件；安全模式直接拒绝）",
        "dedupe": "重复组去重计划：非保留项移入 <曲库根>/_待清除/（只写计划文件；"
                  "已人工决定 keep / ignored 的组不动；安全模式直接拒绝）",
        "tag-write": "按 --edits-json 的编辑清单生成标签写回计划（原地改写，只写计划文件；"
                     "安全模式直接拒绝）",
    },
}

COMMAND_PARAMS.update({
    # plan 本身没有参数：参数在二级子命令表里（plan.rename / plan.organize）
    "plan": [],
    "plan.rename": [
        dict(_DIR_PARAM),
        {"name": "--policy", "type": "choice",
         "choices": ["quality", "title-artist", "artist-title"],
         "default": "quality",
         "description": "命名策略：quality（按本次判定加质量标记）/ "
                        "title-artist（歌名-歌手）/ artist-title（歌手-歌名）"},
        *[dict(spec) for spec in _PLAN_RANGE_PARAMS],
    ],
    "plan.organize": [
        dict(_DIR_PARAM),
        {"name": "--template", "type": "string", "default": DEFAULT_TEMPLATE,
         "description": "目录模板（占位符 artist / album / title / track / "
                        "track2 / year；默认 {artist}/{album}/{track2}{title}）"},
        *[dict(spec) for spec in _PLAN_RANGE_PARAMS],
    ],
    "plan.dedupe": [
        dict(_DIR_PARAM),
        *[dict(spec) for spec in _PLAN_RANGE_PARAMS],
    ],
    "plan.tag-write": [
        dict(_DIR_PARAM),
        {"name": "--edits-json", "type": "path", "required": True, "default": "",
         "description": "编辑清单 JSON 文件：{文件路径: {字段: 值}} 逐文件字段映射；"
                        "字段仅 title / artist / album / track / year / cover，"
                        "文件路径相对曲库根（或库内绝对路径）；"
                        "省略的字段保持原值，显式空串 = 清空"},
        *[dict(spec) for spec in _PLAN_RANGE_PARAMS
          if spec["name"] == "--ttl-minutes"],
    ],
    "plans": [
        dict(_DIR_PARAM),
        {"name": "--limit", "type": "int", "min": 1, "max": 500, "default": 50,
         "description": "最多返回计划数 1~500（默认 50，按 created_at 倒序；"
                        "损坏文件如实列出并占名额）"},
        {"name": "--all", "type": "flag", "default": False,
         "description": "连同 applied / cancelled / conflict / 已过期一起列；"
                        "默认只列未过期且仍为 created 的计划"},
    ],
    "show-plan": [
        dict(_DIR_PARAM),
        dict(_PLAN_ID_PARAM),
        {"name": "--items-limit", "type": "int", "min": 1, "max": 10000,
         "default": 500,
         "description": "影响清单最多返回条数 1~10000（默认 500；total 始终给全量）"},
    ],
    "apply": [
        dict(_DIR_PARAM),
        dict(_PLAN_ID_PARAM),
        {"name": "--confirm", "type": "flag", "default": False,
         "description": "显式确认执行（必填；缺失报 E_CONFIRM_REQUIRED=11，零写入）"},
        {"name": "--expect-digest", "type": "string", "default": "",
         "description": "计划摘要（show-plan 的 plan_digest）；与当前计划不符报 "
                        "E_CONFIRM_MISMATCH=11（零写入）"},
        dict(_SAFE_MODE_PARAM),
    ],
    "undo": [
        dict(_DIR_PARAM),
        {"name": "batch_id", "type": "int", "positional": True, "required": True,
         "metavar": "BATCH_ID", "min": 1, "max": 2147483647,
         "description": "回执批次号（用 receipts <dir> 查看；不存在报 "
                        "E_BATCH_NOT_FOUND=10）"},
        {"name": "--confirm", "type": "flag", "default": False,
         "description": "显式确认执行撤销（必填；缺失报 E_CONFIRM_REQUIRED=11，"
                        "零写入）"},
        {"name": "--dry-run", "type": "flag", "default": False,
         "description": "只读预览：列出将撤销与将跳过的条目，不加锁、不写任何东西"
                        "（与 --confirm 同时给出时以预览为准）"},
        {"name": "--entry", "type": "string_list", "default": [],
         "description": "只撤销指定条目（可重复），格式 <source>:<id>，"
                        "source ∈ journal / decision；不给则整批"},
        dict(_SAFE_MODE_PARAM),
    ],
    "cancel-plan": [
        dict(_DIR_PARAM),
        dict(_PLAN_ID_PARAM),
    ],
})


# 已规划未实现的命令：capabilities.planned 与 E_NOT_IMPLEMENTED 共用同一份表。
# Phase 0–2B 的只读命令与 Phase 3 的六个写命令都已落地；v3.2.1（BL-005）后
# plan 的四个二级子命令也全部落地，这里与 PLANNED_SUBCOMMANDS 均为空表。
PLANNED: Dict[str, dict] = {}


class _Parser(argparse.ArgumentParser):
    """把 argparse 的退出路径换成结构化错误。"""

    def error(self, message):  # noqa: D401 —— argparse 覆盖
        raise CliError("E_BAD_ARGS", message,
                       {"usage": self.format_usage().strip(), "prog": self.prog})

    def exit(self, status=0, message=None):
        raise CliError("E_BAD_ARGS", (message or "参数解析提前退出").strip(),
                       {"status": status, "prog": self.prog})


def _int_type(spec: dict):
    name, lo, hi = spec["name"], spec.get("min"), spec.get("max")

    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{name} 必须是整数：{text!r}")
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            raise argparse.ArgumentTypeError(
                f"{name} 须在 {lo}~{hi} 之间，当前 {value}")
        return value
    return parse


def _float_type(spec: dict):
    name, lo, hi = spec["name"], spec.get("min"), spec.get("max")

    def parse(text: str) -> float:
        try:
            value = float(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{name} 必须是数字：{text!r}")
        if value != value:  # NaN
            raise argparse.ArgumentTypeError(f"{name} 必须是数字：{text!r}")
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            raise argparse.ArgumentTypeError(
                f"{name} 须在 {lo:g}~{hi:g} 之间，当前 {value:g}")
        return value
    return parse


def _choice_type(spec: dict):
    name, choices = spec["name"], spec["choices"]

    def parse(text: str) -> str:
        if text not in choices:
            raise argparse.ArgumentTypeError(
                f"{name} 只能是 {'/'.join(choices)} 之一，当前 {text!r}")
        return text
    return parse


def _multi_type(spec: dict):
    name, choices = spec["name"], spec["choices"]

    def parse(text: str) -> list:
        values = [part.strip() for part in str(text).split(",") if part.strip()]
        bad = [part for part in values if part not in choices]
        if not values or bad:
            raise argparse.ArgumentTypeError(
                f"{name} 取值非法：{'/'.join(bad) or text!r}；"
                f"可选 {'/'.join(choices)}")
        return values
    return parse


def build_global_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog=PROG, add_help=False, allow_abbrev=False)
    # choices 不交给 argparse：--format 的合法值按命令区分（FORMAT_CHOICES）
    parser.add_argument("--format", default="json")
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument("--out", default="")
    parser.add_argument("--log-file", dest="log_file", default="")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--redact-paths", dest="redact_paths",
                        action="store_true")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("-h", "--help", dest="help", action="store_true")
    return parser


def _add_shared_globals(parser: argparse.ArgumentParser) -> None:
    """命令解析器也接受全局选项（默认 SUPPRESS：没写就不覆盖命令前的值）。"""
    sup = argparse.SUPPRESS
    parser.add_argument("--format", default=sup)
    parser.add_argument("--pretty", action="store_true", default=sup)
    parser.add_argument("--out", default=sup)
    parser.add_argument("--log-file", dest="log_file", default=sup)
    parser.add_argument("--quiet", action="store_true", default=sup)
    parser.add_argument("--redact-paths", dest="redact_paths",
                        action="store_true", default=sup)


def build_command_parser(command: str) -> argparse.ArgumentParser:
    """建某个命令（或 ``plan.<子命令>``）的参数解析器。

    ``command`` 可以是 ``plan.rename`` 这样的二级键：参数表取
    ``COMMAND_PARAMS[command]``，prog 里把点换成空格。
    """
    parser = _Parser(prog=f"{PROG} {command.replace('.', ' ')}", add_help=False,
                     allow_abbrev=False)
    _add_shared_globals(parser)
    specs = COMMAND_PARAMS.get(command, [])
    # 位置参数先加，保证 `scan <dir> --flag` 与 `scan --flag <dir>` 都能解析
    for spec in specs:
        if not spec.get("positional"):
            continue
        kwargs = {"nargs": "?", "default": "",
                  "metavar": spec.get("metavar", "DIR")}
        if spec["type"] == "int":
            # 位置整数（如 undo 的 batch_id）：默认 None，缺失由 parse_command 报「缺少必填」
            kwargs["type"] = _int_type(spec)
            kwargs["default"] = None
        parser.add_argument(spec["name"], **kwargs)
    for spec in specs:
        if spec.get("positional") or spec.get("shared_global"):
            continue
        kind = spec["type"]
        if kind == "flag":
            parser.add_argument(spec["name"], action="store_true",
                                default=spec.get("default", False))
        elif kind == "int":
            parser.add_argument(spec["name"], type=_int_type(spec),
                                default=spec.get("default", 0),
                                metavar="N")
        elif kind == "float":
            parser.add_argument(spec["name"], type=_float_type(spec),
                                default=spec.get("default", None),
                                metavar="FLOAT")
        elif kind == "choice":
            # argparse 会对「字符串默认值」也套用 type 校验；可选参数的默认 ""
            # 表示未指定，不应被当成非法取值（如 query --mark 的默认空串）。
            default = spec.get("default", "")
            if isinstance(default, str) and default not in spec["choices"]:
                default = None
            parser.add_argument(spec["name"], type=_choice_type(spec),
                                default=default, metavar="CHOICE")
        elif kind == "multi":
            parser.add_argument(spec["name"], type=_multi_type(spec),
                                action="extend", default=[],
                                metavar="KEY")
        elif kind == "string_list":
            # 可重复的自由文本（如 --rel-path / --entry）：每次出现追加一项
            parser.add_argument(spec["name"], action="append",
                                default=list(spec.get("default") or []),
                                metavar="TEXT")
        else:  # string / path
            parser.add_argument(spec["name"], default=spec.get("default", ""),
                                metavar="TEXT")
    return parser


_GLOBAL_VALUE_OPTS = ("--format", "--out", "--log-file")
_GLOBAL_FLAG_OPTS = ("--pretty", "--quiet", "--version", "-h", "--help",
                     "--redact-paths")


def split_argv(argv: List[str]) -> Tuple[argparse.Namespace, str, List[str]]:
    """拆成（全局选项, 子命令, 子命令参数）。

    只看命令**之前**的 token：已知全局选项归全局解析器；未知选项直接
    ``E_BAD_ARGS``；第一个非选项 token 是子命令，其后全部交给命令解析器
    （命令解析器也认全局选项，所以 ``scan <dir> --format json`` 同样成立）。
    """
    tokens = list(argv)
    index = 0
    while index < len(tokens):
        token = tokens[index]
        name = token.split("=", 1)[0]
        if token.startswith("-") and token != "-":
            if name in _GLOBAL_VALUE_OPTS:
                index += 1 if "=" in token else 2
                continue
            if name in _GLOBAL_FLAG_OPTS:
                index += 1
                continue
            raise CliError(
                "E_BAD_ARGS", f"未知全局选项：{name}",
                {"option": name,
                 "usage": build_global_parser().format_usage().strip()})
        globals_ns = build_global_parser().parse_args(tokens[:index])
        return globals_ns, token, tokens[index + 1:]
    globals_ns = build_global_parser().parse_args(tokens)
    return globals_ns, "", []


def _split_subcommand(command: str, rest: List[str]) -> Tuple[str, List[str]]:
    """从命令参数里取出二级子命令 token（仅 ``plan``）。

    允许子命令之前出现共享全局选项（``--format`` / ``--out`` / ``--log-file``
    带值，``--pretty`` / ``--quiet`` / ``--redact-paths`` 不带值）；其它选项出现在
    子命令之前一律 ``E_BAD_ARGS``（无法判断它是否带值，避免把值当成子命令）。
    """
    value_opts = {"--format", "--out", "--log-file"}
    flag_opts = {"--pretty", "--quiet", "--redact-paths"}
    tokens = list(rest or [])
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if not token.startswith("-"):
            return token, tokens[:index] + tokens[index + 1:]
        name = token.split("=", 1)[0]
        if name in value_opts:
            index += 1 if "=" in token else 2
            continue
        if name in flag_opts:
            index += 1
            continue
        raise CliError(
            "E_BAD_ARGS",
            f"{command} 的子命令必须紧跟命令名（其前只允许全局选项），收到：{token}",
            {"command": command, "token": token,
             "available": list(COMMAND_SUBCOMMANDS.get(command, ()))})
    return "", tokens


def parse_command(command: str, rest: List[str],
                  globals_ns=None) -> argparse.Namespace:
    subcommand = ""
    if command in COMMAND_SUBCOMMANDS or command in PLANNED_SUBCOMMANDS:
        subcommand, rest = _split_subcommand(command, rest)
        available = list(COMMAND_SUBCOMMANDS.get(command, ()))
        planned = list(PLANNED_SUBCOMMANDS.get(command, ()))
        if not subcommand:
            raise CliError(
                "E_BAD_ARGS", f"命令 {command} 缺少子命令",
                {"command": command, "available": available, "planned": planned,
                 "usage": f"{PROG} {command} <{'|'.join(available)}> <dir> [选项]"})
        if subcommand in planned:
            raise CliError(
                "E_NOT_IMPLEMENTED",
                f"{command} {subcommand} 计划在后续批次实现（BL-005）",
                {"command": command, "subcommand": subcommand, "phase": "3",
                 "available": available, "planned": planned})
        if subcommand not in available:
            raise CliError(
                "E_BAD_ARGS", f"未知子命令：{command} {subcommand}",
                {"command": command, "subcommand": subcommand,
                 "available": available, "planned": planned})
    spec_key = f"{command}.{subcommand}" if subcommand else command
    parser = build_command_parser(spec_key)
    ns, unknown = parser.parse_known_args(list(rest))
    if unknown:
        raise CliError("E_BAD_ARGS", f"未知参数：{' '.join(unknown)}",
                       {"unknown": list(unknown), "command": command,
                        "usage": parser.format_usage().strip()})
    if command == "export" and any(
            tok == "--verdict-csv" or tok.startswith("--verdict-csv=")
            for tok in (rest or [])):
        # 区分「未显式传（默认 legacy）」与「显式传 legacy/six」：非 CSV 格式
        # 显式传任一枚举值都必须报 E_BAD_ARGS（M-6 / 任务书 §5.4）。
        setattr(ns, "_verdict_csv_explicit", True)
    if globals_ns is not None:
        # 命令之后显式给出的全局选项覆盖命令之前的值（SUPPRESS 保证「没写不覆盖」）
        for key, value in vars(ns).items():
            setattr(globals_ns, key, value)
        ns = globals_ns
    for spec in COMMAND_PARAMS.get(spec_key, []):
        if spec.get("positional") and spec.get("required"):
            if not getattr(ns, spec["name"], ""):
                raise CliError(
                    "E_BAD_ARGS", f"缺少必填参数 <{spec['name']}>",
                    {"param": spec["name"], "command": command,
                     "usage": parser.format_usage().strip()})
    if subcommand:
        setattr(ns, "subcommand", subcommand)
    return ns


def subcommand_specs(command: str) -> List[dict]:
    """给 capabilities 用的二级子命令表（含未实现的 planned）。"""
    briefs = SUBCOMMAND_BRIEFS.get(command, {})
    out = []
    for name in COMMAND_SUBCOMMANDS.get(command, ()):
        out.append({"name": name, "implemented": True,
                    "summary": briefs.get(name, ""),
                    "params": COMMAND_PARAMS.get(f"{command}.{name}", [])})
    for name in PLANNED_SUBCOMMANDS.get(command, ()):
        out.append({"name": name, "implemented": False,
                    "summary": briefs.get(name, ""), "params": []})
    return out


def usage_text() -> str:
    text = (build_global_parser().format_usage().strip()
            + "\n子命令：" + "、".join(IMPLEMENTED))
    for command, subs in COMMAND_SUBCOMMANDS.items():
        text += f"\n{command} 子命令：" + "、".join(subs)
    return text


def help_text() -> str:
    lines = [build_global_parser().format_help().strip(), "", "子命令："]
    for name in IMPLEMENTED:
        lines.append(f"  {name}  {COMMAND_BRIEFS[name]}")
    for command, subs in COMMAND_SUBCOMMANDS.items():
        lines.append(f"  {command} 子命令：" + "、".join(subs))
    return "\n".join(lines)


def command_briefs() -> List[dict]:
    out = []
    for name in IMPLEMENTED:
        item = {"name": name, "summary": COMMAND_BRIEFS[name]}
        if name in COMMAND_SUBCOMMANDS:
            item["subcommands"] = list(COMMAND_SUBCOMMANDS[name])
            item["planned_subcommands"] = list(
                PLANNED_SUBCOMMANDS.get(name, ()))
        out.append(item)
    return out