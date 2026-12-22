#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.0-3 便携凭据保险箱 core + 控制器解锁/设置同步回归

先跑纯 core（不导入 Qt/cryptography 的惰性检查），再跑 offscreen UI 接线。
运行: python tests/test_portable_vault.py
"""

import base64
import builtins
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
BASE_CFG = Path(tempfile.mkdtemp(prefix="vault_core_cfg_"))
os.environ["SONICCHECK_CONFIG_DIR"] = str(BASE_CFG)

from core import ai_config as AC          # noqa: E402
from core import portable_vault as PV     # noqa: E402
from core import user_paths as UP         # noqa: E402
from core.ai_config import AIConfig       # noqa: E402

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _raise_exc(exc):
    raise exc


def main() -> int:
    print("0. 惰性导入边界")
    check("导入 portable_vault/ai_config 不导入 cryptography 与 PyQt6",
          "cryptography" not in sys.modules
          and "PyQt6" not in sys.modules)

    print("1. 保险箱 scrypt + AES-256-GCM 往返 / JSON 约束 / 错误口令")
    d1 = Path(tempfile.mkdtemp(prefix="vault_crypto_"))
    vp = d1 / PV.VAULT_FILENAME
    key1 = "sk-vault-secret-123456"
    pw1 = "Passw0rd!vault"
    ok, note = PV.encrypt_key(key1, pw1, vp)
    check("encrypt_key 写入成功", ok and vp.is_file(), note)
    doc = json.loads(vp.read_text(encoding="utf-8"))
    salt = base64.b64decode(doc["kdf_params"]["salt"])
    nonce = base64.b64decode(doc["nonce"])
    ct = base64.b64decode(doc["ciphertext"])
    check("JSON 锁定 schema：version/kdf_params/cipher/aad/长度",
          doc["version"] == 1 and doc["kdf"] == "scrypt"
          and doc["kdf_params"]["n"] == 32768
          and doc["kdf_params"]["r"] == 8
          and doc["kdf_params"]["p"] == 1
          and doc["kdf_params"]["dklen"] == 32
          and len(salt) == 16 and len(nonce) == 12 and len(ct) >= 17
          and doc["cipher"] == "aes-256-gcm"
          and doc["aad"] == "soniccheck-vault-v1")
    raw = vp.read_text(encoding="utf-8")
    check("JSON 不含明文 key 或口令",
          key1 not in raw and pw1 not in raw
          and base64.b64encode(key1.encode()).decode() not in raw)
    check("decrypt_key 往返正确", PV.decrypt_key(pw1, vp) == key1)
    check("vault_status 正常返回 ok", PV.vault_status(vp) == "ok")
    wrong_msg = ""
    try:
        PV.decrypt_key("wrong-password", vp)
        wrong_ok = False
    except PV.VaultAuthError as exc:
        wrong_ok = True
        wrong_msg = str(exc)
    except Exception as exc:
        wrong_ok = False
        wrong_msg = repr(exc)
    check("错误口令抛 VaultAuthError 且消息不含口令/ key",
          wrong_ok and pw1 not in wrong_msg and key1 not in wrong_msg,
          wrong_msg)
    old_salt, old_nonce = doc["kdf_params"]["salt"], doc["nonce"]
    ok, note = PV.change_password(pw1, "NewPass!4567", vp)
    check("change_password 成功", ok, note)
    try:
        PV.decrypt_key(pw1, vp)
        old_ok = False
    except PV.VaultAuthError:
        old_ok = True
    doc2 = json.loads(vp.read_text(encoding="utf-8"))
    check("换口令后旧口令失败、新口令解出原 key、salt/nonce 已更新",
          old_ok and PV.decrypt_key("NewPass!4567", vp) == key1
          and doc2["kdf_params"]["salt"] != old_salt
          and doc2["nonce"] != old_nonce
          and key1 not in vp.read_text(encoding="utf-8"))
    check("缺失文件 vault_status=missing",
          PV.vault_status(d1 / "nope.json") == "missing")
    bad = d1 / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
    check("损坏文件 vault_status=corrupt", PV.vault_status(bad) == "corrupt")
    try:
        PV.decrypt_key("whatever", bad)
        corrupt_raise = False
    except PV.VaultFormatError:
        corrupt_raise = True
    check("损坏文件 decrypt_key 抛 VaultFormatError", corrupt_raise)
    empty_path = d1 / "empty.json"
    ok_e, note_e = PV.encrypt_key(key1, "", empty_path)
    check("空口令不写保险箱", not ok_e and not empty_path.exists(), note_e)

    print("2. 未安装 cryptography / scrypt 不可用 → 禁用且不落明文")
    d2 = Path(tempfile.mkdtemp(prefix="vault_nocrypto_"))
    vp2 = d2 / PV.VAULT_FILENAME
    orig_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name.startswith("cryptography"):
            raise ImportError("simulated missing cryptography")
        return orig_import(name, *a, **k)

    builtins.__import__ = fake_import
    try:
        av = PV.crypto_available()
        ok_n, note_n = PV.encrypt_key("sk-never-plain", "pw123456", vp2)
        status_n = PV.vault_status(vp2)
        try:
            PV.decrypt_key("pw123456", vp2)
            dec_raised = None
        except PV.VaultUnavailableError as exc:
            dec_raised = str(exc)
    finally:
        builtins.__import__ = orig_import
    check("模拟 cryptography 导入失败：crypto_available=False",
          av is False)
    check("禁用保险箱返回可读提示且不写文件/不落明文",
          not ok_n and "未安装加密组件，改用换机重填" in note_n
          and status_n == "unavailable"
          and not vp2.exists()
          and "sk-never-plain" not in note_n,
          f"{note_n} / {status_n}")
    check("禁用状态下 decrypt 抛 VaultUnavailableError",
          dec_raised == "未安装加密组件，改用换机重填")
    orig_scrypt = PV.hashlib.scrypt
    PV.hashlib.scrypt = lambda *a, **k: _raise_exc(ValueError("no scrypt"))
    try:
        av2 = PV.crypto_available()
        ok_s, note_s = PV.encrypt_key("sk-scrypt-blocked", "pw123456", vp2)
    finally:
        PV.hashlib.scrypt = orig_scrypt
    check("scrypt 抛 ValueError 时同样禁用且不降级",
          av2 is False and not ok_s and not vp2.exists()
          and "未安装加密组件" in note_s, note_s)

    print("3. _PORTABLE_FILES / enable_portable 复制与不覆盖")
    check("_PORTABLE_FILES 含 credential_vault.json",
          "credential_vault.json" in UP._PORTABLE_FILES)
    UP.disable_portable()
    for p in (BASE_CFG / PV.VAULT_FILENAME,):
        if p.exists():
            p.unlink()
    lib1 = Path(tempfile.mkdtemp(prefix="vault_lib1_"))
    ok, note = UP.enable_portable(str(lib1))
    p_vault1 = UP.portable_config_dir(lib1) / PV.VAULT_FILENAME
    check("源无 vault 时启用便携不报错", ok and not p_vault1.exists(), note)
    UP.disable_portable()
    check("关闭便携后 U 盘配置保留（无 vault）",
          UP.portable_config_dir(lib1).is_dir()
          and not UP.portable_root())
    base_vault = BASE_CFG / PV.VAULT_FILENAME
    base_vault.write_text("BASE-VAULT-1", encoding="utf-8")
    ok, note = UP.enable_portable(str(lib1))
    check("enable_portable 把 credential_vault.json 复制到便携目录",
          ok and p_vault1.is_file()
          and p_vault1.read_text(encoding="utf-8") == "BASE-VAULT-1")
    UP.disable_portable()
    check("disable_portable 只删本机指针，U 盘 vault 保留",
          p_vault1.is_file() and not UP.portable_root())
    base_vault.write_text("BASE-VAULT-NEWER", encoding="utf-8")
    ok, note = UP.enable_portable(str(lib1))
    check("目标已有 vault 不覆盖并在说明提示先确认/手动处理",
          ok and p_vault1.read_text(encoding="utf-8") == "BASE-VAULT-1"
          and "credential_vault.json" in note
          and "未覆盖" in note and "手动处理" in note, note)
    UP.disable_portable()

    print("4. ai_config：旧配置可加载 / key_status 判定 / remember_local")
    ac_dir = Path(tempfile.mkdtemp(prefix="vault_aiconf_"))
    legacy = ac_dir / "legacy.json"
    legacy.write_text(json.dumps({
        "enabled": True, "base_url": "https://example.test/v1",
        "model": "m-old", "api_key_encrypted": "plain-old-key",
        "max_tokens": 1234, "batch_size": 5}), encoding="utf-8")
    cfg = AC.load(legacy)
    check("旧 ai_config.json 无新字段仍可加载且无 Qt 导入",
          cfg.enabled and cfg.model == "m-old"
          and cfg.api_key == "plain-old-key"
          and cfg.max_tokens == 1234 and cfg.batch_size == 5
          and "PyQt6" not in sys.modules)
    check("key_status 非便携无指针 → no_portable",
          AC.key_status() == "no_portable")
    clean = Path(tempfile.mkdtemp(prefix="vault_clean_"))
    check("key_status 缺文件/缺字段 → missing",
          AC.key_status(clean / "ai_config.json") == "missing")
    check("key_status 旧非 dpapi 明文 → ok",
          AC.key_status(legacy) == "ok")
    orig_dpapi_dec = AC.dpapi.decrypt
    AC.dpapi.decrypt = lambda s: ""     # 固定模拟 DPAPI 解密失败
    try:
        check("key_status：非 dpapi 明文不受 dpapi 返回值误判",
              AC.key_status(legacy) == "ok")
        p_enc = clean / "ai_config.json"
        p_enc.write_text(json.dumps({"api_key_encrypted": "dpapi:BAD"}),
                         encoding="utf-8")
        check("key_status：DPAPI 失败且无 vault → undecryptable",
              AC.key_status(p_enc) == "undecryptable")
        vault_near = clean / PV.VAULT_FILENAME
        vault_near.write_bytes(b"dummy-vault")
        check("key_status：DPAPI 失败且同目录有 vault → vault_locked",
              AC.key_status(p_enc) == "vault_locked")
        p_enc.write_text(json.dumps({"api_key_encrypted": ""}),
                         encoding="utf-8")
        check("key_status：无 DPAPI key 但有 vault → vault_locked",
              AC.key_status(p_enc) == "vault_locked")
        AC.dpapi.decrypt = lambda s: "sk-dpapi-ok"
        p_enc.write_text(json.dumps({"api_key_encrypted": "dpapi:GOOD"}),
                         encoding="utf-8")
        check("key_status：DPAPI 成功 → ok（即使有 vault）",
              AC.key_status(p_enc) == "ok")
        check("key_status(AIConfig) 保持 ok/missing",
              AC.key_status(AIConfig(api_key="x")) == "ok"
              and AC.key_status(AIConfig(api_key="")) == "missing")
    finally:
        AC.dpapi.decrypt = orig_dpapi_dec
    save_dir = Path(tempfile.mkdtemp(prefix="vault_save_"))
    cfg_save = AIConfig(enabled=True, base_url="https://example.test/v1",
                        model="m", api_key="sk-save-dpapi-777")
    p_save = save_dir / "ai_config.json"
    ok, note = AC.save(cfg_save, p_save, remember_local=True)
    raw_save = p_save.read_text(encoding="utf-8")
    check("save(remember_local=True) 写 DPAPI 密文且可 load 回",
          ok and '"api_key_encrypted": "dpapi:' in raw_save
          and "sk-save-dpapi-777" not in raw_save
          and AC.load(p_save).api_key == "sk-save-dpapi-777",
          note)
    p_nolocal = save_dir / "ai_config_nolocal.json"
    ok, note = AC.save(cfg_save, p_nolocal, remember_local=False)
    raw_nl = p_nolocal.read_text(encoding="utf-8")
    data_nl = json.loads(raw_nl)
    check("save(remember_local=False) 不写 DPAPI 字段、不落明文",
          ok and data_nl["api_key_encrypted"] == ""
          and "sk-save-dpapi-777" not in raw_nl
          and AC.load(p_nolocal).api_key == "")

    print("5. UI：锁态提示 / 口令重试解锁 / 内存 key / 日志脱敏")
    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import (QApplication, QDialog, QMessageBox)

    QSettings.setPath(QSettings.Format.IniFormat,
                      QSettings.Scope.UserScope,
                      str(Path(tempfile.mkdtemp(prefix="vault_qs_"))))
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    app = QApplication.instance() or QApplication([])
    s = QSettings()
    s.setValue("settings/check_updates", False)
    s.setValue("guide_seen", True)
    s.sync()

    import app_controllers as ACtrl
    import main_window as MW
    from widgets.settings_dialog import SettingsDialog

    os.environ["SONICCHECK_CONFIG_DIR"] = str(BASE_CFG)
    if base_vault.exists():
        base_vault.unlink()
    lib_ui = Path(tempfile.mkdtemp(prefix="vault_ui_lib_")) / "lib"
    lib_ui.mkdir()
    ok, note = UP.enable_portable(str(lib_ui))
    assert ok, note
    pcfg_dir = UP.portable_config_dir(lib_ui)
    ps = QSettings(str(pcfg_dir / "settings.ini"), QSettings.Format.IniFormat)
    ps.setValue("settings/check_updates", False)
    ps.setValue("guide_seen", True)
    ps.sync()
    vault_ui = pcfg_dir / PV.VAULT_FILENAME
    ai_cfg_path = pcfg_dir / "ai_config.json"
    secret0 = "sk-vault-session-secret"
    pw0 = "vault-pw-1"
    ok, note = PV.encrypt_key(secret0, pw0, vault_ui)
    assert ok, note
    ai_cfg_path.write_text(json.dumps({
        "enabled": True, "base_url": AC.DEFAULT_BASE_URL,
        "model": AC.DEFAULT_MODEL, "api_key_encrypted": "dpapi:BAD",
        "max_tokens": 200000, "batch_size": 25}), encoding="utf-8")

    orig_dec = AC.dpapi.decrypt
    AC.dpapi.decrypt = lambda s: ""     # 模拟换机后本机 DPAPI 不可用
    try:
        check("便携 + vault + DPAPI 不可用 → key_status=vault_locked",
              AC.key_status() == "vault_locked")
        w = MW.MainWindow()
        w.show()
        app.processEvents()
        check("启动后显示非阻塞保险箱解锁提示条",
              w._check_portable_vault_locked() is True
              and not w.vault_locked_bar.isHidden()
              and "AI 凭据已锁定，解锁后可用" in w.lbl_vault_locked.text())
        w.ops.on_ai("verdict")
        log0 = w.log_panel.view.toPlainText()
        check("锁态下 AI 动作降级提示且不联网",
              "AI 凭据已锁定，解锁后可用" in log0
              and secret0 not in log0 and pw0 not in log0)
        checks = []
        w.ops._prompt_vault_password = \
            lambda title, label: checks.append(1) or "wrong-pw"
        ok_retry = w.ops.on_unlock_ai_vault()
        log1 = w.log_panel.view.toPlainText()
        check("口令连续 3 次错误：拒绝解锁且不保存 key/不泄露口令",
              ok_retry is False and len(checks) == 3
              and w.ops._vault_key is None
              and w.ops._vault_password is None
              and "错误次数过多" in log1
              and "wrong-pw" not in log1)
        seq = iter(["wrong-a", "wrong-b", pw0])
        w.ops._prompt_vault_password = lambda title, label: next(seq)
        ok_unlock = w.ops.on_unlock_ai_vault()
        log2 = w.log_panel.view.toPlainText()
        check("口令错误可重试，正确后解锁（仅内存持有）",
              ok_unlock and w.ops._vault_key == secret0
              and w.ops._vault_password == pw0
              and w.vault_locked_bar.isHidden())
        check("解锁后 AI 配置叠加会话 key 可用，日志/磁盘无明文",
              w.ops._load_ai_cfg().ready
              and secret0 not in log2 and pw0 not in log2
              and secret0 not in vault_ui.read_text(encoding="utf-8")
              and secret0 not in ai_cfg_path.read_text(encoding="utf-8"))
    finally:
        AC.dpapi.decrypt = orig_dec

    print("6. 设置同步：保存新 key 重加密 vault / remember_local / 关闭保险箱")
    orig_dialog = ACtrl.SettingsDialog

    class FakeDialog:
        DialogCode = SettingsDialog.DialogCode
        answer = SettingsDialog.DialogCode.Accepted
        payload = {}
        seen = {}

        def __init__(self, current, parent=None):
            FakeDialog.seen = dict(current)

        def exec(self):
            return FakeDialog.answer

        def values(self):
            return dict(FakeDialog.payload)

    def payload(**over):
        base = {
            "threads": w.left_panel.spin_threads.value(),
            "seconds": w.left_panel.spin_seconds.value(),
            "safe": False,
            "mark_true": w._settings.value("settings/marks/true", "_真无损"),
            "mark_fake": w._settings.value("settings/marks/fake", "_假无损"),
            "position": w._settings.value("settings/marks/position", "suffix"),
            "check_updates": False,
            "ai_enabled": True,
            "ai_base_url": AC.DEFAULT_BASE_URL,
            "ai_model": AC.DEFAULT_MODEL,
            "ai_api_key": "",
            "ai_max_tokens": 200000,
            "ai_batch_size": 25,
            "ai_remember_local": True,
            "ai_vault_enabled": True,
            "ai_vault_password": "",
            "ai_vault_password2": "",
        }
        base.update(over)
        return base

    ACtrl.SettingsDialog = FakeDialog
    orig_question = QMessageBox.question
    orig_warning = QMessageBox.warning
    try:
        # 6a. 已解锁会话口令 → 保存新 key 自动重加密 vault
        FakeDialog.answer = SettingsDialog.DialogCode.Accepted
        FakeDialog.payload = payload(ai_api_key="sk-vault-new-secret")
        w.on_settings()
        log3 = w.log_panel.view.toPlainText()
        check("设置值传入保险箱状态（便携/可用/已启用）",
              FakeDialog.seen.get("vault_portable") is True
              and FakeDialog.seen.get("vault_crypto_ok") is True
              and FakeDialog.seen.get("ai_vault_enabled") is True
              and FakeDialog.seen.get("ai_remember_local") is False)
        check("会话口令存在时保存新 key 自动重加密 vault",
              PV.decrypt_key(pw0, vault_ui) == "sk-vault-new-secret"
              and w.ops._vault_key == "sk-vault-new-secret")
        raw_cfg = ai_cfg_path.read_text(encoding="utf-8")
        check("勾选本机记住时写/刷新 DPAPI 密文字段且无明文",
              '"api_key_encrypted": "dpapi:' in raw_cfg
              and "sk-vault-new-secret" not in raw_cfg
              and "sk-vault-new-secret" not in log3
              and pw0 not in log3
              and "凭据保险箱已更新" in log3)

        # 6b. remember_local=False：只更新 vault，不刷新 DPAPI 字段
        FakeDialog.payload = payload(
            ai_api_key="sk-session-only-2", ai_remember_local=False)
        w.on_settings()
        raw_cfg2 = ai_cfg_path.read_text(encoding="utf-8")
        data_cfg2 = json.loads(raw_cfg2)
        log4 = w.log_panel.view.toPlainText()
        check("未勾选本机记住：vault 更新但 DPAPI 字段为空、无明文",
              PV.decrypt_key(pw0, vault_ui) == "sk-session-only-2"
              and data_cfg2["api_key_encrypted"] == ""
              and "sk-session-only-2" not in raw_cfg2
              and w.ops._load_ai_cfg().api_key == "sk-session-only-2"
              and "未勾选「在本机记住」" in log4
              and "sk-session-only-2" not in log4)

        # 6c. 会话已清空（无口令）+ 保存新 key，明确确认关闭保险箱
        w.ops.lock_ai_vault()
        w.ops._prompt_vault_password = lambda title, label: None
        QMessageBox.question = staticmethod(
            lambda *a, **k: QMessageBox.StandardButton.Yes)
        FakeDialog.payload = payload(ai_api_key="sk-local-fallback-3",
                                     ai_remember_local=True)
        w.on_settings()
        log5 = w.log_panel.view.toPlainText()
        check("无会话口令时弹二选一确认；确认关闭后删旧 vault 并保存新 key",
              not vault_ui.exists()
              and AC.load(ai_cfg_path).api_key == "sk-local-fallback-3"
              and "sk-local-fallback-3" not in ai_cfg_path.read_text(
                  encoding="utf-8")
              and "已关闭凭据保险箱" in log5
              and "sk-local-fallback-3" not in log5
              and "sk-vault-new-secret" not in log5)

        # 6d. 无口令但拒绝关闭保险箱 → 中止保存，旧 vault 不陈旧
        ok, _ = PV.encrypt_key("sk-old-vault-9", "pw-old-9", vault_ui)
        assert ok
        ai_cfg_path.write_text(json.dumps({
            "enabled": True, "base_url": AC.DEFAULT_BASE_URL,
            "model": AC.DEFAULT_MODEL, "api_key_encrypted": "",
            "max_tokens": 200000, "batch_size": 25}), encoding="utf-8")
        w.ops.lock_ai_vault()
        w.ops._prompt_vault_password = lambda title, label: None
        QMessageBox.question = staticmethod(
            lambda *a, **k: QMessageBox.StandardButton.No)
        FakeDialog.payload = payload(ai_api_key="sk-should-not-save-10",
                                     ai_remember_local=True)
        w.on_settings()
        log6 = w.log_panel.view.toPlainText()
        check("拒绝关闭保险箱：中止保存 AI 设置，旧 vault 保持不变",
              PV.decrypt_key("pw-old-9", vault_ui) == "sk-old-vault-9"
              and json.loads(ai_cfg_path.read_text(
                  encoding="utf-8"))["api_key_encrypted"] == ""
              and "未保存 AI 设置：已取消更新凭据保险箱" in log6
              and "sk-should-not-save-10" not in log6)

        # 6e. 口令不一致：警告且不保存/不写 vault
        warnings = []
        QMessageBox.warning = staticmethod(
            lambda *a, **k: warnings.append(
                " ".join(str(x) for x in a[1:])))
        before_cfg = ai_cfg_path.read_text(encoding="utf-8")
        FakeDialog.payload = payload(
            ai_api_key="sk-mismatch-11", ai_vault_password="aaa",
            ai_vault_password2="bbb")
        w.on_settings()
        check("两次保险箱口令不一致：警告并中止，vault/配置未变",
              warnings and "不一致" in warnings[0]
              and json.loads(ai_cfg_path.read_text(
                  encoding="utf-8"))["api_key_encrypted"] == ""
              and PV.decrypt_key("pw-old-9", vault_ui) == "sk-old-vault-9"
              and "sk-mismatch-11" not in ai_cfg_path.read_text(
                  encoding="utf-8"))

        # 6f. 取消勾选保险箱：必须确认，No 保留 / Yes 删除
        QMessageBox.question = staticmethod(
            lambda *a, **k: QMessageBox.StandardButton.No)
        FakeDialog.payload = payload(ai_vault_enabled=False)
        w.on_settings()
        check("设置里取消勾选保险箱但拒绝确认：保留 vault 且不保存",
              vault_ui.is_file()
              and "未关闭凭据保险箱；未保存 AI 设置"
              in w.log_panel.view.toPlainText())
        QMessageBox.question = staticmethod(
            lambda *a, **k: QMessageBox.StandardButton.Yes)
        w.on_settings()
        check("设置里确认关闭保险箱：删除 credential_vault.json",
              not vault_ui.exists()
              and "已关闭凭据保险箱" in w.log_panel.view.toPlainText())
    finally:
        ACtrl.SettingsDialog = orig_dialog
        QMessageBox.question = orig_question
        QMessageBox.warning = orig_warning

    print("7. SettingsDialog 保险箱控件状态 + 退出清空会话")
    dlg = SettingsDialog({
        "vault_portable": True, "vault_crypto_ok": True,
        "ai_vault_enabled": True, "ai_remember_local": False})
    vals = dlg.values()
    check("SettingsDialog：便携+可用时启用勾选与口令输入",
          dlg.chk_vault.isEnabled() and dlg.chk_vault.isChecked()
          and dlg.edit_vault_pw.isEnabled()
          and dlg.edit_vault_pw2.isEnabled()
          and vals["ai_remember_local"] is False
          and vals["ai_vault_enabled"] is True)
    dlg.close()
    dlg2 = SettingsDialog({
        "vault_portable": False, "vault_crypto_ok": True,
        "ai_vault_enabled": False})
    check("SettingsDialog：非便携时禁用保险箱并说明",
          not dlg2.chk_vault.isEnabled()
          and "仅便携模式" in dlg2.lbl_vault_status.text()
          and not dlg2.edit_vault_pw.isEnabled())
    dlg2.close()
    dlg3 = SettingsDialog({
        "vault_portable": True, "vault_crypto_ok": False,
        "ai_vault_enabled": False})
    check("SettingsDialog：未安装加密组件时禁用并给换机重填提示",
          not dlg3.chk_vault.isEnabled()
          and "未安装加密组件，改用换机重填"
          in dlg3.lbl_vault_status.text()
          and "未安装加密组件，改用换机重填"
          in dlg3.chk_vault.toolTip())
    dlg3.close()

    w.ops._vault_password = "should-clear"
    w.ops._vault_key = "sk-should-clear"
    w.close()
    app.processEvents()
    check("主窗口关闭清空会话内存口令与 key",
          w.ops._vault_password is None and w.ops._vault_key is None)
    UP.disable_portable()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())