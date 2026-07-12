"""Local, privacy-preserving failure statistics for receiver attempts."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .models import mask_phone


class FailureStats:
    def __init__(self, path: Path):
        self.path = Path(path)

    def record(self, channel: int, phone: str, code: str, waited_seconds: int) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "at": datetime.now(timezone.utc).isoformat(),
            "channel": channel,
            "phone": mask_phone(phone),
            "code": code,
            "waited_seconds": waited_seconds,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")

    def summary(self) -> dict:
        codes = Counter()
        total = 0
        if not self.path.exists():
            return {"total": 0, "codes": {}}
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
                codes[event["code"]] += 1
                total += 1
            except (ValueError, KeyError, TypeError):
                continue
        return {"total": total, "codes": dict(codes)}
