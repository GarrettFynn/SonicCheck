#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GUI 写入口切服务层 + 曲库写锁回归（v3.2.0 Phase 3 Step 5 / BL-002~004）。

A. 改名入口（一键重命名 / 标签改名）改调 core.write_ops.apply_plan，记账口径、
   安全模式与表格同步不变；
B. 归整入口改调 apply_plan（kind=organize，journal_action=organize）；
C. 写回标签入口只加锁（编排仍是 core.tag_writer 原语）；
D. 「撤销上一批」加锁（journal 反向操作，语义不变）；
E. 回执条目 / 整批撤销改调 write_ops.preview_undo + undo_batch；
F. 锁互斥：外部持锁时五类入口全部零写入 + 提示（绝不静默降级）；
G. GUI 计划与 write_ops.plan_rename / plan_organize 同源一致；
H. 无状态库降级路径（不记账直接执行，仍持锁）。

需要 PyQt6（offscreen）。运行: python tests/test_gui_write_ops.py
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# QSettings 与曲库注册表必须在任何 Qt 窗口构造前隔离到临时目录
from PyQt6.QtCore import (QCoreApplication, QEvent, QSettings,  # noqa: E402
                          QThreadPool)

_QSETTINGS_DIR = Path(tempfile.mkdtemp(prefix="gui_write_ops_qs_"))
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(_QSETTINGS_DIR))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
_CFG_DIR = Path(tempfile.mkdtemp(prefix="gui_write_ops_cfg_"))
os.environ.setdefault("SONICCHECK_CONFIG_DIR", str(_CFG_DIR))
_TMP_DIRS = []

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

app = QApplication([])
QSettings().setValue("settings/check_updates", False)
QSettings().setValue("guide_seen", True)

import app_controllers as AC  # noqa: E402
import main_window as MW  # noqa: E402
from core import quality_marks as qm  # noqa: E402
from core import write_ops as wo  # noqa: E402
from core.journal import (ACTION_COPY, ACTION_ORGANIZE,  # noqa: E402
                          ACTION_RENAME, ACTION_TAG_RENAME, ACTION_TAG_WRITE)
from core.organizer import build_organize_plan  # noqa: E402
from core.renamer import build_rename_plan  # noqa: E402
from core.tag_writer import TagWriteOp  # noqa: E402
from core.wlock import library_write_lock, probe_write_lock  # noqa: E402
from models.result_item import STATUS_DONE, ResultItem  # noqa: E402
from widgets.organize_dialog import OrganizePreviewDialog  # noqa: E402
from widgets.rename_dialog import RenameDialog  # noqa: E402

PASS = FAIL = 0
SONGS = [("晴天", "周杰伦", "叶惠美"), ("海阔天空", "Beyond", "乐与怒")]
TEMPLATE = "{artist}/{album}/{title}"
MARKS = {"true": "_真无损", "fake": "_假无损", "position": "suffix"}


def check(name: str, cond, extra: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {extra}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {extra}")


# ---------------------------------------------------------------- 替身与探针

class _Box:
    """QMessageBox 替身：实例 exec 点第一个按钮（= 撤销），静态方法可配置。"""

    ButtonRole = QMessageBox.ButtonRole
    StandardButton = QMessageBox.StandardButton
    confirm_instance = True
    question_answer = QMessageBox.StandardButton.Yes
    warnings: list = []
    infos: list = []
    questions: list = []
    instances: list = []

    @classmethod
    def reset(cls) -> None:
        cls.confirm_instance = True
        cls.question_answer = QMessageBox.StandardButton.Yes
        cls.warnings = []
        cls.infos = []
        cls.questions = []
        cls.instances = []

    def __init__(self, parent=None):
        self._buttons = []
        self._clicked = None
        self.title = ""
        self.text = ""
        self.info = ""
        _Box.instances.append(self)

    def setWindowTitle(self, text):
        self.title = text

    def setText(self, text):
        self.text = text

    def setInformativeText(self, text):
        self.info = text

    def addButton(self, label, role=None):
        btn = f"btn::{label}"
        self._buttons.append(btn)
        return btn

    def exec(self):
        if _Box.confirm_instance and self._buttons:
            self._clicked = self._buttons[0]
        return 0

    def clickedButton(self):
        return self._clicked

    @staticmethod
    def warning(*a, **k):
        _Box.warnings.append(a)
        return QMessageBox.StandardButton.Ok

    @staticmethod
    def information(*a, **k):
        _Box.infos.append(a)
        return QMessageBox.StandardButton.Ok

    @staticmethod
    def question(*a, **k):
        _Box.questions.append(a)
        return _Box.question_answer


class patch_ac:
    """临时替换 app_controllers 模块级名字（退出时还原）。"""

    def __init__(self, **pairs):
        self._pairs = pairs
        self._orig = {}

    def __enter__(self):
        for key, value in self._pairs.items():
            self._orig[key] = getattr(AC, key)
            setattr(AC, key, value)
        return self

    def __exit__(self, *exc):
        for key, value in self._orig.items():
            setattr(AC, key, value)
        return False


class spy:
    """记录 core.write_ops 指定函数的调用（仍委托真实实现）。"""

    def __init__(self, *names):
        self._names = names
        self.calls = {n: [] for n in names}
        self._orig = {}

    def __enter__(self):
        for name in self._names:
            orig = getattr(wo, name)
            self._orig[name] = orig

            def make(fn_name, fn):
                def wrapper(*a, **k):
                    self.calls[fn_name].append({"args": a, "kw": k})
                    return fn(*a, **k)
                return wrapper

            setattr(wo, name, make(name, orig))
        return self

    def __exit__(self, *exc):
        for name, fn in self._orig.items():
            setattr(wo, name, fn)
        return False


class _FakeTagWriteDialog:
    DialogCode = QDialog.DialogCode

    def __init__(self, items, parent=None):
        self._items = list(items)

    def exec(self):
        return QDialog.DialogCode.Accepted

    def edits(self):
        return [{"filepath": it.filepath, "title": "新标题", "artist": "",
                 "album": "", "track": "", "year": "", "cover": ""}
                for it in self._items]


class _FakeTagWritePreview:
    DialogCode = QDialog.DialogCode

    def __init__(self, plan, skipped, parent=None):
        self.plan = list(plan)

    def exec(self):
        return QDialog.DialogCode.Accepted


def _fake_build_write_plan(edits, root=""):
    """不碰音频文件：按 edits 造 TagWriteOp（真实写盘由 execute 替身承担）。"""
    ops = []
    for edit in edits or []:
        fp = str(edit.get("filepath") or "")
        ops.append(TagWriteOp(
            filepath=fp, rel_path=Path(fp).name, old={},
            new={"title": str(edit.get("title") or "")},
            changed=["title"],
            backup_path=str(Path(root or ".") / ".soniccheck" / "tag_backups"
                            / "batch_0" / Path(fp).name)))
    return ops, []


def _make_execute_write_plan(calls):
    def _fake(plan, backup_root=""):
        calls.append({"plan": list(plan), "backup_root": str(backup_root)})
        return [(op, True, "") for op in plan]
    return _fake


# ---------------------------------------------------------------- 场景工具

def new_lib(w, songs):
    """换到一个新临时曲库并塞入若干已完成条目，返回 (目录, items)。"""
    d = Path(tempfile.mkdtemp(prefix="gui_write_ops_lib_"))
    _TMP_DIRS.extend([d, d.parent / (d.name + "_安全输出")])
    w.set_folder(str(d))
    w._results.clear()
    w.result_table.clear_rows()
    w.left_panel.chk_safe.setChecked(False)
    items = []
    for i, (title, artist, album) in enumerate(songs):
        p = d / f"raw{i}.flac"
        p.write_bytes(b"x" * 64)
        (d / f"raw{i}.lrc").write_text("[00:01] lyric", encoding="utf-8")
        item = ResultItem(
            filename=p.name, stem=p.stem, filepath=str(p), score=85.0,
            is_fake=False, status=STATUS_DONE,
            detail={"meta": {"title": title, "artist": artist, "album": album,
                             "track": i + 1, "duration": 200.0,
                             "format": "FLAC"},
                    "cutoffs": {"-60dB": 20000.0}, "dr": 10.0,
                    "correlation": 0.5})
        w._results[str(p)] = item
        w.result_table.add_row(item)
        items.append(item)
    return d, items


def rel_files(root: Path) -> list:
    """曲库内业务文件相对路径（posix 分隔，跨平台断言稳定）。"""
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if p.is_file() and ".soniccheck" not in p.parts)


def logs(w) -> str:
    return w.log_panel.view.toPlainText()


def accept_rename_dialogs(fmt="歌名-歌手"):
    AC.QInputDialog.getItem = staticmethod(lambda *a, **k: (fmt, True))
    RenameDialog.exec = lambda self: RenameDialog.DialogCode.Accepted


def accept_organize_dialogs(template=TEMPLATE):
    AC.QInputDialog.getText = staticmethod(lambda *a, **k: (template, True))
    OrganizePreviewDialog.exec = lambda self: QDialog.DialogCode.Accepted


def renamed_names(songs) -> list:
    out = []
    for title, artist, _album in songs:
        out.append(f"{title}-{artist}.flac")
        out.append(f"{title}-{artist}.lrc")
    return sorted(out)


def make_rename_batch(w):
    """跑一次真实标签改名，返回 (目录, db, 批次, 原始文件名列表)。"""
    d, _items = new_lib(w, SONGS)
    original = rel_files(d)
    w.on_tag_rename()
    db = w._open_library()
    return d, db, db.list_batches(10)[0], original


def _settings(safe=False) -> dict:
    return {"safe": bool(safe), "marks": dict(MARKS), "source": "registry",
            "path": "", "error": "", "safe_present": True,
            "marks_present": True}


# ---------------------------------------------------------------- 各节

def section_a(w) -> None:
    print("\n[A] 改名入口切服务层（标签改名 / 一键重命名 / 安全模式）")
    _Box.reset()
    d, _items = new_lib(w, SONGS)
    with spy("apply_plan") as sp:
        w.on_tag_rename()
    db = w._open_library()
    batch = db.list_batches(10)[0]
    rows = db.journal_of_batch(batch["id"])
    calls = sp.calls["apply_plan"]
    kw = calls[0]["kw"] if calls else {}
    check("A1 标签改名走 write_ops.apply_plan（kind=rename）",
          len(calls) == 1 and calls[0]["args"][1]["kind"] == "rename"
          and kw.get("journal_action") == ACTION_TAG_RENAME
          and kw.get("begin_note") == "" and kw.get("with_results") is True
          and kw.get("safe_mode") is False and len(calls[0]["args"][1]["items"]) == 4,
          str(kw.get("journal_action")))
    check("A2 音频 + lrc 全部改名", rel_files(d) == renamed_names(SONGS),
          str(rel_files(d)))
    check("A3 记账口径不变（batch=tag_rename，条目可撤销）",
          batch["kind"] == ACTION_TAG_RENAME
          and batch["summary"] == "标签改名：成功 4 个，失败 0 个"
          and len(rows) == 4
          and all(r["action"] == ACTION_TAG_RENAME and r["ok"] and r["reversible"]
                  for r in rows),
          f"{batch['kind']} / {batch['summary']} / {len(rows)}")
    check("A4 表格与内存结果同步到新名",
          w.result_table.proxy.rowCount() == len(SONGS)
          and all(Path(p).name in renamed_names(SONGS) for p in w._results),
          str(sorted(Path(p).name for p in w._results)))
    check("A5 写锁已释放", probe_write_lock(str(d))["locked"] is False)

    _Box.reset()
    d2, _items2 = new_lib(w, SONGS)
    with spy("apply_plan") as sp2:
        w.on_rename()
    db2 = w._open_library()
    batch2 = db2.list_batches(10)[0]
    kw2 = sp2.calls["apply_plan"][0]["kw"] if sp2.calls["apply_plan"] else {}
    check("A6 一键重命名走服务层（journal_action=rename）",
          len(sp2.calls["apply_plan"]) == 1
          and kw2.get("journal_action") == ACTION_RENAME
          and batch2["kind"] == ACTION_RENAME, str(batch2["kind"]))

    _Box.reset()
    d3, _items3 = new_lib(w, SONGS)
    before3 = rel_files(d3)
    w.left_panel.chk_safe.setChecked(True)
    with spy("apply_plan") as sp3:
        w.on_tag_rename()
    safe_root = d3.parent / (d3.name + "_安全输出")
    db3 = w._open_library()
    batch3 = db3.list_batches(10)[0]
    rows3 = db3.journal_of_batch(batch3["id"])
    kw3 = sp3.calls["apply_plan"][0]["kw"] if sp3.calls["apply_plan"] else {}
    check("A7 安全模式走服务层（safe_mode + safe_root）",
          len(sp3.calls["apply_plan"]) == 1 and kw3.get("safe_mode") is True
          and kw3.get("safe_root") == str(safe_root), str(kw3.get("safe_root")))
    check("A8 原件未动、改名件入安全输出",
          rel_files(d3) == before3
          and sorted(p.name for p in safe_root.rglob("*") if p.is_file())
          == renamed_names(SONGS), str(rel_files(safe_root)))
    check("A9 安全模式记账为 copy 且不可撤销",
          batch3["kind"] == ACTION_COPY
          and all(not r["reversible"] for r in rows3), str(batch3["kind"]))
    w.left_panel.chk_safe.setChecked(False)


def section_b(w) -> None:
    print("\n[B] 归整入口切服务层")
    _Box.reset()
    d, _items = new_lib(w, SONGS)
    accept_organize_dialogs()
    with spy("apply_plan") as sp:
        w.on_organize("organize")
    db = w._open_library()
    batch = db.list_batches(10)[0]
    rows = db.journal_of_batch(batch["id"])
    calls = sp.calls["apply_plan"]
    kw = calls[0]["kw"] if calls else {}
    expected = sorted([f"{artist}/{album}/{title}.flac"
                       for title, artist, album in SONGS]
                      + [f"{artist}/{album}/{title}.lrc"
                         for title, artist, album in SONGS])
    check("B1 归整走 apply_plan（kind=organize / journal_action=organize）",
          len(calls) == 1 and calls[0]["args"][1]["kind"] == "organize"
          and kw.get("journal_action") == ACTION_ORGANIZE
          and kw.get("begin_note") == "" and kw.get("with_results") is True
          and kw.get("safe_mode") is False, str(kw.get("journal_action")))
    check("B2 文件按模板归整（音频 + lrc）", rel_files(d) == expected,
          str(rel_files(d)))
    check("B3 记账口径不变（batch=organize）",
          batch["kind"] == ACTION_ORGANIZE
          and batch["summary"] == "目录归整：成功 4 个，失败 0 个"
          and len(rows) == 4
          and all(r["action"] == ACTION_ORGANIZE and r["ok"] for r in rows),
          f"{batch['kind']} / {batch['summary']}")
    check("B4 表格与内存结果同步到新路径",
          w.result_table.proxy.rowCount() == len(SONGS)
          and all(Path(p).relative_to(d).as_posix() in expected
                  for p in w._results),
          str(sorted(w._results)))
    check("B5 写锁已释放", probe_write_lock(str(d))["locked"] is False)


def section_c(w) -> None:
    print("\n[C] 写回标签入口加锁（编排仍是 core.tag_writer 原语）")
    _Box.reset()
    d, _items = new_lib(w, SONGS)
    calls = []
    with patch_ac(TagWriteDialog=_FakeTagWriteDialog,
                  TagWritePreviewDialog=_FakeTagWritePreview,
                  build_write_plan=_fake_build_write_plan,
                  execute_write_plan=_make_execute_write_plan(calls)):
        w.on_organize("tag_write")
    db = w._open_library()
    batch = db.list_batches(10)[0]
    rows = db.journal_of_batch(batch["id"])
    check("C1 写回执行一次且计划条数正确",
          len(calls) == 1 and len(calls[0]["plan"]) == len(SONGS),
          str(len(calls)))
    check("C2 记账口径不变（batch=tag_write）",
          batch["kind"] == ACTION_TAG_WRITE
          and batch["summary"] == f"写回标签：成功 {len(SONGS)} 个，失败 0 个"
          and len(rows) == len(SONGS)
          and all(r["action"] == ACTION_TAG_WRITE and r["ok"] for r in rows),
          f"{batch['kind']} / {batch['summary']}")
    check("C3 日志含「标签已写回」", "标签已写回" in logs(w))
    check("C4 写锁已释放", probe_write_lock(str(d))["locked"] is False)


def section_d(w) -> None:
    print("\n[D] 「撤销上一批」加锁（journal 反向操作，语义不变）")
    _Box.reset()
    d, db, batch, original = make_rename_batch(w)
    with patch_ac(QMessageBox=_Box):
        _Box.confirm_instance = True
        w.on_undo_batch()
    top = db.list_batches(10)[0]
    check("D1 撤销把文件移回原名", rel_files(d) == original, str(rel_files(d)))
    check("D2 生成 undo 批次并记账",
          top["id"] != batch["id"] and top["kind"] == "undo"
          and "撤销批次" in str(top["summary"] or ""),
          f"{top['kind']} / {top['summary']}")
    check("D3 日志含「已撤销批次」", "已撤销批次" in logs(w))
    check("D4 写锁已释放", probe_write_lock(str(d))["locked"] is False)


def section_e(w) -> None:
    print("\n[E] 回执撤销切服务层（preview_undo / undo_batch）")
    _Box.reset()
    d, db, batch, original = make_rename_batch(w)
    renamed = rel_files(d)
    rows = db.journal_of_batch(batch["id"])
    audio = [r for r in rows if str(r["src"]).endswith(".flac")]
    jid = audio[0]["id"]
    orig_name = Path(audio[0]["src"]).name
    new_name = Path(audio[0]["dst"]).name
    refreshed = []
    with patch_ac(QMessageBox=_Box), spy("preview_undo", "undo_batch") as sp:
        _Box.question_answer = QMessageBox.StandardButton.Yes
        w.ops._apply_receipt_undo(
            w, db, batch["id"], [("journal", jid)],
            lambda: refreshed.append("refresh"),
            lambda: refreshed.append("marks"))
    pc = sp.calls["preview_undo"]
    uc = sp.calls["undo_batch"]
    check("E1 预览走 write_ops.preview_undo（条目级）",
          len(pc) == 1 and pc[0]["args"][1] == batch["id"]
          and pc[0]["args"][2] == [("journal", jid)], str(pc[0]["args"][2:3]))
    check("E2 执行走 write_ops.undo_batch（条目级）",
          len(uc) == 1 and uc[0]["args"][1] == batch["id"]
          and uc[0]["args"][2] == [("journal", jid)], str(uc[0]["args"][2:3]))
    expected = sorted(set(renamed) - {new_name} | {orig_name})
    check("E3 仅选中条目恢复原名，其余不动", rel_files(d) == expected,
          str(rel_files(d)))
    top = db.list_batches(10)[0]
    check("E4 生成 undo 批次", top["kind"] == "undo" and top["id"] != batch["id"],
          str(top["kind"]))
    check("E5 刷新回调顺序（marks → refresh）", refreshed == ["marks", "refresh"],
          str(refreshed))
    check("E6 日志含「回执撤销完成」", "回执撤销完成" in logs(w))

    _Box.reset()
    d2, db2, batch2, original2 = make_rename_batch(w)
    with patch_ac(QMessageBox=_Box), spy("preview_undo", "undo_batch") as sp2:
        _Box.question_answer = QMessageBox.StandardButton.Yes
        w.ops._apply_receipt_undo(w, db2, batch2["id"], [],
                                  lambda: None, lambda: None)
    pc2 = sp2.calls["preview_undo"]
    uc2 = sp2.calls["undo_batch"]
    check("E7 整批撤销走服务层（entry_ids=None）",
          len(pc2) == 1 and pc2[0]["args"][2] is None
          and len(uc2) == 1 and uc2[0]["args"][2] is None,
          str(pc2[0]["args"][2:3]))
    check("E8 整批撤销恢复全部原名", rel_files(d2) == original2,
          str(rel_files(d2)))

    _Box.reset()
    d3, db3, batch3, _original3 = make_rename_batch(w)
    renamed3 = rel_files(d3)
    with patch_ac(QMessageBox=_Box), spy("undo_batch") as sp3:
        _Box.question_answer = QMessageBox.StandardButton.No
        w.ops._apply_receipt_undo(w, db3, batch3["id"], [],
                                  lambda: None, lambda: None)
    check("E9 取消确认零写入",
          sp3.calls["undo_batch"] == [] and rel_files(d3) == renamed3
          and db3.list_batches(10)[0]["id"] == batch3["id"])


def section_f(w) -> None:
    print("\n[F] 锁互斥：外部持锁时五类入口零写入（绝不静默降级）")
    _Box.reset()
    d, _items = new_lib(w, SONGS)
    before = rel_files(d)
    with library_write_lock(str(d), command="test-holder"), \
            patch_ac(QMessageBox=_Box), spy("apply_plan") as sp:
        w.on_tag_rename()
    check("F1 改名锁占用零写入 + 提示",
          rel_files(d) == before and sp.calls["apply_plan"] == []
          and _Box.warnings and "test-holder" in str(_Box.warnings[-1][2]),
          str(_Box.warnings[-1][2:3]) if _Box.warnings else "无提示")

    _Box.reset()
    d2, _items2 = new_lib(w, SONGS)
    before2 = rel_files(d2)
    accept_organize_dialogs()
    with library_write_lock(str(d2), command="test-holder"), \
            patch_ac(QMessageBox=_Box), spy("apply_plan") as sp2:
        w.on_organize("organize")
    check("F2 归整锁占用零写入 + 提示",
          rel_files(d2) == before2 and sp2.calls["apply_plan"] == []
          and _Box.warnings, str(rel_files(d2)))

    _Box.reset()
    d3, _items3 = new_lib(w, SONGS)
    before3 = rel_files(d3)
    calls = []
    with library_write_lock(str(d3), command="test-holder"), \
            patch_ac(QMessageBox=_Box, TagWriteDialog=_FakeTagWriteDialog,
                     TagWritePreviewDialog=_FakeTagWritePreview,
                     build_write_plan=_fake_build_write_plan,
                     execute_write_plan=_make_execute_write_plan(calls)):
        w.on_organize("tag_write")
    check("F3 写标签锁占用零写入 + 提示",
          calls == [] and rel_files(d3) == before3 and _Box.warnings,
          str(len(calls)))

    _Box.reset()
    d4, db4, batch4, _original4 = make_rename_batch(w)
    renamed4 = rel_files(d4)
    with library_write_lock(str(d4), command="test-holder"), \
            patch_ac(QMessageBox=_Box):
        _Box.confirm_instance = True
        w.on_undo_batch()
    check("F4 撤销上一批锁占用零写入 + 提示",
          rel_files(d4) == renamed4
          and db4.list_batches(10)[0]["id"] == batch4["id"]
          and _Box.warnings, str(rel_files(d4)))

    _Box.reset()
    d5, db5, batch5, _original5 = make_rename_batch(w)
    renamed5 = rel_files(d5)
    with library_write_lock(str(d5), command="test-holder"), \
            patch_ac(QMessageBox=_Box), spy("undo_batch") as sp5:
        _Box.question_answer = QMessageBox.StandardButton.Yes
        w.ops._apply_receipt_undo(w, db5, batch5["id"], [],
                                  lambda: None, lambda: None)
    check("F5 回执撤销锁占用零写入 + 提示",
          sp5.calls["undo_batch"] == [] and rel_files(d5) == renamed5
          and db5.list_batches(10)[0]["id"] == batch5["id"]
          and _Box.warnings, str(rel_files(d5)))


def section_g() -> None:
    print("\n[G] GUI 计划与 write_ops 草稿同源一致")
    root = Path(tempfile.mkdtemp(prefix="gui_write_ops_g_"))
    _TMP_DIRS.append(root)
    items = []
    for i, (title, artist, album) in enumerate(SONGS):
        p = root / f"g{i}.flac"
        p.write_bytes(b"z" * 32)
        items.append(ResultItem(
            filename=p.name, stem=p.stem, filepath=str(p), status=STATUS_DONE,
            is_fake=(i % 2 == 1),
            detail={"meta": {"title": title, "artist": artist, "album": album,
                             "track": i + 1}}))
    key = lambda it: (it["src"], it["dst"], it["kind"], it["reason"])  # noqa: E731

    ops, _skipped = build_rename_plan(items)
    draft = wo.plan_rename(str(root), items, "quality", settings=_settings())
    check("G1 改名计划与 plan_rename 草稿逐条一致",
          [key(i) for i in wo.ops_to_items(ops)]
          == [key(i) for i in draft["items"]] and len(draft["items"]) == len(ops),
          str(len(ops)))

    ops2, _skipped2 = build_organize_plan(items, str(root), TEMPLATE)
    draft2 = wo.plan_organize(str(root), items, TEMPLATE,
                              settings=_settings())
    check("G2 归整计划与 plan_organize 草稿逐条一致",
          [key(i) for i in wo.ops_to_items(ops2)]
          == [key(i) for i in draft2["items"]]
          and len(draft2["items"]) == len(ops2), str(len(ops2)))


def section_h(w) -> None:
    print("\n[H] 无状态库降级路径（不记账直接执行，仍持锁）")
    _Box.reset()
    d, _items = new_lib(w, SONGS)
    w._open_library = lambda: None
    try:
        with spy("apply_plan") as sp:
            w.on_tag_rename()
    finally:
        del w._open_library
    check("H1 无状态库仍完成改名", rel_files(d) == renamed_names(SONGS),
          str(rel_files(d)))
    check("H2 不调服务层（不记账）", sp.calls["apply_plan"] == [])
    check("H3 锁文件已建且已释放",
          (d / ".soniccheck" / "write.lock").is_file()
          and probe_write_lock(str(d))["locked"] is False)
    db = w._open_library()
    check("H4 状态库无批次记录", db.list_batches(10) == [])


def finish(w) -> None:
    """显式销毁 Qt 对象并等后台任务收尾，避免退出析构偶发崩溃。"""
    w.close()
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    QThreadPool.globalInstance().waitForDone(3000)
    app.processEvents()


def main() -> int:
    qm.set_config(**{"mark_true": MARKS["true"], "mark_fake": MARKS["fake"],
                     "position": MARKS["position"]})
    accept_rename_dialogs()
    w = MW.MainWindow()
    try:
        section_a(w)
        section_b(w)
        section_c(w)
        section_d(w)
        section_e(w)
        section_f(w)
        section_g()
        section_h(w)
    finally:
        finish(w)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        QSettings().sync()
        for _tmp in _TMP_DIRS:
            shutil.rmtree(_tmp, ignore_errors=True)
        shutil.rmtree(_QSETTINGS_DIR, ignore_errors=True)
        shutil.rmtree(_CFG_DIR, ignore_errors=True)
