from workbuddy_runner.server import ServerCredentialUploader


class Response:
    status_code = 200


class Session:
    def __init__(self):
        self.calls = []

    def post(self, url, headers, json, timeout):
        self.calls.append((url, headers, json, timeout))
        return Response()


def test_server_uploader_sends_a_credential_without_phone_number():
    session = Session()
    uploader = ServerCredentialUploader("http://server:8001", "server-key", session=session)

    uploader({"account": {"uid": "uid-1", "nickname": "name"}, "auth": {"accessToken": "raw"}}, "account_1-Virtual")

    url, headers, payload, timeout = session.calls[0]
    assert url == "http://server:8001/codebuddy/v1/credentials"
    assert headers == {"Authorization": "Bearer server-key"}
    assert payload == {"bearer_token": "raw", "user_id": "uid-1", "filename": "synced_account_1-Virtual.json", "nickname": "name"}
    assert timeout == 15
