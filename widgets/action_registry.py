#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""动作注册表（P2b-1）：快捷键与命令面板共用的单一动作来源。

纯 Python（无 Qt 依赖）：只登记动作元数据、启用判定与回调，不承载业务
逻辑；MainWindow 负责把回调接到既有按钮 / 槽上，app_controllers 零改动。
"""

from dataclasses import dataclass
from typing import Callable, Optional, Tuple


@dataclass(frozen=True)
class ActionSpec:
    """一条可执行动作：标题、分组、快捷键、启用条件与回调。"""

    id: str
    title: str
    section: str
    shortcut: str = ""
    callback: Optional[Callable[[], None]] = None
    enabled_when: Optional[Callable[[], bool]] = None
    keywords: Tuple[str, ...] = ()
    disabled_hint: str = "当前不可用"
    show_in_palette: bool = True
    contextual: bool = False   # P3：上下文快捷键（如结果表 J/K/Enter）不建全局 QShortcut

    def is_enabled(self) -> bool:
        """启用判定失败按不可用处理，不把异常抛到按键/命令面板里。"""
        if self.enabled_when is None:
            return True
        try:
            return bool(self.enabled_when())
        except Exception:
            return False

    def matches(self, query: str) -> bool:
        """空格分词后的每个词都需命中标题/分组/ID/关键词/快捷键。"""
        parts = str(query).strip().lower().split()
        if not parts:
            return True
        haystack = " ".join(
            (self.title, self.section, self.id, self.shortcut,
             *self.keywords)).lower()
        return all(part in haystack for part in parts)

    def execute(self) -> bool:
        """仅启用且配置了回调时执行；返回本次是否真正触发。"""
        if self.callback is None or not self.is_enabled():
            return False
        self.callback()
        return True


class ActionRegistry:
    """动作登记 / 查询 / 过滤 / 执行；动作 ID 唯一且保序。"""

    def __init__(self) -> None:
        self._actions = []
        self._by_id = {}

    def register(self, action: ActionSpec) -> ActionSpec:
        if not action.id or not action.title or not action.section:
            raise ValueError("动作 id / title / section 不能为空")
        if action.id in self._by_id:
            raise ValueError(f"动作 ID 重复: {action.id}")
        self._by_id[action.id] = action
        self._actions.append(action)
        return action

    def get(self, action_id: str) -> Optional[ActionSpec]:
        return self._by_id.get(action_id)

    def all(self) -> Tuple[ActionSpec, ...]:
        return tuple(self._actions)

    def palette_actions(self) -> Tuple[ActionSpec, ...]:
        return tuple(a for a in self._actions if a.show_in_palette)

    def search(self, query: str = "") -> Tuple[ActionSpec, ...]:
        return tuple(a for a in self.palette_actions() if a.matches(query))

    def shortcut_actions(self) -> Tuple[ActionSpec, ...]:
        return tuple(a for a in self._actions if a.shortcut)

    def execute(self, action_id: str) -> bool:
        action = self._by_id.get(action_id)
        return action.execute() if action is not None else False

    def __len__(self) -> int:
        return len(self._actions)