# Xianyu Permanent Fallback Priority Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permanently keep `Xianyu-Buddy-5200` at priority `80`, with both dashboard and NewAPI routing records refreshed consistently.

**Architecture:** Extract the existing priority calculation and SQLite synchronization into two focused functions in `get_credits.py`. The pure policy function fixes the Xianyu fallback priority at `80`; the database function updates both `channels` and `abilities` for every enabled channel participating in the refresh.

**Tech Stack:** Python 3, `sqlite3`, `unittest`, existing five-minute `local_proxy.js` scheduler, SSH/SCP deployment.

## Global Constraints

- Preserve all unrelated dirty-worktree changes.
- Do not change channel keys, status, model lists, billing behavior, or official-channel priorities.
- Xianyu remains enabled as a fallback with priority `80` and weight `1`.
- Never print API keys or user tokens during tests or deployment verification.

---

### Task 1: Make Xianyu priority policy explicit and testable

**Files:**
- Create: `tests/test_get_credits_priority.py`
- Modify: `get_credits.py:1-15`
- Modify: `get_credits.py:381-427`

**Interfaces:**
- Produces: `XIANYU_FALLBACK_PRIORITY: int = 80`
- Produces: `build_priority_updates(rows, channel_expirations, channel_credits_left) -> dict[int, int]`
- Consumes: channel rows shaped as `(id, name, key, status)`.

- [ ] **Step 1: Write the failing policy test**

Create `tests/test_get_credits_priority.py` with:

```python
import unittest

import get_credits


class GetCreditsPriorityTests(unittest.TestCase):
    def test_xianyu_is_a_lower_priority_fallback(self):
        rows = [
            (1, "Tencent-CodeBuddy-1", "ck_official", 1),
            (13, "Xianyu-Buddy-5200", "buddy_sk_fallback", 1),
        ]

        priorities = get_credits.build_priority_updates(
            rows,
            channel_expirations={1: 1000},
            channel_credits_left={1: 100.0},
        )

        self.assertEqual(priorities[1], 100)
        self.assertEqual(priorities[13], 80)
        self.assertLess(priorities[13], priorities[1])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the test and verify RED**

Run:

```powershell
python -m unittest tests.test_get_credits_priority.GetCreditsPriorityTests.test_xianyu_is_a_lower_priority_fallback -v
```

Expected: `ERROR` because `get_credits.build_priority_updates` does not exist.

- [ ] **Step 3: Add the minimal priority-policy implementation**

Add near the imports in `get_credits.py`:

```python
XIANYU_FALLBACK_PRIORITY = 80
```

Add before `get_credits()`:

```python
def build_priority_updates(rows, channel_expirations, channel_credits_left):
    expiring_channels = sorted(channel_expirations.items(), key=lambda item: item[1])
    priority_updates = {
        channel_id: 100 - index
        for index, (channel_id, _) in enumerate(expiring_channels)
    }

    for channel_id, _name, key, status in rows:
        if key and key.startswith("ck_") and status == 1:
            priority_updates.setdefault(channel_id, 0)

    for channel_id, name, key, status in rows:
        if not key or status != 1:
            continue
        name_lower = (name or "").lower()
        if key.startswith("ck_"):
            credits_left = channel_credits_left.get(channel_id, 0.0)
            if credits_left > 0.05:
                if "-virtual" in name_lower or "-v" in name_lower.split("-"):
                    import re
                    match = re.search(r"-(\d+)-", name_lower)
                    priority_updates[channel_id] = 200 + int(match.group(1)) if match else 200
                elif "-duplicate" in name_lower or "-dup" in name_lower or "-d" in name_lower.split("-"):
                    priority_updates[channel_id] = 150
            else:
                priority_updates[channel_id] = 0
        elif key.startswith("buddy_sk_") or "xianyu" in name_lower:
            priority_updates[channel_id] = XIANYU_FALLBACK_PRIORITY

    return priority_updates
```

Replace the inline priority calculation inside `get_credits()` with:

```python
priority_updates = build_priority_updates(
    rows,
    channel_expirations,
    channel_credits_left,
)
```

- [ ] **Step 4: Run the policy test and verify GREEN**

Run:

```powershell
python -m unittest tests.test_get_credits_priority.GetCreditsPriorityTests.test_xianyu_is_a_lower_priority_fallback -v
```

Expected: `OK`, one test run.

- [ ] **Step 5: Commit the policy change**

```powershell
git add -- get_credits.py tests/test_get_credits_priority.py
git commit -m "fix: lower xianyu fallback priority"
```

---

### Task 2: Synchronize Xianyu into NewAPI abilities

**Files:**
- Modify: `tests/test_get_credits_priority.py`
- Modify: `get_credits.py:428-468`

**Interfaces:**
- Consumes: `db_path: str`, channel rows `(id, name, key, status)`, and `priority_updates: dict[int, int]`.
- Produces: `apply_priority_updates(db_path, rows, priority_updates) -> None`.
- Side effects: updates `channels.priority/weight` and upserts `abilities.priority/weight`.

- [ ] **Step 1: Write the failing database synchronization test**

Extend `tests/test_get_credits_priority.py` imports:

```python
import os
import sqlite3
import tempfile
```

Add this test method:

```python
    def test_priority_refresh_updates_xianyu_channel_and_abilities(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        db_path = handle.name
        try:
            connection = sqlite3.connect(db_path)
            connection.executescript(
                """
                CREATE TABLE channels (
                    id INTEGER PRIMARY KEY,
                    name TEXT,
                    key TEXT,
                    status INTEGER,
                    models TEXT,
                    "group" TEXT,
                    priority INTEGER,
                    weight INTEGER
                );
                CREATE TABLE abilities (
                    "group" TEXT,
                    model TEXT,
                    channel_id INTEGER,
                    enabled INTEGER,
                    priority INTEGER,
                    weight INTEGER,
                    UNIQUE("group", model, channel_id)
                );
                INSERT INTO channels VALUES (
                    13, 'Xianyu-Buddy-5200', 'buddy_sk_fallback', 1,
                    'glm-5.2,deepseek-v4-flash', 'default', 120, 100
                );
                INSERT INTO abilities VALUES (
                    'default', 'glm-5.2', 13, 1, 120, 100
                );
                """
            )
            connection.commit()
            connection.close()

            rows = [(13, "Xianyu-Buddy-5200", "buddy_sk_fallback", 1)]
            get_credits.apply_priority_updates(db_path, rows, {13: 80})

            connection = sqlite3.connect(db_path)
            channel = connection.execute(
                "SELECT priority, weight FROM channels WHERE id = 13"
            ).fetchone()
            abilities = connection.execute(
                "SELECT model, priority, weight FROM abilities "
                "WHERE channel_id = 13 ORDER BY model"
            ).fetchall()
            connection.close()

            self.assertEqual(channel, (80, 1))
            self.assertEqual(
                abilities,
                [
                    ("deepseek-v4-flash", 80, 1),
                    ("glm-5.2", 80, 1),
                ],
            )
        finally:
            os.unlink(db_path)
```

- [ ] **Step 2: Run the synchronization test and verify RED**

Run:

```powershell
python -m unittest tests.test_get_credits_priority.GetCreditsPriorityTests.test_priority_refresh_updates_xianyu_channel_and_abilities -v
```

Expected: `ERROR` because `get_credits.apply_priority_updates` does not exist.

- [ ] **Step 3: Extract the minimal database synchronization function**

Add before `get_credits()`:

```python
def apply_priority_updates(db_path, rows, priority_updates):
    if not priority_updates:
        return

    connection = sqlite3.connect(db_path)
    try:
        cursor = connection.cursor()
        channel_models = {}
        channel_groups = {}
        for channel_id, _name, key, status in rows:
            if not key or status != 1 or channel_id not in priority_updates:
                continue
            cursor.execute(
                'SELECT models, "group" FROM channels WHERE id = ?',
                (channel_id,),
            )
            row = cursor.fetchone()
            if row:
                channel_models[channel_id] = row[0]
                channel_groups[channel_id] = row[1] or "default"

        for channel_id, priority in priority_updates.items():
            weight = min(max(100 - (100 - priority) * 15, 1), 100) if priority > 0 else 1
            cursor.execute(
                "UPDATE channels SET priority = ?, weight = ? WHERE id = ?",
                (priority, weight, channel_id),
            )
            models = [
                model.strip()
                for model in channel_models.get(channel_id, "").split(",")
                if model.strip()
            ]
            group = channel_groups.get(channel_id, "default")
            for model in models:
                cursor.execute(
                    'INSERT INTO abilities ("group", model, channel_id, enabled, priority, weight) '
                    'VALUES (?, ?, ?, 1, ?, ?) '
                    'ON CONFLICT("group", model, channel_id) DO UPDATE SET '
                    'enabled=1, priority=excluded.priority, weight=excluded.weight',
                    (group, model, channel_id, priority, weight),
                )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
```

Replace the existing inline SQLite update block with:

```python
apply_priority_updates(db_path, rows, priority_updates)
```

Keep the existing surrounding `try/except` that writes `[DB Update Error]` to stderr.

- [ ] **Step 4: Run both priority tests and the related regression tests**

Run:

```powershell
python -m unittest tests.test_get_credits_priority tests.test_get_stats tests.test_sync_cache_ratios -v
```

Expected: all tests report `OK` with no failures or errors.

- [ ] **Step 5: Commit the routing synchronization change**

```powershell
git add -- get_credits.py tests/test_get_credits_priority.py
git commit -m "fix: sync fallback priority into abilities"
```

---

### Task 3: Deploy and verify persistence on the server

**Files:**
- Deploy: `get_credits.py` to `/root/codebuddy2api/get_credits.py`
- Runtime data: `/root/codebuddy2api/one-api.db`

**Interfaces:**
- Consumes: SSH key `C:\Users\Sakura\.ssh\id_ed25519` and server `root@59.110.165.151`.
- Produces: channel 13 priority `80`, weight `1` in both `channels` and all enabled `abilities` rows.

- [ ] **Step 1: Re-run the full local verification immediately before deployment**

```powershell
python -m unittest tests.test_get_credits_priority tests.test_get_stats tests.test_sync_cache_ratios -v
python -m py_compile get_credits.py
```

Expected: all tests `OK`; compilation exits successfully without output.

- [ ] **Step 2: Deploy the single changed runtime file**

```powershell
scp -i "$env:USERPROFILE\.ssh\id_ed25519" get_credits.py root@59.110.165.151:/root/codebuddy2api/get_credits.py
```

Expected: exit code `0`.

- [ ] **Step 3: Trigger one refresh without exposing credentials**

```powershell
ssh -i "$env:USERPROFILE\.ssh\id_ed25519" root@59.110.165.151 "cd /root/codebuddy2api && python3 get_credits.py >/dev/null"
```

Expected: exit code `0`.

- [ ] **Step 4: Verify both routing tables**

Run a remote Python query that prints only non-sensitive routing fields:

```python
import json
import sqlite3

connection = sqlite3.connect('/root/codebuddy2api/one-api.db')
channel = connection.execute(
    'SELECT id, name, status, priority, weight FROM channels WHERE id = 13'
).fetchone()
abilities = connection.execute(
    'SELECT COUNT(*), MIN(priority), MAX(priority), MIN(weight), MAX(weight) '
    'FROM abilities WHERE channel_id = 13 AND enabled = 1'
).fetchone()
connection.close()
print(json.dumps({'channel': channel, 'abilities': abilities}, ensure_ascii=False))
```

Expected: channel priority/weight are `80/1`; all nine enabled ability records have `80/1`.

- [ ] **Step 5: Verify persistence after the next five-minute scheduler refresh**

Record the latest scheduler log cursor, then watch `docker compose logs local_proxy` until a new `Channel priorities refreshed from billing API` line arrives. Query the same two database summaries again.

Expected: both `channels` and `abilities` remain `80/1` after the scheduler executes the deployed code.

- [ ] **Step 6: Verify official routing remains preferred**

Send one minimal authenticated `glm-5.2` request through `http://127.0.0.1:3000/v1/chat/completions`, reading token id `8` inside the remote diagnostic script without printing it. Query the newest NewAPI consumption log.

Expected: HTTP `200`; `channel_id` is an enabled official channel with priority greater than `80`, not channel `13`.

- [ ] **Step 7: Final workspace check**

```powershell
git status --short
git log -3 --oneline
```

Expected: only the user's pre-existing unrelated dirty files remain; the plan's code and test files are committed.
