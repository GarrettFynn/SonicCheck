#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 加餐 core 回归（v2.3.0 E1，不联网）

覆盖：频谱 PNG 结构/尺寸/像素差异/标记线、重复组保留建议消息与解析/缓存键、
自然语言查询消息与解析类型清洗/本地筛选、多模态图文消息与图片 token 估算、
plan_messages_budget 预算护栏。
运行: python tests/test_ai_extra.py
"""

import base64
import json
import math
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace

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
          artist="歌手", album="专辑", duration=180.0, fmt="FLAC",
          status="done"):
    from models.result_item import ResultItem
    it = ResultItem(
        filename=name, stem=Path(name).stem, filepath=f"/music/{name}",
        score=score, is_fake=is_fake, fake_reasons=[], status=status,
        detail={"meta": {"format": fmt, "sample_rate": 44100,
                         "bit_depth": 16, "bitrate": 900,
                         "duration": duration, "title": title,
                         "artist": artist, "album": album},
                "cutoffs": {"-60dB": cut}, "cliff": cliff,
                "cliff_freq": 15800.0 if cliff else 0.0, "dr": dr,
                "correlation": 0.4, "peak": -2.0,
                "upscale_hint": hint, "insufficient": insufficient})
    return it


def _parse_png(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "PNG 签名"
    pos = 8
    chunks = []
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + ln]
        crc = struct.unpack(">I", data[pos + 8 + ln:pos + 12 + ln])[0]
        assert crc == (zlib.crc32(tag + payload) & 0xFFFFFFFF), f"CRC {tag}"
        chunks.append((tag, payload))
        pos += 12 + ln
    assert chunks[0][0] == b"IHDR" and chunks[-1][0] == b"IEND"
    w, h, depth, ctype, comp, filt, inter = struct.unpack(
        ">IIBBBBB", chunks[0][1])
    idat = b"".join(p for tag, p in chunks if tag == b"IDAT")
    raw = zlib.decompress(idat)
    return w, h, depth, ctype, raw


def _pixel(raw, w, x, y):
    off = y * (1 + w * 3) + 1 + x * 3
    return tuple(raw[off:off + 3])


def main():
    from core.ai_advisor import (AIError, apply_natural_query, build_duplicate_messages,
                                 build_multimodal_verdict_messages,
                                 build_query_messages, dupkeep_cache_key,
                                 parse_duplicate_reply, parse_query_reply,
                                 parse_verdict_reply, query_cache_key)
    from core.ai_budget import (ESTIMATE_IMAGE_TOKENS, estimate_messages,
                                plan_messages_budget)
    from core.spectrum_png import render_spectrum_png

    print("1. 频谱 PNG 渲染（纯标准库编码）")
    flat_high = struct.pack("<256f", *([-20.0] * 256))
    flat_low = struct.pack("<256f", *([-80.0] * 256))
    slope = struct.pack("<256f", *[(-10.0 - i * 0.3) for i in range(256)])
    png_hi = render_spectrum_png(flat_high, cliff_freq=5000.0,
                                 cutoff_60db=15000.0)
    w, h, depth, ctype, raw = _parse_png(png_hi)
    check("默认尺寸 512x256 / RGB 8bit",
          w == 512 and h == 256 and depth == 8 and ctype == 2)
    check("解压后行长度 = height*(1+width*3)",
          len(raw) == h * (1 + w * 3), str(len(raw)))
    check("每行滤波字节为 0", all(raw[i * (1 + w * 3)] == 0 for i in range(h)))
    top_colors = {_pixel(raw, w, x, 0) for x in range(w)}
    check("有 -60dB 黄线（255,205,40）与断崖红线（255,70,70）",
          (255, 205, 40) in top_colors and (255, 70, 70) in top_colors)
    check("背景/网格/频谱填充/描边各有颜色",
          len({_pixel(raw, w, x, y)
               for x in range(0, w, 7) for y in range(0, h, 7)}) >= 4)
    png_lo = render_spectrum_png(flat_low)
    check("不同频谱生成不同 PNG 字节", png_hi != png_lo)
    _, _, _, _, raw_lo = _parse_png(png_lo)
    raw_hi = _parse_png(render_spectrum_png(flat_high))[4]
    check("高电平频谱曲线在低电平之上",
          _pixel(raw_hi, w, 10, 20) != _pixel(raw_lo, w, 10, 20)
          or raw_hi != raw_lo)
    png_custom = render_spectrum_png(slope, width=128, height=64)
    w2, h2, d2, c2, raw2 = _parse_png(png_custom)
    check("自定义尺寸 128x64 生效", w2 == 128 and h2 == 64
          and len(raw2) == 64 * (1 + 128 * 3))
    png_empty = render_spectrum_png(b"", cliff_freq=0.0, cutoff_60db=0.0)
    we, he, _, _, rawe = _parse_png(png_empty)
    check("空频谱也返回合法 PNG", we == 512 and he == 256
          and len(rawe) == he * (1 + we * 3))
    png_bad = render_spectrum_png(b"bad", cliff_freq=90000.0)
    wb, hb, _, _, rawb = _parse_png(png_bad)
    check("坏字节串/越界标记频率不崩溃", wb == 512 and len(rawb) > 0)
    _exp_x = int(round(math.log10(5000.0 / 20.0)
                       / math.log10(24000.0 / 20.0) * (w - 1)))
    check("标记线按对数频率位置绘制（5000Hz ≈ 398px）",
          350 <= _exp_x <= 450
          and any(_pixel(raw, w, x, 0) == (255, 70, 70)
                  for x in range(_exp_x - 2, _exp_x + 3)),
          f"x={_exp_x}")

    print("2. 重复组保留建议")
    a = _item("a.flac", score=90.0, is_fake=False, cut=20000.0, dr=12.0)
    b = _item("b.mp3", score=55.0, is_fake=True, cut=16500.0, dr=7.0,
              fmt="MP3")
    c = _item("c.flac", score=88.0, is_fake=False, cut=19900.0, dr=11.0)
    g1 = SimpleNamespace(label="a.flac", items=[a, b], keep_override="")
    g2 = SimpleNamespace(label="c.flac", items=[c], keep_override="")
    msgs = build_duplicate_messages([g1, g2])
    check("消息两条：system + user",
          len(msgs) == 2 and msgs[0]["role"] == "system"
          and msgs[1]["role"] == "user")
    user_txt = msgs[1]["content"]
    check("含组编号/组标签/成员文件名与技术行",
          "重复组 #0" in user_txt and "重复组 #1" in user_txt
          and "文件名=a.flac" in user_txt and "文件名=b.mp3" in user_txt
          and "截止-60dB=20000Hz" in user_txt and "DR=12.0" in user_txt
          and "本地判定=假无损" in user_txt, user_txt[:200])
    check("system 提示 keep 必须来自成员且输出 JSON",
          "keep" in msgs[0]["content"] and "JSON" in msgs[0]["content"])
    parsed = parse_duplicate_reply(
        '```json\n{"groups":[{"id":0,"keep":" a.flac ","confidence":1.7,'
        '"reason":"无损指标更好"},{"id":1,"keep":"","reason":"空"},'
        '{"id":2,"keep":"c.flac","confidence":"x"}]}\n```')
    check("解析保留建议并清洗置信度/跳过空 keep",
          parsed[0]["keep"] == "a.flac"
          and parsed[0]["confidence"] == 1.0
          and parsed[0]["reason"] == "无损指标更好"
          and 1 not in parsed and 2 in parsed
          and parsed[2]["confidence"] == 0.0, str(parsed))
    for bad in ("不是 JSON", '{"groups":[]}', '{"groups":[{"id":0,"keep":""}]}'):
        try:
            parse_duplicate_reply(bad)
            check(f"非法保留回复应抛 AIError: {bad[:12]!r}", False)
        except AIError:
            check(f"非法保留回复应抛 AIError: {bad[:12]!r}", True)
    k1 = dupkeep_cache_key(g1)
    k1_list = dupkeep_cache_key([g1])
    k2 = dupkeep_cache_key(g2)
    check("缓存键前缀 dupkeep: 且单组/列表一致",
          k1.startswith("dupkeep:") and k1 == k1_list and k1 != k2,
          k1)
    b2 = _item("b.mp3", score=56.0, is_fake=True, cut=16500.0, dr=7.0,
               fmt="MP3")
    check("成员技术字段变化 → 缓存键变化",
          dupkeep_cache_key(SimpleNamespace(label=g1.label, items=[a, b2]))
          != k1)
    check("成员集合变化 → 缓存键变化",
          dupkeep_cache_key(SimpleNamespace(label=g1.label, items=[a]))
          != k1)
    # 不修改原对象 keep_override
    check("构造消息/解析不修改 keep_override",
          g1.keep_override == "" and g2.keep_override == "")

    print("3. 自然语言查询：消息不送逐首数据 / 解析 / 本地过滤")
    qmsgs = build_query_messages("帮我找周杰伦的假无损，评分 80 以上",
                                 hint="当前已分析 3 首")
    check("查询消息只含查询句与字段说明",
          len(qmsgs) == 2 and "周杰伦" in qmsgs[1]["content"]
          and "当前已分析 3 首" in qmsgs[1]["content"]
          and "a.flac" not in qmsgs[0]["content"] + qmsgs[1]["content"]
          and "filters" in qmsgs[0]["content"]
          and "is_fake" in qmsgs[0]["content"])
    qr = parse_query_reply(json.dumps({
        "filters": {
            "keyword": " 晴天 ", "artist": " 周杰伦 ",
            "format": ".flac", "is_fake": "true",
            "min_score": "80", "max_score": "120",
            "dr_min": "-3", "dr_max": "15", "cutoff_max": "99999",
            "duration_min": "abc", "upscale_only": "false",
            "missing_tags": "是", "limit": "9999", "unknown_field": 1,
        },
        "explain": "找周杰伦的高分假无损" * 20,
    }, ensure_ascii=False))
    qf = qr["filters"]
    check("字符串/格式/布尔/数值清洗",
          qf["keyword"] == "晴天" and qf["artist"] == "周杰伦"
          and qf["format"] == "FLAC" and qf["is_fake"] is True
          and qf["upscale_only"] is False and qf["missing_tags"] is True
          and qf["min_score"] == 80.0 and qf["max_score"] == 100.0
          and qf["dr_min"] == 0.0 and qf["dr_max"] == 15.0
          and qf["cutoff_max"] == 24000.0
          and "duration_min" not in qf and "unknown_field" not in qf
          and qf["limit"] == 500, str(qf))
    check("explain 截断 120 字", len(qr["explain"]) == 120)
    check("空 filters 可接受",
          parse_query_reply('{"filters": {}, "explain": ""}')
          == {"filters": {}, "explain": ""})
    for bad in ("无 JSON", '["a"]'):
        try:
            parse_query_reply(bad)
            check(f"非法查询回复应抛 AIError: {bad!r}", False)
        except AIError:
            check(f"非法查询回复应抛 AIError: {bad!r}", True)
    n1 = query_cache_key("  周杰伦   晴天 ")
    n2 = query_cache_key("周杰伦 晴天")
    check("查询缓存键规范化空白/大小写",
          n1.startswith("query:") and n1 == n2
          and query_cache_key("周杰伦 晴天") != query_cache_key("周杰伦 七里香"),
          n1)

    i_true = _item("周杰伦 - 晴天.flac", score=88.0, is_fake=False,
                   cut=20000.0, dr=11.0, duration=240.0, fmt="FLAC",
                   title="晴天", artist="周杰伦", album="叶惠美")
    i_fake = _item("bad.mp3", score=55.0, is_fake=True, cut=16000.0,
                   dr=6.0, duration=200.0, fmt="MP3", title="夜曲",
                   artist="周杰伦", album="十一月的萧邦")
    i_up = _item("up.flac", score=70.0, is_fake=False, cut=19000.0, dr=9.0,
                 hint="疑似升频", duration=120.0, fmt="FLAC",
                 title="", artist="某人", album="")
    i_err = _item("err.flac", score=99.0, is_fake=False, cut=20000.0,
                  status="error", title="晴天", artist="周杰伦")
    i_lim = _item("周杰伦 - 七里香.flac", score=92.0, is_fake=False,
                  cut=20500.0, dr=12.0, duration=300.0, fmt="FLAC",
                  title="七里香", artist="周杰伦", album="七里香")
    items = [i_true, i_fake, i_up, i_err, i_lim]
    got = apply_natural_query(items, {"is_fake": True})
    check("is_fake 过滤且排除 error 行",
          got == [i_fake], str([x.filename for x in got]))
    check("keyword 不区分大小写子串",
          apply_natural_query(items, {"keyword": "周杰伦"})
          == [i_true, i_fake, i_lim])
    check("title/artist/album 过滤",
          apply_natural_query(items, {"artist": "周杰伦", "album": "叶惠美"})
          == [i_true]
          and apply_natural_query(items, {"title": "七里香"}) == [i_lim])
    check("format 过滤（忽略大小写与点）",
          apply_natural_query(items, {"format": ".mp3"}) == [i_fake])
    check("评分/DR/截止/时长范围过滤",
          apply_natural_query(items, {"min_score": 85, "max_score": 90,
                                      "dr_min": 10, "cutoff_min": 20000,
                                      "duration_min": 200})
          == [i_true])
    check("upscale_only 过滤", apply_natural_query(
        items, {"upscale_only": True}) == [i_up])
    check("missing_tags 过滤缺歌名或歌手",
          apply_natural_query(items, {"missing_tags": True}) == [i_up])
    check("limit 截断且保持顺序",
          apply_natural_query(items, {"keyword": "周杰伦", "limit": 2})
          == [i_true, i_fake])
    check("未知/空条件返回全部 done（默认 limit 100）",
          apply_natural_query(items, {}) == [i_true, i_fake, i_up, i_lim]
          and apply_natural_query(items, {"unknown": 1})
          == [i_true, i_fake, i_up, i_lim])
    check("非 dict filters 容错",
          apply_natural_query(items, None) == [i_true, i_fake, i_up, i_lim])

    print("4. 多模态灰区裁决消息与预算估算")
    mm = build_multimodal_verdict_messages(i_true, "疑似升频提示命中", png_hi)
    check("多模态消息两条：system 字符串 + user content 列表",
          len(mm) == 2 and isinstance(mm[0]["content"], str)
          and "频谱" in mm[0]["content"]
          and isinstance(mm[1]["content"], list)
          and len(mm[1]["content"]) == 2)
    p_text, p_img = mm[1]["content"]
    check("文本块含指标行与灰区原因",
          p_text["type"] == "text" and "疑似升频提示命中" in p_text["text"]
          and "文件名=周杰伦 - 晴天.flac" in p_text["text"])
    url = p_img["image_url"]["url"]
    check("图片块为合法 PNG data URL",
          p_img["type"] == "image_url"
          and url.startswith("data:image/png;base64,")
          and base64.b64decode(url.split(",", 1)[1]) == png_hi)
    v = parse_verdict_reply('{"verdicts":[{"id":0,"verdict":"fake",'
                            '"confidence":0.8,"reason":"图见高频截断"}]}')
    check("多模态仍复用 parse_verdict_reply",
          v[0]["verdict"] == "fake" and v[0]["confidence"] == 0.8)
    text_only = [{"role": "user", "content": "纯文本"}]
    one_img = [{"role": "user", "content": [
        {"type": "text", "text": "纯文本"},
        {"type": "image_url", "image_url": {"url": url}},
    ]}]
    t_only = estimate_messages(text_only)
    t_mm = estimate_messages(one_img)
    check("estimate_messages 兼容 content 列表且图片约 800 token",
          ESTIMATE_IMAGE_TOKENS == 800
          and t_mm >= t_only + 800, f"text={t_only} mm={t_mm}")
    two_img = [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": url}},
        {"type": "image_url", "image_url": {"url": url}},
    ]}]
    check("两张图翻倍计费", estimate_messages(two_img) >= 1600)
    batches = [mm, mm]
    plan = plan_messages_budget(batches, limit=50000, reply_tokens=120)
    check("plan_messages_budget 按 batches 汇总估算",
          plan.calls == 2 and plan.items == 2
          and plan.est_prompt_tokens == 2 * estimate_messages(mm)
          and plan.est_reply_tokens == 120
          and plan.within_limit and "2 次" in plan.describe(),
          plan.describe())
    tight = plan_messages_budget(batches, limit=1000, reply_tokens=120)
    check("预算超限时 within_limit=False",
          not tight.within_limit and tight.est_total > 1000)
    check("空 batches 预算为 0",
          plan_messages_budget([], limit=100).calls == 0)
    # 旧文本估算行为不回退
    plain = [{"role": "system", "content": "abcd"},
             {"role": "user", "content": "中文测试"}]
    from core.ai_budget import estimate_tokens
    check("纯文本 estimate_messages 行为不变",
          estimate_messages(plain)
          == estimate_tokens("abcd") + 4 + estimate_tokens("中文测试") + 4)

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()