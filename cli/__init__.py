#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SonicCheck AI CLI（v3.2.0，Phase 0 协议骨架）。

约束（PRD §9.1 / 计划书 §9.2）：

- 只 import 标准库、第三方核心依赖、``core/`` 与 ``models/``；
- **禁止 import** ``PyQt6`` / ``widgets`` / ``main_window`` / ``app_controllers``，
  由 ``tests/test_ai_cli_protocol.py`` 做静态（AST）与运行时审计；
- stdout 只输出机器可读 JSON；诊断日志走 stderr 或 ``--log-file``；
- 失败必须结构化返回（``ok:false`` + ``error.code/message/details/retryable``），
  不允许「退出码 0 但结果为空」。

本包只放协议骨架与 Phase 0 的三个只读命令（capabilities / version / doctor），
不引入扫描、查询、报告与写操作（分别属于 Phase 1–3）。
"""

__all__ = ["errors", "protocol", "runtime", "args", "app", "commands"]
