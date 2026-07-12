"""Safely vet and import only the current locally logged-in account."""

from __future__ import annotations

import json
from pathlib import Path


class AccountImporter:
    def __init__(self, workspace, channel_writer, credit_lookup, uploader, restart):
        self.workspace = Path(workspace)
        self.channel_writer = channel_writer
        self.credit_lookup = credit_lookup
        self.uploader = uploader
        self.restart = restart

    def known_uids(self) -> set[str]:
        accounts = self.workspace / "accounts"
        found = set()
        if not accounts.exists():
            return found
        for info_path in accounts.glob("*/workbuddy-desktop.info"):
            try:
                found.add(json.loads(info_path.read_text(encoding="utf-8"))["account"]["uid"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return found

    def accept_current_account(self, info: dict) -> dict:
        uid = str(info.get("account", {}).get("uid") or "")
        if not uid:
            return {"status": "import_error", "detail": "缺少账号 UID"}
        if uid in self.known_uids():
            return {"status": "already_imported"}
        return {"status": "import_error", "detail": "账号备份尚未完成"}
