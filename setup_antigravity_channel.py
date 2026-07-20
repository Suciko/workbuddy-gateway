# -*- coding: utf-8 -*-
"""
一键配置 Antigravity 反代渠道到 NewAPI：
1. 创建 Antigravity 渠道（admin 专属分组）
2. 更新管理员用户分组为 default,admin
3. 注册模型能力到 abilities 表
4. 添加 vendor 和 model 图标映射
"""
import argparse
import sqlite3
import json
import sys
import os
import time
from urllib.request import Request, urlopen

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'one-api.db')

# Antigravity 反代配置
ANTIGRAVITY_BASE_URL = 'http://127.0.0.1:8002'
ANTIGRAVITY_GROUP = 'admin'  # 管理员专属分组
ANTIGRAVITY_KEY = 'sk-antigravity-dummy'  # Antigravity 反代不需要真实 key

PUBLIC_MODELS = (
    'claude-opus-4-6-thinking',
    'claude-sonnet-4-6',
    'gemini-3.1-pro-high',
    'gemini-3.1-pro-low',
    'gemini-3.5-flash-high',
    'gemini-3.5-flash-medium',
    'gemini-3.5-flash-low',
    'gemini-3-flash',
)

MODEL_MAPPING = {
    'claude-opus-4-6-thinking': 'claude-opus-4-6-thinking',
    'claude-sonnet-4-6': 'claude-sonnet-4-6',
    'gemini-3.1-pro-high': 'gemini-pro-agent',
    'gemini-3.1-pro-low': 'gemini-3.1-pro-low',
    'gemini-3.5-flash-high': 'gemini-3-flash-agent',
    'gemini-3.5-flash-medium': 'gemini-3.5-flash-low',
    'gemini-3.5-flash-low': 'gemini-3.5-flash-extra-low',
    'gemini-3-flash': 'gemini-3-flash',
}

MODEL_RATIOS = {
    'claude-opus-4-6-thinking': 2.5,
    'claude-sonnet-4-6': 1.5,
    'gemini-3.1-pro-high': 1.0,
    'gemini-3.1-pro-low': 1.0,
    'gemini-3.5-flash-high': 0.75,
    'gemini-3.5-flash-medium': 0.75,
    'gemini-3.5-flash-low': 0.75,
    'gemini-3-flash': 0.25,
}

COMPLETION_RATIOS = {
    model: (5.0 if model.startswith('claude-') else 6.0)
    for model in PUBLIC_MODELS
}

CACHE_RATIOS = {model: 0.1 for model in PUBLIC_MODELS}

GEMINI_PRO_TIERED_EXPR = (
    'len <= 200000 ? '
    'tier("standard", p * 2 + c * 12 + cr * 0.2) : '
    'tier("long_context", p * 4 + c * 18 + cr * 0.4)'
)

BILLING_MODES = {
    'gemini-3.1-pro-high': 'tiered_expr',
    'gemini-3.1-pro-low': 'tiered_expr',
}

BILLING_EXPRESSIONS = {
    'gemini-3.1-pro-high': GEMINI_PRO_TIERED_EXPR,
    'gemini-3.1-pro-low': GEMINI_PRO_TIERED_EXPR,
}

MODEL_DESCRIPTIONS = {
    'claude-opus-4-6-thinking': 'Claude Opus 4.6 Thinking · $5 input / $25 output per 1M tokens',
    'claude-sonnet-4-6': 'Claude Sonnet 4.6 · $3 input / $15 output per 1M tokens',
    'gemini-3.1-pro-high': 'Gemini 3.1 Pro High · ≤200K $2/$12, >200K $4/$18 per 1M tokens',
    'gemini-3.1-pro-low': 'Gemini 3.1 Pro Low · ≤200K $2/$12, >200K $4/$18 per 1M tokens',
    'gemini-3.5-flash-high': 'Gemini 3.5 Flash High · $1.50 input / $9 output per 1M tokens',
    'gemini-3.5-flash-medium': 'Gemini 3.5 Flash Medium · $1.50 input / $9 output per 1M tokens',
    'gemini-3.5-flash-low': 'Gemini 3.5 Flash Low · $1.50 input / $9 output per 1M tokens',
    'gemini-3-flash': 'Gemini 3 Flash Preview · $0.50 input / $3 output per 1M tokens',
}

MODEL_ENDPOINTS = json.dumps({
    'openai': {'path': '/v1/chat/completions', 'method': 'POST'},
    'anthropic': {'path': '/v1/messages', 'method': 'POST'},
}, ensure_ascii=False, separators=(',', ':'))


def validate_upstream_models(available_models):
    missing = sorted(set(MODEL_MAPPING.values()) - set(available_models))
    if missing:
        raise ValueError('missing upstream models: ' + ', '.join(missing))


def fetch_available_models(models_url, timeout=10):
    request = Request(
        models_url,
        headers={'Authorization': f'Bearer {ANTIGRAVITY_KEY}'},
        method='GET',
    )
    with urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    data = payload.get('data')
    if not isinstance(data, list):
        raise ValueError('Antigravity /v1/models response is missing data list')
    model_ids = {
        item.get('id') for item in data
        if isinstance(item, dict) and isinstance(item.get('id'), str)
    }
    validate_upstream_models(model_ids)
    return model_ids


def _validate_database_schema(db_path):
    if not os.path.isfile(db_path):
        raise FileNotFoundError(f'database not found: {db_path}')
    required = {
        'channels': {'id', 'type', 'key', 'status', 'name', 'weight', 'created_time',
                     'base_url', 'models', 'group', 'model_mapping', 'priority', 'auto_ban'},
        'abilities': {'group', 'model', 'channel_id', 'enabled', 'priority', 'weight', 'tag'},
        'users': {'id', 'role', 'group'},
        'tokens': {'id', 'user_id', 'group', 'cross_group_retry'},
        'vendors': {'id', 'name', 'icon', 'status', 'created_time', 'updated_time'},
        'models': {'id', 'model_name', 'description', 'icon', 'vendor_id', 'endpoints',
                   'status', 'sync_official', 'created_time', 'updated_time',
                   'deleted_at', 'name_rule'},
        'options': {'key', 'value'},
    }
    conn = sqlite3.connect(f'file:{os.path.abspath(db_path)}?mode=ro', uri=True)
    try:
        for table, expected_columns in required.items():
            actual_columns = {
                row[1] for row in conn.execute(f'PRAGMA table_info([{table}])')
            }
            missing = expected_columns - actual_columns
            if missing:
                raise ValueError(
                    f'database table {table} is missing columns: '
                    + ', '.join(sorted(missing))
                )
    finally:
        conn.close()


def run_configuration(db_path, available_models, apply=False):
    validate_upstream_models(available_models)
    _validate_database_schema(db_path)
    if not apply:
        return {'mode': 'check', 'ready': True, 'model_count': len(PUBLIC_MODELS)}
    result = apply_configuration(db_path, available_models)
    return {
        'mode': 'apply',
        'ready': True,
        'model_count': result['model_count'],
        'channel_id': result['channel_id'],
    }


def _merge_json_option(conn, key, updates):
    row = conn.execute('SELECT value FROM options WHERE key = ?', (key,)).fetchone()
    current = json.loads(row[0]) if row else {}
    if not isinstance(current, dict):
        raise ValueError(f'option {key} must contain a JSON object')
    current.update(updates)
    value = json.dumps(current, ensure_ascii=False, separators=(',', ':'))
    conn.execute(
        'INSERT INTO options (key, value) VALUES (?, ?) '
        'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
        (key, value),
    )


def _merge_list_option(conn, key, additions):
    row = conn.execute('SELECT value FROM options WHERE key = ?', (key,)).fetchone()
    current = json.loads(row[0]) if row else []
    if not isinstance(current, list):
        raise ValueError(f'option {key} must contain a JSON array')
    for item in additions:
        if item not in current:
            current.append(item)
    value = json.dumps(current, ensure_ascii=False, separators=(',', ':'))
    conn.execute(
        'INSERT INTO options (key, value) VALUES (?, ?) '
        'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
        (key, value),
    )


def _set_option(conn, key, value):
    conn.execute(
        'INSERT INTO options (key, value) VALUES (?, ?) '
        'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
        (key, value),
    )


def _configure_admin_access(conn):
    usable_row = conn.execute(
        'SELECT value FROM options WHERE key = ?', ('UserUsableGroups',)
    ).fetchone()
    if usable_row:
        usable_groups = json.loads(usable_row[0])
        if not isinstance(usable_groups, dict):
            raise ValueError('option UserUsableGroups must contain a JSON object')
    else:
        usable_groups = {'default': '默认分组', 'vip': 'vip分组'}
    usable_groups['auto'] = '自动选择可用渠道'
    usable_groups.pop('admin', None)
    _set_option(
        conn,
        'UserUsableGroups',
        json.dumps(usable_groups, ensure_ascii=False, separators=(',', ':')),
    )
    _merge_json_option(conn, 'GroupRatio', {'admin': 1.0})
    _merge_list_option(conn, 'AutoGroups', ['default', 'admin'])
    _set_option(conn, 'DefaultUseAutoGroup', 'true')

    _sync_admin_access_conn(conn)

    # Older versions used SQLite triggers. New API rebuilds tables during its
    # GORM migrations, and cross-table triggers make that startup migration
    # fail while the users table is temporarily absent. The watcher performs
    # the same idempotent synchronization without modifying the schema.
    trigger_names = (
        'trg_antigravity_admin_user_insert',
        'trg_antigravity_admin_user_update',
        'trg_antigravity_admin_token_insert',
        'trg_antigravity_admin_token_update',
    )
    for trigger_name in trigger_names:
        conn.execute(f'DROP TRIGGER IF EXISTS {trigger_name}')


def _sync_admin_access_conn(conn):
    conn.execute("UPDATE users SET [group] = 'admin' WHERE role IN (10, 100)")
    conn.execute(
        "UPDATE users SET [group] = 'default' "
        "WHERE role NOT IN (10, 100) AND [group] = 'admin'"
    )
    conn.execute(
        "UPDATE tokens SET [group] = 'auto', cross_group_retry = 1 "
        "WHERE user_id IN (SELECT id FROM users WHERE role IN (10, 100)) "
        "AND COALESCE([group], '') IN ('', 'default', 'admin')"
    )


def sync_admin_access(db_path):
    """Run one idempotent administrator/group synchronization cycle."""
    conn = sqlite3.connect(db_path, timeout=5)
    try:
        conn.execute('BEGIN IMMEDIATE')
        _sync_admin_access_conn(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def watch_admin_access(db_path, interval=5, initial_delay=0):
    """Continuously grant role 10/100 users admin access without DB triggers."""
    if initial_delay:
        time.sleep(initial_delay)
    while True:
        try:
            sync_admin_access(db_path)
        except sqlite3.OperationalError as exc:
            print('admin access sync retry: ' + str(exc), file=sys.stderr, flush=True)
        time.sleep(interval)


def _upsert_vendor(conn, name, icon, now):
    row = conn.execute('SELECT id FROM vendors WHERE name = ?', (name,)).fetchone()
    if row:
        vendor_id = row[0]
        conn.execute(
            'UPDATE vendors SET icon=?, status=1, updated_time=? WHERE id=?',
            (icon, now, vendor_id),
        )
        return vendor_id
    cursor = conn.execute(
        'INSERT INTO vendors '
        '(name, description, icon, status, created_time, updated_time) '
        'VALUES (?, ?, ?, 1, ?, ?)',
        (name, f'{name} models', icon, now, now),
    )
    return cursor.lastrowid


def _upsert_model_metadata(conn, model, vendor_id, icon, now):
    row = conn.execute('SELECT id FROM models WHERE model_name = ?', (model,)).fetchone()
    values = (MODEL_DESCRIPTIONS[model], icon, vendor_id, MODEL_ENDPOINTS, now)
    if row:
        conn.execute(
            'UPDATE models SET description=?, icon=?, vendor_id=?, endpoints=?, '
            'status=1, sync_official=0, updated_time=?, deleted_at=NULL, name_rule=0 '
            'WHERE id=?',
            values + (row[0],),
        )
        return
    conn.execute(
        'INSERT INTO models '
        '(model_name, description, icon, tags, vendor_id, endpoints, status, '
        'sync_official, created_time, updated_time, deleted_at, name_rule) '
        'VALUES (?, ?, ?, ?, ?, ?, 1, 0, ?, ?, NULL, 0)',
        (model, MODEL_DESCRIPTIONS[model], icon, '', vendor_id,
         MODEL_ENDPOINTS, now, now),
    )


def apply_configuration(db_path, available_models):
    validate_upstream_models(available_models)
    conn = sqlite3.connect(db_path)
    try:
        now = int(time.time())
        models = ','.join(PUBLIC_MODELS)
        mapping = json.dumps(MODEL_MAPPING, ensure_ascii=False, separators=(',', ':'))
        conn.execute('BEGIN IMMEDIATE')
        existing = conn.execute(
            "SELECT id FROM channels WHERE name = ?", ('Antigravity-Proxy',)
        ).fetchone()
        if existing:
            channel_id = existing[0]
            conn.execute(
                'UPDATE channels SET type=14, key=?, status=1, weight=1, '
                'base_url=?, models=?, [group]=?, model_mapping=?, priority=0, '
                'auto_ban=0 WHERE id=?',
                (ANTIGRAVITY_KEY, ANTIGRAVITY_BASE_URL, models,
                 ANTIGRAVITY_GROUP, mapping, channel_id),
            )
        else:
            cursor = conn.execute(
                'INSERT INTO channels '
                '(type, key, status, name, weight, created_time, base_url, models, '
                '[group], model_mapping, priority, auto_ban) '
                'VALUES (14, ?, 1, ?, 1, ?, ?, ?, ?, ?, 0, 0)',
                (ANTIGRAVITY_KEY, 'Antigravity-Proxy', now,
                 ANTIGRAVITY_BASE_URL, models, ANTIGRAVITY_GROUP, mapping),
            )
            channel_id = cursor.lastrowid

        conn.execute('DELETE FROM abilities WHERE channel_id = ?', (channel_id,))
        conn.executemany(
            'INSERT INTO abilities '
            '([group], model, channel_id, enabled, priority, weight, tag) '
            'VALUES (?, ?, ?, 1, 0, 1, ?)',
            [(ANTIGRAVITY_GROUP, model, channel_id, '') for model in PUBLIC_MODELS],
        )
        anthropic_vendor_id = _upsert_vendor(conn, 'Anthropic', 'Anthropic.Color', now)
        google_vendor_id = _upsert_vendor(conn, 'Google', 'Google.Color', now)
        for model in PUBLIC_MODELS:
            is_claude = model.startswith('claude-')
            _upsert_model_metadata(
                conn,
                model,
                anthropic_vendor_id if is_claude else google_vendor_id,
                'Anthropic.Color' if is_claude else 'Google.Color',
                now,
            )
        _merge_json_option(conn, 'ModelRatio', MODEL_RATIOS)
        _merge_json_option(conn, 'CompletionRatio', COMPLETION_RATIOS)
        _merge_json_option(conn, 'CacheRatio', CACHE_RATIOS)
        _merge_json_option(conn, 'billing_setting.billing_mode', BILLING_MODES)
        _merge_json_option(conn, 'billing_setting.billing_expr', BILLING_EXPRESSIONS)
        _configure_admin_access(conn)
        conn.commit()
        return {'channel_id': channel_id, 'model_count': len(PUBLIC_MODELS)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Configure admin-only AntiGravity models in New API.'
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='validate without writing')
    mode.add_argument('--apply', action='store_true', help='apply the database changes')
    mode.add_argument(
        '--watch-admins', action='store_true',
        help='continuously synchronize administrator groups and tokens',
    )
    parser.add_argument('--db', default=DB_PATH, help='path to one-api.db')
    parser.add_argument('--interval', type=float, default=5, help='watch interval in seconds')
    parser.add_argument(
        '--initial-delay', type=float, default=0,
        help='delay the first administrator synchronization',
    )
    parser.add_argument(
        '--models-url',
        default=ANTIGRAVITY_BASE_URL + '/v1/models',
        help='AntiGravity OpenAI-compatible models endpoint',
    )
    args = parser.parse_args(argv)
    if args.watch_admins:
        _validate_database_schema(args.db)
        watch_admin_access(args.db, args.interval, args.initial_delay)
        return 0
    available_models = fetch_available_models(args.models_url)
    result = run_configuration(args.db, available_models, apply=args.apply)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
