#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GUI 写入口切服务层 + 曲库写锁回归（v3.2.0 Phase 3 Step 5 / v3.2.1 Step 5 / BL-002~005）。

A. 改名入口（一键重命名 / 标签改名）改调 core.write_ops.apply_plan，记账口径、
   安全模式与表格同步不变；
B. 归整入口改调 apply_plan（kind=organize，journal_action=organize）；
C. 写回标签入口切服务层（plan_tag_write → apply_plan tag-write 专用分支）+ 加锁；
D. 「撤销上一批」加锁（journal 反向操作，语义不变）；
E. 回执条目 / 整批撤销改调 write_ops.preview_undo + undo_batch；
F. 锁互斥：外部持锁时五类入口全部零写入 + 提示（绝不静默降级）；
G. GUI 计划与 write_ops.plan_rename / plan_organize / plan_dedupe / plan_tag_write
   同源一致；
H. 无状态库降级路径（改名 / 写标签 / 去重 / 隔离：不记账直接执行，仍持锁）；
I. 去重清除入口切服务层（plan_dedupe → apply_plan）+ 加锁（v3.2.1 Step 5）；
J. 隔离区处置入口切服务层（move_ops_to_items → apply_plan）+ 加锁（同批）；
K. 真实写标签端到端（GUI → 服务层 → 文件 / 记账 / 撤销；缺 ffmpeg 跳过）。

需要 PyQt6（offscreen）。运行: python tests/test_gui_write_ops.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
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
import core.tag_writer as TW  # noqa: E402
import main_window as MW  # noqa: E402
from core import quality_marks as qm  # noqa: E402
from core import write_ops as wo  # noqa: E402
from core.deduper import (CLEAR_DIR_NAME, DupGroup, build_clear_plan,  # noqa: E402
                          load_restore_map, record_restore_map)
from core.ffmpeg_locator import find_ffmpeg  # noqa: E402
from core.journal import (ACTION_COPY, ACTION_MOVE, ACTION_ORGANIZE,  # noqa: E402
                          ACTION_RENAME, ACTION_TAG_RENAME, ACTION_TAG_WRITE)
from core.organizer import build_organize_plan  # noqa: E402
from core.renamer import build_rename_plan  # noqa: E402
from core.tag_writer import (FIELD_LABELS, TagSkip, TagWriteOp,  # noqa: E402
                             build_write_plan, read_tags)
from core.wlock import library_write_lock, probe_write_lock  # noqa: E402
from models.result_item import STATUS_DONE, ResultItem  # noqa: E402
from widgets.organize_dialog import OrganizePreviewDialog  # noqa: E402
from widgets.rename_dialog import RenameDialog  # noqa: E402

PASS = FAIL = 0
SONGS = [("晴天", "周杰伦", "叶惠美"), ("海阔天空", "Beyond", "乐与怒")]
TEMPLATE = "{artist}/{album}/{title}"
MARKS = {"true": "_真无损", "fake": "_假无损", "position": "suffix"}
FIELD_LABELS_TXT = "、".join(
    FIELD_LABELS[k] for k in ("title", "artist", "album", "track", "year"))


def key4(items) -> list:
    """计划条目比对键（src/dst/kind/reason）。"""
    return [(i["src"], i["dst"], i["kind"], i["reason"]) for i in items]


def check(name: str, cond, extra: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {extra}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {extra}")


# ---------------------------------------------------------------- 替身与探针

class _BoxButton:
    """QMessageBox 按钮替身：保留 label，支持 .text() 与身份比较。"""

    def __init__(self, label):
        self._label = str(label)

    def text(self):
        return self._label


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
        btn = _BoxButton(label)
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


class _PlaylistEntry:
    def __init__(self, title="晴天", artist="周杰伦"):
        self.title = title
        self.artist = artist


class _PlaylistMatch:
    def __init__(self, matched, unmatched=None):
        self.matched = list(matched)
        self.unmatched = list(unmatched or [])


class _FakePlaylistDialog:
    """歌单弹窗替身：接受并把首首歌配成命中。"""

    DialogCode = QDialog.DialogCode
    calls: list = []

    def __init__(self, items, parent=None):
        self._items = list(items)
        _FakePlaylistDialog.calls.append(len(self._items))
        self.playlist_name = "测试歌单"
        self.match_result = _PlaylistMatch(
            [(_PlaylistEntry(), self._items[0])])

    def exec(self):
        return QDialog.DialogCode.Accepted


class _UnlockRes:
    def __init__(self, ok, src, dst="", message=""):
        self.ok = bool(ok)
        self.src = str(src)
        self.dst = str(dst)
        self.message = str(message)


class _FakeUnlockDialog:
    """格式解锁弹窗替身：按控制器注入的锁工厂取锁后再写输出。"""

    last = None

    def __init__(self, default_out="", parent=None, lock_factory=None):
        self.default_out = str(default_out or "")
        self.lock_factory = lock_factory
        self.results = []
        _FakeUnlockDialog.last = self

    def exec(self):
        if self.lock_factory is None:
            return 0
        cm = self.lock_factory()
        if not cm.__enter__():
            return 0
        try:
            out = Path(self.default_out)
            out.mkdir(parents=True, exist_ok=True)
            dst = out / "unlocked.flac"
            dst.write_bytes(b"ok")
            self.results = [_UnlockRes(
                True, Path(self.default_out).parent / "src.mflac", dst)]
        finally:
            cm.__exit__(None, None, None)
        return 1


class _FakeUnlockPool:
    def __init__(self):
        self.started = []

    def start(self, worker):
        self.started.append(worker)

    def waitForDone(self, timeout=None):
        return True


class _FakeTagWritePreview:
    DialogCode = QDialog.DialogCode

    def __init__(self, plan, skipped, parent=None):
        self.plan = list(plan)

    def exec(self):
        return QDialog.DialogCode.Accepted


def _fake_build_write_plan(edits, root=""):
    """旧接口保留名：等价于 make_fake_tag_writer()[0]（不碰音频文件）。"""
    return make_fake_tag_writer([])[0](edits, root)


TAG_UI_FIELDS = ("title", "artist", "album", "track", "year")


def _normalize_edit(ed) -> tuple:
    if isinstance(ed, dict):
        fp = str(ed.get("filepath") or "")
        fields = {k: str(ed.get(k) or "") for k in TAG_UI_FIELDS}
    else:
        fp = str(getattr(ed, "filepath", "") or "")
        fields = {k: str(getattr(ed, k, "") or "") for k in TAG_UI_FIELDS}
    return fp, fields


def make_fake_tag_writer(calls, fail_names=()):
    """core.tag_writer 替身：不碰音频文件，按 edits 造 TagWriteOp 并记录执行。

    服务层 plan_tag_write / _apply_tag_write 在函数内 ``from core.tag_writer
    import ...``，所以替换 ``core.tag_writer`` 模块属性即可同时命中它们；
    GUI 预览直引的 ``app_controllers.build_write_plan`` 由 patch_tag_writer
    一并替换。
    """
    fail = set(fail_names)

    def fake_build(edits, root=""):
        ops, skipped = [], []
        for ed in edits or []:
            fp, fields = _normalize_edit(ed)
            if Path(fp).name in fail:
                skipped.append(TagSkip(fp, "模拟跳过"))
                continue
            ops.append(TagWriteOp(
                filepath=fp, rel_path=Path(fp).name, old={}, new=fields,
                changed=["title"] if fields.get("title") else [],
                cover_path="", backup_path=""))
        return ops, skipped

    def fake_execute(plan, backup_root=""):
        calls.append({"plan": list(plan), "backup_root": str(backup_root)})
        out = []
        for op in plan:
            if Path(op.filepath).name in fail:
                out.append((op, False, "模拟写回失败"))
                continue
            op.backup_path = str(Path(backup_root) / op.rel_path)
            op.post_sha256 = "0" * 64
            out.append((op, True, ""))
        return out

    return fake_build, fake_execute


@contextmanager
def patch_tag_writer(build=None, execute=None):
    """同时替换 core.tag_writer 模块属性与 app_controllers 直引名（退出还原）。"""
    pairs = {}
    if build is not None:
        pairs["build_write_plan"] = build
    if execute is not None:
        pairs["execute_write_plan"] = execute
    saved_tw, saved_ac = {}, {}
    for k, v in pairs.items():
        saved_tw[k] = getattr(TW, k)
        setattr(TW, k, v)
        if hasattr(AC, k):
            saved_ac[k] = getattr(AC, k)
            setattr(AC, k, v)
    try:
        yield
    finally:
        for k, v in saved_tw.items():
            setattr(TW, k, v)
        for k, v in saved_ac.items():
            setattr(AC, k, v)


class _FakeCompare:
    """CompareDialog 替身：直接接受（记录被调用次数）。"""

    DialogCode = QDialog.DialogCode
    calls: list = []

    def __init__(self, groups, mode, parent=None):
        self.groups = list(groups)
        self.mode = mode
        _FakeCompare.calls.append((len(self.groups), mode))

    def exec(self):
        return QDialog.DialogCode.Accepted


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


def new_dup_lib(w):
    """新临时曲库：1 组同名重复（dup0 高分保留 / dup1 低分带 lrc 待清除）。"""
    d = Path(tempfile.mkdtemp(prefix="gui_write_ops_dup_"))
    _TMP_DIRS.extend([d, d.parent / (d.name + "_安全输出")])
    w.set_folder(str(d))
    w._results.clear()
    w.result_table.clear_rows()
    w.left_panel.chk_safe.setChecked(False)
    items = []
    for fname, score, with_lrc in [("dup0.flac", 92.0, False),
                                   ("dup1.flac", 78.0, True)]:
        p = d / fname
        p.write_bytes(b"x" * 64)
        if with_lrc:
            (d / (p.stem + ".lrc")).write_text("[00:01] lyric", encoding="utf-8")
        item = ResultItem(
            filename=p.name, stem=p.stem, filepath=str(p), score=score,
            is_fake=False, status=STATUS_DONE,
            detail={"meta": {"title": "晴天", "artist": "周杰伦",
                             "album": "叶惠美", "track": 1, "duration": 200.0,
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
    print("\n[C] 写回标签入口切服务层 + 加锁（plan_tag_write → apply_plan）")
    _Box.reset()
    d, _items = new_lib(w, SONGS)
    before = rel_files(d)
    calls = []
    fb, fe = make_fake_tag_writer(calls)
    with patch_ac(TagWriteDialog=_FakeTagWriteDialog,
                  TagWritePreviewDialog=_FakeTagWritePreview), \
            patch_tag_writer(build=fb, execute=fe), \
            spy("plan_tag_write", "apply_plan") as sp:
        w.on_organize("tag_write")
    db = w._open_library()
    batch = db.list_batches(10)[0]
    rows = db.journal_of_batch(batch["id"])
    pc = sp.calls["plan_tag_write"]
    ac = sp.calls["apply_plan"]
    kw = ac[0]["kw"] if ac else {}
    check("C1 写回标签走服务层 plan_tag_write + apply_plan（kind=tag-write）",
          len(pc) == 1 and (pc[0]["kw"].get("settings") or {}).get("source") == "gui"
          and pc[0]["kw"].get("safe_mode_override") == "off"
          and len(ac) == 1 and ac[0]["args"][1]["kind"] == "tag-write"
          and kw.get("journal_action") == ACTION_TAG_WRITE
          and kw.get("begin_note") == "" and kw.get("with_results") is True
          and kw.get("safe_mode") is False, str(kw.get("journal_action")))
    check("C2 执行一次且计划条数正确（重算后 2 条 / 备份批次目录随批次号）",
          len(calls) == 1 and len(calls[0]["plan"]) == len(SONGS)
          and Path(calls[0]["backup_root"]).name == f"batch_{batch['id']}",
          str(len(calls)))
    check("C3 记账口径不变（batch=tag_write / 条目带 post_sha256 + 备份 dst）",
          batch["kind"] == ACTION_TAG_WRITE
          and batch["summary"] == f"写回标签：成功 {len(SONGS)} 个，失败 0 个"
          and len(rows) == len(SONGS)
          and all(r["action"] == ACTION_TAG_WRITE and r["ok"]
                  and "post_sha256=" in (r["reason"] or "") and r["dst"]
                  for r in rows),
          f"{batch['kind']} / {batch['summary']} / {len(rows)}")
    check("C4 日志含「标签已写回」+ 逐条备份路径",
          "标签已写回" in logs(w)
          and f"备份: {Path(calls[0]['backup_root']) / 'raw0.flac'}" in logs(w),
          logs(w)[-180:])
    check("C5 内存结果 meta 同步新标题",
          all(str(it.detail.get("meta", {}).get("title")) == "新标题"
              for it in w._results.values()),
          str([it.detail.get("meta", {}).get("title")
               for it in w._results.values()]))
    check("C6 原始业务文件未被真实改写（替身执行）+ 写锁已释放",
          rel_files(d) == before and probe_write_lock(str(d))["locked"] is False)

    # 安全模式：入口直接取消（服务层零调用、零写入）
    _Box.reset()
    d2, _items2 = new_lib(w, SONGS)
    before2 = rel_files(d2)
    w.left_panel.chk_safe.setChecked(True)
    calls2 = []
    fb2, fe2 = make_fake_tag_writer(calls2)
    with patch_ac(TagWriteDialog=_FakeTagWriteDialog,
                  TagWritePreviewDialog=_FakeTagWritePreview), \
            patch_tag_writer(build=fb2, execute=fe2), \
            spy("plan_tag_write", "apply_plan") as sp2:
        w.on_organize("tag_write")
    check("C7 安全模式：入口取消、服务层零调用、零写入",
          sp2.calls["plan_tag_write"] == [] and sp2.calls["apply_plan"] == []
          and calls2 == [] and rel_files(d2) == before2
          and "安全模式已开启：写回标签会修改原文件，已取消" in logs(w),
          logs(w)[-120:])
    w.left_panel.chk_safe.setChecked(False)

    # 服务层拒绝（WriteOpError）：提示 + 零写入 + 不记账
    _Box.reset()
    d3, _items3 = new_lib(w, SONGS)
    before3 = rel_files(d3)
    orig_ptw = wo.plan_tag_write

    def _boom(*a, **k):
        raise wo.WriteOpError("E_INTERNAL", "模拟服务层拒绝")

    wo.plan_tag_write = _boom
    try:
        with patch_ac(TagWriteDialog=_FakeTagWriteDialog,
                      TagWritePreviewDialog=_FakeTagWritePreview,
                      QMessageBox=_Box), \
                patch_tag_writer(build=fb2, execute=fe2), \
                spy("apply_plan") as sp3:
            w.on_organize("tag_write")
    finally:
        wo.plan_tag_write = orig_ptw
    db3 = w._open_library()
    check("C8 服务层拒绝（WriteOpError）→ 提示 + 零写入 + 不记账",
          sp3.calls["apply_plan"] == [] and rel_files(d3) == before3
          and db3.list_batches(10) == [] and _Box.warnings
          and "写回标签未执行" in logs(w),
          str(_Box.warnings[-1][:2]) if _Box.warnings else "无提示")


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
    calls3 = []
    fb3, fe3 = make_fake_tag_writer(calls3)
    with library_write_lock(str(d3), command="test-holder"), \
            patch_ac(QMessageBox=_Box, TagWriteDialog=_FakeTagWriteDialog,
                     TagWritePreviewDialog=_FakeTagWritePreview), \
            patch_tag_writer(build=fb3, execute=fe3), \
            spy("plan_tag_write", "apply_plan") as sp3:
        w.on_organize("tag_write")
    check("F3 写标签锁占用零写入 + 提示（服务层零调用）",
          calls3 == [] and sp3.calls["plan_tag_write"] == []
          and sp3.calls["apply_plan"] == [] and rel_files(d3) == before3
          and w._open_library().list_batches(10) == [] and _Box.warnings,
          str(len(calls3)))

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

    # G3：去重草稿与 build_clear_plan 同源（MoveOp.group_label → item.reason）
    g_root = Path(tempfile.mkdtemp(prefix="gui_write_ops_g_dup_"))
    _TMP_DIRS.append(g_root)
    da = g_root / "dup0.flac"
    db1 = g_root / "dup1.flac"
    da.write_bytes(b"x" * 64)
    db1.write_bytes(b"x" * 64)
    it_a = ResultItem(filename=da.name, stem=da.stem, filepath=str(da),
                      score=90.0, is_fake=False, status=STATUS_DONE,
                      detail={"meta": {"title": "晴天", "artist": "周杰伦"}})
    it_b = ResultItem(filename=db1.name, stem=db1.stem, filepath=str(db1),
                      score=70.0, is_fake=False, status=STATUS_DONE,
                      detail={"meta": {"title": "晴天", "artist": "周杰伦"}})
    grp = DupGroup(label="晴天", items=[it_a, it_b])
    ref_ops, _ref_sk = build_clear_plan([grp], str(g_root))
    draft3 = wo.plan_dedupe(str(g_root), [grp], settings=_settings())
    check("G3 去重草稿 items 与 build_clear_plan 逐条一致",
          key4(draft3["items"]) == key4(wo.move_ops_to_items(ref_ops))
          and len(draft3["items"]) == len(ref_ops) == 1
          and draft3["params"] == {"keep_strategy": "score"},
          str(draft3["items"])[:160])

    # G4：写标签草稿（真实 FLAC）与 build_write_plan 同源
    ff = find_ffmpeg()
    if not ff:
        print("  - 未找到 ffmpeg，跳过 G4")
        return
    tw_root = Path(tempfile.mkdtemp(prefix="gui_write_ops_g_tw_"))
    _TMP_DIRS.append(tw_root)
    song = tw_root / "song.flac"
    r = subprocess.run(
        [ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "anoisesrc=color=pink:duration=0.8:sample_rate=44100:amplitude=0.2",
         "-c:a", "flac", str(song)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not song.is_file():
        print(f"  - 生成样本失败，跳过 G4：{r.stderr[:120]}")
        return
    edits4 = [{"filepath": str(song), "title": "晴天", "artist": "周杰伦",
               "album": "叶惠美", "track": "3", "year": "2003", "cover": ""}]
    ops4, _sk4 = build_write_plan(edits4, str(tw_root))
    draft4 = wo.plan_tag_write(str(tw_root), edits4, settings=_settings())
    p_edits = (draft4.get("params") or {}).get("edits") or {}
    check("G4 写标签草稿 items/params 与 build_write_plan 同源",
          len(ops4) == 1 and len(draft4["items"]) == 1
          and draft4["items"][0]["src"] == ops4[0].filepath == str(song)
          and draft4["items"][0]["dst"] == str(song)
          and draft4["items"][0]["reason"] == f"写回标签 [{FIELD_LABELS_TXT}]"
          and p_edits.get(str(song), {}).get("title") == "晴天"
          and p_edits.get(str(song), {}).get("artist") == "周杰伦"
          and len((draft4.get("fingerprints") or {}).get(str(song), "")) == 64,
          str(draft4["items"])[:160])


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

    # H5–H6 写回标签无状态库：旧降级路径（batch_0 备份 / 不调服务层 / 仍持锁）
    _Box.reset()
    d5, _items5 = new_lib(w, SONGS)
    calls5 = []
    fb5, fe5 = make_fake_tag_writer(calls5)
    w._open_library = lambda: None
    try:
        with patch_ac(TagWriteDialog=_FakeTagWriteDialog,
                      TagWritePreviewDialog=_FakeTagWritePreview), \
                patch_tag_writer(build=fb5, execute=fe5), \
                spy("apply_plan") as sp5:
            w.on_organize("tag_write")
    finally:
        del w._open_library
    check("H5 无状态库写回标签仍完成（不调服务层 / 备份 batch_0）",
          len(calls5) == 1 and len(calls5[0]["plan"]) == len(SONGS)
          and Path(calls5[0]["backup_root"]).name == "batch_0"
          and sp5.calls["apply_plan"] == []
          and "写回标签完成: 成功 2 个，失败 0 个" in logs(w),
          str(len(calls5)))
    check("H6 无状态库写回锁文件已建且已释放 + 状态库无批次",
          (d5 / ".soniccheck" / "write.lock").is_file()
          and probe_write_lock(str(d5))["locked"] is False
          and w._open_library().list_batches(10) == [])

    # H7–H8 去重清除无状态库：旧降级路径（移动 + 还原清单 / 不调 apply_plan）
    _Box.reset()
    d7, _items7 = new_dup_lib(w)
    w._open_library = lambda: None
    try:
        with patch_ac(CompareDialog=_FakeCompare, QMessageBox=_Box), \
                spy("plan_dedupe", "apply_plan") as sp7:
            w.ops._run_dedupe(None)
    finally:
        del w._open_library
    clear7 = d7 / CLEAR_DIR_NAME
    check("H7 无状态库去重仍移动 + 写还原清单（不调 apply_plan）",
          len(sp7.calls["plan_dedupe"]) == 1
          and sp7.calls["apply_plan"] == []
          and (clear7 / "dup1.flac").is_file()
          and (clear7 / "dup1.lrc").is_file()
          and load_restore_map(str(clear7)) == {
              str(clear7 / "dup1.flac"): str(d7 / "dup1.flac"),
              str(clear7 / "dup1.lrc"): str(d7 / "dup1.lrc")},
          str(rel_files(d7)))
    check("H8 无状态库去重锁文件已建且已释放 + 状态库无批次",
          (d7 / ".soniccheck" / "write.lock").is_file()
          and probe_write_lock(str(d7))["locked"] is False
          and w._open_library().list_batches(10) == [])

    # H9–H10 隔离区处置无状态库：旧降级路径（移动 + 还原清单 / 返回成功数）
    _Box.reset()
    d9, items9 = new_lib(w, SONGS)
    w._open_library = lambda: None
    try:
        with patch_ac(QMessageBox=_Box), spy("apply_plan") as sp9:
            ret9 = w.ops._run_quarantine([items9[1].filepath])
    finally:
        del w._open_library
    clear9 = d9 / CLEAR_DIR_NAME
    check("H9 无状态库隔离仍移动 + 写还原清单（返回 2 / 不调 apply_plan）",
          ret9 == 2 and sp9.calls["apply_plan"] == []
          and (clear9 / "raw1.flac").is_file()
          and (clear9 / "raw1.lrc").is_file()
          and load_restore_map(str(clear9)) == {
              str(clear9 / "raw1.flac"): str(d9 / "raw1.flac"),
              str(clear9 / "raw1.lrc"): str(d9 / "raw1.lrc")},
          str(rel_files(d9)))
    check("H10 无状态库隔离锁文件已建且已释放 + 状态库无批次",
          (d9 / ".soniccheck" / "write.lock").is_file()
          and probe_write_lock(str(d9))["locked"] is False
          and w._open_library().list_batches(10) == [])


def section_i(w) -> None:
    print("\n[I] 去重清除入口切服务层 + 加锁（plan_dedupe → apply_plan）")
    _Box.reset()
    _FakeCompare.calls = []
    d, _items = new_dup_lib(w)
    with patch_ac(CompareDialog=_FakeCompare, QMessageBox=_Box), \
            spy("plan_dedupe", "apply_plan") as sp:
        w.ops._run_dedupe(None)
    db = w._open_library()
    batch = db.list_batches(10)[0]
    rows = db.journal_of_batch(batch["id"])
    pc = sp.calls["plan_dedupe"]
    ac = sp.calls["apply_plan"]
    kw = ac[0]["kw"] if ac else {}
    check("I1 去重走 plan_dedupe → apply_plan（kind=dedupe / move / batch=dedupe）",
          _FakeCompare.calls == [(1, "dedupe")]
          and len(pc) == 1
          and (pc[0]["kw"].get("settings") or {}).get("source") == "gui"
          and pc[0]["kw"].get("safe_mode_override") == "off"
          and len(ac) == 1 and ac[0]["args"][1].get("kind") == "dedupe"
          and len(ac[0]["args"][1].get("items") or []) == 2
          and kw.get("journal_action") == ACTION_MOVE
          and kw.get("batch_kind") == "dedupe"
          and kw.get("begin_note") == "" and kw.get("with_results") is True
          and kw.get("safe_mode") is False, str(kw))
    clear = d / CLEAR_DIR_NAME
    check("I2 低分项与其 lrc 移入 _待清除/，保留项不动",
          (clear / "dup1.flac").is_file() and (clear / "dup1.lrc").is_file()
          and (d / "dup0.flac").is_file()
          and not (d / "dup1.flac").exists()
          and not (d / "dup1.lrc").exists(), str(rel_files(d)))
    check("I3 记账口径不变（batch=dedupe / summary / 2 条 move 可撤销）",
          batch["kind"] == "dedupe"
          and batch["summary"] == f"移入 {CLEAR_DIR_NAME}/ 2 个，失败 0 个"
          and len(rows) == 2
          and all(r["action"] == ACTION_MOVE and r["ok"] and r["reversible"]
                  for r in rows)
          and any("晴天（保留: dup0.flac）" in str(r["reason"] or "")
                  for r in rows if str(r["src"]).endswith("dup1.flac")),
          f"{batch['kind']} / {batch['summary']} / {len(rows)}")
    rmap = load_restore_map(str(clear))
    check("I4 还原清单写入 new→old（音频 + lrc）",
          rmap == {str(clear / "dup1.flac"): str(d / "dup1.flac"),
                   str(clear / "dup1.lrc"): str(d / "dup1.lrc")}, str(rmap))
    check("I5 被清除音频移出结果表与内存结果",
          w.result_table.proxy.rowCount() == 1
          and list(w._results) == [str(d / "dup0.flac")],
          str(list(w._results)))
    check("I6 日志口径不变（逐条「已移入」带组名 + 完成行）",
          f"已移入 {CLEAR_DIR_NAME}/: dup1.flac（晴天（保留: dup0.flac））"
          in logs(w)
          and f"已移入 {CLEAR_DIR_NAME}/: dup1.lrc（晴天（保留: dup0.flac））"
          in logs(w)
          and f"去重完成: 移入 {CLEAR_DIR_NAME}/ 共 2 个，失败 0 个" in logs(w),
          logs(w)[-220:])
    check("I7 写锁已释放", probe_write_lock(str(d))["locked"] is False)

    # 安全模式：只移出列表、不碰文件、不走服务层
    _Box.reset()
    _FakeCompare.calls = []
    d2, _items2 = new_dup_lib(w)
    before2 = rel_files(d2)
    w.left_panel.chk_safe.setChecked(True)
    with patch_ac(CompareDialog=_FakeCompare, QMessageBox=_Box), \
            spy("plan_dedupe", "apply_plan") as sp2:
        w.ops._run_dedupe(None)
    check("I8 安全模式：服务层零调用、文件未动、被清除项移出结果表",
          len(_FakeCompare.calls) == 1
          and sp2.calls["plan_dedupe"] == [] and sp2.calls["apply_plan"] == []
          and rel_files(d2) == before2
          and not (d2 / CLEAR_DIR_NAME).exists()
          and w.result_table.proxy.rowCount() == 1
          and "安全模式：1 个被清除项已从结果列表移除" in logs(w),
          logs(w)[-160:])
    w.left_panel.chk_safe.setChecked(False)

    # 锁占用：零写入 + 提示 + 不记账
    _Box.reset()
    _FakeCompare.calls = []
    d3, _items3 = new_dup_lib(w)
    before3 = rel_files(d3)
    with library_write_lock(str(d3), command="test-holder"), \
            patch_ac(CompareDialog=_FakeCompare, QMessageBox=_Box), \
            spy("plan_dedupe", "apply_plan") as sp3:
        w.ops._run_dedupe(None)
    db3 = w._open_library()
    check("I9 去重锁占用：零写入 + 提示 + 服务层零调用 + 不记账",
          len(_FakeCompare.calls) == 1
          and rel_files(d3) == before3
          and not (d3 / CLEAR_DIR_NAME).exists()
          and sp3.calls["plan_dedupe"] == [] and sp3.calls["apply_plan"] == []
          and db3.list_batches(10) == [] and _Box.warnings
          and "test-holder" in str(_Box.warnings[-1][2]),
          str(_Box.warnings[-1][2:3]) if _Box.warnings else "无提示")


def section_j(w) -> None:
    print("\n[J] 隔离区处置入口切服务层 + 加锁（move_ops_to_items → apply_plan）")
    _Box.reset()
    d, items = new_lib(w, SONGS)
    target = items[1]  # raw1.flac（带 raw1.lrc）
    db = w._open_library()
    db.upsert_mark("raw1.flac", "duplicate", "low", "test-mark", "grp-test")
    with patch_ac(QMessageBox=_Box), spy("plan_dedupe", "apply_plan") as sp:
        ret = w.ops._run_quarantine([target.filepath])
    batch = db.list_batches(10)[0]
    rows = db.journal_of_batch(batch["id"])
    ac = sp.calls["apply_plan"]
    kw = ac[0]["kw"] if ac else {}
    check("J1 隔离走 apply_plan（dedupe 执行草稿 / move / batch=quarantine）",
          sp.calls["plan_dedupe"] == []
          and len(ac) == 1 and ac[0]["args"][1].get("kind") == "dedupe"
          and len(ac[0]["args"][1].get("items") or []) == 2
          and kw.get("journal_action") == ACTION_MOVE
          and kw.get("batch_kind") == "quarantine"
          and kw.get("begin_note") == "" and kw.get("with_results") is True
          and kw.get("safe_mode") is False, str(kw))
    clear = d / CLEAR_DIR_NAME
    check("J2 音频 + 同 stem lrc 移入 _待清除/，其余不动",
          (clear / "raw1.flac").is_file() and (clear / "raw1.lrc").is_file()
          and not (d / "raw1.flac").exists() and (d / "raw0.flac").is_file(),
          str(rel_files(d)))
    check("J3 记账口径不变（batch=quarantine / summary / 2 条 move）",
          batch["kind"] == "quarantine"
          and batch["summary"] == "移入隔离区 2 个，失败 0 个"
          and len(rows) == 2
          and all(r["action"] == ACTION_MOVE and r["ok"] and r["reversible"]
                  for r in rows),
          f"{batch['kind']} / {batch['summary']} / {len(rows)}")
    rmap = load_restore_map(str(clear))
    check("J4 还原清单写入 new→old（音频 + lrc）",
          rmap == {str(clear / "raw1.flac"): str(d / "raw1.flac"),
                   str(clear / "raw1.lrc"): str(d / "raw1.lrc")}, str(rmap))
    check("J5 标记清除 + 结果表/内存同步 + 返回值=2",
          ret == 2 and w.result_table.proxy.rowCount() == 1
          and list(w._results) == [str(d / "raw0.flac")]
          and not any(r["rel_path"] == "raw1.flac" for r in db.list_marks()),
          str(db.list_marks()))
    check("J6 日志口径不变（逐条 + 完成行）",
          f"已移入 {CLEAR_DIR_NAME}/: raw1.flac" in logs(w)
          and f"已移入 {CLEAR_DIR_NAME}/: raw1.lrc" in logs(w)
          and "隔离区处置完成：移入 2 个，失败 0 个" in logs(w),
          logs(w)[-220:])
    check("J7 写锁已释放", probe_write_lock(str(d))["locked"] is False)

    # 安全模式：不碰文件、不走服务层、标记保留、返回 0
    _Box.reset()
    d2, items2 = new_lib(w, SONGS)
    before2 = rel_files(d2)
    w.left_panel.chk_safe.setChecked(True)
    with patch_ac(QMessageBox=_Box), spy("plan_dedupe", "apply_plan") as sp2:
        ret2 = w.ops._run_quarantine([items2[1].filepath])
    check("J8 安全模式：服务层零调用、文件未动、返回 0",
          ret2 == 0 and sp2.calls["plan_dedupe"] == []
          and sp2.calls["apply_plan"] == [] and rel_files(d2) == before2
          and "安全模式：1 个文件未移动，仅从结果列表移除" in logs(w),
          logs(w)[-160:])
    w.left_panel.chk_safe.setChecked(False)

    # 锁占用：返回 0 + 零写入 + 提示 + 不记账
    _Box.reset()
    d3, items3 = new_lib(w, SONGS)
    before3 = rel_files(d3)
    with library_write_lock(str(d3), command="test-holder"), \
            patch_ac(QMessageBox=_Box), spy("apply_plan") as sp3:
        ret3 = w.ops._run_quarantine([items3[1].filepath])
    db3 = w._open_library()
    check("J9 隔离锁占用：返回 0 + 零写入 + 提示 + 不记账",
          ret3 == 0 and rel_files(d3) == before3
          and not (d3 / CLEAR_DIR_NAME).exists()
          and sp3.calls["apply_plan"] == [] and db3.list_batches(10) == []
          and _Box.warnings and "test-holder" in str(_Box.warnings[-1][2]),
          str(_Box.warnings[-1][2:3]) if _Box.warnings else "无提示")


def section_k(w) -> None:
    print("\n[K] 真实写标签端到端（GUI → 服务层 → 文件 / 记账 / 撤销）")
    ff = find_ffmpeg()
    if not ff:
        print("  - 未找到 ffmpeg，跳过真实写标签端到端")
        return
    d = Path(tempfile.mkdtemp(prefix="gui_write_ops_tw_real_"))
    _TMP_DIRS.extend([d, d.parent / (d.name + "_安全输出")])
    song = d / "song.flac"
    r = subprocess.run(
        [ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "anoisesrc=color=pink:duration=0.8:sample_rate=44100:amplitude=0.2",
         "-c:a", "flac", str(song)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not song.is_file():
        print(f"  - 生成样本失败，跳过：{r.stderr[:120]}")
        return
    w.set_folder(str(d))
    w._results.clear()
    w.result_table.clear_rows()
    w.left_panel.chk_safe.setChecked(False)
    item = ResultItem(filename=song.name, stem=song.stem, filepath=str(song),
                      score=90.0, is_fake=False, status=STATUS_DONE,
                      detail={"meta": {"title": "", "artist": "", "album": "",
                                       "track": 0, "duration": 0.8,
                                       "format": "FLAC"},
                              "cutoffs": {"-60dB": 20000.0}, "dr": 10.0,
                              "correlation": 0.5})
    w._results[str(song)] = item
    w.result_table.add_row(item)

    class _RealEditDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, items, parent=None):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def edits(self):
            return [{"filepath": str(song), "title": "新晴天",
                     "artist": "周杰伦", "album": "叶惠美", "track": "3",
                     "year": "2003", "cover": ""}]

    _Box.reset()
    with patch_ac(TagWriteDialog=_RealEditDialog,
                  TagWritePreviewDialog=_FakeTagWritePreview,
                  QMessageBox=_Box), spy("apply_plan") as sp:
        w.on_organize("tag_write")
    db = w._open_library()
    batch = db.list_batches(10)[0]
    rows = db.journal_of_batch(batch["id"])
    tags = read_tags(str(song))
    check("K1 真实写回走 apply_plan（kind=tag-write）",
          len(sp.calls["apply_plan"]) == 1
          and sp.calls["apply_plan"][0]["args"][1]["kind"] == "tag-write")
    check("K2 标签已写入 FLAC 文件",
          tags.get("title") == "新晴天" and tags.get("artist") == "周杰伦"
          and tags.get("album") == "叶惠美" and tags.get("track") == "3"
          and tags.get("year") == "2003", str(tags))
    check("K3 备份文件在 tag_backups/batch_<id> 下 + post_sha256 入账",
          len(rows) == 1 and rows[0]["action"] == ACTION_TAG_WRITE
          and rows[0]["ok"] and Path(rows[0]["dst"]).is_file()
          and f"batch_{batch['id']}" in str(rows[0]["dst"])
          and "post_sha256=" in (rows[0]["reason"] or ""),
          str(rows[0]["dst"]))
    check("K4 内存结果 meta 同步 + 日志逐条带备份路径",
          w._results[str(song)].detail["meta"]["title"] == "新晴天"
          and f"标签已写回: song.flac（{FIELD_LABELS_TXT}；备份: " in logs(w)
          and "写回标签完成: 成功 1 个，失败 0 个" in logs(w),
          logs(w)[-180:])
    check("K5 写锁已释放", probe_write_lock(str(d))["locked"] is False)

    # 撤销上一批：从备份恢复原标签（空）
    _Box.reset()
    with patch_ac(QMessageBox=_Box):
        _Box.confirm_instance = True
        w.on_undo_batch()
    tags2 = read_tags(str(song))
    check("K6 「撤销上一批」从备份恢复原标签（title/artist 清空）",
          not tags2.get("title") and not tags2.get("artist"), str(tags2))


def section_l(w) -> None:
    print("\n[L] v3.2.2 Q-02 余量补锁：还原清除 / 歌单复制 / 格式解锁")
    # ---- on_restore：确认前只读预览；确认后持锁重建 + 执行 + 清死条目 ----
    _Box.reset()
    _FakeCompare.calls = []
    d, _items = new_dup_lib(w)
    with patch_ac(CompareDialog=_FakeCompare, QMessageBox=_Box):
        w.ops._run_dedupe(None)
    clear = d / CLEAR_DIR_NAME
    manifest = clear / ".restore_map.json"
    record_restore_map(str(clear), [(str(clear / "ghost.flac"),
                                     str(d / "ghost.flac"))])
    map_text = manifest.read_text(encoding="utf-8")
    files_before = rel_files(d)
    batches_before = [b["id"] for b in w._open_library().list_batches(50)]
    _Box.reset()
    with library_write_lock(str(d), command="test-holder"), \
            patch_ac(QMessageBox=_Box):
        w.on_restore()
    check("L1 还原锁占用：零写入 + 预览不改写还原清单 + 不记账 + 提示",
          rel_files(d) == files_before
          and manifest.read_text(encoding="utf-8") == map_text
          and (clear / "dup1.flac").is_file()
          and not (d / "dup1.flac").exists()
          and [b["id"] for b in w._open_library().list_batches(50)]
          == batches_before
          and _Box.warnings and "test-holder" in str(_Box.warnings[-1][2]),
          str(_Box.warnings[-1][2:3]) if _Box.warnings else "无提示")

    _Box.reset()
    with patch_ac(QMessageBox=_Box):
        w.on_restore()
    top_r = w._open_library().list_batches(10)[0]
    check("L2 还原成功路径：持锁移动 + 清理还原清单 + 记账 restore + 放锁",
          (d / "dup1.flac").is_file()
          and not (clear / "dup1.flac").exists()
          and not manifest.exists()
          and top_r["kind"] == "restore"
          and "还原完成: 成功 2 个，失败 0 个" in logs(w)
          and probe_write_lock(str(d))["locked"] is False,
          f"{top_r['kind']} / {logs(w)[-120:]}")

    # 撤销 restore 批次：文件回 _待清除/，还原清单必须按 new(_待清除)→old(原位) 回补
    _Box.reset()
    with patch_ac(QMessageBox=_Box):
        w.on_undo_batch()
    rmap_r = load_restore_map(str(clear))
    check("L2b 撤销 restore 批次：文件回 _待清除/ + 还原清单方向正确",
          (clear / "dup1.flac").is_file()
          and not (d / "dup1.flac").exists()
          and rmap_r == {str(clear / "dup1.flac"): str(d / "dup1.flac"),
                         str(clear / "dup1.lrc"): str(d / "dup1.lrc")},
          str(rmap_r))

    # GUI「撤销上一批」dedupe：移回原位 + 同步清 restore_map 死条目
    _Box.reset()
    _FakeCompare.calls = []
    d_u, _items_u = new_dup_lib(w)
    with patch_ac(CompareDialog=_FakeCompare, QMessageBox=_Box):
        w.ops._run_dedupe(None)
    clear_u = d_u / CLEAR_DIR_NAME
    check("L2c 夹具：GUI 去重已写还原清单", (clear_u / ".restore_map.json").is_file())
    _Box.reset()
    with patch_ac(QMessageBox=_Box):
        w.on_undo_batch()
    check("L2d 撤销上一批 dedupe：move 回原位 + restore_map 同步清理",
          (d_u / "dup1.flac").is_file()
          and (d_u / "dup1.lrc").is_file()
          and not (clear_u / "dup1.flac").exists()
          and not (clear_u / ".restore_map.json").exists(),
          f"files={rel_files(d_u)}")

    # ---- on_playlist：弹窗在锁外；接受后持锁复制 + 记账 ----
    import widgets.playlist_dialog as _PD
    orig_pd = _PD.PlaylistDialog
    _PD.PlaylistDialog = _FakePlaylistDialog
    try:
        _Box.reset()
        d2, _items2 = new_lib(w, SONGS)
        before2 = rel_files(d2)
        batches2 = [b["id"] for b in w._open_library().list_batches(50)]
        with library_write_lock(str(d2), command="test-holder"), \
                patch_ac(QMessageBox=_Box):
            w.on_playlist()
        check("L3 歌单锁占用：零复制 + 不建目录 + 不记账 + 提示",
              rel_files(d2) == before2
              and not (d2 / "测试歌单").exists()
              and [b["id"] for b in w._open_library().list_batches(50)]
              == batches2
              and _Box.warnings and "test-holder" in str(_Box.warnings[-1][2]),
              str(_Box.warnings[-1][2:3]) if _Box.warnings else "无提示")

        _Box.reset()
        w.on_playlist()
        db2 = w._open_library()
        top_p = db2.list_batches(10)[0]
        dest = d2 / "测试歌单"
        check("L4 歌单成功路径：持锁复制（含同 stem lrc）+ 记账 playlist + 放锁",
              (dest / "raw0.flac").is_file()
              and (dest / "raw0.lrc").is_file()
              and top_p["kind"] == "playlist"
              and "测试歌单" in str(top_p["summary"] or "")
              and probe_write_lock(str(d2))["locked"] is False,
              f"{top_p['kind']} / {top_p['summary']}")
    finally:
        _PD.PlaylistDialog = orig_pd

    # ---- on_unlock：控制器注入锁工厂；锁内写输出、完成即放锁 ----
    _Box.reset()
    d3, _items3 = new_lib(w, SONGS)
    before3 = rel_files(d3)
    with patch_ac(UnlockDialog=_FakeUnlockDialog, QMessageBox=_Box):
        with library_write_lock(str(d3), command="test-holder"):
            w.on_unlock()
    check("L5 解锁锁占用：注入锁工厂 + 零输出 + 不记账 + 提示",
          _FakeUnlockDialog.last is not None
          and _FakeUnlockDialog.last.lock_factory is not None
          and _FakeUnlockDialog.last.results == []
          and not (d3 / "已解锁").exists()
          and rel_files(d3) == before3
          and w._open_library().list_batches(10) == []
          and _Box.warnings and "test-holder" in str(_Box.warnings[-1][2]),
          str(_Box.warnings[-1][2:3]) if _Box.warnings else "无提示")

    _Box.reset()
    with patch_ac(UnlockDialog=_FakeUnlockDialog, QMessageBox=_Box):
        w.on_unlock()
    db3 = w._open_library()
    top_u = db3.list_batches(10)[0]
    check("L6 解锁成功路径：持锁写输出 + 记账 unlock + 放锁",
          (d3 / "已解锁" / "unlocked.flac").is_file()
          and top_u["kind"] == "unlock"
          and "成功 1 个，失败 0 个" in str(top_u["summary"] or "")
          and "格式解锁完成：成功 1 个，失败 0 个" in logs(w)
          and probe_write_lock(str(d3))["locked"] is False,
          f"{top_u['kind']} / {top_u['summary']}")

    from widgets.unlock_dialog import UnlockDialog as RealUnlockDialog
    _Box.reset()
    d4, _items4 = new_lib(w, SONGS)
    dlg = RealUnlockDialog(
        default_out=str(d4 / "已解锁"), parent=w,
        lock_factory=lambda: w.ops._write_lock(str(d4), "格式解锁"))
    pool = _FakeUnlockPool()
    dlg._pool = pool
    dlg._files = [str(d4 / "x.mflac")]
    dlg._on_start()
    held = probe_write_lock(str(d4))["locked"]
    started = len(pool.started)
    dlg._on_finished(False)
    check("L7 真实解锁对话框：开始取锁、完成放锁（worker 已启动）",
          started == 1 and held is True
          and probe_write_lock(str(d4))["locked"] is False,
          f"started={started} held={held}")
    dlg.close()

    # 运行中关闭：取消并等待线程池排空后立即放锁（不等晚到的 finished 信号）
    d6, _items6 = new_lib(w, SONGS)
    dlg3 = RealUnlockDialog(
        default_out=str(d6 / "已解锁"), parent=w,
        lock_factory=lambda: w.ops._write_lock(str(d6), "格式解锁"))
    dlg3._pool = _FakeUnlockPool()
    dlg3._files = [str(d6 / "z.mflac")]
    dlg3._on_start()
    held3 = probe_write_lock(str(d6))["locked"]
    dlg3._cancel.clear()
    dlg3.reject()
    check("L8 真实解锁对话框：运行中关闭 → 取消并放锁",
          held3 is True and dlg3._cancel.is_set()
          and probe_write_lock(str(d6))["locked"] is False,
          f"held={held3} cancelled={dlg3._cancel.is_set()}")

    _Box.reset()
    d5, _items5 = new_lib(w, SONGS)
    dlg2 = RealUnlockDialog(
        default_out=str(d5 / "已解锁"), parent=w,
        lock_factory=lambda: w.ops._write_lock(str(d5), "格式解锁"))
    pool2 = _FakeUnlockPool()
    dlg2._pool = pool2
    dlg2._files = [str(d5 / "y.mflac")]
    with library_write_lock(str(d5), command="test-holder"), \
            patch_ac(QMessageBox=_Box):
        dlg2._on_start()
    check("L9 真实解锁对话框：锁占用时拒绝启动（不启动 worker / 零写入）",
          not dlg2._running and pool2.started == []
          and not (d5 / "已解锁").exists()
          and "未开始解锁" in dlg2.status_label.text()
          and _Box.warnings and "test-holder" in str(_Box.warnings[-1][2]),
          str(dlg2.status_label.text()))
    dlg2.close()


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
        section_i(w)
        section_j(w)
        section_k(w)
        section_l(w)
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
