from workbuddy_runner.models import FailureCode, PhoneLease
from workbuddy_runner.runner import SingleAccountRunner
from workbuddy_runner.importer import AccountImporter


class Provider:
    def __init__(self, sms=None):
        self.sms = sms
        self.card_type = 2
        self.max_polls = 30
        self.blocked = False
        self.released = False

    def find_workbuddy_project(self):
        return object()

    def acquire_phone(self, _project):
        return PhoneLease("lease", "project", "13800138000")

    def wait_for_sms(self, _lease):
        return self.sms

    def block(self, _lease):
        self.blocked = True

    def release(self, _lease):
        self.released = True


class Driver:
    def __init__(self):
        self.confirmed = False

    def request_sms(self, _phone):
        pass

    def submit_sms(self, _code):
        pass

    def confirm_final_step(self):
        self.confirmed = True


class Inspector:
    def wait_for_new_account(self):
        return {"account": {"uid": "new"}}


class Importer:
    def __init__(self):
        self.called = False

    def accept_current_account(self, _account):
        self.called = True
        return {"status": "imported"}


class Stats:
    def __init__(self):
        self.events = []

    def record(self, **event):
        self.events.append(event)


def test_no_sms_blocks_and_never_imports():
    provider = Provider(sms=None)
    importer = Importer()

    result = SingleAccountRunner(provider, Driver(), Inspector(), importer, max_attempts=1).run()

    assert result.failure is FailureCode.NO_SMS
    assert provider.blocked is True
    assert provider.released is True
    assert importer.called is False


def test_no_sms_is_recorded_with_fixed_channel_and_sixty_second_wait():
    provider = Provider(sms=None)
    stats = Stats()

    SingleAccountRunner(provider, Driver(), Inspector(), Importer(), stats=stats, max_attempts=5).run()

    assert len(stats.events) == 5
    assert all(
        e == {
            "channel": 2,
            "phone": "13800138000",
            "code": "no_sms",
            "waited_seconds": 60,
        }
        for e in stats.events
    )


def test_sms_success_imports_after_account_is_detected():
    provider = Provider(sms={"sms": "123456"})
    importer = Importer()
    driver = Driver()

    result = SingleAccountRunner(provider, driver, Inspector(), importer).run()

    assert result.failure is None
    # Automated final confirmation is bypassed in favor of manual login
    assert importer.called is True


def test_importer_rejects_existing_uid_without_writing_channel(tmp_path):
    calls = []
    importer = AccountImporter(
        workspace=tmp_path,
        channel_writer=lambda *_args: calls.append("channel"),
        credit_lookup=lambda _name: 100,
        uploader=lambda *_args: calls.append("upload"),
        restart=lambda: calls.append("restart"),
    )
    (tmp_path / "accounts" / "account_1-Virtual").mkdir(parents=True)
    (tmp_path / "accounts" / "account_1-Virtual" / "workbuddy-desktop.info").write_text(
        '{"account":{"uid":"existing"}}', encoding="utf-8"
    )

    result = importer.accept_current_account({"account": {"uid": "existing"}, "auth": {"accessToken": "raw"}})

    assert result["status"] == "already_imported"
    assert calls == []


def test_importer_writes_channel_only_when_quota_is_positive(tmp_path):
    calls = []
    importer = AccountImporter(
        workspace=tmp_path,
        channel_writer=lambda key, name: calls.append((key, name)) or {"ok": True, "name": name},
        credit_lookup=lambda _name: 100,
        uploader=lambda _info, _name: calls.append("upload"),
        restart=lambda: calls.append("restart"),
    )
    source = tmp_path / "current" / "workbuddy-desktop.info"
    source.parent.mkdir(parents=True)
    source.write_text('{"account":{"uid":"new"}}', encoding="utf-8")
    importer.auth_info_path = source

    result = importer.accept_current_account({"account": {"uid": "new"}, "auth": {"accessToken": "raw"}})

    assert result["status"] == "imported"
    assert calls == ["upload", ("ck_raw", "Tencent-CodeBuddy-1-Virtual"), "restart"]


def test_importer_rolls_back_if_upload_fails(tmp_path):
    calls = []
    def fail_upload(*_args):
        raise ValueError("upload failed")

    importer = AccountImporter(
        workspace=tmp_path,
        channel_writer=lambda *_args: calls.append("channel"),
        credit_lookup=lambda _name: 100,
        uploader=fail_upload,
        restart=lambda: calls.append("restart"),
    )
    source = tmp_path / "current" / "workbuddy-desktop.info"
    source.parent.mkdir(parents=True)
    source.write_text('{"account":{"uid":"new"}}', encoding="utf-8")
    importer.auth_info_path = source

    result = importer.accept_current_account({"account": {"uid": "new"}, "auth": {"accessToken": "raw"}})

    assert result["status"] == "import_error"
    assert "服务器同步失败" in result["detail"]
    assert calls == []
    assert not (tmp_path / "accounts" / "account_1-Virtual").exists()


def test_importer_checks_raw_token_quota_before_creating_a_channel(tmp_path):
    calls = []
    importer = AccountImporter(
        workspace=tmp_path,
        channel_writer=lambda *_args: calls.append("channel"),
        credit_lookup=lambda token: calls.append(("quota", token)) or 0,
        uploader=lambda *_args: calls.append("upload"),
        restart=lambda: calls.append("restart"),
    )
    source = tmp_path / "current" / "workbuddy-desktop.info"
    source.parent.mkdir(parents=True)
    source.write_text('{"account":{"uid":"new"}}', encoding="utf-8")
    importer.auth_info_path = source

    result = importer.accept_current_account({"account": {"uid": "new"}, "auth": {"accessToken": "raw"}})

    assert result["status"] == "quota_empty"
    assert calls == [("quota", "raw")]
    assert not (tmp_path / "accounts").exists()


def test_importer_backs_up_workbuddy_state_after_quota_passes(tmp_path):
    state = tmp_path / "state"
    (state / "local_storage").mkdir(parents=True)
    (state / "sessions").mkdir()
    (state / "local_storage" / "value.txt").write_text("local", encoding="utf-8")
    (state / "sessions" / "session.txt").write_text("session", encoding="utf-8")
    for name in ("workbuddy.db", "settings.json", "user-state.json"):
        (state / name).write_text(name, encoding="utf-8")
    auth = state / "auth.info"
    auth.write_text('{"account":{"uid":"new"}}', encoding="utf-8")
    importer = AccountImporter(
        workspace=tmp_path / "workspace",
        channel_writer=lambda *_args: {"ok": True},
        credit_lookup=lambda _token: 1,
        uploader=lambda *_args: None,
        restart=lambda: None,
    )
    importer.auth_info_path = auth
    importer.state_root = state

    importer.accept_current_account({"account": {"uid": "new"}, "auth": {"accessToken": "raw"}})

    backup = tmp_path / "workspace" / "accounts" / "account_1-Virtual"
    assert (backup / "workbuddy-desktop.info").exists()
    assert (backup / "local_storage" / "value.txt").read_text(encoding="utf-8") == "local"
    assert (backup / "sessions" / "session.txt").read_text(encoding="utf-8") == "session"
    assert (backup / "workbuddy.db").exists()
