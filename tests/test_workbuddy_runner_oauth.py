import pytest
from threading import Thread
from time import sleep

from workbuddy_runner.oauth import ConfirmationGate, validate_oauth_url


def test_validate_oauth_url_accepts_workbuddy_state():
    url = "https://www.codebuddy.cn/login/?platform=workbuddy&state=abc-123&version=5.1.5"

    assert validate_oauth_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "https://www.codebuddy.cn/login/?platform=workbuddy",
        "https://example.com/login/?platform=workbuddy&state=abc",
        "https://www.codebuddy.cn/login/?platform=other&state=abc",
    ],
)
def test_validate_oauth_url_rejects_non_workbuddy_links(url):
    with pytest.raises(ValueError):
        validate_oauth_url(url)


def test_confirmation_gate_waits_until_user_confirms():
    gate = ConfirmationGate()
    completed = []
    thread = Thread(target=lambda: (gate.wait(), completed.append(True)))
    thread.start()
    sleep(0.02)
    assert completed == []
    gate.confirm()
    thread.join(timeout=1)
    assert completed == [True]
