"""Safely vet and import only the current locally logged-in account."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path


class AccountImporter:
    def __init__(self, workspace, channel_writer, credit_lookup, uploader, restart):
        self.workspace = Path(workspace)
        self.channel_writer = channel_writer
        self.credit_lookup = credit_lookup
        self.uploader = uploader
        self.restart = restart
        self.auth_info_path = Path.home() / "AppData" / "Local" / "CodeBuddyExtension" / "Data" / "Public" / "auth" / "workbuddy-desktop.info"
        self.state_root = Path.home() / ".workbuddy"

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

    def accept_current_account(self, info: dict | None) -> dict:
        if info is None:
            return {"status": "import_error", "detail": "WorkBuddy 尚未完成本机登录"}
        uid = str(info.get("account", {}).get("uid") or "")
        if not uid:
            return {"status": "import_error", "detail": "缺少账号 UID"}
        if uid in self.known_uids():
            return {"status": "already_imported"}
        access_token = str(info.get("auth", {}).get("accessToken") or "")
        if not access_token:
            return {"status": "import_error", "detail": "缺少访问令牌"}
        if self.credit_lookup(access_token) <= 0:
            return {"status": "quota_empty"}
        account_name = self._allocate_account_name()
        target = self.workspace / "accounts" / account_name
        target.mkdir(parents=True)
        self._backup_state(target)
        
        # 优先将凭证上传至服务器；若上传失败，回滚并删除本地备份目录
        try:
            self.uploader(info, account_name)
        except Exception as exc:
            shutil.rmtree(target, ignore_errors=True)
            return {"status": "import_error", "detail": f"服务器同步失败: {exc}"}

        channel_name = "Tencent-CodeBuddy-" + account_name.removeprefix("account_")
        channel = self.channel_writer("ck_" + access_token, channel_name)
        if not channel or not channel.get("ok"):
            return {"status": "import_error", "detail": "渠道创建失败"}
        self.restart()
        return {"status": "imported", "channel_name": channel_name}

    def _backup_state(self, target: Path) -> None:
        shutil.copy2(self.auth_info_path, target / "workbuddy-desktop.info")
        for directory in ("local_storage", "sessions"):
            source = self.state_root / directory
            if source.is_dir():
                shutil.copytree(source, target / directory, dirs_exist_ok=True)
        for filename in ("workbuddy.db", "workbuddy.db-shm", "workbuddy.db-wal", "settings.json", "user-state.json"):
            source = self.state_root / filename
            if source.is_file():
                shutil.copy2(source, target / filename)

    def _allocate_account_name(self) -> str:
        max_index = 0
        accounts = self.workspace / "accounts"
        if accounts.exists():
            for path in accounts.iterdir():
                match = re.fullmatch(r"account_(\d+)(?:-Virtual)?", path.name)
                if match:
                    max_index = max(max_index, int(match.group(1)))
        return f"account_{max_index + 1}-Virtual"
