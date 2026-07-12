# WorkBuddy 单号试跑器 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 创建一个 Windows 桌面单号试跑器，通过接码熊接口自动取号、收码、淘汰失败号码，并在 WorkBuddy 登录成功后自动验收和导入合格账号。

**Architecture:** 新建独立的 `workbuddy_runner` Python 包，把凭据加密、接码熊 HTTP 客户端、运行状态机和账号导入分开。Tkinter 窗口仅负责展示状态与触发单次运行；业务逻辑不依赖界面，因而可用模拟 HTTP 会话测试。OAuth 链接由 WorkBuddy 发起后交给 `OAuthUrlSource`；首版自动监视剪贴板，取不到时明确提示用户粘贴链接，不读取浏览器 Cookie、存储或密码。

**Tech Stack:** Python 3、标准库 Tkinter/ctypes/crypt32、requests、pytest、现有 `upsert_channel.py` 与 `get_credits.py`。

## Global Constraints

- 仅 Windows；接码熊卡密使用当前 Windows 用户的 DPAPI 加密保存。
- 每次仅处理一个号码，短信轮询间隔 2 秒，最长 180 秒。
- 仅接码熊 `cardType=2`（渠道 3 / 虚卡）和“腾讯科技 / WorkBuddy”项目。
- 不记录完整手机号、卡密、验证码、JWT 或 `ck_` 密钥。
- 无短信调用 `block`；中止或超时调用 `outPhone`；失败绝不创建渠道。
- 在腾讯页面的最终账号创建/明确确认步骤前暂停并显示确认按钮。
- 不实现第三方密钥删除、会话踢出、额度抢占或多账号并发。

---

## File Structure

- `workbuddy_runner/models.py`：不可变的运行结果、失败码和号码租约数据类型。
- `workbuddy_runner/secure_store.py`：DPAPI 加密读写和脱敏工具。
- `workbuddy_runner/jiemaxiong.py`：接码熊登录、域名回退、项目搜索、取号、收码、拉黑和释放。
- `workbuddy_runner/oauth.py`：验证 WorkBuddy OAuth URL，监控剪贴板并提供手动粘贴回退。
- `workbuddy_runner/importer.py`：备份登录态、调用已有渠道写入函数、上传服务器凭据并刷新服务。
- `workbuddy_runner/runner.py`：单号状态机和依赖注入边界。
- `workbuddy_single_runner.py`：Tkinter 可见桌面窗口与后台线程。
- `start_workbuddy_single_runner.vbs`：隐藏控制台的双击启动器。
- `tests/test_workbuddy_runner_models.py`：数据类型、脱敏、失败分类。
- `tests/test_workbuddy_runner_secure_store.py`：加密存储抽象。
- `tests/test_jiemaxiong_client.py`：提供商 HTTP 协议与失败分支。
- `tests/test_workbuddy_runner.py`：状态机与“失败不导入”集成行为。

---

### Task 1: 建立可测试的数据模型与脱敏规则

**Files:**
- Create: `workbuddy_runner/__init__.py`
- Create: `workbuddy_runner/models.py`
- Test: `tests/test_workbuddy_runner_models.py`

**Interfaces:**
- Produces: `FailureCode`、`RunStage`、`PhoneLease`、`RunResult`、`mask_phone(value: str) -> str`。
- Consumes: 无。

- [ ] **Step 1: Write the failing test**

```python
from workbuddy_runner.models import FailureCode, PhoneLease, mask_phone

def test_mask_phone_keeps_only_prefix_and_suffix():
    assert mask_phone("16750839795") == "167****9795"

def test_phone_lease_carries_provider_identifiers():
    lease = PhoneLease(comid="lease-1", project_id="project-1", phone="16750839795")
    assert lease.phone == "16750839795"
    assert FailureCode.NO_SMS.value == "no_sms"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_workbuddy_runner_models.py -v`

Expected: FAIL because `workbuddy_runner` does not exist.

- [ ] **Step 3: Write minimal implementation**

```python
from dataclasses import dataclass
from enum import Enum

class FailureCode(str, Enum):
    NO_SMS = "no_sms"
    PHONE_REJECTED = "phone_rejected"
    VERIFICATION_FAILED = "verification_failed"
    OAUTH_EXPIRED = "oauth_expired"
    ALREADY_IMPORTED = "already_imported"
    QUOTA_EMPTY = "quota_empty"
    PROVIDER_ERROR = "provider_error"
    IMPORT_ERROR = "import_error"

@dataclass(frozen=True)
class PhoneLease:
    comid: str
    project_id: str
    phone: str

def mask_phone(value: str) -> str:
    return value if len(value) < 7 else f"{value[:3]}****{value[-4:]}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_workbuddy_runner_models.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add workbuddy_runner/__init__.py workbuddy_runner/models.py tests/test_workbuddy_runner_models.py
git commit -m "feat: add WorkBuddy runner data models"
```

### Task 2: 添加 DPAPI 卡密存储

**Files:**
- Create: `workbuddy_runner/secure_store.py`
- Test: `tests/test_workbuddy_runner_secure_store.py`

**Interfaces:**
- Produces: `SecretStore(path, protector, unprotector)` with `save(secret)` and `load() -> str | None`。
- Consumes: injectable `protect(bytes) -> bytes` and `unprotect(bytes) -> bytes`; production adapter calls Windows DPAPI.

- [ ] **Step 1: Write the failing test**

```python
from workbuddy_runner.secure_store import SecretStore

def test_secret_store_persists_only_protected_bytes(tmp_path):
    store = SecretStore(tmp_path / "provider.bin", protector=lambda value: b"x" + value,
                        unprotector=lambda value: value[1:])
    store.save("card-secret")
    assert (tmp_path / "provider.bin").read_bytes() == b"xcard-secret"
    assert store.load() == "card-secret"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_workbuddy_runner_secure_store.py -v`

Expected: FAIL because `SecretStore` is missing.

- [ ] **Step 3: Write minimal implementation**

```python
class SecretStore:
    def __init__(self, path, protector, unprotector):
        self.path = path
        self.protector = protector
        self.unprotector = unprotector

    def save(self, secret):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(self.protector(secret.encode("utf-8")))

    def load(self):
        if not self.path.exists():
            return None
        return self.unprotector(self.path.read_bytes()).decode("utf-8")
```

Then add a `WindowsDpapi` adapter using `CryptProtectData` and `CryptUnprotectData`; only `workbuddy_single_runner.py` constructs this production adapter.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_workbuddy_runner_secure_store.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add workbuddy_runner/secure_store.py tests/test_workbuddy_runner_secure_store.py
git commit -m "feat: store provider secret with DPAPI"
```

### Task 3: 实现接码熊接口客户端

**Files:**
- Create: `workbuddy_runner/jiemaxiong.py`
- Test: `tests/test_jiemaxiong_client.py`

**Interfaces:**
- Produces: `JiemaxiongClient(card_key, session, sleep)` with `authenticate()`、`find_workbuddy_project()`、`acquire_phone(project)`、`wait_for_sms(lease)`、`block(lease)` and `release(lease)`。
- Consumes: `PhoneLease` and `FailureCode` from `models.py`.

- [ ] **Step 1: Write the failing test**

```python
from workbuddy_runner.jiemaxiong import JiemaxiongClient

def test_client_uses_channel_three_and_bearer_token(fake_session):
    fake_session.queue_json({"code": 0, "data": {"auth": "provider-token"}})
    fake_session.queue_json({"code": 0, "data": {"itemlist": [{"item_id": "wb", "item_name": "腾讯科技"}]}})
    fake_session.queue_json({"code": 0, "data": {"comid": "lease", "phone": "16750839795"}})
    client = JiemaxiongClient("card-key", session=fake_session, sleep=lambda _: None)
    lease = client.acquire_phone(client.find_workbuddy_project())
    assert lease.phone == "16750839795"
    assert "cardType=2" in fake_session.calls[-1].url
    assert fake_session.calls[-1].headers["Authorization"] == "provider-token"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_jiemaxiong_client.py -v`

Expected: FAIL because `JiemaxiongClient` is missing.

- [ ] **Step 3: Write minimal implementation**

```python
DOMAINS = (
    "https://119.91.95.195:81/",
    "https://api.jiemaxiong.com/",
    "https://api1.jiema666.top/",
)
CARD_TYPE = 2

class JiemaxiongClient:
    def wait_for_sms(self, lease):
        for _ in range(90):
            result = self._post("api/getSms?cardType=2", {
                "comid": lease.comid, "id": lease.project_id, "phone": lease.phone,
            })
            if result.get("data"):
                return result["data"]
            self.sleep(2)
        return None
```

For each domain, `GET api2` must return `{"code": 200, "msg": "ok"}` before it is selected. `authenticate()` sends `POST api/login` with `{"user": card_key}`, retains only `data.auth` in memory, and sends it as `Authorization` on every later request. `find_workbuddy_project()` sends `POST api/serach?cardType=2` with `{"key": "腾讯科技"}` and selects the item whose name contains `腾讯科技` or `workbuddy`. `acquire_phone()` sends the chosen `item_id`, `item_name`, `type: 2`, empty `phone` and `pre`, and `igblack: false` to `POST api/getPhone?cardType=2`. A nonzero provider code raises `ProviderError`; an empty phone raises `PhoneUnavailable`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_jiemaxiong_client.py -v`

Expected: PASS, including domain fallback, SMS polling, block and release cases.

- [ ] **Step 5: Commit**

```bash
git add workbuddy_runner/jiemaxiong.py tests/test_jiemaxiong_client.py
git commit -m "feat: add Jiemaxiong provider client"
```

### Task 4: 编写 OAuth 链接来源与单号状态机

**Files:**
- Create: `workbuddy_runner/oauth.py`
- Create: `workbuddy_runner/runner.py`
- Test: `tests/test_workbuddy_runner.py`

**Interfaces:**
- Produces: `validate_oauth_url(url) -> str`、`ClipboardOAuthUrlSource`、`SingleAccountRunner.run()`。
- Consumes: `JiemaxiongClient`, OAuth page driver, account inspector and importer.

- [ ] **Step 1: Write the failing test**

```python
from workbuddy_runner.models import FailureCode
from workbuddy_runner.runner import SingleAccountRunner

def test_no_sms_blocks_and_never_imports(fake_provider, fake_driver, fake_inspector, fake_importer):
    fake_provider.wait_result = None
    result = SingleAccountRunner(fake_provider, fake_driver, fake_inspector, fake_importer).run()
    assert result.failure is FailureCode.NO_SMS
    assert fake_provider.blocked is True
    assert fake_importer.called is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_workbuddy_runner.py -v`

Expected: FAIL because `SingleAccountRunner` is missing.

- [ ] **Step 3: Write minimal implementation**

```python
class SingleAccountRunner:
    def run(self):
        project = self.provider.find_workbuddy_project()
        lease = self.provider.acquire_phone(project)
        try:
            self.driver.request_sms(lease.phone)
            sms = self.provider.wait_for_sms(lease)
            if not sms:
                self.provider.block(lease)
                return RunResult.failed(FailureCode.NO_SMS, lease.phone)
            self.driver.submit_sms(sms["sms"])
            account = self.inspector.wait_for_new_account()
            return self._accept_or_reject(account, lease)
        finally:
            self.provider.release(lease)
```

`validate_oauth_url` accepts only `https://www.codebuddy.cn/login/` URLs containing `platform=workbuddy` and a nonempty `state`. The clipboard source watches for 120 seconds; if none appears the GUI provides an explicit paste field instead of accessing browser storage.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_workbuddy_runner.py -v`

Expected: PASS for no-SMS, provider failure, success, duplicate UID and empty-quota branches.

- [ ] **Step 5: Commit**

```bash
git add workbuddy_runner/oauth.py workbuddy_runner/runner.py tests/test_workbuddy_runner.py
git commit -m "feat: add single account runner state machine"
```

### Task 5: 接入现有账号导入与可见桌面窗口

**Files:**
- Create: `workbuddy_runner/importer.py`
- Create: `workbuddy_single_runner.py`
- Create: `start_workbuddy_single_runner.vbs`
- Modify: `.gitignore`
- Test: `tests/test_workbuddy_runner.py`

**Interfaces:**
- Produces: `AccountImporter.accept_current_account()` and a Tkinter window with Start, Save Card Key, Paste OAuth URL, Confirm Final Step and Cancel actions.
- Consumes: `upsert_channel.upsert`, current `workbuddy-desktop.info`, cloud credentials endpoint and `get_credits.py` output.

- [ ] **Step 1: Write the failing test**

```python
from workbuddy_runner.importer import AccountImporter

def test_importer_rejects_existing_uid_without_writing_channel(tmp_path, monkeypatch):
    importer = AccountImporter(workspace=tmp_path, uploader=lambda _: None, restart=lambda: None)
    monkeypatch.setattr(importer, "known_uids", lambda: {"existing"})
    result = importer.accept_current_account({"account": {"uid": "existing"}})
    assert result.status == "already_imported"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_workbuddy_runner.py::test_importer_rejects_existing_uid_without_writing_channel -v`

Expected: FAIL because `AccountImporter` is missing.

- [ ] **Step 3: Write minimal implementation**

```python
class AccountImporter:
    def accept_current_account(self, info):
        uid = info["account"]["uid"]
        if uid in self.known_uids():
            return ImportResult(status="already_imported")
        account_name = self.allocate_account_name("Virtual")
        target = self.workspace / "accounts" / account_name
        self.copy_state_files(target)
        key = "ck_" + info["auth"]["accessToken"]
        channel_name = "Tencent-CodeBuddy-" + account_name.removeprefix("account_")
        channel = upsert_channel.upsert(key, channel_name)
        if not channel["ok"]:
            return ImportResult(status="import_error")
        credits = self.fetch_credits(channel["name"])
        if credits.left <= 0:
            return ImportResult(status="quota_empty")
        self.upload_credential(info, account_name)
        self.restart_webapi()
        return ImportResult(status="imported", channel_name=channel["name"])
```

The UI runs `SingleAccountRunner` in a worker thread and relays status through `queue.Queue`. It displays only masked phone numbers and masked identifiers. Add `workbuddy_runner/secrets.bin` and run logs to `.gitignore`. The VBS launcher invokes `pythonw.exe` and opens the window without a console.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_workbuddy_runner.py -v`

Expected: PASS. Then run: `python -m py_compile workbuddy_single_runner.py workbuddy_runner/*.py`

Expected: exit code 0.

- [ ] **Step 5: Commit**

```bash
git add workbuddy_runner workbuddy_single_runner.py start_workbuddy_single_runner.vbs .gitignore tests/test_workbuddy_runner.py
git commit -m "feat: add WorkBuddy single account desktop runner"
```

### Task 6: 验证单号试跑与桌面交付

**Files:**
- Modify: `README.md`
- Modify: `USAGE.md`
- Test: `tests/test_workbuddy_runner_models.py`, `tests/test_workbuddy_runner_secure_store.py`, `tests/test_jiemaxiong_client.py`, `tests/test_workbuddy_runner.py`

**Interfaces:**
- Produces: documented one-number workflow and a desktop shortcut pointing to `start_workbuddy_single_runner.vbs`.
- Consumes: completed GUI launcher.

- [ ] **Step 1: Write the failing documentation check**

```python
from pathlib import Path

def test_usage_documents_oauth_url_fallback():
    text = Path("USAGE.md").read_text(encoding="utf-8")
    assert "粘贴 OAuth 链接" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_workbuddy_runner.py::test_usage_documents_oauth_url_fallback -v`

Expected: FAIL until the user guide is updated.

- [ ] **Step 3: Write minimal documentation and create shortcut**

Document the first-run card-key prompt, WorkBuddy login click, OAuth URL paste fallback, each failure class, and the guarantee that no failed run adds a channel. Create a desktop `.lnk` whose target is `wscript.exe` and argument is the VBS launcher path.

- [ ] **Step 4: Run full verification**

Run: `python -m pytest tests/test_workbuddy_runner_models.py tests/test_workbuddy_runner_secure_store.py tests/test_jiemaxiong_client.py tests/test_workbuddy_runner.py -v`

Expected: all tests PASS.

Run: `python -m py_compile workbuddy_single_runner.py workbuddy_runner/*.py`

Expected: exit code 0.

- [ ] **Step 5: Perform one authorized manual smoke test and commit**

Start the desktop tool without entering a card key; confirm it asks for one. Do not obtain a number during this check. Then commit only documentation and launcher files.

```bash
git add README.md USAGE.md start_workbuddy_single_runner.vbs tests/test_workbuddy_runner.py
git commit -m "docs: document WorkBuddy single account runner"
```

## Plan Self-Review

- Spec coverage: Tasks 1–3 cover secret storage and provider APIs; Task 4 covers one-number state transitions and OAuth URL handling; Task 5 covers account vetting/import; Task 6 covers visible usage and verification.
- Placeholder scan: no deferred implementation placeholders; OAuth URL fallback is explicitly defined rather than hidden.
- Type consistency: `PhoneLease`, `FailureCode`, `JiemaxiongClient`, `SingleAccountRunner` and `AccountImporter` are introduced before consumption.
