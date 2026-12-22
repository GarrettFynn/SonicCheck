#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI Provider 能力与发送预览回归（v3.0-4 / D-14、D-15）

覆盖：
- 旧 ai_config.json（无 config_version/provider_type/capabilities）兼容加载；
- config_version=2 保存回写、provider_type / capabilities.vision 读写；
- Provider-aware ready 与 is_ready：OpenAI 兼容需 key，Ollama 可空 key；
- ai_client.chat：Ollama 空 key 正常 POST 且不带 Authorization；OpenAI
  兼容空 key 被拒绝；只允许 http/https；不打印请求头；
- describe_payload / describe_payload_text：文本/图片计数、估算 token、
  是否含文件名/标签、预览文本绝不泄露 API Key；
- SettingsDialog：Provider 下拉预设、切换不清空 key、视觉勾选、测试连接；
- vision=false 时多模态入口置灰并拒绝请求；旧版读取新配置忽略未知字段。

运行: python tests/test_ai_provider.py
"""

import json
import sys
import tempfile
import types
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
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _item(name="a.flac", title="晴天", artist="周杰伦",
          spectrum=b"\x89PNG\r\n\x1a\n"):
    from models.result_item import STATUS_DONE, ResultItem
    return ResultItem(
        filename=name, stem=Path(name).stem, filepath=f"/music/{name}",
        score=70.0, is_fake=True, fake_reasons=[], status=STATUS_DONE,
        detail={"meta": {"format": "FLAC", "sample_rate": 44100,
                         "bit_depth": 16, "bitrate": 900, "duration": 180.0,
                         "title": title, "artist": artist},
                "cutoffs": {"-60dB": 19000.0}, "cliff": False,
                "cliff_freq": 0.0, "dr": 8.0, "correlation": 0.4,
                "peak": -2.0, "upscale_hint": "", "insufficient": False,
                "spectrum": spectrum})


def main():
    from core import ai_config as AC
    from core.ai_advisor import (build_multimodal_verdict_messages,
                                 build_query_messages,
                                 build_verdict_messages)
    from core.ai_budget import (describe_payload, describe_payload_text,
                                estimate_messages)
    from core.ai_client import AIError, chat
    from core.ai_config import AIConfig, load, save
    from core.ai_providers import (is_ready, profile_from_config,
                                   provider_choices, supports_vision)

    tmp = Path(tempfile.mkdtemp(prefix="aiprovider_"))

    print("1. 旧配置兼容 / config_version=2 回写 / provider+vision 读写")
    old_path = tmp / "old_ai_config.json"
    old_path.write_text(json.dumps({
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "api_key_encrypted": "",
        "max_tokens": 50000,
        "batch_size": 10,
        "enabled": True,
    }, ensure_ascii=False), encoding="utf-8")
    old = load(old_path)
    check("旧无版本配置按 v1 兼容：默认 OpenAI 兼容 + 视觉可用",
          old.provider_type == "openai_compatible"
          and old.capabilities == {"vision": True}
          and old.config_version == AC.CONFIG_VERSION == 2
          and old.base_url == "https://api.deepseek.com/v1"
          and old.model == "deepseek-chat" and old.enabled)
    check("旧配置无 key 时 OpenAI 兼容仍不可用", not old.ready)

    new_path = tmp / "new_ai_config.json"
    cfg_ollama = AIConfig(
        provider_type="ollama", base_url=AC.OLLAMA_BASE_URL,
        model="qwen2.5:7b", api_key="", enabled=True,
        capabilities={"vision": False}, max_tokens=120000, batch_size=12)
    ok, note = save(cfg_ollama, new_path)
    raw = json.loads(new_path.read_text(encoding="utf-8"))
    check("保存写入 config_version=2 / provider_type / capabilities",
          ok and raw.get("config_version") == 2
          and raw.get("provider_type") == "ollama"
          and raw.get("capabilities") == {"vision": False}
          and raw.get("base_url") == AC.OLLAMA_BASE_URL, note)
    loaded = load(new_path)
    check("provider/vision 保存与回读一致",
          loaded.provider_type == "ollama"
          and loaded.capabilities == {"vision": False}
          and loaded.base_url == AC.OLLAMA_BASE_URL
          and loaded.model == "qwen2.5:7b"
          and loaded.enabled and loaded.ready)
    bad_caps = tmp / "bad_caps.json"
    bad_caps.write_text(json.dumps({
        "config_version": 2, "provider_type": "未知端点",
        "capabilities": "坏字段", "enabled": True,
        "base_url": "https://example.test/v1"}, ensure_ascii=False),
        encoding="utf-8")
    bad = load(bad_caps)
    check("未知 provider/capabilities 损坏时回退安全默认",
          bad.provider_type == "openai_compatible"
          and bad.capabilities == {"vision": True}
          and not bad.ready)

    print("2. Provider-aware ready / profile / capabilities")
    check("OpenAI 兼容有 enabled+base+key 才 ready",
          AIConfig(enabled=True, base_url="https://x.test/v1",
                   api_key="sk-1").ready
          and not AIConfig(enabled=True, base_url="https://x.test/v1",
                           api_key="").ready
          and not AIConfig(enabled=False, base_url="https://x.test/v1",
                           api_key="sk-1").ready)
    ol_empty = AIConfig(provider_type="ollama", base_url=AC.OLLAMA_BASE_URL,
                        api_key="", enabled=True)
    ol_no_url = AIConfig(provider_type="ollama", base_url="", enabled=True)
    check("Ollama 空 key 可 ready；缺 base_url/未启用不可用",
          ol_empty.ready and is_ready(ol_empty)
          and not ol_no_url.ready and not is_ready(ol_no_url)
          and not AIConfig(provider_type="ollama", base_url=AC.OLLAMA_BASE_URL,
                           enabled=False).ready)
    check("supports_vision 默认 True，显式 False 生效",
          supports_vision(old) and supports_vision(ol_empty)
          and not supports_vision(cfg_ollama)
          and not supports_vision(types.SimpleNamespace(
              capabilities={"vision": False})))
    prof = profile_from_config(cfg_ollama)
    check("profile_from_config 返回只读能力描述且不含 key",
          prof["type"] == "ollama" and prof["requires_key"] is False
          and prof["vision"] is False
          and prof["default_base_url"] == AC.OLLAMA_BASE_URL
          and "api_key" not in prof)
    choices = provider_choices()
    check("Provider 下拉候选顺序/值正确",
          [c[0] for c in choices]
          == ["openai_compatible", "ollama"]
          and "Ollama" in choices[1][1])

    print("3. ai_client.chat Provider 鉴权 / 协议限制（monkeypatch 无网络）")
    seen = []
    orig_urlopen = urllib.request.urlopen

    def fake_urlopen(req, timeout=None):
        seen.append(req)
        return _FakeResp({
            "choices": [{"message": {"content": "pong"}}],
            "usage": {"total_tokens": 2}})

    urllib.request.urlopen = fake_urlopen
    try:
        res = chat(ol_empty, [{"role": "user", "content": "hi"}],
                   max_tokens=8)
        req = seen[-1] if seen else None
        check("Ollama 空 key 正常 POST /chat/completions",
              res["content"] == "pong" and req is not None
              and req.full_url == AC.OLLAMA_BASE_URL + "/chat/completions"
              and req.get_method() == "POST",
              getattr(req, "full_url", ""))
        check("Ollama 空 key 请求不带 Authorization",
              req is not None and req.get_header("Authorization") is None)
        # 切换 Provider 保留旧 key 时，也绝不把远端 key 发给 Ollama
        seen.clear()
        ol_with_old = AIConfig(provider_type="ollama",
                               base_url=AC.OLLAMA_BASE_URL,
                               api_key="sk-old-openai", enabled=True)
        chat(ol_with_old, [{"role": "user", "content": "hi"}])
        check("Ollama 即使配置里保留了旧 key 也不发送 Authorization",
              seen and seen[-1].get_header("Authorization") is None)
        seen.clear()
        res2 = chat(AIConfig(enabled=True, api_key="sk-openai-real",
                             base_url="https://api.example.test/v1/"),
                    [{"role": "user", "content": "hi"}])
        auth = seen[-1].get_header("Authorization") if seen else None
        check("OpenAI 兼容带 key 请求正常并附 Bearer（base_url 去尾斜杠）",
              res2["content"] == "pong"
              and seen and seen[-1].full_url
              == "https://api.example.test/v1/chat/completions"
              and auth == "Bearer sk-openai-real", str(auth))
        seen.clear()
        try:
            chat(AIConfig(enabled=True, api_key="",
                          base_url="https://api.example.test/v1"),
                 [{"role": "user", "content": "hi"}])
            rejected = False
            err_msg = ""
        except AIError as exc:
            rejected = True
            err_msg = str(exc)
        check("OpenAI 兼容空 key 请求前报「请先填写 API Key」",
              rejected and err_msg == "请先填写 API Key"
              and not seen, err_msg)
        for bad_url in ("file:///etc/passwd",
                        "ftp://example.test/v1",
                        "javascript:alert(1)"):
            try:
                chat(AIConfig(enabled=True, api_key="sk-1",
                              provider_type="ollama", base_url=bad_url),
                     [{"role": "user", "content": "hi"}])
                rejected = False
            except AIError as exc:
                rejected = "http/https" in str(exc)
            check(f"非 http/https base_url 被拒绝: {bad_url}",
                  rejected and not seen)
    finally:
        urllib.request.urlopen = orig_urlopen

    print("4. describe_payload / describe_payload_text（不泄露 key）")
    q_msgs = build_query_messages("周杰伦的假无损，评分 80 以上")
    qd = describe_payload(q_msgs)
    check("查询载荷计数：文本 2 段、无图、无文件名/标签",
          qd["text_items"] == 2 and qd["image_items"] == 0
          and qd["est_tokens"] == estimate_messages(q_msgs) > 0
          and qd["has_filename"] is False and qd["has_tags"] is False,
          str(qd))
    q_text = describe_payload_text(
        q_msgs, summary="查询句 1 条 + 字段说明（不含曲目数据）")
    check("查询预览文案格式与不发送声明正确",
          q_text.startswith("将发送：查询句 1 条 + 字段说明（不含曲目数据）；约 ")
          and "token。不会发送：音频文件、本机绝对路径、API Key。" in q_text,
          q_text)

    v_msgs = build_verdict_messages(
        [_item()], [(_item(), "假无损判定但截止较高（高码率有损，痕迹弱）")])
    vd = describe_payload(v_msgs)
    check("指标行载荷含文件名/标签且文本计数正确",
          vd["text_items"] == 2 and vd["image_items"] == 0
          and vd["has_filename"] and vd["has_tags"], str(vd))
    v_text = describe_payload_text(
        v_msgs,
        summary="指标行 1 条（含文件名、歌名/歌手标签与声学指标）")
    check("指标行预览如实写明含文件名/标签与声学指标",
          "指标行 1 条（含文件名、歌名/歌手标签与声学指标）" in v_text
          and "不会发送：音频文件、本机绝对路径、API Key。" in v_text,
          v_text)

    mm_msgs = build_multimodal_verdict_messages(
        _item(), "假无损判定但截止较高（高码率有损，痕迹弱）", b"png-bytes")
    md = describe_payload(mm_msgs)
    check("多模态载荷：文本 2 段 + 图片 1 张，估算含图片 token",
          md["text_items"] == 2 and md["image_items"] == 1
          and md["est_tokens"] == estimate_messages(mm_msgs)
          and md["est_tokens"] >= 800
          and md["has_filename"] and md["has_tags"], str(md))
    mm_text = describe_payload_text(
        mm_msgs,
        summary="指标行 1 条（含文件名、歌名/歌手标签与声学指标）"
                " + 频谱 PNG 1 张")
    check("多模态预览如实写「频谱 PNG 1 张」",
          "频谱 PNG 1 张" in mm_text and "指标行 1 条" in mm_text
          and "约 " in mm_text, mm_text)

    secret = "sk-super-secret-should-never-preview-9988"
    leak_msgs = [{"role": "user",
                  "content": f"Authorization: Bearer {secret}\n文件名=secret.flac"}]
    ld = describe_payload(leak_msgs)
    l_text = describe_payload_text(leak_msgs)
    leaked = (secret in json.dumps(ld, ensure_ascii=False)
              or secret in l_text)
    check("describe_payload/预览文本不序列化 cfg/Authorization 且不含 key",
          not leaked and "Authorization" not in l_text
          and "Authorization" not in json.dumps(ld, ensure_ascii=False)
          and "api_key" not in ld and "cfg" not in ld
          and ld["has_filename"] is True, l_text)

    print("5. SettingsDialog：Provider 预设 / 切换保留 key / 视觉 / 测试连接")
    from PyQt6.QtWidgets import QApplication
    from widgets.settings_dialog import SettingsDialog
    app = QApplication.instance() or QApplication([])

    dlg = SettingsDialog({
        "ai_provider_type": "openai_compatible",
        "ai_base_url": AC.DEFAULT_BASE_URL,
        "ai_model": AC.DEFAULT_MODEL,
        "ai_api_key": "sk-keep-me",
        "ai_vision": True,
        "ai_vault_enabled": False,
    })
    v0 = dlg.values()
    check("SettingsDialog 初值含 provider/vision 字段",
          v0["ai_provider_type"] == "openai_compatible"
          and v0["ai_vision"] is True
          and v0["ai_api_key"] == "sk-keep-me")
    idx_ol = dlg.combo_ai_provider.findData("ollama")
    dlg.combo_ai_provider.setCurrentIndex(idx_ol)
    check("切换到 Ollama 预设填本地地址且不清空已有 key",
          dlg.edit_ai_url.text() == AC.OLLAMA_BASE_URL
          and dlg.edit_ai_key.text() == "sk-keep-me"
          and "可选" in dlg.lbl_ai_key.text())
    seen_fields = []

    def fake_test(fields):
        seen_fields.append(dict(fields))
        return True, "连接成功（Ollama / qwen2.5:7b）"

    dlg.set_test_connection(fake_test)
    dlg.chk_ai_vision.setChecked(False)
    dlg.btn_ai_test.click()
    v1 = dlg.values()
    check("测试连接收到当前 Provider/地址/模型/Key/视觉字段",
          seen_fields and seen_fields[0]["provider_type"] == "ollama"
          and seen_fields[0]["base_url"] == AC.OLLAMA_BASE_URL
          and seen_fields[0]["api_key"] == "sk-keep-me"
          and seen_fields[0]["vision"] is False
          and "连接成功" in dlg.lbl_ai_test.text())
    check("values() 反映 Ollama + vision=False",
          v1["ai_provider_type"] == "ollama"
          and v1["ai_vision"] is False)
    dlg.combo_ai_provider.setCurrentIndex(
        dlg.combo_ai_provider.findData("openai_compatible"))
    check("切回 OpenAI 兼容恢复默认地址且仍保留 key",
          dlg.edit_ai_url.text() == AC.DEFAULT_BASE_URL
          and dlg.edit_ai_key.text() == "sk-keep-me"
          and "可选" not in dlg.lbl_ai_key.text())
    dlg.close()

    print("6. vision=false 多模态入口置灰 / 控制器提前拒绝")
    from widgets.result_table import ResultTable
    from PyQt6.QtWidgets import QMessageBox

    rt = ResultTable()
    rt.set_ai_vision_enabled(False)
    act = rt._ai_actions["verdict_image"]
    check("ResultTable 视觉关闭：多模态菜单项置灰并带 tooltip 说明",
          not act.isEnabled() and "视觉能力" in act.toolTip())
    rt.set_ai_vision_enabled(True)
    check("ResultTable 视觉开启：多模态菜单项恢复可用且 tooltip 恢复说明",
          act.isEnabled() and "频谱 PNG" in act.toolTip()
          and "未声明" not in act.toolTip())
    rt.close()

    import app_controllers as ACtrl
    import main_window as MW
    from PyQt6.QtCore import QSettings
    s = QSettings()
    s.setValue("settings/check_updates", False)
    s.setValue("guide_seen", True)
    s.sync()
    orig_load = ACtrl.load_ai
    try:
        ACtrl.load_ai = lambda: AIConfig(
            enabled=True, provider_type="ollama",
            base_url=AC.OLLAMA_BASE_URL, model="qwen2.5:7b",
            api_key="", capabilities={"vision": False},
            max_tokens=200000, batch_size=10)
        w = MW.MainWindow()
        try:
            act_w = w.result_table._ai_actions["verdict_image"]
            check("MainWindow 启动按配置能力置灰多模态入口",
                  not act_w.isEnabled()
                  and "视觉能力" in act_w.toolTip()
                  and "置灰" in w.result_table.btn_ai.toolTip())
            called = []

            def should_not_start(*a, **k):
                called.append(True)

            w.ops._start_ai = should_not_start
            w.ops._confirm_ai = lambda *a, **k: called.append("confirm") or True
            w.on_ai("verdict_image")
            log_txt = w.log_panel.view.toPlainText()
            check("vision=false 时 on_ai('verdict_image') 提前拒绝且不请求/不确认",
                  not called and "未声明视觉能力" in log_txt
                  and "已禁用" in log_txt, log_txt[-180:])
            # 直接调用内部入口也必须拒绝（防绕过菜单）
            w.ops._ai_multimodal(
                AIConfig(enabled=True, provider_type="ollama",
                         base_url=AC.OLLAMA_BASE_URL, api_key="",
                         capabilities={"vision": False}), None)
            log_txt2 = w.log_panel.view.toPlainText()
            check("直接调用 _ai_multimodal 在 vision=false 同样拒绝",
                  not called and "已禁用" in log_txt2)
        finally:
            w.close()
            app.processEvents()
    finally:
        ACtrl.load_ai = orig_load

    print("7. 旧版 v2.3.0 读新配置忽略未知字段（向后兼容）")

    def legacy_loader(path):
        """按 v2.3.0 口径只取旧字段，遇到新字段直接忽略。"""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        out = {
            "base_url": AC.DEFAULT_BASE_URL,
            "model": AC.DEFAULT_MODEL,
            "timeout": AC.DEFAULT_TIMEOUT,
            "max_tokens": AC.DEFAULT_MAX_TOKENS,
            "batch_size": AC.DEFAULT_BATCH_SIZE,
            "enabled": bool(raw.get("enabled")),
        }
        for field in ("base_url", "model"):
            v = raw.get(field)
            if isinstance(v, str) and v.strip():
                out[field] = v.strip()
        for field in ("timeout", "max_tokens", "batch_size"):
            v = raw.get(field)
            if isinstance(v, int) and v > 0:
                out[field] = v
        return out

    legacy = legacy_loader(new_path)
    check("旧版读取新配置不崩溃且旧字段完整",
          legacy["base_url"] == AC.OLLAMA_BASE_URL
          and legacy["model"] == "qwen2.5:7b"
          and legacy["max_tokens"] == 120000
          and legacy["batch_size"] == 12 and legacy["enabled"] is True)
    check("新配置确实含旧版未知字段（由旧 loader 忽略）",
          "config_version" in raw and "provider_type" in raw
          and "capabilities" in raw
          and legacy.keys() == {"base_url", "model", "timeout",
                                "max_tokens", "batch_size", "enabled"})

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())