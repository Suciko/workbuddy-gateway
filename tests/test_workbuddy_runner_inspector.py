from workbuddy_runner.inspector import LocalAccountInspector


def test_inspector_returns_the_locally_logged_in_account(tmp_path):
    info_path = tmp_path / "workbuddy-desktop.info"
    info_path.write_text('{"account":{"uid":"u-1"},"auth":{"accessToken":"token"}}', encoding="utf-8")

    result = LocalAccountInspector(info_path=info_path, sleep=lambda _: None).wait_for_new_account()

    assert result["account"]["uid"] == "u-1"
    assert result["auth"]["accessToken"] == "token"


def test_inspector_rejects_a_missing_or_invalid_local_account(tmp_path):
    inspector = LocalAccountInspector(info_path=tmp_path / "missing.json", sleep=lambda _: None, attempts=1)

    assert inspector.wait_for_new_account() is None
