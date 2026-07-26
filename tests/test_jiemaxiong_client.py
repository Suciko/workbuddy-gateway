from dataclasses import dataclass

import pytest

from workbuddy_runner.jiemaxiong import JiemaxiongClient


@dataclass
class Call:
    method: str
    url: str
    headers: dict | None = None
    json: dict | None = None


class Response:
    def __init__(self, payload):
        self.payload = payload
        self.status_code = 200

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = []

    def get(self, url, **_kwargs):
        self.calls.append(Call("GET", url))
        return Response(self.payloads.pop(0))

    def post(self, url, headers=None, json=None, **_kwargs):
        self.calls.append(Call("POST", url, headers, json))
        return Response(self.payloads.pop(0))


def test_client_uses_channel_three_and_authorization_token():
    session = FakeSession([
        {"code": 200, "msg": "ok"},
        {"code": 0, "data": {"auth": "provider-token"}},
        {"code": 0, "data": {"itemlist": [{"item_id": "wb", "item_name": "腾讯科技 WorkBuddy"}]}},
        {"code": 0, "data": {"comid": "lease", "phone": "13800138000"}},
    ])
    client = JiemaxiongClient("card-key", session=session, sleep=lambda _: None)

    lease = client.acquire_phone(client.find_workbuddy_project())

    assert lease.phone == "13800138000"
    assert "cardType=2" in session.calls[-1].url
    assert session.calls[-1].headers["Authorization"] == "provider-token"


def test_sms_timeout_returns_none_and_block_posts_lease():
    session = FakeSession([
        {"code": 200, "msg": "ok"},
        {"code": 0, "data": {"auth": "provider-token"}},
        {"code": 0, "data": None},
        {"code": 0, "data": None},
        {"code": 0},
    ])
    client = JiemaxiongClient("card-key", session=session, sleep=lambda _: None, max_polls=2)
    lease = client.lease_type(comid="lease", project_id="wb", phone="13800138000")

    assert client.wait_for_sms(lease) is None
    client.block(lease)
    assert session.calls[-1].url.endswith("api/block")
    assert session.calls[-1].json == {"id": "wb", "phone": "13800138000"}


def test_client_uses_only_the_supported_receiver_channel():
    session = FakeSession([
        {"code": 200, "msg": "ok"},
        {"code": 0, "data": {"auth": "provider-token"}},
        {"code": 0, "data": {"itemlist": [{"item_id": "wb", "item_name": "腾讯科技"}]}},
        {"code": 0, "data": {"comid": "lease", "phone": "13800138000"}},
    ])
    client = JiemaxiongClient("card-key", session=session, sleep=lambda _: None)

    client.acquire_phone(client.find_workbuddy_project())

    assert "cardType=2" in session.calls[-1].url


def test_client_rejects_channel_selection():
    with pytest.raises(TypeError):
        JiemaxiongClient("card-key", card_type=0)


def test_client_defaults_to_a_sixty_second_sms_window():
    client = JiemaxiongClient("card-key", session=FakeSession([]), sleep=lambda _: None)

    assert client.max_polls == 30
