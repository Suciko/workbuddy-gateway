"""Read current WorkBuddy quota before a credential is imported."""

from __future__ import annotations

from datetime import datetime, timedelta

import requests


RESOURCE_URL = "https://copilot.tencent.com/v2/billing/meter/get-user-resource"


def get_available_credits(access_token: str, session=requests) -> float:
    """Return usable credits, or zero if the quota service cannot verify them."""
    now = datetime.now()
    payload = {
        "PageNumber": 1,
        "PageSize": 100,
        "ProductCode": "p_tcaca",
        "Status": [0, 3],
        "PackageEndTimeRangeBegin": now.strftime("%Y-%m-%d %H:%M:%S"),
        "PackageEndTimeRangeEnd": (now + timedelta(days=3650)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    token = access_token[3:] if access_token.startswith("ck_") else access_token
    try:
        response = session.post(
            RESOURCE_URL,
            json=payload,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=10,
        )
        if response.status_code != 200:
            return 0.0
        body = response.json()
        if body.get("code") != 0:
            return 0.0
        accounts = body.get("data", {}).get("Response", {}).get("Data", {}).get("Accounts") or []
        return sum(_remaining(account) for account in accounts)
    except Exception:
        return 0.0


def _remaining(account: dict) -> float:
    for key in ("CycleCapacityRemainPrecise", "CapacityRemainPrecise"):
        value = account.get(key)
        if value is None or value == "":
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return 0.0
