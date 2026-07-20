"""Keep domestic WorkBuddy cache discounts in New API's effective CacheRatio option."""

import json
import os
import sqlite3
import sys


DOMESTIC_CACHE_RATIOS = {
    'hy3-preview': 0.1,
    'glm-5.2': 0.1,
    'glm-5.1': 0.1,
    'glm-5v-turbo': 0.1,
    'minimax-m3': 0.1,
    'kimi-k2.7-code': 0.1,
    'kimi-k2.6': 0.1,
    'deepseek-v4-flash': 0.02,
    'deepseek-v4-pro': 0.0083,
    'x-dsv4p': 0.0083,
    'x-dsv4f': 0.02,
    'x-glm5.2': 0.1,
    'x-glm5.1': 0.1,
    'x-glm5v': 0.1,
    'x-kimi2.7code': 0.1,
    'x-kimi2.6': 0.1,
    'x-hy3': 0.1,
    'x-mxm3': 0.1,
}


def apply_cache_ratios(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT value FROM options WHERE key = 'CacheRatio'").fetchone()
        existing = json.loads(row[0]) if row and row[0] else {}
        existing.update(DOMESTIC_CACHE_RATIOS)
        encoded = json.dumps(existing, ensure_ascii=False, separators=(',', ':'))
        conn.execute(
            "INSERT INTO options (key, value) VALUES ('CacheRatio', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (encoded,),
        )
        conn.commit()
        return {'updated_models': len(DOMESTIC_CACHE_RATIOS)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else 'one-api.db'
    if not os.path.exists(path):
        raise SystemExit(f'database not found: {path}')
    print(json.dumps(apply_cache_ratios(path), ensure_ascii=False))
