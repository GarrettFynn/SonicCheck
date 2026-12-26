#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""``python -m cli`` 入口（与 cli_main.py 等价，供开发期与测试使用）。"""

import sys

from cli.app import main

if __name__ == "__main__":
    sys.exit(main())
