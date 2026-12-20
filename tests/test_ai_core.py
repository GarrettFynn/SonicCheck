#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 辅助 core 层回归（DEC-013 批 2a）

覆盖：DPAPI 凭据往返与「绝不密文落盘」、配置读写、JSON 容错解析、token
估算与预算护栏、灰区预筛（省 token 的第一道闸）、三项能力的请求构造与
回复解析、结论缓存绑定输入版本。**全程不发网络请求**。
运行: python tests/test_ai_core.py
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _item(name="a.flac", score=80.0, is_fake=False, cut=20000.0, dr=10.0,
          hint="", insufficient=False, cliff=False, title="歌名",
          artist="歌手", duration=180.0):
    from models.result_item import STATUS_DONE, ResultItem
    return ResultItem(
        filename=name, stem=Path(name).stem, filepath=f"/music/{name}",
        score=score, is_fake=is_fake, fake_reasons=[], status=STATUS_DONE,
        detail={"meta": {"format": "FLAC", "sample_rate": 44100,
                         "bit_depth": 16, "bitrate": 900,
                         "duration": duration, "title": title,
                         "artist": artist},
                "cutoffs": {"-60dB": cut}, "cliff": cliff,
                "cliff_freq": 15800.0 if cliff else 0.0, "dr": dr,
                "correlation": 0.4, "peak": -2.0,
                "upscale_hint": hint, "insufficient": insufficient})


def main():
    from core import dpapi
    from core.ai_advisor import (GREY_BORDER, GREY_UPSCALE, GREY_WEAK_FAKE,
                                 VERDICT_UNCERTAIN, brief_cache_key,
                                 build_brief_messages, build_naming_messages,
                                 build_verdict_messages, is_grey,
                                 library_stats, metric_line,
                                 naming_cache_key, parse_brief_reply,
                                 parse_naming_reply, parse_verdict_reply,
                                 split_grey, verdict_cache_key)
    from core.ai_budget import (estimate_tokens, plan_batches,
                                plan_text_budget, plan_verdict_budget)
    from core.ai_client import AIError, extract_json
    from core.ai_config import AIConfig, load, save
    from core.library_db import LibraryDB

    tmp = Path(tempfile.mkdtemp(prefix="aicore_"))

    print("1. DPAPI 凭据保护")
    enc = dpapi.encrypt("sk-test-12345")
    if enc is None:
        check("DPAPI 不可用时返回 None（调用方不得明文落盘）", True)
    else:
        check("密文带前缀且不含明文",
              enc.startswith("dpapi:") and "sk-test-12345" not in enc)
        check("解密往返一致", dpapi.decrypt(enc) == "sk-test-12345")
        check("空串原样返回", dpapi.encrypt("") == "" and dpapi.decrypt("") == "")
        check("损坏密文按未配置处理（不抛异常）",
              dpapi.decrypt("dpapi:@@@not-base64@@@") == "")

    print("2. 配置读写（key 绝不落明文）")
    cfg_path = tmp / "ai_config.json"
    cfg = AIConfig(base_url="https://api.deepseek.com/v1",
                   model="deepseek-chat", api_key="sk-secret-abc",
                   max_tokens=50000, batch_size=10, enabled=True)
    ok, note = save(cfg, cfg_path)
    check("配置落盘成功", ok and cfg_path.exists(), note)
    raw = cfg_path.read_text(encoding="utf-8")
    check("文件里没有明文 key", "sk-secret-abc" not in raw)
    loaded = load(cfg_path)
    check("读回配置一致",
          loaded.base_url == cfg.base_url and loaded.model == cfg.model
          and loaded.max_tokens == 50000 and loaded.batch_size == 10
          and loaded.enabled)
    if enc is not None:
        check("key 解密读回", loaded.api_key == "sk-secret-abc")
        check("ready 判定", loaded.ready)
    check("文件不存在时返回未启用的默认配置",
          not load(tmp / "不存在.json").enabled)
    check("损坏文件不抛异常", not load(_write(tmp / "bad.json", "{不是 JSON")).enabled)

    print("3. 模型回复的 JSON 容错解析")
    check("纯 JSON", extract_json('{"a":1}') == {"a": 1})
    check("```json 围栏",
          extract_json('```json\n{"a":2}\n```') == {"a": 2})
    check("前后夹解释文字",
          extract_json('好的，结果如下：\n{"a":3}\n希望有帮助') == {"a": 3})
    for bad in ("", "完全没有 JSON", "{坏掉的"):
        try:
            extract_json(bad)
            check(f"非法回复应抛 AIError: {bad[:8]!r}", False)
        except AIError:
            check(f"非法回复应抛 AIError: {bad[:8]!r}", True)

    print("4. token 估算与预算护栏")
    check("中文按字估、英文按 4 字符估",
          estimate_tokens("中文测试") >= 2 and estimate_tokens("abcd") == 2,
          f"中文={estimate_tokens('中文测试')} 英文={estimate_tokens('abcd')}")
    check("空文本为 0", estimate_tokens("") == 0)
    check("批次切分", plan_batches(25, 10) == [10, 10, 5]
          and plan_batches(0, 10) == [] and plan_batches(7, 10) == [7])
    plan = plan_verdict_budget(items=100, batch_size=25, limit=200_000)
    check("预算计划：4 次调用", plan.calls == 4 and plan.items == 100)
    check("预算计划：估算含提示与回复两侧",
          plan.est_prompt_tokens > 0 and plan.est_reply_tokens > 0)
    check("未超上限", plan.within_limit and "token" in plan.describe())
    tight = plan_verdict_budget(items=1000, batch_size=25, limit=10_000)
    check("超上限被拦下", not tight.within_limit)
    text_plan = plan_text_budget("统计摘要" * 50, limit=100_000)
    check("单次文本任务计划", text_plan.calls == 1 and text_plan.within_limit)

    print("5. 灰区预筛（省 token 的第一道闸）")
    clear_true = _item(cut=22000.0, dr=12.0)
    clear_fake = _item(is_fake=True, cut=15000.0, dr=5.0)
    weak_fake = _item(is_fake=True, cut=19500.0, dr=9.0)
    upscale = _item(cut=18000.0, hint="疑似升频（96000Hz 采样但截止仅 18000Hz）")
    border = _item(cut=20000.0, dr=6.5)
    insuff = _item(cut=0.0, dr=0.0, insufficient=True)

    check("明确真无损 → 不送 AI", not is_grey(clear_true)[0])
    check("明确假无损（截止低）→ 不送 AI", not is_grey(clear_fake)[0])
    check("数据不足 → 不送 AI", not is_grey(insuff)[0])
    check("疑似升频 → 灰区", is_grey(upscale) == (True, GREY_UPSCALE))
    check("高码率有损（假无损但截止高）→ 灰区",
          is_grey(weak_fake) == (True, GREY_WEAK_FAKE))
    check("边界截止 + 低 DR → 灰区", is_grey(border) == (True, GREY_BORDER))

    items = [clear_true, clear_fake, weak_fake, upscale, border, insuff]
    grey, reasons = split_grey(items)
    check("6 个样本只送 3 个（明确样本零 token）",
          len(grey) == 3 and len(reasons) == 3,
          f"实得 {len(grey)}")

    print("6. 紧凑指标行")
    line = metric_line(weak_fake, 0)
    est = estimate_tokens(line)
    check("一行指标控制在 200 token 以内（不送 PCM/频谱）",
          30 <= est <= 200, f"实得 {est} token / {len(line)} 字符")
    check("含关键指标",
          all(k in line for k in ("格式=", "截止-60dB=", "DR=", "评分=",
                                  "本地判定=")))
    check("不含频谱数据", "spectrum" not in line)

    print("7. 裁决请求构造与回复解析")
    msgs = build_verdict_messages(grey, reasons)
    check("system + user 两条", len(msgs) == 2 and msgs[0]["role"] == "system")
    check("system 提示词固定（利于 prompt caching）",
          "严格只输出 JSON" in msgs[0]["content"])
    check("user 含全部灰区样本与灰区原因",
          all(f"#{i}" in msgs[1]["content"] for i in range(len(grey)))
          and "灰区原因=" in msgs[1]["content"])

    parsed = parse_verdict_reply(json.dumps({"verdicts": [
        {"id": 0, "verdict": "fake", "confidence": 0.8, "reason": "高频硬截断"},
        {"id": 1, "verdict": "乱写", "confidence": "abc", "reason": "x"},
        {"id": "2", "verdict": "true", "confidence": 1.5, "reason": "y" * 300},
        {"verdict": "fake"},          # 缺 id → 丢弃
    ]}, ensure_ascii=False))
    check("正常条目解析", parsed[0]["verdict"] == "fake"
          and parsed[0]["confidence"] == 0.8)
    check("非法 verdict 降级为 uncertain、非法置信度归零",
          parsed[1]["verdict"] == VERDICT_UNCERTAIN
          and parsed[1]["confidence"] == 0.0)
    check("字符串 id 可解析、置信度夹到 [0,1]、理由截断",
          parsed[2]["confidence"] == 1.0 and len(parsed[2]["reason"]) <= 120)
    check("缺 id 的条目被丢弃", 3 not in parsed)
    try:
        parse_verdict_reply('{"verdicts":[]}')
        check("空结论应抛 AIError", False)
    except AIError:
        check("空结论应抛 AIError", True)

    print("8. 命名建议与整库顾问")
    nmsgs = build_naming_messages([_item(name="01 - 晴天 [320kbps].flac")])
    check("命名请求含文件名与标签",
          "01 - 晴天 [320kbps]" in nmsgs[1]["content"] and "标签歌名=歌名"
          in nmsgs[1]["content"])
    nparsed = parse_naming_reply(
        '{"names":[{"id":0,"name":"周杰伦 - 晴天","confidence":0.9},'
        '{"id":1,"name":"  ","confidence":0.1}]}')
    check("命名解析：空名丢弃", 0 in nparsed and 1 not in nparsed
          and nparsed[0]["name"] == "周杰伦 - 晴天")

    stats = library_stats([clear_true, clear_fake, weak_fake, upscale])
    check("统计摘要字段齐全",
          stats["total"] == 4 and stats["fake"] == 2
          and stats["fake_pct"] == 50.0 and stats["upscale_hints"] == 1
          and "FLAC" in stats["formats"])
    check("空库统计不除零", library_stats([]) == {"total": 0})
    bmsgs = build_brief_messages(stats)
    check("顾问只送摘要不送逐首数据",
          "total" in bmsgs[1]["content"] and "格式=FLAC" not in bmsgs[1]["content"])
    bparsed = parse_brief_reply(
        '{"actions":[{"title":"先清假无损","detail":"…","priority":"high"},'
        '{"title":"","detail":"空标题"}]}')
    check("顾问解析：空标题丢弃、优先级校验",
          len(bparsed) == 1 and bparsed[0]["priority"] == "high")

    print("9. 结论缓存绑定输入版本")
    k1 = verdict_cache_key("a.flac", 100, 1700000000.5)
    check("同一版本同键", k1 == verdict_cache_key("a.flac", 100, 1700000000.5))
    check("文件变了键就变", k1 != verdict_cache_key("a.flac", 101, 1700000000.5))
    check("命名键随主干变",
          naming_cache_key("a.flac", "x") != naming_cache_key("a.flac", "y"))
    check("顾问键随统计变", brief_cache_key(stats) != brief_cache_key(
        dict(stats, fake=99)))

    root = tmp / "music"
    root.mkdir()
    db = LibraryDB(str(root)).open()
    check("无缓存返回 None", db.get_ai_cache(k1) is None)
    db.set_ai_cache(k1, "verdict", "deepseek-chat",
                    {"verdict": "fake", "confidence": 0.8})
    got = db.get_ai_cache(k1)
    check("缓存读回且 payload 已解析",
          got["payload"]["verdict"] == "fake" and got["model"] == "deepseek-chat")
    db.set_ai_cache(k1, "verdict", "gpt-4o-mini", {"verdict": "true"})
    check("同键覆盖更新", db.get_ai_cache(k1)["payload"]["verdict"] == "true")
    check("清空缓存", db.clear_ai_cache() == 1 and db.get_ai_cache(k1) is None)
    db.close()

    print(f"\n✓ 全部 {len(PASS)} 项通过")


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


if __name__ == '__main__':
    main()
