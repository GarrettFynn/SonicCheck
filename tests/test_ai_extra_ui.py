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
from PyQt6.QtWidgets import (QAbstractItemView, QApplication,
                             QInputDialog, QMessageBox)  # noqa: E402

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
    orig_warning = QMessageBox.warning
    orig_question = QMessageBox.question
    shown = []
    warnings = []
    questions = []

    def fake_msg_exec(self):
        shown.append({"title": self.windowTitle(), "text": self.text(),
                      "detail": self.detailedText(),
                      "info": self.informativeText()})
        return 0

    def fake_warning(parent, title, text, *a, **k):
        warnings.append((title, text))
        return QMessageBox.StandardButton.Ok

    def fake_question(parent, title, text, *a, **k):
        questions.append((title, text))
        return QMessageBox.StandardButton.Yes

    QMessageBox.exec = fake_msg_exec
    QMessageBox.warning = staticmethod(fake_warning)
    QMessageBox.question = staticmethod(fake_question)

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

            print("3. 重复组保留建议：缓存 v2 / 复核行 / 旧缓存重算")
            review_opens = []
            review_hook = [None]
            orig_review_exec = AC.SuggestionReviewDialog.exec

            def fake_review_exec(self):
                review_opens.append([dict(r) for r in self._rows])
                hook = review_hook[0]
                if hook is not None:
                    return hook(self)
                return AC.SuggestionReviewDialog.DialogCode.Rejected

            AC.SuggestionReviewDialog.exec = fake_review_exec
            captured.clear()
            confirmed.clear()
            shown.clear()
            warnings.clear()
            questions.clear()
            review_opens.clear()
            w.on_ai("dupkeep")
            check("发起了 1 批请求", len(captured) == 1)
            _cfg, batches, done_dup = captured[0]
            batch_json = json.dumps(batches, ensure_ascii=False)
            check("消息含组成员文件名与技术行",
                  "a.flac" in batch_json and "b.mp3" in batch_json
                  and "重复组 #0" in batch_json)
            check("确认文案含复核/二次确认/不改文件/不改保留项",
                  any("AI 重复组保留建议" == t for t, _x, _i in confirmed)
                  and "仅发送组名+成员技术行" in confirmed[0][2]
                  and "采用前二次确认" in confirmed[0][2]
                  and "不改任何文件" in confirmed[0][2]
                  and "不自动改动保留项" in confirmed[0][2],
                  str(confirmed))
            files_before = sorted(p.name for p in root.iterdir())
            done_dup([(True, json.dumps({"groups": [
                {"id": 0, "keep": "b.mp3", "confidence": 0.66,
                 "reason": "音质更完整"}]}, ensure_ascii=False), {})])
            check("新建议进入复核对话框，不弹旧消息框",
                  len(review_opens) == 1 and shown == [],
                  str(review_opens))
            row0 = review_opens[0][0] if review_opens[0] else {}
            check("复核行字段/当前保留/状态/按钮字段正确",
                  row0.get("keep_display") == "b.mp3"
                  and row0.get("confidence") == 0.66
                  and row0.get("reason") == "音质更完整"
                  and row0.get("current_keep") == "a.flac"
                  and row0.get("status_key") == "pending"
                  and row0.get("status") == "待决定"
                  and row0.get("adoptable") is True
                  and row0.get("can_undo") is False
                  and row0.get("members_text") == "a.flac / b.mp3"
                  and row0.get("label") == "晴天", str(row0))
            groups = find_duplicate_groups([ia, ib, ic, id_])
            dup_keys = [dupkeep_cache_key(g) for g in groups]
            cached_dup = [db.get_ai_cache(k) for k in dup_keys
                          if db.get_ai_cache(k) is not None]
            pay = cached_dup[0]["payload"] if cached_dup else {}
            check("保留建议写入 ai_cache(kind='dupkeep') v2 payload",
                  len(cached_dup) == 1
                  and cached_dup[0]["kind"] == "dupkeep"
                  and pay.get("version") == 2
                  and pay.get("group_key")
                  and pay.get("keep_filename") == "b.mp3"
                  and pay.get("keep_rel") == "b.mp3"
                  and pay.get("conflict") is False
                  and {m["rel_path"] for m in pay.get("members", [])}
                  == {"a.flac", "b.mp3"}
                  and all("rel_path" in m
                          for m in pay.get("members", [])))
            check("未改动任何文件/未自动写决策/未改保留项",
                  sorted(p.name for p in root.iterdir()) == files_before
                  and db.list_dupkeep_decisions() == [])

            # 校验 keep 必须是组成员：清缓存重来，喂不存在的文件名
            db.clear_ai_cache()
            captured.clear()
            review_opens.clear()
            w.on_ai("dupkeep")
            _cfg, batches, done_bad = captured[0]
            done_bad([(True, json.dumps({"groups": [
                {"id": 0, "keep": "not_member.flac",
                 "confidence": 0.9, "reason": "瞎猜"}]}), {})])
            check("keep 不在组成员里 → 忽略且不写缓存、不开复核",
                  not any(db.get_ai_cache(k) is not None
                          for k in [dupkeep_cache_key(g)
                                    for g in find_duplicate_groups(
                                        [ia, ib, ic, id_])])
                  and review_opens == [])

            # 缓存命中：第二次不再请求
            db.clear_ai_cache()
            captured.clear()
            w.on_ai("dupkeep")
            _cfg, batches, done_ok = captured[0]
            done_ok([(True, json.dumps({"groups": [
                {"id": 0, "keep": "a.flac", "confidence": 0.8,
                 "reason": "评分最高"}]}), {})])
            captured.clear()
            review_opens.clear()
            w.on_ai("dupkeep")
            check("缓存 v2 命中第二次不再调用模型，仍进复核",
                  captured == [] and len(review_opens) == 1
                  and review_opens[0][0].get("keep_display") == "a.flac",
                  str(review_opens))

            # 旧 v1 缓存 → 不当可采纳，触发重算并用 v2 覆盖
            db.clear_ai_cache()
            key0 = dupkeep_cache_key(groups[0])
            db.set_ai_cache(key0, "dupkeep", "old-model", {
                "label": "晴天重复", "keep": "b.mp3", "confidence": 0.66,
                "reason": "旧缓存", "members": ["a.flac", "b.mp3"]})
            captured.clear()
            confirmed.clear()
            review_opens.clear()
            w.on_ai("dupkeep")
            check("旧 v1 缓存不采用，进入重新请求",
                  len(captured) == 1
                  and len(confirmed) == 1)
            _cfg, batches, done_v2 = captured[0]
            done_v2([(True, json.dumps({"groups": [
                {"id": 0, "keep": "a.flac", "confidence": 0.85,
                 "reason": "新版重算"}]}), {})])
            npay = db.get_ai_cache(key0)["payload"]
            check("新结果覆盖同一 dupkeep key 为 v2",
                  npay.get("version") == 2
                  and npay.get("keep_rel") == "a.flac"
                  and review_opens
                  and review_opens[-1][0].get("keep_display") == "a.flac")

            # 取消确认 + 旧缓存 → 明确日志，界面不提供采用
            db.set_ai_cache(key0, "dupkeep", "old-model", {
                "label": "旧", "keep": "b.mp3", "confidence": 0.6,
                "reason": "旧"})
            orig_confirm = w.ops._confirm_ai
            w.ops._confirm_ai = lambda *a, **k: False
            captured.clear()
            review_opens.clear()
            w.on_ai("dupkeep")
            w.ops._confirm_ai = orig_confirm
            logtxt = w.log_panel.view.toPlainText()
            check("取消确认时旧缓存日志提示且不请求/不展示",
                  captured == [] and review_opens == []
                  and "检测到旧版/失效建议缓存，需重新运行建议" in logtxt,
                  logtxt[-160:])
            # 损坏 JSON 同样触发重算
            with db.conn:
                db.conn.execute(
                    "UPDATE ai_cache SET payload=? WHERE key=?",
                    ("{broken-json", key0))
            captured.clear()
            w.on_ai("dupkeep")
            check("损坏 JSON 缓存 → 当作失效重新请求",
                  len(captured) == 1)
            _cfg, batches, done_fix = captured[0]
            done_fix([(True, json.dumps({"groups": [
                {"id": 0, "keep": "b.mp3", "confidence": 0.7,
                 "reason": "修复后"}]}), {})])
            check("损坏缓存被合法 v2 覆盖",
                  db.get_ai_cache(key0)["payload"].get("version") == 2
                  and db.get_ai_cache(key0)["payload"].get("keep_rel")
                  == "b.mp3")
            # 成员/组 key 不一致的 v2 → 失效重算
            bad_v2 = dict(db.get_ai_cache(key0)["payload"])
            bad_v2["members"] = [{"filename": "a.flac",
                                  "rel_path": "a.flac"}]
            db.set_ai_cache(key0, "dupkeep", "m", bad_v2)
            captured.clear()
            w.on_ai("dupkeep")
            check("v2 缓存成员与当前组不一致 → 失效重新请求",
                  len(captured) == 1)
            _cfg, batches, done_fix2 = captured[0]
            done_fix2([(True, json.dumps({"groups": [
                {"id": 0, "keep": "a.flac", "confidence": 0.9,
                 "reason": "恢复"}]}), {})])
            # 异步回调前曲库已切走 → 丢弃，不写库不弹框
            db.clear_ai_cache()
            captured.clear()
            review_opens.clear()
            w.on_ai("dupkeep")
            _cfg, batches, done_sw = captured[0]
            w._current_folder = str(root / "切换后的曲库")
            done_sw([(True, json.dumps({"groups": [
                {"id": 0, "keep": "b.mp3", "confidence": 0.9,
                 "reason": "过期"}]}), {})])
            w._current_folder = str(root)
            check("异步回调曲库已切换 → 丢弃且不写库/不弹复核",
                  review_opens == []
                  and db.get_ai_cache(key0) is None
                  and "曲库已切换，丢弃过期 AI 建议"
                  in w.log_panel.view.toPlainText())
            AC.SuggestionReviewDialog.exec = orig_review_exec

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
            ins = w.inspector
            check("展示作用范围内命中 2 首与前 100 条清单（Inspector 只读结果，无弹窗）",
                  len(shown) == 0
                  and ins.current_mode == "result"
                  and ins.result_title.text() == "自然语言查询结果"
                  and "「周杰伦的真无损，评分80以上」在当前扫描结果命中 2 首"
                       "（仅已分析成功的曲目）" in ins.result_text.text()
                  and "a.flac" in ins.result_detail.toPlainText()
                  and "c.flac" in ins.result_detail.toPlainText()
                  and "b.mp3" not in ins.result_detail.toPlainText(),
                  ins.result_text.text() + "\n" + ins.result_detail.toPlainText())
            qkey = query_cache_key("周杰伦的真无损，评分80以上")
            qhit = db.get_ai_cache(qkey)
            check("筛选条件写入 ai_cache(kind='query')",
                  qhit is not None and qhit["kind"] == "query"
                  and qhit["payload"]["filters"]["artist"] == "周杰伦",
                  str(qhit))
            captured.clear()
            shown.clear()
            w.inspector.clear()
            w.on_ai("query")
            check("同查询句命中缓存不再请求，仍本地过滤展示",
                  captured == [] and len(shown) == 0
                  and w.inspector.current_mode == "result"
                  and "在当前扫描结果命中 2 首" in w.inspector.result_text.text())
            shown.clear()
            w.ops._show_query_results(
                "没有这首歌", {"artist": "不存在的歌手"})
            check("0 命中文案含当前扫描结果与重试提示",
                  len(shown) == 0
                  and w.inspector.current_mode == "result"
                  and "在当前扫描结果命中 0 首（仅已分析成功的曲目）"
                  in w.inspector.result_text.text()
                  and "当前没有命中；可先扫描更多曲库，再试。"
                  in w.inspector.result_text.text(),
                  w.inspector.result_text.text())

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

            print("6. 复核对话框纯视图与控制器采用/撤销/组变化")
            from core.dupkeep_decisions import (adopt_suggestion,
                                                build_suggestion,
                                                group_key_of,
                                                load_decision,
                                                undo_suggestion)
            from core.marks import KIND_DUPLICATE
            from widgets.suggestion_review_dialog import (COLUMNS,
                                                          SuggestionReviewDialog)
            r_pending = {
                "group_key": "g1", "label": "组一",
                "members_text": "a.flac / b.mp3",
                "keep_display": "b.mp3", "confidence": 0.66,
                "reason": "音质更完整", "current_keep": "a.flac",
                "status": "待决定", "status_key": "pending",
                "adoptable": True, "can_undo": False}
            r_conf = {
                "group_key": "g2", "label": "组二",
                "members_text": "sub1/01.flac / sub2/01.flac",
                "keep_display": "01.flac（同名冲突）", "confidence": 0.8,
                "reason": "冲突", "current_keep": "—",
                "status": "同名冲突，需手工处理", "status_key": "conflict",
                "adoptable": False, "can_undo": False}
            r_legacy = {
                "group_key": "", "label": "旧", "members_text": "",
                "keep_display": "a.flac", "confidence": 0.5,
                "reason": "旧", "current_keep": "—",
                "status": "旧缓存（不可采用）", "status_key": "legacy",
                "adoptable": False, "can_undo": False}
            r_adopted = {
                "group_key": "g3", "label": "组三",
                "members_text": "x / y", "keep_display": "y",
                "confidence": 0.9, "reason": "好", "current_keep": "y",
                "status": "已采用", "status_key": "adopted",
                "adoptable": True, "can_undo": True}
            dv = SuggestionReviewDialog([r_pending, r_conf, r_legacy,
                                         r_adopted])
            check("复核表 7 列表头与禁止编辑/单行选择",
                  [dv.table.horizontalHeaderItem(c).text()
                   for c in range(7)] == COLUMNS
                  and COLUMNS == ["组", "成员", "AI 建议保留", "置信度",
                                  "理由", "当前保留", "状态"]
                  and dv.table.rowCount() == 4
                  and dv.table.editTriggers()
                  == QAbstractItemView.EditTrigger.NoEditTriggers
                  and dv.table.selectionBehavior()
                  == QAbstractItemView.SelectionBehavior.SelectRows)
            check("置信度按百分比显示，状态文本落格",
                  dv.table.item(0, 3).text() == "66%"
                  and dv.table.item(0, 6).text() == "待决定"
                  and dv.table.item(1, 6).text() == "同名冲突，需手工处理")
            got_v = []
            dv.adopt_requested.connect(got_v.append)
            dv.ignore_requested.connect(got_v.append)
            dv.undo_requested.connect(lambda g: got_v.append(("undo", g)))
            dv.table.selectRow(0)
            check("pending 行：采用/忽略可用，撤销禁用",
                  dv.btn_adopt.isEnabled() and dv.btn_ignore.isEnabled()
                  and not dv.btn_undo.isEnabled())
            dv.btn_adopt.click()
            dv.btn_ignore.click()
            check("点击发出当前选中行 dict（采用/忽略）",
                  len(got_v) == 2
                  and got_v[0]["group_key"] == "g1"
                  and got_v[1]["group_key"] == "g1")
            got_v.clear()
            dv.table.selectRow(1)
            check("conflict 行：采用/忽略/撤销全部禁用",
                  not dv.btn_adopt.isEnabled()
                  and not dv.btn_ignore.isEnabled()
                  and not dv.btn_undo.isEnabled())
            dv.btn_adopt.click()
            check("禁用按钮不发信号", got_v == [])
            dv.table.selectRow(2)
            check("legacy 行：按钮全禁用（只剩关闭可用）",
                  not dv.btn_adopt.isEnabled()
                  and not dv.btn_ignore.isEnabled()
                  and not dv.btn_undo.isEnabled()
                  and dv.btn_close.isEnabled())
            dv.table.selectRow(3)
            check("adopted 行：采用禁用、忽略/撤销可用",
                  not dv.btn_adopt.isEnabled()
                  and dv.btn_ignore.isEnabled()
                  and dv.btn_undo.isEnabled())
            got_v.clear()
            dv.btn_undo.click()
            check("撤销信号带 group_key",
                  got_v == [("undo", "g3")], str(got_v))
            dv_empty = SuggestionReviewDialog([])
            check("空 rows 可构造且按钮均禁用",
                  dv_empty.table.rowCount() == 0
                  and not dv_empty.btn_adopt.isEnabled()
                  and not dv_empty.btn_ignore.isEnabled()
                  and not dv_empty.btn_undo.isEnabled())
            dv_empty.set_rows([r_pending])
            check("set_rows 可刷新行", dv_empty.table.rowCount() == 1)

            # 控制器采用 → 撤销（真实复用控制器逻辑，mock 模态返回）
            w.scan.refresh_marks(db, with_groups=True)
            groups = find_duplicate_groups(
                [i for i in w._results.values() if i.status == "done"])
            g0 = groups[0]
            gk0 = group_key_of([to_rel(db.root, it.filepath)
                                for it in g0.items])
            b_mark = next(r for r in db.list_marks(kind=KIND_DUPLICATE)
                          if r["rel_path"] == "b.mp3")
            db.set_mark_status(b_mark["id"], "ignored")
            b_decided = next(r for r in db.list_marks(kind=KIND_DUPLICATE)
                             if r["id"] == b_mark["id"])["decided_at"]
            sug_ui, _ = build_suggestion(
                g0, db.root, "b.mp3", 0.66, "音质更完整",
                cache_key=dupkeep_cache_key(g0), model="test-model")
            events = []

            def fake_exec_adopt_undo(self):
                self.table.selectRow(0)
                events.append({
                    "adopt_enabled": self.btn_adopt.isEnabled(),
                    "status0": self._rows[0]["status_key"],
                    "current0": self._rows[0]["current_keep"]})
                self.adopt_requested.emit(dict(self._rows[0]))
                events.append({
                    "status1": self._rows[0]["status_key"],
                    "current1": self._rows[0]["current_keep"],
                    "can_undo1": self._rows[0]["can_undo"]})
                self.undo_requested.emit(self._rows[0]["group_key"])
                events.append({
                    "status2": self._rows[0]["status_key"],
                    "current2": self._rows[0]["current_keep"],
                    "can_undo2": self._rows[0]["can_undo"]})
                return 0

            AC.SuggestionReviewDialog.exec = fake_exec_adopt_undo
            questions.clear()
            warnings.clear()
            scan_refreshed = []
            orig_scan_refresh = w.scan.refresh_marks
            w.scan.refresh_marks = lambda *a, **k: scan_refreshed.append(1)
            audio_before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns)
                            for p in root.iterdir() if p.is_file()}
            try:
                w.ops._show_dupkeep_suggestions(db, [sug_ui])
            finally:
                w.scan.refresh_marks = orig_scan_refresh
                AC.SuggestionReviewDialog.exec = orig_review_exec
            check("采用前二次确认正文含不改文件承诺",
                  len(questions) == 1
                  and "只改保留项与待处理标记，"
                      "不会移动、删除或改名任何文件"
                  in questions[0][1], str(questions))
            check("复核行状态流转：pending→adopted→pending",
                  events[0]["adopt_enabled"] is True
                  and events[0]["status0"] == "pending"
                  and events[0]["current0"] == "a.flac"
                  and events[1]["status1"] == "adopted"
                  and events[1]["current1"] == "b.mp3"
                  and events[1]["can_undo1"] is True
                  and events[2]["status2"] == "pending"
                  and events[2]["current2"] == "a.flac"
                  and events[2]["can_undo2"] is False, str(events))
            dec_after = load_decision(db, gk0)
            dup_after = {r["rel_path"]: r
                         for r in db.list_marks(kind=KIND_DUPLICATE)}
            check("撤销后决策回到 none、原 ignored 标记按快照恢复",
                  dec_after["decision"] == "none"
                  and dec_after["history"] == []
                  and set(dup_after) == {"b.mp3"}
                  and dup_after["b.mp3"]["status"] == "ignored"
                  and dup_after["b.mp3"]["decided_at"] == b_decided,
                  str(dup_after))
            check("关闭后刷新主表走 db.list_marks，不调 refresh_marks",
                  scan_refreshed == []
                  and any((r.get("rel_path") == "b.mp3")
                          for r in db.list_marks()))
            check("模态操作期间未改动任何音频文件",
                  {p.name: (p.read_bytes(), p.stat().st_mtime_ns)
                   for p in root.iterdir() if p.is_file()} == audio_before)
            logtxt = w.log_panel.view.toPlainText()
            check("日志含采用/撤销/复核汇总",
                  "已采用：保留 b.mp3" in logtxt
                  and "已撤销上一步决策" in logtxt
                  and "重复组建议复核结束" in logtxt)

            # adopt A 后 scan.refresh_marks 指向新 keep 且保留原状态
            g_now = find_duplicate_groups(
                [i for i in w._results.values() if i.status == "done"])[0]
            sug_rm, _ = build_suggestion(
                g_now, db.root, "b.mp3", 0.8, "换保留",
                cache_key=dupkeep_cache_key(g_now), model="m")
            ok_rm, _ = adopt_suggestion(db, g_now, sug_rm, db.root)
            w.scan.refresh_marks(db, with_groups=True)
            dup_rm = {r["rel_path"]: r
                      for r in db.list_marks(kind=KIND_DUPLICATE)}
            check("采用后 refresh_marks 把 clear 成员指向新 keep",
                  ok_rm and set(dup_rm) == {"a.flac"}
                  and "b.mp3" in dup_rm["a.flac"]["reason"]
                  and "b.mp3" in dup_rm["a.flac"]["suggestion"])
            db.set_mark_status(dup_rm["a.flac"]["id"], "ignored")
            w.scan.refresh_marks(db, with_groups=True)
            dup_rm2 = {r["rel_path"]: r
                       for r in db.list_marks(kind=KIND_DUPLICATE)}
            check("refresh_marks 刷新理由但保留已忽略状态",
                  dup_rm2["a.flac"]["status"] == "ignored"
                  and "b.mp3" in dup_rm2["a.flac"]["reason"])
            undo_suggestion(db, gk0)

            # 组已变化 → 警告且不写库
            backup_results = dict(w._results)
            sug_stale, _ = build_suggestion(
                g0, db.root, "a.flac", 0.7, "旧组建议",
                cache_key=dupkeep_cache_key(g0), model="m")

            def fake_exec_gone(self):
                w._results.clear()
                self.adopt_requested.emit(dict(self._rows[0]))
                return 0

            AC.SuggestionReviewDialog.exec = fake_exec_gone
            warnings.clear()
            questions.clear()
            try:
                w.ops._show_dupkeep_suggestions(db, [sug_stale])
            finally:
                w._results.clear()
                w._results.update(backup_results)
                AC.SuggestionReviewDialog.exec = orig_review_exec
            check("组已变化时警告重新运行且不写决策",
                  warnings
                  and any("重复组已变化，请重新运行建议" in t
                          for _ti, t in warnings)
                  and questions == []
                  and load_decision(db, gk0)["decision"] == "none",
                  str(warnings))

            print("7. 同名冲突复核行与绕过 UI 采用被拒")
            cbase = Path(tempfile.mkdtemp(prefix="ai_extra_ui_dup_"))
            (cbase / "sub1").mkdir(parents=True)
            (cbase / "sub2").mkdir(parents=True)
            f1 = cbase / "sub1" / "01.flac"
            f2 = cbase / "sub2" / "01.flac"
            f1.write_bytes(b"x" * 64)
            f2.write_bytes(b"x" * 64)
            ci1 = _item(f1, "同名歌", "同一歌手", 90.0, False, 20000.0,
                        12.0, 180.0)
            ci2 = _item(f2, "同名歌", "同一歌手", 80.0, False, 20000.0,
                        11.0, 180.0)
            wc = MW.MainWindow()
            try:
                wc.set_folder(str(cbase))
                wc._results = {str(f1): ci1, str(f2): ci2}
                dbc = wc._open_library()
                gs = find_duplicate_groups([ci1, ci2])
                check("两个子目录同名成员被分为一组",
                      len(gs) == 1 and len(gs[0].items) == 2
                      and all(it.filename == "01.flac"
                              for it in gs[0].items))
                sug_c, err_c = build_suggestion(
                    gs[0], dbc.root, "01.flac", 0.8, "同名",
                    cache_key=dupkeep_cache_key(gs[0]), model="m")
                check("AI 仅回同名文件名 → 冲突缓存",
                      err_c == "" and sug_c["conflict"] is True
                      and sug_c["keep_rel"] == "")
                conf_rows = []

                def fake_exec_conf(self):
                    self.table.selectRow(0)
                    conf_rows.append(dict(self._rows[0]))
                    conf_rows.append({
                        "adopt_enabled": self.btn_adopt.isEnabled(),
                        "ignore_enabled": self.btn_ignore.isEnabled(),
                        "undo_enabled": self.btn_undo.isEnabled()})
                    return 0

                AC.SuggestionReviewDialog.exec = fake_exec_conf
                wc.ops._show_dupkeep_suggestions(dbc, [sug_c])
                check("冲突行 status_key=conflict / adoptable=False / 按钮禁用",
                      conf_rows[0]["status_key"] == "conflict"
                      and conf_rows[0]["status"] == "同名冲突，需手工处理"
                      and conf_rows[0]["adoptable"] is False
                      and "同名冲突" in conf_rows[0]["keep_display"]
                      and "sub1/01.flac" in conf_rows[0]["members_text"]
                      and "sub2/01.flac" in conf_rows[0]["members_text"]
                      and conf_rows[1]["adopt_enabled"] is False
                      and conf_rows[1]["ignore_enabled"] is False,
                      str(conf_rows))

                def fake_exec_conf_emit(self):
                    self.adopt_requested.emit(dict(self._rows[0]))
                    return 0

                AC.SuggestionReviewDialog.exec = fake_exec_conf_emit
                warnings.clear()
                questions.clear()
                wc.ops._show_dupkeep_suggestions(dbc, [sug_c])
                check("绕过按钮采用冲突建议 → 拒绝且不写决策",
                      dbc.list_dupkeep_decisions() == []
                      and warnings
                      and any("同名冲突" in t for _ti, t in warnings),
                      str(warnings))
            finally:
                AC.SuggestionReviewDialog.exec = orig_review_exec
                wc.close()
        finally:
            w.close()
    finally:
        AC.load_ai = orig_load_ai
        QMessageBox.exec = orig_msg_exec
        QMessageBox.warning = orig_warning
        QMessageBox.question = orig_question
        QInputDialog.getText = orig_get_text

    os.environ.pop("SONICCHECK_CONFIG_DIR", None)
    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()