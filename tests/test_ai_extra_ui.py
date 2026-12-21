#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 加餐 UI/控制器回归（v2.3.0 E2，offscreen，不联网）

覆盖：AI 菜单三项新动作与信号键；控制器 dupkeep / query / verdict_image
在桩 `_start_ai` 下的缓存 / 解析 / 校验成员 / 展示路径；自然语言查询不把
逐首数据发给模型；多模态发送合法 PNG data URL 且写 ai_cache(kind='verdict')
带 multimodal 标记。
运行: python tests/test_ai_extra_ui.py
"""

import base64
import json
import os
import struct
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_CFG_BASE = Path(tempfile.mkdtemp(prefix="ai_extra_ui_cfg_"))
os.environ["SONICCHECK_CONFIG_DIR"] = str(_CFG_BASE)

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QInputDialog,  # noqa: E402
                             QMessageBox)

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="ai_extra_ui_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _item(filepath: Path, title: str, artist: str, score: float,
          is_fake: bool, cut: float, dr: float, duration: float,
          spectrum: bytes = b"", fmt: str = "FLAC", album: str = "专辑",
          status: str = "done"):
    from models.result_item import ResultItem
    return ResultItem(
        filename=filepath.name, stem=filepath.stem, filepath=str(filepath),
        score=score, is_fake=is_fake, fake_reasons=[], status=status,
        detail={
            "meta": {"format": fmt, "sample_rate": 44100, "bit_depth": 16,
                     "bitrate": 900, "duration": duration, "title": title,
                     "artist": artist, "album": album},
            "cutoffs": {"-60dB": cut}, "cliff": False, "cliff_freq": 0.0,
            "dr": dr, "correlation": 0.4, "peak": -2.0,
            "upscale_hint": "", "insufficient": False,
            "spectrum": spectrum,
        })


def main():
    print("1. AI 助手菜单三项新动作与信号键")
    from widgets.result_table import ResultTable
    rt = ResultTable()
    acts = [a for a in rt.btn_ai.menu().actions() if not a.isSeparator()]
    texts = [a.text() for a in acts]
    check("菜单 7 项顺序符合",
          texts == ["灰区音质裁决", "多模态灰区裁决（频谱图）",
                    "文件名规范化建议", "整库整理顾问",
                    "重复组保留建议", "自然语言查询…", "AI 设置…"],
          str(texts))
    got_keys = []
    rt.ai_clicked.connect(got_keys.append)
    for a in acts:
        a.trigger()
    check("信号键齐全且顺序正确",
          got_keys == ["verdict", "verdict_image", "naming", "brief",
                       "dupkeep", "query", "settings"], str(got_keys))
    sep_idx = [i for i, a in enumerate(rt.btn_ai.menu().actions())
               if a.isSeparator()]
    check("分隔线两处（brief 后与 query 后）", len(sep_idx) == 2)

    print("2. 控制器桩环境（不联网）")
    import app_controllers as AC
    import main_window as MW
    from core.ai_config import AIConfig
    from core.ai_advisor import (dupkeep_cache_key, query_cache_key,
                                 verdict_cache_key)
    from core.deduper import find_duplicate_groups
    from core.library_db import to_rel

    _s = QSettings()
    _s.setValue("settings/check_updates", False)
    _s.setValue("guide_seen", True)
    _s.sync()

    orig_load_ai = AC.load_ai
    orig_msg_exec = QMessageBox.exec
    orig_get_text = QInputDialog.getText
    shown = []

    def fake_msg_exec(self):
        shown.append({"title": self.windowTitle(), "text": self.text(),
                      "detail": self.detailedText(),
                      "info": self.informativeText()})
        return 0

    QMessageBox.exec = fake_msg_exec

    root = Path(tempfile.mkdtemp(prefix="ai_extra_ui_dir_"))
    fa, fb, fc, fd = (root / "a.flac", root / "b.mp3", root / "c.flac",
                      root / "d.flac")
    for f in (fa, fb, fc, fd):
        f.write_bytes(b"x" * 64)
    spec = struct.pack("<256f", *([-20.0] * 256))
    ia = _item(fa, "晴天", "周杰伦", 90.0, False, 20000.0, 12.0, 180.0)
    ib = _item(fb, "晴天", "周杰伦", 60.0, True, 16000.0, 6.0, 180.0,
               fmt="MP3")
    ic = _item(fc, "七里香", "周杰伦", 85.0, False, 20500.0, 11.0, 200.0)
    id_ = _item(fd, "灰区样本", "某人", 70.0, True, 19000.0, 8.0, 180.0,
                spectrum=spec)
    try:
        AC.load_ai = lambda: AIConfig(
            enabled=True, base_url="https://example.invalid/v1",
            model="test-model", api_key="sk-test-not-used",
            max_tokens=200000, batch_size=10)

        w = MW.MainWindow()
        try:
            w.set_folder(str(root))
            w._results = {str(f): it for f, it in
                          ((fa, ia), (fb, ib), (fc, ic), (fd, id_))}
            db = w._open_library()
            check("状态库可用", db is not None)

            captured = []
            confirmed = []

            def fake_start(cfg, batches, on_done):
                captured.append((cfg, batches, on_done))

            w.ops._start_ai = fake_start
            w.ops._confirm_ai = (
                lambda title, text, info: (confirmed.append(
                    (title, text, info)) or True))

            print("3. 重复组保留建议：分批 / 校验成员 / 写缓存 / 仅建议")
            captured.clear()
            confirmed.clear()
            shown.clear()
            w.on_ai("dupkeep")
            check("发起了 1 批请求", len(captured) == 1)
            _cfg, batches, done_dup = captured[0]
            batch_json = json.dumps(batches, ensure_ascii=False)
            check("消息含组成员文件名与技术行",
                  "a.flac" in batch_json and "b.mp3" in batch_json
                  and "重复组 #0" in batch_json)
            check("确认文案提示仅建议不动文件",
                  any("AI 重复组保留建议" == t for t, _x, _i in confirmed)
                  and "不改保留项" in confirmed[0][2], str(confirmed))
            files_before = sorted(p.name for p in root.iterdir())
            done_dup([(True, json.dumps({"groups": [
                {"id": 0, "keep": "b.mp3", "confidence": 0.66,
                 "reason": "音质更完整"}]}, ensure_ascii=False), {})])
            check("展示保留建议弹窗且含文件名/置信度/仅建议",
                  len(shown) == 1
                  and shown[0]["title"] == "AI 重复组保留建议"
                  and "b.mp3" in shown[0]["detail"]
                  and "66%" in shown[0]["detail"]
                  and "仅建议" in shown[0]["text"]
                  and "不自动改动" in shown[0]["text"], str(shown))
            groups = find_duplicate_groups([ia, ib, ic, id_])
            dup_keys = [dupkeep_cache_key(g) for g in groups]
            cached_dup = [db.get_ai_cache(k) for k in dup_keys
                          if db.get_ai_cache(k) is not None]
            check("保留建议写入 ai_cache(kind='dupkeep')",
                  len(cached_dup) == 1
                  and cached_dup[0]["kind"] == "dupkeep"
                  and cached_dup[0]["payload"]["keep"] == "b.mp3",
                  str(cached_dup))
            check("未改动任何文件/未自动改保留项",
                  sorted(p.name for p in root.iterdir()) == files_before)

            # 校验 keep 必须是组成员：清缓存重来，喂不存在的文件名
            db.clear_ai_cache()
            captured.clear()
            shown.clear()
            w.on_ai("dupkeep")
            _cfg, batches, done_bad = captured[0]
            done_bad([(True, json.dumps({"groups": [
                {"id": 0, "keep": "not_member.flac",
                 "confidence": 0.9, "reason": "瞎猜"}]}), {})])
            check("keep 不在组成员里 → 忽略且不写缓存",
                  not any(db.get_ai_cache(k) is not None
                          for k in [dupkeep_cache_key(g)
                                    for g in find_duplicate_groups(
                                        [ia, ib, ic, id_])])
                  and shown == [])

            # 缓存命中：第二次不再请求
            db.clear_ai_cache()
            captured.clear()
            w.on_ai("dupkeep")
            _cfg, batches, done_ok = captured[0]
            done_ok([(True, json.dumps({"groups": [
                {"id": 0, "keep": "a.flac", "confidence": 0.8,
                 "reason": "评分最高"}]}), {})])
            captured.clear()
            shown.clear()
            w.on_ai("dupkeep")
            check("相同输入第二次命中缓存，不再调用模型",
                  captured == [] and len(shown) == 1
                  and "a.flac" in shown[0]["detail"])

            print("4. 自然语言查询：只送查询句 / 本地过滤 / 缓存")
            db.clear_ai_cache()
            captured.clear()
            confirmed.clear()
            shown.clear()
            asked = []
            QInputDialog.getText = staticmethod(
                lambda *a, **k: (asked.append(a)
                                 or ("周杰伦的真无损，评分80以上", True)))
            w.on_ai("query")
            check("查询输入提示声明作用范围",
                  asked and "作用范围：当前扫描结果，仅已分析成功的曲目"
                  in asked[0][2], str(asked))
            check("发起 1 次查询翻译请求", len(captured) == 1)
            _cfg, batches, done_q = captured[0]
            sent = json.dumps(batches, ensure_ascii=False)
            check("请求只含查询句与字段说明，不含逐首数据",
                  "周杰伦的真无损" in sent and "filters" in sent
                  and "a.flac" not in sent and "七里香" not in sent
                  and "d.flac" not in sent, sent[:200])
            check("查询确认文案声明作用范围且不送逐首数据",
                  any("AI 自然语言查询" == t for t, _x, _i in confirmed)
                  and "不发送逐首曲目数据" in confirmed[0][2]
                  and "作用范围：当前扫描结果（仅已分析成功的曲目）"
                  in confirmed[0][2], str(confirmed))
            done_q([(True, json.dumps({
                "filters": {"artist": "周杰伦", "is_fake": False,
                            "min_score": 80},
                "explain": "周杰伦 80 分以上真无损"},
                ensure_ascii=False), {})])
            check("展示作用范围内命中 2 首与前 100 条清单（仅真无损）",
                  len(shown) == 1
                  and shown[0]["title"] == "自然语言查询结果"
                  and "「周杰伦的真无损，评分80以上」在当前扫描结果命中 2 首"
                       "（仅已分析成功的曲目）" in shown[0]["text"]
                  and "a.flac" in shown[0]["detail"]
                  and "c.flac" in shown[0]["detail"]
                  and "b.mp3" not in shown[0]["detail"], str(shown))
            qkey = query_cache_key("周杰伦的真无损，评分80以上")
            qhit = db.get_ai_cache(qkey)
            check("筛选条件写入 ai_cache(kind='query')",
                  qhit is not None and qhit["kind"] == "query"
                  and qhit["payload"]["filters"]["artist"] == "周杰伦",
                  str(qhit))
            captured.clear()
            shown.clear()
            w.on_ai("query")
            check("同查询句命中缓存不再请求，仍本地过滤展示",
                  captured == [] and len(shown) == 1
                  and "在当前扫描结果命中 2 首" in shown[0]["text"])
            shown.clear()
            w.ops._show_query_results(
                "没有这首歌", {"artist": "不存在的歌手"})
            check("0 命中文案含当前扫描结果与重试提示",
                  len(shown) == 1
                  and "在当前扫描结果命中 0 首（仅已分析成功的曲目）"
                  in shown[0]["text"]
                  and "当前没有命中；可先扫描更多曲库，再试。"
                  in shown[0]["text"], str(shown))

            print("5. 多模态灰区裁决：PNG data URL / 缓存 verdict+multimodal")
            db.clear_ai_cache()
            captured.clear()
            confirmed.clear()
            shown.clear()
            w.on_ai("verdict_image")
            check("灰区样本发起 1 次多模态请求",
                  len(captured) == 1 and len(captured[0][1]) == 1)
            _cfg, batches, done_mm = captured[0]
            mm_msgs = batches[0]
            check("图文消息：system + user content 列表（text+image_url）",
                  isinstance(mm_msgs[0]["content"], str)
                  and "频谱" in mm_msgs[0]["content"]
                  and isinstance(mm_msgs[1]["content"], list)
                  and len(mm_msgs[1]["content"]) == 2)
            url = mm_msgs[1]["content"][1]["image_url"]["url"]
            png = base64.b64decode(url.split(",", 1)[1])
            check("图片是合法 PNG data URL",
                  url.startswith("data:image/png;base64,")
                  and png[:8] == b"\x89PNG\r\n\x1a\n"
                  and struct.unpack(">I", png[16:20])[0] == 512,
                  str(len(png)))
            check("确认文案提示需支持图片输入",
                  any("AI 多模态灰区裁决" == t for t, _x, _i in confirmed)
                  and "支持图片输入" in confirmed[0][2])
            done_mm([(True, json.dumps({"verdicts": [
                {"id": 0, "verdict": "fake", "confidence": 0.82,
                 "reason": "频谱高频断崖"}]}), {})])
            st = os.stat(fd)
            rel = to_rel(db.root, str(fd))
            vkey = verdict_cache_key(rel, st.st_size, st.st_mtime)
            vhit = db.get_ai_cache(vkey)
            check("多模态结论复用 verdict 键写入 ai_cache",
                  vhit is not None and vhit["kind"] == "verdict"
                  and vhit["payload"]["verdict"] == "fake"
                  and vhit["payload"].get("multimodal") is True
                  and vhit["payload"].get("grey_reason")
                  == "假无损判定但截止较高（高码率有损，痕迹弱）"
                  and len(json.dumps(vhit["payload"], ensure_ascii=False)) < 500,
                  str(vhit.get("payload", {}).get("grey_reason")))
        finally:
            w.close()
    finally:
        AC.load_ai = orig_load_ai
        QMessageBox.exec = orig_msg_exec
        QInputDialog.getText = orig_get_text

    os.environ.pop("SONICCHECK_CONFIG_DIR", None)
    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()