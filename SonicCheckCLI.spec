# -*- mode: python ; coding: utf-8 -*-
"""SonicCheckCLI 冻结打包脚本（v3.2.0 Phase 1；Q8 拍板：不带 ffmpeg）。

与 GUI 的 SonicCheck.spec 并存、互不影响：
- 入口 cli_main.py，console=True（必须能被子进程捕获 stdout / stderr，DEP-05）；
- onedir 产物 dist/SonicCheckCLI/SonicCheckCLI.exe；
- excludes=['tests']；
- **不带** ffmpeg / ffprobe（2026-12-27 Q8 拍板，BL-028）：运行时由
  core/ffmpeg_locator.py 找同一发布包 / 同一解压目录里 GUI 的
  ``_internal/resources/ffmpeg/``，找不到再退回 PATH 与常见安装位置；
- upx=False：控制台程序体积不敏感，避免构建机缺 UPX 时产物不一致。

注意：本仓库 .gitignore 仍忽略一般的 ``*.spec``，但**这两个打包脚本已入库**
（2026-12-27 起 ``.gitignore`` 放行 ``!SonicCheck.spec`` / ``!SonicCheckCLI.spec``）：
``tests/test_ai_cli_protocol.py`` §9 断言仓库根存在这两个 spec，且发布包的构建
配方必须随版本库保存，否则全新检出（CI）必然门禁失败、发布包不可复现。
改动 spec 内容（入口 / console / excludes / datas）后请同步跑该套件。
"""

from pathlib import Path

_datas = []
_icon = ['resources\\icon.ico'] if Path('resources/icon.ico').is_file() else None

a = Analysis(
    ['cli_main.py'],
    pathex=[],
    binaries=[],
    datas=_datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tests'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SonicCheckCLI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_icon,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='SonicCheckCLI',
)