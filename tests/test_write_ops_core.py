#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""core/write_ops.py 回归（Phase 3 Step 2 / DEP-02 写操作服务层）。

A. 常量 / WriteOpError / Qt-free 与不 import cli 审计；
B. plan_rename 草稿（与 core 原语等价、指纹、skipped、策略、标记注入、零写入）；
C. plan_organize 草稿（模板校验、安全模式拒绝、零写入）；
D. create_plan（落盘、空计划不落盘、TTL 越界、摘要一致）；
E. fingerprint_ops / verify_plan（无冲突、四类冲突、容差、安全模式映射）；
F. apply_plan 记账口径（rename / copy / organize、单条失败不中断、计划不被改写）；
G. run_apply 零写入门禁（confirm / digest / 设置 / 冲突 / 锁 / 状态机）；
H. undo（预览只读、执行、批次不存在、安全模式、条目级、WAL 只读路径、锁）；
I. safe_output_root / safe_map 口径；
J. Step 5 GUI 复用扩展（apply_plan 可选参数默认与 CLI 一致、ops_to_items）；
K. v3.2.1 BL-005：plan_dedupe / plan_tag_write（草稿、指纹、apply、undo、
   还原清单、安全模式拒绝、run_apply 端到端）。
运行: python tests/test_write_ops_core.py
"""

import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import plan_store as ps  # noqa: E402
from core import quality_marks as qm  # noqa: E402
from core import write_ops as wo  # noqa: E402
from core.library_db import LibraryDB  # noqa: E402
from core.renamer import build_rename_plan  # noqa: E402
from core.wlock import library_write_lock  # noqa: E402
from models.result_item import STATUS_DONE, STATUS_ERROR, ResultItem  # noqa: E402

PASS = FAIL = 0
_TMP = ""


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def _settings(safe=False, source="registry", error="", marks=None) -> dict:
    return {"safe": bool(safe),
            "marks": dict(marks or {"true": "_真无损", "fake": "_假无损",
                                    "position": "suffix"}),
            "source": source, "path": "", "error": error,
            "safe_present": True, "marks_present": True}


def _lib(name: str, files=None) -> Path:
    p = Path(_TMP) / name
    p.mkdir(parents=True, exist_ok=True)
    for rel, data in (files or {"a.flac": b"x" * 100,
                                "a.lrc": b"lrc",
                                "sub/b.flac": b"y" * 200}).items():
        f = p / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    return p


def _item(path, *, fake=False, title="歌", artist="歌手", album="专辑",
          track=1, status=STATUS_DONE) -> ResultItem:
    p = Path(path)
    return ResultItem(filename=p.name, stem=p.stem, filepath=str(p),
                      status=status, is_fake=fake,
                      detail={"meta": {"title": title, "artist": artist,
                                       "album": album, "track": track}})


def _items(root: Path) -> list:
    return [_item(root / "a.flac", fake=False, title="歌A", artist="歌手A",
                  album="专辑A", track=1),
            _item(root / "sub" / "b.flac", fake=True, title="歌B",
                  artist="歌手B", album="专辑B", track=2)]


def _biz(root: Path) -> list:
    """业务文件快照（排除 .soniccheck 内部状态）。"""
    return sorted((str(p.relative_to(root)), p.stat().st_size)
                  for p in root.rglob("*")
                  if p.is_file() and ".soniccheck" not in p.parts)


def _expect(fn, *a, **kw):
    """跑 fn，期望抛异常；返回异常对象（没抛返回 None）。"""
    try:
        fn(*a, **kw)
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


def _plan_of(lib: Path, *, policy="quality", safe=False, settings=None):
    """建草稿 + 落盘，返回 (record, plan_id)。"""
    draft = wo.plan_rename(lib, _items(lib), policy,
                           settings=settings or _settings(safe=safe))
    created = wo.create_plan(lib, draft)
    return created["record"], created["plan_id"]


def section_a() -> None:
    print("\n[A] 常量 / WriteOpError / Qt-free 审计")
    check("A1 策略常量", wo.RENAME_POLICIES == ("quality", "title-artist",
                                               "artist-title"),
          str(wo.RENAME_POLICIES))
    check("A2 policy → journal 动作",
          wo.JOURNAL_BY_POLICY == {"quality": "rename",
                                   "title-artist": "tag_rename",
                                   "artist-title": "tag_rename"},
          str(wo.JOURNAL_BY_POLICY))
    check("A3 冲突 / 原因常量",
          (wo.CONFLICT_SRC_MISSING, wo.CONFLICT_SRC_CHANGED,
           wo.CONFLICT_DST_EXISTS, wo.CONFLICT_PARENT_CONFLICT)
          == ("src_missing", "src_changed", "dst_exists", "parent_conflict")
          and (wo.REASON_SETTINGS, wo.REASON_SAFE_ORGANIZE,
               wo.REASON_SAFE_UNDO)
          == ("settings_unreadable", "safe_mode_blocks_organize",
              "safe_mode_blocks_undo"))

    err = wo.WriteOpError("E_LIB_LOCKED", "被占用", {"lock_path": "x"},
                          retryable=True)
    check("A4 WriteOpError 结构",
          err.code == "E_LIB_LOCKED" and err.message == "被占用"
          and err.details == {"lock_path": "x"} and err.retryable is True
          and err.to_dict()["code"] == "E_LIB_LOCKED"
          and str(err).startswith("E_LIB_LOCKED"))
    check("A5 WriteOpError 默认值",
          wo.WriteOpError("E_INTERNAL").code == "E_INTERNAL"
          and wo.WriteOpError("E_INTERNAL").details == {}
          and wo.WriteOpError("E_INTERNAL").retryable is False)

    src = (ROOT / "core" / "write_ops.py").read_text(encoding="utf-8")
    import ast
    tree = ast.parse(src)
    imported, names = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    bad_imports = sorted(m for m in imported
                         if m in ("cli", "PySide2", "PySide6", "PyQt5", "PyQt6"))
    qt_syms = sorted(names & {"QMessageBox", "QApplication", "QWidget",
                              "QObject", "pyqtSignal"})
    check("A6 代码无 Qt 符号 / 无 cli 导入（AST 审计，不含文档字符串）",
          not bad_imports and not qt_syms,
          f"imports={bad_imports} qt={qt_syms}")
    qt_mods = [m for m in sys.modules if m.startswith("PySide")]
    check("A7 导入后进程内无 PySide 模块", not qt_mods, str(qt_mods[:3]))
    need = {"plan_rename", "plan_organize", "create_plan", "fingerprint_ops",
            "verify_plan", "apply_plan", "run_apply", "preview_undo",
            "undo_batch", "run_undo", "readonly_db", "WriteOpError"}
    check("A8 __all__ 覆盖关键 API", need <= set(wo.__all__),
          str(sorted(need - set(wo.__all__))))


def section_b() -> None:
    print("\n[B] plan_rename 草稿")
    lib = _lib("lib_b")
    before = _biz(lib)
    draft = wo.plan_rename(lib, _items(lib), "quality", settings=_settings())
    ref_plan, ref_skip = build_rename_plan(_items(lib))
    check("B1 与 core.renamer.build_rename_plan 等价",
          [(i["src"], i["dst"], i["kind"]) for i in draft["items"]]
          == [(str(o.old_path), str(o.new_path), o.kind) for o in ref_plan]
          and len(draft["skipped"]) == len(ref_skip),
          f"items={len(draft['items'])}")
    st = os.stat(lib / "a.flac")
    first = draft["items"][0]
    check("B2 草稿带磁盘指纹",
          first["src_size"] == st.st_size
          and abs(first["src_mtime"] - st.st_mtime) < 1e-6,
          f"size={first['src_size']} mtime={first['src_mtime']}")
    check("B3 stats 口径",
          draft["stats"] == {"scanned": 2, "total": 3, "skipped": 0},
          str(draft["stats"]))
    check("B4 草稿记录 safe_mode / marks_config",
          draft["safe_mode"] is False and draft["safe_mode_source"] == "registry"
          and draft["marks_config"]["true"] == "_真无损",
          str(draft["marks_config"]))
    check("B5 lrc 跟随音频", any(i["kind"] == "lrc" for i in draft["items"]))

    lib2 = _lib("lib_b2")
    (lib2 / "a_真无损.flac").write_bytes(b"z")
    draft2 = wo.plan_rename(lib2, _items(lib2), "quality", settings=_settings())
    check("B6 目标已存在 → skipped",
          any("目标已存在" in s["why"] for s in draft2["skipped"])
          and draft2["stats"]["skipped"] >= 1, str(draft2["skipped"]))

    lib3 = _lib("lib_b3")
    d3 = wo.plan_rename(lib3, _items(lib3), "title-artist", settings=_settings())
    check("B7 title-artist 策略",
          all("-" in Path(i["dst"]).stem for i in d3["items"])
          and d3["params"]["policy"] == "title-artist",
          str([Path(i["dst"]).name for i in d3["items"]]))
    d4 = wo.plan_rename(lib3, _items(lib3), "artist-title", settings=_settings())
    check("B8 artist-title 策略",
          d4["params"]["policy"] == "artist-title"
          and [Path(i["dst"]).name for i in d4["items"]]
          != [Path(i["dst"]).name for i in d3["items"]],
          str([Path(i["dst"]).name for i in d4["items"]]))

    exc = _expect(wo.plan_rename, lib3, _items(lib3), "nope",
                  settings=_settings())
    check("B9 非法 policy → E_BAD_ARGS",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_BAD_ARGS",
          str(getattr(exc, "code", exc)))

    lib4 = _lib("lib_b4")
    d5 = wo.plan_rename(lib4, _items(lib4), "quality",
                        settings=_settings(marks={"true": "[T]", "fake": "[F]",
                                                  "position": "suffix"}))
    names = [Path(i["dst"]).name for i in d5["items"]]
    check("B10 自定义标记注入生效",
          any("[T]" in n for n in names) and any("[F]" in n for n in names),
          str(names))
    qm.set_config(mark_true="_真无损", mark_fake="_假无损", position="suffix")
    check("B11 标记配置已复位", qm.get_config()["mark_true"] == "_真无损")

    lib5 = _lib("lib_b5")
    items = _items(lib5)
    items.append(_item(lib5 / "a.lrc", status=STATUS_ERROR))
    d6 = wo.plan_rename(lib5, items, "quality", settings=_settings())
    check("B12 非 done 行不进计划", d6["stats"]["scanned"] == 3
          and all("lrc" not in Path(i["src"]).name or i["kind"] == "lrc"
                  for i in d6["items"]),
          str(d6["stats"]))

    check("B13 草稿阶段零写入", _biz(lib) == before
          and not (lib / ".soniccheck").exists())

    exc = _expect(wo.plan_rename, lib5, _items(lib5), "quality",
                  settings=_settings(source="error", error="boom"))
    check("B14 设置不可读 → 拒绝",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "settings_unreadable",
          str(getattr(exc, "details", exc)))
    d7 = wo.plan_rename(lib5, _items(lib5), "quality",
                        settings=_settings(source="error", error="boom"),
                        safe_mode_override="off")
    check("B15 显式 override 放行",
          d7["safe_mode"] is False and d7["safe_mode_source"] == "override")


def section_c() -> None:
    print("\n[C] plan_organize 草稿")
    lib = _lib("lib_c")
    before = _biz(lib)
    tpl = "{artist}/{album}/{track2}{title}"
    draft = wo.plan_organize(lib, _items(lib), tpl, settings=_settings())
    dsts = [str(Path(i["dst"]).relative_to(lib)) for i in draft["items"]]
    check("C1 正常草稿按模板落位",
          draft["kind"] == "organize" and draft["params"]["template"] == tpl
          and any(d.startswith("歌手A") for d in dsts), str(dsts))
    check("C2 草稿零写入", _biz(lib) == before
          and not (lib / ".soniccheck").exists())

    exc = _expect(wo.plan_organize, lib, _items(lib), "{nope}",
                  settings=_settings())
    check("C3 模板非法 → E_BAD_ARGS",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_BAD_ARGS",
          str(getattr(exc, "code", exc)))

    exc = _expect(wo.plan_organize, lib, _items(lib), tpl,
                  settings=_settings(safe=True))
    check("C4 安全模式拒绝（不生成计划）",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "safe_mode_blocks_organize"
          and _biz(lib) == before, str(getattr(exc, "details", exc)))

    lib2 = _lib("lib_c2")
    items = _items(lib2)
    items.append(_item(lib2 / "a.lrc", title="", artist=""))
    draft2 = wo.plan_organize(lib2, items, tpl, settings=_settings())
    check("C5 缺标签 → skipped", draft2["stats"]["skipped"] >= 1,
          str(draft2["skipped"]))


def section_d() -> None:
    print("\n[D] create_plan")
    lib = _lib("lib_d")
    draft = wo.plan_rename(lib, _items(lib), "quality", settings=_settings())
    created = wo.create_plan(lib, draft)
    pid = created["plan_id"]
    check("D1 落盘 + plan_id 格式",
          created["saved"] is True and ps.PLAN_ID_RE.match(str(pid))
          and Path(created["path"]).is_file(), str(pid))
    loaded = ps.load_plan(lib, pid)
    check("D2 记录含 safe_mode / marks_config / stats",
          loaded["safe_mode"] is False and loaded["marks_config"]["fake"]
          and loaded["stats"]["total"] == len(draft["items"]))
    check("D3 摘要与内容一致",
          ps.compute_digest(loaded) == loaded["plan_digest"])
    check("D4 指纹落盘（apply 前校验用）",
          all(i.get("src_size") is not None for i in loaded["items"]))

    lib2 = _lib("lib_d2")
    empty = wo.create_plan(lib2, {"kind": "rename", "items": []})
    check("D5 空计划不落盘",
          empty["plan_id"] is None and empty["saved"] is False
          and not ps.plans_dir(lib2).exists(), str(empty["reason"]))

    exc = _expect(wo.create_plan, lib, draft, ttl_minutes=1)
    check("D6 TTL 越界 → E_BAD_ARGS",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_BAD_ARGS",
          str(getattr(exc, "code", exc)))


def section_e() -> None:
    print("\n[E] fingerprint_ops / verify_plan")
    lib = _lib("lib_e")
    draft = wo.plan_rename(lib, _items(lib), "quality", settings=_settings())
    fps = wo.fingerprint_ops(draft["items"])
    st = os.stat(lib / "a.flac")
    check("E1 fingerprint_ops 取当前指纹",
          fps[0]["path"] == str(lib / "a.flac") and fps[0]["size"] == st.st_size)
    check("E2 无冲突 → 空列表",
          wo.verify_plan({"root": str(lib), "items": draft["items"]}) == [])

    plan = {"root": str(lib), "kind": "rename", "items": [dict(i) for i in draft["items"]]}
    (lib / "a.flac").unlink()
    c = wo.verify_plan(plan)
    check("E3 src_missing", [x["kind"] for x in c] == ["src_missing"]
          and c[0]["path"] == str(lib / "a.flac"), str(c))

    lib2 = _lib("lib_e2")
    d2 = wo.plan_rename(lib2, _items(lib2), "quality", settings=_settings())
    p2 = {"root": str(lib2), "kind": "rename", "items": [dict(i) for i in d2["items"]]}
    (lib2 / "a.flac").write_bytes(b"z" * 150)
    c2 = wo.verify_plan(p2)
    check("E4 src_changed（大小变化）",
          len(c2) == 1 and c2[0]["kind"] == "src_changed"
          and c2[0]["expected"]["size"] == 100
          and c2[0]["actual"]["size"] == 150, str(c2))

    lib3 = _lib("lib_e3")
    d3 = wo.plan_rename(lib3, _items(lib3), "quality", settings=_settings())
    p3 = {"root": str(lib3), "kind": "rename", "items": [dict(i) for i in d3["items"]]}
    f = lib3 / "a.flac"
    os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 1.0))
    c3 = wo.verify_plan(p3)
    check("E5 src_changed（mtime 超容差）",
          len(c3) == 1 and c3[0]["kind"] == "src_changed", str(c3))

    lib4 = _lib("lib_e4")
    d4 = wo.plan_rename(lib4, _items(lib4), "quality", settings=_settings())
    p4 = {"root": str(lib4), "kind": "rename", "items": [dict(i) for i in d4["items"]]}
    f4 = lib4 / "a.flac"
    os.utime(f4, (f4.stat().st_atime, f4.stat().st_mtime + 5e-7))
    check("E6 mtime 在容差内不报冲突", wo.verify_plan(p4) == [])

    lib5 = _lib("lib_e5")
    d5 = wo.plan_rename(lib5, _items(lib5), "quality", settings=_settings())
    p5 = {"root": str(lib5), "kind": "rename", "items": [dict(i) for i in d5["items"]]}
    (lib5 / "a_真无损.flac").write_bytes(b"z")
    c5 = wo.verify_plan(p5)
    check("E7 dst_exists",
          len(c5) == 1 and c5[0]["kind"] == "dst_exists"
          and c5[0]["dst"].endswith("a_真无损.flac"), str(c5))

    lib6 = _lib("lib_e6")
    (lib6 / "blocker").write_bytes(b"f")
    src = lib6 / "a.flac"
    st6 = os.stat(src)
    p6 = {"root": str(lib6), "kind": "rename",
          "items": [{"src": str(src), "dst": str(lib6 / "blocker" / "x.flac"),
                     "kind": "audio", "reason": "",
                     "src_size": st6.st_size, "src_mtime": st6.st_mtime}]}
    c6 = wo.verify_plan(p6)
    check("E8 parent_conflict",
          len(c6) == 1 and c6[0]["kind"] == "parent_conflict", str(c6))

    lib7 = _lib("lib_e7")
    d7 = wo.plan_rename(lib7, _items(lib7), "quality", settings=_settings())
    p7 = {"root": str(lib7), "kind": "rename", "items": [dict(i) for i in d7["items"]]}
    safe_root = wo.safe_output_root(lib7)
    (Path(safe_root) / "a_真无损.flac").parent.mkdir(parents=True, exist_ok=True)
    (Path(safe_root) / "a_真无损.flac").write_bytes(b"z")
    c7 = wo.verify_plan(p7, safe_mode=True, safe_root=safe_root)
    c7b = wo.verify_plan(p7, safe_mode=False)
    check("E9 安全模式按映射后目标判定",
          len(c7) == 1 and c7[0]["kind"] == "dst_exists"
          and c7[0]["dst"].startswith(safe_root) and c7b == [], str(c7))

    lib8 = _lib("lib_e8")
    d8 = wo.plan_rename(lib8, _items(lib8), "quality", settings=_settings())
    items8 = [dict(i) for i in d8["items"]]
    items8[0]["src_size"] = None
    items8[0]["src_mtime"] = None
    c8 = wo.verify_plan({"root": str(lib8), "items": items8})
    check("E10 缺指纹按冲突处理",
          c8 and c8[0]["kind"] == "src_changed" and "note" in c8[0], str(c8[:1]))


def section_f() -> None:
    print("\n[F] apply_plan 记账口径")
    lib = _lib("lib_f")
    draft = wo.plan_rename(lib, _items(lib), "quality", settings=_settings())
    rec = ps.build_record(root=str(lib), kind="rename",
                          params=draft["params"], items=draft["items"],
                          safe_mode=False, marks_config=draft["marks_config"])
    db = LibraryDB(str(lib)).open()
    try:
        res = wo.apply_plan(db, rec, safe_mode=False)
        check("F1 rename 记账口径",
              res["journal_action"] == "rename" and res["reversible"] is True
              and res["applied"] == 3 and res["failed"] == 0
              and res["total"] == 3, str({k: res[k] for k in
                                          ("journal_action", "applied", "failed")}))
        check("F2 文件已改名 + lrc 跟随",
              (lib / "a_真无损.flac").is_file()
              and (lib / "a_真无损.lrc").is_file()
              and (lib / "sub" / "b_假无损.flac").is_file()
              and not (lib / "a.flac").exists())
        check("F3 journal 条数与结果一致",
              len(db.journal_of_batch(res["batch_id"])) == 3)
        check("F4 披露整库备份", res["db_backup"] is True
              and (lib / ".soniccheck" / "library.db.bak").is_file())
        check("F5 计划记录未被改写",
              all(i["dst"].endswith(("a_真无损.flac", "a_真无损.lrc",
                                     "b_假无损.flac"))
                  for i in rec["items"]))
        check("F6 undo_hint 指向批次",
              res["undo_hint"].startswith("undo ") and "--confirm" in res["undo_hint"])
    finally:
        db.close()

    lib2 = _lib("lib_f2")
    before2 = _biz(lib2)
    draft2 = wo.plan_rename(lib2, _items(lib2), "quality",
                            settings=_settings(safe=True))
    rec2 = ps.build_record(root=str(lib2), kind="rename",
                           params=draft2["params"], items=draft2["items"],
                           safe_mode=True)
    db2 = LibraryDB(str(lib2)).open()
    try:
        safe_root = wo.safe_output_root(lib2)
        res2 = wo.apply_plan(db2, rec2, safe_mode=True, safe_root=safe_root)
        check("F7 安全模式记账 ACTION_COPY + 不可逆",
              res2["journal_action"] == "copy" and res2["reversible"] is False
              and res2["safe_mode"] is True and res2["safe_root"] == safe_root)
        check("F8 原文件未动 + 副本已生成",
              _biz(lib2) == before2
              and (Path(safe_root) / "a_真无损.flac").is_file()
              and (Path(safe_root) / "sub" / "b_假无损.flac").is_file())
        check("F9 安全模式 undo_hint 提示人工处理",
              "人工处理" in res2["undo_hint"])
        check("F10 安全模式不改写计划 items",
              all(not i["dst"].startswith(safe_root) for i in rec2["items"]))
    finally:
        db2.close()

    lib3 = _lib("lib_f3")
    tpl = "{artist}/{album}/{track2}{title}"
    draft3 = wo.plan_organize(lib3, _items(lib3), tpl, settings=_settings())
    rec3 = ps.build_record(root=str(lib3), kind="organize",
                           params=draft3["params"], items=draft3["items"])
    db3 = LibraryDB(str(lib3)).open()
    try:
        res3 = wo.apply_plan(db3, rec3, safe_mode=False)
        check("F11 organize 记账口径",
              res3["journal_action"] == "organize" and res3["applied"] == 3
              and (lib3 / "歌手A" / "专辑A").is_dir(), str(res3["applied"]))
    finally:
        db3.close()

    lib4 = _lib("lib_f4")
    draft4 = wo.plan_rename(lib4, _items(lib4), "quality", settings=_settings())
    (lib4 / "a_真无损.flac").write_bytes(b"z")
    rec4 = ps.build_record(root=str(lib4), kind="rename",
                           params=draft4["params"], items=draft4["items"])
    db4 = LibraryDB(str(lib4)).open()
    try:
        res4 = wo.apply_plan(db4, rec4, safe_mode=False)
        check("F12 单条失败不中断",
              res4["applied"] == 2 and res4["failed"] == 1
              and len(res4["failed_items"]) == 1
              and res4["failed_items"][0]["src"].endswith("a.flac"),
              str(res4["failed_items"]))
        check("F13 失败条仍记账",
              len(db4.journal_of_batch(res4["batch_id"])) == 3)
    finally:
        db4.close()

    lib5 = _lib("lib_f5")
    db5 = LibraryDB(str(lib5)).open()
    try:
        exc = _expect(wo.apply_plan, db5,
                      {"kind": "rename", "root": str(lib5), "items": []})
        check("F14 空计划 → E_PLAN_INVALID",
              isinstance(exc, wo.WriteOpError) and exc.code == "E_PLAN_INVALID",
              str(getattr(exc, "code", exc)))
        exc = _expect(wo.apply_plan, db5,
                      {"kind": "bogus", "root": str(lib5),
                       "items": [{"src": "a", "dst": "b", "kind": "audio"}]})
        check("F15 未知 kind → E_PLAN_INVALID",
              isinstance(exc, wo.WriteOpError) and exc.code == "E_PLAN_INVALID",
              str(getattr(exc, "code", exc)))
        exc = _expect(wo.apply_plan, db5,
                      {"kind": "organize", "root": str(lib5),
                       "items": [{"src": "a", "dst": "b", "kind": "audio"}]},
                      safe_mode=True)
        check("F16 安全模式 + organize → 拒绝",
              isinstance(exc, wo.WriteOpError)
              and exc.details.get("reason") == "safe_mode_blocks_organize",
              str(getattr(exc, "details", exc)))
    finally:
        db5.close()


def section_g() -> None:
    print("\n[G] run_apply 零写入门禁")
    lib = _lib("lib_g")
    before = _biz(lib)
    _, pid = _plan_of(lib)
    exc = _expect(wo.run_apply, lib, pid, confirm=False, settings=_settings())
    check("G1 缺 --confirm → E_CONFIRM_REQUIRED",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_CONFIRM_REQUIRED"
          and _biz(lib) == before, str(getattr(exc, "code", exc)))
    exc = _expect(wo.run_apply, lib, pid, confirm=True, expect_digest="deadbeef",
                  settings=_settings())
    check("G2 digest 不符 → E_CONFIRM_MISMATCH",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_CONFIRM_MISMATCH"
          and _biz(lib) == before, str(getattr(exc, "code", exc)))
    exc = _expect(wo.run_apply, lib, pid, confirm=True,
                  settings=_settings(source="error", error="boom"))
    check("G3 设置不可读 → 拒绝且零写入",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "settings_unreadable"
          and _biz(lib) == before, str(getattr(exc, "details", exc)))

    digest = ps.load_plan(lib, pid)["plan_digest"]
    res = wo.run_apply(lib, pid, confirm=True, expect_digest=digest,
                       settings=_settings())
    check("G4 digest 相符 → 执行成功",
          res["applied"] == 3 and res["failed"] == 0
          and res["plan_state"] == "applied", str(res["applied"]))
    rec = ps.load_plan(lib, pid)
    check("G5 计划回写 batch_id",
          rec["state"] == "applied" and rec["batch_id"] == res["batch_id"])
    exc = _expect(wo.run_apply, lib, pid, confirm=True, settings=_settings())
    check("G6 二次执行 → E_STATE_CONFLICT",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("plan_state") == "applied",
          str(getattr(exc, "details", exc)))

    lib2 = _lib("lib_g2")
    before2 = _biz(lib2)
    _, pid2 = _plan_of(lib2)
    (lib2 / "a.flac").write_bytes(b"z" * 150)
    snap = _biz(lib2)
    exc = _expect(wo.run_apply, lib2, pid2, confirm=True, settings=_settings())
    check("G7 冲突 → 整批拒绝 + 分类 + hint",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("counts") == {"src_changed": 1}
          and exc.details.get("truncated") is False
          and "重新运行 plan" in str(exc.details.get("hint")),
          str(getattr(exc, "details", {}).get("counts")))
    check("G8 冲突时业务文件零写入", _biz(lib2) == snap)
    check("G9 冲突时未开状态库",
          not (lib2 / ".soniccheck" / "library.db").exists())
    check("G10 计划置 conflict", ps.load_plan(lib2, pid2)["state"] == "conflict")
    _ = before2

    lib3 = _lib("lib_g3")
    before3 = _biz(lib3)
    _, pid3 = _plan_of(lib3)
    with library_write_lock(lib3, command="other"):
        exc = _expect(wo.run_apply, lib3, pid3, confirm=True,
                      settings=_settings())
    check("G11 锁被占用 → E_LIB_LOCKED（可重试）",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_LIB_LOCKED"
          and exc.retryable is True and _biz(lib3) == before3,
          str(getattr(exc, "code", exc)))

    lib4 = _lib("lib_g4")
    exc = _expect(wo.run_apply, lib4, "pln_20260101000000_deadbeef",
                  confirm=True, settings=_settings())
    check("G12 计划不存在 → E_PLAN_NOT_FOUND",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_PLAN_NOT_FOUND",
          str(getattr(exc, "code", exc)))
    exc = _expect(wo.run_apply, lib4, "not-a-plan", confirm=True,
                  settings=_settings())
    check("G13 plan_id 格式非法 → E_PLAN_INVALID",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_PLAN_INVALID",
          str(getattr(exc, "code", exc)))

    lib5 = _lib("lib_g5")
    _, pid5 = _plan_of(lib5)
    ps.mark_cancelled(lib5, pid5)
    exc = _expect(wo.run_apply, lib5, pid5, confirm=True, settings=_settings())
    check("G14 已取消 → E_PLAN_CANCELLED",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_PLAN_CANCELLED",
          str(getattr(exc, "code", exc)))

    lib6 = _lib("lib_g6")
    d6 = wo.plan_rename(lib6, _items(lib6), "quality", settings=_settings())
    rec6 = ps.build_record(root=str(lib6), kind="rename", params=d6["params"],
                           items=d6["items"], ttl_minutes=5,
                           created_at=datetime.now().astimezone()
                           - timedelta(minutes=10))
    ps.save_plan(lib6, rec6)
    exc = _expect(wo.run_apply, lib6, rec6["plan_id"], confirm=True,
                  settings=_settings())
    check("G15 过期 → E_PLAN_EXPIRED",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_PLAN_EXPIRED",
          str(getattr(exc, "code", exc)))

    lib7 = _lib("lib_g7")
    _, pid7 = _plan_of(lib7)
    ps.plan_path(lib7, pid7).write_text("{", encoding="utf-8")
    exc = _expect(wo.run_apply, lib7, pid7, confirm=True, settings=_settings())
    check("G16 计划文件损坏 → E_PLAN_INVALID",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_PLAN_INVALID",
          str(getattr(exc, "code", exc)))

    lib8 = _lib("lib_g8")
    tpl = "{artist}/{album}/{track2}{title}"
    d8 = wo.plan_organize(lib8, _items(lib8), tpl, settings=_settings())
    pid8 = wo.create_plan(lib8, d8)["plan_id"]
    before8 = _biz(lib8)
    exc = _expect(wo.run_apply, lib8, pid8, confirm=True,
                  settings=_settings(safe=True))
    check("G17 安全模式下执行 organize 计划 → 拒绝",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "safe_mode_blocks_organize"
          and _biz(lib8) == before8, str(getattr(exc, "details", exc)))

    lib9 = _lib("lib_g9")
    _, pid9 = _plan_of(lib9, safe=False)
    res9 = wo.run_apply(lib9, pid9, confirm=True, settings=_settings(safe=True))
    check("G18 计划与执行安全模式不一致 → 仍按执行口径 + notes 披露",
          res9["safe_mode"] is True and res9["journal_action"] == "copy"
          and any("safe_mode" in n for n in res9["notes"]),
          str(res9["notes"]))


def section_h() -> None:
    print("\n[H] undo")
    lib = _lib("lib_h")
    _, pid = _plan_of(lib)
    res = wo.run_apply(lib, pid, confirm=True, settings=_settings())
    bid = res["batch_id"]
    snap = _biz(lib)

    prev = wo.run_undo(lib, bid, dry_run=True, settings=_settings())
    check("H1 预览列出将撤销条目",
          prev["total"] == 3 and prev["dry_run"] is True
          and all("src" in x or "target" in x for x in prev["will_undo"]),
          str(prev["total"]))
    check("H2 预览零写入（业务文件不变）", _biz(lib) == snap)

    und = wo.run_undo(lib, bid, settings=_settings())
    check("H3 执行撤销成功",
          und["ok"] == 3 and und["failed"] == 0 and und["undo_batch_id"] > 0,
          str(und))
    check("H4 文件已恢复原名",
          (lib / "a.flac").is_file() and (lib / "a.lrc").is_file()
          and (lib / "sub" / "b.flac").is_file())

    again = wo.run_undo(lib, bid, settings=_settings())
    check("H5 已撤销条目再撤销 → 全部跳过",
          again["ok"] == 0 and again["failed"] == 0
          and len(again["skipped"]) == 3
          and all("已撤销" in s["reason"] for s in again["skipped"]),
          str(again["skipped"][:1]))
    prev_again = wo.run_undo(lib, bid, dry_run=True, settings=_settings())
    check("H5b 预览同样披露跳过原因",
          prev_again["total"] == 0 and len(prev_again["skipped"]) == 3,
          str(prev_again["skipped"][:1]))

    exc = _expect(wo.run_undo, lib, 9999, settings=_settings())
    check("H6 批次不存在 → E_BATCH_NOT_FOUND",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_BATCH_NOT_FOUND",
          str(getattr(exc, "code", exc)))
    exc = _expect(wo.run_undo, lib, 9999, dry_run=True, settings=_settings())
    check("H7 预览批次不存在同样拒绝",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_BATCH_NOT_FOUND",
          str(getattr(exc, "code", exc)))

    lib2 = _lib("lib_h2")
    _, pid2 = _plan_of(lib2)
    res2 = wo.run_apply(lib2, pid2, confirm=True, settings=_settings())
    snap2 = _biz(lib2)
    exc = _expect(wo.run_undo, lib2, res2["batch_id"],
                  settings=_settings(safe=True))
    check("H8 安全模式拒绝执行撤销",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "safe_mode_blocks_undo"
          and _biz(lib2) == snap2, str(getattr(exc, "details", exc)))
    ok = wo.run_undo(lib2, res2["batch_id"], settings=_settings(safe=True),
                     safe_mode_override="off")
    check("H9 --safe-mode off 放行撤销", ok["ok"] == 3, str(ok["ok"]))

    lib3 = _lib("lib_h3")
    _, pid3 = _plan_of(lib3)
    res3 = wo.run_apply(lib3, pid3, confirm=True, settings=_settings())
    db3 = LibraryDB(str(lib3)).open()
    try:
        rows = db3.journal_of_batch(res3["batch_id"])
        jid = int(rows[0]["id"])
    finally:
        db3.close()
    one = wo.run_undo(lib3, res3["batch_id"], entry_ids=[("journal", jid)],
                      settings=_settings())
    check("H10 条目级撤销只撤一条",
          one["ok"] == 1 and one["failed"] == 0, str(one))

    lib4 = _lib("lib_h4")
    _, pid4 = _plan_of(lib4)
    res4 = wo.run_apply(lib4, pid4, confirm=True, settings=_settings())
    holder = LibraryDB(str(lib4)).open()
    try:
        holder.begin_batch("probe")
        holder.append_journal(0, "rename", "x", "y")
        wal = (lib4 / ".soniccheck" / "library.db-wal")
        wal_size = wal.stat().st_size if wal.is_file() else 0
        prev4 = wo.run_undo(lib4, res4["batch_id"], dry_run=True,
                            settings=_settings())
        check("H11 有未 checkpoint WAL 时只读预览可用",
              wal_size > 0 and prev4["total"] == 3,
              f"wal={wal_size} total={prev4['total']}")
    finally:
        holder.close()

    lib5 = _lib("lib_h5")
    _, pid5 = _plan_of(lib5)
    res5 = wo.run_apply(lib5, pid5, confirm=True, settings=_settings())
    snap5 = _biz(lib5)
    with library_write_lock(lib5, command="other"):
        exc = _expect(wo.run_undo, lib5, res5["batch_id"], settings=_settings())
    check("H12 锁被占用 → E_LIB_LOCKED",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_LIB_LOCKED"
          and exc.retryable is True and _biz(lib5) == snap5,
          str(getattr(exc, "code", exc)))

    lib6 = _lib("lib_h6")
    exc = _expect(wo.run_undo, lib6, 1, dry_run=True, settings=_settings())
    check("H13 无状态库 → E_BATCH_NOT_FOUND",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_BATCH_NOT_FOUND",
          str(getattr(exc, "code", exc)))


def section_i() -> None:
    print("\n[I] safe_output_root / safe_map")
    lib = Path(_TMP) / "lib_i"
    lib.mkdir(parents=True, exist_ok=True)
    check("I1 安全输出目录口径",
          wo.safe_output_root(lib) == str(lib.parent / "lib_i_安全输出"),
          wo.safe_output_root(lib))
    check("I2 保留相对子目录",
          wo.safe_map(str(lib / "sub" / "b.flac"), lib)
          == str(lib.parent / "lib_i_安全输出" / "sub" / "b.flac"))
    check("I3 越出根退回文件名",
          wo.safe_map("D:/other/x.flac", lib)
          == str(lib.parent / "lib_i_安全输出" / "x.flac"))
    check("I4 显式 safe_root 优先",
          wo.safe_map(str(lib / "a.flac"), lib, "D:/out")
          == str(Path("D:/out") / "a.flac"))


class _SpyDB:
    """记录 begin_batch / end_batch 入参的薄代理（其余属性透传给真库）。"""

    def __init__(self, inner):
        self._inner = inner
        self.begin_args = None
        self.end_args = None

    def begin_batch(self, kind, summary="", backup=True):
        self.begin_args = (kind, summary)
        return self._inner.begin_batch(kind, summary, backup)

    def end_batch(self, batch_id, summary=""):
        self.end_args = (int(batch_id), summary)
        return self._inner.end_batch(batch_id, summary)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def section_j() -> None:
    print("\n[J] Step 5 GUI 复用扩展（可选参数，默认与 CLI 一致）")
    lib = _lib("lib_j")
    draft = wo.plan_rename(lib, _items(lib), "quality", settings=_settings())
    rec = ps.build_record(root=str(lib), kind="rename",
                          params=draft["params"], items=draft["items"],
                          safe_mode=False, marks_config=draft["marks_config"])
    db = LibraryDB(str(lib)).open()
    try:
        res = wo.apply_plan(db, rec, safe_mode=False)
        batch = db.get_batch(res["batch_id"]) or {}
        check("J1 默认参数不返回 results（CLI 口径不变）",
              "results" not in res and res["journal_action"] == "rename"
              and res["applied"] == 3 and res["failed"] == 0,
              str(sorted(res)))
        check("J2 默认批次文案保持 CLI 口径",
              str(batch.get("summary") or "") == "CLI rename：成功 3，失败 0",
              str(batch.get("summary")))
    finally:
        db.close()

    lib2 = _lib("lib_j2")
    ops, _skip = build_rename_plan(_items(lib2))
    items = wo.ops_to_items(ops)
    check("J3 ops_to_items 与草稿 items 同口径",
          [(i["src"], i["dst"], i["kind"]) for i in items]
          == [(str(o.old_path), str(o.new_path), o.kind) for o in ops]
          and all({"src", "dst", "kind", "reason", "src_size", "src_mtime"}
                  <= set(i) for i in items),
          str(len(items)))
    real2 = LibraryDB(str(lib2)).open()
    spy = _SpyDB(real2)
    try:
        res2 = wo.apply_plan(
            spy, {"kind": "rename", "root": str(lib2), "items": items},
            safe_mode=False, journal_action="tag_rename", begin_note="",
            end_summary=lambda ok, fail: f"标签改名：成功 {ok} 个，失败 {fail} 个",
            with_results=True)
        check("J4 journal_action 显式覆盖 + begin_note 空",
              res2["journal_action"] == "tag_rename"
              and spy.begin_args == ("tag_rename", "")
              and spy.end_args[1] == "标签改名：成功 3 个，失败 0 个",
              f"begin={spy.begin_args} end={spy.end_args}")
        rows = res2.get("results") or []
        check("J5 with_results 逐条结果",
              len(rows) == 3
              and all(set(r) == {"src", "dst", "kind", "ok", "error"}
                      for r in rows)
              and all(r["ok"] and not r["error"] for r in rows),
              str(rows[:1]))
        on_disk = sorted(p.name for p in lib2.rglob("*")
                         if p.is_file() and ".soniccheck" not in p.parts)
        check("J6 results.dst 为实际落点",
              sorted(Path(r["dst"]).name for r in rows) == on_disk,
              f"{[Path(r['dst']).name for r in rows]} vs {on_disk}")
    finally:
        real2.close()

    lib3 = _lib("lib_j3")
    before3 = _biz(lib3)
    ops3, _skip3 = build_rename_plan(_items(lib3))
    db3 = LibraryDB(str(lib3)).open()
    try:
        safe_root = wo.safe_output_root(lib3)
        res3 = wo.apply_plan(db3, {"kind": "rename", "root": str(lib3),
                                   "items": wo.ops_to_items(ops3)},
                             safe_mode=True, safe_root=safe_root,
                             journal_action="tag_rename", with_results=True)
        check("J7 安全模式仍强制 copy（忽略 journal_action）",
              res3["journal_action"] == "copy"
              and res3["reversible"] is False
              and all(str(safe_root) in r["dst"] for r in res3["results"]),
              str(res3["journal_action"]))
        check("J8 安全模式源文件零改动",
              _biz(lib3) == before3, str(_biz(lib3)))
    finally:
        db3.close()


def section_k() -> None:
    print("\n[K] v3.2.1 BL-005：plan dedupe / plan tag-write")
    import copy
    import subprocess

    from core.deduper import CLEAR_DIR_NAME, DupGroup, load_restore_map
    from core.journal import ACTION_MOVE, ACTION_TAG_WRITE, execute_undo

    check("K1 ALLOWED_KINDS 含 dedupe / tag-write",
          ps.ALLOWED_KINDS == ("rename", "organize", "dedupe", "tag-write"),
          str(ps.ALLOWED_KINDS))

    # ---------------- dedupe ----------------
    lib = _lib("lib_k1", {"x.flac": b"x" * 100, "x(1).flac": b"x" * 100,
                          "y.flac": b"y" * 50})
    a = _item(lib / "x.flac", title="歌", artist="歌手")
    b = _item(lib / "x(1).flac", title="歌", artist="歌手")
    grp = DupGroup(label="歌 - 歌手", items=[a, b])
    before = _biz(lib)
    draft = wo.plan_dedupe(lib, [grp], settings=_settings())
    it0 = draft["items"][0] if draft["items"] else {}
    check("K2 plan_dedupe 草稿：只清非保留项 + 目标在 _待清除/",
          draft["kind"] == "dedupe" and len(draft["items"]) == 1
          and it0.get("src") == str(b.filepath)
          and CLEAR_DIR_NAME in str(it0.get("dst"))
          and draft["params"] == {"keep_strategy": "score"}, str(it0))
    check("K3 plan_dedupe reason 带组名与保留文件名",
          "保留" in str(it0.get("reason")) and "x.flac" in str(it0.get("reason")),
          str(it0.get("reason")))
    check("K4 plan_dedupe 零写入", _biz(lib) == before, str(_biz(lib)))
    exc = _expect(wo.plan_dedupe, lib, [grp], settings=_settings(safe=True))
    check("K5 安全模式拒绝生成 dedupe 计划",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "safe_mode_blocks_dedupe",
          str(getattr(exc, "details", exc)))

    created = wo.create_plan(lib, draft)
    rec = created["record"]
    db = LibraryDB(str(lib)).open()
    try:
        res = wo.apply_plan(db, rec, safe_mode=False, with_results=True)
        check("K6 apply dedupe：移入 _待清除/ + 记账 move",
              res["journal_action"] == ACTION_MOVE and res["applied"] == 1
              and res["failed"] == 0 and res["reversible"] is True
              and (lib / CLEAR_DIR_NAME / "x(1).flac").is_file()
              and not (lib / "x(1).flac").exists(), str(res))
        b0 = db.list_batches(10)[0]
        check("K6b dedupe 批次 kind=dedupe（与 journal 动作 move 解耦）",
              b0["kind"] == "dedupe", str(b0["kind"]))
        rmap = load_restore_map(str(lib / CLEAR_DIR_NAME))
        check("K7 还原清单写入 new→old",
              rmap == {str(lib / CLEAR_DIR_NAME / "x(1).flac"): str(b.filepath)},
              str(rmap))
        undo_batch = db.begin_batch("undo", "K8 撤销")
        ok, fail, skipped = execute_undo(db, res["batch_id"], undo_batch)
        db.end_batch(undo_batch, "K8 撤销")
        check("K8 journal 撤销把文件移回原位",
              ok == 1 and fail == 0 and (lib / "x(1).flac").is_file()
              and not (lib / CLEAR_DIR_NAME / "x(1).flac").exists(),
              f"ok={ok} fail={fail} skipped={skipped}")
    finally:
        db.close()

    # run_apply 端到端（dedupe）
    lib3 = _lib("lib_k3", {"p.flac": b"p" * 100, "p(1).flac": b"p" * 100})
    g3 = DupGroup(label="P", items=[_item(lib3 / "p.flac"),
                                    _item(lib3 / "p(1).flac")])
    created3 = wo.create_plan(lib3, wo.plan_dedupe(lib3, [g3],
                                                  settings=_settings()))
    exc = _expect(wo.run_apply, lib3, created3["plan_id"], settings=_settings())
    check("K9 run_apply 缺 --confirm → E_CONFIRM_REQUIRED",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_CONFIRM_REQUIRED",
          str(getattr(exc, "code", exc)))
    exc = _expect(wo.run_apply, lib3, created3["plan_id"], confirm=True,
                  settings=_settings(safe=True))
    check("K10 run_apply 安全模式拒绝 dedupe",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "safe_mode_blocks_dedupe",
          str(getattr(exc, "details", exc)))
    res3 = wo.run_apply(lib3, created3["plan_id"], confirm=True,
                        settings=_settings())
    check("K11 run_apply dedupe 端到端",
          res3["applied"] == 1 and res3["failed"] == 0
          and (lib3 / CLEAR_DIR_NAME / "p(1).flac").is_file()
          and res3["plan_state"] == ps.STATE_APPLIED, str(res3))
    db3 = LibraryDB(str(lib3)).open()
    try:
        b3 = db3.list_batches(10)[0]
        check("K11b run_apply dedupe 批次 kind=dedupe",
              b3["kind"] == "dedupe", str(b3["kind"]))
    finally:
        db3.close()

    # Step 5 服务层增量：batch_kind 显式覆盖 + 手组草稿补 root
    lib4 = _lib("lib_k4", {"s.flac": b"s" * 100, "s(1).flac": b"s" * 100})
    g4 = DupGroup(label="S", items=[_item(lib4 / "s.flac"),
                                    _item(lib4 / "s(1).flac")])
    d4 = wo.plan_dedupe(lib4, [g4], settings=_settings())
    check("K11c plan_dedupe 草稿不含 root（由 create_plan / 调用方注入）",
          "root" not in d4, str(sorted(d4)))
    d4["root"] = str(lib4)
    db4 = LibraryDB(str(lib4)).open()
    try:
        res4 = wo.apply_plan(db4, d4, safe_mode=False,
                             journal_action=ACTION_MOVE,
                             batch_kind="quarantine", begin_note="",
                             end_summary="移入隔离区 1 个，失败 0 个",
                             with_results=True)
        b4 = db4.list_batches(10)[0]
        rows4 = db4.journal_of_batch(b4["id"])
        check("K11d batch_kind 覆盖 + begin_note/end_summary 透传",
              b4["kind"] == "quarantine"
              and b4["summary"] == "移入隔离区 1 个，失败 0 个"
              and res4["journal_action"] == ACTION_MOVE
              and len(rows4) == 1 and rows4[0]["action"] == ACTION_MOVE
              and res4["results"][0].get("ok") is True
              and res4["results"][0].get("dst", "").endswith("s(1).flac"),
              f"{b4['kind']} / {b4['summary']} / {res4['results']}")
        rmap4 = load_restore_map(str(lib4 / CLEAR_DIR_NAME))
        check("K11e 草稿补 root 后还原清单写对位置（空 root 会静默丢失）",
              rmap4 == {str(lib4 / CLEAR_DIR_NAME / "s(1).flac"):
                        str(lib4 / "s(1).flac")}, str(rmap4))
        # v3.2.2：撤销隔离区批次（kind=quarantine，同样移入 _待清除/）也清 restore_map
        u4 = wo.undo_batch(db4, b4["id"])
        check("K11f undo 隔离区批次：还原清单同步清空删除 + 文件回原位",
              u4["ok"] == 1 and u4["failed"] == 0
              and (lib4 / "s(1).flac").is_file()
              and not (lib4 / CLEAR_DIR_NAME / ".restore_map.json").exists(),
              f"{u4} / manifest={(lib4 / CLEAR_DIR_NAME / '.restore_map.json').exists()}")
    finally:
        db4.close()

    # v3.2.2：dedupe 条目级 / 整批 undo 的 restore_map 清理
    lib5 = _lib("lib_k5", {"x.flac": b"x" * 100, "x(1).flac": b"x" * 100,
                           "y.flac": b"y" * 50, "y(1).flac": b"y" * 50})
    g5x = DupGroup(label="X", items=[_item(lib5 / "x.flac", title="x"),
                                     _item(lib5 / "x(1).flac", title="x")])
    g5y = DupGroup(label="Y", items=[_item(lib5 / "y.flac", title="y"),
                                     _item(lib5 / "y(1).flac", title="y")])
    d5 = wo.plan_dedupe(lib5, [g5x, g5y], settings=_settings())
    c5 = wo.create_plan(lib5, d5)
    db5 = LibraryDB(str(lib5)).open()
    try:
        r5 = wo.apply_plan(db5, c5["record"], safe_mode=False, with_results=True)
        rows5 = [(e["id"], e["dst"]) for e in
                 db5.journal_of_batch(r5["batch_id"]) if e["ok"]]
        rmap5 = load_restore_map(str(lib5 / CLEAR_DIR_NAME))
        u5 = wo.undo_batch(db5, r5["batch_id"],
                           entry_ids=[("journal", rows5[0][0])])
        rmap5b = load_restore_map(str(lib5 / CLEAR_DIR_NAME))
        check("K11g undo dedupe 条目级：只清本次撤销条目的 mapping，其余保留",
              len(rows5) == 2 and u5["ok"] == 1 and len(rmap5) == 2
              and rows5[0][1] not in rmap5b and rows5[1][1] in rmap5b
              and len(rmap5b) == 1,
              f"rows={rows5} undo={u5} map={rmap5b}")
        u5b = wo.undo_batch(db5, r5["batch_id"])
        check("K11h undo dedupe 整批：全部撤销后删除 .restore_map.json",
              u5b["ok"] == 1 and u5b["failed"] == 0
              and (lib5 / "x(1).flac").is_file()
              and (lib5 / "y(1).flac").is_file()
              and not (lib5 / CLEAR_DIR_NAME / ".restore_map.json").exists(),
              f"{u5b} / manifest={(lib5 / CLEAR_DIR_NAME / '.restore_map.json').exists()}")
    finally:
        db5.close()

    # ---------------- tag-write ----------------
    from core.ffmpeg_locator import find_ffmpeg
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("  - 未找到 ffmpeg，跳过 tag-write 断言")
        return
    lib2 = Path(_TMP) / "lib_k2"
    lib2.mkdir(parents=True, exist_ok=True)
    song = lib2 / "song.flac"
    r = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "anoisesrc=color=pink:duration=1.2:sample_rate=44100:"
               "amplitude=0.2",
         "-c:a", "flac", str(song)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not song.is_file():
        print(f"  - 生成样本失败，跳过 tag-write 断言：{r.stderr[:120]}")
        return

    edits = [{"filepath": str(song), "title": "晴天", "artist": "周杰伦",
              "album": "叶惠美", "track": "3", "year": "2003", "cover": ""}]
    before2 = _biz(lib2)
    draft2 = wo.plan_tag_write(lib2, edits, settings=_settings())
    it = draft2["items"][0] if draft2["items"] else {}
    check("K12 plan_tag_write 草稿：dst == src + params.edits + fingerprints",
          draft2["kind"] == "tag-write" and len(draft2["items"]) == 1
          and it.get("dst") == it.get("src") == str(song)
          and draft2["params"]["edits"][str(song)]["title"] == "晴天"
          and len(draft2["fingerprints"][str(song)]) == 64, str(it))
    check("K13 plan_tag_write 零写入", _biz(lib2) == before2, str(_biz(lib2)))
    exc = _expect(wo.plan_tag_write, lib2, edits, settings=_settings(safe=True))
    check("K14 安全模式拒绝生成 tag-write 计划",
          isinstance(exc, wo.WriteOpError) and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("reason") == "safe_mode_blocks_tag_write",
          str(getattr(exc, "details", exc)))

    created2 = wo.create_plan(lib2, draft2)
    rec2 = created2["record"]
    check("K15 计划落盘：fingerprints 顶层键存在",
          isinstance(rec2.get("fingerprints"), dict)
          and rec2["fingerprints"].get(str(song))
          == draft2["fingerprints"][str(song)],
          str(sorted(k for k in rec2 if k == "fingerprints")))
    rec2b = copy.deepcopy(rec2)
    rec2b["params"]["edits"][str(song)]["title"] = "别的歌"
    check("K16 编辑字段参与 plan_digest（改标签值 → 摘要变化）",
          ps.compute_digest(rec2) != ps.compute_digest(rec2b),
          ps.compute_digest(rec2)[:12])
    check("K17 verify_plan tag-write 无冲突（不判 dst_exists）",
          wo.verify_plan(rec2) == [], str(wo.verify_plan(rec2)))

    db2 = LibraryDB(str(lib2)).open()
    try:
        res2 = wo.apply_plan(db2, rec2, safe_mode=False, with_results=True)
        check("K18 apply tag-write：写回成功 + 记账 tag_write",
              res2["journal_action"] == ACTION_TAG_WRITE
              and res2["applied"] == 1 and res2["failed"] == 0
              and res2["reversible"] is True,
              str({k: res2[k] for k in
                   ("journal_action", "applied", "failed")}))
        r0 = (res2.get("results") or [{}])[0]
        check("K18b with_results 行带 backup（= 批次备份目录下文件）",
              r0.get("ok") is True and r0.get("backup")
              and Path(r0["backup"]).is_file()
              and f"batch_{res2['batch_id']}" in str(r0["backup"])
              and r0.get("src") == str(song), str(r0))
        from core.tag_writer import read_tags
        tags = read_tags(str(song))
        check("K19 标签已写入文件",
              tags.get("title") == "晴天" and tags.get("artist") == "周杰伦",
              str(tags))
        rows = db2.conn.execute(
            "SELECT action, src, dst, reason, reversible FROM journal"
            " WHERE batch_id=?", (res2["batch_id"],)).fetchall()
        check("K20 journal：src=原文件 / dst=备份 / reason 带 post_sha256",
              len(rows) == 1 and rows[0][0] == ACTION_TAG_WRITE
              and rows[0][1] == str(song) and rows[0][2]
              and "post_sha256=" in (rows[0][3] or "") and rows[0][4] == 1,
              str([tuple(x) for x in rows]))
        undo_batch = db2.begin_batch("undo", "K21 撤销")
        ok, fail, skipped = execute_undo(db2, res2["batch_id"], undo_batch)
        db2.end_batch(undo_batch, "K21 撤销")
        tags2 = read_tags(str(song))
        check("K21 撤销从备份恢复原标签",
              ok == 1 and fail == 0 and not tags2.get("title"),
              f"ok={ok} fail={fail} skipped={skipped} tags={tags2}")
    finally:
        db2.close()

    # 指纹校验（fail-closed）
    created4 = wo.create_plan(
        lib2, wo.plan_tag_write(lib2, edits, settings=_settings()))
    rec4 = created4["record"]
    with open(song, "ab") as fh:
        fh.write(b"\x00")
    c = wo.verify_plan(rec4)
    check("K22 计划生成后内容被改 → src_changed（按 sha256）",
          [x["kind"] for x in c] == ["src_changed"]
          and "sha256" in (c[0].get("expected") or {}), str(c))
    rec5 = dict(rec4)
    rec5["fingerprints"] = {}
    c5 = wo.verify_plan(rec5)
    check("K23 缺指纹 → 按冲突处理（fail-closed）",
          [x["kind"] for x in c5] == ["src_changed"] and "note" in c5[0],
          str(c5))


def main() -> int:
    global _TMP
    _TMP = tempfile.mkdtemp(prefix="sc_write_ops_")
    os.environ["SONICCHECK_CONFIG_DIR"] = _TMP
    try:
        section_a()
        section_b()
        section_c()
        section_d()
        section_e()
        section_f()
        section_g()
        section_h()
        section_i()
        section_j()
        section_k()
    finally:
        qm.set_config(mark_true="_真无损", mark_fake="_假无损",
                      position="suffix")
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
