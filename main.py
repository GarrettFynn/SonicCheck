#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SonicCheck 入口：GUI 主流程 + CLI 无头扫描（V14-4）

CLI（不创建 QApplication，core 层本就 Qt-free）：
  python main.py --scan <目录> [--threads N] [--seconds N] [--out 路径]
                 [--fresh]
  python main.py --export-manifest <目录> [--out 清单路径]
  python main.py --verify <目标目录> --manifest <清单路径>

--out 支持 .csv（默认）与 .html（v1.3.0 报告）。默认参数与 GUI 严格
一致（分析 30 秒 / 8 线程），保证 CLI 与 GUI 对同一目录产出相同判定。
v2.1 批 0 起 CLI 与 GUI 共用曲库状态库缓存（<目录>/.soniccheck/library.db），
二次扫描只分析新文件；--fresh 强制全量重算。

退出码（v2.0.2 审查修复②）：0 成功 / 2 参数错误（argparse 标准） /
3 目录中没有音频文件 / 4 全部分析失败（0 行结果）；批 3 起追加
5 = 传输校验发现不一致（缺失 / 大小不符 / hash 不符）。

打包版是 --windowed（无控制台）：先 AttachConsole 接回调用方终端再
解析参数（argparse 的报错/帮助也能被看到）；双击启动（无父控制台）
时输出落 ~/.soniccheck/soniccheck_cli.log（不依赖 cwd 可写）。
"""

import sys
from pathlib import Path


def _attach_console() -> bool:
    """--windowed exe 下把 stdout/stderr 接回父控制台（win32 惯用法）。

    v2.0.2 审查修复：删除旧版 CreateFileW(句柄数字,…) 段——该调用把
    fd 数字当文件名指针传参（参数错误，实为访问违例，被 CPython 转
    OSError 后由 except 吞掉），真实可用的是 AttachConsole 之后直接
    open('CONOUT$')。"""
    if sys.platform != 'win32' or sys.stdout is not None:
        return sys.stdout is not None
    import ctypes
    kernel32 = ctypes.windll.kernel32
    if not kernel32.AttachConsole(0xFFFFFFFF):   # ATTACH_PARENT_PROCESS
        return False
    sys.stdout = open('CONOUT$', 'w', encoding='utf-8', buffering=1)
    sys.stderr = open('CONOUT$', 'w', encoding='utf-8', buffering=1)
    return True


class _SafeStream:
    """CLI 输出容错包装（v2.2.0 小修包）。

    --windowed exe 的 CLI 模式靠 AttachConsole 写父终端；父进程/终端中途
    消失后再写 CONOUT$ 会抛 OSError(22)。这里吞掉输出异常并把内容追加到
    ~/.soniccheck/soniccheck_cli.log，不再让 traceback 弹 Unhandled exception。
    """

    def __init__(self, inner, fallback_path=None):
        self._inner = inner
        self._fallback_path = (Path(fallback_path) if fallback_path
                               else Path.home() / ".soniccheck"
                               / "soniccheck_cli.log")
        self._fallback_failed = False

    def _fallback(self, text: str) -> None:
        if not text or self._fallback_failed:
            return
        try:
            self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._fallback_path, "a", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            self._fallback_failed = True

    def write(self, s):
        try:
            if self._inner is not None:
                return self._inner.write(s)
        except (OSError, ValueError):
            pass
        self._fallback(str(s))
        return len(s)

    def flush(self):
        try:
            if self._inner is not None:
                self._inner.flush()
                return
        except (OSError, ValueError):
            pass
        self._fallback("")

    def __getattr__(self, name):
        if self._inner is None:
            raise AttributeError(name)
        return getattr(self._inner, name)


def _install_safe_stdio(fallback_path=None) -> None:
    """把 CLI 的 stdout/stderr 包成容错流（幂等）"""
    log_path = (Path(fallback_path) if fallback_path
                else Path.home() / ".soniccheck" / "soniccheck_cli.log")
    if not isinstance(sys.stdout, _SafeStream):
        sys.stdout = _SafeStream(sys.stdout, log_path)
    if not isinstance(sys.stderr, _SafeStream):
        sys.stderr = _SafeStream(sys.stderr, log_path)


def _range_int(lo: int, hi: int, what: str):
    """argparse type：范围校验（v2.0.2 审查修复②——此前 --threads 0
    直接 ValueError、--seconds 0 把全库误判成假无损且退出码仍为 0）"""
    import argparse

    def parse(text: str) -> int:
        try:
            v = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f'{what}必须是整数: {text!r}')
        if not lo <= v <= hi:
            raise argparse.ArgumentTypeError(
                f'{what}须在 {lo}~{hi} 之间，当前 {v}')
        return v
    return parse


def _app_version() -> str:
    """版本号从源码 APP_VERSION 读取（与 CI build.yml 同一口径，P-004）

    打包版没有 main_window.py 源码 → 返回空串（清单里的 tool_version
    为空，不影响校验）。
    """
    try:
        src = (Path(__file__).resolve().parent / "main_window.py").read_text(
            encoding="utf-8")
    except OSError:
        return ""
    for line in src.splitlines():
        if line.strip().startswith("APP_VERSION"):
            parts = line.split('"')
            if len(parts) >= 2:
                return parts[1]
    return ""


def run_export_manifest(args) -> int:
    """导出传输清单（批 3）：曲库状态库 → 清单 JSON + CSV 副本"""
    from core.library_db import LibraryDB
    from core.manifest import (build_manifest, manifest_summary,
                               write_manifest, write_manifest_csv)

    root = args.export_manifest
    try:
        db = LibraryDB(root).open()
    except Exception as exc:
        print(f"⚠ 曲库状态库不可用: {exc}")
        return 4
    try:
        manifest = build_manifest(db, root, tool_version=_app_version())
    except Exception as exc:
        print(f"清单生成失败: {exc}")
        return 4
    finally:
        db.close()
    if not manifest.get("files"):
        print(f"该文件夹没有已分析的文件，先扫描一次: {root}")
        return 3
    out = args.out or str(Path(root) / ".soniccheck" / "manifest.json")
    try:
        real = write_manifest(manifest, out)
        csv_real = write_manifest_csv(
            manifest, str(Path(real).with_suffix(".csv")))
    except OSError as exc:
        print(f"清单导出失败: {exc}")
        return 4
    print(f"传输清单已导出：{manifest_summary(manifest)} → {real}")
    print(f"CSV 副本：{csv_real}")
    return 0


def run_verify(args) -> int:
    """校验目标介质（批 3；只读，绝不修改目标目录里的任何文件）"""
    from core.manifest import ManifestError, read_manifest
    from core.verifier import format_report, verify

    try:
        manifest = read_manifest(args.manifest)
    except ManifestError as exc:
        print(str(exc))
        return 4
    target = Path(args.verify)
    if not target.is_dir():
        print(f"目标目录不存在或不可访问: {target}")
        return 4
    result = verify(manifest, str(target))
    print(format_report(result))
    return 0 if result.get("ok") else 5


def run_cli(args) -> int:
    """无头扫描：分析 → 导出。返回进程退出码。

    v2.1 批 0：接入曲库状态库（<目录>/.soniccheck/library.db），与 GUI
    同源缓存——两条路径对同一目录给出相同判定，且二次扫描只分析新文件。
    """
    import os
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from core.analyzer import ENGINE_VERSION, ScanCancelled, analyze_file
    from core.incremental import (DECISION_REUSE, cache_kwargs, decide,
                                  item_from_cache, quick_hash)
    from core.library_db import LibraryDB, to_rel
    from core.drm import channel_hint, inspect_drm
    from core.scanner import find_audio_files

    all_files, skipped_dirs = find_audio_files(args.scan)
    if skipped_dirs:
        print(f"⚠ {skipped_dirs} 个子目录无法访问，已跳过")
    # v2.2.0 D：DRM 文件只识别提示，不进入 analyzer 判定
    drm_entries = []
    files = []
    for fp in all_files:
        info = inspect_drm(fp)
        if info.is_drm:
            drm_entries.append((fp, info))
        else:
            files.append(fp)
    if drm_entries:
        print(f"DRM 保护：发现 {len(drm_entries)} 个受保护文件"
              "（不进入分析/评分，需官方 App 播放）")
        for fp, info in drm_entries:
            print(f"  DRM: {Path(fp).name} ← {info.reason}")
        print(f"  {channel_hint()}")
    if not files and not drm_entries:
        print(f"该文件夹（含子文件夹）中没有音频文件: {args.scan}")
        return 3
    if files:
        print(f"共 {len(files)} 个音频文件，线程 {args.threads}，"
              f"每首分析前 {args.seconds} 秒")

    db = None
    batch_id = 0
    # --fresh 只管「读不读缓存」，不管「写不写缓存」：重算的结果照样落库
    # （GUI 一直如此）。否则 --scan --fresh 之后库里没有数据，
    # 批 3 的 --export-manifest 会导不出清单。
    try:
        db = LibraryDB(args.scan).open()
    except Exception as exc:   # 库不可用 → 退化为全量分析，不挡任务
        print(f"⚠ 曲库状态库不可用，本次全量分析: {exc}")
        db = None
    fresh = bool(getattr(args, 'fresh', False))

    results = []
    todo = []
    hit = 0
    try:
        if db is not None:
            batch_id = db.begin_batch("scan")
        for fp in files:
            if db is None or fresh:
                todo.append(fp)
                continue
            rel = to_rel(db.root, fp)
            row = db.get_track(rel) if rel else None
            decision, _why, patch = decide(fp, row, ENGINE_VERSION, args.seconds)
            if decision == DECISION_REUSE:
                results.append(item_from_cache(fp, row).detail)
                hit += 1
                if rel and patch.get("mtime") is not None:
                    db.touch_track(rel, patch["mtime"])
                continue
            todo.append(fp)
        if hit:
            print(f"缓存命中 {hit} 首（未重跑分析），本次新分析 {len(todo)} 首")

        def _work(fp: str):
            # 缓存键取分析前的 stat：分析期间文件被改也不会配错
            st = os.stat(fp)
            data = analyze_file(fp, args.seconds)
            return (fp, data, int(st.st_size), round(float(st.st_mtime), 6),
                    quick_hash(fp))

        done = 0
        with ThreadPoolExecutor(max_workers=args.threads) as pool:
            futures = {pool.submit(_work, fp): fp for fp in todo}
            for fut in as_completed(futures):
                fp = futures[fut]
                try:
                    fp, data, size, mtime, qh = fut.result()
                    results.append(data)
                    if db is not None:
                        rel = to_rel(db.root, fp)
                        if rel and size > 0:
                            db.upsert_track(
                                rel_path=rel, size=size, mtime=mtime,
                                quick_hash=qh, engine_version=ENGINE_VERSION,
                                analyze_seconds=args.seconds,
                                **cache_kwargs(data))
                except ScanCancelled:
                    pass
                except Exception as exc:  # 单文件失败不中断整批
                    print(f"  ✗ {Path(fp).name}: {exc}")
                done += 1
                print(f"[{done}/{len(todo)}] 已处理",
                      end='\r' if done < len(todo) else '\n', flush=True)
        if db is not None and batch_id:
            db.end_batch(batch_id, f"共 {len(results)} 首，缓存命中 {hit} 首")
    finally:
        if db is not None:
            db.close()

    if not results and not drm_entries:
        print("全部文件分析失败，无结果可导出（检查 ffmpeg 是否可用）")
        return 4

    out = Path(args.out)
    results.sort(key=lambda r: r['filepath'].lower())

    class _Shim:   # 导出层吃 ResultItem 属性，CLI 用最小适配对象
        __slots__ = ('filename', 'stem', 'filepath', 'score', 'cutoff_60db',
                     'dr', 'is_fake', 'fake_reasons', 'status',
                     'error_message', 'detail')

    def _to_shim(r: dict) -> '_Shim':
        s = _Shim()
        s.filename = Path(r['filepath']).name
        s.stem = Path(r['filepath']).stem
        s.filepath = r['filepath']
        s.score = r['score']
        s.cutoff_60db = r['cutoffs']['-60dB']
        s.dr = r['dr']
        s.is_fake = r['fake_lossless']
        s.fake_reasons = r['fake_reasons']
        s.status = 'done'
        s.error_message = ''
        s.detail = r
        return s

    items = [_to_shim(r) for r in results]
    from models.result_item import STATUS_DRM
    for fp, info in drm_entries:
        p = Path(fp)
        s = _Shim()
        s.filename = p.name
        s.stem = p.stem
        s.filepath = str(p)
        s.score = 0.0
        s.cutoff_60db = 0.0
        s.dr = 0.0
        s.is_fake = False
        s.fake_reasons = []
        s.status = STATUS_DRM
        s.error_message = info.reason
        s.detail = {
            'drm_reason': info.reason,
            'drm_hint': channel_hint(),
            'meta': {'filename': p.name,
                     'format': (info.ext or p.suffix).lstrip('.').upper()},
        }
        items.append(s)
    try:
        if out.suffix.lower() == '.html':
            from core.html_report import export_html_report
            rows = export_html_report(items, args.scan, str(out))
        else:
            from core.csv_exporter import export_csv
            rows = export_csv(items, str(out))
    except OSError as exc:
        print(f"导出失败: {exc}")
        return 4
    fake_cnt = sum(1 for r in results if r['fake_lossless'])
    extra = f"，DRM 保护 {len(drm_entries)} 个（未评分）" if drm_entries else ""
    print(f"完成：{len(results)} 首（假无损 {fake_cnt}）{extra}，"
          f"已导出 {rows} 行 → {out}")
    return 0


def run_sentinel_cli(args) -> int:
    """CLI 新歌哨兵：检查目录新歌 → 写入待处理队列（只读音频）"""
    folder = Path(args.sentinel)
    if not folder.is_dir():
        print(f"目录不存在或不可访问: {folder}")
        return 4
    from core.sentinel import run_sentinel
    try:
        report = run_sentinel([str(folder)], str(folder),
                              dry_run=bool(args.sentinel_dry_run))
    except Exception as exc:
        print(f"新歌哨兵失败: {exc}")
        return 4
    print(report.summary())
    return 0


def _install_crash_log() -> None:
    """GUI 未捕获异常落盘 ~/.soniccheck/crash.log（v2.0.1）。

    --windowed 打包后 stderr 不可见，闪退（如 V20-2 漏搬方法的
    AttributeError）此前不留任何痕迹；钩子把 traceback 写文件并
    保留默认行为。CLI 分支不安装（异常直接打终端）。"""
    import traceback

    log_dir = Path.home() / '.soniccheck'

    def _hook(tp, val, tb) -> None:
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / 'crash.log', 'a', encoding='utf-8') as f:
                f.write(f"\n==== {__import__('datetime').datetime.now():%Y-%m-%d %H:%M:%S} ====\n")
                traceback.print_exception(tp, val, tb, file=f)
        except OSError:
            pass
        sys.__excepthook__(tp, val, tb)   # 保留默认行为（控制台/错误框）

    sys.excepthook = _hook


def load_stylesheet(app) -> None:
    """应用 Modern Dark 主题（P0）：模板内存渲染后 app.setStyleSheet。

    保留函数名与签名 load_stylesheet(app)——dev/render_screenshot.py、
    dev/render_m3_dialog.py 依赖它。旧 resources/style.qss 不删除，
    仅作为本地回退坞保留。
    """
    from widgets.theme import apply_theme
    apply_theme(app)


def main() -> int:
    # CLI 分支：出现任一 CLI 子命令即走无头模式（不 import PyQt6）
    cli_modes = ('--scan', '--export-manifest', '--verify', '--sentinel')
    if (any(m in sys.argv for m in cli_modes)
            or '--help' in sys.argv or '-h' in sys.argv):
        # v2.0.2：先接管控制台再解析参数——argparse 的报错/帮助文本
        # 才能在 --windowed 版下被用户看到
        if not _attach_console():
            # 双击启动（无父控制台）：输出落用户目录（不依赖 cwd 可写）
            log_dir = Path.home() / '.soniccheck'
            try:
                log_dir.mkdir(parents=True, exist_ok=True)
                sys.stdout = open(log_dir / 'soniccheck_cli.log', 'w',
                                  encoding='utf-8', buffering=1)
                sys.stderr = sys.stdout
            except OSError:
                pass
        # v2.2.0 小修包：控制台中途消失时 print 不再抛 OSError 弹异常框
        _install_safe_stdio()

        import argparse
        parser = argparse.ArgumentParser(
            prog='SonicCheck',
            description='声鉴·曲库管家——无损真伪批量鉴定（无头模式）',
            epilog='退出码：0 成功 / 2 参数错误 / 3 无音频文件 / 4 全部失败'
                   ' / 5 传输校验不一致')
        parser.add_argument('--scan',
                            help='要扫描的音乐文件夹（扫描模式）')
        # 范围与 GUI 左栏 spinbox 一致（widgets/left_panel.py 1..16 / 5..120）
        parser.add_argument('--threads', type=_range_int(1, 16, '线程数'),
                            default=8,
                            help='并行线程数 1~16（默认 8，与 GUI 一致）')
        parser.add_argument('--seconds', type=_range_int(5, 120, '分析秒数'),
                            default=30,
                            help='每首分析的秒数 5~120（默认 30，与 GUI 一致）')
        parser.add_argument('--out', default='',
                            help='输出文件（.csv / .html / 清单 JSON）')
        parser.add_argument('--fresh', action='store_true',
                            help='忽略曲库状态库缓存，强制全量重新分析'
                                 '（默认复用 <目录>/.soniccheck/library.db）')
        # 批 3：传输清单导出 / 目标介质校验（CLI 与 GUI 同源）
        parser.add_argument('--export-manifest', metavar='目录', default='',
                            help='导出传输清单（清单模式）')
        parser.add_argument('--verify', metavar='目录', default='',
                            help='校验目标介质目录（校验模式，需要 --manifest）')
        parser.add_argument('--manifest', metavar='路径', default='',
                            help='传输清单 JSON（--verify 用）')
        # v2.2.0 B：新歌哨兵（只读音频，仅写状态库/待处理队列）
        parser.add_argument('--sentinel', metavar='目录', default='',
                            help='新歌哨兵：检查目录新增/变化音频并写入待处理队列'
                                 '（只读音频，不改任何文件）')
        parser.add_argument('--sentinel-dry-run', action='store_true',
                            help='新歌哨兵只扫描输出，不写状态库/快照')
        args = parser.parse_args()
        modes = [bool(args.scan), bool(args.export_manifest),
                 bool(args.verify), bool(args.sentinel)]
        if sum(modes) != 1:
            print('请指定且只指定一个模式：'
                  '--scan / --export-manifest / --verify / --sentinel')
            return 2
        if args.verify and not args.manifest:
            print('--verify 需要 --manifest <清单路径>')
            return 2
        if args.scan and not args.out:
            args.out = str(Path.cwd()
                           / f"SonicCheck报告_{__import__('datetime').datetime.now():%Y%m%d_%H%M%S}.csv")
        try:
            if args.export_manifest:
                return run_export_manifest(args)
            if args.verify:
                return run_verify(args)
            if args.sentinel:
                return run_sentinel_cli(args)
            return run_cli(args)
        except KeyboardInterrupt:
            print("\n已中断")
            return 130

    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    _install_crash_log()

    from main_window import (APP_NAME, APP_VERSION, ORG_NAME, MainWindow,
                             resource_path)

    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(ORG_NAME)
    QApplication.setApplicationVersion(APP_VERSION)

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource_path("resources/icon.png")))
    load_stylesheet(app)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
