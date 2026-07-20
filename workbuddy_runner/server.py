"""Minimal client for adding an accepted credential to the user's server."""

from __future__ import annotations

import requests


class ServerCredentialUploader:
    def __init__(self, server_url: str, access_key: str, session=requests):
        self.server_url = server_url.rstrip("/")
        self.access_key = access_key
        self.session = session

    def __call__(self, info: dict, account_name: str) -> None:
        account = info.get("account") or {}
        auth = info.get("auth") or {}
        response = self.session.post(
            self.server_url + "/codebuddy/v1/credentials",
            headers={"Authorization": f"Bearer {self.access_key}"},
            json={
                "bearer_token": auth["accessToken"],
                "user_id": account["uid"],
                "filename": f"synced_{account_name}.json",
                "nickname": account.get("nickname") or "",
            },
            timeout=15,
        )
        if response.status_code >= 300:
            raise RuntimeError("服务器未接受该凭证")
