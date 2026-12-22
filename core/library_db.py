#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""曲库状态库（SQLite）：tracks / journal / batches 三表（DEC-013 批 0）

为什么要有它：v2.0.2 及以前每次扫描都从零开始——没有曲库索引、没有
变更记录、没有标记状态。批 0 补上这块地基：
- tracks  ：分析结果缓存 → 增量扫描（size+mtime 命中即复用，零 ffmpeg）
- journal ：append-only 变更日志 → 每次文件操作都留痕，可按批次撤销
- batches ：一次「整理会话」的边界，撤销与变更报告都以批为单位

口径（DEC-013）：
- 库文件随曲库走：<曲库根>/.soniccheck/library.db（换盘符/换机器仍有效）
- tracks.rel_path 存「相对曲库根」的 POSIX 路径；journal 的 src/dst 存
  绝对路径（撤销是当下操作，且安全模式产出在曲库外，相对路径表达不了）
- journal 只追加：撤销 = 写反向记录 + 原条标 undone，不删任何记录
- 库损坏自动重建（分析可重跑，丢的只是记忆）；每批开始留一份 .bak

core 模块保持 Qt-free（sqlite3 为标准库）。
"""

import json
import logging
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

DB_DIR_NAME = ".soniccheck"
DB_FILE_NAME = "library.db"
DECISION_KIND = "dupkeep_decision"
SCHEMA_VERSION = 6   # v2：marks（批 1a）；v3：tracks 指纹列（批 1c）；
                     # v4：ai_cache（批 2，AI 结论缓存）；
                     # v5：tracks 内容 hash 列（批 3，传输清单）；
                     # v6：decision_log 决策账本（v2.6，回执版）
_LOG = logging.getLogger(__name__)


class MigrationError(RuntimeError):
    """schema 迁移失败（含迁移前备份失败）。

    故意不继承 sqlite3.DatabaseError：open() 只把 DatabaseError 当坏库
    隔离重建，迁移失败必须中止并保留原库/.bak，绝不能流入重建。
    """

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tracks (
    rel_path        TEXT PRIMARY KEY,
    size            INTEGER NOT NULL,
    mtime           REAL    NOT NULL,
    quick_hash      TEXT    NOT NULL DEFAULT '',
    engine_version  INTEGER NOT NULL DEFAULT 0,
    analyze_seconds INTEGER NOT NULL DEFAULT 0,
    is_fake         INTEGER NOT NULL DEFAULT 0,
    insufficient    INTEGER NOT NULL DEFAULT 0,
    score           REAL    NOT NULL DEFAULT 0,
    fake_reasons    TEXT    NOT NULL DEFAULT '[]',
    metrics         TEXT    NOT NULL DEFAULT '{}',
    spectrum        BLOB,
    first_seen      TEXT    NOT NULL,
    last_checked    TEXT    NOT NULL,
    -- 声纹指纹缓存（批 1c）：采集一次复用多次，避免每次去重都重跑 ffmpeg。
    -- 单独记 size/mtime：指纹与「被采集时的那个版本」绑定，tracks.mtime
    -- 会被 touch_track 刷新，不能拿它当指纹的版本判据。
    fingerprint     BLOB,
    fp_size         INTEGER NOT NULL DEFAULT 0,
    fp_mtime        REAL    NOT NULL DEFAULT 0,
    fp_version      INTEGER NOT NULL DEFAULT 0,
    -- 内容 hash 缓存（批 3）：传输清单用**全文件** blake2b——校验必须
    -- 覆盖全部字节，批 0 的前 1MB quick_hash 不够用。
    -- 单独记 size/mtime/algo：hash 绑定「被哈希时的那个文件版本」，
    -- tracks.mtime 会被 touch_track 刷新，不能拿它当 hash 的判据。
    content_hash   TEXT    NOT NULL DEFAULT '',
    hash_size      INTEGER NOT NULL DEFAULT 0,
    hash_mtime     REAL    NOT NULL DEFAULT 0,
    hash_algo      TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS batches (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    kind     TEXT NOT NULL,
    started  TEXT NOT NULL,
    finished TEXT NOT NULL DEFAULT '',
    summary  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS journal (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id   INTEGER NOT NULL,
    ts         TEXT    NOT NULL,
    action     TEXT    NOT NULL,
    src        TEXT    NOT NULL DEFAULT '',
    dst        TEXT    NOT NULL DEFAULT '',
    reason     TEXT    NOT NULL DEFAULT '',
    ok         INTEGER NOT NULL DEFAULT 1,
    error      TEXT    NOT NULL DEFAULT '',
    reversible INTEGER NOT NULL DEFAULT 1,
    undone     INTEGER NOT NULL DEFAULT 0,
    undo_of    INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_journal_batch ON journal(batch_id);

-- 统一标记（批 1）：重复 / 假无损 / 疑似升频 / 低分。
-- 标记 ≠ 删除：status 记录人工决定（keep/ignored 落库后不再提示，
-- 即「决策记忆」），文件只有经人工确认才会被移入隔离区。
CREATE TABLE IF NOT EXISTS marks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    rel_path   TEXT    NOT NULL,
    kind       TEXT    NOT NULL,
    severity   TEXT    NOT NULL DEFAULT 'medium',
    reason     TEXT    NOT NULL DEFAULT '',
    group_key  TEXT    NOT NULL DEFAULT '',
    suggestion TEXT    NOT NULL DEFAULT '',
    status     TEXT    NOT NULL DEFAULT 'pending',
    created    TEXT    NOT NULL,
    decided_at TEXT    NOT NULL DEFAULT '',
    UNIQUE(rel_path, kind, group_key)
);

CREATE INDEX IF NOT EXISTS idx_marks_status ON marks(status);
CREATE INDEX IF NOT EXISTS idx_marks_path ON marks(rel_path);

-- AI 结论缓存（批 2）：同一文件/同一统计只问一次模型。
-- key 绑定输入版本（文件用 size+mtime），输入变了自然失效重算。
CREATE TABLE IF NOT EXISTS ai_cache (
    key     TEXT PRIMARY KEY,
    kind    TEXT NOT NULL,
    model   TEXT NOT NULL DEFAULT '',
    payload TEXT NOT NULL DEFAULT '{}',
    created TEXT    NOT NULL
);

-- 统一决策账本（v2.6，schema 6）：append-only。
-- 所有人工决定（标记保留/忽略/恢复、AI 重复组建议采用/忽略）与撤销/重做
-- 都留一行；撤销不改删原行内容，只把原行 undone=1 并写一条反向 undo/redo 行
-- （undo_of 指向被反向的条目 id）。回执中心合并 batches + journal + 本表。
CREATE TABLE IF NOT EXISTS decision_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id    INTEGER NOT NULL DEFAULT 0,
    ts          TEXT    NOT NULL,
    kind        TEXT    NOT NULL,   -- mark_keep/mark_ignore/mark_pending/ai_dupkeep_adopt/ai_dupkeep_ignore/undo/redo
    subject     TEXT    NOT NULL,   -- 决定对象：mark id 或 group_key
    rel_path    TEXT    NOT NULL DEFAULT '',
    before_json TEXT    NOT NULL DEFAULT '{}',
    after_json  TEXT    NOT NULL DEFAULT '{}',
    undone      INTEGER NOT NULL DEFAULT 0,
    undo_of     INTEGER NOT NULL DEFAULT 0,
    note        TEXT    NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_decisions_batch ON decision_log(batch_id);
CREATE INDEX IF NOT EXISTS idx_decisions_subject ON decision_log(subject);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def to_rel(root: str, path: str) -> str:
    """绝对路径 → 相对曲库根的 POSIX 路径；不在根下返回 ""。

    先 resolve 再 relative_to：Windows 上 resolve 会把大小写规范化，
    同一文件的不同写法落到同一个主键上（否则缓存会重复入库）。
    离线/网络盘 resolve 抛错时退回 normpath 尽力而为。
    """
    try:
        base = Path(root).resolve()
    except OSError:
        base = Path(os.path.normpath(root))
    p = Path(path)
    try:
        return p.resolve().relative_to(base).as_posix()
    except (ValueError, OSError):
        pass
    try:
        return Path(os.path.normpath(str(p))).relative_to(base).as_posix()
    except ValueError:
        return ""


def to_abs(root: str, rel_path: str) -> str:
    """相对路径 → 绝对路径（POSIX 分隔符还原为系统分隔符）"""
    return str(Path(root) / Path(rel_path))


class LibraryDB:
    """曲库状态库句柄。用法：with LibraryDB(root) as db: ..."""

    def __init__(self, root: str):
        self.root = str(root)
        self.dir = Path(self.root) / DB_DIR_NAME
        self.db_path = self.dir / DB_FILE_NAME
        self._conn = None

    # ---------------- 生命周期 ----------------
    def open(self) -> "LibraryDB":
        """建目录/建表；库损坏则改名留存并重建（丢的只是记忆）。"""
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = self._connect()
            self._ensure_schema()
        except sqlite3.DatabaseError:
            self._quarantine_and_rebuild()
        except BaseException:
            # 迁移失败等非坏库异常：中止打开，放掉句柄（Windows 文件锁），
            # 原库/.bak 保持不动，绝不隔离重建
            if self._conn is not None:
                try:
                    self._conn.close()
                except sqlite3.Error:
                    pass
                self._conn = None
            raise
        return self

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        try:
            conn.row_factory = sqlite3.Row
            # WAL + NORMAL：扫描时逐条 upsert，万首库单条事务也要够快；
            # 崩溃最多丢最后几条缓存记录（可重算），不影响判定口径。
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
        except BaseException:
            # 必须先放掉句柄：Windows 上文件被占用时改名会 PermissionError，
            # 坏库就永远隔离不掉、重建永远失败
            try:
                conn.close()
            except sqlite3.Error:
                pass
            raise
        return conn

    def _ensure_schema(self) -> None:
        conn = self.conn
        if not self._table_exists(conn, "meta"):
            with conn:
                self._exec_schema_conn(conn)
                conn.execute(
                    "INSERT OR REPLACE INTO meta(key, value)"
                    " VALUES('schema_version', ?)", (str(SCHEMA_VERSION),))
            return
        row = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()
        if row is None:
            with conn:
                self._exec_schema_conn(conn)
                conn.execute(
                    "INSERT OR REPLACE INTO meta(key, value)"
                    " VALUES('schema_version', ?)", (str(SCHEMA_VERSION),))
            return
        try:
            version = int(row["value"])
        except (TypeError, ValueError) as exc:
            raise sqlite3.DatabaseError(f"schema_version 非法: {row['value']!r}") from exc
        if version > SCHEMA_VERSION:
            # 库比程序新（用户降级）：不猜结构，直接当损坏处理重建
            raise sqlite3.DatabaseError(
                f"库 schema {version} 高于程序支持的 {SCHEMA_VERSION}")
        if version < SCHEMA_VERSION:
            self._upgrade_schema(version)
        else:
            # 同版本：只补 IF NOT EXISTS 的表/索引，不动数据
            with conn:
                self._exec_schema_conn(conn)

    @staticmethod
    def _table_exists(conn, name: str) -> bool:
        return conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (name,)).fetchone() is not None

    @staticmethod
    def _exec_schema_conn(conn) -> None:
        """逐条执行 _SCHEMA（不用 executescript——它会隐式提交，
        破坏 5→6 迁移的单事务原子性）。"""
        for stmt in _SCHEMA.split(";"):
            stmt = stmt.strip()
            if stmt:
                conn.execute(stmt)

    def _migrate_columns_conn(self, conn, from_version: int) -> None:
        """旧库加列（幂等）：只加列，不改不删（必须在迁移事务内调用）。"""
        if from_version < 3:
            cols = {r[1] for r in conn.execute(
                "PRAGMA table_info(tracks)").fetchall()}
            for name, ddl in (("fingerprint", "BLOB"),
                              ("fp_size", "INTEGER NOT NULL DEFAULT 0"),
                              ("fp_mtime", "REAL NOT NULL DEFAULT 0"),
                              ("fp_version", "INTEGER NOT NULL DEFAULT 0")):
                if name not in cols:
                    conn.execute(
                        f"ALTER TABLE tracks ADD COLUMN {name} {ddl}")
        if from_version < 5:
            cols = {r[1] for r in conn.execute(
                "PRAGMA table_info(tracks)").fetchall()}
            for name, ddl in (("content_hash", "TEXT NOT NULL DEFAULT ''"),
                              ("hash_size", "INTEGER NOT NULL DEFAULT 0"),
                              ("hash_mtime", "REAL NOT NULL DEFAULT 0"),
                              ("hash_algo", "TEXT NOT NULL DEFAULT ''")):
                if name not in cols:
                    conn.execute(
                        f"ALTER TABLE tracks ADD COLUMN {name} {ddl}")

    def _upgrade_schema(self, from_version: int) -> None:
        """旧库升级（v2.6：5→6 迁移前强制备份 + 单事务；失败中止）。

        备份失败或迁移失败抛 MigrationError（非 sqlite3.DatabaseError），
        open() 不会把它送进 _quarantine_and_rebuild()；失败时 version 不变、
        原库与 .bak 保留。
        """
        if from_version < 6:
            self.backup(strict=True)
        conn = self.conn
        try:
            conn.execute("BEGIN IMMEDIATE")
            self._exec_schema_conn(conn)
            self._migrate_columns_conn(conn, from_version)
            if from_version < 6:
                self._migrate_legacy_decisions_conn(conn)
            conn.execute(
                "UPDATE meta SET value=? WHERE key='schema_version'",
                (str(SCHEMA_VERSION),))
            conn.commit()
        except Exception as exc:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise MigrationError(
                f"曲库状态库 schema {from_version}→{SCHEMA_VERSION} 迁移失败"
                f"（已回滚，原库与备份保留）: {exc}") from exc

    @staticmethod
    def _legacy_decision_entry(key: str, model: str, payload, created: str):
        """把 v2.4 ai_cache 决策 payload 归一成账本条目；损坏/未知返回 None。"""
        if not isinstance(payload, dict):
            return None
        decision = payload.get("decision")
        if decision not in ("adopted", "ignored"):
            return None
        version = payload.get("version")
        now = _now()
        if version == 2:
            hist = payload.get("history", [])
            if not isinstance(hist, list):
                return None
            for h in hist:
                if not isinstance(h, dict):
                    return None
                if h.get("decision") not in (None, "none", "adopted", "ignored"):
                    return None
            for k in ("override_keep_rel", "keep_filename",
                      "suggestion_key", "model", "reason", "decided_at"):
                if k in payload and payload.get(k) is not None \
                        and not isinstance(payload.get(k), str):
                    return None
            if "confidence" in payload:
                c = payload.get("confidence")
                if isinstance(c, bool) or not isinstance(c, (int, float)):
                    return None
            top_snap = payload.get("marks_snapshot")
            if top_snap is not None and not isinstance(top_snap, list):
                return None
            before = {
                "decision": "none", "override_keep_rel": "",
                "keep_filename": "", "marks_snapshot": None,
            }
            if hist:
                h = hist[-1]
                before = {
                    "decision": str(h.get("decision") or "none"),
                    "override_keep_rel": str(h.get("override_keep_rel") or ""),
                    "keep_filename": str(h.get("keep_filename") or ""),
                    "marks_snapshot": h.get("marks_snapshot")
                    if isinstance(h.get("marks_snapshot"), list) else None,
                }
            # v2 顶层 marks_snapshot 是最近一次操作前/恢复用快照，保留在 before_json
            if isinstance(top_snap, list):
                before["marks_snapshot"] = top_snap
            after = {
                "decision": decision,
                "override_keep_rel": str(payload.get("override_keep_rel") or ""),
                "keep_filename": str(payload.get("keep_filename") or ""),
                "marks_snapshot": top_snap if isinstance(top_snap, list) else None,
                "suggestion_key": str(payload.get("suggestion_key") or ""),
                "model": str(model or payload.get("model") or ""),
                "confidence": float(payload.get("confidence") or 0.0),
                "reason": str(payload.get("reason") or ""),
                "decided_at": str(payload.get("decided_at") or "") or created or now,
                "migrated": True,
            }
        elif version in (1, None):
            for k in ("override_keep_rel", "keep_filename", "suggestion_key",
                      "model", "reason", "decided_at"):
                if k in payload and payload.get(k) is not None \
                        and not isinstance(payload.get(k), str):
                    return None
            if "confidence" in payload:
                c = payload.get("confidence")
                if isinstance(c, bool) or not isinstance(c, (int, float)):
                    return None
            before = {
                "decision": "none", "override_keep_rel": "",
                "keep_filename": "", "marks_snapshot": None,
            }
            prev = payload.get("previous")
            if isinstance(prev, dict):
                before = {
                    "decision": str(prev.get("decision") or "none"),
                    "override_keep_rel": str(prev.get("override_keep_rel") or ""),
                    "keep_filename": str(prev.get("keep_filename") or ""),
                    "marks_snapshot": prev.get("marks_snapshot")
                    if isinstance(prev.get("marks_snapshot"), list) else None,
                }
            after = {
                "decision": decision,
                "override_keep_rel": str(payload.get("override_keep_rel") or ""),
                "keep_filename": str(payload.get("keep_filename") or ""),
                "marks_snapshot": None,
                "suggestion_key": str(payload.get("suggestion_key") or ""),
                "model": str(model or payload.get("model") or ""),
                "confidence": float(payload.get("confidence") or 0.0),
                "reason": str(payload.get("reason") or ""),
                "decided_at": str(payload.get("decided_at") or "") or created or now,
                "migrated": True,
            }
        else:
            return None
        prefix = "dupkeep_decision:"
        subject = key[len(prefix):] if key.startswith(prefix) else str(
            payload.get("group_key") or key)
        if not subject:
            return None
        kind = ("ai_dupkeep_adopt" if decision == "adopted"
                else "ai_dupkeep_ignore")
        ts = after.get("decided_at") or created or now
        return subject, kind, before, after, ts, created or now

    def _migrate_legacy_decisions_conn(self, conn) -> None:
        """把 v2.4 ai_cache(kind='dupkeep_decision') 有效决策迁入 decision_log。

        损坏/未知 decision 不迁、保留原 key、记日志、不阻塞打开；有效项
        归入同一个 backup=False 的 decide 批次（直接 INSERT，不触发备份）。
        """
        rows = conn.execute(
            "SELECT key, model, payload, created FROM ai_cache WHERE kind=?",
            (DECISION_KIND,)).fetchall()
        migrated = []
        for r in rows:
            key = str(r["key"] or "")
            try:
                payload = json.loads(r["payload"] or "")
            except (TypeError, ValueError):
                _LOG.warning("旧决策 payload JSON 损坏，保留不迁移: %s", key)
                continue
            parsed = self._legacy_decision_entry(
                key, str(r["model"] or ""), payload, str(r["created"] or ""))
            if parsed is None:
                _LOG.warning("旧决策 payload 非法/未知 decision，保留不迁移: %s", key)
                continue
            migrated.append((key, parsed))
        if not migrated:
            return
        now = _now()
        started = min((p[1][5] for p in migrated), default=now) or now
        cur = conn.execute(
            "INSERT INTO batches(kind, started, finished, summary)"
            " VALUES('decide', ?, ?, ?)",
            (started, now, "迁移 v2.4 重复组建议决策"))
        batch_id = int(cur.lastrowid)
        for key, (subject, kind, before, after, ts, _created) in migrated:
            self._insert_decision_conn(
                conn, batch_id, kind, subject, "", before, after,
                note="由 v2.4 ai_cache 迁移", ts=ts)
            conn.execute(
                "DELETE FROM ai_cache WHERE key=? AND kind=?",
                (key, DECISION_KIND))

    def _quarantine_and_rebuild(self) -> None:
        """坏库改名留存（.corrupt-时间戳），再重建一个空库。"""
        try:
            if self._conn is not None:
                self._conn.close()
        except sqlite3.Error:
            pass
        self._conn = None
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        for suffix in ("", "-wal", "-shm"):
            src = Path(str(self.db_path) + suffix)
            if src.exists():
                try:
                    src.rename(src.with_name(
                        f"{DB_FILE_NAME}.corrupt-{stamp}{suffix}"))
                except OSError:
                    pass
        self._conn = self._connect()
        self._ensure_schema()

    def close(self) -> None:
        if self._conn is None:
            return
        try:
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self._conn.close()
        except sqlite3.Error:
            pass
        self._conn = None

    def __enter__(self) -> "LibraryDB":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("曲库状态库未打开")
        return self._conn

    def backup(self, strict: bool = False) -> None:
        """留一份 .bak（每批开始调用一次；损坏时可人工改名救回）。

        strict=True 用于 schema 迁移前：备份失败必须抛 MigrationError 中止
        迁移，不允许静默继续。
        """
        if self._conn is None or not self.db_path.exists():
            if strict:
                raise MigrationError("迁移前备份失败：状态库文件不存在")
            return
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            dst = Path(str(self.db_path) + ".bak")
            shutil.copy2(str(self.db_path), str(dst))
            if not dst.is_file() or dst.stat().st_size != self.db_path.stat().st_size:
                raise OSError("备份文件校验失败")
        except Exception as exc:
            if strict:
                raise MigrationError(f"迁移前备份失败: {exc}") from exc
            # 备份失败不阻塞普通文件操作（旧行为）
            pass

    # ---------------- tracks ----------------
    def get_track(self, rel_path: str):
        row = self.conn.execute(
            "SELECT * FROM tracks WHERE rel_path=?", (rel_path,)).fetchone()
        return dict(row) if row is not None else None

    def upsert_track(self, rel_path: str, size: int, mtime: float,
                     quick_hash: str, engine_version: int,
                     analyze_seconds: int, is_fake: bool, insufficient: bool,
                     score: float, fake_reasons: list, metrics: dict,
                     spectrum: bytes = None) -> None:
        """写入/刷新一条分析结果缓存。metrics 存 JSON（不含 spectrum）。"""
        now = _now()
        with self.conn:
            self.conn.execute(
                "INSERT INTO tracks(rel_path, size, mtime, quick_hash,"
                " engine_version, analyze_seconds, is_fake, insufficient,"
                " score, fake_reasons, metrics, spectrum, first_seen,"
                " last_checked)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(rel_path) DO UPDATE SET"
                " size=excluded.size, mtime=excluded.mtime,"
                " quick_hash=excluded.quick_hash,"
                " engine_version=excluded.engine_version,"
                " analyze_seconds=excluded.analyze_seconds,"
                " is_fake=excluded.is_fake,"
                " insufficient=excluded.insufficient,"
                " score=excluded.score,"
                " fake_reasons=excluded.fake_reasons,"
                " metrics=excluded.metrics,"
                " spectrum=excluded.spectrum,"
                " last_checked=excluded.last_checked",
                (rel_path, int(size), float(mtime), quick_hash,
                 int(engine_version), int(analyze_seconds),
                 1 if is_fake else 0, 1 if insufficient else 0,
                 float(score), json.dumps(list(fake_reasons), ensure_ascii=False),
                 # default=str：兜住 numpy 标量等非 JSON 原生类型（缓存写不进
                 # 比判定错更糟，宁可存成字符串也不让整条 upsert 抛错）
                 json.dumps(metrics, ensure_ascii=False, default=str),
                 spectrum, now, now))

    def touch_track(self, rel_path: str, mtime: float) -> None:
        """仅刷新 mtime 与校验时间（hash 二次确认命中、内容确实没变时用）"""
        with self.conn:
            self.conn.execute(
                "UPDATE tracks SET mtime=?, last_checked=? WHERE rel_path=?",
                (float(mtime), _now(), rel_path))

    def delete_track(self, rel_path: str) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM tracks WHERE rel_path=?", (rel_path,))

    def rename_track(self, old_rel: str, new_rel: str) -> None:
        """文件改名/移动后同步缓存键，避免下次扫描把同一文件当新文件重算"""
        if not old_rel or not new_rel or old_rel == new_rel:
            return
        with self.conn:
            self.conn.execute(
                "UPDATE tracks SET rel_path=? WHERE rel_path=?",
                (new_rel, old_rel))

    def count_tracks(self) -> int:
        return int(self.conn.execute(
            "SELECT COUNT(*) FROM tracks").fetchone()[0])

    # ---------------- 多曲库驾驶舱（v2.3.0 C）：只读健康卡 / 跨库查歌 ----------------
    @staticmethod
    def _connect_readonly(db_file: Path) -> sqlite3.Connection:
        """只读连接（不建库、不改文件）；URI 在 Windows 盘符/中文路径下可用"""
        uri = db_file.resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    @classmethod
    def read_track(cls, root, rel_path: str):
        """只读查询单条曲目记录（v2.4：驾驶舱查歌重建只读详情）。

        库不存在/记录不存在返回 None（绝不创建 .soniccheck）；
        损坏/读取异常按 sqlite3.Error 抛出，由调用方转可读提示。
        """
        db_file = Path(root) / DB_DIR_NAME / DB_FILE_NAME
        if not db_file.is_file() or not rel_path:
            return None
        conn = cls._connect_readonly(db_file)
        try:
            row = conn.execute(
                "SELECT * FROM tracks WHERE rel_path=?", (rel_path,)
            ).fetchone()
            return dict(row) if row is not None else None
        finally:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @classmethod
    def read_health(cls, root) -> dict:
        """只读健康卡：库不存在/损坏/离线都不抛异常，返回可读状态。

        返回：has_db / ok / tracks / fake / pending / last_checked / error
        """
        out = {"has_db": False, "ok": True, "tracks": 0, "fake": 0,
               "pending": 0, "last_checked": "", "error": ""}
        db_file = Path(root) / DB_DIR_NAME / DB_FILE_NAME
        if not db_file.is_file():
            return out
        out["has_db"] = True
        conn = None
        try:
            conn = cls._connect_readonly(db_file)
            out["tracks"] = int(conn.execute(
                "SELECT COUNT(*) FROM tracks").fetchone()[0])
            out["fake"] = int(conn.execute(
                "SELECT COUNT(*) FROM tracks WHERE is_fake=1").fetchone()[0])
            try:
                out["pending"] = int(conn.execute(
                    "SELECT COUNT(*) FROM marks WHERE status='pending'"
                ).fetchone()[0])
            except sqlite3.Error:
                out["pending"] = 0
            last = conn.execute(
                "SELECT MAX(last_checked) FROM tracks").fetchone()[0]
            out["last_checked"] = str(last or "")
        except sqlite3.Error as exc:
            out["ok"] = False
            out["error"] = str(exc)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
        return out

    @staticmethod
    def _hit_from_row(row, root: str) -> dict:
        rel = str(row.get("rel_path") or "")
        return {
            "rel_path": rel,
            "path": to_abs(root, rel),
            "title": str(row.get("meta_title") or ""),
            "artist": str(row.get("meta_artist") or ""),
            "album": str(row.get("meta_album") or ""),
            "format": str(row.get("meta_format") or ""),
            "is_fake": bool(row.get("is_fake")),
            "score": float(row.get("score") or 0.0),
            "last_checked": str(row.get("last_checked") or ""),
        }

    @classmethod
    def _search_conn(cls, conn, root: str, query: str, limit: int = 50) -> list:
        """在给定连接上按文件名/歌名/歌手/专辑子串查歌（SQL 仅在本模块）"""
        q = (query or "").strip().lower()
        if not q:
            return []
        limit = max(1, int(limit))
        like = f"%{q}%"
        try:
            rows = conn.execute(
                "SELECT rel_path, is_fake, score, last_checked, metrics,"
                " COALESCE(json_extract(metrics, '$.meta.title'), '')"
                "   AS meta_title,"
                " COALESCE(json_extract(metrics, '$.meta.artist'), '')"
                "   AS meta_artist,"
                " COALESCE(json_extract(metrics, '$.meta.album'), '')"
                "   AS meta_album,"
                " COALESCE(json_extract(metrics, '$.meta.format'), '')"
                "   AS meta_format"
                " FROM tracks"
                " WHERE lower(rel_path) LIKE ?"
                "    OR lower(COALESCE(json_extract(metrics, '$.meta.title'), ''))"
                "       LIKE ?"
                "    OR lower(COALESCE(json_extract(metrics, '$.meta.artist'), ''))"
                "       LIKE ?"
                "    OR lower(COALESCE(json_extract(metrics, '$.meta.album'), ''))"
                "       LIKE ?"
                " ORDER BY rel_path LIMIT ?",
                (like, like, like, like, limit)).fetchall()
            return [cls._hit_from_row(dict(r), root) for r in rows]
        except sqlite3.OperationalError:
            # 极老/异常库没有 JSON1 函数或 metrics 含坏 JSON：退回 Python 过滤
            rows = conn.execute(
                "SELECT rel_path, is_fake, score, last_checked, metrics"
                " FROM tracks ORDER BY rel_path").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try:
                    metrics = json.loads(d.get("metrics") or "{}")
                except (TypeError, ValueError):
                    metrics = {}
                if not isinstance(metrics, dict):
                    metrics = {}
                meta = metrics.get("meta")
                if not isinstance(meta, dict):
                    meta = {}
                d["meta_title"] = meta.get("title", "")
                d["meta_artist"] = meta.get("artist", "")
                d["meta_album"] = meta.get("album", "")
                d["meta_format"] = meta.get("format", "")
                hay = " ".join(str(d.get(k) or "") for k in (
                    "rel_path", "meta_title", "meta_artist",
                    "meta_album")).lower()
                if q in hay:
                    out.append(cls._hit_from_row(d, root))
                    if len(out) >= limit:
                        break
            return out

    def search_tracks(self, query: str, limit: int = 50) -> list:
        """已打开库上的查歌（当前会话用）"""
        return self._search_conn(self.conn, self.root, query, limit)

    @classmethod
    def read_search(cls, root, query: str, limit: int = 50) -> list:
        """只读打开指定曲库查歌；库不存在返回 []，打不开抛 sqlite3.Error"""
        db_file = Path(root) / DB_DIR_NAME / DB_FILE_NAME
        if not db_file.is_file():
            return []
        conn = cls._connect_readonly(db_file)
        try:
            return cls._search_conn(conn, root, query, limit)
        finally:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ---------------- 跨库只读查询 / 跨库查重缓存读取（v2.5.0） ----------------
    @classmethod
    def read_tracks_for_query(cls, root, limit=None, with_stats: bool = False):
        """只读读取自然语言查询所需列（不读 spectrum/fingerprint/hash）。

        返回普通 dict 列表；坏 metrics JSON 行跳过。库不存在返回空列表
        （不创建目录）；库损坏/打不开抛 sqlite3.Error 由上层分类。
        with_stats=True 时返回 (rows, skipped_bad_json)。
        """
        db_file = Path(root) / DB_DIR_NAME / DB_FILE_NAME
        if not db_file.is_file():
            return ([], 0) if with_stats else []
        sql = ("SELECT rel_path, is_fake, score, metrics FROM tracks"
               " ORDER BY rel_path")
        args = []
        if limit is not None:
            try:
                if isinstance(limit, bool):
                    raise ValueError
                lim = int(limit)
            except (TypeError, ValueError):
                lim = 0
            if lim > 0:
                sql += " LIMIT ?"
                args.append(lim)
        conn = cls._connect_readonly(db_file)
        out = []
        bad = 0
        try:
            for r in conn.execute(sql, args).fetchall():
                d = dict(r)
                try:
                    metrics = json.loads(d.get("metrics") or "{}")
                except (TypeError, ValueError):
                    bad += 1
                    continue
                if not isinstance(metrics, dict):
                    bad += 1
                    continue
                d["metrics"] = metrics
                out.append(d)
        finally:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        return (out, bad) if with_stats else out

    @classmethod
    def read_tracks_for_cross_dup(cls, root, with_stats: bool = False,
                                  limit=None):
        """只读读取跨库查重所需缓存列（不读 spectrum）。

        指纹 BLOB 转 bytes，metrics JSON 解析为 dict；坏 JSON 行跳过。
        库不存在返回空列表；损坏/打不开抛 sqlite3.Error。
        limit 为正整数时在 SQL 层限制读取行数（防御超大库；由调用方决定
        是否需要多读一行判断是否截断）。
        """
        db_file = Path(root) / DB_DIR_NAME / DB_FILE_NAME
        if not db_file.is_file():
            return ([], 0) if with_stats else []
        sql = (
            "SELECT rel_path, size, mtime, is_fake, score, quick_hash,"
            " metrics, content_hash, hash_algo, hash_size, hash_mtime,"
            " fingerprint, fp_size, fp_mtime, fp_version"
            " FROM tracks ORDER BY rel_path")
        args = []
        if limit is not None:
            try:
                if isinstance(limit, bool):
                    raise ValueError
                lim = int(limit)
            except (TypeError, ValueError):
                lim = 0
            if lim > 0:
                sql += " LIMIT ?"
                args.append(lim)
        conn = cls._connect_readonly(db_file)
        out = []
        bad = 0
        try:
            for r in conn.execute(sql, args).fetchall():
                d = dict(r)
                try:
                    metrics = json.loads(d.get("metrics") or "{}")
                except (TypeError, ValueError):
                    bad += 1
                    continue
                if not isinstance(metrics, dict):
                    bad += 1
                    continue
                d["metrics"] = metrics
                fp = d.get("fingerprint")
                if fp is not None and not isinstance(fp, bytes):
                    try:
                        fp = bytes(fp)
                    except (TypeError, ValueError):
                        fp = b""
                d["fingerprint"] = fp or b""
                out.append(d)
        finally:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        return (out, bad) if with_stats else out

    # ---------------- 声纹指纹缓存（批 1c） ----------------
    def get_fingerprint(self, rel_path: str):
        """返回 (fingerprint, size, mtime, version)；无缓存返回 None。

        调用方自行比对 size/mtime/version 决定能否复用——指纹必须与
        「被采集时的那个文件版本」对应。
        """
        row = self.conn.execute(
            "SELECT fingerprint, fp_size, fp_mtime, fp_version FROM tracks"
            " WHERE rel_path=?", (rel_path,)).fetchone()
        if row is None or not row["fingerprint"]:
            return None
        return (bytes(row["fingerprint"]), int(row["fp_size"]),
                float(row["fp_mtime"]), int(row["fp_version"]))

    def set_fingerprint(self, rel_path: str, fingerprint: bytes, size: int,
                        mtime: float, version: int) -> bool:
        """写入指纹缓存。track 不存在则跳过（指纹是分析结果的附属品，
        不为它单独建行）。返回是否写入。"""
        with self.conn:
            cur = self.conn.execute(
                "UPDATE tracks SET fingerprint=?, fp_size=?, fp_mtime=?,"
                " fp_version=? WHERE rel_path=?",
                (fingerprint, int(size), float(mtime), int(version),
                 rel_path))
            return cur.rowcount > 0

    # ---------------- 内容 hash 缓存（批 3） ----------------
    def get_content_hash(self, rel_path: str):
        """返回 (hash, size, mtime, algo)；无缓存返回 None。

        hash 绑定「被哈希时的文件版本」——调用方比对 size/mtime/algo
        决定能否复用（tracks.mtime 会被 touch_track 刷新，不可用）。
        """
        row = self.conn.execute(
            "SELECT content_hash, hash_size, hash_mtime, hash_algo FROM tracks"
            " WHERE rel_path=?", (rel_path,)).fetchone()
        if row is None or not row["content_hash"]:
            return None
        return (row["content_hash"], int(row["hash_size"]),
                float(row["hash_mtime"]), row["hash_algo"])

    def set_content_hash(self, rel_path: str, hash_value: str, size: int,
                         mtime: float, algo: str) -> bool:
        """写入内容 hash 缓存。track 不存在则跳过（hash 是分析结果的
        附属品，不为它单独建行）。返回是否写入。"""
        with self.conn:
            cur = self.conn.execute(
                "UPDATE tracks SET content_hash=?, hash_size=?, hash_mtime=?,"
                " hash_algo=? WHERE rel_path=?",
                (hash_value, int(size), float(mtime), algo, rel_path))
            return cur.rowcount > 0

    def refresh_track_after_tag_write(self, rel_path: str, size: int,
                                      mtime: float, quick_hash: str,
                                      meta_fields: dict) -> bool:
        """写回/撤销标签后刷新缓存键与 meta 标签字段。

        - 音频流未变：保留判定/评分/频谱，避免重跑 ffmpeg；
        - size/mtime/quick_hash 更新为当前版本（下次扫描命中缓存）；
        - metrics.meta 的 title/artist 同步为新标签；
        - content_hash 四列清空（下次导出传输清单重算）；
        - 声纹指纹绑定旧 size/mtime，会在下次去重时自然失效重采。
        """
        row = self.get_track(rel_path)
        if row is None:
            return False
        try:
            metrics = json.loads(row.get("metrics") or "{}")
        except (TypeError, ValueError):
            metrics = {}
        if not isinstance(metrics, dict):
            metrics = {}
        meta = metrics.get("meta")
        if not isinstance(meta, dict):
            meta = {}
        for key in ("title", "artist"):
            if key in (meta_fields or {}):
                meta[key] = str(meta_fields.get(key) or "")
        metrics["meta"] = meta
        with self.conn:
            cur = self.conn.execute(
                "UPDATE tracks SET size=?, mtime=?, quick_hash=?, metrics=?,"
                " content_hash='', hash_size=0, hash_mtime=0, hash_algo='',"
                " last_checked=? WHERE rel_path=?",
                (int(size), float(mtime), quick_hash,
                 json.dumps(metrics, ensure_ascii=False, default=str),
                 _now(), rel_path))
            return cur.rowcount > 0

    def list_content_hashes(self) -> dict:
        """全部内容 hash 缓存：{rel_path: (hash, size, mtime, algo)}

        清单生成要读整张表的缓存——一次性取回内存，后台线程不再逐条查库
        （SQLite 连接不跨线程，见项目开发指导「写库只在主线程」）。
        """
        rows = self.conn.execute(
            "SELECT rel_path, content_hash, hash_size, hash_mtime, hash_algo"
            " FROM tracks WHERE content_hash != ''").fetchall()
        return {r["rel_path"]: (r["content_hash"], int(r["hash_size"]),
                                 float(r["hash_mtime"]), r["hash_algo"])
                for r in rows}

    def list_tracks_detail(self) -> list:
        """清单用的行快照（判定/评分/格式来源；metrics 已解析，不取频谱）"""
        out = []
        for r in self.conn.execute(
                "SELECT rel_path, size, mtime, is_fake, insufficient, score,"
                " fake_reasons, metrics FROM tracks ORDER BY rel_path"
        ).fetchall():
            d = dict(r)
            try:
                metrics = json.loads(d.get("metrics") or "{}")
            except (TypeError, ValueError):
                metrics = {}
            if not isinstance(metrics, dict):
                metrics = {}
            meta = metrics.get("meta") or {}
            d["format"] = meta.get("format", "")
            d["sample_rate"] = meta.get("sample_rate")
            d["bit_depth"] = meta.get("bit_depth")
            try:
                d["fake_reasons"] = json.loads(d.get("fake_reasons") or "[]")
            except (TypeError, ValueError):
                d["fake_reasons"] = []
            out.append(d)
        return out

    def list_tracks(self) -> list:
        rows = self.conn.execute(
            "SELECT rel_path, size, mtime, is_fake, score, last_checked"
            " FROM tracks ORDER BY rel_path").fetchall()
        return [dict(r) for r in rows]

    # ---------------- batches ----------------
    def begin_batch(self, kind: str, summary: str = "",
                    backup: bool = True) -> int:
        # 文件操作批次默认先整库备份；decide（人工决定）显式 backup=False，
        # 不产生/不改 .bak（v2.6）。
        if backup:
            self.backup()
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO batches(kind, started, summary) VALUES(?,?,?)",
                (kind, _now(), summary))
            return int(cur.lastrowid)

    def end_batch(self, batch_id: int, summary: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE batches SET finished=?, summary=? WHERE id=?",
                (_now(), summary, int(batch_id)))

    def get_batch(self, batch_id: int):
        row = self.conn.execute(
            "SELECT * FROM batches WHERE id=?", (int(batch_id),)).fetchone()
        return dict(row) if row is not None else None

    def list_batches(self, limit: int = 50) -> list:
        rows = self.conn.execute(
            "SELECT * FROM batches ORDER BY id DESC LIMIT ?",
            (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    # ---------------- journal ----------------
    def append_journal(self, batch_id: int, action: str, src: str = "",
                       dst: str = "", reason: str = "", ok: bool = True,
                       error: str = "", reversible: bool = True,
                       undo_of: int = 0) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO journal(batch_id, ts, action, src, dst, reason,"
                " ok, error, reversible, undo_of)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)",
                (int(batch_id), _now(), action, src, dst, reason,
                 1 if ok else 0, error, 1 if reversible else 0,
                 int(undo_of)))
            return int(cur.lastrowid)

    def journal_of_batch(self, batch_id: int) -> list:
        rows = self.conn.execute(
            "SELECT * FROM journal WHERE batch_id=? ORDER BY id",
            (int(batch_id),)).fetchall()
        return [dict(r) for r in rows]

    def mark_undone(self, journal_id: int, undo_journal_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE journal SET undone=1, undo_of=? WHERE id=?",
                (int(undo_journal_id), int(journal_id)))

    def undoable_entries(self, batch_id: int, entry_ids: list = None) -> list:
        """该批中「成功、可逆、尚未撤销」的条目（按 id 倒序，撤销从后往前）。

        entry_ids=None 表示整批；传入列表时只返回其中命中的可撤销条目。
        """
        if entry_ids is not None:
            ids = [int(x) for x in dict.fromkeys(entry_ids)]
            if not ids:
                return []
        rows = self.conn.execute(
            "SELECT * FROM journal WHERE batch_id=? AND ok=1"
            " AND reversible=1 AND undone=0 ORDER BY id DESC",
            (int(batch_id),)).fetchall()
        out = [dict(r) for r in rows]
        if entry_ids is not None:
            allowed = set(ids)
            out = [e for e in out if int(e["id"]) in allowed]
        return out

    def last_undoable_batch(self):
        """最近一个仍有可撤销条目的批次（没有则 None）"""
        row = self.conn.execute(
            "SELECT b.* FROM batches b WHERE EXISTS ("
            "  SELECT 1 FROM journal j WHERE j.batch_id=b.id AND j.ok=1"
            "   AND j.reversible=1 AND j.undone=0)"
            " ORDER BY b.id DESC LIMIT 1").fetchone()
        return dict(row) if row is not None else None

    # ---------------- marks（批 1：统一标记与决策记忆） ----------------
    def upsert_mark(self, rel_path: str, kind: str, severity: str,
                    reason: str, group_key: str = "",
                    suggestion: str = "") -> int:
        """写入/刷新一条标记，返回其 id。

        决策记忆：已人工决定的 status 与 decided_at **绝不覆盖**——重新
        扫描只会刷新 reason/severity/suggestion，用户说过「保留」的文件
        不会再被推回待处理队列。
        """
        with self.conn:
            self.conn.execute(
                "INSERT INTO marks(rel_path, kind, severity, reason,"
                " group_key, suggestion, status, created)"
                " VALUES(?,?,?,?,?,?, 'pending', ?)"
                " ON CONFLICT(rel_path, kind, group_key) DO UPDATE SET"
                " severity=excluded.severity, reason=excluded.reason,"
                " suggestion=excluded.suggestion",
                (rel_path, kind, severity, reason, group_key, suggestion,
                 _now()))
            row = self.conn.execute(
                "SELECT id FROM marks WHERE rel_path=? AND kind=?"
                " AND group_key=?", (rel_path, kind, group_key)).fetchone()
            return int(row["id"]) if row is not None else 0

    def list_marks(self, status: str = None, kind: str = None) -> list:
        """按严重度（high→low）再按 id 排序；status/kind 可选过滤"""
        sql = "SELECT * FROM marks"
        conds, args = [], []
        if status:
            conds.append("status=?")
            args.append(status)
        if kind:
            conds.append("kind=?")
            args.append(kind)
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += (" ORDER BY CASE severity WHEN 'high' THEN 0"
                " WHEN 'medium' THEN 1 ELSE 2 END, id")
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def list_marks_by_group(self, group_key: str, kind: str = "duplicate",
                            rel_paths: list = None) -> list:
        """按组读标记（id 升序）；rel_paths 非空时并入成员旧组残留。"""
        sql = "SELECT * FROM marks WHERE kind=?"
        args = [kind]
        if rel_paths:
            rels = list(dict.fromkeys(str(p) for p in rel_paths if p))
            if rels:
                sql += (" AND (group_key=? OR rel_path IN (%s))"
                        % ",".join("?" for _ in rels))
                args.append(str(group_key))
                args.extend(rels)
            else:
                sql += " AND group_key=?"
                args.append(str(group_key))
        else:
            sql += " AND group_key=?"
            args.append(str(group_key))
        sql += " ORDER BY id ASC"
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def delete_mark_for_key(self, rel_path: str, kind: str,
                            group_key: str) -> int:
        """按 (rel_path, kind, group_key) 删一条标记，返回删除行数。"""
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM marks WHERE rel_path=? AND kind=? AND group_key=?",
                (rel_path, kind, group_key))
            return int(cur.rowcount)

    def list_dupkeep_decisions(self) -> list:
        """列出重复组保留决策行（payload 解析为 dict；损坏行跳过）。"""
        rows = self.conn.execute(
            "SELECT key, model, payload, created FROM ai_cache"
            " WHERE kind=? ORDER BY created, key", (DECISION_KIND,)).fetchall()
        out = []
        for r in rows:
            try:
                payload = json.loads(r["payload"] or "{}")
            except (TypeError, ValueError):
                continue
            if not isinstance(payload, dict):
                continue
            out.append({"key": r["key"], "model": r["model"],
                        "payload": payload, "created": r["created"]})
        return out

    def count_ai_cache(self, kind: str) -> int:
        """按 kind 统计 AI 结论缓存条数（只读；工作台摘要用）。"""
        return int(self.conn.execute(
            "SELECT COUNT(*) FROM ai_cache WHERE kind=?",
            (str(kind),)).fetchone()[0])

    def set_mark_status(self, mark_id: int, status: str) -> None:
        """人工决定：pending / keep / ignored（decided_at 记下决定时刻）"""
        with self.conn:
            self.conn.execute(
                "UPDATE marks SET status=?, decided_at=? WHERE id=?",
                (status, "" if status == "pending" else _now(),
                 int(mark_id)))

    def delete_marks_of(self, rel_path: str) -> int:
        """文件移入隔离区后清掉它的标记（撤销回来重新扫描会重新生成）"""
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM marks WHERE rel_path=?", (rel_path,))
            return int(cur.rowcount)

    def count_marks(self, status: str = None) -> int:
        if status:
            return int(self.conn.execute(
                "SELECT COUNT(*) FROM marks WHERE status=?",
                (status,)).fetchone()[0])
        return int(self.conn.execute(
            "SELECT COUNT(*) FROM marks").fetchone()[0])

    def prune_marks(self) -> int:
        """清掉 tracks 里已不存在的文件对应的孤儿标记

        例外：文件仍在磁盘上（新歌哨兵「新歌」/ DRM 标记等尚未入库或
        不进入分析的文件）不清理，避免误删。
        """
        rows = self.conn.execute(
            "SELECT m.id, m.rel_path FROM marks m WHERE m.rel_path NOT IN"
            " (SELECT rel_path FROM tracks)").fetchall()
        orphan_ids = []
        for r in rows:
            try:
                abs_path = Path(self.root) / str(r["rel_path"])
                if abs_path.exists():
                    continue
            except OSError:
                pass
            orphan_ids.append(int(r["id"]))
        if not orphan_ids:
            return 0
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM marks WHERE id IN (%s)"
                % ",".join("?" for _ in orphan_ids), orphan_ids)
            return int(cur.rowcount)

    # ---------------- AI 结论缓存（批 2） ----------------
    def get_ai_cache(self, key: str):
        """取一条 AI 结论缓存；没有返回 None。payload 已解析成 dict。"""
        row = self.conn.execute(
            "SELECT key, kind, model, payload, created FROM ai_cache"
            " WHERE key=?", (key,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        try:
            d["payload"] = json.loads(d.get("payload") or "{}")
        except (TypeError, ValueError):
            d["payload"] = {}
        return d

    def set_ai_cache(self, key: str, kind: str, model: str,
                     payload: dict) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO ai_cache(key, kind, model, payload, created)"
                " VALUES(?,?,?,?,?)"
                " ON CONFLICT(key) DO UPDATE SET kind=excluded.kind,"
                " model=excluded.model, payload=excluded.payload,"
                " created=excluded.created",
                (key, kind, model,
                 json.dumps(payload, ensure_ascii=False, default=str),
                 _now()))

    def clear_ai_cache(self, include_decisions: bool = False) -> int:
        """清空全部 ai_cache（v2.6 起决策已迁 decision_log，本表回归纯缓存）。

        include_decisions 仅为旧调用兼容保留，不再有保留决策键的特判。
        """
        with self.conn:
            cur = self.conn.execute("DELETE FROM ai_cache")
            return int(cur.rowcount)

    # ---------------- v2.4 重复保留决策：单连接单事务组合方法 ----------------
    @staticmethod
    def _snapshot_mark_row(r: dict, default_group_key: str = "") -> dict:
        """标记快照只存 9 个业务字段（不含自增 id）"""
        return {
            "rel_path": str(r.get("rel_path") or ""),
            "kind": str(r.get("kind") or "duplicate"),
            "group_key": str(r.get("group_key") or default_group_key or ""),
            "severity": str(r.get("severity") or "medium"),
            "reason": str(r.get("reason") or ""),
            "suggestion": str(r.get("suggestion") or ""),
            "status": str(r.get("status") or "pending"),
            "created": str(r.get("created") or ""),
            "decided_at": str(r.get("decided_at") or ""),
        }

    def _insert_mark_rows_conn(self, conn, mark_rows: list,
                               default_group_key: str = "",
                               default_kind: str = "duplicate") -> int:
        """事务内直接插入标记行（不得自行提交）；返回插入条数。"""
        now = _now()
        n = 0
        for r in mark_rows or []:
            if not isinstance(r, dict):
                continue
            rel = str(r.get("rel_path") or "")
            if not rel:
                continue
            kind = str(r.get("kind") or default_kind or "duplicate")
            group_key = str(r.get("group_key") or default_group_key or "")
            severity = str(r.get("severity") or "medium")
            reason = str(r.get("reason") or "")
            suggestion = str(r.get("suggestion") or "")
            status = str(r.get("status") or "pending")
            created = str(r.get("created") or "") or now
            decided_at = str(r.get("decided_at") or "")
            conn.execute(
                "INSERT INTO marks(rel_path, kind, severity, reason,"
                " group_key, suggestion, status, created, decided_at)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (rel, kind, severity, reason, group_key, suggestion,
                 status, created, decided_at))
            n += 1
        return n

    def _delete_duplicate_marks_conn(self, conn, group_key: str = "",
                                     rel_paths: list = None) -> int:
        """事务内删除 duplicate 标记（group_key 或 rel_path 命中）。"""
        rels = list(dict.fromkeys(str(p) for p in (rel_paths or []) if p))
        conds, args = [], []
        if group_key:
            conds.append("group_key=?")
            args.append(str(group_key))
        if rels:
            conds.append("rel_path IN (%s)" % ",".join("?" for _ in rels))
            args.extend(rels)
        if not conds:
            return 0
        cur = conn.execute(
            "DELETE FROM marks WHERE kind='duplicate' AND (%s)"
            % " OR ".join(conds), args)
        return int(cur.rowcount)

    def _replace_duplicate_marks_conn(self, conn, group_key: str,
                                      scope_rels: list,
                                      mark_rows: list) -> dict:
        deleted = self._delete_duplicate_marks_conn(
            conn, group_key, scope_rels)
        inserted = self._insert_mark_rows_conn(
            conn, mark_rows, default_group_key=group_key)
        return {"deleted": deleted, "inserted": inserted}

    def _restore_marks_snapshot_conn(self, conn, mark_rows: list,
                                     group_key: str = "",
                                     scope_rels: list = None) -> int:
        rels = [str(r.get("rel_path") or "") for r in (mark_rows or [])
                if isinstance(r, dict)]
        rels.extend(str(p) for p in (scope_rels or []) if p)
        deleted = self._delete_duplicate_marks_conn(conn, group_key, rels)
        del deleted  # 返回值按约定是插入条数
        return self._insert_mark_rows_conn(
            conn, mark_rows, default_group_key=group_key,
            default_kind="duplicate")

    def _upsert_ai_cache_conn(self, conn, key: str, kind: str, model: str,
                              payload: dict) -> None:
        """事务内 upsert ai_cache（不得自行提交）；测试注入异常用此入口。"""
        conn.execute(
            "INSERT INTO ai_cache(key, kind, model, payload, created)"
            " VALUES(?,?,?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET kind=excluded.kind,"
            " model=excluded.model, payload=excluded.payload,"
            " created=excluded.created",
            (key, kind, model,
             json.dumps(payload, ensure_ascii=False, default=str),
             _now()))

    def replace_duplicate_marks(self, group_key: str, scope_rels: list,
                                mark_rows: list) -> dict:
        """单事务替换重复标记：删 group_key/scope 内旧行，插 mark_rows。"""
        with self.conn:
            return self._replace_duplicate_marks_conn(
                self.conn, group_key, scope_rels, mark_rows)

    def restore_marks_snapshot(self, mark_rows: list, group_key: str = "",
                               scope_rels: list = None) -> int:
        """单事务恢复重复标记快照（保留 status/created/decided_at 原字段）。"""
        with self.conn:
            return self._restore_marks_snapshot_conn(
                self.conn, mark_rows, group_key, scope_rels)

    def apply_dupkeep_adopt(self, key: str, model: str, payload: dict,
                            group_key: str, scope_rels: list,
                            mark_rows: list) -> None:
        """采用建议：替换 marks + upsert 决策行，单事务原子提交。"""
        with self.conn:
            self._replace_duplicate_marks_conn(
                self.conn, group_key, scope_rels, mark_rows)
            self._upsert_ai_cache_conn(
                self.conn, key, DECISION_KIND, model, payload)

    def save_dupkeep_decision(self, key: str, model: str,
                              payload: dict) -> None:
        """只 upsert 决策行（忽略/不恢复 marks 的撤销），单事务。"""
        with self.conn:
            self._upsert_ai_cache_conn(
                self.conn, key, DECISION_KIND, model, payload)

    def undo_dupkeep_decision(self, key: str, model: str, payload: dict,
                              restore_group_key: str = "",
                              mark_snapshot: list = None) -> None:
        """撤销决策：单事务 upsert 决策行；有快照时先原子恢复 marks。

        旧 v2.4 接口（仅兼容保留）；v2.6 起决策写入 decision_log。
        """
        with self.conn:
            if mark_snapshot is not None:
                self._restore_marks_snapshot_conn(
                    self.conn, mark_snapshot, restore_group_key, None)
            self._upsert_ai_cache_conn(
                self.conn, key, DECISION_KIND, model, payload)

    # ---------------- v2.6 统一决策账本 decision_log ----------------
    _ORIGINAL_DECISION_KINDS = (
        "mark_keep", "mark_ignore", "mark_pending",
        "ai_dupkeep_adopt", "ai_dupkeep_ignore")

    @staticmethod
    def _parse_decision_row(row) -> dict:
        if row is None:
            return None
        d = dict(row)
        for k, out in (("before_json", "before"), ("after_json", "after")):
            try:
                parsed = json.loads(d.get(k) or "{}")
            except (TypeError, ValueError):
                parsed = {}
            d[out] = parsed if isinstance(parsed, dict) else {}
        d["undone"] = 1 if int(d.get("undone") or 0) else 0
        d["undo_of"] = int(d.get("undo_of") or 0)
        d["id"] = int(d["id"])
        d["batch_id"] = int(d["batch_id"] or 0)
        return d

    def _insert_decision_conn(self, conn, batch_id: int, kind: str,
                              subject: str, rel_path: str = "",
                              before: dict = None, after: dict = None,
                              note: str = "", undo_of: int = 0,
                              ts: str = None) -> int:
        """事务内追加一条决策回执（不得自行提交；测试可注入异常）。"""
        cur = conn.execute(
            "INSERT INTO decision_log(batch_id, ts, kind, subject, rel_path,"
            " before_json, after_json, undone, undo_of, note)"
            " VALUES(?,?,?,?,?,?,?,0,?,?)",
            (int(batch_id), ts or _now(), str(kind), str(subject),
             str(rel_path or ""),
             json.dumps(before or {}, ensure_ascii=False, default=str),
             json.dumps(after or {}, ensure_ascii=False, default=str),
             int(undo_of), str(note or "")))
        return int(cur.lastrowid)

    def append_decision(self, batch_id: int, kind: str, subject: str,
                        rel_path: str = "", before: dict = None,
                        after: dict = None, note: str = "",
                        undo_of: int = 0, ts: str = None) -> int:
        with self.conn:
            return self._insert_decision_conn(
                self.conn, batch_id, kind, subject, rel_path, before, after,
                note, undo_of, ts)

    def get_decision(self, entry_id: int) -> dict:
        row = self.conn.execute(
            "SELECT * FROM decision_log WHERE id=?",
            (int(entry_id),)).fetchone()
        return self._parse_decision_row(row)

    def _get_decision_conn(self, conn, entry_id: int) -> dict:
        row = conn.execute(
            "SELECT * FROM decision_log WHERE id=?",
            (int(entry_id),)).fetchone()
        return self._parse_decision_row(row)

    def list_decisions(self, batch_id: int = None, subject: str = None,
                       kind: str = None, undone: int = None,
                       order_desc: bool = False,
                       limit: int = None) -> list:
        conds, args = [], []
        if batch_id is not None:
            conds.append("batch_id=?")
            args.append(int(batch_id))
        if subject is not None:
            conds.append("subject=?")
            args.append(str(subject))
        if kind is not None:
            if isinstance(kind, (list, tuple, set)):
                ks = [str(k) for k in kind]
                if not ks:
                    return []
                conds.append("kind IN (%s)" % ",".join("?" for _ in ks))
                args.extend(ks)
            else:
                conds.append("kind=?")
                args.append(str(kind))
        if undone is not None:
            conds.append("undone=?")
            args.append(1 if undone else 0)
        sql = "SELECT * FROM decision_log"
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY id " + ("DESC" if order_desc else "ASC")
        if limit is not None:
            sql += " LIMIT ?"
            args.append(int(limit))
        rows = self.conn.execute(sql, args).fetchall()
        return [self._parse_decision_row(r) for r in rows]

    def mark_decision_undone(self, entry_id: int, undo_entry_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE decision_log SET undone=1, undo_of=? WHERE id=?",
                (int(undo_entry_id), int(entry_id)))

    def latest_active_original_decision(self, subject: str) -> dict:
        rows = self.conn.execute(
            "SELECT * FROM decision_log WHERE subject=? AND undone=0"
            " AND kind IN ('ai_dupkeep_adopt','ai_dupkeep_ignore')"
            " ORDER BY id DESC LIMIT 1", (str(subject),)).fetchall()
        return self._parse_decision_row(rows[0]) if rows else None

    def effective_dupkeep_override(self, group_key: str) -> str:
        row = self.conn.execute(
            "SELECT after_json FROM decision_log WHERE subject=? AND undone=0"
            " AND kind='ai_dupkeep_adopt' ORDER BY id DESC LIMIT 1",
            (str(group_key),)).fetchone()
        if row is None:
            return ""
        try:
            data = json.loads(row["after_json"] or "{}")
        except (TypeError, ValueError):
            return ""
        return str((data or {}).get("override_keep_rel") or "")

    def apply_mark_decisions_batch(self, batch_id: int,
                                   decisions: list) -> dict:
        """批量写 decision_log + 更新 marks，单连接单事务；失败整批回滚。

        decisions: [(mark_id, status), ...]；status 为 keep/ignored/pending。
        """
        kind_map = {"keep": "mark_keep", "ignored": "mark_ignore",
                    "pending": "mark_pending"}
        norm = []
        for item in decisions or []:
            try:
                mid, status = item
                mid = int(mid)
            except (TypeError, ValueError):
                continue
            if status not in kind_map:
                raise ValueError(f"非法标记状态: {status!r}")
            norm.append((mid, status))
        entries, skipped = [], []
        with self.conn:
            conn = self.conn
            for mid, status in norm:
                kind = kind_map[status]
                row = conn.execute(
                    "SELECT * FROM marks WHERE id=?", (mid,)).fetchone()
                if row is None:
                    skipped.append(mid)
                    continue
                old_status = str(row["status"] or "pending")
                old_decided = str(row["decided_at"] or "")
                rel = str(row["rel_path"] or "")
                now = _now()
                conn.execute(
                    "UPDATE marks SET status=?, decided_at=? WHERE id=?",
                    (status, now, mid))
                before = {"mark_id": mid, "status": old_status,
                          "decided_at": old_decided, "rel_path": rel,
                          "kind": str(row["kind"] or "")}
                after = {"mark_id": mid, "status": status,
                         "decided_at": now, "rel_path": rel,
                         "kind": str(row["kind"] or "")}
                did = self._insert_decision_conn(
                    conn, batch_id, kind, str(mid), rel,
                    before, after,
                    note=f"标记 {mid}: {old_status} → {status}")
                entries.append({"decision_id": did, "mark_id": mid,
                                "rel_path": rel, "kind": kind})
        return {"updated": len(entries), "entry_ids":
                [e["decision_id"] for e in entries],
                "entries": entries, "skipped": skipped}

    def apply_mark_decisions_with_log(self, batch_id: int, mark_ids: list,
                                      status: str) -> dict:
        """写 decision_log + 更新 marks，单连接单事务；任何失败整批回滚。"""
        return self.apply_mark_decisions_batch(
            batch_id, [(mid, status) for mid in (mark_ids or [])])

    def apply_dupkeep_adopt_with_log(self, batch_id: int, subject: str,
                                     before: dict, after: dict,
                                     group_key: str, scope_rels: list,
                                     mark_rows: list) -> int:
        """采用 AI 保留建议：单事务替换 marks + 追加 ai_dupkeep_adopt 回执。"""
        with self.conn:
            self._replace_duplicate_marks_conn(
                self.conn, group_key, scope_rels, mark_rows)
            return self._insert_decision_conn(
                self.conn, batch_id, "ai_dupkeep_adopt", subject,
                str(after.get("keep_filename") or ""), before, after,
                note="采用 AI 保留建议")

    def apply_dupkeep_ignore_with_log(self, batch_id: int, subject: str,
                                      before: dict, after: dict) -> int:
        """忽略 AI 保留建议：单事务追加 ai_dupkeep_ignore 回执（不动 marks）。"""
        with self.conn:
            return self._insert_decision_conn(
                self.conn, batch_id, "ai_dupkeep_ignore", subject,
                str(after.get("keep_filename") or ""), before, after,
                note="忽略 AI 保留建议")

    @staticmethod
    def _mark_kind(kind: str) -> bool:
        return kind in ("mark_keep", "mark_ignore", "mark_pending")

    def _decision_state_matches_after_conn(self, conn, row: dict) -> tuple:
        """检查对象当前状态是否仍等于该条目的 after_json。"""
        kind = row["kind"]
        subject = row["subject"]
        if self._mark_kind(kind):
            try:
                mid = int(subject)
            except (TypeError, ValueError):
                return False, "标记编号非法"
            m = conn.execute(
                "SELECT status FROM marks WHERE id=?", (mid,)).fetchone()
            if m is None:
                return False, "标记已不存在"
            want = str(row["after"].get("status") or "")
            if str(m["status"] or "") != want:
                return False, f"标记状态已变为 {m['status']}，不能自动撤销"
            return True, ""
        if kind == "ai_dupkeep_adopt":
            if not isinstance(row["before"].get("marks_snapshot"), list):
                return False, "缺少标记快照，拒绝自动撤销"
            latest = self.latest_active_original_decision(subject)
            if latest is None or int(latest["id"]) != int(row["id"]):
                return False, "决定已被后续操作改变（跳过）"
            eff_row = conn.execute(
                "SELECT after_json FROM decision_log WHERE subject=?"
                " AND undone=0 AND kind='ai_dupkeep_adopt'"
                " ORDER BY id DESC LIMIT 1", (subject,)).fetchone()
            try:
                eff = str((json.loads(eff_row["after_json"] or "{}")
                           if eff_row else {}).get("override_keep_rel") or "")
            except (TypeError, ValueError):
                eff = ""
            want = str(row["after"].get("override_keep_rel") or "")
            if eff != want:
                return False, f"当前保留项已变为 {eff or '空'}，不能自动撤销"
            return True, ""
        if kind == "ai_dupkeep_ignore":
            latest = self.latest_active_original_decision(subject)
            if latest is None or int(latest["id"]) != int(row["id"]):
                return False, "决定已被后续操作改变（跳过）"
            return True, ""
        return False, "未知决定类型"

    def decision_undo_check(self, entry_id: int) -> tuple:
        row = self.get_decision(entry_id)
        if row is None:
            return False, "决策条目不存"
        if row["undone"]:
            return False, "该决定已撤销"
        if row["kind"] in self._ORIGINAL_DECISION_KINDS:
            return self._decision_state_matches_after_conn(self.conn, row)
        if row["kind"] == "undo":
            return self.decision_redo_check(entry_id)
        if row["kind"] == "redo":
            undo_row = self.get_decision(row["undo_of"])
            original_id = int(undo_row["undo_of"]) if undo_row else 0
            orig = self.get_decision(original_id) if original_id else None
            if orig is None:
                return False, "找不到对应的原始决定"
            if orig["undone"]:
                return False, "原始决定已撤销"
            return self._decision_state_matches_after_conn(self.conn, orig)
        return False, "未知决定类型"

    def decision_redo_check(self, entry_id: int) -> tuple:
        row = self.get_decision(entry_id)
        if row is None:
            return False, "决策条目不存"
        if row["undone"]:
            return False, "该撤销条目已再次撤销"
        if row["kind"] != "undo":
            return False, "只有撤销条目可通过重做反向撤销"
        orig = self.get_decision(row["undo_of"])
        if orig is None:
            return False, "找不到对应的原始决定"
        # 当前状态必须仍等于撤销后的状态（undo.after = original.before）
        kind = orig["kind"]
        subject = orig["subject"]
        if self._mark_kind(kind):
            try:
                mid = int(subject)
            except (TypeError, ValueError):
                return False, "标记编号非法"
            m = self.conn.execute(
                "SELECT status FROM marks WHERE id=?", (mid,)).fetchone()
            if m is None:
                return False, "标记已不存在"
            want = str(row["after"].get("status") or "")
            if str(m["status"] or "") != want:
                return False, f"标记状态已变为 {m['status']}，不能自动重做"
            return True, ""
        if kind == "ai_dupkeep_adopt":
            if not isinstance(orig["after"].get("marks_rows"), list):
                return False, "缺少重做所需标记快照，拒绝自动重做"
            if self.latest_active_original_decision(subject) is not None:
                return False, "已有新的决定，不能自动重做"
            return True, ""
        if kind == "ai_dupkeep_ignore":
            if self.latest_active_original_decision(subject) is not None:
                return False, "已有新的决定，不能自动重做"
            return True, ""
        return False, "该决定不可自动重做"

    def _undo_original_decision_conn(self, conn, undo_batch_id: int,
                                     row: dict) -> None:
        kind, subject, rel = row["kind"], row["subject"], row["rel_path"]
        before, after = row["after"], row["before"]
        if self._mark_kind(kind):
            mid = int(subject)
            conn.execute(
                "UPDATE marks SET status=?, decided_at=? WHERE id=?",
                (str(after.get("status") or "pending"),
                 str(after.get("decided_at") or ""), mid))
        elif kind == "ai_dupkeep_adopt":
            snap = after.get("marks_snapshot")
            if not isinstance(snap, list):
                raise RuntimeError("缺少标记快照")
            self._restore_marks_snapshot_conn(conn, snap, subject, None)
        undo_id = self._insert_decision_conn(
            conn, undo_batch_id, "undo", subject, rel, before, after,
            note=f"撤销 {kind}", undo_of=row["id"])
        conn.execute(
            "UPDATE decision_log SET undone=1, undo_of=? WHERE id=?",
            (undo_id, row["id"]))

    def undo_decision_entry(self, undo_batch_id: int,
                            entry_id: int) -> tuple:
        """撤销一条原始决定（单连接单事务）；状态不一致/缺快照拒绝。"""
        row = self.get_decision(entry_id)
        if row is None:
            return False, "决策条目不存"
        if row["undone"]:
            return False, "该决定已撤销"
        if row["kind"] == "undo":
            return self.redo_decision_entry(undo_batch_id, entry_id)
        if row["kind"] not in self._ORIGINAL_DECISION_KINDS + ("redo",):
            return False, "未知决定类型"
        ok, err = self.decision_undo_check(entry_id)
        if not ok:
            return False, err
        if row["kind"] == "redo":
            undo_row = self.get_decision(row["undo_of"])
            orig = (self.get_decision(undo_row["undo_of"])
                    if undo_row and undo_row.get("undo_of") else None)
            if orig is None:
                return False, "找不到对应的原始决定"
            try:
                with self.conn:
                    conn = self.conn
                    # 再撤销原决定：恢复 original.before 状态
                    if self._mark_kind(orig["kind"]):
                        conn.execute(
                            "UPDATE marks SET status=?, decided_at=? WHERE id=?",
                            (str(orig["before"].get("status") or "pending"),
                             str(orig["before"].get("decided_at") or ""),
                             int(orig["subject"])))
                    elif orig["kind"] == "ai_dupkeep_adopt":
                        snap = orig["before"].get("marks_snapshot")
                        if not isinstance(snap, list):
                            raise RuntimeError("缺少标记快照")
                        self._restore_marks_snapshot_conn(
                            conn, snap, orig["subject"], None)
                    new_undo = self._insert_decision_conn(
                        conn, undo_batch_id, "undo", orig["subject"],
                        orig["rel_path"], orig["after"], orig["before"],
                        note="再次撤销", undo_of=orig["id"])
                    conn.execute(
                        "UPDATE decision_log SET undone=1, undo_of=? WHERE id=?",
                        (new_undo, orig["id"]))
                    conn.execute(
                        "UPDATE decision_log SET undone=1, undo_of=? WHERE id=?",
                        (new_undo, row["id"]))
                return True, ""
            except Exception as exc:
                return False, f"撤销失败（已回滚）: {exc}"
        try:
            with self.conn:
                self._undo_original_decision_conn(
                    self.conn, undo_batch_id, row)
            return True, ""
        except Exception as exc:
            return False, f"撤销失败（已回滚）: {exc}"

    def redo_decision_entry(self, undo_batch_id: int,
                            entry_id: int) -> tuple:
        """撤销一条 undo 行 = 重做原决定（append-only 写 redo 行）。"""
        row = self.get_decision(entry_id)
        if row is None:
            return False, "决策条目不存"
        if row["undone"]:
            return False, "该撤销条目已再次撤销"
        if row["kind"] != "undo":
            return False, "只有撤销条目可重做"
        ok, err = self.decision_redo_check(entry_id)
        if not ok:
            return False, err
        orig = self.get_decision(row["undo_of"])
        kind, subject, rel = orig["kind"], orig["subject"], orig["rel_path"]
        try:
            with self.conn:
                conn = self.conn
                if self._mark_kind(kind):
                    conn.execute(
                        "UPDATE marks SET status=?, decided_at=? WHERE id=?",
                        (str(orig["after"].get("status") or "pending"),
                         str(orig["after"].get("decided_at") or ""),
                         int(subject)))
                elif kind == "ai_dupkeep_adopt":
                    mark_rows = orig["after"].get("marks_rows")
                    if not isinstance(mark_rows, list):
                        raise RuntimeError("缺少重做所需标记快照")
                    scope = orig["after"].get("marks_scope_rels") or []
                    self._restore_marks_snapshot_conn(
                        conn, mark_rows, subject, scope)
                # 重新激活原决定；撤销行标记已再次撤销
                conn.execute(
                    "UPDATE decision_log SET undone=0 WHERE id=?",
                    (orig["id"],))
                redo_id = self._insert_decision_conn(
                    conn, undo_batch_id, "redo", subject, rel,
                    row["after"], row["before"],
                    note=f"重做 {kind}", undo_of=row["id"])
                conn.execute(
                    "UPDATE decision_log SET undone=1, undo_of=? WHERE id=?",
                    (redo_id, row["id"]))
            return True, ""
        except Exception as exc:
            return False, f"重做失败（已回滚）: {exc}"
