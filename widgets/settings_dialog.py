#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置对话框（V13-2）：扫描 / 质量标记 / 高级 三组，收拢散落配置

左栏的线程数/分析时长与设置面板双向同步（决策点①：扫描是最高频操作，
入口保留左栏；质量标记从左栏移除归设置面板）。
"""

from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                             QDialogButtonBox, QFormLayout, QFrame,
                             QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QScrollArea, QSpinBox,
                             QVBoxLayout, QWidget)

from core.ai_config import (DEFAULT_BASE_URL, DEFAULT_MODEL, OLLAMA_BASE_URL,
                            OLLAMA_DEFAULT_MODEL, PROVIDER_OLLAMA,
                            PROVIDER_OPENAI, normalize_provider)
from core.ai_providers import PROVIDER_LABELS
from core.quality_marks import POS_PREFIX, POS_SUFFIX
from core.user_paths import active_config_dir, config_location_label
from widgets.theme import SPACE_MD


class SettingsDialog(QDialog):
    """exec 接受后用 values() 取全部设置（由主窗口负责落 QSettings）"""

    def __init__(self, values: dict, parent: QWidget = None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setMinimumSize(680, 560)
        self.resize(820, 720)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_MD)
        scroll = QScrollArea(self)
        scroll.setObjectName("SettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("SettingsContent")
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(SPACE_MD)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)
        self._test_connection = None
        self._last_provider = None

        # ── 扫描（卡片：与质量标记并排）──
        grp_scan = QGroupBox("扫描", self)
        grp_scan.setProperty("class", "SettingsCard")
        form_scan = QFormLayout(grp_scan)
        self.spin_threads = QSpinBox(self)
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setToolTip("并行分析的线程数；过大可能拖满 CPU")
        self.spin_seconds = QSpinBox(self)
        self.spin_seconds.setRange(5, 120)
        self.spin_seconds.setSuffix(" 秒")
        self.spin_seconds.setToolTip("每首歌从头分析的时长（越长越准越慢）")
        form_scan.addRow("线程数", self.spin_threads)
        form_scan.addRow("每首分析时长", self.spin_seconds)
        self.chk_safe = QCheckBox("默认开启安全模式（产出写入安全输出目录）",
                                  self)
        form_scan.addRow("", self.chk_safe)
        grid.addWidget(grp_scan, 0, 0)

        # ── 质量标记 ──
        grp_marks = QGroupBox("质量标记", self)
        grp_marks.setProperty("class", "SettingsCard")
        form_marks = QFormLayout(grp_marks)
        self.edit_true = QPushButton(self)
        self.edit_fake = QPushButton(self)
        form_marks.addRow("真无损标记", self._mark_row(self.edit_true,
                                                       "mark_true"))
        form_marks.addRow("假无损标记", self._mark_row(self.edit_fake,
                                                       "mark_fake"))
        grid.addWidget(grp_marks, 0, 1)

        # ── AI 辅助（批 2）──
        grp_ai = QGroupBox("AI 辅助（自带 API）", self)
        grp_ai.setProperty("class", "SettingsCard")
        form_ai = QFormLayout(grp_ai)
        self.chk_ai = QCheckBox(
            "启用（灰区裁决 / 频谱图多模态 / 命名 / 整库 / 重复组 / 查询）", self)
        form_ai.addRow("", self.chk_ai)
        self.combo_ai_provider = QComboBox(self)
        self.combo_ai_provider.addItem(PROVIDER_LABELS[PROVIDER_OPENAI],
                                       PROVIDER_OPENAI)
        self.combo_ai_provider.addItem(PROVIDER_LABELS[PROVIDER_OLLAMA],
                                       PROVIDER_OLLAMA)
        self.combo_ai_provider.setToolTip(
            "OpenAI 兼容端点（DeepSeek / 通义 / Kimi 等）需要 API Key；"
            "Ollama 本地预设默认 http://127.0.0.1:11434/v1，可不填 Key")
        form_ai.addRow("Provider", self.combo_ai_provider)
        self.edit_ai_url = QLineEdit(self)
        self.edit_ai_url.setPlaceholderText(DEFAULT_BASE_URL)
        self.edit_ai_url.setToolTip(
            "只支持 http/https 接口地址；OpenAI 兼容端点或本地 Ollama")
        form_ai.addRow("接口地址", self.edit_ai_url)
        self.edit_ai_model = QLineEdit(self)
        self.edit_ai_model.setPlaceholderText(DEFAULT_MODEL)
        form_ai.addRow("模型", self.edit_ai_model)
        self.edit_ai_key = QLineEdit(self)
        self.edit_ai_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_ai_key.setPlaceholderText("留空表示不修改已保存的 key")
        self.edit_ai_key.setToolTip(
            "经 Windows DPAPI 加密后存配置目录（默认 ~/.soniccheck/ai_config.json；"
            "便携模式随曲库放 U 盘），不上传；Ollama 可不填")
        self.lbl_ai_key = QLabel("API Key", self)
        form_ai.addRow(self.lbl_ai_key, self.edit_ai_key)
        test_row = QHBoxLayout()
        self.btn_ai_test = QPushButton("测试连接", self)
        self.btn_ai_test.setToolTip(
            "用当前填写的 Provider/地址/模型/Key 发送一条最小请求（不保存设置）")
        self.lbl_ai_test = QLabel(self)
        self.lbl_ai_test.setWordWrap(True)
        test_row.addWidget(self.btn_ai_test)
        test_row.addWidget(self.lbl_ai_test, 1)
        test_wrap = QWidget(self)
        test_wrap.setLayout(test_row)
        form_ai.addRow("连接检查", test_wrap)
        self.chk_ai_vision = QCheckBox(
            "模型支持图片输入（多模态频谱图裁决）", self)
        self.chk_ai_vision.setToolTip(
            "取消勾选后「多模态灰区裁决（频谱图）」入口置灰并提示；"
            "仍可随时切回或勾选支持视觉的 Provider/模型")
        form_ai.addRow("视觉能力", self.chk_ai_vision)
        self.chk_ai_remember = QCheckBox(
            "在本机记住 API Key（DPAPI 加密；不勾选则仅本次会话/保险箱可用）", self)
        form_ai.addRow("", self.chk_ai_remember)
        self.spin_ai_budget = QSpinBox(self)
        self.spin_ai_budget.setRange(1000, 5_000_000)
        self.spin_ai_budget.setSingleStep(10000)
        self.spin_ai_budget.setSuffix(" token")
        self.spin_ai_budget.setToolTip("单次任务预算上限，超过就拒绝执行")
        form_ai.addRow("单次预算上限", self.spin_ai_budget)
        self.spin_ai_batch = QSpinBox(self)
        self.spin_ai_batch.setRange(1, 100)
        self.spin_ai_batch.setToolTip(
            "一次请求送多少条（共享同一段系统提示词，越大越省 token）")
        form_ai.addRow("每批条数", self.spin_ai_batch)
        tip_ai = QLabel(
            "只送规则拿不准的灰区样本/重复组技术行/查询句，不送逐首明细；"
            "多模态裁决额外发送频谱 PNG（需模型支持图片输入）；"
            "结论只作建议，不改判定口径。", self)
        tip_ai.setWordWrap(True)
        form_ai.addRow(tip_ai)
        grid.addWidget(grp_ai, 1, 0, 1, 2)

        # ── 便携凭据保险箱（v3.0-3）──
        grp_vault = QGroupBox("便携凭据保险箱（AI API Key）", self)
        grp_vault.setProperty("class", "SettingsCard")
        form_vault = QFormLayout(grp_vault)
        self.lbl_vault_status = QLabel(self)
        self.lbl_vault_status.setWordWrap(True)
        form_vault.addRow(self.lbl_vault_status)
        self.chk_vault = QCheckBox("用口令保护 AI 凭据（便携保险箱）", self)
        form_vault.addRow("", self.chk_vault)
        self.edit_vault_pw = QLineEdit(self)
        self.edit_vault_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_vault_pw2 = QLineEdit(self)
        self.edit_vault_pw2.setEchoMode(QLineEdit.EchoMode.Password)
        form_vault.addRow("保险箱口令", self.edit_vault_pw)
        form_vault.addRow("确认口令", self.edit_vault_pw2)
        tip_vault = QLabel(
            "口令只用于本机派生加密密钥，不落盘、不上传；忘记口令无法恢复，"
            "只能重填 API Key。仅在便携模式可用。", self)
        tip_vault.setWordWrap(True)
        form_vault.addRow(tip_vault)
        grid.addWidget(grp_vault, 2, 0, 1, 2)

        # ── 高级 ──
        grp_adv = QGroupBox("高级", self)
        grp_adv.setProperty("class", "SettingsCard")
        form_adv = QFormLayout(grp_adv)
        tip = QLabel(f"密钥库与临时配置位置：{config_location_label()}", self)
        tip.setWordWrap(True)
        form_adv.addRow(tip)
        btn_open = QPushButton("打开配置文件夹", self)
        btn_open.clicked.connect(self._open_config_dir)
        form_adv.addRow("", btn_open)
        self.chk_updates = QCheckBox("启动时检查新版本（仅提示，不自动下载）",
                                     self)
        form_adv.addRow("", self.chk_updates)
        grid.addWidget(grp_adv, 3, 0, 1, 2)
        grid.setRowStretch(4, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        # 载入初值
        v = values
        self.spin_threads.setValue(int(v.get("threads", 8)))
        self.spin_seconds.setValue(int(v.get("seconds", 30)))
        self.chk_safe.setChecked(bool(v.get("safe", False)))
        self.chk_updates.setChecked(bool(v.get("check_updates", True)))
        self._mark_values = {"mark_true": v.get("mark_true", "_真无损"),
                             "mark_fake": v.get("mark_fake", "_假无损"),
                             "position": v.get("position", POS_SUFFIX)}
        self._refresh_mark_buttons()
        self.chk_ai.setChecked(bool(v.get("ai_enabled", False)))
        provider = normalize_provider(
            v.get("ai_provider_type", PROVIDER_OPENAI))
        idx = self.combo_ai_provider.findData(provider)
        self.combo_ai_provider.setCurrentIndex(idx if idx >= 0 else 0)
        self.edit_ai_url.setText(str(v.get("ai_base_url", "")))
        self.edit_ai_model.setText(str(v.get("ai_model", "")))
        self.edit_ai_key.setText(str(v.get("ai_api_key", "")))
        self.chk_ai_vision.setChecked(bool(v.get("ai_vision", True)))
        self.chk_ai_remember.setChecked(bool(v.get("ai_remember_local", True)))
        self.spin_ai_budget.setValue(int(v.get("ai_max_tokens", 200_000)))
        self.spin_ai_batch.setValue(int(v.get("ai_batch_size", 25)))
        self._last_provider = self._current_provider()
        self._sync_provider_fields()
        self.combo_ai_provider.currentIndexChanged.connect(
            self._on_provider_changed)
        self.btn_ai_test.clicked.connect(self._on_test_connection)

        vault_portable = bool(v.get("vault_portable", False))
        vault_crypto = bool(v.get("vault_crypto_ok", True))
        vault_enabled = bool(v.get("ai_vault_enabled", False))
        self._vault_usable = vault_portable and vault_crypto
        if not vault_crypto:
            status = "保险箱不可用：未安装加密组件，改用换机重填"
            self.chk_vault.setToolTip(status)
            self.chk_vault.setChecked(False)
            self.chk_vault.setEnabled(False)
        elif not vault_portable:
            status = "保险箱仅便携模式可用（当前为本机配置）"
            self.chk_vault.setToolTip(status)
            self.chk_vault.setChecked(False)
            self.chk_vault.setEnabled(False)
        else:
            status = ("保险箱：已启用（口令保护）" if vault_enabled
                      else "保险箱：未启用（可选）")
            self.chk_vault.setChecked(vault_enabled)
            self.chk_vault.setEnabled(True)
        self.lbl_vault_status.setText(status)
        self.edit_vault_pw.setPlaceholderText(
            "留空保持当前口令；填写则修改" if vault_enabled
            else "设置保险箱口令")
        self.chk_vault.toggled.connect(self._sync_vault_fields)
        self._sync_vault_fields()

    # ---------------- 质量标记编辑 ----------------
    def _mark_row(self, button: QPushButton, key: str) -> QWidget:
        """标记文本按钮 + 前后缀切换（沿用原 QualityMarkDialog 交互）"""
        row = QHBoxLayout()
        button.clicked.connect(lambda: self._edit_mark(key))
        row.addWidget(button, 1)
        btn_pos = QPushButton("切换前/后缀", self)
        btn_pos.clicked.connect(self._toggle_position)
        row.addWidget(btn_pos)
        wrap = QWidget(self)
        wrap.setLayout(row)
        return wrap

    def _edit_mark(self, key: str) -> None:
        from PyQt6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(
            self, "编辑标记", "标记文本（留空恢复默认）:",
            text=self._mark_values[key])
        if not ok:
            return
        self._mark_values[key] = text.strip() or \
            ("_真无损" if key == "mark_true" else "_假无损")
        self._refresh_mark_buttons()

    def _toggle_position(self) -> None:
        self._mark_values["position"] = (POS_PREFIX
                                         if self._mark_values["position"]
                                         == POS_SUFFIX else POS_SUFFIX)
        self._refresh_mark_buttons()

    def _refresh_mark_buttons(self) -> None:
        pos = "前缀" if self._mark_values["position"] == POS_PREFIX \
            else "后缀"
        self.edit_true.setText(
            f"{self._mark_values['mark_true']}（{pos}）")
        self.edit_fake.setText(
            f"{self._mark_values['mark_fake']}（{pos}）")

    def _support_vision(self) -> bool:
        return bool(getattr(self, "chk_ai_vision", None) is not None
                    and self.chk_ai_vision.isChecked())

    def _sync_vault_fields(self, _checked=None) -> None:
        usable = bool(getattr(self, "_vault_usable", False)) \
            and self.chk_vault.isChecked()
        self.edit_vault_pw.setEnabled(usable)
        self.edit_vault_pw2.setEnabled(usable)

    # ---------------- Provider（v3.0-4） ----------------
    def _current_provider(self) -> str:
        data = self.combo_ai_provider.currentData()
        return normalize_provider(data)

    def _sync_provider_fields(self) -> None:
        is_ollama = self._current_provider() == PROVIDER_OLLAMA
        self.lbl_ai_key.setText("API Key（可选）" if is_ollama else "API Key")
        self.edit_ai_key.setPlaceholderText(
            "Ollama 可不填；留空表示不修改已保存的 key" if is_ollama
            else "留空表示不修改已保存的 key")
        self.combo_ai_provider.setToolTip(
            "Ollama 本地预设：%s（可不填 Key；不发送 Authorization）"
            % OLLAMA_BASE_URL if is_ollama else
            "OpenAI 兼容端点（DeepSeek / 通义 / Kimi 等）需要 API Key；"
            "本地 Ollama 请切换到 Ollama 预设")

    def _on_provider_changed(self, _index=None) -> None:
        new_provider = self._current_provider()
        old_provider = self._last_provider
        if old_provider is None:
            self._last_provider = new_provider
            self._sync_provider_fields()
            return
        if new_provider != old_provider:
            url = self.edit_ai_url.text().strip()
            model = self.edit_ai_model.text().strip()
            if new_provider == PROVIDER_OLLAMA:
                # Ollama 预设：切到本地默认端点；若已是 Ollama 地址则不改
                if url != OLLAMA_BASE_URL:
                    self.edit_ai_url.setText(OLLAMA_BASE_URL)
                if not model or model == DEFAULT_MODEL:
                    self.edit_ai_model.setText(OLLAMA_DEFAULT_MODEL)
            else:
                if not url or url == OLLAMA_BASE_URL:
                    self.edit_ai_url.setText(DEFAULT_BASE_URL)
                if not model or model == OLLAMA_DEFAULT_MODEL:
                    self.edit_ai_model.setText(DEFAULT_MODEL)
            # 切换 provider 不自动清空已填/已保存的 API Key
            self.lbl_ai_test.setText("")
        self._last_provider = new_provider
        self._sync_provider_fields()

    def set_test_connection(self, handler) -> None:
        """由控制器注入测试连接回调：handler(fields) -> (ok, message)"""
        self._test_connection = handler

    def _ai_fields(self) -> dict:
        return {
            "provider_type": self._current_provider(),
            "base_url": self.edit_ai_url.text().strip(),
            "model": self.edit_ai_model.text().strip(),
            "api_key": self.edit_ai_key.text(),
            "vision": self._support_vision(),
        }

    def _on_test_connection(self) -> None:
        if self._test_connection is None:
            self.lbl_ai_test.setText("未接入测试连接")
            return
        self.btn_ai_test.setEnabled(False)
        self.lbl_ai_test.setText("正在测试连接…")
        try:
            from PyQt6.QtWidgets import QApplication
            QApplication.processEvents()
        except Exception:
            pass
        try:
            result = self._test_connection(self._ai_fields())
            if isinstance(result, tuple) and len(result) >= 2:
                ok, msg = bool(result[0]), str(result[1])
            else:
                ok, msg = bool(result), str(result or "")
            self.lbl_ai_test.setText(("✓ " if ok else "✗ ") + msg)
        except Exception as exc:
            self.lbl_ai_test.setText(f"✗ 测试连接异常：{exc}")
        finally:
            self.btn_ai_test.setEnabled(True)

    @staticmethod
    def _open_config_dir() -> None:
        import os
        d = active_config_dir()
        d.mkdir(parents=True, exist_ok=True)
        os.startfile(str(d))  # noqa: 仅 Windows 产品形态

    # ---------------- 取值 ----------------
    def values(self) -> dict:
        return {
            "threads": self.spin_threads.value(),
            "seconds": self.spin_seconds.value(),
            "safe": self.chk_safe.isChecked(),
            "check_updates": self.chk_updates.isChecked(),
            "ai_enabled": self.chk_ai.isChecked(),
            "ai_provider_type": self._current_provider(),
            "ai_base_url": self.edit_ai_url.text().strip(),
            "ai_model": self.edit_ai_model.text().strip(),
            "ai_api_key": self.edit_ai_key.text(),
            "ai_vision": self.chk_ai_vision.isChecked(),
            "ai_max_tokens": self.spin_ai_budget.value(),
            "ai_batch_size": self.spin_ai_batch.value(),
            "ai_remember_local": self.chk_ai_remember.isChecked(),
            "ai_vault_enabled": self.chk_vault.isChecked(),
            "ai_vault_password": self.edit_vault_pw.text(),
            "ai_vault_password2": self.edit_vault_pw2.text(),
            **self._mark_values,
        }
