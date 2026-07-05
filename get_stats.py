import sqlite3
import json
import os
import sys

# Ensure UTF-8 stdout encoding for Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def get_stats():
    db_path = 'one-api.db'
    if not os.path.exists(db_path):
        # Check cloud path
        db_path = '/root/codebuddy2api/one-api.db'
        if not os.path.exists(db_path):
            print(json.dumps({"error": "one-api.db not found"}))
            return

    try:
        conn = sqlite3.connect(db_path)
        c = conn.cursor()

        # 1. Load users
        c.execute("SELECT id, username, display_name, quota, used_quota, request_count FROM users")
        users_data = {}
        for r in c.fetchall():
            users_data[r[0]] = {
                "id": r[0],
                "username": r[1],
                "display_name": r[2] or r[1],
                "remaining_quota": r[3],
                "used_quota": r[4],
                "request_count": r[5],
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "quota_consumed": 0,
                "log_requests": 0,
                "avg_latency": 0.0,
                "cache_tokens": 0,
                "latencies": []
            }

        # 2. Query all logs where type = 2 (successful requests)
        c.execute("SELECT user_id, model_name, prompt_tokens, completion_tokens, quota, use_time, other FROM logs WHERE type = 2")
        logs = c.fetchall()
        conn.close()

        # 3. Aggregate log statistics row-by-row
        global_requests = 0
        global_prompt = 0
        global_completion = 0
        global_total = 0
        global_quota = 0
        global_cache = 0
        global_latencies = []

        by_model = {}

        for user_id, model, prompt_tokens, completion_tokens, quota, use_time, other_str in logs:
            # Extract cache_tokens from JSON metadata
            cache_tokens = 0
            if other_str:
                try:
                    other = json.loads(other_str)
                    cache_tokens = int(other.get('cache_tokens', 0))
                except Exception:
                    pass

            # 区分渠道类型进行数学纠正：
            # - 官方微信通道 (Tencent): prompt_tokens 包含 cache_tokens -> true_input = prompt_tokens
            # - 商家积分通道 (Xianyu): prompt_tokens 为净新增输入, 不含 cache_tokens -> true_input = prompt_tokens + cache_tokens
            if prompt_tokens >= cache_tokens:
                true_input = prompt_tokens
            else:
                true_input = prompt_tokens + cache_tokens

            true_total = true_input + completion_tokens

            # Global stats
            global_requests += 1
            global_prompt += true_input
            global_completion += completion_tokens
            global_total += true_total
            global_quota += quota
            global_cache += cache_tokens
            if use_time is not None:
                global_latencies.append(use_time)

            # Model stats
            if model not in by_model:
                by_model[model] = {
                    "requests": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "quota": 0,
                    "cache_tokens": 0
                }
            by_model[model]["requests"] += 1
            by_model[model]["prompt_tokens"] += true_input
            by_model[model]["completion_tokens"] += completion_tokens
            by_model[model]["total_tokens"] += true_total
            by_model[model]["quota"] += quota
            by_model[model]["cache_tokens"] += cache_tokens

            # User stats
            if user_id in users_data:
                u = users_data[user_id]
                u["log_requests"] += 1
                u["prompt_tokens"] += true_input
                u["completion_tokens"] += completion_tokens
                u["total_tokens"] += true_total
                u["quota_consumed"] += quota
                u["cache_tokens"] += cache_tokens
                if use_time is not None:
                    u["latencies"].append(use_time)

        # 4. Finalize averages and formats
        avg_lat = sum(global_latencies) / len(global_latencies) if global_latencies else 0.0
        avg_response_ms = int(avg_lat * 1000)

        users_list = []
        for uid, u in users_data.items():
            u_lats = u.pop("latencies")
            u["avg_latency"] = round(sum(u_lats) / len(u_lats), 2) if u_lats else 0.0
            users_list.append(u)

        # Sort users by used_quota descending
        users_list.sort(key=lambda x: x["used_quota"], reverse=True)

        result = {
            "global": {
                "total_requests": global_requests,
                "prompt_tokens": global_prompt,
                "completion_tokens": global_completion,
                "total_tokens": global_total,
                "total_quota": global_quota,
                "avg_response_ms": avg_response_ms,
                "cache_tokens": global_cache
            },
            "by_model": by_model,
            "users": users_list
        }
        print(json.dumps(result, ensure_ascii=False))

    except Exception as e:
        print(json.dumps({"error": str(e)}))

if __name__ == '__main__':
    get_stats()
