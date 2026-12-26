#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SonicCheckCLI 独立 console 入口（v3.2.0 Phase 0）。

与 GUI 的 ``main.py`` 完全分离：不 import ``PyQt6`` / ``widgets`` /
``main_window`` / ``app_controllers``；冻结后由 ``SonicCheckCLI.spec``
（``console=True``、onedir、``excludes=['tests']``）打包成
``dist/SonicCheckCLI/SonicCheckCLI.exe``。

旧入口 ``main.py``（``SonicCheck.exe``）与旧参数原样保留，不受本文件影响。
"""

import sys

from cli.app import main

if __name__ == "__main__":
    sys.exit(main())
