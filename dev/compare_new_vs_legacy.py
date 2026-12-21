#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 验收：新引擎 vs 旧脚本 逐字段比对（决策 3 的强制验证）

规则：
- FLAC 等非 WAV 文件：新引擎所有数值字段必须与旧脚本一致（容差 1e-4），
  判定/评分/原因必须完全相同 —— 这是 numpy 向量化不改变口径的证明。
- WAV 文件：旧脚本存在频率轴 bug（直读 44.1k 但频率轴按 48k 算），
  新引擎统一转码后结果为修复值，差异属预期，单独标注不判 FAIL。
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 旧脚本以命令名调用 ffmpeg/ffprobe，需要 PATH 可见
os.environ['PATH'] = r"C:\ProgramData\chocolatey\bin" + os.pathsep \
    + os.environ.get('PATH', '')
try:
    from core.ffmpeg_locator import find_ffmpeg
    _FFMPEG_FOUND = find_ffmpeg()
    if _FFMPEG_FOUND:
        os.environ['PATH'] = (str(Path(_FFMPEG_FOUND).parent) + os.pathsep
                              + os.environ.get('PATH', ''))
except Exception:  # 定位失败不阻断导入，合成时再报明确错误
    _FFMPEG_FOUND = ""

LEGACY_PATH = ROOT / "dev" / "legacy" / "audio_compare_多进程并行版.py"
SAMPLES = [
    ROOT / "samples" / "ALL RED (Explicit) - Playboi Carti_EM_真无损.flac",
    ROOT / "samples" / "Because I Hear You - Toe_假无损.flac",
    ROOT / "samples" / "music-sample-44100hz-16bit.wav",
    ROOT / "samples" / "music-sample-96000hz-24bit.flac",
]

spec = importlib.util.spec_from_file_location("legacy_audio_compare",
                                              LEGACY_PATH)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)

from core.analyzer import analyze_file  # noqa: E402

NUM_TOL = 1e-4

from collections import namedtuple
import struct
import wave as _wave_mod

_WaveParams = namedtuple("_WaveParams",
                         "nchannels sampwidth framerate nframes comptype compname")


class _ExtensibleWaveReader:
    """只读 WAV 读取器：兼容 ffmpeg 写出的 WAVE_FORMAT_EXTENSIBLE(65534)。

    legacy 脚本用 Python 3.11 的 wave.open 读自己转出的 32bit PCM WAV，
    新 ffmpeg 会写扩展格式标签，wave 模块会抛 unknown format: 65534。
    这里只补读取层，不改 legacy 的任何计算口径。
    """

    def __init__(self, path):
        data = Path(path).read_bytes()
        if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            raise ValueError("不是 RIFF/WAVE 文件")
        pos = 12
        fmt = None
        audio = b""
        while pos + 8 <= len(data):
            cid = data[pos:pos + 4]
            size = struct.unpack_from("<I", data, pos + 4)[0]
            body = data[pos + 8:pos + 8 + size]
            if cid == b"fmt ":
                fmt = body
            elif cid == b"data":
                audio = body
            pos += 8 + size + (size & 1)
        if fmt is None or len(fmt) < 16:
            raise ValueError("WAV 缺少 fmt 块")
        tag, nch, rate, _br, align, bits = struct.unpack_from("<HHIIHH", fmt, 0)
        if tag == 0xFFFE and len(fmt) >= 40:
            tag = struct.unpack_from("<H", fmt, 24)[0]
        if tag != 1:
            raise ValueError(f"不支持的 WAV 编码格式: {tag}")
        self._params = _WaveParams(nch, max(1, bits // 8), rate,
                                   len(audio) // max(1, align), "NONE",
                                   "not compressed")
        self._audio = audio
        self._pos = 0

    def getparams(self):
        return self._params

    def readframes(self, n):
        nbytes = max(0, int(n)) * self._params.nchannels * self._params.sampwidth
        out = self._audio[self._pos:self._pos + nbytes]
        self._pos += len(out)
        return out

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


_WAVE_OPEN_ORIG = _wave_mod.open


def _wave_open_compat(path, mode="rb"):
    try:
        return _WAVE_OPEN_ORIG(path, mode)
    except Exception as exc:
        if "unknown format" in str(exc).lower():
            return _ExtensibleWaveReader(path)
        raise


_original_wave_open = legacy.wave.open
legacy.wave.open = _wave_open_compat


def run_legacy(filepath: str) -> dict:
    a = legacy.AudioAnalyzer(filepath)
    try:
        r = a.analyze()
        r['score'] = legacy.score_quality(r)
        return r
    finally:
        a.cleanup()


def cmp_field(name, old, new, tol=NUM_TOL):
    if isinstance(old, float) or isinstance(new, float):
        diff = abs(float(old) - float(new))
        ok = diff <= tol
        return ok, f"{old!r} vs {new!r} (diff={diff:.2e})"
    ok = old == new
    return ok, f"{old!r} vs {new!r}"


def compare_one(path: Path) -> bool:
    is_wav = path.suffix.lower() == '.wav'
    print(f"\n{'=' * 74}\n样本: {path.name}"
          f"{'  [WAV：旧脚本有频率轴 bug，差异为预期修复]' if is_wav else ''}")

    t0 = time.perf_counter()
    old = run_legacy(str(path))
    t1 = time.perf_counter()
    new = analyze_file(str(path), analyze_seconds=30)
    t2 = time.perf_counter()
    print(f"耗时: 旧脚本 {t1 - t0:.2f}s | 新引擎 {t2 - t1:.2f}s")

    checks = []
    mo, mn = old['meta'], new['meta']
    for k in ('sample_rate', 'bit_depth', 'channels', 'codec', 'bitrate'):
        checks.append((f"meta.{k}", *cmp_field(k, mo.get(k), mn.get(k))))
    for k in ('-40dB', '-60dB', '-80dB'):
        checks.append((f"cutoffs[{k}]",
                       *cmp_field(k, old['cutoffs'][k], new['cutoffs'][k])))
    checks.append(("cliff", *cmp_field("cliff", old['cliff'], new['cliff'])))
    checks.append(("cliff_freq",
                   *cmp_field("cliff_freq", old['cliff_freq'],
                              new['cliff_freq'])))
    checks.append(("dr", *cmp_field("dr", old['dr'], new['dr'])))
    checks.append(("correlation",
                   *cmp_field("correlation", old['correlation'],
                              new['correlation'])))
    checks.append(("peak", *cmp_field("peak", old['peak'], new['peak'])))
    checks.append(("fake_lossless",
                   *cmp_field("fake", old['fake_lossless'],
                              new['fake_lossless'])))
    checks.append(("fake_reasons",
                   *cmp_field("reasons", old['fake_reasons'],
                              new['fake_reasons'])))
    checks.append(("score",
                   *cmp_field("score", old['score'], new['score'], tol=0)))

    all_ok = True
    for name, ok, detail in checks:
        if is_wav and not ok:
            tag = "DIFF(预期)"
        elif not ok:
            tag = "FAIL"
            all_ok = False
        else:
            tag = "OK"
        print(f"  [{tag:9s}] {name:16s} {detail}")

    verdict = "PASS" if all_ok else ("PASS(WAV修复差异)" if is_wav else "FAIL")
    print(f"  → {verdict}")
    return all_ok or is_wav


def build_synthetic_samples(out_dir=None, ffmpeg: str = "") -> list:
    """用 ffmpeg 现场合成 4 个对比样本（v2.2.0 小修包）。

    不再依赖本地 samples/ 目录：宽频粉噪真无损 44.1k/16bit FLAC、
    96k/24bit FLAC、同源 WAV，以及先压 128k MP3 再解码成 FLAC 的假无损。
    """
    out = Path(out_dir or tempfile.mkdtemp(prefix="compare_synth_"))
    out.mkdir(parents=True, exist_ok=True)
    ff = ffmpeg or _FFMPEG_FOUND
    if not ff:
        raise RuntimeError("未找到 ffmpeg，无法合成对比样本")

    def run(args):
        r = subprocess.run(
            [ff, "-hide_banner", "-loglevel", "error", "-y", *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg 失败: {(r.stderr or '').strip()[:300]}")

    pink = "anoisesrc=color=pink:duration=6:sample_rate=44100:amplitude=0.3"
    true_flac = out / "synth_true_44100.flac"
    run(["-f", "lavfi", "-i", pink, "-c:a", "flac",
         "-sample_fmt", "s16", str(true_flac)])
    hi_flac = out / "synth_true_96000.flac"
    run(["-f", "lavfi", "-i",
         "anoisesrc=color=pink:duration=6:sample_rate=96000:amplitude=0.3",
         "-c:a", "flac", "-sample_fmt", "s32", str(hi_flac)])
    wav = out / "synth_44100.wav"
    run(["-f", "lavfi", "-i", pink, "-c:a", "pcm_s16le", str(wav)])
    mp3 = out / "_synth_fake_src.mp3"
    run(["-f", "lavfi", "-i", pink, "-c:a", "libmp3lame",
         "-b:a", "128k", str(mp3)])
    fake_flac = out / "synth_fake.flac"
    run(["-i", str(mp3), "-c:a", "flac", str(fake_flac)])
    try:
        mp3.unlink()
    except OSError:
        pass
    return [true_flac, fake_flac, wav, hi_flac]


def main() -> int:
    samples = list(SAMPLES)
    if not all(p.is_file() for p in samples):
        missing = [p.name for p in samples if not p.is_file()]
        print(f"本地 samples/ 缺少 {len(missing)} 个样本，改用 ffmpeg 现场合成样本")
        try:
            samples = build_synthetic_samples()
        except Exception as exc:
            print(f"合成样本失败: {exc}")
            return 1
    print(f"新引擎 vs 旧脚本 逐字段比对（{len(samples)} 样本）")
    ok = True
    for p in samples:
        if not p.is_file():
            print(f"缺少样本: {p}")
            ok = False
            continue
        try:
            ok = compare_one(p) and ok
        except Exception as exc:
            print(f"样本 {p.name} 比对异常: {exc}")
            ok = False
    print(f"\n{'=' * 74}\n总体: {'全部通过' if ok else '存在 FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
