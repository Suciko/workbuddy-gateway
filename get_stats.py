import json
import os
import sqlite3
import sys
from urllib.parse import urlparse


if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')


def _is_net_input_proxy(base_url):
    """Local WorkBuddy and AntiGravity proxies report prompt tokens after cache reads."""
    hostname = (urlparse(base_url or '').hostname or '').lower()
    return hostname in {'127.0.0.1', 'localhost'}


def _empty_usage():
    return {
        'prompt_tokens': 0,          # Backward-compatible alias for total input tokens.
        'input_tokens': 0,           # Total input = net new input + cache reads.
        'net_input_tokens': 0,
        'cache_read_tokens': 0,
        'cache_write_tokens': 0,
        'completion_tokens': 0,
        'total_tokens': 0,
    }


def _usage_from_log(prompt_tokens, completion_tokens, other_str, base_url):
    try:
        other = json.loads(other_str) if other_str else {}
    except (TypeError, ValueError):
        other = {}

    cache_read_tokens = int(other.get('cache_tokens', 0) or 0)
    cache_write_tokens = int(other.get('cache_creation_tokens', 0) or 0)
    recorded_prompt_tokens = int(prompt_tokens or 0)
    completion_tokens = int(completion_tokens or 0)

    # New API stores a proxy response's prompt_tokens exactly as returned by the
    # proxy. Both local proxies return the billable net-new portion, whereas an
    # external channel returns its full input total.
    if _is_net_input_proxy(base_url):
        net_input_tokens = recorded_prompt_tokens
        input_tokens = net_input_tokens + cache_read_tokens
    else:
        input_tokens = recorded_prompt_tokens
        net_input_tokens = max(0, input_tokens - cache_read_tokens)

    return {
        'prompt_tokens': input_tokens,
        'input_tokens': input_tokens,
        'net_input_tokens': net_input_tokens,
        'cache_read_tokens': cache_read_tokens,
        'cache_write_tokens': cache_write_tokens,
        'completion_tokens': completion_tokens,
        'total_tokens': input_tokens + completion_tokens,
    }


def _add_usage(target, usage):
    for key, value in usage.items():
        target[key] = target.get(key, 0) + value


def _with_hit_rate(usage):
    input_tokens = usage['input_tokens']
    usage['cache_hit_rate'] = round(
        usage['cache_read_tokens'] * 100 / input_tokens, 2
    ) if input_tokens else 0.0
    return usage


def get_stats(db_path=None):
    db_path = db_path or 'one-api.db'
    if not os.path.exists(db_path):
        cloud_path = '/root/codebuddy2api/one-api.db'
        if os.path.exists(cloud_path):
            db_path = cloud_path
        else:
            return {'error': 'one-api.db not found'}

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT id, username, display_name, quota, used_quota, request_count FROM users')
        users_data = {}
        for user_id, username, display_name, quota, used_quota, request_count in cursor.fetchall():
            users_data[user_id] = {
                'id': user_id,
                'username': username,
                'display_name': display_name or username,
                'remaining_quota': quota,
                'used_quota': used_quota,
                'request_count': request_count,
                'quota_consumed': 0,
                'log_requests': 0,
                'avg_latency': 0.0,
                'latencies': [],
                **_empty_usage(),
            }

        cursor.execute(
            'SELECT logs.user_id, logs.model_name, logs.prompt_tokens, '
            'logs.completion_tokens, logs.quota, logs.use_time, logs.other, '
            'channels.base_url FROM logs '
            'LEFT JOIN channels ON channels.id = logs.channel_id '
            'WHERE logs.type = 2'
        )
        logs = cursor.fetchall()
        conn.close()

        global_usage = _empty_usage()
        global_quota = 0
        global_latencies = []
        global_requests = 0
        by_model = {}

        for user_id, model, prompt, completion, quota, use_time, other, base_url in logs:
            usage = _usage_from_log(prompt, completion, other, base_url)
            global_requests += 1
            global_quota += int(quota or 0)
            _add_usage(global_usage, usage)
            if use_time is not None:
                global_latencies.append(use_time)

            model_stats = by_model.setdefault(model, {'requests': 0, 'quota': 0, **_empty_usage()})
            model_stats['requests'] += 1
            model_stats['quota'] += int(quota or 0)
            _add_usage(model_stats, usage)

            if user_id in users_data:
                user = users_data[user_id]
                user['log_requests'] += 1
                user['quota_consumed'] += int(quota or 0)
                _add_usage(user, usage)
                if use_time is not None:
                    user['latencies'].append(use_time)

        for stats in by_model.values():
            _with_hit_rate(stats)
        for user in users_data.values():
            latencies = user.pop('latencies')
            user['avg_latency'] = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
            _with_hit_rate(user)

        _with_hit_rate(global_usage)
        users_list = sorted(users_data.values(), key=lambda user: user['used_quota'], reverse=True)
        return {
            'global': {
                'total_requests': global_requests,
                'total_quota': global_quota,
                'avg_response_ms': int(sum(global_latencies) / len(global_latencies) * 1000) if global_latencies else 0,
                **global_usage,
            },
            'by_model': by_model,
            'users': users_list,
        }
    except Exception as exc:
        return {'error': str(exc)}


if __name__ == '__main__':
    print(json.dumps(get_stats(), ensure_ascii=False))
