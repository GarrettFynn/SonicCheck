#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.2.0 小修包回归（5a）

覆盖：CLI 输出容错（控制台失效不再抛 OSError）、对比脚本合成样本。
歌单口径 B 的回归在 tests/test_defect_fixes.py 第 3 节。
运行: python tests/test_v22_small.py
"""

import importlib.util
import io
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def main():
    import main as entry

    tmp = Path(tempfile.mkdtemp(prefix="v22_small_"))

    print("1. CLI 输出容错（_SafeStream）")
    class Broken:
        def write(self, s):
            raise OSError(22, "Invalid argument")

        def flush(self):
            raise OSError(22, "Invalid argument")

    log = tmp / "cli.log"
    st = entry._SafeStream(Broken(), log)
    text = "进度 1/2\n"
    n = st.write(text)
    check("写入失败不抛异常且返回长度", n == len(text))
    check("失败内容回落 cli 日志",
          log.is_file() and "进度 1/2" in log.read_text(encoding="utf-8"))
    st.flush()
    check("flush 失败不抛异常", True)

    healthy = io.StringIO()
    log2 = tmp / "unused.log"
    st2 = entry._SafeStream(healthy, log2)
    st2.write("ok\n")
    st2.flush()
    check("正常流透传", healthy.getvalue() == "ok\n" and not log2.exists())

    print("2. 对比脚本自带合成样本")
    spec = importlib.util.spec_from_file_location(
        "compare_new_vs_legacy", ROOT / "dev" / "compare_new_vs_legacy.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from core.ffmpeg_locator import find_ffmpeg
    if find_ffmpeg():
        samples = mod.build_synthetic_samples(tmp / "synth")
        check("合成 4 个样本",
              len(samples) == 4
              and all(p.is_file() and p.stat().st_size > 1000 for p in samples))
        check("样本类型：真无损 / 假无损 / WAV / 高码率 FLAC",
              [p.suffix.lower() for p in samples]
              == [".flac", ".flac", ".wav", ".flac"])
        check("样本文件名可辨识",
              any("fake" in p.name for p in samples)
              and any(".wav" == p.suffix.lower() for p in samples))
    else:
        print("  - 未找到 ffmpeg，跳过合成样本用例")

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()