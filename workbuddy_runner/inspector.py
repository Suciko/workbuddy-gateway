"""Read the WorkBuddy account that was just written by the local client."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable


DEFAULT_INFO_PATH = (
    Path.home()
    / "AppData"
    / "Local"
    / "CodeBuddyExtension"
    / "Data"
    / "Public"
    / "auth"
    / "workbuddy-desktop.info"
)


class LocalAccountInspector:
    def __init__(self, info_path=DEFAULT_INFO_PATH, sleep: Callable[[float], None] = time.sleep, attempts: int = 30):
        self.info_path = Path(info_path)
        self.sleep = sleep
        self.attempts = attempts

    def wait_for_new_account(self) -> dict | None:
        for attempt in range(self.attempts):
            account = self._read_account()
            if account is not None:
                return account
            if attempt + 1 < self.attempts:
                self.sleep(2)
        return None

    def _read_account(self) -> dict | None:
        try:
            data = json.loads(self.info_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        uid = data.get("account", {}).get("uid")
        token = data.get("auth", {}).get("accessToken")
        return data if uid and token else None
