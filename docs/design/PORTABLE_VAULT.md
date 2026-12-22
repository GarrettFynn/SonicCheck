# 便携凭据保险箱（v3.0.0 批 10，D-13）

> 一句话：便携模式下，可选口令把 AI API Key 用 **scrypt + AES-256-GCM** 加密进
> `<active_config_dir>/credential_vault.json`，随 U 盘走；新机器输入口令即可解锁，明文不落盘。
> 代码位置：`core/portable_vault.py`（Qt-free，惰性导入 `cryptography`）、`core/ai_config.py`
> （`key_status` 与 `save(remember_local=...)`）、`core/user_paths.py`（`_PORTABLE_FILES`）、
> `app_controllers.py`（解锁/保存同步）、`main_window.py`（非阻塞解锁提示条）、`widgets/settings_dialog.py`（保险箱控件）。
> 相关文档：[AI_ASSIST.md](AI_ASSIST.md)、[MULTI_LIBRARY.md](MULTI_LIBRARY.md)、[DATA_MODEL.md](DATA_MODEL.md)。

## 1. 目标、非目标与威胁边界

**目标**

- 便携模式换机（无法用原机 DPAPI 解密）时，用户可用口令解锁 AI Key，而不是只能重填；
- 文件只保存 salt / nonce / 密文，不保存口令、派生密钥或明文 key；
- `cryptography` 未安装或 `scrypt` 不可用时**禁用保险箱并提示「未安装加密组件，改用换机重填」**，
  绝不降级为明文；AI 不可用不影响任何本地功能。

**非目标**

- 不做云同步/账号体系；不替代本机 DPAPI；不自动上传口令或密文；
- 不防御恶意软件、键盘记录、内存抓取或弱口令暴力破解；
- **忘记口令无法恢复**（只能重填 API Key 或重新设置保险箱）。

## 2. 文件位置与格式

- 默认路径：`core/user_paths.active_config_dir() / "credential_vault.json"`；
  便携模式下即 `<曲库根>/.soniccheck/config/credential_vault.json`；也支持显式 `path=` 参数（测试隔离）。
- `_PORTABLE_FILES` 已包含 `credential_vault.json`（与 `ai_config.json` / `libraries.json` / `settings.ini` 同批）；
  `enable_portable` 复制时**目标已存在不覆盖**，若 U 盘已有 vault 会在说明中提示
  「U 盘已有凭据保险箱（credential_vault.json），未覆盖，请先确认或手动处理」；源不存在时跳过不报错。
  `disable_portable` 仍只删本机指针，保留 U 盘配置与 vault。

**JSON（version 1）**

```json
{
  "version": 1,
  "kdf": "scrypt",
  "kdf_params": {"n": 32768, "r": 8, "p": 1, "dklen": 32, "salt": "<base64 16B>"},
  "cipher": "aes-256-gcm",
  "aad": "soniccheck-vault-v1",
  "nonce": "<base64 12B>",
  "ciphertext": "<base64 AES-GCM 密文+16B tag>"
}
```

- 固定常量：`VAULT_FILENAME="credential_vault.json"`、`VAULT_VERSION=1`、`KDF_NAME="scrypt"`、
  `KDF_PARAMS={"n":32768,"r":8,"p":1,"dklen":32}`、`SCRYPT_MAXMEM=64*1024*1024`、
  `CIPHER_NAME="aes-256-gcm"`、`AAD_TEXT="soniccheck-vault-v1"`、`_SALT_LEN=16`、`_NONCE_LEN=12`；
- KDF：`hashlib.scrypt(password.encode("utf-8"), salt=salt16, n=32768, r=8, p=1, dklen=32,
  maxmem=64*1024*1024)`；**必须显式传 `maxmem`（至少 64 MiB）**——Python 3.11/OpenSSL 默认 32 MiB 上限会被
  `128*n*r=33,554,432` 触发 `ValueError: memory limit exceeded`；`scrypt` 不可用（`ValueError` /
  `AttributeError` 等）转 `VaultUnavailableError` 并禁用保险箱，不降级；
- 加密：`from cryptography.hazmat.primitives.ciphers.aead import AESGCM`（**只在函数内部惰性导入**）；
  `AESGCM(derived).encrypt(nonce12, key_utf8, AAD)`；每次加密/改口令生成新 16B salt + 新 12B nonce；
- 写入：先写 `credential_vault.json.tmp` 再 `os.replace` 原子替换，失败清理临时文件且不写明文。

## 3. 模块 API（`core/portable_vault.py`）

| 名称 | 说明 |
|---|---|
| `VaultError` / `VaultUnavailableError` / `VaultAuthError` / `VaultFormatError` | 异常层次；消息绝不含口令/key/密文 |
| `crypto_available() -> bool` | 惰性导入 AESGCM 且 scrypt 探针可用才返回 True |
| `vault_status(path=None) -> str` | `"unavailable"` / `"missing"` / `"ok"` / `"corrupt"`；只读校验，不写入 |
| `encrypt_key(key, password, path=None) -> (ok, note)` | 空 key/空口令/不可用直接返回失败；成功原子写 vault，note 不含敏感内容 |
| `decrypt_key(password, path=None) -> str` | 空口令抛 `VaultAuthError`；不可用抛 `VaultUnavailableError`；格式错/口令错/密文被改抛 `VaultAuthError` 或 `VaultFormatError` |
| `change_password(old_password, new_password, path=None) -> (ok, note)` | 校验旧口令解出 key 后，用新口令 + 新 salt/nonce 重加密；失败不写坏原文件 |
| `vault_path(path=None) -> Path` | 当前生效目录下的 `credential_vault.json`（支持 `path=` 覆盖） |

- 模块顶层**不导入** `cryptography`、不导入 Qt；未安装加密组件时模块仍可正常 import；
- `_parse_vault` 校验版本/KDF 参数/AAD/Base64/长度（salt 16B、nonce 12B、ciphertext 非空），
  不接受未知版本或参数。

## 4. 配置与凭据状态（`core/ai_config.py`）

- `config_version = 2`（v3.0-4）；`ai_config.json` 字段与本机 DPAPI 行为保持兼容；
- `load(path=None)` **纯读**：读 `ai_config.json` + 尝试 DPAPI 解密，不弹 UI、不读口令、不读 vault、不导入 `cryptography`；
- `key_status(cfg_or_path=None) -> str` 返回五态：

  | 状态 | 判定 |
  |---|---|
  | `no_portable` | 未传参数且当前未启用有效便携模式 |
  | `ok` | 原始 `api_key_encrypted` 为 `dpapi:` 且 DPAPI 解出非空 key；或原始非空非 `dpapi:` 旧明文字段（`dpapi.decrypt` 对非 `dpapi:` 原样返回，不误判） |
  | `undecryptable` | 原始为 `dpapi:` 但 DPAPI 解不开，且同目录无 vault |
  | `vault_locked` | DPAPI 无可用 key（缺失/解不开/配置损坏）且同目录存在 `credential_vault.json` |
  | `missing` | 无可用 key、无 vault（或路径为目录） |

- `save(cfg, path=None, remember_local=True)`：`api_key` 永不落盘；`remember_local=True` 且 key 非空时
  DPAPI 加密写入 `api_key_encrypted`，加密失败不写 key 并在 note 说明；
  `remember_local=False` 明确不写/不刷新 DPAPI 字段（`api_key_encrypted=""`），仅本次会话/保险箱可用；
- `key_fingerprint(path=None)` 只用于本机便携提示去重，不展示、不写日志。

## 5. 界面与控制器流程

### 5.1 启动/跟踪解锁提示

- `MainWindow` 顶部有隐藏的 `vault_locked_bar`（objectName `VaultLockedBar`）：
  文案「AI 凭据已锁定，解锁后可用（口令保护的便携凭据保险箱）」，按钮「解锁」「暂不」；
  未安装加密组件时「解锁」按钮禁用，tooltip「未安装加密组件，改用换机重填」；
- `_check_portable_vault_locked()`：仅当便携有效且 `key_status() == "vault_locked"` 时显示提示条并写日志
  （日志不含 key/密文）；启动后由 `QTimer.singleShot(0, ...)` 触发；便携模式启用后重新检查；
- 旧的 `PortableKeyBar`（`undecryptable` 时每机一次提示去填写）保留，互不替代。

### 5.2 解锁（`FileOpsController.on_unlock_ai_vault`）

1. 本会话已有 `_vault_key`：直接隐藏提示条并返回成功；
2. `crypto_available()` 为假：日志错误「凭据保险箱不可用：未安装加密组件，改用换机重填」；
3. `vault_status()` 为 `missing` / 非 `ok`：日志说明，不进入口令输入；
4. 使用 `QInputDialog` 口令输入框（`Password` 回显）最多重试 3 次：错误口令记录剩余次数；
   取消则按「未配置 AI」降级；
5. 解密成功：`_vault_password` / `_vault_key` **只保存在控制器内存**，日志「AI 凭据保险箱已解锁（本次会话有效，退出后自动锁定）」，
   隐藏提示条；`_load_ai_cfg()` 在配置无 key 时临时叠加内存 key 供 AI 功能使用。

### 5.3 保存设置与保险箱同步（`_handle_vault_settings`）

- 设置对话框 `SettingsDialog` 新增「便携凭据保险箱（AI API Key）」分组：
  状态标签、`chk_vault`「用口令保护 AI 凭据（便携保险箱）」、口令/确认口令输入框与其他控件；
  - 非便携模式：禁用并提示「保险箱仅便携模式可用」；
  - 未安装加密组件：禁用并提示「保险箱不可用：未安装加密组件，改用换机重填」；
  - 已启用时口令输入框 placeholder「留空保持当前口令；填写则修改」；
- 用户勾选启用/更新保险箱：
  - 必须便携有效 + 加密组件可用；新启用时需输入口令（两次输入不一致由控制器弹警告并中止保存）；
  - 修改口令：先用当前口令解密旧 vault 校验（最多 3 次），再用新口令重加密；
  - 含新 key / 新建 / 改口令时重新加密写入 vault；若会话无口令且提示后仍无法取得口令，
    必须二选一：输入口令更新保险箱，或明确确认**关闭保险箱并删除旧 `credential_vault.json`**；
    不留下过期密文，取消则「未保存 AI 设置」；
- 用户取消勾选且 vault 文件存在：必须确认「关闭凭据保险箱将删除口令保护的凭据文件 credential_vault.json；
  本机 DPAPI 保存的 key 不受影响」才删除；取消确认则不关闭、不保存 AI 设置；
- 保存 `ai_config` 时按 `remember_local`（「在本机记住 API Key」勾选）决定是否写/刷新 DPAPI 字段；
  `ai_cfg.api_key` 非空会更新会话内存 `_vault_key`；
- 日志只记录「凭据保险箱已更新 / 已关闭」等状态，绝不记录口令、key 或密文。

### 5.4 退出/关闭便携

- `MainWindow.closeEvent` 调 `ops.lock_ai_vault()` 清空 `_vault_password` / `_vault_key`；
- 关闭便携模式成功后同样 `lock_ai_vault()` 并隐藏 `vault_locked_bar`；
- U 盘上的 vault 文件保留，可随时重新启用便携并解锁。

## 6. 依赖、打包与失败模式

- `requirements.txt`：`cryptography>=42.0.0`；`requirements-freeze.txt` 记录实际解析
  `cryptography==51.0.1`、`cffi==2.1.1`、`pycparser==3.12`（均宽松许可：Apache-2.0 OR BSD-3-Clause / MIT-0 / BSD-3-Clause）；
- PyInstaller 打包需确认产物包含 `cryptography` 与 `cffi` 运行文件（`_rust.pyd` / `_cffi_backend` 等），
  打包版保险箱可用；未安装/缺失依赖时禁用提示而非崩溃；
- 安全日志红线：任何异常/日志消息均不得包含口令、API Key、密文或 `Authorization` 头；解锁后的 key 不落盘、不导出。

| 情况 | 行为 |
|---|---|
| `cryptography` 未安装或导入失败 | `crypto_available()=False`；`vault_status()="unavailable"`；按钮/复选框禁用并提示「未安装加密组件，改用换机重填」；不写 vault、不落明文 |
| `hashlib.scrypt` 不可用/参数错误 | 同上，`_derive_key` 转 `VaultUnavailableError`，不降级 |
| 口令错误 | `VaultAuthError`；解锁最多重试 3 次，全部失败按未配置 AI 降级 |
| vault 文件缺失/损坏/版本不匹配 | `VaultFormatError` / `vault_status()="corrupt"`；日志说明，不崩溃、不覆盖 |
| 写入中途失败 | 清理 `.tmp`，不覆盖原 vault，不写明文 |
| 忘记口令 | 无法恢复，只能关闭保险箱或重新填写 API Key |
| 换机后 DPAPI 解不开且 vault 在 | `key_status()="vault_locked"` → 非阻塞解锁提示条，解锁后本次会话可用 |
| 换机后 DPAPI 解不开且无 vault | `undecryptable` → 既有 `PortableKeyBar` 引导重填 |
| 启用便携时 U 盘已有 vault | 不覆盖，说明里提示先确认/手动处理 |

## 7. 验证

- `tests/test_portable_vault.py`（54 项）：惰性导入边界、scrypt+AES-GCM 往返/JSON 约束/错误口令/改口令/损坏/缺失、
  模拟 `cryptography` 导入失败与 scrypt 不可用禁用且不落盘、`_PORTABLE_FILES` 复制/不覆盖/无 vault 跳过、
  `ai_config.load()` 无 Qt/无 cryptography、`key_status` 五态与旧明文兼容、`remember_local`、
  控制器解锁/重试/取消/仅内存/日志脱敏、保存新 key 同步保险箱或明确关闭、关闭便携语义、设置对话框禁用状态；
- 打包与缺依赖降级验收见任务书 §六与 `docs/release/release_notes_v3.0.0.md`。