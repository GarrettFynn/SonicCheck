#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""core/verdicts.py 六态口径回归（BL-001 / DEP-01）。

A. Qt-free：只导入 core.verdicts 时，sys.modules 里没有 PyQt6 / widgets。
B. 单一实现：widgets.result_style / widgets.result_model 再导出的是同一个对象。
C. 六态判定矩阵：标签 / tone / 机器键与 v3.1.0 一致（含优先级与兜底）。
D. 计数、评分与摘要：verdict_counts 键顺序与过渡态开关、score_value / verdict_summary 边界。
运行: python tests/test_verdicts_core.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def main() -> int:
    # ---------------- A. Qt-free ----------------
    from core import verdicts as cv

    leaked = [m for m in sys.modules
              if m == "PyQt6" or m.startswith("PyQt6.")
              or m == "widgets" or m.startswith("widgets.")]
    check("A1 导入 core.verdicts 不加载 PyQt6 / widgets", not leaked,
          str(leaked[:5]) if leaked else "")

    import re  # noqa: E402

    src = (ROOT / "core" / "verdicts.py").read_text(encoding="utf-8")
    bad_imports = [ln for ln in src.splitlines()
                   if re.match(r"\s*(import|from)\s+(PyQt6|widgets)\b", ln)]
    check("A2 源码无 PyQt6 / widgets import 语句", not bad_imports,
          str(bad_imports[:3]) if bad_imports else "")

    from models.result_item import (STATUS_ANALYZING, STATUS_CANCELLED,  # noqa: E402
                                    STATUS_DONE, STATUS_DRM, STATUS_ERROR,
                                    STATUS_PENDING, ResultItem)

    # ---------------- B. 单一实现 ----------------
    import widgets.result_model as rm  # noqa: E402
    import widgets.result_style as rs  # noqa: E402

    check("B1 result_style.verdict_for 与 core 同源",
          rs.verdict_for is cv.verdict_for)
    check("B2 result_style.score_value 与 core 同源",
          rs.score_value is cv.score_value)
    check("B3 result_style.verdict_summary 与 core 同源",
          rs.verdict_summary is cv.verdict_summary)
    check("B4 result_style.verdict_note 与 core 同源",
          rs.verdict_note is cv.verdict_note)
    check("B5 result_style.tone_for_item 与 core 同源",
          rs.tone_for_item is cv.tone_for_item)
    check("B6 result_model.StatusKind 与 core 同源",
          rm.StatusKind is cv.StatusKind)
    check("B7 result_model.kind_of 与 core 同源", rm.kind_of is cv.kind_of)
    check("B8 StatusKind 七值与顺序",
          [k.value for k in cv.StatusKind] == ["true", "fake", "error",
                                               "analyzing", "pending",
                                               "cancelled", "drm"])

    # ---------------- C. 六态判定矩阵 ----------------
    cases = [
        ("真无损",
         ResultItem(status=STATUS_DONE, is_fake=False),
         "真无损", "ok", "true_lossless"),
        ("疑似升频",
         ResultItem(status=STATUS_DONE, is_fake=False,
                    detail={"upscale_hint": "采样率 96k 但截止 18k"}),
         "疑似升频", "warn", "suspected_upscale"),
        ("数据不足仍判真无损",
         ResultItem(status=STATUS_DONE, is_fake=False,
                    detail={"insufficient": True}),
         "真无损", "ok", "true_lossless"),
        ("24bit 低 DR → 假无损",
         ResultItem(status=STATUS_DONE, is_fake=True,
                    fake_reasons=["24bit但DR仅3.2dB，疑似有损源升频"]),
         "假无损", "bad", "fake_lossless"),
        ("DR仅 关键词 → 假无损",
         ResultItem(status=STATUS_DONE, is_fake=True,
                    fake_reasons=["x DR仅 2.0dB"]),
         "假无损", "bad", "fake_lossless"),
        ("截止 → 有损转码",
         ResultItem(status=STATUS_DONE, is_fake=True,
                    fake_reasons=["-60dB截止仅 15000Hz"]),
         "有损转码", "bad", "lossy_transcode"),
        ("截断 → 有损转码",
         ResultItem(status=STATUS_DONE, is_fake=True,
                    fake_reasons=["频谱在 16000Hz 处断崖式截断"]),
         "有损转码", "bad", "lossy_transcode"),
        ("两类原因并存 → 假无损优先",
         ResultItem(status=STATUS_DONE, is_fake=True,
                    fake_reasons=["-60dB截止仅 15000Hz", "24bit但DR仅3.2dB"]),
         "假无损", "bad", "fake_lossless"),
        ("无原因兜底 → 假无损",
         ResultItem(status=STATUS_DONE, is_fake=True, fake_reasons=[]),
         "假无损", "bad", "fake_lossless"),
        ("未知原因文案兜底 → 假无损",
         ResultItem(status=STATUS_DONE, is_fake=True, fake_reasons=["其他原因"]),
         "假无损", "bad", "fake_lossless"),
        ("失败",
         ResultItem(status=STATUS_ERROR, error_message="boom"),
         "失败", "bad", "error"),
        ("DRM 保护", ResultItem(status=STATUS_DRM), "DRM 保护", "warn", "drm"),
        ("分析中", ResultItem(status=STATUS_ANALYZING), "分析中", "info",
         "analyzing"),
        ("等待", ResultItem(status=STATUS_PENDING), "等待", "neutral",
         "pending"),
        ("已取消", ResultItem(status=STATUS_CANCELLED), "已取消", "neutral",
         "cancelled"),
        ("未知状态落等待", ResultItem(status="weird"), "等待", "neutral",
         "pending"),
    ]
    for name, it, label, tone, key in cases:
        got = cv.verdict_for(it)
        check(f"C {name}", got == (label, tone), f"→ {got}")
        check(f"C {name} 机器键", cv.verdict_key(it) == key,
              f"→ {cv.verdict_key(it)}")

    check("C kind_of：done+fake → FAKE",
          cv.kind_of(ResultItem(status=STATUS_DONE, is_fake=True))
          is cv.StatusKind.FAKE)
    check("C kind_of：未知状态 → PENDING",
          cv.kind_of(ResultItem(status="weird")) is cv.StatusKind.PENDING)

    # ---------------- D. 计数 / 评分 / 摘要 ----------------
    rows = [c[1] for c in cases]
    counts = cv.verdict_counts(rows)
    check("D1 六态键顺序", list(counts) == list(cv.VERDICT_KEYS),
          str(list(counts)))
    check("D2 六态计数",
          counts == {"true_lossless": 2, "suspected_upscale": 1,
                     "fake_lossless": 5, "lossy_transcode": 2,
                     "error": 1, "drm": 1}, str(counts))

    counts_all = cv.verdict_counts(rows, include_transitional=True)
    check("D3 含过渡态键顺序",
          list(counts_all) == list(cv.VERDICT_KEYS) + list(cv.TRANSITIONAL_KEYS),
          str(list(counts_all)))
    check("D4 过渡态计数",
          (counts_all["analyzing"], counts_all["pending"],
           counts_all["cancelled"]) == (1, 2, 1))
    check("D5 未出现 unknown 键", "unknown" not in counts_all)
    check("D6 标签 ↔ 键互逆",
          all(cv.VERDICT_LABEL_BY_KEY[k] == lb
              for lb, k in cv.VERDICT_KEY_BY_LABEL.items()))
    check("D7 ALL_VERDICT_KEYS 覆盖全部键",
          set(cv.ALL_VERDICT_KEYS) == set(cv.VERDICT_KEY_BY_LABEL.values()))
    check("D8 未知标签映射到 unknown",
          cv.VERDICT_KEY_BY_LABEL.get("未知") == "unknown")

    check("D9 score_value：done 正常值",
          cv.score_value(ResultItem(status=STATUS_DONE, score=88.0)) == 88.0)
    check("D10 score_value：钳到 100",
          cv.score_value(ResultItem(status=STATUS_DONE, score=120.0)) == 100.0)
    check("D11 score_value：<=0 返回 None",
          cv.score_value(ResultItem(status=STATUS_DONE, score=0.0)) is None)
    check("D12 score_value：非 done 返回 None",
          cv.score_value(ResultItem(status=STATUS_ERROR, score=50.0)) is None)
    check("D13 score_value：insufficient 返回 None",
          cv.score_value(ResultItem(status=STATUS_DONE, score=50.0,
                                    detail={"insufficient": True})) is None)

    check("D14 summary：insufficient 优先于疑似升频",
          cv.verdict_summary(ResultItem(
              status=STATUS_DONE, is_fake=False,
              detail={"insufficient": True, "upscale_hint": "x"}
          )).startswith("数据不足"))
    check("D15 summary：疑似升频给 hint",
          cv.verdict_summary(ResultItem(
              status=STATUS_DONE, is_fake=False,
              detail={"upscale_hint": "采样率 96k 但截止 18k"}
          )) == "采样率 96k 但截止 18k")
    check("D16 summary：失败给错误信息",
          cv.verdict_summary(ResultItem(status=STATUS_ERROR,
                                        error_message="boom")) == "boom")
    check("D17 summary：长错误截断",
          cv.verdict_summary(ResultItem(status=STATUS_ERROR,
                                        error_message="x" * 100)).endswith("…"))
    check("D18 summary：假无损拼原因",
          cv.verdict_summary(ResultItem(status=STATUS_DONE, is_fake=True,
                                        fake_reasons=["a", "b"])) == "a；b。")
    check("D19 summary：等待态",
          cv.verdict_summary(ResultItem(status=STATUS_PENDING)) == "等待分析。")

    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
