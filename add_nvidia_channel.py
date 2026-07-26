# -*- coding: utf-8 -*-
import sqlite3
import json
import sys
import os
import time

DB_PATH = 'one-api.db'


def resolve_nvidia_api_key():
    key = os.getenv('NVIDIA_API_KEY', '').strip()
    if not key:
        raise ValueError('NVIDIA_API_KEY environment variable is required')
    return key


def add_nvidia():
    if not os.path.exists(DB_PATH):
        return {"ok": False, "error": "one-api.db not found"}

    now = int(time.time())
    try:
        key = resolve_nvidia_api_key()
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    name = "NVIDIA-Backup-DeepSeek"
    base_url = "https://integrate.api.nvidia.com"
    models = "deepseek-v4-pro,deepseek-v4-flash"
    model_mapping = json.dumps({
        "deepseek-v4-pro": "deepseek-ai/deepseek-v4-pro",
        "deepseek-v4-flash": "deepseek-ai/deepseek-v4-flash"
    })
    priority = 5

    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        # Check if exists
        c.execute("SELECT id FROM channels WHERE name = ?", (name,))
        row = c.fetchone()

        if row:
            cid = row[0]
            c.execute("""
                UPDATE channels
                SET type = 1, key = ?, status = 1, weight = 1, base_url = ?,
                    models = ?, model_mapping = ?, priority = ?, auto_ban = 1
                WHERE id = ?
            """, (key, base_url, models, model_mapping, priority, cid))
            action = "updated"
        else:
            c.execute("""
                INSERT INTO channels (type, key, status, name, weight, created_time,
                                     base_url, models, "group", priority, auto_ban, model_mapping)
                VALUES (1, ?, 1, ?, 1, ?, ?, ?, 'default', ?, 1, ?)
            """, (key, name, now, base_url, models, priority, model_mapping))
            cid = c.lastrowid
            action = "created"

        # Update abilities table
        c.execute("DELETE FROM abilities WHERE channel_id = ?", (cid,))
        for m in models.split(','):
            c.execute("""
                INSERT INTO abilities ("group", model, channel_id, enabled, priority, weight)
                VALUES ('default', ?, ?, 1, ?, 1)
            """, (m, cid, priority))

        conn.commit()
        conn.close()
        return {"ok": True, "action": action, "channel_id": cid, "name": name, "priority": priority}

    except Exception as e:
        try:
            conn.close()
        except:
            pass
        return {"ok": False, "error": str(e)}

if __name__ == '__main__':
    if len(sys.argv) > 1:
        DB_PATH = sys.argv[1]
    print(json.dumps(add_nvidia()))
