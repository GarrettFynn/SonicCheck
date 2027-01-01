#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BL-006 Step 1：core 层 AI 客户端元数据 + CLI LLM 建议纯函数测试。

全程不发网络请求（monkeypatch 标准库 / fake chat_fn）。
运行: python tests/test_bl006_step1.py
"""

import errno
import io
import json
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


class _FakeResp:
    def __init__(self, raw):
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        self._raw = raw

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _ok_body(content):
    return json.dumps({
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5,
                  "total_tokens": 15},
    }, ensure_ascii=False)


def _cfg(**over):
    from core.ai_config import AIConfig
    data = dict(
        provider_type="openai_compatible",
        base_url="https://example.test/v1",
        model="gpt-test",
        api_key="sk-test-key-123",
        enabled=True,
        max_tokens=200000,
    )
    data.update(over)
    return AIConfig(**data)


def _valid_reply():
    return {
        "summary": "整体建议：先处理高风险规则，再人工复核。",
        "suggestions": [
            {
                "title": "先处理假无损",
                "detail": "结合证据人工复核假无损项。",
                "priority": "high",
                "related_rule_ids": ["RULE_FAKE_LOSSLESS_REVIEW",
                                     "RULE_NOT_OUTBOUND",
                                     "RULE_FAKE_LOSSLESS_REVIEW"],
                "confidence": 0.8,
            },
            {
                "title": "再看低分",
                "detail": "抽查低分文件来源。",
                "priority": "low",
                "related_rule_ids": [],
                "confidence": 0.4,
            },
            {
                "title": "补查重复组",
                "detail": "核对重复组成员。",
                "priority": "medium",
                "related_rule_ids": ["RULE_FAKE_LOSSLESS_REVIEW"],
                "confidence": 0.6,
            },
        ],
    }


def _ctx(**over):
    data = {
        "rule_summary": {
            "total": 3, "returned": 3,
            "by_severity": {"high": 1, "medium": 2, "low": 0},
            "by_rule": {"RULE_FAKE_LOSSLESS_REVIEW": 1,
                        "RULE_LOW_SCORE_REVIEW": 2},
        },
        "rules": [
            {"rule_id": "RULE_FAKE_LOSSLESS_REVIEW", "severity": "high",
             "title": "疑似假无损，建议人工复核", "count": 1,
             "suggested_action": "查看频谱与判定依据"},
            {"rule_id": "RULE_LOW_SCORE_REVIEW", "severity": "medium",
             "title": "综合评分偏低，建议核实来源", "count": 2,
             "suggested_action": "核实来源与码率"},
        ],
        "unverified_count": 1,
        "filters": {"min_severity": "low", "limit": 100},
    }
    data.update(over)
    return data


def _expect_advisory_error(fn):
    from core.ai_advise import AdvisoryError
    try:
        fn()
    except AdvisoryError as exc:
        return exc
    return None


def main():
    from core import ai_advise as AA
    from core.ai_client import (AIError, _NoRedirectHandler, chat,
                                extract_json)
    from core.ai_config import AIConfig

    print("1. AIError 元数据向后兼容 / 构造兼容")
    old = AIError("旧文本")
    check("旧构造仍可用，元数据默认 None",
          str(old) == "旧文本" and old.status_code is None
          and old.kind is None and old.reason_code is None)
    rich = AIError("新文本", status_code=503, kind="http",
                   reason_code="HTTP_503")
    check("可选关键字元数据可读且文本不变",
          str(rich) == "新文本" and rich.status_code == 503
          and rich.kind == "http" and rich.reason_code == "HTTP_503")

    cfg_ok = _cfg()
    msgs = [{"role": "user", "content": "hi"}]

    print("2. chat：超时 / HTTP / 响应分类（类型与 cause，不匹配文本）")
    orig_urlopen = urllib.request.urlopen
    orig_build_opener = urllib.request.build_opener
    seen_reqs = []

    def raise_html(code, body=b"server body"):
        fp = io.BytesIO(body)
        return urllib.error.HTTPError(
            "https://example.test/v1/chat/completions", code, "Err",
            {}, fp)

    def _raise(exc):
        def _fn(req, timeout=None):
            raise exc
        return _fn

    cases = [
        ("TimeoutError", _raise(TimeoutError("t")), "timeout", "TIMEOUT"),
        ("socket.timeout", _raise(socket.timeout("t")), "timeout",
         "TIMEOUT"),
        ("URLError(TimeoutError)", _raise(
            urllib.error.URLError(TimeoutError("t"))), "timeout", "TIMEOUT"),
        ("URLError(OSError ETIMEDOUT)", _raise(urllib.error.URLError(
            OSError(errno.ETIMEDOUT, "t"))), "timeout", "TIMEOUT"),
        ("URLError 文本含 timeout 但非超时类型", _raise(
            urllib.error.URLError("timeout text")), "network",
         "NETWORK_ERROR"),
        ("ConnectionResetError", _raise(ConnectionResetError("reset")),
         "network", "NETWORK_ERROR"),
        ("HTTP 503", _raise(raise_html(503, b"upstream down")), "http",
         "HTTP_503"),
        ("HTTP 302", _raise(raise_html(302, b"redirect")), "http",
         "HTTP_302"),
    ]
    try:
        for name, fake, kind, reason in cases:
            urllib.request.urlopen = fake
            try:
                chat(cfg_ok, msgs)
                got = None
            except AIError as exc:
                got = exc
            check(f"chat 失败分类：{name}",
                  got is not None and got.kind == kind
                  and got.reason_code == reason
                  and (kind != "http"
                       or got.status_code == int(reason.split("_")[1])),
                  f"got={got!r}/{getattr(got, 'kind', None)}/"
                  f"{getattr(got, 'reason_code', None)}")

        # HTTP 503 文本保持旧口径（含状态行与响应体摘要）
        urllib.request.urlopen = _raise(raise_html(503, b"upstream down"))
        try:
            chat(cfg_ok, msgs)
            http_exc = None
        except AIError as exc:
            http_exc = exc
        check("HTTP 错误文本保持既有口径（含响应体前 300 字）",
              http_exc is not None
              and str(http_exc).startswith("HTTP 503 Err：upstream down"))

        # 响应解析失败 → response / MALFORMED_JSON 或 SCHEMA_INVALID
        urllib.request.urlopen = lambda req, timeout=None: _FakeResp(
            b"not json")
        try:
            chat(cfg_ok, msgs)
            bad_json = None
        except AIError as exc:
            bad_json = exc
        check("响应非 JSON → kind=response / MALFORMED_JSON",
              bad_json is not None and bad_json.kind == "response"
              and bad_json.reason_code == "MALFORMED_JSON"
              and str(bad_json).startswith("响应不是 JSON"))

        urllib.request.urlopen = lambda req, timeout=None: _FakeResp(
            json.dumps({"choices": []}))
        try:
            chat(cfg_ok, msgs)
            bad_shape = None
        except AIError as exc:
            bad_shape = exc
        check("响应缺 choices → kind=response / SCHEMA_INVALID",
              bad_shape is not None and bad_shape.kind == "response"
              and bad_shape.reason_code == "SCHEMA_INVALID"
              and str(bad_shape).startswith("响应结构异常"))

        # 配置类错误保持原文本，并带 config 元数据
        for name, bad_cfg, expected in [
            ("OpenAI 空 key", _cfg(api_key=""), "请先填写 API Key"),
            ("空 base_url", _cfg(base_url=""), "请先填写 Base URL"),
            ("非法 base_url", _cfg(base_url="file:///etc/passwd"),
             "Base URL 只支持 http/https"),
        ]:
            try:
                chat(bad_cfg, msgs)
                cfg_exc = None
            except AIError as exc:
                cfg_exc = exc
            check(f"配置错误文本兼容且 kind=config：{name}",
                  cfg_exc is not None and str(cfg_exc) == expected
                  and cfg_exc.kind == "config"
                  and cfg_exc.reason_code in ("MISSING_API_KEY",
                                              "INVALID_BASE_URL"))

        print("3. chat：allow_redirects 默认兼容 / False 禁用重定向")
        seen_reqs.clear()

        def fake_urlopen(req, timeout=None):
            seen_reqs.append(req)
            return _FakeResp(_ok_body("pong"))

        urllib.request.urlopen = fake_urlopen
        res_default = chat(cfg_ok, msgs)
        check("默认 allow_redirects=True 走 urlopen 且返回内容",
              res_default["content"] == "pong" and len(seen_reqs) == 1)

        built = []
        opened = []

        class _FakeOpener:
            def open(self, req, timeout=None):
                opened.append(req)
                return _FakeResp(_ok_body("pong-no-redirect"))

        def fake_build_opener(*handlers):
            built.extend(handlers)
            return _FakeOpener()

        urllib.request.build_opener = fake_build_opener
        urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("allow_redirects=False 不应调用 urlopen"))
        res_no_redirect = chat(cfg_ok, msgs, allow_redirects=False)
        handler = built[0] if built else None
        check("allow_redirects=False 使用自定义无重定向 opener",
              res_no_redirect["content"] == "pong-no-redirect"
              and isinstance(handler, _NoRedirectHandler)
              and len(opened) == 1)
        check("_NoRedirectHandler.redirect_request 返回 None（拒绝跟随）",
              handler is not None and handler.redirect_request(
                  opened[0], None, 302, "Found", {}, "https://evil.test/x")
              is None)
    finally:
        urllib.request.urlopen = orig_urlopen
        urllib.request.build_opener = orig_build_opener

    print("4. 出站载荷白名单（聚合计数 + 静态规则目录）")
    c_root = "CANARY_ROOT_9f3a"
    c_file = "CANARY_FILENAME_7c1d.flac"
    c_song = "CANARY_SONG_42"
    c_artist = "CANARY_ARTIST_88"
    c_tag = "CANARY_TAG_zz"
    c_evidence = "CANARY_EVIDENCE_q"
    c_secret = "CANARY_SECRET_KEY_123"
    summary = {
        "total": 4, "returned": 4,
        "by_severity": {"high": 1, "medium": 2, "low": 1},
        "by_rule": {"RULE_FAKE_LOSSLESS_REVIEW": 1,
                    "RULE_LOW_SCORE_REVIEW": 2,
                    "RULE_DRM_PROTECTED": 1},
        "rel_path": c_file, "rows": [{"title": c_song}],
    }
    rules = [
        {"rule_id": "RULE_FAKE_LOSSLESS_REVIEW", "severity": "high",
         "title": "疑似假无损，建议人工复核", "count": 1,
         "suggested_action": "查看频谱与判定依据",
         "rel_path": c_file, "evidence": [c_evidence]},
        {"rule_id": "RULE_LOW_SCORE_REVIEW", "severity": "medium",
         "title": "综合评分偏低，建议核实来源", "count": 0,
         "suggested_action": "核实来源与码率"},
        {"rule_id": "RULE_DRM_PROTECTED", "severity": "low",
         "title": "受 DRM 保护，未进入分析", "count": 1,
         "suggested_action": "仅合规提示"},
    ]
    msgs_out = AA.build_messages(summary, rules, 2,
                                 {"min_severity": "medium", "limit": 50})
    check("messages 为 system + user 两条",
          len(msgs_out) == 2 and msgs_out[0]["role"] == "system"
          and msgs_out[1]["role"] == "user")
    payload = json.loads(msgs_out[1]["content"])
    check("顶层只含白名单键",
          set(payload) == {"kind", "schema", "scope", "rule_summary",
                           "rules", "unverified_count"})
    check("scope / rule_summary 键与值来自白名单",
          payload["scope"] == {"min_severity": "medium", "limit": 50}
          and set(payload["rule_summary"]) == {"total", "returned",
                                               "by_severity", "by_rule"}
          and payload["rule_summary"]["total"] == 4
          and payload["unverified_count"] == 2)
    check("rules 仅保留 count>0、按传入顺序、字段白名单",
          [r["rule_id"] for r in payload["rules"]]
          == ["RULE_FAKE_LOSSLESS_REVIEW", "RULE_DRM_PROTECTED"]
          and all(set(r) == {"rule_id", "severity", "title", "count",
                             "suggested_action"} for r in payload["rules"])
          and payload["rules"][0]["suggested_action"]
          == "查看频谱与判定依据")
    joined = json.dumps(msgs_out, ensure_ascii=False)
    canaries = [c_root, c_file, c_song, c_artist, c_tag, c_evidence,
                c_secret]
    check("业务载荷 / 提示词不含任何用户数据或凭据 canary",
          all(c not in joined for c in canaries))
    check("send 内容是固定 kind/schema 且无顶层额外字段",
          payload["kind"] == "soniccheck.advise_summary"
          and payload["schema"] == "1.0"
          and "rel_path" not in joined and "rows" not in joined
          and "evidence" not in payload["rules"][0])

    print("5. extract_json 容错与 parse_reply 严格校验")
    raw_valid = json.dumps(_valid_reply(), ensure_ascii=False)
    check("extract_json：纯 JSON / 围栏 / 前后解释",
          isinstance(extract_json(raw_valid), dict)
          and isinstance(extract_json("```json\n" + raw_valid + "\n```"),
                         dict)
          and isinstance(extract_json("说明：\n" + raw_valid + "\n结束"),
                         dict))
    allowed = ["RULE_FAKE_LOSSLESS_REVIEW"]
    parsed = AA.parse_reply(raw_valid, allowed)
    check("parse_reply：按优先级稳定排序并重编号",
          [s["priority"] for s in parsed["suggestions"]]
          == ["high", "medium", "low"]
          and [s["id"] for s in parsed["suggestions"]]
          == ["llm_001", "llm_002", "llm_003"]
          and all(s["source"] == "llm"
                  and set(s) == {"id", "source", "priority", "title",
                                 "detail", "related_rule_ids", "confidence"}
                  for s in parsed["suggestions"]))
    check("related_rule_ids 仅保留出站规则且去重",
          parsed["suggestions"][0]["related_rule_ids"]
          == ["RULE_FAKE_LOSSLESS_REVIEW"]
          and parsed["suggestions"][1]["related_rule_ids"]
          == ["RULE_FAKE_LOSSLESS_REVIEW"])
    check("围栏 / 前后解释文字也能严格解析",
          AA.parse_reply("```json\n" + raw_valid + "\n```", allowed)
          == parsed
          and AA.parse_reply("好的：\n" + raw_valid + "\n完成", allowed)
          == parsed)

    def expect(name, obj_or_raw, code="E_LLM_RESPONSE_INVALID",
               reason="SCHEMA_INVALID"):
        content = (obj_or_raw if isinstance(obj_or_raw, str)
                   else json.dumps(obj_or_raw, ensure_ascii=False))
        exc = _expect_advisory_error(
            lambda: AA.parse_reply(content, allowed))
        check(name, exc is not None and exc.code == code
              and exc.reason_code == reason,
              f"got={getattr(exc, 'reason_code', None)}")

    expect("非 JSON → MALFORMED_JSON", "完全不是 JSON",
           reason="MALFORMED_JSON")
    expect("空内容 → MALFORMED_JSON", "", reason="MALFORMED_JSON")
    expect("顶层非 dict → MALFORMED_JSON", [1, 2, 3],
           reason="MALFORMED_JSON")

    base = _valid_reply()
    d = json.loads(json.dumps(base)); d["summary"] = 123
    expect("summary 非 str → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["summary"] = "   "
    expect("summary 空串 → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); del d["summary"]
    expect("summary 缺失 → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["summary"] = "长" * 300
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("summary 超 200 字截断为 200", len(p["summary"]) == 200)

    d = json.loads(json.dumps(base)); d["suggestions"] = []
    expect("suggestions 0 条 → EMPTY_SUGGESTIONS", d,
           reason="EMPTY_SUGGESTIONS")
    d = json.loads(json.dumps(base)); d["suggestions"] = [
        dict(base["suggestions"][0]) for _ in range(6)]
    expect("suggestions >5 条 → SCHEMA_INVALID（拒绝不截断）", d)
    d = json.loads(json.dumps(base)); d["suggestions"] = "no"
    expect("suggestions 非 list → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"] = ["no"]
    expect("suggestion 项非 dict → SCHEMA_INVALID", d)

    d = json.loads(json.dumps(base)); d["suggestions"][0]["title"] = ""
    expect("title 空串 → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["title"] = 1
    expect("title 非 str → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["title"] = "题" * 80
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("title 超 60 字截断为 60", len(p["suggestions"][0]["title"]) == 60)

    d = json.loads(json.dumps(base)); d["suggestions"][0]["detail"] = None
    expect("detail 非 str → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["detail"] = ""
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("detail 允许空串", p["suggestions"][0]["detail"] == "")
    d = json.loads(json.dumps(base)); d["suggestions"][0]["detail"] = "细" * 300
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("detail 超 200 字截断为 200",
          len(p["suggestions"][0]["detail"]) == 200)

    d = json.loads(json.dumps(base)); del d["suggestions"][0]["priority"]
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("priority 缺省为 medium",
          p["suggestions"][0]["priority"] == "medium")
    d = json.loads(json.dumps(base)); d["suggestions"][0]["priority"] = "urgent"
    expect("priority 非法值 → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["priority"] = None
    expect("priority 显式 null → SCHEMA_INVALID", d)

    d = json.loads(json.dumps(base)); d["suggestions"][0]["related_rule_ids"] = "RULE_X"
    expect("related_rule_ids 非 list → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["related_rule_ids"] = [1]
    expect("related_rule_ids 含非 str → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["related_rule_ids"] = ["NOT_A_RULE"]
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("未知 related_rule_ids 丢弃为空列表",
          p["suggestions"][0]["related_rule_ids"] == [])

    d = json.loads(json.dumps(base)); del d["suggestions"][0]["confidence"]
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("confidence 缺省 0.5", p["suggestions"][0]["confidence"] == 0.5)
    for bad_conf, label in [(True, "bool"), ("0.5", "str"), (float("nan"), "NaN"),
                            (float("inf"), "Infinity")]:
        d = json.loads(json.dumps(base))
        d["suggestions"][0]["confidence"] = bad_conf
        expect(f"confidence {label} → SCHEMA_INVALID", d)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["confidence"] = -1.5
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("confidence 下界夹到 0.0", p["suggestions"][0]["confidence"] == 0.0)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["confidence"] = 2
    p = AA.parse_reply(json.dumps(d, ensure_ascii=False), allowed)
    check("confidence 上界夹到 1.0",
          p["suggestions"][0]["confidence"] == 1.0)
    d = json.loads(json.dumps(base)); d["suggestions"][0]["confidence"] = "bad"
    expect("confidence 非法文本 → SCHEMA_INVALID", d)

    print("6. sanitize_usage 三键白名单")
    good = {"prompt_tokens": 10, "completion_tokens": 3,
            "total_tokens": 13, "extra": 1}
    check("合法 usage 只保留三键", AA.sanitize_usage(good) == {
        "prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13})
    check("usage 非 dict / 空 dict → None",
          AA.sanitize_usage(None) is None
          and AA.sanitize_usage([]) is None
          and AA.sanitize_usage({}) is None)
    for bad in ({"prompt_tokens": -1}, {"prompt_tokens": True},
                {"prompt_tokens": 1.5}, {"prompt_tokens": "1"},
                {"prompt_tokens": None}):
        check(f"usage 非法值整体 None: {bad!r}",
              AA.sanitize_usage(bad) is None)
    check("部分键保留且不补造",
          AA.sanitize_usage({"prompt_tokens": 7, "extra": 2})
          == {"prompt_tokens": 7})

    print("7. classify_ai_error 结构化分类（不匹配文本）")
    table = [
        (AIError("x", kind="timeout"), "E_LLM_TRANSIENT", "TIMEOUT", True),
        (AIError("x", kind="network"), "E_LLM_TRANSIENT",
         "NETWORK_ERROR", True),
        (AIError("x", kind="http", status_code=408), "E_LLM_TRANSIENT",
         "HTTP_408", True),
        (AIError("x", kind="http", status_code=425), "E_LLM_TRANSIENT",
         "HTTP_425", True),
        (AIError("x", kind="http", status_code=429), "E_LLM_TRANSIENT",
         "HTTP_429", True),
        (AIError("x", kind="http", status_code=500), "E_LLM_TRANSIENT",
         "HTTP_500", True),
        (AIError("x", kind="http", status_code=503), "E_LLM_TRANSIENT",
         "HTTP_503", True),
        (AIError("x", kind="http", status_code=599), "E_LLM_TRANSIENT",
         "HTTP_599", True),
        (AIError("x", kind="http", status_code=301), "E_LLM_UNAVAILABLE",
         "HTTP_301", False),
        (AIError("x", kind="http", status_code=302), "E_LLM_UNAVAILABLE",
         "HTTP_302", False),
        (AIError("x", kind="http", status_code=303), "E_LLM_UNAVAILABLE",
         "HTTP_303", False),
        (AIError("x", kind="http", status_code=400), "E_LLM_UNAVAILABLE",
         "HTTP_400", False),
        (AIError("x", kind="http", status_code=401), "E_LLM_UNAVAILABLE",
         "HTTP_401", False),
        (AIError("x", kind="http", status_code=403), "E_LLM_UNAVAILABLE",
         "HTTP_403", False),
        (AIError("x", kind="http", status_code=404), "E_LLM_UNAVAILABLE",
         "HTTP_404", False),
        (AIError("x", kind="http", status_code=422), "E_LLM_UNAVAILABLE",
         "HTTP_422", False),
        (AIError("x", kind="response", reason_code="MALFORMED_JSON"),
         "E_LLM_RESPONSE_INVALID", "MALFORMED_JSON", True),
        (AIError("x", kind="response", reason_code="SCHEMA_INVALID"),
         "E_LLM_RESPONSE_INVALID", "SCHEMA_INVALID", True),
        (AIError("x", kind="config", reason_code="MISSING_API_KEY"),
         "E_LLM_UNAVAILABLE", "MISSING_API_KEY", False),
        (AIError("x", kind="config", reason_code="INVALID_BASE_URL"),
         "E_LLM_UNAVAILABLE", "INVALID_BASE_URL", False),
    ]
    for exc, code, reason, retry in table:
        r = AA.classify_ai_error(exc)
        check(f"分类 {exc.kind}/{exc.status_code or exc.reason_code}",
              r["code"] == code and r["reason_code"] == reason
              and r["retryable"] is retry,
              str(r))
    r = AA.classify_ai_error(AIError("timeout HTTP 503 secret", kind="network"))
    check("文本含 timeout/HTTP 503 仍按 kind=network 分类",
          r["reason_code"] == "NETWORK_ERROR"
          and r["code"] == "E_LLM_TRANSIENT"
          and "secret" not in json.dumps(r, ensure_ascii=False))
    r = AA.classify_ai_error(AIError("timeout happened", kind="http",
                                     status_code=400))
    check("文本含 timeout 仍按 HTTP 400 分类（不靠文本）",
          r["reason_code"] == "HTTP_400" and r["retryable"] is False)
    r = AA.classify_ai_error(AIError("no metadata"))
    check("无元数据兜底不会泄漏原文",
          r["code"] == "E_LLM_UNAVAILABLE"
          and "no metadata" not in json.dumps(r, ensure_ascii=False))

    print("8. preflight_check（按 Provider 限定保险箱）")
    check("未启用 → LLM_DISABLED",
          (AA.preflight_check(_cfg(enabled=False)) or {}).get("reason_code")
          == "LLM_DISABLED")
    check("非法 base_url → INVALID_BASE_URL",
          (AA.preflight_check(_cfg(base_url="ftp://x")) or {}
           ).get("reason_code") == "INVALID_BASE_URL")
    check("OpenAI 缺 key → MISSING_API_KEY",
          (AA.preflight_check(_cfg(api_key=""), vault_locked=False) or {}
           ).get("reason_code") == "MISSING_API_KEY")
    check("OpenAI 缺 key + 锁定保险箱 → PORTABLE_VAULT_LOCKED",
          (AA.preflight_check(_cfg(api_key=""), vault_locked=True) or {}
           ).get("reason_code") == "PORTABLE_VAULT_LOCKED")
    check("OpenAI 有可用 key 时锁定保险箱不阻断",
          AA.preflight_check(_cfg(), vault_locked=True) is None)
    ollama = _cfg(provider_type="ollama", api_key="", base_url="http://127.0.0.1:11434/v1")
    check("Ollama + 锁定保险箱不阻断", AA.preflight_check(
        ollama, vault_locked=True) is None)

    print("9. 预算计划：cfg.max_tokens + 固定回复 1200，超限不调用")
    msgs_b = AA.build_messages(_ctx()["rule_summary"], _ctx()["rules"], 1,
                               _ctx()["filters"])
    plan = AA.plan_budget(msgs_b, cfg_ok)
    check("预算计划 calls=1 / reply=1200 / limit=cfg.max_tokens",
          plan.calls == 1 and plan.est_reply_tokens == 1200
          and plan.limit == 200000 and plan.within_limit)
    tight = _cfg(max_tokens=10)
    calls = []
    res_tight = AA.run_llm_advisory(
        tight, _ctx(),
        chat_fn=lambda *a, **k: calls.append((a, k)) or {})
    check("预算超限返回 preflight_error 且不调用 chat_fn",
          res_tight["status"] == "preflight_error"
          and res_tight["llm_advisory"] is None
          and res_tight["error"]["code"] == "E_LLM_BUDGET_EXCEEDED"
          and res_tight["error"]["retryable"] is False
          and res_tight["error"]["budget"]["within_limit"] is False
          and calls == [])

    print("10. run_llm_advisory 编排：成功 / 运行期失败 / skip")
    seen = []

    def fake_ok(cfg, messages, **kwargs):
        seen.append((messages, kwargs))
        return {"content": json.dumps(_valid_reply(), ensure_ascii=False),
                "usage": {"prompt_tokens": 12, "completion_tokens": 8,
                          "total_tokens": 20, "extra": 99}}

    res = AA.run_llm_advisory(cfg_ok, _ctx(), chat_fn=fake_ok)
    adv = res["llm_advisory"]
    check("成功：status=ok / schema / evidence_scope / 独立字段",
          res["status"] == "ok" and res["policy_status"] == "ok"
          and adv["schema"] == "cli.advise.llm/1.0"
          and adv["status"] == "ok" and adv["source"] == "llm"
          and adv["evidence_scope"] == "aggregate_only"
          and adv["provider_type"] == "openai_compatible"
          and adv["model"] == "gpt-test"
          and len(adv["suggestions"]) == 3
          and adv["suggestions"][0]["id"] == "llm_001"
          and adv["usage"] == {"prompt_tokens": 12,
                               "completion_tokens": 8,
                               "total_tokens": 20}
          and adv["budget"]["calls"] == 1
          and adv["budget"]["est_reply_tokens"] == 1200)
    check("chat_fn 被要求 max_tokens=1200 / allow_redirects=False / 单次",
          len(seen) == 1
          and seen[0][1].get("max_tokens") == 1200
          and seen[0][1].get("temperature") == 0.2
          and seen[0][1].get("allow_redirects") is False)

    secret_error = AIError(
        "HTTP 500 boom sk-test-key-123 CANARY_ROOT_9f3a",
        kind="network", reason_code="NETWORK_ERROR")
    res_fb = AA.run_llm_advisory(
        cfg_ok, _ctx(), chat_fn=lambda *a, **k: (_ for _ in ()).throw(
            secret_error))
    fb = res_fb["llm_advisory"]
    dump_fb = json.dumps(res_fb, ensure_ascii=False)
    check("运行期失败：status=fallback / 规则回退标识 / 安全错误结构",
          res_fb["status"] == "fallback"
          and res_fb["policy_status"] == "fallback_rule_only"
          and fb["status"] == "fallback" and fb["summary"] == ""
          and fb["suggestions"] == [] and fb["usage"] is None
          and fb["error"]["code"] == "E_LLM_TRANSIENT"
          and fb["error"]["reason_code"] == "NETWORK_ERROR"
          and fb["error"]["retryable"] is True
          and "sk-test-key-123" not in dump_fb
          and "CANARY_ROOT_9f3a" not in dump_fb
          and "boom" not in dump_fb)

    for label, content, reason in [
        ("非法 JSON", "{bad", "MALFORMED_JSON"),
        ("0 条建议", json.dumps({"summary": "x", "suggestions": []}),
         "EMPTY_SUGGESTIONS"),
        ("6 条建议", json.dumps({"summary": "x", "suggestions": [
            {"title": f"t{i}", "detail": "d"} for i in range(6)]}),
         "SCHEMA_INVALID"),
    ]:
        res_bad = AA.run_llm_advisory(
            cfg_ok, _ctx(),
            chat_fn=lambda *a, _c=content, **k: {"content": _c,
                                                 "usage": {}})
        check(f"响应不可用（{label}）→ fallback / E_LLM_RESPONSE_INVALID/"
              f"{reason}",
              res_bad["status"] == "fallback"
              and res_bad["llm_advisory"]["error"]["code"]
              == "E_LLM_RESPONSE_INVALID"
              and res_bad["llm_advisory"]["error"]["reason_code"] == reason
              and res_bad["llm_advisory"]["error"]["retryable"] is True)

    class _ExplodingCfg:
        @property
        def enabled(self):
            raise AssertionError("skip 路径不得读取配置")

    skip_calls = []
    res_skip = AA.run_llm_advisory(
        _ExplodingCfg(), {"skip_reason": "NO_DATA"},
        chat_fn=lambda *a, **k: skip_calls.append(1))
    check("skip NO_DATA：不读配置 / 不调 chat / 结构正确",
          res_skip["status"] == "skipped" and not skip_calls
          and res_skip["llm_advisory"]["status"] == "skipped"
          and res_skip["llm_advisory"]["reason_code"] == "NO_DATA"
          and res_skip["llm_advisory"]["provider_type"] is None
          and res_skip["llm_advisory"]["model"] is None
          and res_skip["llm_advisory"]["budget"] is None
          and res_skip["llm_advisory"]["usage"] is None)
    res_skip2 = AA.run_llm_advisory(
        None, {"skip_reason": "NO_RULE_FINDINGS"},
        chat_fn=lambda *a, **k: skip_calls.append(1))
    check("skip NO_RULE_FINDINGS：不读配置 / 不调 chat",
          res_skip2["status"] == "skipped"
          and res_skip2["llm_advisory"]["reason_code"]
          == "NO_RULE_FINDINGS" and not skip_calls)

    # Ollama + 锁定保险箱：编排不阻断，仍发请求（是否带 Authorization
    # 由 Step 2 的 CLI + mock HTTP 验收）
    seen_ol = []
    res_ol = AA.run_llm_advisory(
        ollama, dict(_ctx(), vault_locked=True),
        chat_fn=lambda cfg, m, **k: seen_ol.append(k) or {
            "content": json.dumps(_valid_reply(), ensure_ascii=False),
            "usage": {}})
    check("Ollama + 锁定保险箱：编排成功且不阻断",
          res_ol["status"] == "ok" and len(seen_ol) == 1
          and res_ol["llm_advisory"]["provider_type"] == "ollama")

    # 预检错误不经 chat_fn
    pre_calls = []
    res_pre = AA.run_llm_advisory(
        _cfg(enabled=False), _ctx(),
        chat_fn=lambda *a, **k: pre_calls.append(1))
    check("预检失败返回 preflight_error 且不调用 chat_fn",
          res_pre["status"] == "preflight_error"
          and res_pre["error"]["code"] == "E_LLM_UNAVAILABLE"
          and res_pre["error"]["reason_code"] == "LLM_DISABLED"
          and res_pre["llm_advisory"] is None and not pre_calls)

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
