#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多曲库 / 介质驾驶舱 / 便携模式 core 回归（v2.3.0 C1）

覆盖：配置目录与便携指针、ai_config 动态路径、注册表增删去重/损坏容错、
只读健康卡（在线/未扫描/损坏）、跨库查歌（命中/离线/错误/限额/不写库）。
运行: python tests/test_library_cockpit.py
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 隔离本机配置目录（必须在导入 core.user_paths 之前）
_CFG_BASE = Path(tempfile.mkdtemp(prefix="cockpit_cfg_"))
os.environ["SONICCHECK_CONFIG_DIR"] = str(_CFG_BASE)

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _metrics(title="歌", artist="人", album="专辑", fmt="FLAC",
             duration=180.0):
    return {
        "meta": {"filename": "a.flac", "format": fmt, "sample_rate": 44100,
                 "bit_depth": 16, "duration": duration, "title": title,
                 "artist": artist, "album": album},
        "cutoffs": {"-60dB": 19500.0},
        "cliff": False, "cliff_freq": 0.0, "dr": 11.5, "correlation": 0.3,
        "peak": -2.0, "fake_lossless": False, "fake_reasons": [],
        "insufficient": False, "upscale_hint": "", "score": 88.0,
    }


def _seed_db(root: Path, tracks: list):
    from core.library_db import LibraryDB
    db = LibraryDB(str(root)).open()
    for rel, fake, title, artist in tracks:
        m = _metrics(title=title, artist=artist)
        m["meta"]["filename"] = Path(rel).name
        db.upsert_track(rel_path=rel, size=1234, mtime=1700000000.5,
                        quick_hash="h", engine_version=1, analyze_seconds=30,
                        is_fake=fake, insufficient=False, score=72.0,
                        fake_reasons=[], metrics=m, spectrum=b"")
    if tracks:
        db.upsert_mark(tracks[0][0], "fake_lossless", "high", "测试标记")
    db.close()


def main():
    from core import ai_config
    from core.cockpit import collect_cockpit, query_across_libraries
    from core.library_db import LibraryDB
    from core.library_registry import (is_registered, list_libraries,
                                       load_registry, register_library,
                                       unregister_library)
    from core.user_paths import (active_config_dir, base_config_dir,
                                 config_location_label, disable_portable,
                                 enable_portable, portable_config_dir,
                                 portable_root)

    tmp = Path(tempfile.mkdtemp(prefix="cockpit_"))
    lib1 = tmp / "曲库一"
    lib2 = tmp / "曲库二"
    lib3 = tmp / "损坏库"
    for d in (lib1, lib2, lib3):
        d.mkdir()

    print("1. 配置目录与便携模式")
    check("SONICCHECK_CONFIG_DIR 隔离生效",
          base_config_dir() == _CFG_BASE
          and active_config_dir() == _CFG_BASE)
    check("初始未启用便携模式", portable_root() == "")
    ok, note = enable_portable(str(lib1))
    cfg1 = portable_config_dir(lib1)
    check("启用便携成功且写入 <库>/.soniccheck/config/",
          ok and cfg1.is_dir()
          and (cfg1 / "portable.json").is_file()
          and (_CFG_BASE / "portable_root.txt").is_file(), note)
    check("active_config_dir 切到便携目录",
          active_config_dir() == cfg1 and portable_root() == str(lib1.resolve()))
    check("便携模式标签展示路径",
          "便携" in config_location_label() and str(cfg1) in config_location_label())

    # ai_config 随 active_config_dir 走
    base_cfg = ai_config.AIConfig(base_url="https://base.example/v1",
                                  model="base-model", enabled=True)
    ok_save, _ = ai_config.save(base_cfg, _CFG_BASE / "ai_config.json")
    check("本机配置落盘", ok_save)
    # 重开便携：已存在的目标不覆盖；此时便携已启用，先在便携里写一份
    port_cfg = ai_config.AIConfig(base_url="https://port.example/v1",
                                  model="port-model", enabled=True)
    ai_config.save(port_cfg)
    check("便携模式下 ai_config 写进 U 盘配置",
          (cfg1 / "ai_config.json").is_file()
          and ai_config.load().model == "port-model")
    ok_off, _ = disable_portable()
    check("关闭便携模式后回到本机配置",
          ok_off and portable_root() == ""
          and active_config_dir() == _CFG_BASE
          and ai_config.load().model == "base-model")
    check("关闭便携不删 U 盘里的配置",
          (cfg1 / "ai_config.json").is_file())
    ok_bad, _ = enable_portable(str(tmp / "不存在"))
    check("不存在的目录不能启用便携", not ok_bad)
    # 启用时从本机复制现有配置（libraries.json / ai_config.json）
    (_CFG_BASE / "libraries.json").write_text('{"version":1,"libraries":[]}',
                                               encoding="utf-8")
    ok_again, _ = enable_portable(str(lib1))
    check("再次启用会复制本机配置且保留已有便携配置",
          ok_again and (cfg1 / "libraries.json").is_file()
          and ai_config.load().model == "port-model")
    disable_portable()

    print("2. 多盘注册表")
    reg = tmp / "registry.json"
    ok, note = register_library(str(lib1), "移动硬盘", path=reg)
    check("登记曲库成功", ok and is_registered(str(lib1), path=reg), note)
    register_library(str(lib2), path=reg)
    register_library(str(lib1), "改名后的盘", path=reg)
    libs = list_libraries(path=reg)
    check("重复登记去重且更新名称", len(libs) == 2
          and libs[0]["root"] == str(lib1.resolve())
          and libs[0]["name"] == "改名后的盘", str(libs))
    check("未登记路径为 False",
          not is_registered(str(tmp / "other"), path=reg))
    check("不存在的目录拒绝登记",
          not register_library(str(tmp / "nope"), path=reg)[0])
    bad = tmp / "bad_registry.json"
    bad.write_text("{不是 JSON", encoding="utf-8")
    check("损坏注册表当空表读取不抛错",
          load_registry(path=bad)["libraries"] == [])
    check("移除登记只动注册表",
          unregister_library(str(lib2), path=reg)
          and len(list_libraries(path=reg)) == 1)
    check("移除不存在条目返回 False",
          not unregister_library(str(tmp / "nope"), path=reg))

    print("3. 只读健康卡")
    _seed_db(lib1, [("周杰伦/晴天.flac", False, "晴天", "周杰伦"),
                    ("bad/夜曲.flac", True, "夜曲", "周杰伦")])
    h1 = LibraryDB.read_health(str(lib1))
    check("健康卡统计曲目/假无损/待处理/上次校验",
          h1["has_db"] and h1["ok"] and h1["tracks"] == 2
          and h1["fake"] == 1 and h1["pending"] == 1
          and bool(h1["last_checked"]), str(h1))
    h2 = LibraryDB.read_health(str(lib2))
    check("未扫描库：has_db False 且不创建 .soniccheck",
          not h2["has_db"] and h2["ok"]
          and not (lib2 / ".soniccheck").exists())
    (lib3 / ".soniccheck").mkdir()
    (lib3 / ".soniccheck" / "library.db").write_bytes(b"not sqlite" * 100)
    h3 = LibraryDB.read_health(str(lib3))
    check("损坏库返回 ok=False 可读错误", not h3["ok"] and h3["error"])

    print("4. 跨库查歌（只读）")
    hits = LibraryDB.read_search(str(lib1), "晴天")
    check("按歌名命中", len(hits) == 1 and hits[0]["artist"] == "周杰伦"
          and hits[0]["is_fake"] is False
          and hits[0]["path"].endswith("晴天.flac"), str(hits))
    check("按歌手命中两首",
          len(LibraryDB.read_search(str(lib1), "周杰伦")) == 2)
    check("按相对路径命中", len(LibraryDB.read_search(str(lib1), "bad/")) == 1)
    check("大小写不敏感", len(LibraryDB.read_search(str(lib1), "BAD/")) == 1)
    check("限额生效", len(LibraryDB.read_search(str(lib1), "周杰伦", limit=1)) == 1)
    check("空查询返回空", LibraryDB.read_search(str(lib1), "  ") == [])
    check("不存在的库返回空",
          LibraryDB.read_search(str(tmp / "missing"), "晴天") == [])

    print("5. 驾驶舱聚合与跨库查询结果")
    reg2 = tmp / "registry2.json"
    register_library(str(lib1), "曲库一", path=reg2)
    register_library(str(lib2), "曲库二", path=reg2)
    register_library(str(lib3), "损坏库", path=reg2)
    rows = collect_cockpit(registry_path=reg2, extra_roots=[tmp / "extra_dir"],
                           current_root=str(lib1))
    by_root = {r["root"]: r for r in rows}
    check("健康卡含已登记 3 库 + 当前额外库",
          len(rows) == 4 and str(lib1.resolve()) in by_root, str(list(by_root)))
    check("在线库状态/当前标记",
          by_root[str(lib1.resolve())]["status"] == "在线"
          and by_root[str(lib1.resolve())]["current"] is True
          and by_root[str(lib1.resolve())]["tracks"] == 2)
    check("未扫描库状态", by_root[str(lib2.resolve())]["status"] == "未扫描")
    check("损坏库状态", by_root[str(lib3.resolve())]["status"] == "读取失败")
    online_first = rows[0]["status"]
    check("在线库排最前", online_first == "在线", str([r["status"] for r in rows]))

    res = query_across_libraries("晴天", registry_path=reg2)
    check("跨库查歌找到所在库",
          len(res["results"]) == 1
          and res["results"][0]["library"] == "曲库一"
          and res["results"][0]["library_root"] == str(lib1.resolve()),
          str(res))
    check("记录已搜索/损坏库错误",
          len(res["searched"]) == 2 and len(res["errors"]) == 1
          and res["errors"][0]["name"] == "损坏库", str(res))
    # 离线库：登记后删除目录
    gone = tmp / "gone_lib"
    gone.mkdir()
    register_library(str(gone), "已拔出的盘", path=reg2)
    shutil.rmtree(gone)
    res2 = query_across_libraries("晴天", registry_path=reg2)
    check("离线库记入 offline 且不影响其他库命中",
          any(o["name"] == "已拔出的盘" for o in res2["offline"])
          and len(res2["results"]) == 1, str(res2))

    print("6. 额外目录（当前库未登记）也参与查歌")
    res3 = query_across_libraries("夜曲", registry_path=tmp / "empty.json",
                                  extra_roots=[str(lib1)])
    check("当前库未登记也能查",
          len(res3["results"]) == 1
          and res3["results"][0]["library"].endswith("（当前）")
          and res3["results"][0]["title"] == "夜曲", str(res3))

    # 清理环境变量
    os.environ.pop("SONICCHECK_CONFIG_DIR", None)
    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()